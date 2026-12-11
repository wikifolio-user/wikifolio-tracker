"""Vergleich/Rangliste mehrerer Akten (FA-51, Abschnitt 43) und Holding-Dashboard (FA-53, Abschnitt 45), Etappe 5d.

Akten sind einzeln verschluesselt. Fuer den Vergleich werden sie nacheinander geoeffnet; behalten wird nur eine
MOMENTAUFNAHME je Akte ohne Detaildaten (Kennzahlen, Score, Status). Betraege aus dem Bewertungsteil
(Kapitalbedarf, Grenzpreis) stehen nur darin, wenn beim Hinzufuegen der Bewertungsteil entsperrt wurde.
Gruppensummen sind einfache Summen: Innenumsaetze zwischen Verbundbetrieben werden nicht erfasst und daher nicht
herausgerechnet (ausdruecklich gekennzeichnet). Kein KI- und kein Netzwerkaufruf.
"""
import datetime

GUELTIG_MONATE = 12          # Vorgabe ohne Quelle (FA-E12), im Verbundprofil aenderbar: gueltigkeit_monate
AUFGENOMMEN_AB_STUFE = 9     # Stufe 8 freigegeben = Vertrag umgesetzt -> zaehlt zum Verbund


def _letztes_jahr(a, feld):
    from handwerk import finanzen as F
    js = F.jahre(a)
    return (F.wert(a, js[-1], feld)[0], js[-1]) if js else (None, None)


def momentaufnahme(a, profil=None, teil=None, heute=None):
    """Kennzahlen einer Akte ohne Detaildaten. teil = entsperrter Bewertungsteil (optional, fuer Betraege)."""
    from handwerk import entscheidung as EN
    from handwerk import prozess as P
    from handwerk import scoring as SC
    from handwerk import strategie as SG
    e = SC.bewerten(a, profil)
    umsatz, jahr = _letztes_jahr(a, "umsatz")
    ebit, _ = _letztes_jahr(a, "ebit")
    syn = SG.synergien(a)
    geplant = sum(z["gewichtet"] or 0 for z in syn["positiv"]
                  if z.get("status") in ("geprüft", "geplant", "vertraglich gesichert"))
    realisiert = sum(z["wirkung"] for z in syn["positiv"] if z.get("status") == "realisiert")
    ig = SG.integration(a, profil)
    d = EN.daten(a)
    stufe = P.aktuelle_stufe(a)
    s = {"name": a["kopf"]["name"], "gewerk": a["kopf"].get("gewerk_haupt", ""), "demo": bool(a.get("demo")),
         "stichtag": a["kopf"].get("bewertungsstichtag") or "", "jahr": jahr, "stufe": stufe,
         "aufgenommen": all(a["stufen"][str(n)]["status"] == "freigegeben" for n in range(1, AUFGENOMMEN_AB_STUFE)),
         "score": e["score"], "bandbreite": list(e["bandbreite"]), "klasse": e["klasse"],
         "datenqualitaet": e["datenqualitaet"], "nicht_abschliessend": bool(e["nicht_abschliessend"]),
         "k1": len(e["redflags"]["k1_bestaetigt"]), "k2": len(e["redflags"]["k2_offen"]),
         "existenz": len(e.get("existenzbedrohend") or []),
         "entscheidung": d.get("status") or "", "endgueltig": bool(d.get("endgueltig")),
         "vorschlag": EN.vorschlag(a, profil, None, e)["status"],
         "umsatz": umsatz, "ebit": ebit, "synergien_geplant": geplant, "synergien_realisiert": realisiert,
         "integration_pt": ig["bedarf"], "kapitalbedarf": None, "grenzpreis": None,
         "erstellt": (heute or datetime.date.today()).isoformat()}
    if teil:
        from handwerk import bewertung as BW
        s["kapitalbedarf"] = BW.kapitalbedarf(a, teil, profil)["spitze"]
        s["grenzpreis"] = BW.grenzpreis(a, teil, profil).get("grenzpreis")
    return s


def _monate(von, bis):
    return (bis.year - von.year) * 12 + bis.month - von.month - (bis.day < von.day)


def veraltet(s, profil=None, heute=None):
    """Grund, warum die Momentaufnahme nicht mehr vergleichbar ist, oder ''."""
    heute = heute or datetime.date.today()
    monate = ((profil or {}).get("zielprofil") or {}).get("gueltigkeit_monate") or GUELTIG_MONATE
    if not s["stichtag"]:
        return "kein Bewertungsstichtag"
    try:
        st = datetime.date.fromisoformat(s["stichtag"])
    except ValueError:
        return "Stichtag unlesbar"
    m = _monate(st, heute)
    return f"Stichtag {m} Monate alt (> {monate:g})" if m > monate else ""


def rangliste(snapshots, profil=None, heute=None):
    """Sortiert nach Score (absteigend); ohne Score ans Ende. Je Eintrag Rang, Vergleichbarkeit, Hinweise."""
    aus = []
    for s in snapshots:
        hinweise = []
        if s["nicht_abschliessend"]:
            hinweise.append("nicht abschließend bewertbar")
        v = veraltet(s, profil, heute)
        if v:
            hinweise.append(v)
        if s["demo"]:
            hinweise.append("Demo-Daten")
        aus.append(dict(s, hinweise=hinweise, vergleichbar=not hinweise))
    aus.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0), x["name"]))
    for i, x in enumerate(aus, 1):
        x["rang"] = i if x["score"] is not None else None
    return aus


def dashboard(snapshots, profil=None):
    """Holding-Dashboard: Pipeline, Gruppenkennzahlen (ohne Konsolidierung), Kapital, Synergien, Integration."""
    zp = (profil or {}).get("zielprofil") or {}
    drin = [s for s in snapshots if s["aufgenommen"]]
    pipe = [s for s in snapshots if not s["aufgenommen"]]
    je_stufe = {}
    for s in pipe:
        je_stufe[s["stufe"]] = je_stufe.get(s["stufe"], 0) + 1

    def summe(xs, k):
        w = [s[k] for s in xs if s[k] is not None]
        return {"summe": sum(w) if w else None, "n": len(w), "fehlt": len(xs) - len(w)}
    kb = summe(pipe, "kapitalbedarf")
    budget = zp.get("invest_max")
    frei = zp.get("integration_frei_pt")
    ipt = summe(pipe, "integration_pt")
    return {
        "pipeline": {"anzahl": len(pipe), "je_stufe": dict(sorted(je_stufe.items())),
                     "empfohlen": sum(1 for s in pipe if s["entscheidung"] in ("Aufnahme empfohlen",
                                                                                "Aufnahme unter Auflagen empfohlen"))},
        "verbund": {"anzahl": len(drin), "umsatz": summe(drin, "umsatz"), "ebit": summe(drin, "ebit"),
                    "hinweis": "einfache Summe – Innenumsätze werden nicht erfasst und nicht herausgerechnet"},
        "kapital": {"bedarf_pipeline": kb, "budget": budget,
                    "spielraum": None if budget is None or kb["summe"] is None else budget - kb["summe"],
                    "hinweis": "nur Akten, deren Bewertungsteil beim Hinzufügen entsperrt war"},
        "synergien": {"geplant": summe(snapshots, "synergien_geplant"),
                      "realisiert": summe(snapshots, "synergien_realisiert")},
        "integration": {"bedarf_pt": ipt, "frei_pt": frei,
                        "rest_pt": None if frei is None or ipt["summe"] is None else frei - ipt["summe"]},
    }
