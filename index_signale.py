"""Index-Signale - Rechenkern (ohne Streamlit): EMA/SMA 50/100/200 je Zeitrahmen, Signal-Matrix, Ziele und
Kursmarken (Gaps, Fibonacci, Hochs/Tiefs, Pivots, eigene Marken) fuer die grossen Aktienindizes.

Daten: Yahoo Finance Chart-API (Cash-Index, kein Future/CFD). 15 Min und 1 Std direkt (Yahoo liefert 60 bzw. 730
Tage), 30 Min aus 15 Min, 4 Std aus 1 Std (Buendel ab Handelsbeginn, wie TradingView), Woche und Monat aus
Tageskerzen. Nur ABGESCHLOSSENE Kerzen gehen in die Linien und die Wertung ein; die laufende Kerze liefert nur den
aktuellen Kurs (fuer Abstaende und Ziele). So springt ein Signal nicht nachtraeglich um.

Wertung je Zeitrahmen (angelehnt an TradingView "Technical Ratings", -1 .. +1): je Linie +1 (Schluss darueber),
-1 (darunter); je Linienart Reihenfolge 50>100>200 +1, 50<100<200 -1, sonst 0; je Linienart 50 ueber/unter 200
+1/-1. Mittelwert der vorhandenen Stimmen. Stufen: >=0,5 stark bullisch, >=0,1 bullisch, >-0,1 neutral,
>-0,5 baerisch, sonst stark baerisch. Gesamtwertung: gewichteter Mittelwert (hoehere Zeitrahmen zaehlen mehr).
Keine Anlageberatung - reine Rechenhilfe.
"""
import datetime
import math
import uuid
from zoneinfo import ZoneInfo

import numpy as np

import gap_analyzer as G
import index_indikatoren as IND
import ti_technik as T

# Symbol -> (Kurzname, Anzeigename, Zeitzone, Handelsbeginn, Handelsende)
INDIZES = {
    "^GDAXI": ("DAX", "DAX 40", "Europe/Berlin", (9, 0), (17, 30)),
    "^MDAXI": ("MDAX", "MDAX", "Europe/Berlin", (9, 0), (17, 30)),
    "^STOXX50E": ("ES50", "Euro Stoxx 50", "Europe/Berlin", (9, 0), (17, 30)),
    "^GSPC": ("SPX", "S&P 500", "America/New_York", (9, 30), (16, 0)),
    "^NDX": ("NDX", "Nasdaq 100", "America/New_York", (9, 30), (16, 0)),
    "^DJI": ("DJI", "Dow Jones", "America/New_York", (9, 30), (16, 0)),
    "^N225": ("NIK", "Nikkei 225", "Asia/Tokyo", (9, 0), (15, 30)),
}
ZEITRAHMEN = {"15m": "15 Min", "30m": "30 Min", "1h": "1 Std", "4h": "4 Std", "1d": "Tag", "1wk": "Woche",
              "1mo": "Monat"}
GEWICHT = {"15m": 1, "30m": 1, "1h": 1, "4h": 2, "1d": 3, "1wk": 3, "1mo": 2}
PERIODEN = (50, 100, 200)
ARTEN = ("EMA", "SMA")
STUFEN = [(0.5, "Stark bullisch", "sb"), (0.1, "Bullisch", "b"), (-0.1 + 1e-12, "Neutral", "n"),
          (-0.5 + 1e-12, "Bärisch", "s")]
KREUZ_FRISCH = 10          # Kerzen: so lange gilt ein Golden/Death Cross als "frisch"
STEIGUNG_KERZEN = 10       # Steigung der Linie = Veraenderung ueber so viele Kerzen
EINGESCHWUNGEN = 3         # EMA gilt erst ab 3 x Periode Kerzen als eingeschwungen
FIB_STUFEN = (0.0, 0.236, 0.382, 0.5, 0.618, 0.764, 1.0)
FIB_ZIELE = (1.272, 1.618)
YAHOO = "https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}
ABRUFE = {"15m": {"interval": "15m", "range": "60d"}, "1h": {"interval": "60m", "range": "730d"},
          "1d": {"interval": "1d", "period1": "0"}}
TAGES_PUFFER_MIN = 20      # Tageskerze gilt erst 20 Min nach Handelsschluss als fertig (verzoegerte Schlusskurse)


# ---------------------------------------------------------------------------------------------------- Format
def de(x, n=2):
    """Deutsche Zahl: 28298.5 -> '28.298,50'."""
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x, n=2, vz=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    return (f"{x:+.{n}f}" if vz else f"{x:.{n}f}").replace(".", ",") + " %"


def stufe(wert):
    """Wertung (-1..1) -> (Text, Kuerzel)."""
    if wert is None:
        return "Keine Daten", "x"
    for grenze, text, k in STUFEN:
        if wert >= grenze:
            return text, k
    return "Stark bärisch", "ss"


def _sitzung(symbol):
    _, _, tz, auf, zu = INDIZES[symbol]
    return ZoneInfo(tz), datetime.time(*auf), datetime.time(*zu)


# ---------------------------------------------------------------------------------------------------- Kerzen
def yahoo_parsen(antwort, symbol, art, jetzt):
    """Yahoo-Antwort -> {"kerzen": abgeschlossene [[iso_lokal, o, h, l, c]], "kurs", "kurs_zeit", "laufend"}.
    art: "15m"/"1h" (Intraday, nur Handelszeit) oder "1d"."""
    tz, auf, zu = _sitzung(symbol)
    d = antwort["chart"]["result"][0]
    ts, q = d.get("timestamp") or [], d["indicators"]["quote"][0]
    meta = d.get("meta") or {}
    minuten = {"15m": 15, "1h": 60}.get(art)
    jetzt_l = jetzt.astimezone(tz)
    aus, laufend, letzter = [], None, None
    for i, t in enumerate(ts):
        try:
            o, h, lo, c = (float(q[k][i]) for k in ("open", "high", "low", "close"))
        except (TypeError, ValueError, KeyError, IndexError):
            continue
        if not all(math.isfinite(v) and v > 0 for v in (o, h, lo, c)):
            continue
        h, lo = max(h, o, c), min(lo, o, c)
        lokal = datetime.datetime.fromtimestamp(int(t), tz)
        if minuten:
            if lokal.weekday() >= 5 or not auf <= lokal.time() < zu:
                continue
            beginn = datetime.datetime.combine(lokal.date(), auf, tz)       # auf das Kerzenraster ab Handelsbeginn
            lokal = beginn + datetime.timedelta(minutes=(lokal - beginn).total_seconds() // 60 // minuten * minuten)
            ende = min(lokal + datetime.timedelta(minutes=minuten), datetime.datetime.combine(lokal.date(), zu, tz))
            kerze = [lokal.strftime("%Y-%m-%dT%H:%M"), o, h, lo, c]
            fertig = ende <= jetzt_l
        else:
            kerze = [lokal.date().isoformat(), o, h, lo, c]
            schluss = datetime.datetime.combine(lokal.date(), zu, tz) + datetime.timedelta(minutes=TAGES_PUFFER_MIN)
            fertig = lokal.date() < jetzt_l.date() or jetzt_l >= schluss
        vorige = laufend or (aus[-1] if aus else None)
        if vorige and vorige[0] == kerze[0]:            # gleiche Kerze nochmals (Live-Zeile) -> zusammenfassen
            kerze = [kerze[0], vorige[1], max(vorige[2], h), min(vorige[3], lo), c]
            if laufend is None:
                aus.pop()
        if fertig:
            aus.append(kerze)
            laufend = None
        else:
            laufend = kerze
        letzter = (c, lokal)
    kurs = meta.get("regularMarketPrice")
    kurs_zeit = meta.get("regularMarketTime")
    try:
        kurs = float(kurs)
        kurs_zeit = datetime.datetime.fromtimestamp(int(kurs_zeit), tz)
    except (TypeError, ValueError):
        kurs, kurs_zeit = (letzter if letzter else (None, None))
    return {"kerzen": aus, "kurs": kurs, "kurs_zeit": kurs_zeit, "laufend": laufend}


def abrufen(symbol, get, jetzt=None):
    """Alle Rohdaten eines Index (3 Abrufe). -> {"15m": {...}, "1h": {...}, "1d": {...}, "fehler": [..]}"""
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    aus, fehler = {}, []
    for art, params in ABRUFE.items():
        p = dict(params)
        if "period1" in p:
            p["period2"] = str(int(jetzt.timestamp()) + 86400)
        p["includePrePost"] = "false"
        ergebnis, grund = None, None
        for host in ("query1", "query2"):
            try:
                r = get(YAHOO.format(host=host, symbol=symbol), params=p, headers=HEADERS, timeout=20)
                if getattr(r, "status_code", 200) != 200:
                    grund = f"HTTP {r.status_code}"
                    continue
                ergebnis = yahoo_parsen(r.json(), symbol, art, jetzt)
                if ergebnis["kerzen"]:
                    break
                grund = "keine Kerzen"
            except Exception as ex:          # Netz, JSON, Format
                grund = type(ex).__name__
                ergebnis = None
        if ergebnis and ergebnis["kerzen"]:
            aus[art] = ergebnis
        else:
            fehler.append(f"{ZEITRAHMEN.get(art, art)}: {grund or 'keine Daten'}")
    aus["fehler"] = fehler
    return aus


def buendeln(kerzen, minuten, symbol, jetzt=None, laufend=None):
    """Intraday-Kerzen zu groesseren Kerzen ab Handelsbeginn (z. B. 15 -> 30 Min, 60 -> 240 Min).
    Ein Rest unter der halben Laenge am Handelsende wird dem letzten Buendel zugeschlagen (DAX 4 Std:
    9:00-13:00 und 13:00-17:30). Nur vollstaendige Buendel (Ende <= jetzt). -> [[iso, o, h, l, c]]"""
    tz, auf, zu = _sitzung(symbol)
    sitzung = (zu.hour * 60 + zu.minute) - (auf.hour * 60 + auf.minute)
    voll, rest = divmod(sitzung, minuten)
    letzte_nr = voll - 1 if 0 < rest < minuten / 2 and voll else voll - (0 if rest else 1)
    alle = list(kerzen) + ([laufend] if laufend else [])
    aus, schl, unvollstaendig = [], None, None
    for k in alle:
        t = datetime.datetime.fromisoformat(k[0]).replace(tzinfo=tz)
        start_tag = datetime.datetime.combine(t.date(), auf, tz)
        nr = min(int((t - start_tag).total_seconds() // 60 // minuten), max(letzte_nr, 0))
        s = (t.date(), nr)
        if s != schl:
            beginn = start_tag + datetime.timedelta(minutes=nr * minuten)
            aus.append([beginn.strftime("%Y-%m-%dT%H:%M"), k[1], k[2], k[3], k[4]])
            schl = s
        else:
            a = aus[-1]
            a[2], a[3], a[4] = max(a[2], k[2]), min(a[3], k[3]), k[4]
        if laufend is not None and k is laufend:
            unvollstaendig = s
    if not aus:
        return aus
    t = datetime.datetime.fromisoformat(aus[-1][0]).replace(tzinfo=tz)
    start_tag = datetime.datetime.combine(t.date(), auf, tz)
    nr = int((t - start_tag).total_seconds() // 60 // minuten)
    schluss = datetime.datetime.combine(t.date(), zu, tz)
    ende = schluss if nr >= letzte_nr else min(t + datetime.timedelta(minutes=minuten), schluss)
    jetzt_l = (jetzt or datetime.datetime.now(datetime.timezone.utc)).astimezone(tz)
    if ende > jetzt_l or unvollstaendig == (t.date(), nr):
        aus.pop()
    return aus


def _periodenende(d, art, zu, tz):
    """Handelsschluss des letzten Werktags der Woche/des Monats, in der/dem der Tag d liegt."""
    if art == "1wk":
        letzter = d + datetime.timedelta(days=4 - d.weekday())
    else:
        nxt = (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        letzter = nxt - datetime.timedelta(days=1)
        while letzter.weekday() >= 5:
            letzter -= datetime.timedelta(days=1)
    return datetime.datetime.combine(letzter, zu, tz) + datetime.timedelta(minutes=TAGES_PUFFER_MIN)


def verdichten(tageskerzen, art, symbol, jetzt=None):
    """Tageskerzen -> Wochen-/Monatskerzen; die laufende Woche/der laufende Monat faellt weg.
    Datum = erster Handelstag der Periode."""
    tz, _, zu = _sitzung(symbol)
    aus, schl, letzter_tag = [], None, None
    for k in tageskerzen:
        d = datetime.date.fromisoformat(k[0][:10])
        s = d.isocalendar()[:2] if art == "1wk" else (d.year, d.month)
        if s != schl:
            aus.append([d.isoformat(), k[1], k[2], k[3], k[4]])
            schl = s
        else:
            a = aus[-1]
            a[2], a[3], a[4] = max(a[2], k[2]), min(a[3], k[3]), k[4]
        letzter_tag = d
    jetzt_l = (jetzt or datetime.datetime.now(datetime.timezone.utc)).astimezone(tz)
    if aus and jetzt_l < _periodenende(letzter_tag, art, zu, tz):
        aus.pop()
    return aus


def tage_ergaenzen(tage, laufend, h1, symbol, jetzt=None):
    """Yahoo meldet den Tagesschluss manchmal erst Stunden spaeter (Kerze ohne Kurse). Fehlende juengste Tage
    werden aus den 1-Std-Kerzen gebildet. -> (abgeschlossene Tageskerzen, laufende Tageskerze oder None)"""
    if not h1:
        return list(tage), laufend
    tz, _, zu = _sitzung(symbol)
    jetzt_l = (jetzt or datetime.datetime.now(datetime.timezone.utc)).astimezone(tz)
    letzter = tage[-1][0] if tage else ""
    std = h1["kerzen"] + ([h1["laufend"]] if h1.get("laufend") else [])
    neu = {}
    for k in std:
        d = k[0][:10]
        if d <= letzter:
            continue
        if d not in neu:
            neu[d] = [d, k[1], k[2], k[3], k[4]]
        else:
            a = neu[d]
            a[2], a[3], a[4] = max(a[2], k[2]), min(a[3], k[3]), k[4]
    aus = list(tage)
    for d in sorted(neu):
        schluss = datetime.datetime.combine(datetime.date.fromisoformat(d), zu, tz) + \
            datetime.timedelta(minutes=TAGES_PUFFER_MIN)
        if d < jetzt_l.date().isoformat() or jetzt_l >= schluss:
            aus.append(neu[d])
            laufend = None
        else:
            laufend = neu[d]
    return aus, laufend


def alle_zeitrahmen(roh, symbol, jetzt=None):
    """Rohdaten aus abrufen() -> {zeitrahmen: abgeschlossene Kerzen}."""
    aus = {}
    m15, h1, t1 = roh.get("15m"), roh.get("1h"), roh.get("1d")
    if m15:
        aus["15m"] = m15["kerzen"]
        aus["30m"] = buendeln(m15["kerzen"], 30, symbol, jetzt, m15.get("laufend"))
    if h1:
        aus["1h"] = h1["kerzen"]
        aus["4h"] = buendeln(h1["kerzen"], 240, symbol, jetzt, h1.get("laufend"))
    if t1:
        tage, laufend = tage_ergaenzen(t1["kerzen"], t1.get("laufend"), h1, symbol, jetzt)
        aus["1d"] = tage
        tage = tage + ([laufend] if laufend else [])
        aus["1wk"] = verdichten(tage, "1wk", symbol, jetzt)
        aus["1mo"] = verdichten(tage, "1mo", symbol, jetzt)
    return aus


def aktueller_kurs(roh):
    """Juengster Kurs (auch aus der laufenden Kerze) -> (kurs, zeit) oder (None, None)."""
    beste = (None, None)
    for art in ("15m", "1h", "1d"):
        e = roh.get(art)
        if e and e.get("kurs") and e.get("kurs_zeit"):
            if beste[1] is None or e["kurs_zeit"] > beste[1]:
                beste = (e["kurs"], e["kurs_zeit"])
    return beste


# ---------------------------------------------------------------------------------------------------- Linien
def _linie(c, art, n):
    return T.ema(c, n) if art == "EMA" else T.sma(c, n)


def _f(x):
    return float(x) if x is not None and np.isfinite(x) else None


def analysieren(kerzen, kurs=None):
    """Ein Zeitrahmen. kerzen: abgeschlossen, aufsteigend; kurs: aktueller Kurs (sonst letzter Schluss).
    -> dict mit linien, kreuz, ordnung, stimmen, wertung, stufe, ziele, saetze."""
    c = np.array([k[4] for k in kerzen], float)
    n = len(c)
    schluss = float(c[-1]) if n else None
    kurs = kurs or schluss
    aus = {"kerzen": n, "schluss": schluss, "kurs": kurs, "zeit": kerzen[-1][0] if n else None, "linien": {},
           "kreuz": {}, "ordnung": {}, "stimmen": [], "wertung": None}
    if not n:
        aus["stufe"], aus["stufe_k"] = stufe(None)
        aus["ziele"] = {"oben": [], "unten": []}
        aus["saetze"] = ["Keine Kerzen verfügbar."]
        return aus
    reihen = {}
    for art in ARTEN:
        for p in PERIODEN:
            r = _linie(c, art, p)
            reihen[(art, p)] = r
            w = _f(r[-1])
            if w is None:
                aus["linien"][(art, p)] = {"wert": None, "grund": f"zu wenig Historie ({n} von {p} Kerzen)"}
                continue
            alt = _f(r[-1 - STEIGUNG_KERZEN]) if n > STEIGUNG_KERZEN + p - 1 else None
            aus["linien"][(art, p)] = {
                "wert": w, "abstand_pct": (kurs / w - 1) * 100, "ueber": schluss > w,
                "steigung_pct": (w / alt - 1) * 100 if alt else None,
                "eingeschwungen": art == "SMA" or n >= EINGESCHWUNGEN * p}
            aus["stimmen"].append((f"Schluss {'über' if schluss > w else 'unter'} {art} {p}",
                                   1 if schluss > w else (-1 if schluss < w else 0)))
        w50, w100, w200 = (aus["linien"][(art, p)]["wert"] for p in PERIODEN)
        if None not in (w50, w100, w200):
            if w50 > w100 > w200:
                aus["ordnung"][art] = "auf"
                aus["stimmen"].append((f"{art} 50 > 100 > 200", 1))
            elif w50 < w100 < w200:
                aus["ordnung"][art] = "ab"
                aus["stimmen"].append((f"{art} 50 < 100 < 200", -1))
            else:
                aus["ordnung"][art] = "gemischt"
                aus["stimmen"].append((f"{art}-Linien gemischt", 0))
        if None not in (w50, w200):
            d = reihen[(art, 50)] - reihen[(art, 200)]
            ok = np.isfinite(d)
            vz = np.sign(d[ok])
            seit = None
            for i in range(len(vz) - 1, 0, -1):
                if vz[i] != vz[i - 1] and vz[i] != 0:
                    seit = len(vz) - 1 - i
                    break
            gold = w50 > w200
            aus["kreuz"][art] = {"art": "golden" if gold else "death", "vor": seit,
                                 "frisch": seit is not None and seit <= KREUZ_FRISCH}
            aus["stimmen"].append((f"{art} 50 {'über' if gold else 'unter'} {art} 200", 1 if gold else -1))
    if aus["stimmen"]:
        aus["wertung"] = sum(s for _, s in aus["stimmen"]) / len(aus["stimmen"])
    aus["stufe"], aus["stufe_k"] = stufe(aus["wertung"])
    aus["ziele"] = linien_ziele(aus["linien"], kurs)
    aus["saetze"] = saetze(aus)
    return aus


def linien_ziele(linien, kurs, n=3):
    """Naechste Linien ueber/unter dem Kurs -> {"oben": [(name, wert, abstand_pct)], "unten": [...]}"""
    ob, un = [], []
    for (art, p), l in linien.items():
        if l.get("wert") is None:
            continue
        e = (f"{art} {p}", l["wert"], (l["wert"] / kurs - 1) * 100)
        (ob if l["wert"] > kurs else un).append(e)
    ob.sort(key=lambda x: x[1])
    un.sort(key=lambda x: -x[1])
    return {"oben": ob[:n], "unten": un[:n]}


def saetze(a):
    """Klartext zu einem Zeitrahmen (Ziele, Kreuz, Ordnung)."""
    aus = []
    da = [l for l in a["linien"].values() if l.get("wert") is not None]
    ueber = sum(1 for l in da if l["ueber"])
    if da:
        if ueber == len(da):
            aus.append(f"Schluss über allen {len(da)} Linien.")
        elif ueber == 0:
            aus.append(f"Schluss unter allen {len(da)} Linien.")
        else:
            aus.append(f"Schluss über {ueber} von {len(da)} Linien.")
    z = a["ziele"]
    if z["oben"]:
        n, w, p = z["oben"][0]
        aus.append(f"Nächstes Ziel nach oben: {n} bei {de(w)} ({pct(p)}).")
    else:
        aus.append("Über allen Linien – kein Linienziel nach oben.")
    if z["unten"]:
        n, w, p = z["unten"][0]
        aus.append(f"Nächste Unterstützung: {n} bei {de(w)} ({pct(p)}).")
    else:
        aus.append("Unter allen Linien – keine Linien-Unterstützung darunter.")
    for art, k in a["kreuz"].items():
        name = "Golden Cross" if k["art"] == "golden" else "Death Cross"
        if k["frisch"]:
            aus.append(f"Frisches {name} ({art} 50/200) vor {k['vor']} Kerzen.")
    for art, o in a["ordnung"].items():
        if o == "auf":
            aus.append(f"{art} 50 > 100 > 200: Aufwärtstrend-Ordnung.")
        elif o == "ab":
            aus.append(f"{art} 50 < 100 < 200: Abwärtstrend-Ordnung.")
    return aus


def gesamt(analysen):
    """Gewichtete Gesamtwertung ueber alle Zeitrahmen -> (wertung, text, kuerzel)."""
    s = g = 0.0
    for tf, a in analysen.items():
        if a and a.get("wertung") is not None:
            s += GEWICHT[tf] * a["wertung"]
            g += GEWICHT[tf]
    w = s / g if g else None
    t, k = stufe(w)
    return w, t, k


def index_analyse(roh, symbol, jetzt=None):
    """Rohdaten -> {"kurs", "kurs_zeit", "kerzen": {tf: [...]}, "analysen": {tf: dict}, "gesamt": (...), "fehler"}"""
    kurs, zeit = aktueller_kurs(roh)
    tfs = alle_zeitrahmen(roh, symbol, jetzt)
    analysen = {tf: analysieren(tfs[tf], kurs) if tfs.get(tf) else None for tf in ZEITRAHMEN}
    if kurs is None:
        for a in analysen.values():
            if a and a["schluss"]:
                kurs = a["schluss"]
    indikatoren = {tf: IND.auswerten(tfs[tf]) if tfs.get(tf) else None for tf in ZEITRAHMEN}
    tage = tfs.get("1d") or []
    ath, ath_datum, ath_pct = IND.ath_abstand(tage, kurs)
    return {"symbol": symbol, "kurs": kurs, "kurs_zeit": zeit, "kerzen": tfs, "analysen": analysen,
            "indikatoren": indikatoren, "muster": IND.muster(tage) if tage else [],
            "ath": ath, "ath_datum": ath_datum, "ath_pct": ath_pct,
            "gesamt": gesamt(analysen), "fehler": list(roh.get("fehler") or [])}


QUELLEN = {"beides": "Linien + Indikatoren", "linien": "Nur Linien (EMA/SMA)", "ind": "Nur Indikatoren"}


def kombi(w_linien, w_ind, quelle="beides"):
    """Wertung eines Zeitrahmens aus Linien- und Indikator-Wertung (gleich gewichtet)."""
    if quelle == "linien":
        return w_linien
    if quelle == "ind":
        return w_ind
    teile = [w for w in (w_linien, w_ind) if w is not None]
    return sum(teile) / len(teile) if teile else None


# ---------------------------------------------------------------------------------------------------- Marken
def fib_auto(tageskerzen, fenster=120):
    """Letzte grosse Bewegung im Fenster (Tage): hoechstes Hoch und tiefstes Tief.
    -> {"tief", "tief_datum", "hoch", "hoch_datum", "richtung": "auf"/"ab"} oder None"""
    k = tageskerzen[-fenster:] if fenster else tageskerzen
    if len(k) < 5:
        return None
    ih = max(range(len(k)), key=lambda i: k[i][2])
    il = min(range(len(k)), key=lambda i: k[i][3])
    if k[ih][2] <= k[il][3]:
        return None
    return {"tief": k[il][3], "tief_datum": k[il][0][:10], "hoch": k[ih][2], "hoch_datum": k[ih][0][:10],
            "richtung": "auf" if il < ih else "ab"}


def fib_stufen(tief, hoch, richtung="auf", name="Fib", ziele=True):
    """Retracement-Stufen. richtung "auf" (Tief -> Hoch): Korrekturziele von oben (100 % = Hoch, 0 % = Tief ...
    gemessen vom Hoch nach unten); "ab" (Hoch -> Tief): Erholungsziele vom Tief nach oben.
    -> [{"name", "wert", "stufe"}] (Stufe in %, 0 % = Ausgangspunkt der Bewegung)."""
    tief, hoch = float(tief), float(hoch)
    if hoch <= tief:
        return []
    spanne = hoch - tief
    aus = []
    wort = "Korrektur" if richtung == "auf" else "Erholung"
    for s in FIB_STUFEN + (FIB_ZIELE if ziele else ()):
        if richtung == "auf":
            wert = hoch - s * spanne if s <= 1 else hoch + (s - 1) * spanne
            text = f"{s * 100:.1f} % {wort}" if s <= 1 else f"{s * 100:.1f} % Ziel"
        else:
            wert = tief + s * spanne if s <= 1 else tief - (s - 1) * spanne
            text = f"{s * 100:.1f} % {wort}" if s <= 1 else f"{s * 100:.1f} % Ziel"
        if s == 0:
            text = "0 % Hoch" if richtung == "auf" else "0 % Tief"
        elif s == 1:
            text = "100 % Tief" if richtung == "auf" else "100 % Hoch"
        aus.append({"name": f"{text.replace('.0 %', ' %').replace('.', ',')} ({name})", "wert": wert,
                    "stufe": s})
    return aus


def pivots(vortag):
    """Klassische Pivot-Punkte aus der Vortageskerze [d, o, h, l, c]."""
    _, _, h, lo, c = vortag[:5]
    p = (h + lo + c) / 3
    return {"P": p, "R1": 2 * p - lo, "S1": 2 * p - h, "R2": p + (h - lo), "S2": p - (h - lo),
            "R3": h + 2 * (p - lo), "S3": lo - 2 * (h - p)}


def _datum_de(iso):
    d = datetime.date.fromisoformat(iso[:10])
    monate = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]
    return f"{d.day}. {monate[d.month - 1]} {d.year}"


def marken(ia, auswahl=None, eigene=(), fibs=(), fib_fenster=120, linien_tf=("4h", "1d", "1wk")):
    """Alle Kursmarken eines Index -> [{"name", "wert", "art", "abstand_pct", "seite"}], absteigend nach Wert.
    art: linie | gap | fib | hochtief | pivot | muster | eigene. auswahl: Menge der arten (None = alle)."""
    kurs = ia["kurs"]
    tage = ia["kerzen"].get("1d") or []
    aus = []

    def neu(name, wert, art):
        if wert is None or not math.isfinite(wert) or wert <= 0:
            return
        if auswahl is not None and art not in auswahl:
            return
        aus.append({"name": name, "wert": float(wert), "art": art})

    for tf in linien_tf:
        a = ia["analysen"].get(tf)
        if not a:
            continue
        for (art, p), l in a["linien"].items():
            neu(f"{art} {p} / {ZEITRAHMEN[tf]}", l.get("wert"), "linie")
        i = (ia.get("indikatoren") or {}).get(tf) or {}
        neu(f"SMA 20 / {ZEITRAHMEN[tf]}", (i.get("werte") or {}).get("sma20"), "linie")
    for m in ia.get("muster") or ():
        neu(m["name"], m["wert"], "muster")
        if not m["ex"]:
            neu(f"Nackenlinie {m['name']}", m["nacken"], "muster")
    if tage:
        ath = max(tage, key=lambda k: k[2])
        neu(f"Allzeithoch {_datum_de(ath[0])}", ath[2], "hochtief")
        jahr = datetime.date.fromisoformat(tage[-1][0][:10]).year
        vorjahr = [k for k in tage if k[0][:4] == str(jahr - 1)]
        if vorjahr:
            neu(f"JSK {jahr - 1}", vorjahr[-1][4], "hochtief")
        letzte = tage[-1]
        neu(f"Vortag Hoch ({_datum_de(letzte[0])})", letzte[2], "hochtief")
        neu(f"Vortag Tief ({_datum_de(letzte[0])})", letzte[3], "hochtief")
        neu("Vortag Schluss", letzte[4], "hochtief")
        for tf, wort in (("1wk", "Vorwoche"), ("1mo", "Vormonat")):
            k = ia["kerzen"].get(tf) or []
            if k:
                neu(f"{wort} Hoch", k[-1][2], "hochtief")
                neu(f"{wort} Tief", k[-1][3], "hochtief")
        j = tage[-252:]
        neu("52-Wochen-Hoch", max(k[2] for k in j), "hochtief")
        neu("52-Wochen-Tief", min(k[3] for k in j), "hochtief")
        for name, w in pivots(letzte).items():
            neu(f"Pivot {name} (Tag)", w, "pivot")
        geprueft, _ = G.kerzen_pruefen([k for k in tage if k[0] >= "2015-01-01"])
        kurz = INDIZES.get(ia["symbol"], ("?",))[0]
        for g in G.erkennen(geprueft, kurz, "hl"):
            if g["status"] == "geschlossen":
                continue
            teil = " (teilw.)" if g["status"] == "teilweise" else ""
            pfeil = "Gap Up" if g["typ"] == "up" else "Gap Down"
            nah = g["offen_oben"] if g["typ"] == "up" else g["offen_unten"]
            if kurs and g["offen_unten"] <= kurs <= g["offen_oben"]:
                nah = g["offen_oben"] if g["typ"] == "down" else g["offen_unten"]
            neu(f"{pfeil} {_datum_de(g['datum'])}{teil}", nah, "gap")
        auto = fib_auto(tage, fib_fenster)
        if auto:
            for s in fib_stufen(auto["tief"], auto["hoch"], auto["richtung"], "auto"):
                neu(s["name"], s["wert"], "fib")
    for f in fibs or ():
        for s in fib_stufen(f["tief"], f["hoch"], f.get("richtung", "auf"), f.get("name") or "eigen"):
            neu(s["name"], s["wert"], "fib")
    for m in eigene or ():
        neu(m.get("name") or "Eigene Marke", m.get("kurs"), "eigene")
    for m in aus:
        m["abstand_pct"] = (m["wert"] / kurs - 1) * 100 if kurs else None
        m["seite"] = "oben" if kurs and m["wert"] > kurs else "unten"
    aus.sort(key=lambda m: -m["wert"])
    return aus


def buendeln_gleiche(marken_liste, toleranz_pct=0.03):
    """Marken mit (fast) gleichem Kurs zu einer Zeile zusammenfassen ("Allzeithoch · Vormonat Hoch").
    Erwartet eine absteigend sortierte Liste; die Art der ersten Marke bleibt."""
    aus = []
    for m in marken_liste:
        if aus and abs(aus[-1]["wert"] / m["wert"] - 1) * 100 <= toleranz_pct:
            a = aus[-1]
            if m["name"] not in a["name"]:
                a["name"] = f"{a['name']} · {m['name']}"
            a.setdefault("arten", {a["art"]}).add(m["art"])
            continue
        aus.append(dict(m))
    return aus


def naechste(marken_liste, n=3):
    """Je n naechste Marken ueber und unter dem Kurs -> (oben aufsteigend, unten absteigend)."""
    ob = sorted([m for m in marken_liste if m["seite"] == "oben"], key=lambda m: m["wert"])[:n]
    un = sorted([m for m in marken_liste if m["seite"] == "unten"], key=lambda m: -m["wert"])[:n]
    return ob, un


def zusammenfassung(ia, marken_liste):
    """Kurzer Text fuer die Kopfkarte eines Index."""
    w, t, _ = ia["gesamt"]
    an = ia["analysen"]
    kurz = [tf for tf in ("15m", "30m", "1h") if an.get(tf) and an[tf]["wertung"] is not None]
    lang = [tf for tf in ("1d", "1wk", "1mo") if an.get(tf) and an[tf]["wertung"] is not None]
    aus = [f"Gesamtbild: {t}" + (f" ({w:+.2f})".replace(".", ",") if w is not None else "") + "."]
    if kurz and lang:
        k = sum(an[tf]["wertung"] for tf in kurz) / len(kurz)
        l_ = sum(an[tf]["wertung"] for tf in lang) / len(lang)
        if k > 0.1 and l_ > 0.1:
            aus.append("Kurz- und langfristig gleichgerichtet aufwärts.")
        elif k < -0.1 and l_ < -0.1:
            aus.append("Kurz- und langfristig gleichgerichtet abwärts.")
        elif k < -0.1 < 0.1 < l_:
            aus.append("Langfristig aufwärts, kurzfristig Rücksetzer.")
        elif l_ < -0.1 < 0.1 < k:
            aus.append("Langfristig abwärts, kurzfristig Erholung.")
        else:
            aus.append("Zeitrahmen uneinheitlich.")
    ob, un = naechste(marken_liste, 1)
    if ob:
        aus.append(f"Nächster Widerstand: {ob[0]['name']} {de(ob[0]['wert'])} ({pct(ob[0]['abstand_pct'])}).")
    if un:
        aus.append(f"Nächste Unterstützung: {un[0]['name']} {de(un[0]['wert'])} ({pct(un[0]['abstand_pct'])}).")
    return " ".join(aus)


# ---------------------------------------------------------------------------------------------------- Eigene Daten
def leer():
    return {"marken": {}, "fibs": {}}


def normalisieren(daten):
    d = daten if isinstance(daten, dict) else {}
    aus = leer()
    for feld in ("marken", "fibs"):
        roh = d.get(feld) if isinstance(d.get(feld), dict) else {}
        for sym, liste in roh.items():
            if sym in INDIZES and isinstance(liste, list):
                aus[feld][sym] = [x for x in liste if isinstance(x, dict) and x.get("id")]
    return aus


def _zahl(x):
    try:
        v = float(str(x).replace(" ", "").replace(".", "").replace(",", ".")) if isinstance(x, str) else float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def marke_hinzufuegen(daten, symbol, name, kurs):
    """-> (daten, fehler)."""
    d = normalisieren(daten)
    k = _zahl(kurs)
    name = str(name or "").strip()[:60]
    if symbol not in INDIZES:
        return d, "Unbekannter Index."
    if not name:
        return d, "Bitte einen Namen eingeben."
    if k is None:
        return d, "Bitte einen gültigen Kurs eingeben."
    d["marken"].setdefault(symbol, []).append({"id": uuid.uuid4().hex[:10], "name": name, "kurs": k})
    return d, None


def fib_hinzufuegen(daten, symbol, name, tief, hoch, richtung="auf"):
    d = normalisieren(daten)
    t, h = _zahl(tief), _zahl(hoch)
    if symbol not in INDIZES:
        return d, "Unbekannter Index."
    if t is None or h is None:
        return d, "Bitte Tief und Hoch als gültige Kurse eingeben."
    if h <= t:
        return d, "Das Hoch muss über dem Tief liegen."
    if richtung not in ("auf", "ab"):
        richtung = "auf"
    d["fibs"].setdefault(symbol, []).append({"id": uuid.uuid4().hex[:10], "name": str(name or "eigen").strip()[:40]
                                             or "eigen", "tief": t, "hoch": h, "richtung": richtung})
    return d, None


def entfernen(daten, feld, symbol, eid):
    d = normalisieren(daten)
    d[feld][symbol] = [x for x in d[feld].get(symbol, []) if x.get("id") != eid]
    if not d[feld][symbol]:
        d[feld].pop(symbol, None)
    return d
