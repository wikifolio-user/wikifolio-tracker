"""Trading Intelligence - Signal-Datenbank (nur anhaengen) und Paper-Trading-Nachverfolgung (ohne Streamlit).

Datei state/ti/signale.json: {"version": 1, "eintraege": [...]}. Jeder Eintrag:
  {"nr", "zeit", "art", "signal_id", "daten", "vorher", "hash"}
  art: "signal"        neues Signal mit allem, was damals bekannt war (Kurs, Marken, Analyse, Score, Agenten)
       "aktualisierung" wesentliche Aenderung eines offenen Signals (neue Marken/Score - das Original bleibt)
       "verlauf"       tatsaechliche Entwicklung (Trigger, Ziele, Stop, MFE/MAE, Status)
Eintraege werden NIE geaendert oder geloescht: neue Erkenntnisse kommen als neue Eintraege dazu. "hash" ist die
SHA-256-Pruefsumme des Eintrags samt Pruefsumme des Vorgaengers ("vorher") - jede nachtraegliche Aenderung bricht
die Kette und wird von kette_pruefen() erkannt; anhaengen() verweigert dann das Schreiben.

Paper-Trading (Etappe 2): Ein Signal wird ausgeloest, wenn der Trigger innerhalb von WARTE Handelstagen erreicht
wird (sonst "verfallen"), danach gelten Stop und Kursziele auf Basis der Tageskerzen (Stop zuerst, wenn beides am
selben Tag). Nach MAX_TAGE Handelstagen "abgelaufen". Es werden keine Orders ausgefuehrt.
"""
import datetime
import hashlib
import json

PFAD = "state/ti/signale.json"
WARTE = 3
MAX_TAGE = 60
OFFEN = ("wartet", "aktiv", "ziel1", "ziel2")
ENDE = ("ziel3", "gestoppt", "verfallen", "abgelaufen", "invalidiert", "ausstieg")
STATUS_TEXT = {"wartet": "wartet auf Trigger", "aktiv": "ausgelöst", "ziel1": "Kursziel 1 erreicht",
               "ziel2": "Kursziel 2 erreicht", "ziel3": "Kursziel 3 erreicht", "gestoppt": "Stop ausgelöst",
               "verfallen": "Trigger nicht erreicht", "abgelaufen": "Haltedauer abgelaufen",
               "invalidiert": "ungültig geworden", "ausstieg": "Ausstieg (Gegensignal)"}


def _hash(e):
    roh = json.dumps({k: e[k] for k in ("nr", "zeit", "art", "signal_id", "daten", "vorher")}, sort_keys=True,
                     ensure_ascii=False, default=str)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()


def leer():
    return {"version": 1, "eintraege": []}


def kette_pruefen(db):
    """-> (ok, nr des ersten fehlerhaften Eintrags oder None)."""
    vorher = None
    for i, e in enumerate((db or {}).get("eintraege") or []):
        if e.get("nr") != i or e.get("vorher") != vorher or e.get("hash") != _hash(e):
            return False, i
        vorher = e["hash"]
    return True, None


class KettenFehler(Exception):
    pass


def anhaengen(db, neue, zeit=None):
    """Neue Eintraege [(art, signal_id, daten)] anhaengen -> neue DB (die alte bleibt unveraendert).
    Wirft KettenFehler, wenn die bestehende Kette nicht stimmt (dann wird nichts geschrieben)."""
    db = db if isinstance(db, dict) and isinstance(db.get("eintraege"), list) else leer()
    ok, nr = kette_pruefen(db)
    if not ok:
        raise KettenFehler(f"Signal-Datenbank ab Eintrag {nr} verändert – Schreiben verweigert")
    eintraege = list(db["eintraege"])
    zeit = zeit or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    for art, sid, daten in neue:
        e = {"nr": len(eintraege), "zeit": zeit, "art": art, "signal_id": sid,
             "daten": json.loads(json.dumps(daten, default=str)), "vorher": eintraege[-1]["hash"] if eintraege else None}
        e["hash"] = _hash(e)
        eintraege.append(e)
    return {"version": 1, "eintraege": eintraege}


def stand(db):
    """Aktueller Stand je Signal -> {signal_id: {"signal": daten, "aktualisierungen": [...], "verlauf": letzter
    Verlauf oder None, "status", "zeit"}}"""
    aus = {}
    for e in (db or {}).get("eintraege") or []:
        sid = e["signal_id"]
        if e["art"] == "signal":
            aus[sid] = {"signal": e["daten"], "zeit": e["zeit"], "aktualisierungen": [], "verlauf": None,
                        "status": "wartet"}
        elif sid in aus and e["art"] == "aktualisierung":
            aus[sid]["aktualisierungen"].append(dict(e["daten"], zeit=e["zeit"]))
        elif sid in aus and e["art"] == "verlauf":
            aus[sid]["verlauf"] = dict(e["daten"], zeit=e["zeit"])
            aus[sid]["status"] = e["daten"].get("status", aus[sid]["status"])
    return aus


def marken_aktuell(s):
    """Gueltige Marken eines Signals (letzte Aktualisierung, sonst das Original)."""
    for a in reversed(s["aktualisierungen"]):
        if a.get("marken"):
            return a["marken"]
    return s["signal"]["marken"]


def offen(st, symbol=None, richtung=None):
    return {sid: s for sid, s in st.items() if s["status"] in OFFEN
            and (symbol is None or s["signal"]["symbol"] == symbol)
            and (richtung is None or s["signal"]["richtung"] == richtung)}


def signal_id(symbol, richtung, datum):
    return f"{symbol}|{richtung}|{datum}"


def wesentlich_geaendert(alt, neu, atr):
    """Wesentliche Aenderung: andere Score-Klasse oder Stop/Trigger um mehr als 1 ATR verschoben."""
    if alt.get("klasse") != neu.get("klasse"):
        return True
    ma, mn = alt.get("marken") or {}, neu.get("marken") or {}
    for k in ("stop", "trigger"):
        if ma.get(k) is not None and mn.get(k) is not None and atr and abs(ma[k] - mn[k]) > atr:
            return True
    return False


def verfolgen(s, kerzen):
    """Paper-Trading eines Signals anhand der Tageskerzen NACH dem Signaltag -> Verlaufsdaten (dict).
    kerzen: [[iso, o, h, l, c, v]] aufsteigend (abgeschlossene Kerzen)."""
    sig = s["signal"]
    m = marken_aktuell(s)
    lang = sig["richtung"] == "long"
    tag = sig["datum"]
    nach = [k for k in kerzen if k[0] > tag]
    v = {"status": "wartet", "einstieg": None, "einstieg_datum": None, "ziele_erreicht": 0, "mfe": None, "mae": None,
         "tage": 0, "letzter_kurs": kerzen[-1][4] if kerzen else None, "letztes_datum": kerzen[-1][0] if kerzen else None,
         "ergebnis_r": None, "ergebnis_pct": None}
    if not nach:
        return v
    trig, stop, ziele = m["trigger"], m["stop"], list(m["ziele"])
    e_idx = None
    for j, k in enumerate(nach[:WARTE]):
        if (lang and k[2] >= trig) or (not lang and k[3] <= trig):
            e_idx = j
            v["einstieg"] = max(k[1], trig) if lang else min(k[1], trig)
            v["einstieg_datum"] = k[0]
            break
    if e_idx is None:
        v["status"] = "verfallen" if len(nach) >= WARTE else "wartet"
        return v
    e = v["einstieg"]
    risiko = (e - stop) if lang else (stop - e)
    hoch, tief = e, e
    status, aus_kurs = "aktiv", None
    for j, k in enumerate(nach[e_idx:e_idx + MAX_TAGE]):
        hoch, tief = max(hoch, k[2]), min(tief, k[3])
        v["tage"] = j + 1
        if (lang and k[3] <= stop) or (not lang and k[2] >= stop):
            status, aus_kurs = "gestoppt", stop
            break
        erreicht = sum(1 for z in ziele if (lang and hoch >= z) or (not lang and tief <= z))
        v["ziele_erreicht"] = max(v["ziele_erreicht"], erreicht)
        if erreicht >= 3:
            status, aus_kurs = "ziel3", ziele[2]
            break
        status = ("ziel2" if erreicht == 2 else "ziel1" if erreicht == 1 else "aktiv")
    else:
        if len(nach) - e_idx >= MAX_TAGE:
            status, aus_kurs = "abgelaufen", nach[e_idx + MAX_TAGE - 1][4]
    v["status"] = status
    v["mfe"] = ((hoch / e - 1) if lang else (e / tief - 1))
    v["mae"] = ((tief / e - 1) if lang else (e / hoch - 1))
    kurs = aus_kurs if aus_kurs is not None else nach[min(len(nach), e_idx + MAX_TAGE) - 1][4]
    v["ergebnis_pct"] = (kurs / e - 1) if lang else (e / kurs - 1)
    v["ergebnis_r"] = v["ergebnis_pct"] * e / risiko if risiko > 0 else None
    return v


def verlauf_geaendert(alt, neu):
    if not alt:
        return True
    for k in ("status", "einstieg_datum", "ziele_erreicht", "letztes_datum"):
        if alt.get(k) != neu.get(k):
            return True
    return False


def auswertung(st, gruppierung=("setup", "marktphase")):
    """Tatsaechliche Performance abgeschlossener und laufender Signale -> {gruppe: {wert: kennzahlen}}."""
    aus = {g: {} for g in gruppierung}
    aus["gesamt"] = {}
    for s in st.values():
        v = s.get("verlauf") or {}
        if v.get("ergebnis_r") is None:
            continue
        sig = s["signal"]
        schl = {"setup": [x[0] for x in sig.get("setups") or []] or ["–"], "marktphase": [sig.get("marktphase") or "–"],
                "gesamt": [sig["richtung"]]}
        for g in list(gruppierung) + ["gesamt"]:
            for w in schl[g]:
                k = aus[g].setdefault(w, {"n": 0, "treffer": 0, "summe_r": 0.0, "abgeschlossen": 0})
                k["n"] += 1
                k["treffer"] += 1 if v["ergebnis_r"] > 0 else 0
                k["summe_r"] += v["ergebnis_r"]
                k["abgeschlossen"] += 1 if s["status"] in ENDE else 0
    for g in aus.values():
        for k in g.values():
            k["quote"] = k["treffer"] / k["n"] if k["n"] else None
            k["mittel_r"] = k["summe_r"] / k["n"] if k["n"] else None
    return aus
