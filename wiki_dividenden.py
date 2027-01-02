"""KI_Invest_System - Dividenden-Buchung (ohne Streamlit).

Ablauf: fuer alle Werte, die seit der letzten Buchung (bzw. seit dem Start) im Modelldepot waren, die Dividenden
mit Ex-Tag im Zeitraum von Yahoo holen; Stueckzahl am Vortag des Ex-Tags aus den gespeicherten Umschichtungen
rekonstruieren (wer am Ex-Tag oder spaeter kauft, bekommt nichts); Betrag je Aktie in Euro umrechnen
(Devisenkurs am Ex-Tag); optional pauschaler Abzug (Quellensteuer). Gebucht wird erst auf Klick: die Summe geht
in die Kasse, die naechste Liste legt sie wieder an. "dividenden_bis" verhindert Doppelbuchungen.
"""
import concurrent.futures
import datetime
import math

YAHOO = "https://{host}.finance.yahoo.com{pfad}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}
UNTEREINHEIT = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ILA": ("ILS", 100), "ZAc": ("ZAR", 100),
                "ZAC": ("ZAR", 100)}
ABZUEGE = (0, 15, 25)
MAX_BUCHUNGEN = 500


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _zahl(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


# ---------------------------------------------------------------------------------------------------- Bestand
def zeitraum(depot, heute):
    """(von, bis): Ex-Tage von < ex <= bis zaehlen. von = letzte Buchung, sonst Tag vor dem Start;
    bis = gestern (Yahoo meldet eine Dividende teils erst im Laufe des Ex-Tags)."""
    bis_alt = _datum(depot.get("dividenden_bis"))
    start = _datum(depot.get("start"))
    gestern = heute - datetime.timedelta(days=1)
    von = bis_alt or (start - datetime.timedelta(days=1) if start else gestern)
    return von, gestern


def werte_im_zeitraum(depot, von):
    """Alle Werte, die nach `von` im Depot gewesen sein koennen: aktuelle Positionen + alle, die in einer
    Umschichtung/Korrektur nach `von` vorkommen. -> {id: {name, art, ticker, isin, wkn}}"""
    aus = {}
    for i, p in (depot.get("positionen") or {}).items():
        aus[i] = {k: p.get(k, "") for k in ("name", "art", "ticker", "isin", "wkn")}
    for lauf in depot.get("laeufe") or []:
        d = _datum(lauf.get("datum"))
        if d is None or d <= von:
            continue
        for a in lauf.get("auftraege") or []:
            i = a.get("id")
            if not i or str(i).startswith("_") or i in aus:
                continue
            aus[i] = {"name": a.get("name", i), "art": a.get("art", "aktie"), "ticker": a.get("ticker", ""),
                      "isin": a.get("isin", ""), "wkn": a.get("wkn", "")}
    return aus


def stueck_vor(depot, i, ex):
    """Stueckzahl von Wert i am Ende des Handelstags VOR dem Ex-Tag - rueckwaerts aus dem heutigen Bestand und
    allen Umschichtungen/Korrekturen mit Datum >= ex. None, wenn das nicht sicher geht (aeltere Laeufe schon
    abgeschnitten)."""
    laeufe = depot.get("laeufe") or []
    stueck = int(((depot.get("positionen") or {}).get(i) or {}).get("stueck") or 0)
    if laeufe:
        erster = _datum(laeufe[0].get("datum"))
        start = _datum(depot.get("start"))
        if erster and ex <= erster and start and erster > start and len(laeufe) >= 30:
            return None                                   # Verlauf davor nicht mehr gespeichert
    for lauf in reversed(laeufe):
        d = _datum(lauf.get("datum"))
        if d is None or d < ex:
            break
        for a in lauf.get("auftraege") or []:
            if a.get("id") == i:
                stueck = int(a.get("vorher") or 0)
    return stueck


# ---------------------------------------------------------------------------------------------------- Yahoo
def _get_json(get, pfad, params):
    grund = "keine Daten"
    for host in ("query1", "query2"):
        try:
            r = get(YAHOO.format(host=host, pfad=pfad), params=params, headers=HEADERS, timeout=20)
            if getattr(r, "status_code", 200) != 200:
                grund = f"HTTP {r.status_code}"
                continue
            return r.json(), None
        except Exception as ex:                          # Netz, JSON
            grund = type(ex).__name__
    return None, grund


def _zeit(d, tage=0):
    return str(int(datetime.datetime.combine(d + datetime.timedelta(days=tage), datetime.time(),
                                             datetime.timezone.utc).timestamp()))


def dividenden(symbol, von, bis, get):
    """Dividenden mit Ex-Tag von < ex <= bis. -> ([(ex, betrag je Aktie)], waehrung, fehler)"""
    daten, fehler = _get_json(get, f"/v8/finance/chart/{symbol}",
                              {"interval": "1d", "period1": _zeit(von, -3), "period2": _zeit(bis, 2),
                               "events": "div,splits"})
    if daten is None:
        return [], None, fehler
    try:
        r = daten["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        return [], None, "keine Daten"
    meta = r.get("meta") or {}
    tz = datetime.timezone(datetime.timedelta(seconds=int(meta.get("gmtoffset") or 0)))
    ereignisse = r.get("events") or {}
    splits = []
    for s in (ereignisse.get("splits") or {}).values():
        z, n, t = _zahl(s.get("numerator")), _zahl(s.get("denominator")), s.get("date")
        if z and n and z > 0 and n > 0 and t is not None:
            splits.append((datetime.datetime.fromtimestamp(int(t), tz).date(), z / n))
    aus = []
    for e in (ereignisse.get("dividends") or {}).values():
        betrag, t = _zahl(e.get("amount")), e.get("date")
        if not betrag or betrag <= 0 or t is None:
            continue
        ex = datetime.datetime.fromtimestamp(int(t), tz).date()
        if von < ex <= bis:
            # Yahoo rechnet aeltere Dividenden auf spaetere Splits um (NVIDIA 03/2024: 0,004 statt 0,04 $);
            # die Stueckzahl im Modelldepot am Ex-Tag ist die vor dem Split -> Betrag zurueckrechnen
            faktor = math.prod(f for d, f in splits if d > ex)
            aus.append((ex, betrag * faktor))
    return sorted(aus), meta.get("currency"), None


def devisen(waehrung, von, bis, get):
    """EUR-Umrechnung: -> (funktion ex -> Euro je 1 Einheit der Waehrung | None, fehler)."""
    if not waehrung:
        return None, "Währung unbekannt"
    basis, teiler = UNTEREINHEIT.get(waehrung, (waehrung.upper(), 1))
    if basis == "EUR":
        return (lambda ex: 1.0 / teiler), None
    daten, fehler = _get_json(get, f"/v8/finance/chart/EUR{basis}=X",
                              {"interval": "1d", "period1": _zeit(von, -10), "period2": _zeit(bis, 2)})
    try:
        r = daten["chart"]["result"][0]
        kurse = sorted((datetime.datetime.fromtimestamp(int(t), datetime.timezone.utc).date(), float(c))
                       for t, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0]["close"])
                       if c is not None and float(c) > 0)
    except Exception:
        return None, fehler or "keine Devisenkurse"
    if not kurse:
        return None, "keine Devisenkurse"

    def eur(ex):
        vor = [k for d, k in kurse if d <= ex] or [kurse[0][1]]
        return 1.0 / (vor[-1] * teiler)                   # EURxxx=X = xxx je Euro
    return eur, None


def etf_symbol(isin, get):
    """Yahoo-Symbol eines ETFs ueber die ISIN (Euro-Boersen bevorzugt). -> (symbol | None, fehler)"""
    if not isin:
        return None, "keine ISIN"
    daten, fehler = _get_json(get, "/v1/finance/search",
                              {"q": isin, "quotesCount": 10, "newsCount": 0, "listsCount": 0})
    if daten is None:
        return None, fehler
    kand = [q.get("symbol") for q in daten.get("quotes") or []
            if q.get("symbol") and q.get("quoteType") in ("ETF", "MUTUALFUND")]
    if not kand:
        return None, "nicht gefunden"
    for endung in (".DE", ".AS", ".PA", ".MI", ".F"):
        for s in kand:
            if s.endswith(endung):
                return s, None
    return kand[0], None


def symbol_fuer(wert, i):
    """Yahoo-Kuerzel: Aktien aus dem Qualitaets-Score (id = Kuerzel), ETFs ueber die ISIN (None = suchen)."""
    if wert.get("art") == "aktie":
        s = wert.get("ticker") or ("" if str(i).startswith("H:") else i)
        return s or None
    return None


# ---------------------------------------------------------------------------------------------------- Pruefen
def _holen(args):
    i, w, von, bis, get = args
    sym = symbol_fuer(w, i)
    grund = None
    if sym is None and w.get("art") == "etf":
        sym, grund = etf_symbol(w.get("isin") or w.get("wkn"), get)
    if not sym:
        return i, w, None, [], None, grund or "kein Kürzel"
    liste, waehrung, grund = dividenden(sym, von, bis, get)
    return i, w, sym, liste, waehrung, grund


def pruefen(depot, heute, get, abzug_pct=0, parallel=8):
    """Alle Dividenden seit der letzten Buchung. -> {"von", "bis", "zeilen": [...], "fehlend": [...]}
    zeile: {id, name, art, symbol, ex, stueck, je, waehrung, eur_je, brutto, abzug_pct, betrag}"""
    von, bis = zeitraum(depot, heute)
    zeilen, fehlend = [], []
    if bis <= von:
        return {"von": von, "bis": bis, "zeilen": [], "fehlend": []}
    jobs = [(i, w, von, bis, get) for i, w in werte_im_zeitraum(depot, von).items()]
    if parallel > 1 and len(jobs) > 1:
        with concurrent.futures.ThreadPoolExecutor(parallel) as pool:
            ergebnisse = list(pool.map(_holen, jobs))
    else:
        ergebnisse = [_holen(j) for j in jobs]
    fx_cache = {}

    def fehlt(i, w, grund):
        fehlend.append({"id": i, "name": w.get("name"), "art": w.get("art"), "grund": grund})
    for i, w, sym, liste, waehrung, grund in ergebnisse:
        if grund:
            fehlt(i, w, grund)
            continue
        for ex, je in liste:
            stueck = stueck_vor(depot, i, ex)
            if stueck is None:
                fehlt(i, w, f"Bestand am {ex:%d.%m.%Y} nicht mehr gespeichert")
                continue
            if stueck <= 0:
                continue
            if waehrung not in fx_cache:
                fx_cache[waehrung] = devisen(waehrung, von, bis, get)
            eur, grund = fx_cache[waehrung]
            if eur is None:
                fehlt(i, w, grund)
                continue
            eur_je = je * eur(ex)
            brutto = stueck * eur_je
            zeilen.append({"id": i, "name": w.get("name"), "art": w.get("art"), "symbol": sym,
                           "ex": ex.isoformat(), "stueck": stueck, "je": je, "waehrung": waehrung,
                           "eur_je": round(eur_je, 6), "brutto": round(brutto, 2), "abzug_pct": abzug_pct,
                           "betrag": round(brutto * (1 - abzug_pct / 100), 2)})
    zeilen.sort(key=lambda z: (z["ex"], str(z["name"]).lower()))
    fehlend.sort(key=lambda z: str(z["name"]).lower())
    return {"von": von, "bis": bis, "zeilen": zeilen, "fehlend": fehlend, "luecke": verlauf_luecke(depot, von)}


def verlauf_luecke(depot, von):
    """Erstes gespeichertes Umschichtungsdatum, wenn aeltere Laeufe schon abgeschnitten sind (es bleiben nur
    die letzten 30) und der Pruefzeitraum davor beginnt - Werte, die davor verkauft wurden, fehlen dann."""
    laeufe = depot.get("laeufe") or []
    erster = _datum(laeufe[0].get("datum")) if laeufe else None
    start = _datum(depot.get("start"))
    if len(laeufe) >= 30 and erster and erster > von and (start is None or erster > start):
        return erster
    return None


def buchen(gespeichert, ergebnis, zeilen, basis_signatur, signatur, zeitpunkt):
    """Neuer Stand mit den Dividenden in der Kasse (und dem alten als "vorher" fuer Rueckgaengig) oder None,
    wenn sich der gespeicherte Stand seit dem Pruefen geaendert hat. zeilen: (ggf. von Hand geaenderte)
    Zeilen mit "betrag" in Euro; Betrag 0 zaehlt nicht."""
    if signatur(gespeichert) != basis_signatur:
        return None
    gebucht = [dict(z, betrag=round(float(z.get("betrag") or 0), 2)) for z in zeilen
               if _zahl(z.get("betrag")) and float(z["betrag"]) > 0]
    summe = round(sum(z["betrag"] for z in gebucht), 2)
    vorher = {k: v for k, v in (gespeichert or {}).items() if k != "vorher"}
    neu = dict(vorher)
    neu["kasse"] = round(float(vorher.get("kasse") or 0) + summe, 2)
    neu["wert"] = round(float(vorher.get("wert") or 0) + summe, 2)
    neu["dividenden_bis"] = ergebnis["bis"].isoformat() if hasattr(ergebnis["bis"], "isoformat") else ergebnis["bis"]
    buchung = {"zeit": zeitpunkt, "von": str(ergebnis["von"]), "bis": neu["dividenden_bis"], "summe": summe,
               "zeilen": [{k: z.get(k) for k in ("id", "name", "ex", "stueck", "je", "waehrung", "betrag")}
                          for z in gebucht]}
    neu["dividenden"] = (list(vorher.get("dividenden") or []) + [buchung])[-MAX_BUCHUNGEN:]
    neu["vorher"] = vorher
    return neu


def summe_gebucht(depot):
    """Alle bisher gebuchten Dividenden in Euro."""
    return round(sum(float(b.get("summe") or 0) for b in depot.get("dividenden") or []), 2)
