"""Marktbewertung (Trading Intelligence): Shiller-KGV (CAPE) und Buffett-Barometer fuer den US-Aktienmarkt.

Quellen
  Buffett-Barometer  FRED (US-Notenbank St. Louis), ohne Schluessel:
                     NCBEILQ027S  Marktwert der Aktien nichtfinanzieller US-Unternehmen (Mio USD, Quartalsstand)
                     GDP          US-Bruttoinlandsprodukt (Mrd USD, annualisiert, Quartal)
                     Quote = Aktienwert / BIP. Die Fed-Daten erscheinen mit ca. 2-3 Monaten Verzug.
  Shiller-KGV        Robert Shillers Datensatz ie_data.xls (shillerdata.com, monatlich). Automatischer Abruf;
                     schlaegt er fehl, kann die Datei in der App hochgeladen werden.
Zwischen zwei Datenstaenden wird der aktuelle Wert ueber die Bewegung des S&P 500 fortgeschrieben (als
"geschaetzt" gekennzeichnet; Gewinne bzw. BIP werden dabei als unveraendert angenommen).

Bewertungskennzahlen sagen wenig ueber die naechsten Wochen oder Monate, aber einiges ueber die Renditeerwartung
der naechsten ~10 Jahre. Sie loesen deshalb keine Trigger oder Mails aus. Keine Anlageberatung.

Gespeichert in state/ti/bewertung.json: {"buffett": {...}, "cape": {...}}"""
import datetime
import io
import re

PFAD = "state/ti/bewertung.json"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
SERIE_AKTIEN = "NCBEILQ027S"
SERIE_BIP = "GDP"
SHILLER_SEITE = "https://shillerdata.com/"
SHILLER_ALT = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"
INDEX = "^GSPC"
MAX_ALTER_BUFFETT = 1        # Tage bis zum erneuten FRED-Abruf
MAX_ALTER_CAPE = 7           # Tage bis zum erneuten Shiller-Abruf
# Einordnung nach Perzentil der eigenen Historie (keine festen "fairen" Werte: die Niveaus haben sich verschoben)
ZONEN = [(20, "historisch günstig", "#15803d"), (60, "durchschnittlich", "#4ade80"), (85, "erhöht", "#ca8a04"),
         (95, "hoch", "#ea580c"), (101, "extrem hoch", "#b91c1c")]


# ---------------------------------------------------------------------------------------------------- Hilfen
def _zahl(x):
    try:
        f = float(str(x).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def perzentil(werte, x):
    """Anteil der historischen Werte <= x in Prozent (0-100)."""
    w = [v for v in werte if v is not None]
    if not w or x is None:
        return None
    return 100.0 * sum(1 for v in w if v <= x) / len(w)


def zone(p):
    """Perzentil -> (Bezeichnung, Farbe)."""
    if p is None:
        return "–", "#A9ACB0"
    for grenze, name, farbe in ZONEN:
        if p < grenze:
            return name, farbe
    return ZONEN[-1][1], ZONEN[-1][2]


def _alter_tage(iso, jetzt):
    try:
        return (jetzt - datetime.datetime.fromisoformat(str(iso))).total_seconds() / 86400
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------- FRED / Buffett
def fred_csv(text):
    """FRED-CSV (observation_date,WERT) -> [(datum_iso, wert)]; leere Werte und '.' werden uebersprungen."""
    aus = []
    for zeile in (text or "").splitlines()[1:]:
        teile = zeile.strip().split(",")
        if len(teile) < 2:
            continue
        w = _zahl(teile[1])
        if w is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", teile[0]):
            aus.append((teile[0], w))
    return aus


def fred_reihe(serie, get, versuche=2):
    for versuch in range(versuche):
        try:
            r = get(FRED.format(serie), timeout=30)
            break
        except Exception:
            if versuch == versuche - 1:
                raise
    if r.status_code != 200:
        raise RuntimeError(f"FRED {serie}: HTTP {r.status_code}")
    reihe = fred_csv(r.text)
    if not reihe:
        raise RuntimeError(f"FRED {serie}: keine Werte")
    return reihe


def buffett_reihe(bip, aktien):
    """[(datum, Mrd)] und [(datum, Mio)] -> [(datum, quote_prozent)] fuer gemeinsame Quartale."""
    b = dict(bip)
    return [(d, a / 1000.0 / b[d] * 100.0) for d, a in aktien if b.get(d)]


def quartalsende(datum_iso):
    """FRED datiert Quartale auf den ersten Tag (2026-04-01 = Q2) -> letzter Tag des Quartals."""
    d = datetime.date.fromisoformat(datum_iso)
    m = d.month + 3
    j = d.year + (m > 12)
    m = m - 12 if m > 12 else m
    return (datetime.date(j, m, 1) - datetime.timedelta(days=1)).isoformat()


def buffett_abrufen(get, jetzt):
    bip = fred_reihe(SERIE_BIP, get)
    aktien = fred_reihe(SERIE_AKTIEN, get)
    return {"reihe": [[d, round(q, 2)] for d, q in buffett_reihe(bip, aktien)],
            "aktien": [list(aktien[-1])], "bip": [list(bip[-1])],
            "quelle": f"FRED {SERIE_AKTIEN} / {SERIE_BIP}", "abruf": jetzt.isoformat(timespec="seconds")}


def buffett_schaetzen(d, kerzen):
    """Aktueller Stand: letzter Aktienwert x (S&P heute / S&P am Quartalsende) / juengstes BIP."""
    if not d or not d.get("aktien") or not d.get("bip") or not kerzen:
        return None
    datum, wert = d["aktien"][-1]
    ende = quartalsende(datum)
    basis = [k[4] for k in kerzen if k[0] <= ende]
    if not basis or kerzen[-1][0] <= ende:
        return None
    faktor = kerzen[-1][4] / basis[-1]
    return {"wert": wert / 1000.0 * faktor / d["bip"][-1][1] * 100.0, "datum": kerzen[-1][0], "basis": ende,
            "faktor": faktor}


# ---------------------------------------------------------------------------------------------------- Shiller / CAPE
def shiller_link(html_text):
    """Download-Link zu ie_data.xls aus der Seite von shillerdata.com."""
    for m in re.finditer(r'href="([^"]*ie_data\.xlsx?[^"]*)"', html_text or "", re.I):
        url = m.group(1).replace("&amp;", "&")
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = SHILLER_SEITE.rstrip("/") + url
        return url
    return None


def _monat(x):
    """Shiller-Datum 1871.01 / 1871.1 (=Oktober) -> 'YYYY-MM'."""
    f = _zahl(x)
    if f is None or not 1800 < f < 2200:
        return None
    s = f"{f:.2f}"
    j, m = int(s[:4]), int(s[5:7])
    return f"{j:04d}-{m:02d}" if 1 <= m <= 12 else None


def cape_aus_zeilen(zeilen):
    """Tabellenzeilen des Shiller-Blatts 'Data' -> {"cape": [[ym, wert]], "tr": [[ym, real_tr_preis]], "preis": [[ym, P]]}.
    Spalten werden ueber die Kopfzeile gefunden (Date / P / CAPE / Real Total Return Price)."""
    kopf = None
    for i, z in enumerate(zeilen[:40]):
        zellen = [str(c).strip().lower() if c is not None else "" for c in z]
        if "date" in zellen and "cape" in zellen:
            kopf = i
            break
    if kopf is None:
        raise ValueError("Kopfzeile mit 'Date' und 'CAPE' nicht gefunden – ist es Shillers ie_data-Datei?")
    breite = max(len(z) for z in zeilen[max(0, kopf - 5):kopf + 1])
    texte = []
    for j in range(breite):
        teile = [str(zeilen[r][j]).strip().lower() for r in range(max(0, kopf - 5), kopf + 1)
                 if j < len(zeilen[r]) and zeilen[r][j] not in (None, "")]
        texte.append(" ".join(teile))
    kz = [str(c).strip().lower() if c is not None else "" for c in zeilen[kopf]]
    sp_d, sp_c = kz.index("date"), kz.index("cape")
    sp_p = kz.index("p") if "p" in kz else None
    sp_tr = next((j for j, t in enumerate(texte) if kz[j] == "price" and "total" in t and "return" in t), None)
    cape, tr, preis = [], [], []
    for z in zeilen[kopf + 1:]:
        ym = _monat(z[sp_d]) if sp_d < len(z) else None
        if not ym:
            continue
        c = _zahl(z[sp_c]) if sp_c < len(z) else None
        if c is not None and c > 0:
            cape.append([ym, round(c, 2)])
        if sp_tr is not None and sp_tr < len(z) and (_zahl(z[sp_tr]) or 0) > 0:
            tr.append([ym, _zahl(z[sp_tr])])
        if sp_p is not None and sp_p < len(z) and (_zahl(z[sp_p]) or 0) > 0:
            preis.append([ym, _zahl(z[sp_p])])
    if len(cape) < 120:
        raise ValueError(f"nur {len(cape)} CAPE-Werte gefunden")
    return {"cape": cape, "tr": tr, "preis": preis}


def cape_aus_datei(inhalt, name="ie_data.xls"):
    """Bytes einer .xls/.xlsx/.csv-Datei -> wie cape_aus_zeilen."""
    import pandas as pd
    n = (name or "").lower()
    if n.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(inhalt), header=None, dtype=str, keep_default_na=False)
    else:
        try:
            df = pd.read_excel(io.BytesIO(inhalt), sheet_name="Data", header=None, dtype=object)
        except ValueError:
            df = pd.read_excel(io.BytesIO(inhalt), sheet_name=0, header=None, dtype=object)
    zeilen = [[None if (isinstance(c, float) and c != c) else c for c in z] for z in df.values.tolist()]
    return cape_aus_zeilen(zeilen)


def cape_abrufen(get, jetzt):
    """Automatischer Abruf (shillerdata.com, sonst Yale-Archiv) -> (daten | None, fehlertext | None)."""
    fehler = []
    kandidaten = []
    try:
        r = get(SHILLER_SEITE, timeout=30)
        if r.status_code == 200 and shiller_link(r.text):
            kandidaten.append(shiller_link(r.text))
        else:
            fehler.append(f"shillerdata.com: HTTP {r.status_code}" if r.status_code != 200
                          else "shillerdata.com: kein Download-Link gefunden")
    except Exception as ex:
        fehler.append(f"shillerdata.com: {type(ex).__name__}")
    kandidaten.append(SHILLER_ALT)
    for url in kandidaten:
        try:
            r = get(url, timeout=60)
            if r.status_code != 200:
                fehler.append(f"{url.split('/')[2]}: HTTP {r.status_code}")
                continue
            d = cape_aus_datei(r.content, "ie_data.xls")
        except Exception as ex:
            fehler.append(f"{url.split('/')[2]}: {type(ex).__name__}")
            continue
        d.update(quelle="automatisch: " + url.split("/")[2], abruf=jetzt.isoformat(timespec="seconds"))
        return d, None
    return None, "; ".join(fehler)


def cape_schaetzen(d, kerzen):
    """Letzter CAPE x (S&P heute / S&P-Monatsdurchschnitt des letzten CAPE-Monats)."""
    if not d or not d.get("cape") or not kerzen:
        return None
    ym, wert = d["cape"][-1]
    monat = [k[4] for k in kerzen if k[0][:7] == ym]
    if not monat:
        return None
    faktor = kerzen[-1][4] / (sum(monat) / len(monat))
    return {"wert": wert * faktor, "datum": kerzen[-1][0], "basis": ym, "faktor": faktor}


def rendite_nach_cape(d, jahre=10, gruppen=5):
    """Historischer Kontext: reale Gesamtrendite p.a. ueber `jahre` je CAPE-Quintil.
    -> [{"von", "bis", "n", "mittel", "min", "max"}] (aufsteigend nach CAPE) oder []"""
    tr = dict((ym, v) for ym, v in d.get("tr") or [])
    paare = []
    for ym, c in d.get("cape") or []:
        j, m = int(ym[:4]), ym[5:]
        spaeter = f"{j + jahre:04d}-{m}"
        if ym in tr and spaeter in tr:
            paare.append((c, (tr[spaeter] / tr[ym]) ** (1 / jahre) - 1))
    if len(paare) < gruppen * 20:
        return []
    paare.sort()
    aus = []
    for g in range(gruppen):
        teil = paare[g * len(paare) // gruppen:(g + 1) * len(paare) // gruppen]
        r = [x[1] for x in teil]
        aus.append({"von": teil[0][0], "bis": teil[-1][0], "n": len(teil), "mittel": sum(r) / len(r),
                    "min": min(r), "max": max(r)})
    return aus


# ---------------------------------------------------------------------------------------------------- Auswertung
def kennzahl(reihe, schaetzung=None):
    """[[datum, wert]] (+ Schaetzung) -> Kachel-Daten."""
    if not reihe:
        return None
    werte = [w for _, w in reihe]
    aktuell = schaetzung["wert"] if schaetzung else werte[-1]
    p = perzentil(werte, aktuell)
    name, farbe = zone(p)
    s = sorted(werte)
    return {"wert": aktuell, "geschaetzt": bool(schaetzung), "datum": schaetzung["datum"] if schaetzung else reihe[-1][0],
            "offiziell": werte[-1], "offiziell_datum": reihe[-1][0], "perzentil": p, "zone": name, "farbe": farbe,
            "mittel": sum(werte) / len(werte), "median": s[len(s) // 2], "min": s[0], "max": s[-1],
            "max_datum": max(reihe, key=lambda x: x[1])[0], "seit": reihe[0][0]}


def braucht_abruf(teil, jetzt, max_tage):
    a = _alter_tage((teil or {}).get("abruf_versuch") or (teil or {}).get("abruf"), jetzt)
    return a is None or a >= max_tage
