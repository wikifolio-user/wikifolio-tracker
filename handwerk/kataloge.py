"""Laden und Filtern der CSV-Kataloge (handwerk/katalog/*.csv). Neue Fragen, Gewerke, Kriterien oder
Unterlagen werden dort ergaenzt, nicht im Code (docs/handwerk/03_fragenkatalog.md)."""
import csv
import functools
import os

KAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "katalog")
CLUSTER = {
    "BH": "Bauhaupt, projektorientiert",
    "AB": "Ausbau, projektorientiert",
    "TGA": "Technische Gebäudeausrüstung",
    "WS": "Wartung/Service mit Prüfpflichten",
    "WF": "Werkstatt/Fertigung",
    "DL": "Wiederkehrende Dienstleistung",
    "KFZ": "Kfz-Werkstatt",
    "LM": "Lebensmittelhandwerk mit Filialen",
}
STUFEN = {
    1: "Erstkontakt und Unternehmensanlage",
    2: "Automatische Vorqualifizierung",
    3: "Vertraulichkeit und Datenanforderung",
    4: "Detaillierte Unternehmensprüfung",
    5: "Besichtigung und Interviews",
    6: "Unternehmensbewertung",
    7: "Aufnahmeentscheidung",
    8: "Vertragsgestaltung und Umsetzung",
    9: "Integration",
    10: "Laufende Bewertung",
}


def _lies(name):
    with open(os.path.join(KAT, name), encoding="utf-8-sig", newline="") as f:
        return [dict(z) for z in csv.DictReader(f, delimiter=";")]


@functools.lru_cache(maxsize=None)
def fragen():
    z = _lies("fragen.csv")
    for f in z:
        f["stufe"] = int(f["stufe"])
        p = f["pflicht_fuer_freigabe"]
        f["pflicht_stufe"] = int(p[1:]) if p.startswith("S") else None
        f["optionen_liste"] = [o.strip() for o in f["optionen"].split("|") if o.strip()] \
            if f["optionen"] and not f["optionen"].startswith("siehe") else []
        f["cluster"] = None if f["gewerkefilter"] == "alle" else set(f["gewerkefilter"].split(","))
    return tuple(z)


@functools.lru_cache(maxsize=None)
def fragen_nach_id():
    return {f["id"]: f for f in fragen()}


@functools.lru_cache(maxsize=None)
def gewerke():
    return tuple(_lies("gewerke.csv"))


@functools.lru_cache(maxsize=None)
def gewerk_nach_id():
    return {g["id"]: g for g in gewerke()}


@functools.lru_cache(maxsize=None)
def kriterien():
    return tuple(_lies("kriterien.csv"))


@functools.lru_cache(maxsize=None)
def kriterium_nach_id():
    return {k["id"]: k for k in kriterien()}


@functools.lru_cache(maxsize=None)
def dokumente():
    z = _lies("dokumente.csv")
    for d in z:
        d["anfordern_ab_stufe"] = int(d["anfordern_ab_stufe"])
    return tuple(z)


@functools.lru_cache(maxsize=None)
def dokument_nach_id():
    return {d["id"]: d for d in dokumente()}


def gewerk_label(gid):
    g = gewerk_nach_id().get(gid)
    return f"{g['gewerk']} ({g['cluster']})" if g else "—"


def passt_cluster(frage, cluster):
    """Frage sichtbar? `cluster` = Menge der Cluster des Betriebs; leer/None = unbekannt -> alles zeigen."""
    if frage["cluster"] is None or not cluster:
        return True
    return bool(frage["cluster"] & set(cluster))


def fragen_fuer(stufe=None, cluster=None, pflicht_stufe=None):
    """Fragen gefiltert nach Erhebungsstufe, Cluster und/oder Pflichtstufe."""
    aus = []
    for f in fragen():
        if stufe is not None and f["stufe"] != stufe:
            continue
        if pflicht_stufe is not None and f["pflicht_stufe"] != pflicht_stufe:
            continue
        if passt_cluster(f, cluster):
            aus.append(f)
    return aus


def spalten_fuer_liste(frage):
    """Spalten einer Listen-Frage. Feste Vorgaben fuer die Listen der Stufen 1-3 und der Finanzierung, sonst aus dem Klammerinhalt
    des Fragetextes, sonst eine Spalte."""
    fest = {
        "STA-08": ["PLZ", "Ort", "Nutzung"],
        "STA-11": ["Gewerk", "Umsatzanteil %"],
        "STA-13": ["Geschäftsmodell", "Umsatzanteil %"],
        "STA-17": ["Gesellschafter-Kennung", "Anteil %"],
        "VQ-09": ["Jahr", "Umsatz €", "EBITDA €", "EBIT €", "Eigenkapitalquote %", "Nettofinanzverschuldung €"],
        "FIN-05": ["Gläubigerart", "Restschuld €", "Zins %", "Tilgung €/Jahr", "Laufzeit bis", "Sicherheiten",
                   "Change of Control"],
        "FIN-06": ["Gegenstand", "Rate €/Monat", "Laufzeit bis", "Restwert €"],
        "FIN-07": ["Bank", "Linie €", "Ø Ausnutzung €", "Max. Ausnutzung €", "Kündbarkeit"],
        "FIN-08": ["Gesellschafter-Kennung", "Höhe €", "Rangrücktritt", "Zins %"],
        "KUN-04": ["Kennung", "Segment", "Umsatz €/Jahr", "Vertrag", "Laufzeit", "Inhabergebunden", "Bonität"],
        "AUF-01": ["Auftrag", "Kunden-Kennung", "Verbindlichkeit", "Volumen €", "erwarteter DB €", "Leistung bis"],
        "PRJ-01": ["Projekt", "Auftragswert €", "Fertigstellungsgrad %"],
        "PRJ-03": ["Projekt", "bisherige Kosten €", "erwartete Restkosten €", "abgerechnet €", "Abschläge €"],
        "PRJ-04": ["Projekt", "Nachtrag genehmigt €", "Nachtrag offen €"],
        "GEW-02": ["Projekt", "Beschreibung", "min €", "wahrscheinlich €", "max €"],
        "FUE-01": ["Rolle", "Kennung"],
        "FUE-11": ["Rolle", "FTE", "Vollkosten", "Quelle der Gehaltsannahme"],
        "BES-13": ["Beschreibung", "Kosten €"],
        # Etappe 4b: strukturierte Listen fuer Lieferanten und Synergieregister (handwerk.strategie)
        "LIE-01": ["Kennung", "Kategorie", "Volumen €/Jahr", "Anteil %"],
        "LIE-03": ["Lieferant-Kennung", "Art", "Laufzeit bis", "Details"],
        "LIE-04": ["Lieferant-Kennung", "Konditionen übertragbar", "Eigentumsvorbehalt"],
        "ZUK-02": ["Thema", "Betrag €", "Zeitpunkt"],
        "IT-07": ["System", "kompatibel", "Migrationsaufwand Personentage", "Schulungsbedarf"],
        # Prozessreife und IT (handwerk.prozesse)
        "PRZ-03": ["Prozess", "Maßnahme", "Aufwand", "Wirkung"],
        "IT-01": ["Kategorie", "Software", "Nutzung (voll/teilweise/nicht)", "Kosten €/Jahr"],
        "IT-02": ["System", "Formate", "vollständiger Export"],
        "IT-05": ["Software", "übertragbar", "Laufzeit bis", "Kosten €/Jahr"],
        "SYN-01": ["Bereich", "Beschreibung", "Einsparung €/Jahr", "Zusatzumsatz €/Jahr", "Zusatzgewinn €/Jahr",
                   "Umsetzungskosten €", "Dauer Monate", "Wahrscheinlichkeit %", "Status", "Verantwortlich"],
        "SYN-02": ["Art", "Beschreibung", "Kosten €/Jahr", "Wahrscheinlichkeit %", "Begründung"],
    }
    if frage["id"] in fest:
        return fest[frage["id"]]
    t = frage["frage"]
    if "(" in t and ")" in t:
        innen = t[t.find("(") + 1:t.rfind(")")]
        teile = [x.strip() for x in innen.replace(";", ",").split(",") if x.strip()]
        if len(teile) >= 2:
            return teile[:8]
    return ["Eintrag"]
