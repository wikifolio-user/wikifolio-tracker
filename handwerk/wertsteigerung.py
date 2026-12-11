"""Wertsteigerungsplan (Etappe 5c, FA-50, docs/handwerk/05_berechnungsmodell.md 5.14) im Bewertungsteil.

20 Hebel (Vorschlag dieser Anwendung, im Verbundprofil aenderbar). Je Hebel traegt der Pruefer Wirkung auf Umsatz,
Ergebnis und Liquiditaet je Jahr, einmalige Kosten, Investition, Dauer bis zur vollen Wirkung und
Wahrscheinlichkeit ein - keine Vorgabewerte, Begruendung Pflicht. Wertaenderung (berechnet):
    Ergebnis-Wirkung je Jahr × Wahrscheinlichkeit × (1 − Steuersatz) ÷ (i − g) − einmalige Kosten − Investition
mit i, g aus den Parametern des Ertragswerts (mittlerer Fall). Die Summe wird getrennt vom heutigen Wert gezeigt
(Potenzial, kein Bestandteil des Kaufpreises). Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import bewertung as BW
from handwerk import werte as W

HEBEL = ("Preisanpassung", "Nachkalkulation und Angebotsdisziplin", "Wartungs- und Serviceverträge",
         "Ausbau Serviceanteil", "Zusatzgewerke und Cross-Selling im Verbund", "Neue Kundengruppen",
         "Einkaufsbündelung", "Lagerbestand reduzieren", "Auslastung und Disposition", "Fuhrparkmanagement",
         "Forderungsmanagement", "Abschlagsrechnungen", "Digitalisierung der Auftragsabwicklung",
         "Mobile Zeiterfassung", "Ausbildung und Nachwuchs", "Mitarbeiterbindung",
         "Gemeinsame Verwaltung (Shared Service)", "Energie- und Gemeinkosten", "Fördermittel",
         "Gewährleistungsquote senken")
FELDER = {   # key: (Bezeichnung, untere, obere Grenze)
    "umsatz": ("Δ Umsatz €/Jahr", -1e12, 1e12),
    "ergebnis": ("Δ Ergebnis €/Jahr", -1e12, 1e12),
    "liquiditaet": ("Δ Liquidität € (einmalig)", -1e12, 1e12),
    "kosten": ("Einmalige Kosten €", 0, 1e12),
    "invest": ("Investition €", 0, 1e12),
    "dauer": ("Dauer bis volle Wirkung Monate", 0, 120),
    "wahrscheinlichkeit": ("Wahrscheinlichkeit %", 0, 100),
}


class WertsteigerungFehler(BW.BewertungFehler):
    pass


def hebel(profil=None):
    eigene = [str(x).strip() for x in ((profil or {}).get("zielprofil") or {}).get("wertsteigerung_hebel") or []
              if str(x).strip()]
    return tuple(eigene) or HEBEL


def ergaenzen(teil):
    BW.teil_ergaenzen(teil)
    teil.setdefault("wertsteigerung", {})
    return teil


def _zahl(x):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "None", "nan"):
        return None
    z = W.parse_zahl(x)
    if z is None:
        raise WertsteigerungFehler(f"„{x}“ ist keine Zahl.")
    return z


def hebel_setzen(teil, name, werte, begruendung, profil=None):
    """Leer = Hebel nicht angesetzt. Sobald ein Wert steht: Ergebnis-Wirkung und Wahrscheinlichkeit Pflicht,
    Begruendung Pflicht."""
    ergaenzen(teil)
    if name not in hebel(profil) and name not in teil["wertsteigerung"]:
        raise WertsteigerungFehler(f"Unbekannter Hebel {name}.")
    neu = {}
    for k, v in werte.items():
        if k not in FELDER:
            raise WertsteigerungFehler(f"Unbekanntes Feld {k}.")
        z = _zahl(v)
        if z is None:
            continue
        lab, lo, hi = FELDER[k]
        if not lo <= z <= hi:
            raise WertsteigerungFehler(f"{name} – {lab}: {lo:g} … {hi:g}.")
        neu[k] = z
    begruendung = str(begruendung or "").strip()
    if not neu:
        teil["wertsteigerung"].pop(name, None)
        return
    if "ergebnis" not in neu or "wahrscheinlichkeit" not in neu:
        raise WertsteigerungFehler(f"{name}: Ergebnis-Wirkung und Wahrscheinlichkeit sind Pflicht.")
    if not begruendung:
        raise WertsteigerungFehler(f"{name}: Begründung bzw. Quelle ist Pflicht.")
    teil["wertsteigerung"][name] = {"werte": neu, "begruendung": begruendung}


def auswertung(a, teil):
    """Je angesetztem Hebel Wertaenderung; Summen; heutiger Ertragswert (mittel) getrennt."""
    ergaenzen(teil)
    i, g = BW.kapitalisierungszins(teil, "mittel"), BW.p(teil, "wachstum")
    s = BW.p(teil, "steuersatz")
    grund = ""
    if i is None or g is None or s is None:
        grund = "Parameter des Ertragswerts (Zins, Wachstum, Steuersatz) fehlen"
    elif i <= g / 100:
        grund = "Kapitalisierungszins nicht größer als Wachstum"
    zeilen = []
    for name, e in teil["wertsteigerung"].items():
        w = e["werte"]
        p = w["wahrscheinlichkeit"] / 100
        wert = None
        if not grund:
            wert = w["ergebnis"] * p * (1 - s / 100) / (i - g / 100) - w.get("kosten", 0.0) - w.get("invest", 0.0)
        zeilen.append({"hebel": name, **{k: w.get(k) for k in FELDER}, "gewichtet": w["ergebnis"] * p,
                       "wertaenderung": wert, "begruendung": e["begruendung"]})
    heute = BW.ertragswert(a, teil)["werte"]["mittel"]
    summe = None if grund else sum(z["wertaenderung"] for z in zeilen)
    return {"zeilen": zeilen, "summe": summe, "heute": heute, "grund": grund,
            "ergebnis_gewichtet": sum(z["gewichtet"] for z in zeilen),
            "kosten": sum((z["kosten"] or 0) + (z["invest"] or 0) for z in zeilen)}
