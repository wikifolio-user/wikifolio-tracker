"""Kunden, Auftragsbestand, Projekte und Gewaehrleistungskataster (Etappe 3a). Auswertung der Listen KUN-04,
AUF-01, PRJ-01/03/04 und GEW-02. Nur Rechnen und Zaehlen, keine Benchmarks; fehlende Werte bleiben leer."""
from handwerk import finanzen as F
from handwerk import werte as W

VERBINDLICHKEIT = ("verbindlich", "Rahmen ohne Abruf", "mündlich", "offenes Angebot", "erwartet", "Anfrage")
JA = ("ja", "j", "x", "yes", "true", "1")


def _liste(a, fid):
    wo = a["antworten"].get(fid)
    if wo and wo.get("status") == "erfasst" and isinstance(wo.get("wert"), list):
        return wo["wert"]
    return None


def _z(zeile, *prefixe):
    for p in prefixe:
        v = F._spalte(zeile, p)
        if v not in (None, ""):
            return W.parse_zahl(v)
    return None


def letzter_umsatz(a):
    js = [j for j in F.jahre(a) if F.roh(a, j, "umsatz") is not None]
    return (js[-1], F.roh(a, js[-1], "umsatz")) if js else (None, None)


def kunden(a):
    """Top-10-Konzentration und inhabergebundene Top-Kunden aus KUN-04."""
    z = _liste(a, "KUN-04")
    jahr, umsatz = letzter_umsatz(a)
    if not z:
        return {"vorhanden": False, "grund": "KUN-04 (Top-10-Kunden) nicht erfasst"}
    werte = [_z(x, "Umsatz") for x in z]
    fehlt = sum(v is None for v in werte)
    sortiert = sorted((v for v in werte if v is not None), reverse=True)
    gebunden = [str(F._spalte(x, "Kennung") or f"Zeile {i}") for i, x in enumerate(z, 1)
                if str(F._spalte(x, "Inhabergebunden") or "").strip().lower() in JA]
    anteil = (lambda n: None if not umsatz or fehlt else sum(sortiert[:n]) / umsatz * 100)
    groesster = max((x for x in z if _z(x, "Umsatz") is not None), key=lambda x: _z(x, "Umsatz"), default=None)
    vertrag = str(F._spalte(groesster, "Vertrag") or "").strip().lower() if groesster else ""
    return {"vorhanden": True, "anzahl": len(z), "ohne_umsatz": fehlt, "jahr": jahr, "umsatz": umsatz,
            "top1": anteil(1), "top3": anteil(3), "top5": anteil(5), "top10": anteil(10),
            "top1_vertrag": None if not vertrag else vertrag not in ("nein", "kein", "keiner", "ohne"),
            "inhabergebunden": gebunden,
            "grund": "" if umsatz else "Umsatz im Abschluss fehlt"}


def auftragsbestand(a):
    """Volumen je Verbindlichkeitsklasse (AUF-01) und Reichweite des verbindlichen Bestands in Monaten."""
    z = _liste(a, "AUF-01")
    if not z:
        return {"vorhanden": False, "grund": "AUF-01 (Auftragsliste) nicht erfasst"}
    je = {k: 0.0 for k in VERBINDLICHKEIT}
    unklar, ohne = 0, 0
    for x in z:
        v = _z(x, "Volumen")
        k = str(F._spalte(x, "Verbindlichkeit") or "").strip()
        kl = next((c for c in VERBINDLICHKEIT if c.lower() == k.lower()), None)
        if v is None:
            ohne += 1
        elif kl is None:
            unklar += 1
        else:
            je[kl] += v
    _, umsatz = letzter_umsatz(a)
    return {"vorhanden": True, "je_klasse": je, "ohne_volumen": ohne, "ohne_klasse": unklar,
            "reichweite_monate": je["verbindlich"] / (umsatz / 12) if umsatz else None,
            "grund": "" if umsatz else "Umsatz fehlt – keine Reichweite"}


def projekte(a):
    """PRJ-01 (Auftragswert) + PRJ-03 (Kosten) + PRJ-04 (Nachtraege) je Projekt; erwartetes Ergebnis =
    Auftragswert + genehmigte Nachtraege − bisherige Kosten − erwartete Restkosten. Unvollstaendig -> None."""
    p1, p3, p4 = _liste(a, "PRJ-01"), _liste(a, "PRJ-03"), _liste(a, "PRJ-04")
    if not p1:
        return {"vorhanden": False, "grund": "PRJ-01 (laufende Projekte) nicht erfasst", "projekte": []}
    key = (lambda x: str(F._spalte(x, "Projekt") or "").strip().lower())
    kosten = {key(x): x for x in p3 or [] if key(x)}
    nachtr = {key(x): x for x in p4 or [] if key(x)}
    aus = []
    for x in p1:
        k = key(x)
        wert, fg = _z(x, "Auftragswert"), _z(x, "Fertigstellungsgrad")
        c = kosten.get(k)
        bisher = _z(c, "bisherige") if c else None
        rest = _z(c, "erwartete Rest", "Rest") if c else None
        n = nachtr.get(k)
        gen = (_z(n, "Nachtrag genehmigt") or 0.0) if n else 0.0
        offen = _z(n, "Nachtrag offen") if n else None
        erg = None if None in (wert, bisher, rest) else wert + gen - bisher - rest
        aus.append({"projekt": str(F._spalte(x, "Projekt") or "?"), "auftragswert": wert, "fertig": fg,
                    "bisher": bisher, "rest": rest, "nachtrag_genehmigt": gen, "nachtrag_offen": offen,
                    "ergebnis": erg, "marge": None if erg is None or not wert else erg / (wert + gen) * 100,
                    "verlust": erg is not None and erg < 0})
    return {"vorhanden": True, "projekte": aus, "verlustprojekte": [p["projekt"] for p in aus if p["verlust"]],
            "unvollstaendig": [p["projekt"] for p in aus if p["ergebnis"] is None], "grund": ""}


def gewaehrleistung(a):
    """Kataster GEW-02: Summe min / wahrscheinlich / max; Zeilen ohne Schaetzung werden gezaehlt, nicht geschaetzt."""
    z = _liste(a, "GEW-02")
    if not z:
        return {"vorhanden": False, "grund": "GEW-02 (offene Mängel) nicht erfasst"}
    s = {"min": 0.0, "wahrscheinlich": 0.0, "max": 0.0}
    ohne, unplausibel = [], []
    for i, x in enumerate(z, 1):
        v = {k: _z(x, k) for k in s}
        name = str(F._spalte(x, "Projekt") or f"Zeile {i}")
        if any(w is None for w in v.values()):
            ohne.append(name)
            continue
        if not v["min"] <= v["wahrscheinlich"] <= v["max"]:
            unplausibel.append(name)
        for k in s:
            s[k] += v[k]
    return {"vorhanden": True, "summe": s, "anzahl": len(z), "ohne_schaetzung": ohne, "unplausibel": unplausibel,
            "grund": ""}
