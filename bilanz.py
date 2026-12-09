"""Bilanzauswertung - Rechenkern (ohne Streamlit): liest Bilanz/GuV (Excel/CSV: Position | Aktuell | Vorjahr),
berechnet die Kennzahlen fest im Code. Automatische Erkennung beliebiger Dateien: bilanz_import.py,
Mehrjahres-Auswertung und Firmenbewertung: firmenwert.py, Oberflaeche: bilanz_ui.py. Kein KI-Aufruf.
Vorlage erzeugen: python bilanz.py --vorlage vorlage.xlsx
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# 1. Positionen und Synonyme (bei Bedarf fuer DATEV-/Kundenexporte erweitern)
# ---------------------------------------------------------------------------
SYNONYME: dict[str, list[str]] = {
    "bilanzsumme": ["bilanzsumme", "summe aktiva", "summe passiva", "gesamtkapital"],
    "anlagevermoegen": ["anlagevermögen", "anlagevermoegen"],
    "umlaufvermoegen": ["umlaufvermögen", "umlaufvermoegen"],
    "vorraete": ["vorräte", "vorraete"],
    "forderungen": ["forderungen", "forderungen aus lieferungen und leistungen",
                    "forderungen und sonstige vermögensgegenstände"],
    "liquide_mittel": ["liquide mittel", "kassenbestand", "bankguthaben", "flüssige mittel",
                       "kassenbestand, guthaben bei kreditinstituten"],
    "eigenkapital": ["eigenkapital"],
    "rueckstellungen": ["rückstellungen", "rueckstellungen"],
    "verbindlichkeiten_kurzfristig": ["kurzfristige verbindlichkeiten",
                                      "verbindlichkeiten bis 1 jahr",
                                      "verbindlichkeiten restlaufzeit bis 1 jahr"],
    "verbindlichkeiten_langfristig": ["langfristige verbindlichkeiten",
                                      "verbindlichkeiten über 1 jahr",
                                      "verbindlichkeiten restlaufzeit über 1 jahr"],
    "umsatz": ["umsatz", "umsatzerlöse", "umsatzerloese", "erlöse"],
    "ebit": ["ebit", "betriebsergebnis", "operatives ergebnis"],
    "abschreibungen": ["abschreibungen"],
    "jahresueberschuss": ["jahresüberschuss", "jahresueberschuss", "jahresergebnis",
                          "jahresüberschuss/-fehlbetrag", "gewinn"],
}

NAMEN = {"bilanzsumme": "Bilanzsumme", "anlagevermoegen": "Anlagevermögen", "umlaufvermoegen": "Umlaufvermögen",
         "vorraete": "Vorräte", "forderungen": "Forderungen", "liquide_mittel": "Liquide Mittel",
         "eigenkapital": "Eigenkapital", "rueckstellungen": "Rückstellungen", "verbindlichkeiten": "Verbindlichkeiten",
         "verbindlichkeiten_kurzfristig": "Kurzfristige Verbindlichkeiten",
         "verbindlichkeiten_langfristig": "Langfristige Verbindlichkeiten", "umsatz": "Umsatz", "ebit": "EBIT",
         "abschreibungen": "Abschreibungen", "jahresueberschuss": "Jahresüberschuss"}

PFLICHT = ["bilanzsumme", "eigenkapital", "anlagevermoegen", "umlaufvermoegen",
           "verbindlichkeiten_kurzfristig", "umsatz", "jahresueberschuss"]

BILANZ_FELDER = ["bilanzsumme", "eigenkapital", "rueckstellungen", "verbindlichkeiten",
                 "verbindlichkeiten_kurzfristig", "verbindlichkeiten_langfristig",
                 "anlagevermoegen", "umlaufvermoegen", "vorraete", "forderungen",
                 "liquide_mittel"]
GUV_FELDER = ["umsatz", "ebit", "abschreibungen", "jahresueberschuss"]


def _normalisieren(text: str) -> str:
    text = str(text).strip().lower()
    text = re.sub(r"^([a-z]|[0-9]+|[ivx]+)[.)]\s+", "", text)  # Gliederung "A. ", "1. ", "II. " entfernen
    text = text.rstrip(":").strip()
    return re.sub(r"\s+", " ", text)


_LOOKUP = {_normalisieren(s): key for key, liste in SYNONYME.items() for s in liste}


def _zahl(wert) -> float | None:
    """Wandelt '1.250.000,50', '1250000.5', '-3.000' oder leere Zellen in float/None."""
    if wert is None or (isinstance(wert, float) and pd.isna(wert)):
        return None
    if isinstance(wert, (int, float)):
        return float(wert)
    s = str(wert).strip().replace("€", "").replace(" ", "")
    if not s or s == "-":
        return None
    if "," in s:  # deutsches Format 1.250.000,50
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # 1.250.000 oder -5.000 (Tausenderpunkte)
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 2. Einlesen
# ---------------------------------------------------------------------------
def daten_einlesen(quelle, name: str | None = None) -> tuple[dict[str, dict], list[str]]:
    """quelle: Pfad oder Datei-Objekt (z. B. Streamlit-Upload); name bestimmt bei Datei-Objekten das Format."""
    endung = Path(name or getattr(quelle, "name", None) or str(quelle)).suffix.lower()
    if endung in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(quelle, header=0)
    else:
        df = pd.read_csv(quelle, sep=None, engine="python", header=0)
    if df.shape[1] < 3:
        raise ValueError("Erwartet drei Spalten: Position | Aktuell | Vorjahr")

    werte: dict[str, dict] = {}
    unbekannt: list[str] = []
    for _, zeile in df.iloc[:, :3].iterrows():
        name = zeile.iloc[0]
        if pd.isna(name):
            continue
        key = _LOOKUP.get(_normalisieren(name))
        if key is None:
            unbekannt.append(str(name))
            continue
        werte[key] = {"aktuell": _zahl(zeile.iloc[1]), "vorjahr": _zahl(zeile.iloc[2])}
    return werte, unbekannt


# ---------------------------------------------------------------------------
# 3. Kennzahlen
# ---------------------------------------------------------------------------
def _div(a, b, prozent=True):
    if a is None or b is None or b == 0:
        return None
    return round(a / b * (100 if prozent else 1), 1)


def _kennzahlen_fuer(w: dict[str, float | None]) -> dict[str, float | None]:
    g = w.get
    ek, bs, av, uv = g("eigenkapital"), g("bilanzsumme"), g("anlagevermoegen"), g("umlaufvermoegen")
    kfv, lfv = g("verbindlichkeiten_kurzfristig"), g("verbindlichkeiten_langfristig")
    lm, ford = g("liquide_mittel"), g("forderungen")
    umsatz, ebit, jue = g("umsatz"), g("ebit"), g("jahresueberschuss")
    fremdkapital = (bs - ek) if (bs is not None and ek is not None) else None

    return {
        "eigenkapitalquote_pct": _div(ek, bs),
        "verschuldungsgrad_pct": _div(fremdkapital, ek),
        "liquiditaet_1_grades_pct": _div(lm, kfv),
        "liquiditaet_2_grades_pct": _div((lm or 0) + (ford or 0), kfv) if lm is not None or ford is not None else None,
        "liquiditaet_3_grades_pct": _div(uv, kfv),
        "working_capital": round(uv - kfv, 2) if uv is not None and kfv is not None else None,
        "anlagendeckungsgrad_1_pct": _div(ek, av),
        "anlagendeckungsgrad_2_pct": _div((ek or 0) + (lfv or 0), av) if ek is not None else None,
        "ebit_marge_pct": _div(ebit, umsatz),
        "umsatzrendite_pct": _div(jue, umsatz),
        "eigenkapitalrendite_pct": _div(jue, ek),
        "gesamtkapitalrendite_pct": _div(jue, bs),
    }


def _ergaenzen(werte: dict[str, dict]) -> None:
    """Gesamtverbindlichkeiten aus kurz- + langfristig bilden, falls nicht geliefert."""
    if "verbindlichkeiten" not in werte:
        k = werte.get("verbindlichkeiten_kurzfristig", {})
        l = werte.get("verbindlichkeiten_langfristig", {})
        if k or l:
            werte["verbindlichkeiten"] = {
                p: (None if k.get(p) is None and l.get(p) is None else (k.get(p) or 0) + (l.get(p) or 0))
                for p in ("aktuell", "vorjahr")
            }


# ---------------------------------------------------------------------------
# 4. Plausibilitaetspruefungen (Ergebnis geht an die KI und ins Dashboard)
# ---------------------------------------------------------------------------
def pruefen(werte: dict[str, dict], kennz: dict[str, dict], unbekannt: list[str]) -> list[str]:
    hinweise = []
    for p in PFLICHT:
        if werte.get(p, {}).get("aktuell") is None:
            hinweise.append(f"Pflichtposition fehlt: {NAMEN.get(p, p)}")

    for periode in ("aktuell", "vorjahr"):
        av = werte.get("anlagevermoegen", {}).get(periode)
        uv = werte.get("umlaufvermoegen", {}).get(periode)
        bs = werte.get("bilanzsumme", {}).get(periode)
        if None not in (av, uv, bs) and bs and abs((av + uv) - bs) / bs > 0.03:
            hinweise.append(f"{periode}: Anlage- + Umlaufvermögen weicht >3 % von der Bilanzsumme ab "
                            "(evtl. Rechnungsabgrenzung oder Erfassungsfehler)")

    ek = werte.get("eigenkapital", {}).get("aktuell")
    if ek is not None and ek < 0:
        hinweise.append("Negatives Eigenkapital (bilanzielle Überschuldung) – Daten und Lage prüfen")

    for key, w in werte.items():
        a, v = w.get("aktuell"), w.get("vorjahr")
        if a is not None and v not in (None, 0) and abs(a - v) / abs(v) > 0.5:
            hinweise.append(f"Starke Veränderung bei {NAMEN.get(key, key)}: {v:,.0f} → {a:,.0f}".replace(",", "."))

    if unbekannt:
        hinweise.append("Nicht zugeordnete Positionen (ignoriert): " + ", ".join(unbekannt))
    return hinweise


# ---------------------------------------------------------------------------
# 5. JSON fuer den Prompt bauen
# ---------------------------------------------------------------------------
def auswertung_erstellen(quelle, unternehmen="", branche="", jahr=None, kontext="", name=None) -> dict:
    werte, unbekannt = daten_einlesen(quelle, name)
    _ergaenzen(werte)

    k_akt = _kennzahlen_fuer({k: v.get("aktuell") for k, v in werte.items()})
    k_vj = _kennzahlen_fuer({k: v.get("vorjahr") for k, v in werte.items()})
    kennz = {name: {"aktuell": k_akt[name], "vorjahr": k_vj[name]} for name in k_akt
             if k_akt[name] is not None or k_vj[name] is not None}

    return {
        "unternehmen": unternehmen,
        "branche": branche,
        "geschaeftsjahr": jahr,
        "vorjahr": (jahr - 1) if jahr else None,
        "kontext": kontext,
        "bilanz": {f: werte[f] for f in BILANZ_FELDER if f in werte},
        "guv": {f: werte[f] for f in GUV_FELDER if f in werte},
        "kennzahlen": kennz,
        "pruefhinweise": pruefen(werte, kennz, unbekannt),
    }


def zahlen_im_text_pruefen(ki_text: str, daten: dict) -> list[str]:
    """Findet Zahlen im KI-Text, die nicht im JSON vorkommen (Halluzinations-Check)."""
    erlaubt = set()
    def sammeln(o):
        if isinstance(o, dict):
            for v in o.values(): sammeln(v)
        elif isinstance(o, list):
            for v in o: sammeln(v)
        elif isinstance(o, (int, float)) and not isinstance(o, bool):
            erlaubt.update({round(float(o), 1), round(abs(float(o)), 1)})
    sammeln(daten)
    fremd = []
    for treffer in re.findall(r"-?\d[\d.]*,?\d*", ki_text):
        z = _zahl(treffer) if ("," in treffer or treffer.count(".") > 1 or re.search(r"\.\d{3}$", treffer)) else _zahl(treffer.replace(",", "."))
        if z is None or abs(z) < 10 and float(z).is_integer():
            continue  # kleine Ganzzahlen (Gliederung, "3 Punkte") ignorieren
        if round(z, 1) not in erlaubt:
            fremd.append(treffer)
    return sorted(set(fremd))


# ---------------------------------------------------------------------------
# 6. Vorlage + CLI
# ---------------------------------------------------------------------------
VORLAGE = [
    ("Bilanzsumme", 1250000, 980000), ("Anlagevermögen", 720000, 410000),
    ("Umlaufvermögen", 530000, 570000), ("Vorräte", 140000, 120000),
    ("Forderungen", 240000, 260000), ("Liquide Mittel", 150000, 190000),
    ("Eigenkapital", 310000, 285000), ("Rückstellungen", 50000, 45000),
    ("Kurzfristige Verbindlichkeiten", 420000, 380000),
    ("Langfristige Verbindlichkeiten", 470000, 270000),
    ("Umsatzerlöse", 2100000, 1950000), ("EBIT", 95000, 140000),
    ("Abschreibungen", 60000, 35000), ("Jahresüberschuss", 62000, 98000),
]


def vorlage_df() -> pd.DataFrame:
    return pd.DataFrame(VORLAGE, columns=["Position", "Aktuell", "Vorjahr"])


def vorlage_xlsx() -> bytes:
    """Beispiel-Excel als Bytes (Download-Button in der App)."""
    import io
    puffer = io.BytesIO()
    vorlage_df().to_excel(puffer, index=False)
    return puffer.getvalue()


def vorlage_schreiben(pfad: str) -> None:
    vorlage_df().to_excel(pfad, index=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bilanzkennzahlen berechnen und JSON für KI-Prompt erzeugen")
    ap.add_argument("datei", nargs="?", help="Excel/CSV mit Position | Aktuell | Vorjahr")
    ap.add_argument("--unternehmen", default="")
    ap.add_argument("--branche", default="")
    ap.add_argument("--jahr", type=int)
    ap.add_argument("--kontext", default="")
    ap.add_argument("-o", "--ausgabe", help="JSON-Datei (sonst Ausgabe auf Konsole)")
    ap.add_argument("--vorlage", help="Beispiel-Excel an diesen Pfad schreiben und beenden")
    args = ap.parse_args(argv)

    if args.vorlage:
        vorlage_schreiben(args.vorlage)
        print(f"Vorlage geschrieben: {args.vorlage}")
        return
    if not args.datei:
        ap.error("Bitte eine Datei angeben oder --vorlage nutzen.")

    daten = auswertung_erstellen(args.datei, args.unternehmen, args.branche, args.jahr, args.kontext)
    out = json.dumps(daten, ensure_ascii=False, indent=2)
    if args.ausgabe:
        Path(args.ausgabe).write_text(out, encoding="utf-8")
        print(f"JSON geschrieben: {args.ausgabe}")
    else:
        print(out)
    for h in daten["pruefhinweise"]:
        print("⚠️ ", h, file=sys.stderr)


if __name__ == "__main__":
    main()
