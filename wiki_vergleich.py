"""KI_Invest_System - Vergleichslinie (ohne Streamlit): ein Vergleichswert ab dem Start des Modelldepots,
auf das Startkapital skaliert, plus Kennzahlen (Entwicklung seit Start, Vorsprung, groesster Rueckgang).

Kurse: Yahoo-Tagesschluss in Euro. Standard ist ein AUSSCHUETTENDER Welt-ETF (Schlusskurs ohne
Dividenden) - so ist er fair mit dem Modelldepot vergleichbar, das Dividenden ebenfalls nicht enthaelt.
Die thesaurierenden ETFs und der DAX (Performance-Index) enthalten Dividenden und sind damit im Vorteil.
"""
import datetime
import math

YAHOO = "https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}
# symbol -> (Anzeigename, mit Dividenden?)
VERGLEICHE = {
    "VWRL.AS": ("Welt-Aktien (FTSE All-World, ausschüttend)", False),
    "EUNL.DE": ("MSCI World (thesaurierend)", True),
    "SXR8.DE": ("S&P 500 in € (thesaurierend)", True),
    "^GDAXI": ("DAX (Performance-Index)", True),
}
STANDARD = "EUNL.DE"            # mit Dividenden, wie das Modelldepot (gebuchte Dividenden)


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def schlusskurse(antwort):
    """Yahoo-Chart-Antwort -> [(datum, schluss)] aufsteigend (Schlusskurs, nicht dividendenbereinigt)."""
    d = antwort["chart"]["result"][0]
    tz = datetime.timezone(datetime.timedelta(seconds=int((d.get("meta") or {}).get("gmtoffset") or 0)))
    ts, c = d.get("timestamp") or [], d["indicators"]["quote"][0].get("close") or []
    aus = {}
    for t, x in zip(ts, c):
        try:
            x = float(x)
        except (TypeError, ValueError):
            continue
        if math.isfinite(x) and x > 0:
            aus[datetime.datetime.fromtimestamp(int(t), tz).date()] = x
    return sorted(aus.items())


def abrufen(symbol, start, get, heute=None):
    """Schlusskurse ab einigen Tagen vor start. -> (liste, fehler)"""
    heute = heute or datetime.date.today()
    von = datetime.datetime.combine(start - datetime.timedelta(days=10), datetime.time(), datetime.timezone.utc)
    bis = datetime.datetime.combine(heute + datetime.timedelta(days=1), datetime.time(), datetime.timezone.utc)
    p = {"interval": "1d", "period1": str(int(von.timestamp())), "period2": str(int(bis.timestamp())),
         "includePrePost": "false"}
    grund = "keine Daten"
    for host in ("query1", "query2"):
        try:
            r = get(YAHOO.format(host=host, symbol=symbol), params=p, headers=HEADERS, timeout=20)
            if getattr(r, "status_code", 200) != 200:
                grund = f"HTTP {r.status_code}"
                continue
            k = schlusskurse(r.json())
            if k:
                return k, None
            grund = "keine Kurse"
        except Exception as ex:                  # Netz, JSON, Format
            grund = type(ex).__name__
    return [], grund


def skalieren(kurse, start, startwert):
    """Vergleichskurse -> [(datum, wert €)] ab start; Basis = letzter Schluss am oder vor dem Starttag
    (das Modelldepot kauft am Starttag). None, wenn es keinen Kurs bis zum Start gibt."""
    basis = [x for d, x in kurse if d <= start]
    if not basis:
        return None
    b = basis[-1]
    aus = [(start, float(startwert))]
    aus += [(d, startwert * x / b) for d, x in kurse if d > start]
    return aus


def max_rueckgang(werte):
    """Groesster Rueckgang vom Hoch in % (negativ oder 0) einer Wertreihe."""
    hoch, tief = None, 0.0
    for w in werte:
        if w is None:
            continue
        hoch = w if hoch is None else max(hoch, w)
        if hoch:
            tief = min(tief, (w / hoch - 1) * 100)
    return tief


def kennzahlen(depot_punkte, vergleich, startwert):
    """depot_punkte/vergleich: [(datum, wert)]. -> {"depot_pct", "vergleich_pct", "vorsprung_pp",
    "depot_dd", "vergleich_dd", "vergleich_bis"} (Vergleich bis zum letzten Depot-Tag, nicht weiter)."""
    if not depot_punkte or not vergleich:
        return None
    letzter_tag = depot_punkte[-1][0]
    bis = [(d, w) for d, w in vergleich if d <= letzter_tag] or vergleich[:1]
    d_pct = (depot_punkte[-1][1] / startwert - 1) * 100
    v_pct = (bis[-1][1] / startwert - 1) * 100
    return {"depot_pct": d_pct, "vergleich_pct": v_pct, "vorsprung_pp": d_pct - v_pct,
            "depot_dd": max_rueckgang([w for _, w in depot_punkte]),
            "vergleich_dd": max_rueckgang([w for _, w in bis]), "vergleich_bis": bis[-1][0]}


def depot_punkte(depot, wert_heute, heute):
    """Gespeicherte Staende des Modelldepots + heutiger Wert -> [(datum, wert)] ab Start."""
    punkte = {}
    start = _datum(depot.get("start"))
    if start:
        punkte[start] = float(depot.get("startkapital") or 100000.0)
    for d, w in depot.get("historie") or []:
        t = _datum(d)
        try:
            if t:
                punkte[t] = float(w)
        except (TypeError, ValueError):
            continue
    if wert_heute is not None and heute:
        punkte[heute] = float(wert_heute)
    return sorted(punkte.items())
