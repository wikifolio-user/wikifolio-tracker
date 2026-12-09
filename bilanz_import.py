"""Bilanz-Import mit automatischer Erkennung (ohne Streamlit, ohne KI, ohne Netzwerk).

Liest beliebig aufgebaute Excel/CSV-Tabellen, Text-PDFs (Jahresabschluss) und DATEV-Summen-und-Saldenlisten
(SKR03/SKR04) und schlaegt eine Zuordnung der Zeilen zu Standardpositionen vor - mit Treffer-Sicherheit.
Gerechnet wird erst, nachdem der Nutzer die Zuordnung in der Vorschau bestaetigt hat (bilanz_ui.py).

Datenschutz: Alles passiert im Speicher dieses Prozesses. Es gibt keinen Netzwerkaufruf und keine Ablage.

Ergebnis von erkennen(): {"datei", "format", "perioden": [int|None, ...], "zeilen": [{"roh", "key", "sicherheit",
"werte": [float|None je Periode], "notiz"}], "hinweise": [str], "faktor": 1|1000}
"""
from __future__ import annotations

import csv
import difflib
import io
import re
import unicodedata

import pandas as pd

import bilanz as B

# ------------------------------------------------------------------------------------------------ Positionen
# Reihenfolge der Synonyme: zuerst die Summenposition, dann Unterpositionen. Ergaenzt bilanz.SYNONYME.
SYNONYME = {k: list(v) for k, v in B.SYNONYME.items()}
_EXTRA = {
    "bilanzsumme": ["summe der aktiva", "summe der passiva", "aktiva", "passiva", "bilanzsumme aktiva"],
    "liquide_mittel": ["kassenbestand, bundesbankguthaben, guthaben bei kreditinstituten und schecks",
                       "guthaben bei kreditinstituten", "bank", "kasse", "zahlungsmittel"],
    "verbindlichkeiten": ["verbindlichkeiten"],
    "bankverbindlichkeiten": ["verbindlichkeiten gegenüber kreditinstituten", "bankverbindlichkeiten",
                              "verbindlichkeiten gegenueber kreditinstituten", "darlehen", "bankdarlehen"],
    "ebit": ["ergebnis vor zinsen und steuern"],
    "ebitda": ["ebitda"],
    "abschreibungen": ["abschreibungen auf immaterielle vermögensgegenstände des anlagevermögens und sachanlagen",
                       "abschreibungen auf sachanlagen"],
    "zinsaufwand": ["zinsen und ähnliche aufwendungen", "zinsaufwand", "zinsaufwendungen"],
    "steuern": ["steuern vom einkommen und vom ertrag", "ertragsteuern", "ertragssteuern"],
    "personalaufwand": ["personalaufwand", "personalkosten"],
    "jahresueberschuss": ["jahresüberschuss/jahresfehlbetrag", "jahresfehlbetrag", "ergebnis nach steuern"],
}
for _k, _l in _EXTRA.items():
    SYNONYME.setdefault(_k, [])
    SYNONYME[_k] += [s for s in _l if s not in SYNONYME[_k]]

NAMEN = {**B.NAMEN, "bankverbindlichkeiten": "Verbindlichkeiten ggü. Kreditinstituten", "ebitda": "EBITDA",
         "zinsaufwand": "Zinsaufwand", "steuern": "Steuern vom Einkommen und Ertrag",
         "personalaufwand": "Personalaufwand"}
POSITIONEN = list(SYNONYME)                     # gueltige Zuordnungsziele

_FUELLWOERTER = r"\b(summe|gesamt|insgesamt|total|in t?eur|t?eur|t€|€)\b"


def _basis(text) -> str:
    """Kleinbuchstaben, Umlaute vereinheitlicht, Gliederung ("A.", "II.", "1.", "a)") und Satzzeichen weg."""
    t = unicodedata.normalize("NFC", str(text)).strip().lower()
    t = t.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss").replace("&", " und ")
    for _ in range(3):
        t = re.sub(r"^\s*(\(?[a-z]\)|[a-z]\.|[0-9]+\.?|[ivx]+\.|\(?[0-9]+\))\s+", "", t)
    t = re.sub(r"[:;*]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" .-")


def _ohne_fuell(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(_FUELLWOERTER, " ", t)).strip(" .-,")


_EXAKT = {}
for _k, _l in SYNONYME.items():
    for _i, _s in enumerate(_l):
        _EXAKT.setdefault(_basis(_s), (_k, _i))
_ALLE = list(_EXAKT)


def zuordnen(text) -> tuple[str | None, float]:
    """Zeilenbeschriftung -> (Positionsschluessel, Sicherheit 0..1). Unbekannt -> (None, 0)."""
    b = _basis(text)
    if not b or re.fullmatch(r"[\d\s.,%-]*", b):
        return None, 0.0
    if b in _EXAKT:
        return _EXAKT[b][0], 1.0
    o = _ohne_fuell(b)
    if o in _EXAKT:
        return _EXAKT[o][0], 0.9
    # laengere Bezeichnung, die mit einem Synonym beginnt (z. B. "Forderungen aus L+L davon ...") -> unsicher
    for s in sorted(_ALLE, key=len, reverse=True):
        if len(s) >= 5 and (o.startswith(s + " ") or o.startswith(s + ",")):
            return _EXAKT[s][0], 0.6
    nah = difflib.get_close_matches(o, _ALLE, n=1, cutoff=0.86)
    if nah:
        return _EXAKT[nah[0]][0], 0.7
    return None, 0.0


# ------------------------------------------------------------------------------------------------ Perioden
_JAHR = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?!\d)")
_AKTUELL = re.compile(r"\b(aktuell|geschaeftsjahr|gj|berichtsjahr|ist)\b")
_VORJAHR = re.compile(r"\b(vorjahr|vj|vorjahreswert)\b")


def periode_aus_kopf(text, gj: int | None = None) -> int | None:
    """Spaltenkopf -> Jahr. "31.12.2024", "GJ 2024", "2024" -> 2024; "Vorjahr" -> gj-1; "Aktuell" -> gj."""
    t = _basis(text) if text is not None else ""
    jahre = _JAHR.findall(t)
    if jahre:
        return int(jahre[-1])
    if gj and _VORJAHR.search(t):
        return gj - 1
    if gj and _AKTUELL.search(t):
        return gj
    return None


def _faktor(texte) -> int:
    t = " ".join(_basis(x) for x in texte if x is not None)
    return 1000 if re.search(r"\b(teur|t€|tsd\.? ?(eur|€)|in tausend)\b", t) else 1


# ------------------------------------------------------------------------------------------------ Tabellen
def _ist_zahl(x) -> bool:
    return B._zahl(x) is not None if not isinstance(x, str) or re.search(r"\d", x) else False


def _blatt_erkennen(df: pd.DataFrame, gj: int | None) -> dict | None:
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    df.columns = range(df.shape[1])
    if df.empty or df.shape[1] < 2:
        return None
    # Beschriftungsspalte: die mit den meisten erkannten Positionen (sonst die mit dem meisten Text)
    def punkte(c):
        werte = df[c].dropna().astype(str)
        return (sum(1 for x in werte if zuordnen(x)[0]),
                sum(1 for x in werte if re.search(r"[a-zA-ZäöüÄÖÜ]{3}", x)))
    label = max(df.columns, key=punkte)
    # Zahlenspalten: mind. 40 % der Zeilen mit Beschriftung sind Zahlen
    mit_label = df[df[label].notna()]
    zahl_sp = [c for c in df.columns if c != label and len(mit_label)
               and sum(_ist_zahl(x) for x in mit_label[c]) >= max(2, 0.4 * len(mit_label))]
    if not zahl_sp:
        return None
    # Kopfzeile: erste Zeile oberhalb der ersten Datenzeile, die in den Zahlenspalten Text/Jahre traegt
    erste_daten = next((i for i in range(len(df)) if any(_ist_zahl(df.at[i, c]) for c in zahl_sp)
                        and zuordnen(df.at[i, label])[0]), 0)
    kopf_txt = {c: None for c in zahl_sp}
    for i in range(erste_daten - 1, -1, -1):
        zeile = {c: df.at[i, c] for c in zahl_sp}
        if any(pd.notna(v) and periode_aus_kopf(v, gj) for v in zeile.values()):
            kopf_txt = {c: (str(v) if pd.notna(v) else None) for c, v in zeile.items()}
            break
    # Zahl-Spalten ohne Jahreskopf, deren Kopf nach Kommentar aussieht (z. B. "Veraenderung %"), verwerfen
    perioden, spalten = [], []
    for c in zahl_sp:
        k = kopf_txt.get(c)
        if k and re.search(r"(veraend|abweich|%|anteil|delta|diff)", _basis(k)) and not periode_aus_kopf(k, gj):
            continue
        spalten.append(c)
        perioden.append(periode_aus_kopf(k, gj) if k else None)
    if not spalten:
        return None
    if gj and all(p is None for p in perioden):          # ohne Kopf: erste Spalte = GJ, dann Vorjahre
        perioden = [gj - i for i in range(len(spalten))]
    faktor = _faktor([*(str(df.at[i, label]) for i in range(min(len(df), erste_daten + 1))),
                      *(kopf_txt.get(c) for c in spalten)])
    zeilen = []
    for i in range(erste_daten, len(df)):
        roh = df.at[i, label]
        if pd.isna(roh):
            continue
        werte = [B._zahl(df.at[i, c]) for c in spalten]
        if all(w is None for w in werte):
            continue
        key, sich = zuordnen(roh)
        zeilen.append({"roh": str(roh).strip(), "key": key, "sicherheit": sich,
                       "werte": [None if w is None else w * faktor for w in werte], "notiz": ""})
    return {"perioden": perioden, "zeilen": zeilen, "faktor": faktor} if zeilen else None


def _tabellen(bytes_, endung, gj):
    if endung in (".xlsx", ".xlsm", ".xls"):
        blaetter = pd.read_excel(io.BytesIO(bytes_), sheet_name=None, header=None)
    else:
        text = bytes_.decode("utf-8-sig", errors="replace")
        if text.count(";") < text.count(",") / 3 and text.count("\t") < 3:
            sep = ","
        else:
            sep = ";" if text.count(";") >= text.count("\t") else "\t"

        zeilen = list(csv.reader(io.StringIO(text), delimiter=sep))
        breite = max((len(z) for z in zeilen), default=0)
        blaetter = {"CSV": pd.DataFrame([z + [None] * (breite - len(z)) for z in zeilen]).replace("", None)}
    ergebnisse = []
    for name, df in blaetter.items():
        if _ist_susa(df):
            ergebnisse.append(("susa", name, df))
            continue
        e = _blatt_erkennen(df, gj)
        if e:
            ergebnisse.append(("tabelle", name, e))
    return ergebnisse


# ------------------------------------------------------------------------------------------------ PDF
_ZAHL_PDF = r"\(?-?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\)?-?"
_PDF_ZEILE = re.compile(rf"^(?P<label>.*?[A-Za-zÄÖÜäöüß].*?)\s+(?P<zahlen>(?:{_ZAHL_PDF}\s+){{0,3}}{_ZAHL_PDF})\s*$")


def _pdf_zahl(s: str) -> float | None:
    neg = s.startswith("(") and s.endswith(")") or s.endswith("-")
    z = B._zahl(s.strip("()").rstrip("-"))
    return None if z is None else (-abs(z) if neg else z)


def pdf_text(bytes_) -> str:
    from pypdf import PdfReader
    leser = PdfReader(io.BytesIO(bytes_))
    return "\n".join((s.extract_text() or "") for s in leser.pages)


def pdf_erkennen(text: str, gj: int | None) -> dict:
    zeilen, perioden, hinweise = [], [], []
    kopf_zeilen = []
    for z in text.splitlines():
        z = z.strip()
        if not z:
            continue
        jahre = _JAHR.findall(z)
        if len(jahre) >= 2 and not perioden and len(z) < 120:
            perioden = [int(j) for j in jahre[:3]]
            kopf_zeilen.append(z)
            continue
        m = _PDF_ZEILE.match(z)
        if not m:
            kopf_zeilen.append(z) if len(kopf_zeilen) < 40 else None
            continue
        label = re.sub(r"\s+\d{1,3}$", "", m.group("label")).strip()      # Anhang-Verweis am Ende weg
        key, sich = zuordnen(label)
        if not key:
            continue
        werte = [_pdf_zahl(x) for x in m.group("zahlen").split()]
        if len(werte) == 1 and re.fullmatch(r"(19|20)\d\d", m.group("zahlen").strip()):
            continue                                                       # nur eine Jahreszahl
        zeilen.append({"roh": label, "key": key, "sicherheit": min(sich, 0.9), "werte": werte, "notiz": ""})
    if not zeilen:
        hinweise.append("Im PDF wurde keine lesbare Position gefunden. Gescannte PDFs (Bilder ohne Textebene) "
                        "werden nicht unterstützt – bitte als Excel/CSV oder Text-PDF hochladen.")
        return {"perioden": [], "zeilen": [], "faktor": 1, "hinweise": hinweise}
    n = max(len(z["werte"]) for z in zeilen)
    if len(perioden) < n:
        perioden = (perioden + [None] * n)[:n]
        if gj and all(p is None for p in perioden):
            perioden = [gj - i for i in range(n)]
    perioden = perioden[:n]
    for z in zeilen:                                                      # rechtsbuendig: fehlende Vorjahre leer
        z["werte"] = (z["werte"] + [None] * n)[:n]
    faktor = _faktor(kopf_zeilen)
    if faktor != 1:
        for z in zeilen:
            z["werte"] = [None if w is None else w * faktor for w in z["werte"]]
        hinweise.append("Werte im PDF in TEUR – mit 1.000 multipliziert.")
    hinweise.append("PDF-Erkennung liest Text zeilenweise; mehrspaltige Layouts bitte in der Vorschau prüfen.")
    return {"perioden": perioden, "zeilen": zeilen, "faktor": faktor, "hinweise": hinweise}


# ------------------------------------------------------------------------------------------------ DATEV-SuSa
# Kontenbereiche als NAEHERUNG (Standardkontenrahmen; individuelle Konten koennen abweichen) -> Vorschau pruefen.
# (von, bis, Gruppe). Gruppen: Bestandskonten av/vorraete/forderungen/liquide/umlauf_sonst/rap_aktiv/ek/
# rueckst/verb/bank/rap_passiv; Erfolgskonten umsatz/ertrag_sonst/aufwand/abschr/personal/zins/steuern.
KONTEN = {
    "SKR03": [
        (1, 599, "av"), (600, 629, "verb"), (630, 699, "bank"), (700, 799, "verb"), (800, 899, "ek"),
        (900, 949, "ek"), (950, 979, "rueckst"), (980, 989, "rap_aktiv"), (990, 999, "rap_passiv"),
        (1000, 1299, "liquide"), (1300, 1399, "umlauf_sonst"), (1400, 1599, "forderungen"),
        (1600, 1799, "verb"), (1800, 1999, "ek"),
        (2100, 2199, "zins"), (2200, 2299, "steuern"), (2000, 2099, "aufwand"), (2300, 2499, "aufwand"),
        (2500, 2999, "ertrag_sonst"),
        (3000, 3969, "aufwand"), (3970, 3999, "vorraete"),
        (4100, 4199, "personal"), (4820, 4899, "abschr"), (4000, 4999, "aufwand"),
        (7000, 7999, "vorraete"),
        (8000, 8799, "umsatz"), (8800, 8999, "ertrag_sonst"),
    ],
    "SKR04": [
        (1, 999, "av"), (1000, 1199, "vorraete"), (1200, 1499, "forderungen"), (1500, 1599, "umlauf_sonst"),
        (1600, 1899, "liquide"), (1900, 1999, "rap_aktiv"), (2000, 2999, "ek"), (3000, 3099, "rueckst"),
        (3150, 3199, "bank"), (3100, 3899, "verb"), (3900, 3999, "rap_passiv"),
        (4000, 4799, "umsatz"), (4800, 4999, "ertrag_sonst"), (5000, 5999, "aufwand"),
        (6000, 6199, "personal"), (6200, 6299, "abschr"), (6300, 6999, "aufwand"),
        (7000, 7299, "ertrag_sonst"), (7300, 7399, "zins"), (7400, 7599, "aufwand"),
        (7600, 7649, "steuern"), (7650, 7999, "aufwand"),
    ],
}
ERFOLG = {"umsatz", "ertrag_sonst", "aufwand", "abschr", "personal", "zins", "steuern"}


def _gruppe(rahmen: str, konto: int) -> str | None:
    for von, bis, g in KONTEN[rahmen]:
        if von <= konto <= bis:
            return g
    return None


def _ist_susa(df: pd.DataFrame) -> bool:
    kopf = " ".join(_basis(x) for x in df.head(15).fillna("").astype(str).values.ravel())
    return bool(re.search(r"\bkonto\b", kopf)) and bool(re.search(r"(saldo|soll|haben|eb-wert|eb wert)", kopf))


def susa_lesen(df: pd.DataFrame) -> tuple[list[tuple[int, str, float]], list[str]]:
    """-> [(Kontonummer, Bezeichnung, Saldo mit Soll positiv)], Hinweise."""
    df = df.fillna("").astype(str)
    kz = next(i for i in range(min(15, len(df))) if any(re.search(r"\bkonto\b", _basis(x)) for x in df.iloc[i]))
    kopf = [_basis(x) for x in df.iloc[kz]]
    daten = df.iloc[kz + 1:]
    def spalte(*muster, ausser=()):
        for i, k in enumerate(kopf):
            if any(re.search(m, k) for m in muster) and not any(re.search(a, k) for a in ausser):
                return i
        return None
    c_konto = spalte(r"^konto(nummer|-?nr\.?)?$", r"\bkonto\b", ausser=(r"bezeichn|beschrift|name",))
    c_name = spalte(r"bezeichn|beschrift|kontoname|name")
    c_saldo = spalte(r"^saldo$", r"saldo (aktuell|kumul|bis)", r"endsaldo|schlusssaldo", r"\bsaldo\b",
                     ausser=(r"soll|haben|s/h|vortrag|eb",))
    c_sh = spalte(r"^s/?h$", r"soll/haben")
    c_soll, c_haben = spalte(r"saldo soll"), spalte(r"saldo haben")
    if c_soll is None and c_saldo is None:
        c_soll, c_haben = spalte(r"\bsoll\b", ausser=(r"haben", r"s/h")), spalte(r"\bhaben\b", ausser=(r"soll",))
    hinweise = []
    konten = []
    for _, z in daten.iterrows():
        nr = re.sub(r"\D", "", z.iloc[c_konto]) if c_konto is not None else ""
        if not nr:
            continue
        name = z.iloc[c_name] if c_name is not None else ""
        if c_saldo is not None:
            s = _pdf_zahl(z.iloc[c_saldo].replace(" ", "")) or 0.0
            sh = _basis(z.iloc[c_sh]) if c_sh is not None else ""
            if sh.startswith("h"):
                s = -abs(s)
            elif sh.startswith("s"):
                s = abs(s)
        else:
            s = (B._zahl(z.iloc[c_soll]) or 0.0) - (B._zahl(z.iloc[c_haben]) or 0.0)
        konten.append((int(nr), name, s))
    if c_saldo is None:
        hinweise.append("SuSa ohne Saldo-Spalte: Saldo aus Soll − Haben gebildet.")
    return konten, hinweise


def kontenrahmen_raten(konten) -> str:
    """Erloese stehen im SKR03 in 8xxx, im SKR04 in 4xxx (jeweils Haben = negativ)."""
    h8 = -sum(s for k, _, s in konten if 8000 <= k <= 8799 and s < 0)
    h4 = -sum(s for k, _, s in konten if 4000 <= k <= 4799 and s < 0)
    return "SKR04" if h4 > h8 else "SKR03"


def susa_auswerten(konten, rahmen: str) -> tuple[dict[str, float], list[str]]:
    """Konten -> Standardpositionen (eine Periode). Vorzeichen: Aktiva/Aufwand Soll (+), Passiva/Ertrag Haben (−)."""
    g = {}
    unbekannt = 0
    for nr, _, s in konten:
        if nr >= 9000 or nr == 0:
            continue                                     # Vortrags-/Statistikkonten
        k = _gruppe(rahmen, nr)
        if k is None:
            unbekannt += 1
            continue
        g[k] = g.get(k, 0.0) + s
    jue = -sum(v for k, v in g.items() if k in ERFOLG)
    av, vor, ford, liq = g.get("av", 0.0), g.get("vorraete", 0.0), g.get("forderungen", 0.0), g.get("liquide", 0.0)
    uv = vor + ford + liq + g.get("umlauf_sonst", 0.0)
    aufwand_betrieb = g.get("aufwand", 0.0) + g.get("abschr", 0.0) + g.get("personal", 0.0)
    w = {
        "anlagevermoegen": av, "vorraete": vor, "forderungen": ford, "liquide_mittel": liq,
        "umlaufvermoegen": uv, "bilanzsumme": av + uv + g.get("rap_aktiv", 0.0),
        "eigenkapital": -g.get("ek", 0.0) + jue, "rueckstellungen": -g.get("rueckst", 0.0),
        "bankverbindlichkeiten": -g.get("bank", 0.0),
        "verbindlichkeiten": -(g.get("verb", 0.0) + g.get("bank", 0.0)),
        "umsatz": -g.get("umsatz", 0.0), "abschreibungen": g.get("abschr", 0.0),
        "personalaufwand": g.get("personal", 0.0), "zinsaufwand": g.get("zins", 0.0),
        "steuern": g.get("steuern", 0.0), "jahresueberschuss": jue,
        "ebit": -g.get("umsatz", 0.0) - g.get("ertrag_sonst", 0.0) - aufwand_betrieb,
    }
    hinweise = [f"DATEV-SuSa nach {rahmen} zugeordnet (Näherung über Standard-Kontenbereiche – eigene Konten "
                "können abweichen).",
                "Eigenkapital enthält das noch nicht gebuchte Jahresergebnis.",
                "EBIT ≈ Umsatz + sonstige Erträge − betrieblicher Aufwand (Zinserträge und Beteiligungserträge "
                "sind in den sonstigen Erträgen enthalten)."]
    if unbekannt:
        hinweise.append(f"{unbekannt} Konten lagen außerhalb der bekannten Bereiche und wurden nicht berücksichtigt.")
    return w, hinweise


def _susa_erkennung(df, gj, rahmen=None):
    konten, h = susa_lesen(df)
    if not konten:
        return None
    rahmen = rahmen or kontenrahmen_raten(konten)
    w, h2 = susa_auswerten(konten, rahmen)
    zeilen = [{"roh": f"{NAMEN.get(k, k)} (aus Konten)", "key": k, "sicherheit": 0.8, "werte": [v], "notiz": "SuSa"}
              for k, v in w.items() if v]
    return {"perioden": [gj], "zeilen": zeilen, "faktor": 1, "hinweise": h + h2, "rahmen": rahmen}


# ------------------------------------------------------------------------------------------------ Einstieg
def _doppelte_aufloesen(zeilen, n):
    """Pro Position nur den besten Vorschlag aktiv lassen: hoechste Sicherheit, dann groesster Betrag."""
    beste = {}
    for i, z in enumerate(zeilen):
        if not z["key"]:
            continue
        betrag = max((abs(w) for w in z["werte"] if w is not None), default=0)
        rang = (z["sicherheit"], betrag)
        if z["key"] not in beste or rang > beste[z["key"]][0]:
            beste[z["key"]] = (rang, i)
    for i, z in enumerate(zeilen):
        if z["key"] and beste[z["key"]][1] != i:
            z["notiz"] = f"doppelt zu „{NAMEN.get(z['key'], z['key'])}“ – ignoriert"
            z["key"] = None
    return zeilen


def erkennen(dateiname: str, bytes_: bytes, gj: int | None = None, rahmen: str | None = None) -> dict:
    """Datei -> Erkennungsvorschlag. Wirft ValueError mit allgemeiner Meldung (ohne Dateiinhalt)."""
    endung = ("." + dateiname.rsplit(".", 1)[-1].lower()) if "." in dateiname else ""
    hinweise = []
    if endung == ".pdf":
        try:
            text = pdf_text(bytes_)
        except Exception:
            raise ValueError("PDF konnte nicht gelesen werden (verschlüsselt oder beschädigt?).") from None
        e = pdf_erkennen(text, gj)
        fmt = "pdf"
    elif endung in (".xlsx", ".xlsm", ".xls", ".csv", ".txt"):
        try:
            gefunden = _tabellen(bytes_, endung, gj)
        except Exception:
            raise ValueError("Tabelle konnte nicht gelesen werden (Format prüfen).") from None
        susa = [x for x in gefunden if x[0] == "susa"]
        if susa:
            e = _susa_erkennung(susa[0][2], gj, rahmen)
            fmt = "susa"
            if e is None:
                raise ValueError("Summen- und Saldenliste erkannt, aber keine Konten gelesen.")
        else:
            tab = [x for x in gefunden if x[0] == "tabelle"]
            if not tab:
                raise ValueError("Keine Tabelle mit Positionen und Zahlen gefunden.")
            # mehrere Blaetter (z. B. Bilanz + GuV): zusammenfuehren, Perioden des ersten Blatts massgeblich
            e = tab[0][2]
            fmt = "tabelle"
            for _, name, t in tab[1:]:
                if t["perioden"] == e["perioden"] or len(t["perioden"]) == len(e["perioden"]):
                    e["zeilen"] += t["zeilen"]
                else:
                    hinweise.append(f"Blatt „{name}“ hat andere Spalten und wurde nicht übernommen.")
            if len(tab) > 1:
                hinweise.append(f"{len(tab)} Tabellenblätter zusammengeführt.")
    else:
        raise ValueError("Dateityp nicht unterstützt (Excel, CSV oder PDF).")
    n = len(e["perioden"])
    e["zeilen"] = _doppelte_aufloesen(e["zeilen"], n)
    if any(p is None for p in e["perioden"]):
        hinweise.append("Nicht jede Spalte hat ein erkennbares Jahr – bitte in der Vorschau zuordnen.")
    return {"datei": dateiname, "format": fmt, "perioden": e["perioden"], "zeilen": e["zeilen"],
            "hinweise": hinweise + e.get("hinweise", []), "faktor": e.get("faktor", 1), "rahmen": e.get("rahmen")}


def zusammenfuehren(erkennungen: list[dict]) -> tuple[dict[str, dict[int, float]], list[str]]:
    """Bestaetigte Erkennungen -> {key: {jahr: wert}}. Mehrere Zeilen mit gleicher Position werden addiert;
    dasselbe Jahr aus mehreren Dateien: die spaetere Datei gewinnt (Hinweis)."""
    werte: dict[str, dict[int, float]] = {}
    hinweise = []
    for e in erkennungen:
        je_datei: dict[str, dict[int, float]] = {}
        for z in e["zeilen"]:
            if not z.get("key"):
                continue
            for j, w in zip(e["perioden"], z["werte"]):
                if j is None or w is None:
                    continue
                d = je_datei.setdefault(z["key"], {})
                d[int(j)] = d.get(int(j), 0.0) + float(w)
        for k, d in je_datei.items():
            for j, w in d.items():
                if j in werte.get(k, {}) and abs(werte[k][j] - w) > 0.5:
                    hinweise.append(f"{NAMEN.get(k, k)} {j}: mehrere Dateien – Wert aus „{e['datei']}“ verwendet.")
                werte.setdefault(k, {})[j] = w
    return werte, sorted(set(hinweise))
