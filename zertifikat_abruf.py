"""Produktdaten eines Open-End-Zertifikats per WKN/ISIN, auch wenn onvista die Detaildaten sperrt - ohne Streamlit.

Ablauf (abrufen):
  1. onvista-Detaildaten (produktdaten.ko_produkt) - liefern Basispreis/Schwelle/Bezug direkt, wenn erreichbar.
  2. Sonst onvista-Kurse (allgemeiner Instrument-Abruf, nicht gesperrt): Name, WKN/ISIN, Geld/Brief beim Emittenten,
     daraus Long/Short, Turbo/Mini, Basiswert.
  3. Basispreis, KO-Schwelle, Bezugsverhaeltnis, Zinsanpassungssatz: Google Gemini mit Google-Suche
     (Key GEMINI_API_KEY aus den Secrets). Nur was auf einer Seite steht - fehlende Werte bleiben leer.
  4. Plausibilitaet: Long/Short-Lage von Basispreis und Schwelle, Bezugsverhaeltnis, und ob
     (Kurs - Basispreis) x Bezug zum echten Zertifikatskurs passt. Abweichungen werden als Warnung gemeldet.
Nichts wird gespeichert oder gehandelt; der Benutzer prueft die Felder vor dem Rechnen.
"""
import json
import logging
import re
import time

import produktdaten as PD
import zertifikat_rechner as Z

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
MODELLE = ("gemini-flash-latest", "gemini-2.5-flash", "gemini-flash-lite-latest")
VORUEBERGEHEND = (500, 502, 503, 504)
TOLERANZ = 0.10          # innerer Wert darf so weit (relativ) vom Zertifikatskurs abweichen (Aufgeld, Zeitversatz)
# Basiswert im Produktnamen -> (Anzeigename, Symbol im Kurs-Vorrat, Waehrung). MDAX vor DAX pruefen.
BASISWERTE = [
    (re.compile(r"nasdaq[\s-]*100", re.I), "Nasdaq 100", "^NDX", "USD"),
    (re.compile(r"\bmdax\b", re.I), "MDAX", "^MDAXI", "EUR"),
    (re.compile(r"\bdax\b", re.I), "DAX", "^GDAXI", "EUR"),
    (re.compile(r"euro\s*stoxx\s*50", re.I), "Euro Stoxx 50", "^STOXX50E", "EUR"),
    (re.compile(r"s\s*&\s*p\s*500", re.I), "S&P 500", "^GSPC", "USD"),
    (re.compile(r"dow\s*jones", re.I), "Dow Jones", "^DJI", "USD"),
    (re.compile(r"nikkei", re.I), "Nikkei 225", "^N225", "JPY"),
    (re.compile(r"\bgold\b", re.I), "Gold", "GC=F", "USD"),
    (re.compile(r"bitcoin", re.I), "Bitcoin", "BTC-EUR", "EUR"),
]

PROMPT = """Suche im Web die AKTUELLEN Produktdaten dieses Hebelzertifikats (Open End):
ISIN {isin}, WKN {wkn}, Name "{name}", Emittent {emittent}.
Bevorzuge die Produktseite des Emittenten, sonst onvista, finanzen.net, ariva oder Börse Frankfurt/Stuttgart.
Antworte NUR mit einem JSON-Objekt in diesem Schema (Zahlen mit Punkt als Dezimaltrenner, ohne Tausenderpunkte):
{{"basispreis": 12345.67, "ko_schwelle": 12345.67, "bezugsverhaeltnis": 0.01, "zinsanpassungssatz_pct": 3.0,
 "referenzzins_pct": 4.3, "basiswert": "Nasdaq 100", "waehrung_basiswert": "USD", "quanto": false,
 "richtung": "long", "stand": "2026-12-15", "quelle": "Name der Website"}}
"bezugsverhaeltnis" als Dezimalzahl (100:1 -> 0.01). Ein Wert, der auf keiner Seite steht, ist null - nicht schätzen,
nicht rechnen. Bei Turbos ohne eigene Schwelle ist "ko_schwelle" gleich dem Basispreis."""


class AbrufFehler(Exception):
    """Verstaendliche Meldung fuer den Benutzer (ohne Schluessel, ohne technische Details)."""


def _zahl(x, lo=None, hi=None):
    if isinstance(x, str):
        x = x.strip().replace(" ", "")
        if re.fullmatch(r"-?[\d.]+,\d+", x):              # deutsche Schreibweise 1.234,56
            x = x.replace(".", "").replace(",", ".")
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if x != x or abs(x) == float("inf") or (lo is not None and x < lo) or (hi is not None and x > hi):
        return None
    return x


def basiswert_aus_name(name):
    """Produktname -> (Anzeigename, Symbol, Waehrung) oder None."""
    for muster, anzeige, sym, waehrung in BASISWERTE:
        if muster.search(name or ""):
            return anzeige, sym, waehrung
    return None


def richtung_aus_name(name):
    n = (name or "").lower()
    if re.search(r"\b(long|call|bull)\b", n):
        return Z.LONG
    if re.search(r"\b(short|put|bear)\b", n):
        return Z.SHORT
    return None


def typ_aus_name(name):
    n = (name or "").lower()
    if re.search(r"mini|stop[\s-]*loss|smart", n):
        return "mini"
    if "turbo" in n or "knock" in n:
        return "turbo"
    return None


def _emittent(text):
    t = (text or "").lower()
    for name in Z.EMITTENTEN:
        if name != "Andere" and name.split()[0].lower() in t:
            return name
    return None


# ------------------------------------------------------------------------------------------ onvista-Kurse
def kurse_onvista(kennung, get):
    """WKN/ISIN -> Name, Kennungen, Geld/Brief (bevorzugt beim Emittenten), Richtung/Bauart/Basiswert aus dem Namen.
    Nutzt den allgemeinen Instrument-Abruf von onvista (die Derivate-Detaildaten sind fuer Server oft gesperrt)."""
    t = PD.suchen(kennung, get)
    d = PD._json(get, f"{PD.API}/instruments/DERIVATIVE/ISIN:{t['isin']}/snapshot")
    inst = (d.get("instrument") or {}) if isinstance(d, dict) else {}
    name = inst.get("name") or t.get("name") or ""
    liste = [q for q in ((d.get("quoteList") or {}).get("list") or []) if isinstance(q, dict)] if inst else []
    emittent = None
    for q in liste:
        emittent = emittent or _emittent((q.get("market") or {}).get("name"))
    emittent = emittent or _emittent(name)

    def rang(q):
        markt = str((q.get("market") or {}).get("name") or "")
        return (not (emittent and emittent.split()[0].lower() in markt.lower()), not (q.get("bid") and q.get("ask")))
    geld = brief = letzter = None
    stand, markt = "", ""
    for q in sorted(liste, key=rang):
        geld, brief = _zahl(q.get("bid"), 0), _zahl(q.get("ask"), 0)
        letzter = _zahl(q.get("last"), 0)
        stand, markt = PD._zeit(q.get("datetimeLast")), str((q.get("market") or {}).get("name") or "")
        if geld or brief or letzter:
            break
    if not (geld or brief or letzter):
        letzter = _zahl((d.get("quote") or {}).get("last"), 0) if isinstance(d, dict) else None
    bw = basiswert_aus_name(name)
    return {"isin": t.get("isin"), "wkn": t.get("wkn"), "name": name, "emittent": emittent,
            "richtung": richtung_aus_name(name), "typ": typ_aus_name(name),
            "basiswert": bw[0] if bw else None, "symbol": bw[1] if bw else None, "waehrung": bw[2] if bw else None,
            "geld": geld, "brief": brief or (letzter if not geld else None), "stand": stand, "markt": markt}


# ------------------------------------------------------------------------------------------ Gemini mit Google-Suche
def _fehler_text(code, grund):
    g = grund.lower()
    if code == 429:
        return "Das kostenlose Gemini-Kontingent ist gerade ausgeschöpft. Bitte später erneut versuchen."
    if "api_key_invalid" in g or "api key not valid" in g or "api key expired" in g:
        return "Google akzeptiert den Gemini-Schlüssel nicht (ungültig oder abgelaufen). Bitte GEMINI_API_KEY prüfen."
    if code == 403:
        return "Der Gemini-Schlüssel hat keinen Zugriff auf die Gemini-API (Fehler 403)."
    if code in VORUEBERGEHEND:
        return f"Gemini ist gerade überlastet (Fehler {code}). Bitte in einer Minute erneut versuchen."
    return f"Die Gemini-Suche hat gerade nicht funktioniert (Fehler {code})."


def _grund(r):
    try:
        e = (r.json() or {}).get("error") or {}
    except Exception:
        return ""
    return " ".join([str(x.get("reason", "")) for x in e.get("details") or [] if isinstance(x, dict)]
                    + [str(e.get("message") or "")])


def gemini_suche(key, prompt, post, modelle=MODELLE, timeout=60, warten=None):
    """Anfrage mit Google-Suche -> (Antworttext, [(Titel, URL)]). Fehler als AbrufFehler."""
    if not key:
        raise AbrufFehler("Für die Suche fehlt der Gemini-Schlüssel (GEMINI_API_KEY) in den App-Einstellungen.")
    warten = warten or time.sleep
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.0}}
    schlange, versucht, letzter = list(modelle), [], None
    while schlange and len(versucht) < 5:
        m = schlange.pop(0)
        versucht.append(m)
        try:
            r = post(GEMINI_URL.format(m), headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                     json=body, timeout=timeout)
        except Exception as e:
            logging.warning(f"Zertifikat-Suche ({m}): {type(e).__name__}")
            letzter = "Gemini ist gerade nicht erreichbar. Bitte erneut versuchen."
            continue
        if r.status_code == 200:
            try:
                kand = r.json()["candidates"][0]
                text = "".join(p.get("text", "") for p in kand["content"]["parts"])
            except (KeyError, IndexError, TypeError, ValueError):
                raise AbrufFehler("Gemini hat keine verwertbare Antwort geliefert.") from None
            quellen = []
            for c in ((kand.get("groundingMetadata") or {}).get("groundingChunks") or []):
                w = c.get("web") or {} if isinstance(c, dict) else {}
                if w.get("uri") and (w.get("title"), w.get("uri")) not in quellen:
                    quellen.append((str(w.get("title") or w["uri"]), str(w["uri"])))
            return text, quellen
        grund = _grund(r)
        logging.warning(f"Zertifikat-Suche ({m}): HTTP {r.status_code} {grund[:160]}")
        letzter = _fehler_text(r.status_code, grund)
        if r.status_code in VORUEBERGEHEND:
            if versucht.count(m) == 1:
                warten(2)
                schlange.insert(0, m)
            continue
        if r.status_code == 404:
            continue
        break
    raise AbrufFehler(letzter or "Die Gemini-Suche hat gerade nicht funktioniert.")


def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        m = re.search(r"\{.*\}", str(text or ""), re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None


def gemini_auswerten(text):
    """Antwort -> Felder (nur gueltige Werte)."""
    d = _json(text)
    if not isinstance(d, dict):
        return {}
    aus = {}
    for f, quelle in (("basispreis", "basispreis"), ("ko_schwelle", "ko_schwelle")):
        w = _zahl(d.get(quelle), 0)
        if w:
            aus[f] = w
    b = _zahl(d.get("bezugsverhaeltnis"), 0)
    if b:
        aus["bezug"] = 1 / b if b > 1 else b                # "100" statt 0,01
    for f, quelle, lo, hi in (("aufschlag_pct", "zinsanpassungssatz_pct", 0, 25),
                              ("referenz_pct", "referenzzins_pct", -5, 25)):
        w = _zahl(d.get(quelle), lo, hi)
        if w is not None:
            aus[f] = w
    r = str(d.get("richtung") or "").lower()
    if r in (Z.LONG, Z.SHORT):
        aus["richtung"] = r
    w = str(d.get("waehrung_basiswert") or "").upper()
    if re.fullmatch(r"[A-Z]{3}", w):
        aus["waehrung"] = w
    if isinstance(d.get("quanto"), bool):
        aus["quanto"] = d["quanto"]
    for f in ("basiswert", "stand", "quelle"):
        if d.get(f):
            aus[f] = str(d[f])[:80]
    return aus


# ------------------------------------------------------------------------------------------ Plausibilitaet
def plausibel(f):
    """Felder (richtung, kurs, basispreis, ko_schwelle, bezug, geld, brief, waehrung, quanto, fx) -> Warnungen.
    Leere Liste = nichts Auffaelliges (soweit pruefbar)."""
    w = []
    r, kurs, basis, ko, bezug = f.get("richtung"), f.get("kurs"), f.get("basispreis"), f.get("ko_schwelle"), f.get("bezug")
    if bezug is not None and not 0 < bezug <= 1:
        w.append(f"Bezugsverhältnis {Z.de(bezug, 4)} ist ungewöhnlich – bitte prüfen.")
    if r == Z.LONG and basis and ko and ko < basis:
        w.append("Bei Long liegt die KO-Schwelle normalerweise auf oder über dem Basispreis – bitte prüfen.")
    if r == Z.SHORT and basis and ko and ko > basis:
        w.append("Bei Short liegt die KO-Schwelle normalerweise auf oder unter dem Basispreis – bitte prüfen.")
    if not (r and kurs and basis):
        return w
    if (r == Z.LONG and basis >= kurs) or (r == Z.SHORT and basis <= kurs):
        w.append(f"Basispreis {Z.de(basis)} passt nicht zu {r.capitalize()} beim Kurs {Z.de(kurs)} "
                 "(Zertifikat wäre wertlos) – bitte prüfen.")
        return w
    preis = f.get("brief") or f.get("geld")
    if bezug and preis:
        p = {"richtung": r, "bezug": bezug, "waehrung": f.get("waehrung") or "EUR", "quanto": f.get("quanto"),
             "fx": f.get("fx")}
        try:
            inner = Z.innerer_wert(p, kurs, basis)
        except ValueError:
            return w
        if abs(inner - preis) > TOLERANZ * preis:
            w.append(f"(Kurs − Basispreis) × Bezug ergibt {Z.de(inner)} €, das Zertifikat kostet aber {Z.de(preis)} € "
                     "– Basispreis, Bezugsverhältnis oder Kurs des Basiswerts stimmen vermutlich nicht.")
    return w


# ------------------------------------------------------------------------------------------ Gesamtablauf
def abrufen(kennung, get, post=None, key=None, indizes=None):
    """-> {"felder": {...}, "quellen": {feld: Quelle}, "links": [(Titel, URL)], "hinweise": [...], "warnungen": [...],
    "name", "wkn"}. Wirft PD.ProduktFehler, wenn nicht einmal die onvista-Kurse kommen."""
    try:
        d = PD.ko_produkt(kennung, get)
    except PD.ProduktFehler as e:
        if "keine Produktdaten gefunden" in str(e) or "kein Knock-out" in str(e) or "gültige WKN" in str(e):
            raise
        d = None
    felder, quellen, links, hinweise = {}, {}, [], []

    def setzen(f, wert, quelle):
        if wert is not None and wert != "" and f not in felder:
            felder[f], quellen[f] = wert, quelle

    if d:                                                       # volle onvista-Detaildaten
        for f in ("basispreis", "ko_schwelle", "bezug", "geld", "brief", "richtung", "waehrung", "quanto"):
            setzen(f, d.get(f), "onvista")
        bw = basiswert_aus_name(d.get("name"))
        setzen("basiswert", bw[0] if bw else None, "onvista")
        setzen("emittent", _emittent(d.get("emittent")), "onvista")
        if d.get("basispreis") and d.get("ko_schwelle"):
            setzen("typ", "mini" if abs(d["ko_schwelle"] - d["basispreis"]) > 1e-9 else "turbo", "onvista")
        name, wkn, symbol = d.get("name") or "", d.get("wkn"), bw[1] if bw else None
        if d.get("ausgeknockt"):
            hinweise.append("⚠️ Laut onvista ist das Produkt bereits ausgeknockt.")
    else:
        k = kurse_onvista(kennung, get)
        for f in ("geld", "brief", "richtung", "typ", "basiswert", "waehrung", "emittent"):
            setzen(f, k.get(f), "onvista" + (f" ({k['markt']})" if f in ("geld", "brief") and k.get("markt") else ""))
        name, wkn, symbol = k["name"], k.get("wkn"), k.get("symbol")
        hinweise.append("onvista liefert Basispreis/Schwelle/Bezug gerade nicht an die App – gesucht wird mit Gemini.")
        try:
            text, links = gemini_suche(key, PROMPT.format(isin=k["isin"], wkn=k.get("wkn") or "?", name=name,
                                                          emittent=k.get("emittent") or "unbekannt"), post)
            g = gemini_auswerten(text)
        except AbrufFehler as e:
            g = {}
            hinweise.append(str(e))
        q = "Gemini-Suche" + (f" ({g['quelle']}" + (f", Stand {g['stand']}" if g.get("stand") else "") + ")"
                              if g.get("quelle") else "")
        for f in ("basispreis", "ko_schwelle", "bezug", "aufschlag_pct", "referenz_pct", "richtung", "waehrung",
                  "quanto"):
            setzen(f, g.get(f), q)
        if g.get("basispreis") and not g.get("ko_schwelle") and felder.get("typ") == "turbo":
            setzen("ko_schwelle", g["basispreis"], q)
        if g and not any(f in g for f in ("basispreis", "bezug")):
            hinweise.append("Gemini hat keinen Basispreis und kein Bezugsverhältnis gefunden.")
    werte = ((indizes or {}).get("werte") or {}) if isinstance(indizes, dict) else {}
    if symbol and _zahl((werte.get(symbol) or {}).get("k"), 0):
        setzen("kurs", _zahl(werte[symbol]["k"]), "Kurs-Agent")
    if (felder.get("waehrung") or "EUR") == "USD" and _zahl((werte.get("EURUSD=X") or {}).get("k"), 0):
        setzen("fx", _zahl(werte["EURUSD=X"]["k"]), "Kurs-Agent")
    return {"felder": felder, "quellen": quellen, "links": links[:5], "hinweise": hinweise,
            "warnungen": plausibel(felder), "name": name, "wkn": wkn}
