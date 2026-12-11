"""Prozessreife und IT (FA-29, FA-30; docs/handwerk/03_fragenkatalog.md 3.5, 06_scoring.md PRZ-01 ... PRZ-03).

- Prozessraster PRZ-01: 25 Prozesse × 8 Dimensionen, Note 0-5 je Zelle (hoeher = reifer; bei Fehleranfaelligkeit
  heisst 5 "kaum Fehler"), Prozess als n. a. markierbar (zaehlt nicht im Durchschnitt), je Prozess "nur im Kopf von".
  Gespeichert als Antwort PRZ-01 (Herkunft Beobachtung Pruefer).
- Kopfmonopole: Vereinigung aus PRZ-02 (Liste) und der Raster-Spalte "nur im Kopf von", je Prozess einmal gezaehlt.
- IT-Reifegrad 0-100 aus einer festen Checkliste (gleiches Gewicht je Punkt, Vorgabe ohne Quelle). Unbekannte Punkte
  ergeben eine Spanne (unbekannt = nein bzw. ja); nichts wird geschaetzt.
Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import audit
from handwerk import finanzen as F
from handwerk import werte as W

PROZESSE = {
    "P-01": "Angebot", "P-02": "Kalkulation", "P-03": "Auftragsannahme", "P-04": "Arbeitsvorbereitung",
    "P-05": "Materialdisposition", "P-06": "Einkauf", "P-07": "Lager", "P-08": "Personaleinsatzplanung",
    "P-09": "Baustellenkoordination", "P-10": "Zeiterfassung", "P-11": "Dokumentation", "P-12": "Qualitätskontrolle",
    "P-13": "Abnahme", "P-14": "Rechnungsstellung", "P-15": "Mahnwesen", "P-16": "Reklamationsmanagement",
    "P-17": "Kundendienst", "P-18": "Wartung", "P-19": "Notdienst", "P-20": "Personalgewinnung",
    "P-21": "Einarbeitung", "P-22": "Ausbildung", "P-23": "Controlling", "P-24": "Liquiditätsplanung",
    "P-25": "Berichtswesen",
}
DIMENSIONEN = ("Dokumentation", "Standardisierung", "Effizienz", "Fehleranfälligkeit", "Digitalisierung",
               "Verantwortlichkeit", "Vertretbarkeit", "Skalierbarkeit")
RASTER_MIN_ANTEIL = 0.5          # Vorschlag PRZ-01 erst, wenn die Haelfte der zutreffenden Prozesse bewertet ist

IT_CHECKLISTE = {                # gleiches Gewicht je Punkt (Vorgabe ohne Quelle)
    "IT-C01": "Branchen- bzw. Handwerkersoftware für Angebot, Auftrag und Rechnung im Einsatz",
    "IT-C02": "Digitale Zeiterfassung",
    "IT-C03": "Mobile Auftragsabwicklung auf der Baustelle (App, Tablet)",
    "IT-C04": "Digitale Baustellenakte bzw. Dokumentenablage (DMS)",
    "IT-C05": "Digitale Einsatzplanung",
    "IT-C06": "Buchhaltung digital mit Schnittstelle zum Steuerberater",
    "IT-C07": "Vollständiger Datenexport in offenen Formaten möglich (IT-02)",
    "IT-C08": "Datensicherung mit erfolgreichem Wiederherstellungstest in den letzten 12 Monaten (IT-03)",
    "IT-C09": "Mehrfaktor-Anmeldung für zentrale Systeme und E-Mail (IT-04)",
    "IT-C10": "Updates und Virenschutz aktuell, Benutzerrechte geregelt (IT-04)",
}
IT_ANTWORTEN = ("ja", "nein", "unbekannt")


class ProzessFehler(ValueError):
    pass


def _antwort(a, fid):
    wo = a["antworten"].get(fid)
    return wo.get("wert") if wo and wo.get("status") == "erfasst" else None


# ---------------------------------------------------------------- Prozessraster

def _note(x, was):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "—", "None", "nan"):
        return None
    n = W.parse_zahl(x)
    if n is None or n != int(n) or not 0 <= n <= 5:
        raise ProzessFehler(f"{was}: ganze Zahl 0 … 5.")
    return int(n)


def raster_lesen(a):
    w = _antwort(a, "PRZ-01")
    return w if isinstance(w, dict) else {}


def raster_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {P-xx: {"na": bool, "noten": {Dimension: 0-5|None}, "kopf": Kennung}}. Leere Zeilen entfallen,
    ein ganz leeres Raster loescht die Antwort. Rueckgabe: True bei Aenderung."""
    from handwerk import prozess as P
    neu = {}
    for pid, z in zeilen.items():
        if pid not in PROZESSE:
            raise ProzessFehler(f"Unbekannter Prozess {pid}.")
        noten = {d: _note((z.get("noten") or {}).get(d), f"{pid} {d}") for d in DIMENSIONEN}
        noten = {d: n for d, n in noten.items() if n is not None}
        na = bool(z.get("na"))
        kopf = str(z.get("kopf") or "").strip()
        if kopf in ("None", "nan"):
            kopf = ""
        if na and noten:
            raise ProzessFehler(f"{pid}: entweder n. a. oder Noten, nicht beides.")
        if na or noten or kopf:
            neu[pid] = {"na": na, "noten": noten, "kopf": kopf}
    if neu == raster_lesen(a):
        return False
    if not neu:
        return P.antwort_loeschen(a, "PRZ-01", nutzer=nutzer, rolle=rolle, begruendung="Prozessraster geleert")
    return P.antwort_setzen(a, "PRZ-01", W.wert(neu, herkunft="beobachtung_pruefer", von=nutzer),
                            nutzer=nutzer, rolle=rolle)


def raster(a):
    """Auswertung: je Prozess und je Dimension Ø, Gesamt-Ø ueber alle Noten der zutreffenden Prozesse."""
    r = raster_lesen(a)
    zeilen, alle = [], []
    je_dim = {d: [] for d in DIMENSIONEN}
    for pid, name in PROZESSE.items():
        z = r.get(pid) or {}
        ns = z.get("noten") or {}
        xs = [ns[d] for d in DIMENSIONEN if ns.get(d) is not None]
        for d in DIMENSIONEN:
            if ns.get(d) is not None:
                je_dim[d].append(ns[d])
        alle += xs
        zeilen.append({"id": pid, "name": name, "na": bool(z.get("na")), "n": len(xs),
                       "mittel": sum(xs) / len(xs) if xs else None, "kopf": z.get("kopf") or ""})
    zutreffend = [z for z in zeilen if not z["na"]]
    bewertet = [z for z in zutreffend if z["n"]]
    return {"zeilen": zeilen, "zutreffend": len(zutreffend), "bewertet": len(bewertet),
            "je_dimension": {d: (sum(v) / len(v) if v else None) for d, v in je_dim.items()},
            "mittel": sum(alle) / len(alle) if alle else None,
            "ausreichend": bool(zutreffend) and len(bewertet) >= RASTER_MIN_ANTEIL * len(zutreffend),
            "schwaechste": sorted((z for z in bewertet), key=lambda z: z["mittel"])[:5]}


# ---------------------------------------------------------------- Kopfmonopole

def _prozess_schluessel(text):
    t = str(text or "").strip()
    if t.upper() in PROZESSE:
        return t.upper()
    for pid, name in PROZESSE.items():
        if t.lower() == name.lower():
            return pid
    return t.lower()


def kopfmonopole(a):
    """[{prozess, personen[], quelle[]}] - je Prozess einmal; Quellen PRZ-02 und Raster."""
    aus = {}
    liste = _antwort(a, "PRZ-02")
    for x in liste if isinstance(liste, list) else []:
        p = str(F._spalte(x, "Prozess") or "").strip()
        if not p:
            continue
        k = _prozess_schluessel(p)
        e = aus.setdefault(k, {"prozess": PROZESSE.get(k, p), "personen": [], "quelle": []})
        pers = str(F._spalte(x, "Person-Kennung") or "").strip()
        if pers and pers not in e["personen"]:
            e["personen"].append(pers)
        if "PRZ-02" not in e["quelle"]:
            e["quelle"].append("PRZ-02")
    for z in raster(a)["zeilen"]:
        if z["kopf"] and not z["na"]:
            e = aus.setdefault(z["id"], {"prozess": z["name"], "personen": [], "quelle": []})
            if z["kopf"] not in e["personen"]:
                e["personen"].append(z["kopf"])
            if "Raster" not in e["quelle"]:
                e["quelle"].append("Raster")
    return [dict(v, schluessel=k) for k, v in sorted(aus.items())]


def kopfmonopole_bekannt(a):
    """Zahl gilt als belastbar, wenn PRZ-02 erfasst ist oder das Raster ausreichend bewertet ist."""
    return isinstance(_antwort(a, "PRZ-02"), list) or raster(a)["ausreichend"]


# ---------------------------------------------------------------- IT-Reifegrad

def it_check(a):
    return a.setdefault("it_reife", {})


def it_check_setzen(a, punkte, *, nutzer, rolle=""):
    """punkte: {IT-Cxx: "ja"|"nein"|"unbekannt"|""}. Rueckgabe: Anzahl Aenderungen."""
    neu = {}
    for k, v in punkte.items():
        if k not in IT_CHECKLISTE:
            raise ProzessFehler(f"Unbekannter Prüfpunkt {k}.")
        v = str(v or "").strip().lower()
        if v in ("", "none", "nan", "—"):
            continue
        if v not in IT_ANTWORTEN:
            raise ProzessFehler(f"{k}: ja, nein oder unbekannt.")
        neu[k] = v
    alt = it_check(a)
    n = sum(alt.get(k) != neu.get(k) for k in set(alt) | set(neu))
    if n:
        a["it_reife"] = neu
        audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="it_reife", aktion="geändert",
                        neu=dict(sorted(neu.items())))
        from handwerk import prozess as P
        P._beruehrt(a, 4, nutzer, rolle, "IT-Reifegrad")
    return n


def it_reifegrad(a):
    """{min, max, ja, nein, offen[], erfasst}: min = unbekannt/fehlend als nein, max = als ja (Spanne)."""
    c = it_check(a)
    n = len(IT_CHECKLISTE)
    ja = sum(c.get(k) == "ja" for k in IT_CHECKLISTE)
    nein = sum(c.get(k) == "nein" for k in IT_CHECKLISTE)
    offen = [k for k in IT_CHECKLISTE if c.get(k) not in ("ja", "nein")]
    return {"min": ja / n * 100, "max": (n - nein) / n * 100, "ja": ja, "nein": nein, "offen": offen,
            "erfasst": bool(c)}


# ---------------------------------------------------------------- IT-Uebersicht (Hinweise fuer PRZ-05/06)

def it_uebersicht(a):
    sw = _antwort(a, "IT-01")
    sw = sw if isinstance(sw, list) else []
    lz = _antwort(a, "IT-05")
    lz = lz if isinstance(lz, list) else []
    ex = _antwort(a, "IT-02")
    ex = ex if isinstance(ex, list) else []

    def nein(x, spalte):
        return str(F._spalte(x, spalte) or "").strip().lower().startswith("n")

    kosten = [W.parse_zahl(F._spalte(x, "Kosten €/Jahr")) for x in sw + lz]
    return {"software": len(sw), "lizenzen": len(lz),
            "kosten_jahr": sum(k for k in kosten if k is not None),
            "nicht_uebertragbar": [str(F._spalte(x, "Software") or "?") for x in lz if nein(x, "übertragbar")],
            "kein_export": [str(F._spalte(x, "System") or "?") for x in ex if nein(x, "vollständiger Export")],
            "sicherung": W.anzeige(a["antworten"].get("IT-03"), ""),
            "sicherheit": W.anzeige(a["antworten"].get("IT-04"), "")}
