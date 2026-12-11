"""Szenarien, Einzelschocks und Belastungsgrenzen (Etappe 4c-2, docs/handwerk/05_berechnungsmodell.md 5.10).

Alles liegt im Bewertungsteil (zweites Passwort). Rechenmodell fuer ein Jahr (Jahr 1 nach Aufnahme) auf Basis des
Bezugsjahrs (wie die Bewertung, 05 5.7.1):
  Umsatz      = U × (1 + Δ Umsatz %) + Δ Umsatz €
  Ergebnis    = E4 + ΔUmsatz × (1 − Materialquote) + Δ Marge Pp × Umsatz − Mehrkosten Personal + Δ Ergebnis €
                + Synergien (Anteil × Netto-Synergieregister) − einmalige Belastung
                (variabel ist nur der Material- und Fremdleistungsaufwand; alles andere gilt als fix)
  EBITDA      = Ergebnis + in E4 abgezogene Abschreibung (wie Bewertung)
  Steuern     = max(EBITDA − AfA, 0) × Steuersatz
  DSCR        = (EBITDA − Steuern − Erhaltungsinvest) ÷ (bestehender Kapitaldienst + Annuitaet Akquisitionsdarlehen)
  Cashflow    = EBITDA − Steuern − Erhaltungsinvest − Zusatzinvest − Forderungsaufbau (Umsatz ÷ 365 × Δ DSO)
                − Kapitaldienst
  Liquiditaet = liquide Mittel laut letztem Abschluss + Cashflow
  Unternehmenswert = Ertragswert (mittlerer Fall) des laufenden Ergebnisses (ohne einmalige Belastung)
Es gibt KEINE Vorgabewerte fuer die 8 Szenarien: Der Pruefer traegt die Abweichungen mit Begruendung ein; ein leeres
Szenario ist "nicht definiert". Die Einzelschocks wirken auf das Base-Szenario. Belastungsgrenze: kleinste
Schockstaerke, bei der DSCR < 1,0 oder die Liquiditaet negativ wird (Bisektion, deterministisch).
Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import bewertung as BW
from handwerk import finanzen as F
from handwerk import geschaeft as G
from handwerk import kennzahlen as KZ
from handwerk import werte as W

SZENARIEN = ("Worst Case", "Krisenszenario", "Bear", "Base", "Bull", "Integrationsszenario", "Wachstumsszenario",
             "Sanierungsszenario")
PARAMETER = {   # key: (Bezeichnung, untere, obere Grenze)
    "umsatz_pct": ("Δ Umsatz %", -100, 500),
    "marge_pp": ("Δ Ergebnismarge Prozentpunkte", -100, 100),
    "personal_eur": ("Mehrkosten Personal €/Jahr", -1e12, 1e12),
    "dso_tage": ("Δ Forderungslaufzeit Tage", -365, 365),
    "invest_eur": ("Zusätzliche Investitionen €/Jahr", 0, 1e12),
    "synergien_pct": ("Realisierte Synergien % des Netto-Synergieregisters", 0, 100),
    "zins_pp": ("Δ Zins Akquisitionsdarlehen Prozentpunkte", -20, 20),
}
DSCR_GRENZE = 1.0
# Schock: (Bezeichnung, Einheit, Obergrenze der Staerke oder None = aus Daten)
SCHOCKS = {
    "S-01": ("Ausscheiden des Inhabers (Eintritt der Ausfallsimulation „dauerhaft“)", "%", 100),
    "S-02": ("Verlust des Betriebsleiters (Mehrkosten Ersatz)", "€/Jahr", None),
    "S-03": ("Verlust mehrerer Monteure", "Anzahl", None),
    "S-04": ("Verlust des größten Kunden", "% seines Umsatzes", 100),
    "S-05": ("Umsatzrückgang", "%", 100),
    "S-06": ("Materialpreissteigerung", "%", 100),
    "S-07": ("Lohnsteigerung", "%", 100),
    "S-08": ("Forderungsausfälle", "% der Forderungen", 100),
    "S-09": ("Gewährleistungsschäden", "% des Katasters (max.)", 100),
    "S-10": ("Verzögerte Baustellen (längere Zahlungsdauer)", "Tage", 365),
    "S-11": ("Investitionsbedarf vorgezogen", "% Investitionsstau 36 Monate", 100),
    "S-12": ("Ausfall wichtiger Fahrzeuge (Ersatz)", "€", None),
    "S-13": ("Rückgang der Bautätigkeit", "% Neubau-Umsatz", 100),
    "S-14": ("Verlust von Aufträgen", "% verbindlicher Bestand", 100),
    "S-15": ("Verzögerte Integration", "Monate", 12),
    "S-16": ("Nicht realisierte Synergien", "%", 100),
    "S-17": ("Zusätzlich notwendige Geschäftsführung (Vollkosten)", "€/Jahr", None),
}


class SzenarioFehler(BW.BewertungFehler):
    pass


def ergaenzen(teil):
    BW.teil_ergaenzen(teil)
    teil.setdefault("szenarien", {})
    teil.setdefault("schocks", {})
    return teil


def _zahl(x):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "None", "nan"):
        return None
    z = W.parse_zahl(x)
    if z is None:
        raise SzenarioFehler(f"„{x}“ ist keine Zahl.")
    return z


def szenario_setzen(teil, name, werte, begruendung):
    """Abweichungen eines Szenarios; leer = Szenario nicht definiert. Begruendung Pflicht, sobald ein Wert steht."""
    ergaenzen(teil)
    if name not in SZENARIEN:
        raise SzenarioFehler(f"Unbekanntes Szenario {name}.")
    neu = {}
    for k, v in werte.items():
        if k not in PARAMETER:
            raise SzenarioFehler(f"Unbekannter Parameter {k}.")
        z = _zahl(v)
        if z is None:
            continue
        lab, lo, hi = PARAMETER[k]
        if not lo <= z <= hi:
            raise SzenarioFehler(f"{name} – {lab}: {lo:g} … {hi:g}.")
        neu[k] = z
    begruendung = str(begruendung or "").strip()
    if neu and not begruendung:
        raise SzenarioFehler(f"{name}: Begründung bzw. Quelle der Annahmen ist Pflicht.")
    if neu:
        teil["szenarien"][name] = {"werte": neu, "begruendung": begruendung}
    else:
        teil["szenarien"].pop(name, None)


def schock_setzen(teil, werte):
    """{S-xx: Staerke|None}."""
    ergaenzen(teil)
    neu = {}
    for k, v in werte.items():
        if k not in SCHOCKS:
            raise SzenarioFehler(f"Unbekannter Schock {k}.")
        z = _zahl(v)
        if z is None:
            continue
        if z < 0:
            raise SzenarioFehler(f"{k}: Stärke ≥ 0.")
        neu[k] = z
    teil["schocks"] = neu


# ---------------------------------------------------------------- Ausgangslage

def _preis(a, teil):
    w = W.zahl(a["antworten"].get("STA-23"))
    if w is not None:
        return w, "Kaufpreisvorstellung STA-23"
    s = sum(z["betrag"] for z in teil.get("zahlungen") or [] if z["art"] in BW.KAUFPREIS_ARTEN)
    return (s, "Kaufpreiszahlungen im Kapitalbedarf") if s else (0.0, "kein Kaufpreis erfasst – ohne Akquisitionsdarlehen")


def basis(a, teil):
    """Eingangswerte des Bezugsjahrs; fehlt = Liste der fehlenden Angaben (dann keine Rechnung)."""
    ergaenzen(teil)
    j = BW.bezugsjahr(a, teil)
    fehlt = []
    u = F.roh(a, j, "umsatz") if j else None
    e4, afa, ebitda = BW._e(a, teil), BW._afa(a, teil), BW._ebitda(a, teil)
    if u is None:
        fehlt.append("Umsatz des Bezugsjahrs")
    if None in (e4, afa, ebitda):
        fehlt.append("E4 und Abschreibungen des Bezugsjahrs")
    if j is not None:
        mat = F.roh(a, j, "materialaufwand")
        if mat is None:
            fehlt.append("Materialaufwand des Bezugsjahrs (variable Kosten)")
    else:
        mat = None
    fl = (F.roh(a, j, "fremdleistungen") or 0.0) if j else 0.0
    liq = F.roh(a, j, "liquide_mittel") if j else None
    if liq is None:
        fehlt.append("Liquide Mittel des Bezugsjahrs")
    fehlt += BW._fehlt(teil, ("steuersatz",))
    preis, preis_quelle = _preis(a, teil)
    if preis:
        fehlt += BW._fehlt(teil, ("fk_anteil", "fk_zins", "fk_laufzeit"))
    bestehend = 0.0
    if not teil.get("darlehen_abloesen"):
        sd = KZ.schuldendienst(a)
        if sd is None or sd["kapitaldienst"] is None:
            fehlt.append("bestehender Kapitaldienst (FIN-05/06) – oder Ablösung der Darlehen wählen")
        else:
            bestehend = sd["kapitaldienst"]
    reinvest = BW._reinvest(a)
    from handwerk import strategie as SG
    return {"jahr": j, "umsatz": u, "e4": e4, "afa": afa, "ebitda": ebitda,
            "mq": None if mat is None or not u else (mat + fl) / u, "material": mat,
            "personal": F.roh(a, j, "personalaufwand") if j else None,
            "forderungen": F.roh(a, j, "forderungen_lul") if j else None, "liquide": liq,
            "erhaltung": afa if reinvest is None else reinvest, "kapitaldienst": bestehend,
            "preis": preis, "preis_quelle": preis_quelle, "synergie_netto": SG.synergien(a)["netto"],
            "fehlt": fehlt}


def rechnen(a, teil, abw=None, b=None):
    """Ergebnis eines Jahres mit Abweichungen abw (Szenario-Parameter und Schock-Zusaetze umsatz_eur, ergebnis_eur,
    einmal_eur). Rueckgabe dict oder {"fehlt": [...]}"""
    b = b or basis(a, teil)
    if b["fehlt"]:
        return {"fehlt": b["fehlt"]}
    x = {k: 0.0 for k in PARAMETER}
    x.update({"umsatz_eur": 0.0, "ergebnis_eur": 0.0, "einmal_eur": 0.0})
    x.update(abw or {})
    umsatz = b["umsatz"] * (1 + x["umsatz_pct"] / 100) + x["umsatz_eur"]
    du = umsatz - b["umsatz"]
    laufend = (b["e4"] + du * (1 - b["mq"]) + x["marge_pp"] / 100 * umsatz - x["personal_eur"] + x["ergebnis_eur"]
               + b["synergie_netto"] * x["synergien_pct"] / 100)
    ergebnis = laufend - x["einmal_eur"]
    zu_ebitda = b["ebitda"] - b["e4"]
    ebitda = ergebnis + zu_ebitda
    s = BW.p(teil, "steuersatz") / 100
    steuern = max(ebitda - b["afa"], 0) * s
    akq = 0.0
    if b["preis"]:
        akq = BW.annuitaet(b["preis"] * BW.p(teil, "fk_anteil") / 100, BW.p(teil, "fk_zins") + x["zins_pp"],
                           BW.p(teil, "fk_laufzeit"))
    kd = b["kapitaldienst"] + akq
    zaehler = ebitda - steuern - b["erhaltung"]
    dscr = None if kd == 0 else zaehler / kd
    forderungsaufbau = umsatz / 365 * x["dso_tage"]
    cf = zaehler - x["invest_eur"] - forderungsaufbau - kd
    liq = b["liquide"] + cf
    wert, wert_grund = None, ""
    i, g = BW.kapitalisierungszins(teil, "mittel"), BW.p(teil, "wachstum")
    if i is None or g is None:
        wert_grund = "Bewertungsparameter fehlen (Ertragswert)"
    else:
        try:
            wert = BW.ewige_rente(laufend * (1 - s), i, g / 100)
        except BW.BewertungFehler as e:
            wert_grund = str(e)
    return {"fehlt": [], "umsatz": umsatz, "ergebnis": ergebnis, "ergebnis_laufend": laufend, "ebitda": ebitda,
            "steuern": steuern, "kapitaldienst": kd, "dscr": dscr, "cashflow": cf, "liquiditaet": liq,
            "finanzierungsbedarf": max(0.0, -liq), "wert": wert, "wert_grund": wert_grund,
            "kritisch": (dscr is not None and dscr < DSCR_GRENZE) or liq < 0}


def szenarien(a, teil):
    """Je Szenario Ergebnis; Base ohne Eintrag = Ausgangslage."""
    ergaenzen(teil)
    b = basis(a, teil)
    aus = {}
    for n in SZENARIEN:
        e = teil["szenarien"].get(n)
        if e is None and n != "Base":
            aus[n] = {"definiert": False}
            continue
        werte = (e or {}).get("werte") or {}
        r = rechnen(a, teil, werte, b)
        if not r["fehlt"]:
            r["rendite"] = rendite(a, teil, r, b, werte.get("zins_pp", 0.0))
        aus[n] = dict(r, definiert=True, begruendung=(e or {}).get("begruendung", "Ausgangslage ohne Abweichung"))
    return aus


# ---------------------------------------------------------------- Rendite (5.11, Etappe 5a)

def restschuld(betrag, zins_pct, jahre, nach):
    """Restschuld eines Annuitaetendarlehens nach `nach` Jahren."""
    if betrag <= 0 or nach >= jahre:
        return 0.0
    q = zins_pct / 100
    if q == 0:
        return betrag * (1 - nach / jahre)
    ann = BW.annuitaet(betrag, zins_pct, jahre)
    return betrag * (1 + q) ** nach - ann * ((1 + q) ** nach - 1) / q


def eigenkapitaleinsatz(a, teil, b):
    """Kaufpreis − Akquisitionsdarlehen + sonstige Zahlungen des Kapitalbedarfs + abgeloeste Darlehen.
    Rueckgabe (einsatz, akquisitionsdarlehen, bestehende Restschuld bei Fortfuehrung)."""
    from handwerk import finanzen as F2
    fk = b["preis"] * BW.p(teil, "fk_anteil") / 100 if b["preis"] else 0.0
    sonst = sum(z["betrag"] for z in teil.get("zahlungen") or [] if z["art"] not in BW.KAUFPREIS_ARTEN)
    d = F2.finanzierung(a, KZ.stichtag(a))["darlehen"]
    rest = d["restschuld"] if d else 0.0
    if teil.get("darlehen_abloesen"):
        return b["preis"] - fk + sonst + rest, fk, 0.0
    return b["preis"] - fk + sonst, fk, rest


def _npv(r, stroeme):
    return sum(x / (1 + r) ** t for t, x in enumerate(stroeme))


def irr(stroeme):
    """Interner Zinsfuss per Bisektion auf (−99 %, 1000 %); None, wenn kein Vorzeichenwechsel."""
    lo, hi = -0.99, 10.0
    f_lo, f_hi = _npv(lo, stroeme), _npv(hi, stroeme)
    if f_lo == 0:
        return lo
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        m = (lo + hi) / 2
        f = _npv(m, stroeme)
        if f_lo * f <= 0:
            hi = m
        else:
            lo, f_lo = m, f
        if hi - lo < 1e-10:
            break
    return (lo + hi) / 2


def rendite(a, teil, r, b, zins_pp=0.0):
    """IRR und Amortisation eines Szenarios: Einsatz in t0, Jahres-Cashflow des Szenarios (nach Kapitaldienst)
    in jedem Jahr der Haltedauer, Endwert = Ertragswert − Restschuld Akquisitionsdarlehen − Restschuld
    fortgefuehrter Darlehen (heutiger Stand, vorsichtig)."""
    h = BW.p(teil, "haltedauer")
    aus = {"irr": None, "amortisation": None, "einsatz": None, "endwert": None, "grund": ""}
    if h is None:
        aus["grund"] = "Haltedauer (Parameter) fehlt"
        return aus
    if h != int(h) or h < 1:
        aus["grund"] = "Haltedauer ganzzahlig ≥ 1 Jahr"
        return aus
    h = int(h)
    ek, fk, rest = eigenkapitaleinsatz(a, teil, b)
    aus["einsatz"] = ek
    if ek <= 0:
        aus["grund"] = "kein Eigenkapitaleinsatz erfasst (Kaufpreis bzw. Zahlungen)"
        return aus
    cf = r["cashflow"]
    kum, t = 0.0, None
    for j in range(1, h + 1):
        if kum + cf >= ek and cf > 0:
            t = j - 1 + (ek - kum) / cf
            break
        kum += cf
    aus["amortisation"] = t
    if r["wert"] is None:
        aus["grund"] = "Endwert nicht berechenbar: " + (r["wert_grund"] or "Ertragswert fehlt")
        return aus
    akq = restschuld(fk, BW.p(teil, "fk_zins") + zins_pp, BW.p(teil, "fk_laufzeit"), h) if fk else 0.0
    aus["endwert"] = r["wert"] - akq - rest
    stroeme = [-ek] + [cf] * h
    stroeme[-1] += aus["endwert"]
    aus["irr"] = irr(stroeme)
    if aus["irr"] is None:
        aus["grund"] = "kein interner Zinsfuß (Zahlungsreihe ohne Vorzeichenwechsel)"
    return aus


def wertsteigerung(a, teil):
    """5.11: Wertsteigerung = Wert auf E6 − Wert auf E4 (Ertragswert, mittlerer Fall; Bruecke hebt sich auf)."""
    e4, e6 = BW.ertragswert(a, teil, "E4"), BW.ertragswert(a, teil, "E6")
    w4, w6 = e4["werte"]["mittel"], e6["werte"]["mittel"]
    if w4 is None or w6 is None:
        return {"wert": None, "grund": "; ".join(e6["fehlt"] or e4["fehlt"]) or "Ertragswert fehlt"}
    return {"wert": w6 - w4, "e4": w4, "e6": w6, "grund": ""}


# ---------------------------------------------------------------- Einzelschocks

def _schock_daten(a, teil, b):
    """Datengrundlagen der Schocks: {S-xx: (wirkung(x) -> abw-Zusatz, obergrenze, grund)}."""
    from handwerk import anlagen as AN
    from handwerk import organisation as O
    j, u = b["jahr"], b["umsatz"]
    d = {}
    au = O.ausfall(a)
    dauer = next(x for x in au["dauern"] if x["dauer"] == "dauerhaft")
    if dauer["umsatz_risiko"] is None:
        d["S-01"] = (None, None, "Ausfallsimulation: " + dauer["umsatz_grund"])
    else:
        ko = dauer["kosten_risiko"] or 0.0
        d["S-01"] = (lambda x, ur=dauer["umsatz_risiko"], ko=ko: {"umsatz_eur": -ur * x / 100,
                                                                    "ergebnis_eur": -ko * x / 100}, 100, "")
    d["S-02"] = (lambda x: {"ergebnis_eur": -x}, u, "")
    fte = (F.roh(a, j, "produktive_fte") or F.roh(a, j, "koepfe")) if j else None
    d["S-03"] = ((lambda x, fte=fte: {"umsatz_eur": -u / fte * x}, fte, "") if fte else
                 (None, None, "Produktive Mitarbeiter (FTE) bzw. Köpfe des Bezugsjahrs fehlen"))
    k = G.kunden(a)
    top1 = k.get("top1") if k.get("vorhanden") else None
    d["S-04"] = ((lambda x, t=top1: {"umsatz_eur": -u * t / 100 * x / 100}, 100, "") if top1 is not None else
                 (None, None, k.get("grund") or "Umsatz der Top-Kunden unvollständig"))
    d["S-05"] = (lambda x: {"umsatz_eur": -u * x / 100}, 100, "")
    d["S-06"] = (lambda x: {"ergebnis_eur": -b["material"] * x / 100}, 100, "")
    d["S-07"] = ((lambda x: {"ergebnis_eur": -b["personal"] * x / 100}, 100, "") if b["personal"] is not None else
                 (None, None, "Personalaufwand des Bezugsjahrs fehlt"))
    d["S-08"] = ((lambda x: {"einmal_eur": b["forderungen"] * x / 100}, 100, "") if b["forderungen"] is not None else
                 (None, None, "Forderungen aus Lieferungen und Leistungen fehlen"))
    gw = G.gewaehrleistung(a)
    d["S-09"] = ((lambda x, m=gw["summe"]["max"]: {"einmal_eur": m * x / 100}, 100, "") if gw.get("vorhanden") else
                 (None, None, gw.get("grund")))
    d["S-10"] = (lambda x: {"dso_tage": x}, 365, "")
    if AN.liste(a):
        stau = AN.investitionsstau(a, KZ.stichtag(a))["horizonte"][36]
        d["S-11"] = (lambda x, s=stau: {"invest_eur": s * x / 100}, 100, "")
    else:
        d["S-11"] = (None, None, "Anlagenverzeichnis leer")
    d["S-12"] = (lambda x: {"invest_eur": x}, u, "")
    neubau = None
    for z in (a["antworten"].get("STA-13") or {}).get("wert") or []:
        if isinstance(z, dict) and "neubau" in str(F._spalte(z, "Geschäftsmodell") or "").lower():
            neubau = W.parse_zahl(F._spalte(z, "Umsatzanteil"))
    d["S-13"] = ((lambda x, n=neubau: {"umsatz_eur": -u * n / 100 * x / 100}, 100, "") if neubau is not None else
                 (None, None, "Neubau-Anteil am Umsatz (STA-13) nicht erfasst"))
    ab = G.auftragsbestand(a)
    d["S-14"] = ((lambda x, v=ab["je_klasse"]["verbindlich"]: {"umsatz_eur": -v * x / 100}, 100, "")
                 if ab.get("vorhanden") else (None, None, ab.get("grund")))
    return d


def _base_abw(teil):
    return dict((teil["szenarien"].get("Base") or {}).get("werte") or {})


def _mit_schock(teil, sid, x, daten, base):
    abw = dict(base)
    if sid in ("S-15", "S-16"):
        anteil = base.get("synergien_pct", 0.0)
        faktor = min(x, 12) / 12 if sid == "S-15" else x / 100
        abw["synergien_pct"] = anteil * (1 - faktor)
        return abw
    f = daten[sid][0]
    for k, v in f(x).items():
        abw[k] = abw.get(k, 0.0) + v
    return abw


def schocks(a, teil):
    """Je Schock: Wirkung bei eingestellter Staerke und Belastungsgrenze."""
    ergaenzen(teil)
    b = basis(a, teil)
    if b["fehlt"]:
        return {"fehlt": b["fehlt"], "schocks": {}}
    base = _base_abw(teil)
    daten = _schock_daten(a, teil, b)
    syn = b["synergie_netto"] * base.get("synergien_pct", 0.0) / 100
    for sid in ("S-15", "S-16"):
        daten[sid] = ((True, SCHOCKS[sid][2], "") if syn else
                      (None, None, "Im Base-Szenario sind keine Synergien angesetzt"))
    daten["S-17"] = (lambda x: {"ergebnis_eur": -x}, b["umsatz"], "")
    aus = {}
    r0 = rechnen(a, teil, base, b)
    for sid, (name, einheit, _) in SCHOCKS.items():
        f, hi, grund = daten[sid]
        e = {"name": name, "einheit": einheit, "staerke": teil["schocks"].get(sid), "ergebnis": None,
             "grenze": None, "grenze_text": "", "grund": grund}
        if f is None:
            aus[sid] = e
            continue
        if e["staerke"] is not None:
            e["ergebnis"] = rechnen(a, teil, _mit_schock(teil, sid, e["staerke"], daten, base), b)
        e["grenze"], e["grenze_text"] = _grenze(a, teil, sid, daten, base, b, hi, r0)
        aus[sid] = e
    return {"fehlt": [], "schocks": aus, "base": r0}


def _grenze(a, teil, sid, daten, base, b, hi, r0):
    if r0["kritisch"]:
        return 0.0, "bereits ohne Schock kritisch (DSCR < 1,0 oder Liquidität < 0)"
    krit = (lambda x: rechnen(a, teil, _mit_schock(teil, sid, x, daten, base), b)["kritisch"])
    if not hi or not krit(hi):
        return None, f"hält auch die Obergrenze ({hi:,.0f}) aus".replace(",", ".") if hi else "keine Obergrenze"
    lo = 0.0
    for _ in range(80):
        mitte = (lo + hi) / 2
        if krit(mitte):
            hi = mitte
        else:
            lo = mitte
        if hi - lo < 1e-6 * max(1.0, hi):
            break
    return lo, ""
