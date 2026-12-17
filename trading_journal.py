"""Trading-Journal: Datenmodell, Berechnungen, Kalender-Daten, Import - ohne Streamlit (Oberflaeche:
trading_journal_ui.py). Getestet in test_trading_journal.py.

Datenbasis (eine Datei je Benutzer, state/trading_journal.json):
  {"version": 1, "einstellungen": {...}, "trades": [trade, ...]}
Ein Trade speichert nur Eingaben; alles Abgeleitete (Netto, Risiko, CRV, R, Session ...) berechnet `abgeleitet`.
Es gibt keine Beispieldaten: alle Auswertungen beruhen ausschliesslich auf gespeicherten Trades.

Rechenregeln (nachvollziehbar, in der Oberflaeche erklaert):
  Brutto-G/V   eingetragener Wert, sonst (Exit - Entry) x Menge x Punktwert (Short: umgekehrt)
  Netto-G/V    Brutto - Gebuehren
  Risiko €     eingetragener Wert, sonst |Entry - Stop| x Menge x Punktwert
  CRV (geplant)|Take-Profit - Entry| / |Entry - Stop|
  R-Multiple   Netto / Risiko €
  Gewinner/Verlierer nach Netto (> 0 / < 0, 0 = ausgeglichen); Gewinnquote = Gewinner / (Gewinner + Verlierer)
  Profit Factor Summe Netto-Gewinne / |Summe Netto-Verluste|
  Drawdown     groesster Rueckgang der Netto-Kapitalkurve (Kapital + kumulierter Netto-G/V) vom letzten Hoch
  Handelstag   Eroeffnungsdatum (Einstellung: oder Schliessungsdatum), Zeiten in Europe/Berlin
"""
import calendar
import csv
import datetime
import hashlib
import io
import math
import re
import uuid

ZEITZONE = "Europe/Berlin"
MAERKTE = ("Aktien", "Indizes", "Futures", "Forex", "Krypto", "Rohstoffe", "Andere")
SESSIONS = ("Asia", "London", "New York")
RICHTUNGEN = ("long", "short")
TAG_NACH = ("eroeffnung", "schliessung")
STANDARD_EINSTELLUNGEN = {
    "kapital": 0.0,                 # 0 = unbekannt -> keine Prozentwerte
    "tag_nach": "eroeffnung",
    "gebuehr_standard": 0.0,
    "tageslimit": 0.0,              # maximaler Tagesverlust in € (0 = keins), fuer den Trading-Score (Etappe 3)
    "regeln": ["Setup laut Plan", "Stop-Loss vor dem Einstieg gesetzt", "Risiko max. 1 % je Trade",
               "Kein Rache-Trade", "Tageslimit eingehalten"],
    "setups": [],
    "emotionen": ["Ruhig", "Fokussiert", "Zuversichtlich", "Unsicher", "Ängstlich", "Gierig", "Ungeduldig",
                  "Frustriert", "FOMO"],
}
# Eingabefelder eines Trades (Reihenfolge = Tabelle/Export)
FELDER = ("datum", "zeit", "schluss_datum", "schluss_zeit", "instrument", "markt", "richtung", "entry", "stop",
          "ziel", "exit", "menge", "punktwert", "risiko_eur", "pnl_eur", "gebuehren", "session", "setup", "grund",
          "emotion_einstieg", "emotion_waehrend", "notizen", "regeln_ok", "regeln_verletzt")
ZAHLFELDER = ("entry", "stop", "ziel", "exit", "menge", "punktwert", "risiko_eur", "pnl_eur", "gebuehren")
NAMEN = {"datum": "Datum", "zeit": "Uhrzeit", "schluss_datum": "Schluss-Datum", "schluss_zeit": "Schluss-Uhrzeit",
         "instrument": "Instrument", "markt": "Markt", "richtung": "Richtung", "entry": "Entry", "stop": "Stop-Loss",
         "ziel": "Take-Profit", "exit": "Exit", "menge": "Positionsgröße", "punktwert": "Punktwert",
         "risiko_eur": "Risiko €", "pnl_eur": "G/V brutto €", "gebuehren": "Gebühren €", "session": "Session",
         "setup": "Setup", "grund": "Trade-Grund", "emotion_einstieg": "Emotion Einstieg",
         "emotion_waehrend": "Emotion während", "notizen": "Notizen", "regeln_ok": "Regelkonform",
         "regeln_verletzt": "Verletzte Regeln"}
# Spaltenkoepfe beim Import (klein, ohne Sonderzeichen) -> Feld
KOPF_SYNONYME = {
    "datum": "datum", "date": "datum", "eroeffnung": "datum", "eroeffnungsdatum": "datum", "opendate": "datum",
    "einstiegsdatum": "datum", "uhrzeit": "zeit", "zeit": "zeit", "time": "zeit", "opentime": "zeit",
    "einstiegszeit": "zeit", "schlussdatum": "schluss_datum", "closedate": "schluss_datum",
    "ausstiegsdatum": "schluss_datum", "schlussuhrzeit": "schluss_zeit", "schlusszeit": "schluss_zeit",
    "closetime": "schluss_zeit", "ausstiegszeit": "schluss_zeit", "instrument": "instrument", "symbol": "instrument",
    "ticker": "instrument", "wert": "instrument", "basiswert": "instrument", "markt": "markt", "market": "markt",
    "assetklasse": "markt", "richtung": "richtung", "side": "richtung", "direction": "richtung",
    "longshort": "richtung", "typ": "richtung", "entry": "entry", "einstieg": "entry", "entrypreis": "entry",
    "einstiegskurs": "entry", "kaufkurs": "entry", "openprice": "entry", "stoploss": "stop", "stop": "stop",
    "sl": "stop", "takeprofit": "ziel", "tp": "ziel", "ziel": "ziel", "kursziel": "ziel", "exit": "exit",
    "exitpreis": "exit", "ausstieg": "exit", "ausstiegskurs": "exit", "verkaufskurs": "exit", "closeprice": "exit",
    "positionsgroesse": "menge", "menge": "menge", "stueck": "menge", "anzahl": "menge", "kontrakte": "menge",
    "lots": "menge", "size": "menge", "quantity": "menge", "punktwert": "punktwert", "multiplikator": "punktwert",
    "pointvalue": "punktwert", "risiko": "risiko_eur", "risikoeur": "risiko_eur", "risk": "risiko_eur",
    "gv": "pnl_eur", "gvbrutto": "pnl_eur", "gvbruttoeur": "pnl_eur", "gewinnverlust": "pnl_eur",
    "pnl": "pnl_eur", "profit": "pnl_eur", "ergebnis": "pnl_eur", "gvbruttoe": "pnl_eur",
    "gebuehren": "gebuehren", "gebuehreneur": "gebuehren", "kosten": "gebuehren", "fees": "gebuehren",
    "commission": "gebuehren", "provision": "gebuehren", "session": "session", "setup": "setup",
    "strategie": "setup", "strategy": "setup", "tradegrund": "grund", "grund": "grund",
    "emotioneinstieg": "emotion_einstieg", "emotionwaehrend": "emotion_waehrend", "notizen": "notizen",
    "notiz": "notizen", "notes": "notizen", "kommentar": "notizen", "regelkonform": "regeln_ok",
    "regelnok": "regeln_ok", "verletzteregeln": "regeln_verletzt",
}


# ------------------------------------------------------------------------------------------ Hilfen
def zahl(x):
    """Zahl aus Eingabe/Import (auch deutsche Schreibweise "1.234,56", "12,5 €", "-3%") oder None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(x) else None
    t = re.sub(r"[€$%\s]|EUR|USD", "", str(x).strip(), flags=re.I).replace("−", "-")
    if not t:
        return None
    # "1.234,56" / "1.234.567" / "12,5" deutsch; ein einzelner Punkt ("1.085") bleibt Dezimalpunkt (Forex-Kurse)
    if (re.fullmatch(r"[-+]?\d{1,3}(\.\d{3})+,\d+", t) or re.fullmatch(r"[-+]?\d{1,3}(\.\d{3}){2,}", t)
            or ("," in t and "." not in t)):
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", t):
        t = t.replace(",", "")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def datum(x):
    """-> "JJJJ-MM-TT" oder None (ISO, deutsch TT.MM.JJJJ, Excel-Datum/datetime)."""
    if x is None or x == "":
        return None
    if isinstance(x, datetime.datetime):
        return x.date().isoformat()
    if isinstance(x, datetime.date):
        return x.isoformat()
    t = str(x).strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        j, mo, d = (int(g) for g in m.groups())
    else:
        m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})", t) or re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", t)
        if not m:
            return None
        d, mo, j = (int(g) for g in m.groups())
        j = j + 2000 if j < 100 else j
    try:
        return datetime.date(j, mo, d).isoformat()
    except ValueError:
        return None


def uhrzeit(x):
    """-> "HH:MM" oder "" (auch aus "9:30", "09:30:15", datetime/time)."""
    if x is None or x == "":
        return ""
    if isinstance(x, (datetime.datetime, datetime.time)):
        return f"{x.hour:02d}:{x.minute:02d}"
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(x))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def richtung(x):
    t = str(x or "").strip().lower()
    if t in ("long", "l", "kauf", "buy", "bull", "call", "+"):
        return "long"
    if t in ("short", "s", "verkauf", "sell", "bear", "put", "-"):
        return "short"
    return None


def wahrheitswert(x):
    if isinstance(x, bool):
        return x
    t = str(x or "").strip().lower()
    if t in ("ja", "j", "yes", "y", "true", "1", "x", "✓", "wahr"):
        return True
    if t in ("nein", "n", "no", "false", "0", "falsch"):
        return False
    return None


def session_aus_zeit(zeit):
    """Trading-Session nach Uhrzeit (Europe/Berlin): ab 14:30 New York, ab 09:00 London, sonst Asia."""
    z = uhrzeit(zeit)
    if not z:
        return ""
    if "14:30" <= z < "22:00":
        return "New York"
    if "09:00" <= z < "14:30":
        return "London"
    return "Asia"


def neue_id():
    return uuid.uuid4().hex[:12]


def leer():
    return {"version": 1, "einstellungen": dict(STANDARD_EINSTELLUNGEN), "trades": []}


def einstellungen(daten):
    e = dict(STANDARD_EINSTELLUNGEN)
    e.update({k: v for k, v in ((daten or {}).get("einstellungen") or {}).items() if k in STANDARD_EINSTELLUNGEN})
    e["kapital"] = max(0.0, zahl(e.get("kapital")) or 0.0)
    e["gebuehr_standard"] = max(0.0, zahl(e.get("gebuehr_standard")) or 0.0)
    e["tageslimit"] = max(0.0, zahl(e.get("tageslimit")) or 0.0)
    e["tag_nach"] = e["tag_nach"] if e.get("tag_nach") in TAG_NACH else "eroeffnung"
    for k in ("regeln", "setups", "emotionen"):
        e[k] = [str(x).strip() for x in (e.get(k) or []) if str(x).strip()]
    return e


# ------------------------------------------------------------------------------------------ Trade
def normalisieren(roh):
    """Eingabe (Formular, Tabelle, Import) -> gespeicherter Trade (nur Eingabefelder + id/Zeitstempel)."""
    t = {"id": str((roh or {}).get("id") or "") or neue_id()}
    t["datum"] = datum(roh.get("datum")) or ""
    t["zeit"] = uhrzeit(roh.get("zeit"))
    t["schluss_datum"] = datum(roh.get("schluss_datum")) or ""
    t["schluss_zeit"] = uhrzeit(roh.get("schluss_zeit"))
    t["instrument"] = str(roh.get("instrument") or "").strip()[:40]
    m = str(roh.get("markt") or "").strip()
    t["markt"] = next((x for x in MAERKTE if x.lower() == m.lower()), "Andere" if m else "")
    t["richtung"] = richtung(roh.get("richtung")) or ""
    for f in ZAHLFELDER:
        t[f] = zahl(roh.get(f))
    if t["punktwert"] is not None and t["punktwert"] <= 0:
        t["punktwert"] = None
    for f in ("menge", "risiko_eur", "gebuehren"):
        if t[f] is not None:
            t[f] = abs(t[f])
    s = str(roh.get("session") or "").strip()
    t["session"] = next((x for x in SESSIONS if x.lower() == s.lower()), "")
    for f in ("setup", "emotion_einstieg", "emotion_waehrend"):
        t[f] = str(roh.get(f) or "").strip()[:60]
    for f in ("grund", "notizen"):
        t[f] = str(roh.get(f) or "").strip()[:4000]
    t["regeln_ok"] = wahrheitswert(roh.get("regeln_ok"))
    v = roh.get("regeln_verletzt") or []
    if isinstance(v, str):
        v = [x for x in re.split(r"[;|\n]", v)]
    t["regeln_verletzt"] = [str(x).strip()[:80] for x in v if str(x).strip()]
    if t["regeln_verletzt"] and t["regeln_ok"] is None:
        t["regeln_ok"] = False
    for f in ("bild_vor", "bild_nach"):
        if roh.get(f):
            t[f] = bool(roh.get(f))
    jetzt = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    t["erstellt"] = str(roh.get("erstellt") or jetzt)
    t["geaendert"] = jetzt
    return t


def pruefen(t):
    """-> (Fehler, Hinweise). Fehler verhindern das Speichern."""
    fehler, hinweise = [], []
    if not t.get("datum"):
        fehler.append("Datum fehlt oder ist ungültig.")
    if not t.get("instrument"):
        fehler.append("Instrument fehlt.")
    if t.get("richtung") not in RICHTUNGEN:
        fehler.append("Long oder Short fehlt.")
    if t.get("pnl_eur") is None and not (t.get("entry") and t.get("exit") is not None and t.get("menge")):
        fehler.append("Gewinn/Verlust in € oder Entry, Exit und Positionsgröße angeben.")
    if t.get("schluss_datum") and t.get("datum") and t["schluss_datum"] < t["datum"]:
        fehler.append("Das Schluss-Datum liegt vor dem Eröffnungsdatum.")
    e, s, z = t.get("entry"), t.get("stop"), t.get("ziel")
    if e and s:
        if (t.get("richtung") == "long" and s >= e) or (t.get("richtung") == "short" and s <= e):
            hinweise.append("Der Stop-Loss liegt auf der falschen Seite des Entry.")
    if e and z:
        if (t.get("richtung") == "long" and z <= e) or (t.get("richtung") == "short" and z >= e):
            hinweise.append("Das Take-Profit liegt auf der falschen Seite des Entry.")
    if t.get("pnl_eur") is None and t.get("punktwert") is None and t.get("markt") in ("Futures", "Forex"):
        hinweise.append("Bei Futures/Forex bitte den Punktwert (€ je Punkt und Kontrakt) oder den G/V in € angeben.")
    return fehler, hinweise


def abgeleitet(t, kapital=0.0):
    """Trade + berechnete Werte (brutto, netto, risiko, risiko_pct, pnl_pct, crv, r, session_auto ...)."""
    d = dict(t)
    vz = 1 if t.get("richtung") == "long" else -1
    pw = t.get("punktwert") or 1.0
    e, x, m, s, z = t.get("entry"), t.get("exit"), t.get("menge"), t.get("stop"), t.get("ziel")
    brutto = t.get("pnl_eur")
    if brutto is None and e is not None and x is not None and m:
        brutto = (x - e) * m * pw * vz
    d["brutto"] = round(brutto, 2) if brutto is not None else None
    d["gebuehren"] = t.get("gebuehren") or 0.0
    d["netto"] = round(brutto - d["gebuehren"], 2) if brutto is not None else None
    risiko = t.get("risiko_eur")
    if not risiko and e and s and m and abs(e - s) > 0:
        risiko = abs(e - s) * m * pw
    d["risiko"] = round(risiko, 2) if risiko else None
    d["risiko_pct"] = round(risiko / kapital * 100, 3) if risiko and kapital else None
    d["pnl_pct"] = round(d["netto"] / kapital * 100, 3) if d["netto"] is not None and kapital else None
    d["crv"] = round(abs(z - e) / abs(e - s), 2) if e and s and z and abs(e - s) > 0 else None
    d["r"] = round(d["netto"] / risiko, 2) if d["netto"] is not None and risiko else None
    d["session_eff"] = t.get("session") or session_aus_zeit(t.get("zeit"))
    d["ergebnis"] = ("–" if d["netto"] is None else "Gewinn" if d["netto"] > 0 else "Verlust" if d["netto"] < 0
                     else "±0")
    return d


def handelstag(t, tag_nach="eroeffnung"):
    return (t.get("schluss_datum") or t.get("datum")) if tag_nach == "schliessung" else t.get("datum")


def sortiert(trades):
    return sorted(trades, key=lambda t: (t.get("datum") or "", t.get("zeit") or "", t.get("erstellt") or ""))


def fingerabdruck(t):
    """Gleiche Trades erkennen (Import, doppelte Eingabe): Datum, Zeit, Instrument, Richtung, Preise, Menge, G/V."""
    def r(x):
        return "" if x is None else f"{float(x):.6g}"
    teile = (t.get("datum"), t.get("zeit"), str(t.get("instrument") or "").upper(), t.get("richtung"),
             r(t.get("entry")), r(t.get("exit")), r(t.get("menge")), r(t.get("pnl_eur")))
    return hashlib.sha1("|".join(str(x or "") for x in teile).encode()).hexdigest()[:16]


# ------------------------------------------------------------------------------------------ Datenbestand
def bereinigen(daten):
    """Geladene Datei -> gueltige Struktur (fehlerhafte Eintraege bleiben erhalten, doppelte ids nicht)."""
    if not isinstance(daten, dict):
        daten = leer()
    trades, ids = [], set()
    for t in daten.get("trades") or []:
        if isinstance(t, dict) and t.get("id") and t["id"] not in ids:
            ids.add(t["id"])
            trades.append(t)
    return {"version": 1, "einstellungen": einstellungen(daten), "trades": sortiert(trades),
            **{k: v for k, v in daten.items() if k not in ("version", "einstellungen", "trades")}}


def speichern_trade(daten, roh):
    """Neuen Trade anlegen oder bestehenden (gleiche id) ersetzen. -> (daten, trade, fehler, hinweise)."""
    alt = next((x for x in daten["trades"] if x["id"] == (roh or {}).get("id")), None)
    t = normalisieren({**(alt or {}), **roh})
    if alt:
        t["erstellt"] = alt.get("erstellt") or t["erstellt"]
    fehler, hinweise = pruefen(t)
    if fehler:
        return daten, t, fehler, hinweise
    fp = fingerabdruck(t)
    if any(fingerabdruck(x) == fp and x["id"] != t["id"] for x in daten["trades"]):
        return daten, t, ["Dieser Trade ist bereits gespeichert (gleiche Daten)."], hinweise
    daten = dict(daten)
    daten["trades"] = sortiert([x for x in daten["trades"] if x["id"] != t["id"]] + [t])
    return daten, t, [], hinweise


def loeschen(daten, ids):
    ids = set(ids)
    daten = dict(daten)
    daten["trades"] = [t for t in daten["trades"] if t["id"] not in ids]
    return daten


def filtern(trades, von=None, bis=None, instrument=None, setup=None, richtung_=None, markt=None, session=None,
            suche="", tag_nach="eroeffnung"):
    """Gemeinsamer Filter aller Ansichten (Zeitraum nach Handelstag)."""
    aus = []
    s = (suche or "").strip().lower()
    for t in trades:
        tag = handelstag(t, tag_nach) or ""
        if (von and tag < von) or (bis and tag > bis):
            continue
        if instrument and t.get("instrument") not in instrument:
            continue
        if setup and (t.get("setup") or "–") not in setup:
            continue
        if richtung_ and t.get("richtung") != richtung_:
            continue
        if markt and t.get("markt") not in markt:
            continue
        if session and (t.get("session") or session_aus_zeit(t.get("zeit"))) not in session:
            continue
        if s and s not in " ".join(str(t.get(f) or "") for f in ("instrument", "setup", "grund", "notizen",
                                                                 "emotion_einstieg", "emotion_waehrend")).lower():
            continue
        aus.append(t)
    return aus


# ------------------------------------------------------------------------------------------ Kennzahlen
def _summe(xs):
    return round(sum(xs), 2)


def _mittel(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def drawdown(netto_folge, kapital=0.0):
    """[(tag, netto)] in zeitlicher Reihenfolge -> max. Drawdown in € (positiv) und % sowie die laengste
    Drawdown-Phase (Beginn am Hoch, Tiefpunkt, Ende bei neuem Hoch oder None = laeuft noch, Tage)."""
    stand = hoch = kapital
    hoch_tag = None
    max_dd = max_pct = 0.0
    tief_tag = None
    phase, beste = None, None
    for tag, n in netto_folge:
        stand += n
        if stand >= hoch:
            if phase:
                phase["ende"] = tag
                phase["tage"] = _tage(phase["beginn"], tag)
                beste = phase if not beste or phase["tage"] > beste["tage"] else beste
                phase = None
            hoch, hoch_tag = stand, tag
            continue
        dd = hoch - stand
        if not phase:
            phase = {"beginn": hoch_tag or tag, "tief": tag, "tiefe": dd, "ende": None}
        if dd > phase["tiefe"]:
            phase["tiefe"], phase["tief"] = dd, tag
        if dd > max_dd:
            max_dd, tief_tag = dd, tag
            max_pct = dd / hoch * 100 if hoch > 0 and kapital > 0 else 0.0
    if phase:
        phase["tage"] = _tage(phase["beginn"], netto_folge[-1][0])
        beste = phase if not beste or phase["tage"] >= beste["tage"] else beste
    return {"max_eur": round(max_dd, 2), "max_pct": round(max_pct, 2) if kapital > 0 else None, "tief_tag": tief_tag,
            "phase": beste}


def _tage(a, b):
    try:
        return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days
    except (TypeError, ValueError):
        return 0


def kennzahlen(trades, kapital=0.0, tag_nach="eroeffnung"):
    """Alle Dashboard-Kennzahlen fuer eine Trade-Liste (nur Trades mit berechenbarem Netto zaehlen)."""
    ds = [abgeleitet(t, kapital) for t in sortiert(trades)]
    ds = [d for d in ds if d["netto"] is not None]
    gew = [d["netto"] for d in ds if d["netto"] > 0]
    ver = [d["netto"] for d in ds if d["netto"] < 0]
    k = {"anzahl": len(ds), "gewinner": len(gew), "verlierer": len(ver),
         "ausgeglichen": len(ds) - len(gew) - len(ver),
         "netto": _summe(d["netto"] for d in ds), "brutto": _summe(d["brutto"] for d in ds),
         "gebuehren": _summe(d["gebuehren"] for d in ds),
         "summe_gewinne": _summe(gew), "summe_verluste": _summe(ver)}
    k["winrate"] = round(len(gew) / (len(gew) + len(ver)) * 100, 1) if gew or ver else None
    k["profit_factor"] = round(sum(gew) / abs(sum(ver)), 2) if ver else (None if not gew else float("inf"))
    k["avg_gewinn"], k["avg_verlust"] = _mittel(gew), _mittel(ver)
    k["avg_trade"] = _mittel([d["netto"] for d in ds])
    k["avg_crv"] = _mittel([d["crv"] for d in ds])
    k["avg_r"] = _mittel([d["r"] for d in ds])
    k["rr"] = round(k["avg_gewinn"] / abs(k["avg_verlust"]), 2) if k["avg_gewinn"] and k["avg_verlust"] else None
    k["erwartung"] = k["avg_trade"]
    k["groesster_gewinn"] = max(ds, key=lambda d: d["netto"]) if gew else None
    k["groesster_verlust"] = min(ds, key=lambda d: d["netto"]) if ver else None
    k["dd"] = drawdown([(handelstag(d, tag_nach), d["netto"]) for d in ds], kapital)
    k["rendite_pct"] = round(k["netto"] / kapital * 100, 2) if kapital else None
    k["regelquote"] = (round(sum(1 for d in ds if d.get("regeln_ok")) /
                             sum(1 for d in ds if d.get("regeln_ok") is not None) * 100, 1)
                       if any(d.get("regeln_ok") is not None for d in ds) else None)
    k["tage"] = len({handelstag(d, tag_nach) for d in ds})
    return k


def perioden(trades, heute, tag_nach="eroeffnung"):
    """Netto heute / diese Woche (Mo-So) / dieser Monat / dieses Jahr (Handelstag, Europe/Berlin)."""
    h = datetime.date.fromisoformat(heute) if isinstance(heute, str) else heute
    grenzen = {"tag": (h, h), "woche": (h - datetime.timedelta(days=h.weekday()), h),
               "monat": (h.replace(day=1), h), "jahr": (h.replace(month=1, day=1), h)}
    aus = {}
    for name, (a, b) in grenzen.items():
        ts = filtern(trades, a.isoformat(), b.isoformat(), tag_nach=tag_nach)
        ns = [d["netto"] for d in map(abgeleitet, ts) if d["netto"] is not None]
        aus[name] = {"netto": _summe(ns), "anzahl": len(ns), "von": a.isoformat(), "bis": b.isoformat()}
    return aus


def tage(trades, kapital=0.0, tag_nach="eroeffnung"):
    """Handelstag -> {netto, anzahl, gewinner, verlierer, winrate, avg_crv, avg_r, gebuehren, setups, regel_verstoesse}."""
    gruppen = {}
    for t in trades:
        gruppen.setdefault(handelstag(t, tag_nach), []).append(abgeleitet(t, kapital))
    aus = {}
    for tag, ds in gruppen.items():
        if not tag:
            continue
        ns = [d["netto"] for d in ds if d["netto"] is not None]
        g, v = sum(1 for n in ns if n > 0), sum(1 for n in ns if n < 0)
        setups = {}
        for d in ds:
            if d.get("setup") and d["netto"] is not None:
                setups[d["setup"]] = setups.get(d["setup"], 0) + d["netto"]
        aus[tag] = {"netto": _summe(ns), "anzahl": len(ds), "gewinner": g, "verlierer": v,
                    "winrate": round(g / (g + v) * 100) if g + v else None,
                    "avg_crv": _mittel([d["crv"] for d in ds]), "avg_r": _mittel([d["r"] for d in ds]),
                    "gebuehren": _summe(d["gebuehren"] for d in ds),
                    "setups": [s for s, _ in sorted(setups.items(), key=lambda x: -x[1])][:3],
                    "regel_verstoesse": sum(1 for d in ds if d.get("regeln_ok") is False)}
    return aus


def farbe_tag(netto):
    """'gewinn' | 'verlust' | 'neutral' | 'leer' (kein Trade)."""
    if netto is None:
        return "leer"
    return "gewinn" if netto > 0 else "verlust" if netto < 0 else "neutral"


def monatsraster(jahr, monat):
    """Wochen (Mo-So) eines Monats: [[date|None x7], ...]."""
    erster = datetime.date(jahr, monat, 1)
    start = erster - datetime.timedelta(days=erster.weekday())
    wochen, tag = [], start
    while True:
        woche = []
        for _ in range(7):
            woche.append(tag if tag.month == monat else None)
            tag += datetime.timedelta(days=1)
        wochen.append(woche)
        if tag.month != monat:
            break
    return wochen


def summe_zeitraum(tagesdaten, von, bis):
    """Summe der Tageswerte zwischen zwei Daten (einschliesslich)."""
    ts = [w for t, w in tagesdaten.items() if von <= t <= bis]
    g, v = sum(w["gewinner"] for w in ts), sum(w["verlierer"] for w in ts)
    return {"netto": _summe(w["netto"] for w in ts), "anzahl": sum(w["anzahl"] for w in ts), "tage": len(ts),
            "winrate": round(g / (g + v) * 100) if g + v else None}


def tagesreihe(trades, kapital=0.0, tag_nach="eroeffnung"):
    """[(tag, netto_tag, kumuliert)] fuer Kapitalkurve und Tages-G/V."""
    td = tage(trades, kapital, tag_nach)
    kum, aus = 0.0, []
    for tag in sorted(td):
        kum += td[tag]["netto"]
        aus.append((tag, td[tag]["netto"], round(kum, 2)))
    return aus


# ------------------------------------------------------------------------------------------ Analysen (Etappe 2)
PERIODEN = ("tag", "woche", "monat", "jahr")
WOCHENTAG_NAMEN = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
AUFSCHLUESSELUNG = {"instrument": "Instrument", "setup": "Setup", "session": "Session", "wochentag": "Wochentag",
                    "stunde": "Uhrzeit (Einstieg)", "richtung": "Long / Short", "markt": "Markt",
                    "emotion_einstieg": "Emotion beim Einstieg", "regeln": "Regelkonformität"}


def _als_datum(x):
    return datetime.date.fromisoformat(x) if isinstance(x, str) else x


def periode_grenzen(art, bezug):
    """Periode (tag/woche/monat/jahr), in der der Bezugstag liegt -> (von, bis) als date. Woche = Mo-So."""
    d = _als_datum(bezug)
    if art == "tag":
        return d, d
    if art == "woche":
        a = d - datetime.timedelta(days=d.weekday())
        return a, a + datetime.timedelta(days=6)
    if art == "monat":
        a = d.replace(day=1)
        n = (a.replace(year=a.year + 1, month=1) if a.month == 12 else a.replace(month=a.month + 1))
        return a, n - datetime.timedelta(days=1)
    if art == "jahr":
        return d.replace(month=1, day=1), d.replace(month=12, day=31)
    raise ValueError(art)


def periode_verschieben(art, bezug, schritte):
    """Bezugstag um n Perioden verschieben (Monatsende wird auf den letzten gueltigen Tag gekuerzt)."""
    d = _als_datum(bezug)
    if art == "tag":
        return d + datetime.timedelta(days=schritte)
    if art == "woche":
        return d + datetime.timedelta(weeks=schritte)
    if art == "monat":
        m = d.year * 12 + d.month - 1 + schritte
        j, m = divmod(m, 12)
        return datetime.date(j, m + 1, min(d.day, calendar.monthrange(j, m + 1)[1]))
    if art == "jahr":
        j = d.year + schritte
        return datetime.date(j, d.month, min(d.day, calendar.monthrange(j, d.month)[1]))
    raise ValueError(art)


def periode_schluessel(art, tag):
    """Gruppier-Schluessel einer Periode: 2026-03-14 / 2026-W11 / 2026-03 / 2026."""
    d = _als_datum(tag)
    if art == "tag":
        return d.isoformat()
    if art == "woche":
        j, w, _ = d.isocalendar()
        return f"{j}-W{w:02d}"
    if art == "monat":
        return f"{d.year}-{d.month:02d}"
    return str(d.year)


def _delta(a, b):
    if a is None or b is None or a == float("inf") or b == float("inf"):
        return None
    return round(a - b, 2)


def periodenvergleich(trades, art, bezug, kapital=0.0, tag_nach="eroeffnung"):
    """Kennzahlen der Periode um den Bezugstag und der Vorperiode + Differenzen der wichtigsten Werte.
    Trades sollten bereits nach den uebrigen Filtern (Instrument, Setup ...) gefiltert sein."""
    von, bis = periode_grenzen(art, bezug)
    vvon, vbis = periode_grenzen(art, periode_verschieben(art, von, -1))
    jetzt = kennzahlen(filtern(trades, von.isoformat(), bis.isoformat(), tag_nach=tag_nach), kapital, tag_nach)
    vorher = kennzahlen(filtern(trades, vvon.isoformat(), vbis.isoformat(), tag_nach=tag_nach), kapital, tag_nach)
    felder = ("netto", "anzahl", "winrate", "profit_factor", "avg_trade", "avg_r", "gebuehren", "rr")
    diff = {f: _delta(jetzt[f], vorher[f]) for f in felder}
    diff["max_dd"] = _delta(jetzt["dd"]["max_eur"], vorher["dd"]["max_eur"])
    return {"von": von.isoformat(), "bis": bis.isoformat(), "vvon": vvon.isoformat(), "vbis": vbis.isoformat(),
            "jetzt": jetzt, "vorher": vorher, "diff": diff}


def _gruppe_werte(ds):
    """Kompakte Kennzahlen fuer eine Gruppe abgeleiteter Trades (nur mit Netto)."""
    ns = [d["netto"] for d in ds]
    gew = [n for n in ns if n > 0]
    ver = [n for n in ns if n < 0]
    return {"anzahl": len(ns), "netto": _summe(ns), "gewinner": len(gew), "verlierer": len(ver),
            "winrate": round(len(gew) / (len(gew) + len(ver)) * 100, 1) if gew or ver else None,
            "profit_factor": round(sum(gew) / abs(sum(ver)), 2) if ver else (float("inf") if gew else None),
            "avg_trade": _mittel(ns), "avg_r": _mittel([d["r"] for d in ds]),
            "gebuehren": _summe(d["gebuehren"] for d in ds),
            "bester": max(ns) if ns else None, "schlechtester": min(ns) if ns else None}


def periodenliste(trades, art, kapital=0.0, tag_nach="eroeffnung"):
    """Alle Perioden einer Art mit Trades (neueste zuerst): schluessel, von, bis + Gruppenkennzahlen,
    bei Woche/Monat/Jahr zusaetzlich bester/schlechtester Handelstag und Anzahl Handelstage."""
    gruppen = {}
    for t in trades:
        tag = handelstag(t, tag_nach)
        d = abgeleitet(t, kapital)
        if not tag or d["netto"] is None:
            continue
        gruppen.setdefault(periode_schluessel(art, tag), []).append((tag, d))
    aus = []
    for schluessel, eintraege in gruppen.items():
        von, bis = periode_grenzen(art, eintraege[0][0])
        w = _gruppe_werte([d for _, d in eintraege])
        tagesnetto = {}
        for tag, d in eintraege:
            tagesnetto[tag] = tagesnetto.get(tag, 0.0) + d["netto"]
        w.update(schluessel=schluessel, von=von.isoformat(), bis=bis.isoformat(), handelstage=len(tagesnetto),
                 rendite_pct=round(w["netto"] / kapital * 100, 2) if kapital else None)
        if art != "tag":
            bt = max(tagesnetto.items(), key=lambda x: x[1])
            sch = min(tagesnetto.items(), key=lambda x: x[1])
            w.update(bester_tag=(bt[0], round(bt[1], 2)), schlechtester_tag=(sch[0], round(sch[1], 2)))
        aus.append(w)
    return sorted(aus, key=lambda w: w["von"], reverse=True)


def _stunde(zeit):
    z = uhrzeit(zeit)
    return f"{z[:2]}:00–{z[:2]}:59" if z else None


def aufschluesseln(trades, nach, kapital=0.0, tag_nach="eroeffnung"):
    """Performance je Gruppe (instrument, setup, session, wochentag, stunde, richtung, markt, emotion_einstieg,
    regeln) -> Liste von Dicts mit gruppe + Gruppenkennzahlen + anteil (% der Trades), sortiert:
    Wochentag/Stunde/Richtung in natuerlicher Reihenfolge, sonst nach Netto absteigend."""
    gruppen = {}
    for t in trades:
        d = abgeleitet(t, kapital)
        if d["netto"] is None:
            continue
        if nach == "wochentag":
            tag = handelstag(t, tag_nach)
            g = WOCHENTAG_NAMEN[_als_datum(tag).weekday()] if tag else None
        elif nach == "stunde":
            g = _stunde(t.get("zeit"))
        elif nach == "session":
            g = d["session_eff"]
        elif nach == "richtung":
            g = {"long": "Long", "short": "Short"}.get(t.get("richtung"))
        elif nach == "regeln":
            g = {True: "Regeln eingehalten", False: "Regeln verletzt"}.get(t.get("regeln_ok"))
        else:
            g = t.get(nach)
        gruppen.setdefault(g or "– ohne Angabe –", []).append(d)
    gesamt = sum(len(ds) for ds in gruppen.values())
    aus = []
    for g, ds in gruppen.items():
        w = _gruppe_werte(ds)
        w.update(gruppe=g, anteil=round(len(ds) / gesamt * 100, 1) if gesamt else 0.0)
        aus.append(w)
    if nach == "wochentag":
        reihen = {n: i for i, n in enumerate(WOCHENTAG_NAMEN)}
        return sorted(aus, key=lambda w: reihen.get(w["gruppe"], 99))
    if nach in ("stunde", "richtung"):
        return sorted(aus, key=lambda w: (w["gruppe"].startswith("–"), w["gruppe"]))
    return sorted(aus, key=lambda w: -w["netto"])


def entwicklung(trades, kapital=0.0, tag_nach="eroeffnung", fenster=20):
    """Verlauf Trade fuer Trade (chronologisch): nr, tag, instrument, netto, kumuliert, drawdown (€ unter dem
    bisherigen Hoch, <= 0), drawdown_pct (bei Kapital), winrate/profit_factor kumuliert und gleitend ueber die
    letzten `fenster` Trades."""
    ds = [d for d in (abgeleitet(t, kapital) for t in sortiert(trades)) if d["netto"] is not None]
    if tag_nach == "schliessung":
        ds.sort(key=lambda d: (handelstag(d, tag_nach) or "", d.get("schluss_zeit") or d.get("zeit") or ""))

    def quote(ns):
        g, v = sum(1 for n in ns if n > 0), sum(1 for n in ns if n < 0)
        return round(g / (g + v) * 100, 1) if g + v else None

    def pf(ns):
        g, v = sum(n for n in ns if n > 0), -sum(n for n in ns if n < 0)
        return round(g / v, 2) if v else None

    kum, hoch, aus, ns = 0.0, 0.0, [], []
    for i, d in enumerate(ds, 1):
        ns.append(d["netto"])
        kum += d["netto"]
        hoch = max(hoch, kum)
        dd = kum - hoch
        letzte = ns[-fenster:]
        aus.append({"nr": i, "tag": handelstag(d, tag_nach), "instrument": d.get("instrument"), "netto": d["netto"],
                    "kumuliert": round(kum, 2), "drawdown": round(dd, 2),
                    "drawdown_pct": round(dd / (kapital + hoch) * 100, 2) if kapital and kapital + hoch > 0 else None,
                    "winrate": quote(ns), "profit_factor": pf(ns),
                    "winrate_gleitend": quote(letzte) if len(ns) >= min(fenster, 5) else None,
                    "pf_gleitend": pf(letzte) if len(ns) >= min(fenster, 5) else None})
    return aus


# ------------------------------------------------------------------------------------------ Import / Export
def _kopf(x):
    t = str(x or "").strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("€", "e")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", t)


def zuordnung(koepfe):
    """Spaltenkoepfe -> {Spaltenindex: Feld} (bekannte Namen, deutsch/englisch)."""
    aus, belegt = {}, set()
    for i, k in enumerate(koepfe):
        f = KOPF_SYNONYME.get(_kopf(k))
        if not f:
            f = next((ff for ff, name in NAMEN.items() if _kopf(name) == _kopf(k)), None)
        if f and f not in belegt:
            aus[i], belegt = f, belegt | {f}
    return aus


def tabelle_lesen(inhalt, dateiname):
    """CSV (; oder , getrennt, UTF-8/Latin-1) oder Excel (.xlsx/.xls) -> (Kopfzeile, Zeilen). Fehler -> ValueError."""
    name = (dateiname or "").lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        import pandas as pd
        try:
            df = pd.read_excel(io.BytesIO(inhalt), dtype=object)
        except Exception as e:
            raise ValueError(f"Die Excel-Datei konnte nicht gelesen werden ({type(e).__name__}).") from None
        df = df.dropna(how="all")
        zeilen = [[None if (isinstance(v, float) and math.isnan(v)) else v for v in r] for r in df.values.tolist()]
        return [str(c) for c in df.columns], zeilen
    for kod in ("utf-8-sig", "cp1252"):
        try:
            text = inhalt.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Die CSV-Datei hat eine unbekannte Zeichenkodierung.")
    try:
        dialekt = csv.Sniffer().sniff(text[:4000], delimiters=";,\t")
    except csv.Error:
        dialekt = csv.excel
        dialekt.delimiter = ";" if text.count(";") > text.count(",") else ","
    zeilen = [z for z in csv.reader(io.StringIO(text), dialekt) if any(str(x).strip() for x in z)]
    if not zeilen:
        raise ValueError("Die Datei ist leer.")
    return zeilen[0], zeilen[1:]


def importieren(daten, koepfe, zeilen, zuord=None):
    """Zeilen pruefen -> {"neu": [trades], "doppelt": n, "fehler": [(zeile, text)], "hinweise": [...]}.
    Doppelte (schon gespeichert oder mehrfach in der Datei) werden uebersprungen; nichts wird gespeichert."""
    zuord = zuord if zuord is not None else zuordnung(koepfe)
    fehlend = [NAMEN[f] for f in ("datum", "instrument", "richtung") if f not in zuord.values()]
    if fehlend:
        raise ValueError("Diese Spalten fehlen in der Datei: " + ", ".join(fehlend) + ". Tipp: Vorlage herunterladen.")
    bekannt = {fingerabdruck(t) for t in daten["trades"]}
    neu, fehler, doppelt = [], [], 0
    for nr, z in enumerate(zeilen, start=2):
        roh = {f: (z[i] if i < len(z) else None) for i, f in zuord.items()}
        roh.pop("id", None)
        t = normalisieren(roh)
        f, _ = pruefen(t)
        if f:
            fehler.append((nr, " ".join(f)))
            continue
        fp = fingerabdruck(t)
        if fp in bekannt:
            doppelt += 1
            continue
        bekannt.add(fp)
        neu.append(t)
    ungenutzt = [k for i, k in enumerate(koepfe) if i not in zuord and str(k).strip()]
    return {"neu": neu, "doppelt": doppelt, "fehler": fehler,
            "hinweise": (["Nicht zugeordnete Spalten: " + ", ".join(map(str, ungenutzt))] if ungenutzt else [])}


def uebernehmen(daten, neue):
    daten = dict(daten)
    daten["trades"] = sortiert(daten["trades"] + list(neue))
    return daten


def export_zeilen(trades, kapital=0.0):
    """Trades mit Rechenwerten als Liste von dicts (deutsche Spaltennamen) fuer CSV/Excel."""
    zus = {"brutto": "G/V brutto (berechnet) €", "netto": "G/V netto €", "pnl_pct": "G/V %", "risiko": "Risiko (berechnet) €",
           "risiko_pct": "Risiko %", "crv": "CRV geplant", "r": "R-Multiple", "session_eff": "Session (effektiv)"}
    aus = []
    for t in sortiert(trades):
        d = abgeleitet(t, kapital)
        z = {NAMEN[f]: (", ".join(d[f]) if f == "regeln_verletzt" else
                        ("ja" if d[f] else "nein" if d[f] is False else "") if f == "regeln_ok" else d.get(f))
             for f in FELDER}
        z.update({name: d.get(f) for f, name in zus.items()})
        aus.append(z)
    return aus


VORLAGE_KOEPFE = [NAMEN[f] for f in FELDER if f not in ("regeln_verletzt",)]
