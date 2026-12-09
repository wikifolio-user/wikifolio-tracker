"""Board-Sicht der Firmenbewertung: Gesamturteil, Kern-KPIs, Ampel-Matrix, Top-Stärken/-Risiken.

Reine Rechen-/Aufbereitungsfunktionen (ohne Streamlit, ohne KI, ohne Netzwerk) - genutzt vom Board-Tab in
bilanz_ui.py, vom Frage-Bot und vom Board-PDF. Die Ampel-Grenzen sind Faustregeln aus der Kreditpraxis (keine Norm)
und hier offen dokumentiert.
"""
from __future__ import annotations

import firmenwert as F

# Kennzahl -> (Grenze kritisch, Grenze gut, hoeher ist besser). Zwischen den Grenzen: neutral.
AMPEL = {
    "eigenkapitalquote_pct": (10.0, 20.0, True),
    "verschuldungsgrad_pct": (400.0, 200.0, False),
    "liquiditaet_2_grades_pct": (100.0, 100.0, True),
    "liquiditaet_3_grades_pct": (120.0, 150.0, True),
    "anlagendeckungsgrad_2_pct": (100.0, 100.0, True),
    "ebit_marge_pct": (0.0, 5.0, True),
    "umsatzrendite_pct": (0.0, 3.0, True),
    "eigenkapitalrendite_pct": (0.0, 10.0, True),
    "entschuldungsdauer_j": (4.0, 2.5, False),
    "zinsdeckung_x": (3.0, 6.0, True),
}

# Reihenfolge der Ampel-Matrix
MATRIX = ["eigenkapitalquote_pct", "verschuldungsgrad_pct", "liquiditaet_2_grades_pct", "liquiditaet_3_grades_pct",
          "anlagendeckungsgrad_2_pct", "ebit_marge_pct", "umsatzrendite_pct", "eigenkapitalrendite_pct",
          "entschuldungsdauer_j", "zinsdeckung_x"]

# Kern-KPIs der Board-Übersicht: (Schluessel, Quelle 'pos' = Bilanzposition | 'kz' = Kennzahl, Name, Einheit,
# hoeher ist besser)
KPIS = [
    ("umsatz", "pos", "Umsatz", "€", True),
    ("ebit", "pos", "EBIT", "€", True),
    ("ebit_marge_pct", "kz", "EBIT-Marge", "%", True),
    ("eigenkapitalquote_pct", "kz", "Eigenkapitalquote", "%", True),
    ("liquiditaet_2_grades_pct", "kz", "Liquidität 2. Grades", "%", True),
    ("entschuldungsdauer_j", "kz", "Entschuldungsdauer", "J.", False),
]

ICON = {"gut": "🟢", "neutral": "🟡", "kritisch": "🔴"}


def stufe(key: str, wert) -> str | None:
    """Ampel-Stufe einer Kennzahl nach AMPEL; None, wenn keine Regel oder kein Wert."""
    if wert is None or key not in AMPEL:
        return None
    krit, gut, hoeher = AMPEL[key]
    if key == "entschuldungsdauer_j" and wert < 0:          # Nettokasse: keine Schulden abzutragen
        return "gut"
    if hoeher:
        return "kritisch" if wert < krit else "gut" if wert >= gut else "neutral"
    return "kritisch" if wert > krit else "gut" if wert <= gut else "neutral"


def _reihe(key, quelle, jahre, wj, kennz) -> list[tuple[int, float]]:
    if quelle == "pos":
        return [(j, wj[j][key]) for j in jahre if wj.get(j, {}).get(key) is not None]
    d = kennz.get(key, {})
    return [(j, d[j]) for j in jahre if d.get(j) is not None]


def kpis(jahre, wj, kennz) -> list[dict]:
    """Kern-KPIs mit letztem Wert, Vorjahr, Veraenderung, Bewertung der Richtung, Ampel und Verlauf."""
    out = []
    for key, quelle, name, einheit, hoeher in KPIS:
        reihe = _reihe(key, quelle, jahre, wj, kennz)
        if not reihe:
            continue
        j, wert = reihe[-1]
        vj, alt = reihe[-2] if len(reihe) > 1 else (None, None)
        d = None if alt is None else wert - alt
        besser = None if d is None or abs(d) < 1e-9 else (d > 0) == hoeher
        if einheit == "€" and alt:
            d_rel = d / abs(alt) * 100
        else:
            d_rel = None
        st = stufe(key, wert)
        if st is None and quelle == "pos":      # Umsatz/EBIT: negativ oder Rueckgang ueber 5 % = rot
            if wert < 0 or (besser is False and (d_rel is None or d_rel <= -5)):
                st = "kritisch"
            else:
                st = "gut" if besser else "neutral"
        out.append({"key": key, "name": name, "einheit": einheit, "jahr": j, "wert": wert, "vorjahr": vj,
                    "alt": alt, "delta": d, "delta_rel": d_rel, "besser": besser, "stufe": st, "reihe": reihe})
    return out


def urteil(jahre, wj, kom) -> tuple[str, str, str]:
    """-> (stufe, Titel, Kernaussage) fuer den Kopf der Board-Übersicht."""
    n = {s: sum(1 for x, _ in kom if x == s) for s in ICON}
    ek_neg = (wj.get(jahre[-1], {}).get("eigenkapital") or 0) < 0 if jahre else False
    if n["kritisch"] >= 3 or ek_neg:
        st, titel = "kritisch", "Kritisch"
        satz = "Mehrere Warnsignale – vor einem Kauf genau prüfen und im Preis berücksichtigen."
    elif n["kritisch"]:
        st, titel = "neutral", "Gemischt"
        satz = "Solide Teile, aber einzelne Warnsignale, die geklärt werden sollten."
    else:
        st, titel = "gut", "Solide"
        satz = "Keine roten Punkte bei den Kennzahlen – qualitative Prüfung bleibt nötig."
    return st, titel, satz


def ampel_zaehler(kom) -> dict:
    return {s: sum(1 for x, _ in kom if x == s) for s in ICON}


def matrix(jahre, kennz) -> list[dict]:
    """Zeilen der Ampel-Matrix: {key, name, einheit, zellen: [(jahr, wert, stufe)]} - nur vorhandene Kennzahlen."""
    out = []
    for key in MATRIX:
        d = kennz.get(key, {})
        if not any(d.get(j) is not None for j in jahre):
            continue
        name, einheit, _ = F.KENNZAHLEN[key]
        out.append({"key": key, "name": name, "einheit": einheit,
                    "zellen": [(j, d.get(j), stufe(key, d.get(j))) for j in jahre]})
    return out


def top(kom, n=3) -> tuple[list[str], list[str]]:
    """-> (Staerken, Risiken), je hoechstens n; bei den Risiken zuerst die roten, dann die gelben Punkte."""
    staerken = [t for s, t in kom if s == "gut"][:n]
    risiken = ([t for s, t in kom if s == "kritisch"] + [t for s, t in kom if s == "neutral"])[:n]
    return staerken, risiken


def bilanzstruktur(w: dict) -> dict | None:
    """Aktiva/Passiva-Anteile (%) des Jahres w fuer das Strukturdiagramm; None ohne Bilanzsumme."""
    bs = w.get("bilanzsumme")
    if not bs:
        return None
    av, uv = w.get("anlagevermoegen"), w.get("umlaufvermoegen")
    ek, rst = w.get("eigenkapital"), w.get("rueckstellungen") or 0.0
    aktiva = []
    if av is not None:
        aktiva.append(("Anlagevermögen", av))
    if uv is not None:
        aktiva.append(("Umlaufvermögen", uv))
    rest_a = bs - sum(v for _, v in aktiva)
    if aktiva and abs(rest_a) / abs(bs) > 0.01:
        aktiva.append(("Sonstige Aktiva", rest_a))
    passiva = []
    if ek is not None:
        passiva.append(("Eigenkapital", ek))
    if rst:
        passiva.append(("Rückstellungen", rst))
    fk = bs - (ek or 0) - rst
    passiva.append(("Verbindlichkeiten", fk))
    return {"bilanzsumme": bs,
            "aktiva": [(n, v, v / bs * 100) for n, v in aktiva],
            "passiva": [(n, v, v / bs * 100) for n, v in passiva]}
