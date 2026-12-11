"""Unternehmensbewertung, Bruecke, Kapitalbedarf 36 Monate und Grenzpreis (Etappe 3b, docs/handwerk/05 5.4-5.7).

Alle Eingaben (Parameter, Planung, Vergleichstransaktionen, Zeit- und Liquidationswerte, Brueckenpositionen,
Zahlungen) liegen im Bewertungsteil der Akte, der mit einem zweiten Passwort verschluesselt ist (09_sicherheit).
Die Funktionen bekommen die Akte `a` (Pruefteil) und den entschluesselten Bewertungsteil `teil`.

Es gibt keine erfundenen Marktparameter: Basiszins, Marktrisikopraemie, Beta, Zuschlaege, Wachstum, Steuersatz,
WACC und Finanzierungsbedingungen haben keine Vorgabe. Fehlt ein Parameter, ist das Verfahren "nicht berechenbar".
Vorgaben gibt es nur, wo die Spezifikation sie nennt (DSCR-Minimum 1,3; Synergieanteil 0 %; Reserve 2 Monate).
Spannen entstehen aus den Parameterspalten "niedrig / mittel / hoch" (= Werte fuer den niedrigen, mittleren und
hohen Unternehmenswert), nicht aus pauschalen Prozenten. AWH-Parameter gelten als nicht verifiziert, bis eine
berechtigte Person sie mit Quelle bestaetigt.
"""
import statistics

from handwerk import anlagen as AN
from handwerk import finanzen as F
from handwerk import kennzahlen as KZ
from handwerk import normalisierung as N
from handwerk import organisation as O
from handwerk import werte as W

FAELLE = ("niedrig", "mittel", "hoch")
# key: (Bezeichnung, Spanne?, Vorgabe)
PARAMETER = {
    "basiszins": ("Basiszins %", True, None),
    "marktrisikopraemie": ("Marktrisikoprämie %", True, None),
    "beta": ("Beta", True, None),
    "zuschlag_groesse": ("Zuschlag Größe %", True, None),
    "zuschlag_inhaber": ("Zuschlag Inhaberabhängigkeit %", True, None),
    "zuschlag_fungibilitaet": ("Zuschlag Fungibilität %", True, None),
    "wachstum": ("Wachstum g %", True, None),
    "steuersatz": ("Steuersatz auf das Ergebnis %", False, None),
    "wacc": ("WACC für DCF %", True, None),
    "awh_basiszins": ("AWH Basiszins %", True, None),
    "awh_risikozuschlag": ("AWH Risikozuschlag %", True, None),
    "awh_individuell": ("AWH individuelle Zu-/Abschläge %", True, None),
    "synergie_anteil": ("Anteil gesicherter Synergien im Grenzpreis %", False, 0.0),
    "dscr_min": ("DSCR-Minimum im Bear-Fall", False, 1.3),
    "bear_abschlag": ("Bear-Fall: Abschlag auf EBITDA %", False, None),
    "fk_anteil": ("Kaufpreis fremdfinanziert %", False, None),
    "fk_zins": ("Zins Akquisitionsdarlehen %", False, None),
    "fk_laufzeit": ("Laufzeit Akquisitionsdarlehen Jahre", False, None),
    "reserve_monate": ("Liquiditätsreserve in Monatskosten", False, 2.0),
    "haltedauer": ("Haltedauer Jahre (Rendite)", False, None),
}
AWH_PARAMETER = ("awh_basiszins", "awh_risikozuschlag", "awh_individuell")
VERFAHREN = {"ertragswert": "Ertragswert (vereinfacht)", "awh": "AWH-Struktur (nicht verifiziert)", "dcf": "DCF",
             "multiplikator_ebit": "Multiplikator EBIT", "multiplikator_ebitda": "Multiplikator EBITDA",
             "substanz": "Substanzwert", "liquidation": "Liquidationswert"}
FORTFUEHRUNG = ("ertragswert", "awh", "dcf", "multiplikator_ebit", "multiplikator_ebitda")
KAP_ARTEN = ("Kaufpreis", "Kaufpreisrate", "Earn-out", "Transaktionskosten", "Wachstumsinvestition", "Bindungsprämie",
             "IT-Migration", "Integration", "Working-Capital-Aufbau", "Sonstiges")
AUFNAHMEKOSTEN = ("Transaktionskosten", "Bindungsprämie", "IT-Migration", "Integration")
KAUFPREIS_ARTEN = ("Kaufpreis", "Kaufpreisrate", "Earn-out")
BRUECKE_ARTEN = ("Pensionsrückstellungen", "Steuer- und SV-Risiken", "Leasing (als Schuld eingestuft)",
                 "Abweichung Working Capital", "Nicht betriebsnotwendiges Vermögen", "Sonstiges")
MONATE = 36


class BewertungFehler(ValueError):
    pass


def teil_ergaenzen(teil):
    """Fehlende Schluessel im Bewertungsteil anlegen (aeltere Akten)."""
    teil.setdefault("parameter", {})
    teil.setdefault("planung", [])
    teil.setdefault("vergleich", [])
    teil.setdefault("zeitwerte", [])
    teil.setdefault("liquidation", [])
    teil.setdefault("bruecke", [])
    teil.setdefault("zahlungen", [])
    teil.setdefault("darlehen_abloesen", False)
    teil.setdefault("leitverfahren", "ertragswert")
    teil.setdefault("bezugsjahr", None)
    teil.setdefault("awh_verifiziert", None)
    return teil


# ---------------------------------------------------------------- Parameter

def _zahl(x):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "None", "nan"):
        return None
    z = W.parse_zahl(x)
    if z is None:
        raise BewertungFehler(f"„{x}“ ist keine Zahl.")
    return z


def parameter_setzen(teil, zeilen):
    """zeilen: {key: {niedrig, mittel, hoch, quelle}}. Prueft Zahlen und Quellenpflicht."""
    neu = {}
    for k, z in zeilen.items():
        if k not in PARAMETER:
            raise BewertungFehler(f"Unbekannter Parameter {k}.")
        w = {f: _zahl(z.get(f)) for f in FAELLE}
        if not PARAMETER[k][1]:
            w["niedrig"] = w["hoch"] = None
        quelle = str(z.get("quelle") or "").strip()
        if any(v is not None for v in w.values()) and not quelle and PARAMETER[k][2] is None:
            raise BewertungFehler(f"{PARAMETER[k][0]}: Quelle ist Pflicht (z. B. Bundesbank, Gutachten, Bankangebot).")
        if w["mittel"] is None and (w["niedrig"] is not None or w["hoch"] is not None):
            raise BewertungFehler(f"{PARAMETER[k][0]}: erst den mittleren Wert eintragen.")
        if all(v is None for v in w.values()):
            continue
        neu[k] = {**w, "quelle": quelle}
    teil_ergaenzen(teil)["parameter"] = neu


def p(teil, key, fall="mittel"):
    """Parameterwert fuer einen Fall; leere Spannenwerte fallen auf "mittel" zurueck; sonst Vorgabe oder None."""
    z = (teil.get("parameter") or {}).get(key)
    if z:
        v = z.get(fall)
        return v if v is not None else z.get("mittel")
    return PARAMETER[key][2]


def _fehlt(teil, keys):
    return [PARAMETER[k][0] for k in keys if p(teil, k) is None]


# ---------------------------------------------------------------- Ergebnisbasis

def bezugsjahr(a, teil):
    js = F.jahre(a)
    j = teil.get("bezugsjahr")
    return j if j in js else (js[-1] if js else None)


def _e(a, teil, stufe="E4"):
    j = bezugsjahr(a, teil)
    return None if j is None else N.wasserfall(a, j)["stufen"][stufe]


def _afa(a, teil):
    j = bezugsjahr(a, teil)
    return None if j is None else F.roh(a, j, "abschreibungen")


def _reinvest(a):
    """Nachhaltiger Reinvestitionsbedarf NOR-27 (ersetzt in E3 die Abschreibungen) oder None."""
    r = [b["betrag"] for b in N.liste(a) if b["art"] == "NOR-27" and b["wirkt_auf"] == "ergebnis"]
    return r[0] if r else None


def _ebitda(a, teil):
    """Bereinigtes EBITDA = E4 + das, was in E4 als Abschreibung abgezogen ist (NOR-27-Bedarf, sonst AfA)."""
    e4, afa = _e(a, teil), _afa(a, teil)
    abzug = _reinvest(a)
    abzug = afa if abzug is None else abzug
    return None if e4 is None or abzug is None else e4 + abzug


def eur(x):
    return "–" if x is None else f"{x:,.0f} €".replace(",", ".")


def _leer_ergebnis(key, fehlt):
    return {"key": key, "name": VERFAHREN[key], "werte": {f: None for f in FAELLE}, "fehlt": fehlt, "hinweis": []}


def kapitalisierungszins(teil, fall):
    teile = [p(teil, k, fall) for k in ("basiszins", "marktrisikopraemie", "beta", "zuschlag_groesse",
                                         "zuschlag_inhaber", "zuschlag_fungibilitaet")]
    if None in teile:
        return None
    b, m, beta, zg, zi, zf = teile
    return (b + m * beta + zg + zi + zf) / 100


def ewige_rente(ergebnis_nach_steuern, i, g):
    """EV = E ÷ (i − g). Wirft BewertungFehler, wenn i ≤ g."""
    if i <= g:
        raise BewertungFehler(f"Kapitalisierungszins {i * 100:.2f} % ist nicht größer als das Wachstum {g * 100:.2f} %.")
    return ergebnis_nach_steuern / (i - g)


def ertragswert(a, teil, stufe="E4"):
    e = _e(a, teil, stufe)
    fehlt = _fehlt(teil, ("basiszins", "marktrisikopraemie", "beta", "zuschlag_groesse", "zuschlag_inhaber",
                          "zuschlag_fungibilitaet", "wachstum", "steuersatz"))
    if e is None:
        fehlt.insert(0, f"Ergebnis {stufe} ({bezugsjahr(a, teil) or 'kein Jahr'})")
    erg = _leer_ergebnis("ertragswert", fehlt)
    if fehlt:
        return erg
    s = p(teil, "steuersatz") / 100
    for f in FAELLE:
        i, g = kapitalisierungszins(teil, f), p(teil, "wachstum", f) / 100
        try:
            erg["werte"][f] = ewige_rente(e * (1 - s), i, g)
        except BewertungFehler as x:
            erg["fehlt"].append(f"{f}: {x}")
    erg["hinweis"].append(f"Basis {stufe} {bezugsjahr(a, teil)}: {eur(e)} vor, {eur(e * (1 - s))} nach Steuern")
    return erg


def awh(a, teil):
    """AWH-Struktur: nachhaltiger Ueberschuss nach kalkulatorischem Unternehmerlohn (E3, Mittel der bis zu drei
    letzten Jahre mit E3) nach Steuern ÷ (Basiszins + Risikozuschlag + individuelle Zu-/Abschlaege).
    Parameter und Gewichtung sind gegen das AWH-Handbuch zu verifizieren."""
    jahre = [j for j in F.jahre(a) if N.wasserfall(a, j)["stufen"]["E3"] is not None][-3:]
    fehlt = _fehlt(teil, (*AWH_PARAMETER, "steuersatz"))
    if not jahre:
        fehlt.insert(0, "Ergebnis E3 (nach kalkulatorischem Unternehmerlohn)")
    erg = _leer_ergebnis("awh", fehlt)
    if not teil.get("awh_verifiziert"):
        erg["hinweis"].append("AWH-Parameter nicht verifiziert (Handbuch V5.3).")
    if fehlt:
        return erg
    e3 = sum(N.wasserfall(a, j)["stufen"]["E3"] for j in jahre) / len(jahre)
    s = p(teil, "steuersatz") / 100
    for f in FAELLE:
        i = sum(p(teil, k, f) for k in AWH_PARAMETER) / 100
        try:
            erg["werte"][f] = ewige_rente(e3 * (1 - s), i, 0.0)
        except BewertungFehler as x:
            erg["fehlt"].append(f"{f}: {x}")
    erg["hinweis"].append(f"Ø E3 {', '.join(map(str, jahre))} (gleich gewichtet): {eur(e3)}")
    return erg


def planung_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        r = {k: _zahl(z.get(k)) for k in ("jahr", "ebit", "afa", "invest", "delta_nwc")}
        if all(v is None for v in r.values()):
            continue
        if None in r.values():
            raise BewertungFehler("Planung: je Jahr Jahr, EBIT, Abschreibungen, Investitionen und ΔNWC angeben.")
        r["jahr"] = int(r["jahr"])
        aus.append(r)
    aus.sort(key=lambda r: r["jahr"])
    if len({r["jahr"] for r in aus}) != len(aus):
        raise BewertungFehler("Planung: jedes Jahr nur einmal.")
    return aus


def dcf(a, teil):
    """EV = Σ FCF_t ÷ (1 + WACC)^t + TV ÷ (1 + WACC)^n; FCF = EBIT·(1 − s) + AfA − Invest − ΔNWC;
    TV = FCF_n · (1 + g) ÷ (WACC − g)."""
    plan = teil.get("planung") or []
    fehlt = _fehlt(teil, ("wacc", "wachstum", "steuersatz"))
    if not plan:
        fehlt.insert(0, "Planung (mind. 1 Jahr)")
    erg = _leer_ergebnis("dcf", fehlt)
    if fehlt:
        return erg
    s = p(teil, "steuersatz") / 100
    fcf = [r["ebit"] * (1 - s) + r["afa"] - r["invest"] - r["delta_nwc"] for r in plan]
    for f in FAELLE:
        w, g = p(teil, "wacc", f) / 100, p(teil, "wachstum", f) / 100
        if w <= g or w <= -1:
            erg["fehlt"].append(f"{f}: WACC {w * 100:.2f} % nicht größer als Wachstum {g * 100:.2f} %.")
            continue
        bw = sum(c / (1 + w) ** t for t, c in enumerate(fcf, 1))
        tv = fcf[-1] * (1 + g) / (w - g)
        erg["werte"][f] = bw + tv / (1 + w) ** len(fcf)
    erg["hinweis"].append(f"{len(plan)} Planjahr(e), FCF letztes Jahr {eur(fcf[-1])}")
    return erg


def vergleich_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        if all(str(z.get(k) or "").strip() in ("", "None", "nan") for k in ("bezeichnung", "multiple")):
            continue
        basis = str(z.get("basis") or "").upper()
        if basis not in ("EBIT", "EBITDA"):
            raise BewertungFehler("Vergleichstransaktion: Basis EBIT oder EBITDA.")
        m = _zahl(z.get("multiple"))
        if m is None or m <= 0:
            raise BewertungFehler("Vergleichstransaktion: Multiplikator > 0.")
        quelle = str(z.get("quelle") or "").strip()
        if not quelle:
            raise BewertungFehler("Vergleichstransaktion ohne Quelle ist nicht zulässig.")
        aus.append({"bezeichnung": str(z.get("bezeichnung") or "").strip(), "basis": basis, "multiple": m,
                    "quelle": quelle, "datum": str(z.get("datum") or "").strip()})
    return aus


def multiplikator(a, teil, basis):
    key = "multiplikator_" + basis.lower()
    ms = sorted(v["multiple"] for v in teil.get("vergleich") or [] if v["basis"] == basis)
    if not ms:
        erg = _leer_ergebnis(key, [f"Vergleichstransaktion {basis} mit Quelle – ohne Vergleichsdaten gesperrt"])
        erg["gesperrt"] = True
        return erg
    e4 = _e(a, teil)
    bezug = e4 if basis == "EBIT" else _ebitda(a, teil)
    fehlt = [] if bezug is not None else [f"E4-{basis} ({'Abschreibungen fehlen' if e4 is not None else 'E4 fehlt'})"]
    erg = _leer_ergebnis(key, fehlt)
    erg["gesperrt"] = False
    if not fehlt:
        for f, m in zip(FAELLE, (ms[0], statistics.median(ms), ms[-1])):
            erg["werte"][f] = bezug * m
        erg["hinweis"].append(f"{len(ms)} Vergleichswert(e): min {ms[0]:g} · Median {statistics.median(ms):g} · "
                              f"max {ms[-1]:g}")
    return erg


def _fremdkapital(a):
    js = F.jahre(a)
    if not js:
        return None, "kein Abschluss"
    bs, ek = F.roh(a, js[-1], "bilanzsumme"), F.roh(a, js[-1], "eigenkapital")
    return (None, "Bilanzsumme oder Eigenkapital fehlt") if None in (bs, ek) else (bs - ek, "")


def substanz(a, teil):
    """Zeitwerte der betriebsnotwendigen Anlagen + Vorraete + Forderungen − Fremdkapital (Bilanzsumme − EK)."""
    zw = teil.get("zeitwerte") or []
    js = F.jahre(a)
    fehlt = [] if zw else ["Zeitwerte der Anlagen (Gutachten oder Prüfer)"]
    fk, grund = _fremdkapital(a)
    if fk is None:
        fehlt.append("Fremdkapital: " + grund)
    vr = F.roh(a, js[-1], "vorraete") if js else None
    fo = F.roh(a, js[-1], "forderungen_lul") if js else None
    if vr is None or fo is None:
        fehlt.append("Vorräte und Forderungen (Abschluss)")
    erg = _leer_ergebnis("substanz", fehlt)
    if not fehlt:
        v = sum(x["wert"] for x in zw) + vr + fo - fk
        erg["werte"] = {f: v for f in FAELLE}
        erg["hinweis"].append("Ein Wert ohne Spanne (Zeitwerte mit Herkunft).")
    return erg


def zeitwerte_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        w = _zahl(z.get("wert"))
        if w is None and not str(z.get("bezeichnung") or "").strip():
            continue
        if w is None or w < 0:
            raise BewertungFehler("Zeitwert: Betrag ≥ 0 angeben.")
        herk = z.get("herkunft") if z.get("herkunft") in ("Gutachten", "Prüfer") else None
        if not herk:
            raise BewertungFehler("Zeitwert: Herkunft Gutachten oder Prüfer.")
        aus.append({"bezeichnung": str(z.get("bezeichnung") or "").strip(), "wert": w, "herkunft": herk})
    return aus


def liquidation_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        w = {f: _zahl(z.get(f)) for f in FAELLE}
        if all(v is None for v in w.values()) and not str(z.get("bezeichnung") or "").strip():
            continue
        if w["mittel"] is None:
            raise BewertungFehler("Liquidation: mittleren Wert eintragen.")
        if z.get("art") not in ("Erlös", "Kosten"):
            raise BewertungFehler("Liquidation: Art Erlös oder Kosten.")
        aus.append({"bezeichnung": str(z.get("bezeichnung") or "").strip(), "art": z["art"],
                    **{f: (w[f] if w[f] is not None else w["mittel"]) for f in FAELLE}})
    return aus


def liquidation(a, teil):
    """Σ Veraeusserungserloese − Σ Kosten (Sozialplan, Abwicklung) − Fremdkapital; Spalten je Fall."""
    li = teil.get("liquidation") or []
    fk, grund = _fremdkapital(a)
    fehlt = ([] if any(x["art"] == "Erlös" for x in li) else ["Veräußerungswerte"]) + \
        ([] if fk is not None else ["Fremdkapital: " + grund])
    erg = _leer_ergebnis("liquidation", fehlt)
    if not fehlt:
        for f in FAELLE:
            erg["werte"][f] = sum(x[f] for x in li if x["art"] == "Erlös") - sum(x[f] for x in li if x["art"] == "Kosten") - fk
        erg["hinweis"].append("Untergrenze des Werts.")
    return erg


def verfahren(a, teil):
    """Alle Verfahren; dazu Hinweis, wenn der Liquidationswert ueber einem Fortfuehrungswert liegt."""
    teil_ergaenzen(teil)
    erg = {"ertragswert": ertragswert(a, teil), "awh": awh(a, teil), "dcf": dcf(a, teil),
           "multiplikator_ebit": multiplikator(a, teil, "EBIT"), "multiplikator_ebitda": multiplikator(a, teil, "EBITDA"),
           "substanz": substanz(a, teil), "liquidation": liquidation(a, teil)}
    lq = erg["liquidation"]["werte"]["mittel"]
    hinweise = []
    if lq is not None:
        for k in FORTFUEHRUNG:
            v = erg[k]["werte"]["mittel"]
            if v is not None and lq > v:
                hinweise.append(f"Liquidationswert liegt über dem {VERFAHREN[k]} – Fortführung wirtschaftlich nicht "
                                "begründet, bitte prüfen.")
    return {"verfahren": erg, "hinweise": hinweise,
            "berechnet": [k for k, v in erg.items() if v["werte"]["mittel"] is not None]}


# ---------------------------------------------------------------- Bruecke 5.5

def bruecke_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        w = {k: _zahl(z.get(k)) for k in ("min", "wahrscheinlich", "max")}
        if all(v is None for v in w.values()) and not str(z.get("bezeichnung") or "").strip():
            continue
        if w["wahrscheinlich"] is None:
            raise BewertungFehler("Brücke: wahrscheinlichen Wert eintragen (− mindert, + erhöht den Eigenkapitalwert).")
        if z.get("art") not in BRUECKE_ARTEN:
            raise BewertungFehler("Brücke: Art wählen.")
        if not str(z.get("quelle") or "").strip():
            raise BewertungFehler("Brücke: Quelle bzw. Begründung ist Pflicht.")
        w = {k: (v if v is not None else w["wahrscheinlich"]) for k, v in w.items()}
        aus.append({"bezeichnung": str(z.get("bezeichnung") or z["art"]).strip(), "art": z["art"], **w,
                    "quelle": str(z["quelle"]).strip()})
    return aus


def bruecke(a, teil):
    """Positionen mit Wirkung je Fall (niedrig = ungünstigster Wert). Automatisch: Nettofinanzverschuldung,
    Gesellschafterdarlehen ohne Rangruecktritt, Gewaehrleistungskataster (ausser NOR-17 in der Bruecke),
    Bereinigungen mit Ziel Bruecke. Dazu die manuellen Positionen."""
    from handwerk import geschaeft as G
    pos, fehlt = [], []

    def add(name, quelle, werte):
        lo, hi = min(werte), max(werte)
        pos.append({"name": name, "quelle": quelle, "niedrig": lo, "mittel": werte[1], "hoch": hi})

    sd = KZ.schuldendienst(a)
    if sd and sd["nfv"] is not None:
        add("Nettofinanzverschuldung", f"Abschluss {sd['jahr']}: Bankverbindlichkeiten − liquide Mittel",
            [-sd["nfv"]] * 3)
    else:
        fehlt.append("Nettofinanzverschuldung (Bankverbindlichkeiten und liquide Mittel im Abschluss)")
    gd = F.finanzierung(a, KZ.stichtag(a))["gesellschafterdarlehen"]
    if gd and gd["ohne_rangruecktritt"]:
        add("Gesellschafterdarlehen ohne Rangrücktritt", "FIN-08", [-gd["ohne_rangruecktritt"]] * 3)
    nor = N.liste(a)
    if any(b["art"] == "NOR-17" and b["wirkt_auf"] == "bruecke" for b in nor):
        fehlt_g = "Gewährleistungskataster nicht angesetzt – NOR-17 steht bereits in der Brücke."
        pos.append({"name": "Hinweis", "quelle": fehlt_g, "niedrig": 0.0, "mittel": 0.0, "hoch": 0.0})
    else:
        gw = G.gewaehrleistung(a)
        if gw["vorhanden"]:
            s = gw["summe"]
            add("Gewährleistung (Kataster)", "GEW-02", [-s["max"], -s["wahrscheinlich"], -s["min"]])
    for b in nor:
        if b["wirkt_auf"] == "bruecke":
            add(f"{b['id']} {N.ARTEN[b['art']][0]}", b["begruendung"], [b["betrag"]] * 3)
    for x in teil.get("bruecke") or []:
        add(x["bezeichnung"], f"{x['art']} · {x['quelle']}", [x["min"], x["wahrscheinlich"], x["max"]])
    summe = {f: sum(q[f] for q in pos) for f in FAELLE}
    return {"positionen": pos, "summe": summe, "fehlt": fehlt}


def eigenkapitalwerte(a, teil, v=None, br=None):
    """EK-Wert je Verfahren und Fall = EV + Bruecke (gleicher Fall). Nur Fortfuehrungsverfahren."""
    v = v or verfahren(a, teil)
    br = br or bruecke(a, teil)
    aus = {}
    for k in FORTFUEHRUNG:
        w = v["verfahren"][k]["werte"]
        aus[k] = {f: None if w[f] is None or br["fehlt"] else w[f] + br["summe"][f] for f in FAELLE}
    return aus


# ---------------------------------------------------------------- Kapitalbedarf 5.6

def zahlungen_normalisieren(zeilen):
    aus = []
    for z in zeilen:
        b = _zahl(z.get("betrag"))
        m = _zahl(z.get("monat"))
        if b is None and m is None and not z.get("art"):
            continue
        if z.get("art") not in KAP_ARTEN:
            raise BewertungFehler("Zahlung: Art wählen (" + ", ".join(KAP_ARTEN) + ").")
        if m is None or not 1 <= m <= MONATE or m != int(m):
            raise BewertungFehler(f"Zahlung: Monat 1–{MONATE}.")
        if b is None or b <= 0:
            raise BewertungFehler("Zahlung: Betrag > 0 (Abflüsse positiv).")
        bed = str(z.get("bedingung") or "").strip()
        if z["art"] == "Earn-out" and not bed:
            raise BewertungFehler("Earn-out braucht eine Bedingung.")
        aus.append({"monat": int(m), "art": z["art"], "betrag": b, "bedingung": bed})
    return sorted(aus, key=lambda x: (x["monat"], x["art"]))


def _monatskosten(a):
    js = F.jahre(a)
    if not js:
        return None
    u, e = F.roh(a, js[-1], "umsatz"), F.wert(a, js[-1], "ebit")[0]
    return None if None in (u, e) else (u - e) / 12


def kapitalbedarf(a, teil, profil=None, earnout=True):
    """Monatsraster 1-36 (Base): Zahlungen, Darlehensabloesung, Investitionsstau, Kapitalbedarf-Bereinigungen,
    einmalige Fuehrungskosten, Liquiditaetsreserve − operativer Cashflow. Rueckgabe: monate, spitze, monat_spitze,
    je_art, hinweise."""
    teil_ergaenzen(teil)
    m = {i: {} for i in range(1, MONATE + 1)}
    hinweise = []

    def buche(monat, art, betrag):
        m[monat][art] = m[monat].get(art, 0.0) + betrag

    for z in teil["zahlungen"]:
        if z["art"] == "Earn-out" and not earnout:
            continue
        buche(z["monat"], z["art"], z["betrag"])
    if teil["darlehen_abloesen"]:
        d = F.finanzierung(a, KZ.stichtag(a))["darlehen"]
        if d:
            buche(1, "Darlehensablösung", d["restschuld"])
        else:
            hinweise.append("Darlehensablösung gewählt, aber keine Darlehensliste FIN-05.")
    kb = [b for b in N.liste(a) if b["wirkt_auf"] == "kapitalbedarf"]
    for b in kb:
        buche(1, f"Bereinigung {b['id']}", -b["betrag"])
    if any(b["art"] == "NOR-15" for b in kb):
        hinweise.append("Investitionsstau aus dem Anlagenverzeichnis nicht angesetzt – NOR-15 steht bereits im "
                        "Kapitalbedarf (keine Doppelzählung).")
    elif AN.liste(a):
        inv = AN.investitionsstau(a, KZ.stichtag(a))
        h = inv["horizonte"]
        sofort = inv["ueberfaellig_summe"] + inv["reparatur"]
        buche(1, "Investitionsstau", sofort)
        for von, bis, betrag in ((1, 12, h[12] - sofort), (13, 24, h[24] - h[12]), (25, 36, h[36] - h[24])):
            for i in range(von, bis + 1):
                if betrag:
                    buche(i, "Investitionsstau", betrag / 12)
        if inv["unvollstaendig"]:
            hinweise.append(f"{len(inv['unvollstaendig'])} Anlage(n) unvollständig – nicht im Investitionsstau.")
    fk = O.einmalkosten_fuehrung(a, profil)
    if fk:
        buche(1, "Führungsaufbau (einmalig)", fk)
    mk = _monatskosten(a)
    rm = p(teil, "reserve_monate")
    if mk is None:
        hinweise.append("Liquiditätsreserve nicht berechenbar (Umsatz oder EBIT fehlt).")
    elif rm:
        buche(1, "Liquiditätsreserve", rm * mk)
    js = F.jahre(a)
    ocf = F.roh(a, js[-1], "operativer_cashflow") if js else None
    if ocf is None:
        hinweise.append("Operativer Cashflow fehlt – nicht gegengerechnet (Bedarf eher zu hoch).")
    else:
        for i in m:
            buche(i, "Operativer Cashflow", -ocf / 12)
    kum, aus = 0.0, []
    for i in range(1, MONATE + 1):
        s = sum(m[i].values())
        kum += s
        aus.append({"monat": i, "bedarf": s, "kumuliert": kum, "posten": m[i]})
    spitze = max(aus, key=lambda x: x["kumuliert"])
    je_art = {}
    for x in aus:
        for k, v in x["posten"].items():
            je_art[k] = je_art.get(k, 0.0) + v
    return {"monate": aus, "spitze": max(spitze["kumuliert"], 0.0),
            "monat_spitze": spitze["monat"] if spitze["kumuliert"] > 0 else None, "je_art": je_art,
            "hinweise": hinweise + ["Nur Base-Fall; Kapitalbedarf je Szenario ist noch nicht umgesetzt (Szenarien: Teil „Szenarien & "
                                    "Schocks“)."]}


# ---------------------------------------------------------------- Grenzpreis 5.7

def annuitaet(betrag, zins_pct, jahre):
    if betrag <= 0:
        return 0.0
    if jahre <= 0:
        raise BewertungFehler("Laufzeit > 0 Jahre.")
    q = zins_pct / 100
    return betrag / jahre if q == 0 else betrag * q * (1 + q) ** jahre / ((1 + q) ** jahre - 1)


def dscr(a, teil, preis):
    """DSCR im Bear-Fall = (EBITDA_bear − Steuern − Erhaltungsinvest) ÷ (bestehender Kapitaldienst +
    Annuitaet des Akquisitionsdarlehens). EBITDA = E4 + in E4 abgezogene Abschreibung (NOR-27-Bedarf, sonst AfA);
    Steuern auf (EBITDA − AfA); Erhaltungsinvest = NOR-27-Bedarf, sonst AfA. Rueckgabe (wert|None, fehlt)."""
    fehlt = _fehlt(teil, ("bear_abschlag", "fk_anteil", "fk_zins", "fk_laufzeit", "steuersatz"))
    e4, afa = _e(a, teil), _afa(a, teil)
    if e4 is None or afa is None:
        fehlt.append("E4 und Abschreibungen des Bezugsjahrs")
    sd = KZ.schuldendienst(a)
    bestehend = 0.0
    if not teil.get("darlehen_abloesen"):
        if sd is None or sd["kapitaldienst"] is None:
            fehlt.append("bestehender Kapitaldienst (FIN-05/06) – oder Ablösung der Darlehen wählen")
        else:
            bestehend = sd["kapitaldienst"]
    if fehlt:
        return None, fehlt
    ebitda = _ebitda(a, teil) * (1 - p(teil, "bear_abschlag") / 100)
    steuern = max(ebitda - afa, 0) * p(teil, "steuersatz") / 100
    erhaltung = _reinvest(a)
    erhaltung = afa if erhaltung is None else erhaltung
    kd = bestehend + annuitaet(preis * p(teil, "fk_anteil") / 100, p(teil, "fk_zins"), p(teil, "fk_laufzeit"))
    zaehler = ebitda - steuern - erhaltung
    return (float("inf") if kd == 0 and zaehler >= 0 else (zaehler / kd if kd else float("-inf"))), []


def grenzpreis(a, teil, profil=None):
    """Grenzpreis = EK-Wert (Leitverfahren, mittel, E4) + Anteil gesicherter Synergien − einmalige Aufnahmekosten;
    danach Finanzierungspruefung: Preis per Bisektion so weit senken, bis DSCR ≥ Minimum (deterministisch)."""
    teil_ergaenzen(teil)
    leit = teil["leitverfahren"] if teil["leitverfahren"] in FORTFUEHRUNG else "ertragswert"
    v = verfahren(a, teil)
    br = bruecke(a, teil)
    ek = eigenkapitalwerte(a, teil, v, br)[leit]["mittel"]
    erg = {"leitverfahren": leit, "ek_wert": ek, "synergien": 0.0, "aufnahmekosten": 0.0, "vor_finanzierung": None,
           "grenzpreis": None, "dscr": None, "dscr_min": p(teil, "dscr_min"), "finanzierung": "", "fehlt": [],
           "hinweise": []}
    if ek is None:
        erg["fehlt"] = v["verfahren"][leit]["fehlt"] + br["fehlt"] or ["EK-Wert des Leitverfahrens"]
        return erg
    anteil = p(teil, "synergie_anteil") or 0.0
    if anteil:
        e5 = ertragswert(a, teil, "E5")["werte"]["mittel"]
        e4 = ertragswert(a, teil, "E4")["werte"]["mittel"]
        if None in (e5, e4):
            erg["hinweise"].append("Synergiewert nicht berechenbar (Ertragswert E4/E5) – nicht angesetzt.")
        else:
            erg["synergien"] = anteil / 100 * (e5 - e4)
    erg["aufnahmekosten"] = sum(z["betrag"] for z in teil["zahlungen"] if z["art"] in AUFNAHMEKOSTEN) \
        + O.einmalkosten_fuehrung(a, profil)
    vor = ek + erg["synergien"] - erg["aufnahmekosten"]
    erg["vor_finanzierung"] = vor
    if vor <= 0:
        erg["grenzpreis"] = 0.0
        erg["hinweise"].append("Eigenkapitalwert abzüglich Aufnahmekosten ist nicht positiv.")
        return erg
    d_vor, fehlt = dscr(a, teil, vor)
    if fehlt:
        erg["fehlt"] = ["Finanzierungsprüfung: " + x for x in fehlt]
        erg["finanzierung"] = "nicht geprüft"
        return erg
    mini = erg["dscr_min"]
    if d_vor >= mini:
        erg.update(grenzpreis=vor, dscr=d_vor, finanzierung="bestanden")
        return erg
    d0, _ = dscr(a, teil, 0.0)
    if d0 < mini:
        erg.update(grenzpreis=None, dscr=d0, finanzierung="nicht tragfähig")
        erg["hinweise"].append(f"Auch ohne Akquisitionsdarlehen liegt der DSCR im Bear-Fall bei {d0:.2f} < {mini:g}.")
        return erg
    lo, hi = 0.0, vor
    for _ in range(100):
        mitte = (lo + hi) / 2
        if dscr(a, teil, mitte)[0] >= mini:
            lo = mitte
        else:
            hi = mitte
        if hi - lo < 1:
            break
    erg.update(grenzpreis=lo, dscr=dscr(a, teil, lo)[0], finanzierung="gesenkt")
    erg["hinweise"].append(f"Grenzpreis wegen DSCR < {mini:g} im Bear-Fall von {eur(vor)} gesenkt.")
    return erg


def kaufpreis_vergleich(a, gp):
    """Kaufpreisvorstellung STA-23 gegen Grenzpreis (Hinweis "Preis über Grenzpreis")."""
    w = W.zahl(a["antworten"].get("STA-23"))
    if w is None or gp.get("grenzpreis") is None:
        return None
    return {"vorstellung": w, "ueber": w > gp["grenzpreis"]}


# ---------------------------------------------------------------- Status im Pruefteil (ohne Zahlen)

def status(a, teil, profil=None):
    """Zusammenfassung OHNE Betraege fuer den Pruefteil (Freigabe Stufe 6)."""
    from handwerk import scoring as SC
    v = verfahren(a, teil)
    kb = kapitalbedarf(a, teil, profil)
    gp = grenzpreis(a, teil, profil)
    preis = W.zahl(a["antworten"].get("STA-23"))
    d_bear = None
    if preis is not None:
        d, fehlt = dscr(a, teil, preis)
        d_bear = None if fehlt else d
    return {"verfahren": v["berechnet"],
            "pre_noten": SC.pre_noten(preis, gp["grenzpreis"], gp["ek_wert"], d_bear),
            "liquidation_ueber_fortfuehrung": bool(v["hinweise"]),
            "kapitalbedarf": any(z["art"] in KAUFPREIS_ARTEN for z in teil["zahlungen"]) and kb["monat_spitze"] is not None,
            "grenzpreis": gp["grenzpreis"] is not None, "finanzierung": gp["finanzierung"],
            "awh_verifiziert": bool(teil.get("awh_verifiziert")), "am": W.jetzt()}


def offene_kriterien(a):
    """Freigabekriterien Stufe 6 (07): ≥ 2 Verfahren, Kapitalbedarf, Grenzpreis, keine Doppelzaehlung."""
    s = a.get("bewertung_status")
    offen = []
    if not s:
        return ["Bewertungsteil ist noch nicht berechnet (Bereich Bewertungsteil 🔒)."]
    if len([k for k in s["verfahren"] if k in FORTFUEHRUNG or k in ("substanz", "liquidation")]) < 2:
        offen.append("Mindestens zwei Bewertungsverfahren müssen berechnet sein.")
    if not s["kapitalbedarf"]:
        offen.append("Kapitalbedarf 36 Monate ist nicht erfasst (mindestens eine Kaufpreiszahlung).")
    if not s["grenzpreis"]:
        offen.append("Grenzpreis ist nicht berechnet (Parameter oder Finanzierungsprüfung fehlen).")
    dz = N.doppelzaehlungen(N.liste(a))
    if dz:
        offen.append("Doppelzählung in den Bereinigungen: " + " ".join(dz))
    return offen
