"""Trading Intelligence - Intraday-Kerzen (5/15/30/60 Minuten) fuer Nasdaq 100 und DAX (ohne Streamlit).

Quellen
  HistData.com  kostenlose 1-Minuten-Daten (ASCII, Monats-/Jahresdateien) ab 11/2010: NSXUSD (Nasdaq 100) und GRXEUR
                (DAX). Abgerufen ueber das normale Download-Formular der Seite (Token aus der Seite, POST get.php).
                Zeitstempel in EST ohne Sommerzeit (UTC-5). Es sind CFD-/Indikationskurse: Tagesschluss im Median
                0,01 % vom Index entfernt, 90 % der Tage innerhalb von +/-0,35 % (gemessen 2024).
                Neue Daten erscheinen mit etwa zwei Wochen Verzoegerung.
  Yahoo Finance juengste ~60 Tage (5/15/30 min) bzw. ~2 Jahre (60 min) des echten Index (^NDX, ^GDAXI) - fuer die
                Zeit nach dem letzten HistData-Tag.
Nur die regulaere Handelszeit (Nasdaq 9:30-16:00 New York, Xetra 9:00-17:30 Berlin), nur vollstaendige Kerzen
(keine laufende Kerze - kein Repainting). Ausgabe wie ti_daten: [[iso_zeit_lokal, o, h, l, c, v]].
"""
import csv
import datetime
import gzip
import io
import json
import os
import re
import time
import zipfile
from zoneinfo import ZoneInfo

HISTDATA_SEITE = "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/{paar}/{periode}"
HISTDATA_GET = "https://www.histdata.com/get.php"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}
EST = datetime.timezone(datetime.timedelta(hours=-5))
INDIZES = {
    "^NDX": {"name": "Nasdaq 100", "paar": "nsxusd", "tz": "America/New_York", "auf": (9, 30), "zu": (16, 0)},
    "^GDAXI": {"name": "DAX 40", "paar": "grxeur", "tz": "Europe/Berlin", "auf": (9, 0), "zu": (17, 30)},
}
EBENEN = {"5m": 5, "15m": 15, "30m": 30, "60m": 60}
YAHOO = {"5m": ("5m", "60d"), "15m": ("15m", "60d"), "30m": ("30m", "60d"), "60m": ("60m", "730d")}
START_JAHR = 2011


# ---------------------------------------------------------------------------------------------------- HistData
def _feld(html, name):
    m = re.search(rf'name="{name}" id="{name}" value="([^"]*)"', html)
    return m.group(1) if m else None


def histdata_zip(session, paar, periode):
    """Eine Jahres- (z. B. "2024") oder Monatsdatei ("2026/10") laden -> ZIP-Bytes oder None."""
    url = HISTDATA_SEITE.format(paar=paar, periode=periode)
    r = session.get(url, headers=HEADERS, timeout=40)
    if r.status_code != 200:
        return None
    html = r.text
    felder = {k: _feld(html, k) for k in ("tk", "date", "datemonth", "platform", "timeframe", "fxpair")}
    if not felder["tk"]:
        return None
    r = session.post(HISTDATA_GET, data=felder, headers=dict(HEADERS, Referer=url), timeout=180)
    if r.status_code != 200 or not r.content[:2] == b"PK":
        return None
    return r.content


def minuten_aus_zip(daten):
    """ZIP -> [(epoch_utc, o, h, l, c)] (EST ohne Sommerzeit -> UTC)."""
    aus = []
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        name = next((n for n in z.namelist() if n.endswith(".csv")), None)
        if not name:
            return aus
        for r in csv.reader(io.TextIOWrapper(z.open(name), encoding="ascii"), delimiter=";"):
            try:
                t = datetime.datetime.strptime(r[0], "%Y%m%d %H%M%S").replace(tzinfo=EST)
                o, h, lo, c = (float(x) for x in r[1:5])
            except (ValueError, IndexError):
                continue
            if min(o, h, lo, c) > 0 and lo <= min(o, c) + 1e-9 and h >= max(o, c) - 1e-9:
                aus.append((int(t.timestamp()), o, h, lo, c))
    return aus


def perioden(jetzt):
    """Abzurufende Perioden: ganze Jahre ab START_JAHR bis Vorjahr, dann die Monate des laufenden Jahres."""
    aus = [str(j) for j in range(START_JAHR, jetzt.year)]
    aus += [f"{jetzt.year}/{m}" for m in range(1, jetzt.month + 1)]
    return aus


def histdata_laden(session, symbol, jetzt, ordner, pause=1.0, protokoll=None, max_neu=None, status=None):
    """Minutendaten mit Zwischenspeicher je Periode (abgeschlossene Perioden werden nur einmal geladen; die beiden
    juengsten Monate jedes Mal neu). max_neu: hoechstens so viele Downloads in diesem Aufruf (der Rest beim
    naechsten Lauf); status["vollstaendig"] sagt, ob alle Perioden vorliegen. -> [(epoch, o, h, l, c)] aufsteigend."""
    paar = INDIZES[symbol]["paar"]
    os.makedirs(ordner, exist_ok=True)
    alle = []
    pers = perioden(jetzt)
    frisch = set(pers[-2:])
    neu, fehlt = 0, 0
    for per in pers:
        pfad = os.path.join(ordner, f"{paar}_{per.replace('/', '')}.json.gz")
        daten = None
        if os.path.exists(pfad) and per not in frisch:
            with gzip.open(pfad, "rt") as f:
                daten = json.load(f)
        elif max_neu is not None and neu >= max_neu:
            fehlt += 1
            if os.path.exists(pfad):
                with gzip.open(pfad, "rt") as f:
                    daten = json.load(f)
        else:
            neu += 1
            try:
                z = histdata_zip(session, paar, per)
            except Exception as ex:
                z = None
                if protokoll is not None:
                    protokoll.append(f"{paar} {per}: {type(ex).__name__}")
            if z:
                daten = minuten_aus_zip(z)
                with gzip.open(pfad, "wt") as f:
                    json.dump(daten, f)
            elif os.path.exists(pfad):
                with gzip.open(pfad, "rt") as f:
                    daten = json.load(f)
            time.sleep(pause)
        alle += [tuple(x) for x in (daten or [])]
    if status is not None:
        status["vollstaendig"] = fehlt == 0
        status["fehlend"] = fehlt
    alle.sort()
    aus, letzt = [], None
    for x in alle:
        if x[0] != letzt:
            aus.append(x)
            letzt = x[0]
    return aus


# ---------------------------------------------------------------------------------------------------- Kerzen
def zusammenfassen(minuten, symbol, minuten_je_kerze, jetzt=None):
    """1-Minuten-Werte -> N-Minuten-Kerzen der regulaeren Handelszeit (ab Handelsbeginn ausgerichtet).
    Nur vollstaendige Kerzen (Ende <= jetzt). -> [[iso_lokal, o, h, l, c, 0]]"""
    cfg = INDIZES[symbol]
    tz = ZoneInfo(cfg["tz"])
    auf_min = cfg["auf"][0] * 60 + cfg["auf"][1]
    zu_min = cfg["zu"][0] * 60 + cfg["zu"][1]
    kerzen, cur, schl = [], None, None
    grenze = jetzt.timestamp() if jetzt else None
    for t, o, h, lo, c in minuten:
        lokal = datetime.datetime.fromtimestamp(t, tz)
        m = lokal.hour * 60 + lokal.minute
        if lokal.weekday() >= 5 or not auf_min <= m < zu_min:
            continue
        slot = (m - auf_min) // minuten_je_kerze
        k = (lokal.date(), slot)
        if k != schl:
            if cur:
                kerzen.append(cur)
            beginn = datetime.datetime.combine(lokal.date(), datetime.time(), tz) + datetime.timedelta(
                minutes=auf_min + slot * minuten_je_kerze)
            cur = {"t": beginn, "o": o, "h": h, "l": lo, "c": c}
            schl = k
        else:
            cur["h"], cur["l"], cur["c"] = max(cur["h"], h), min(cur["l"], lo), c
    if cur:
        kerzen.append(cur)
    aus = []
    for k in kerzen:
        ende = k["t"] + datetime.timedelta(minutes=minuten_je_kerze)
        ende = min(ende, datetime.datetime.combine(k["t"].date(), datetime.time(*cfg["zu"]), tz))
        if grenze is not None and ende.timestamp() > grenze:
            continue                                             # laufende Kerze
        aus.append([k["t"].strftime("%Y-%m-%dT%H:%M"), k["o"], k["h"], k["l"], k["c"], 0.0])
    return aus


def yahoo_intraday(symbol, ebene, get, jetzt):
    """Juengste Intraday-Kerzen von Yahoo (Index) -> [[iso_lokal, o, h, l, c, v]] (nur Handelszeit, vollstaendig)."""
    intervall, spanne = YAHOO[ebene]
    cfg = INDIZES[symbol]
    tz = ZoneInfo(cfg["tz"])
    try:
        r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", headers=HEADERS, timeout=30,
                params={"interval": intervall, "range": spanne})
        d = r.json()["chart"]["result"][0]
        ts, q = d["timestamp"], d["indicators"]["quote"][0]
    except Exception:
        return []
    minuten = EBENEN[ebene]
    auf = datetime.time(*cfg["auf"])
    zu = datetime.time(*cfg["zu"])
    aus = []
    for i, t in enumerate(ts):
        try:
            o, h, lo, c = (float(q[k][i]) for k in ("open", "high", "low", "close"))
            v = float(q["volume"][i] or 0)
        except (TypeError, ValueError, KeyError):
            continue
        if min(o, h, lo, c) <= 0:
            continue
        lokal = datetime.datetime.fromtimestamp(int(t), tz)
        if lokal.weekday() >= 5 or not auf <= lokal.time() < zu:
            continue
        ende = lokal + datetime.timedelta(minutes=minuten)
        if ende.timestamp() > jetzt.timestamp():
            continue
        aus.append([lokal.strftime("%Y-%m-%dT%H:%M"), o, h, lo, c, v])
    return aus


def verbinden(hist, jung):
    """HistData-Kerzen bis zu ihrem letzten Tag, danach die Yahoo-Kerzen (kein doppelter Tag)."""
    if not hist:
        return jung
    letzter_tag = hist[-1][0][:10]
    return hist + [k for k in jung if k[0][:10] > letzter_tag]
