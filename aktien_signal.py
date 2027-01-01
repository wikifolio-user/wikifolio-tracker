"""Signal-Spalte fuer Aktien (KI_Invest_System) - Rechenkern ohne Streamlit.

Dieselbe Wertung wie die Ansicht "Index-Signale", angewandt auf einzelne Aktien: je Zeitrahmen (Tag, Woche,
Monat) die Linien-Wertung (EMA/SMA 50/100/200: Kurs darueber/darunter, Reihenfolge, 50 ueber 200) und die
Indikator-Wertung (MACD, RSI, WaveTrend, Squeeze-Momentum, DMI/ADX) zu gleichen Teilen, dann gewichtet
Tag 3 : Woche 3 : Monat 2. Ergebnis -1 .. +1 (angezeigt als -100 .. +100) und die Stufe wie bei den Index-Signalen.

Nur ABGESCHLOSSENE Kerzen: die laufende Tageskerze zaehlt erst 20 Min nach Handelsschluss der Heimatboerse,
Woche und Monat erst nach ihrem letzten Handelstag (so springt das Signal nicht innerhalb des Tages).

NUR INFO: Die Spalte fliesst nicht in Kauf, Verkauf oder Rangfolge ein. Backtest 2002-2026 mit 1.967 Aktien
(USA + Europa): Das Signal hatte keine Vorhersagekraft fuer den Folgemonat (Rangkorrelation -0,002), ein
Signal-Anteil von 20-50 % verschlechterte Rendite und Sharpe-Quote. Keine Anlageberatung.
"""
import datetime
import math
from zoneinfo import ZoneInfo

import index_indikatoren as IND
import index_signale as S

ZEITRAHMEN = ("1d", "1wk", "1mo")
KURZ = {"1d": "T", "1wk": "W", "1mo": "M"}
JAHRE = 21                     # Monats-EMA 200 braucht knapp 17 Jahre
SYMBOL_EMOJI = {"sb": "🟢", "b": "🟩", "n": "⬜", "s": "🟥", "ss": "🔴", "x": "–"}
PFEIL = {"sb": "▲", "b": "▲", "n": "•", "s": "▼", "ss": "▼", "x": "·"}
STANDARD_SCHLUSS = datetime.time(17, 30)


def _zone(name):
    try:
        return ZoneInfo(name)
    except Exception:
        return datetime.timezone.utc


def tageskerzen(antwort, jetzt):
    """Yahoo-Chart-Antwort (interval 1d) -> (abgeschlossene [[iso, o, h, l, c]], zeitzone, handelsschluss)."""
    d = antwort["chart"]["result"][0]
    meta = d.get("meta") or {}
    tz = _zone(meta.get("exchangeTimezoneName") or "UTC")
    zu, ende_heute = STANDARD_SCHLUSS, None
    try:
        ende = datetime.datetime.fromtimestamp(int(meta["currentTradingPeriod"]["regular"]["end"]), tz)
        zu, ende_heute = ende.time(), ende
    except (KeyError, TypeError, ValueError):
        pass
    ts, q = d.get("timestamp") or [], d["indicators"]["quote"][0]
    jetzt_l = jetzt.astimezone(tz)
    aus = []
    for i, t in enumerate(ts):
        try:
            o, h, lo, c = (float(q[k][i]) for k in ("open", "high", "low", "close"))
        except (TypeError, ValueError, KeyError, IndexError):
            continue
        if not all(math.isfinite(v) and v > 0 for v in (o, h, lo, c)):
            continue
        tag = datetime.datetime.fromtimestamp(int(t), tz).date()
        if tag >= jetzt_l.date():
            schluss = (ende_heute if ende_heute is not None and ende_heute.date() == tag
                       else datetime.datetime.combine(tag, zu, tz))
            if jetzt_l < schluss + datetime.timedelta(minutes=S.TAGES_PUFFER_MIN):
                continue                                     # laufende Tageskerze
        kerze = [tag.isoformat(), o, max(h, o, c), min(lo, o, c), c]
        if aus and aus[-1][0] == kerze[0]:
            aus[-1] = kerze
        else:
            aus.append(kerze)
    return aus, tz, zu


def verdichten(tage, art, jetzt, tz, zu):
    """Tageskerzen -> Wochen-/Monatskerzen; die noch nicht abgeschlossene Periode faellt weg."""
    aus, schl, letzter = [], None, None
    for k in tage:
        d = datetime.date.fromisoformat(k[0])
        s = d.isocalendar()[:2] if art == "1wk" else (d.year, d.month)
        if s != schl:
            aus.append([d.isoformat(), k[1], k[2], k[3], k[4]])
            schl = s
        else:
            a = aus[-1]
            a[2], a[3], a[4] = max(a[2], k[2]), min(a[3], k[3]), k[4]
        letzter = d
    if aus and jetzt.astimezone(tz) < S._periodenende(letzter, art, zu, tz):
        aus.pop()
    return aus


def bewerten(tage, jetzt, tz=datetime.timezone.utc, zu=STANDARD_SCHLUSS):
    """Abgeschlossene Tageskerzen -> {"wertung" -1..1 | None, "punkte" -100..100 | None, "stufe", "k",
    "tf": {tf: wertung}, "stand": letzter Tag, "hinweise": [..]}"""
    kerzen = {"1d": tage, "1wk": verdichten(tage, "1wk", jetzt, tz, zu),
              "1mo": verdichten(tage, "1mo", jetzt, tz, zu)}
    je_tf, hinweise, s, g = {}, [], 0.0, 0.0
    for tf in ZEITRAHMEN:
        k = kerzen[tf]
        if not k:
            je_tf[tf] = None
            continue
        a = S.analysieren(k)
        ind = IND.auswerten(k)
        w = S.kombi(a.get("wertung"), ind.get("wertung"))
        je_tf[tf] = w
        if w is not None:
            s += S.GEWICHT[tf] * w
            g += S.GEWICHT[tf]
        if tf == "1d":
            hinweise += ind.get("hinweise") or []
            for art, kr in (a.get("kreuz") or {}).items():
                if kr.get("frisch"):
                    hinweise.append(f"Frisches {'Golden' if kr['art'] == 'golden' else 'Death'} Cross ({art} 50/200)")
    w = s / g if g else None
    text, kz = S.stufe(w)
    return {"wertung": w, "punkte": None if w is None else round(w * 100), "stufe": text, "k": kz, "tf": je_tf,
            "stand": tage[-1][0] if tage else None, "hinweise": hinweise}


def abrufen(symbol, get, jetzt=None):
    """Tageskerzen der letzten JAHRE Jahre von Yahoo und Bewertung. Nie eine Ausnahme: bei Fehlern
    {"wertung": None, "fehler": grund}."""
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    if not symbol:
        return leer("kein Börsenkürzel")
    p = {"interval": "1d", "period1": str(int(jetzt.timestamp()) - JAHRE * 366 * 86400),
         "period2": str(int(jetzt.timestamp()) + 86400), "includePrePost": "false", "events": "div,splits"}
    grund = "keine Daten"
    for host in ("query1", "query2"):
        try:
            r = get(S.YAHOO.format(host=host, symbol=symbol), params=p, headers=S.HEADERS, timeout=20)
            if getattr(r, "status_code", 200) != 200:
                grund = f"HTTP {r.status_code}"
                continue
            tage, tz, zu = tageskerzen(r.json(), jetzt)
            if not tage:
                grund = "keine Kerzen"
                continue
            return bewerten(tage, jetzt, tz, zu)
        except Exception as ex:                  # Netz, JSON, Format - die Seite darf nie abbrechen
            grund = type(ex).__name__
    return leer(grund)


def leer(grund=""):
    return {"wertung": None, "punkte": None, "stufe": "Keine Daten", "k": "x", "tf": {}, "stand": None,
            "hinweise": [], "fehler": grund}


def chartbild(sig):
    """Kurztext fuer die Tabelle, z. B. "🟢 Stark bullisch · T▲ W▲ M•"."""
    if not sig or sig.get("wertung") is None:
        return "– keine Daten"
    teile = []
    for tf in ZEITRAHMEN:
        w = (sig.get("tf") or {}).get(tf)
        teile.append(KURZ[tf] + PFEIL[S.stufe(w)[1]])
    return f"{SYMBOL_EMOJI.get(sig.get('k'), '')} {sig.get('stufe')} · " + " ".join(teile)
