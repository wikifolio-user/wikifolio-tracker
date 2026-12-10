"""Inhaber und Organisation (Etappe 3a, docs/handwerk/05_berechnungsmodell.md 5.8 und 5.9).

Aufgabenmatrix INH-A01 ... INH-A17, Inhaberabhaengigkeitsindex 0-100, Ausfallsimulation, zweite Fuehrungsebene mit
Abdeckungsgrad und Fuehrungsbedarf. Alles deterministisch; Annahmen (Gewichte, Abwanderungsfaktoren, Lohnnebenkosten,
Recruiting) liegen im Verbundprofil und sind als Vorgaben ohne Quelle gekennzeichnet. Fehlende Angaben werden nie
durch 0 ersetzt.
"""
import copy

from handwerk import audit
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import werte as W

AUSFUEHREND = ("Inhaber", "Inhaber und Team", "Team")
DOKU = ("nein", "teilweise", "ja")
DOKU_FAKTOR = {"nein": 1.0, "teilweise": 0.7, "ja": 0.4}          # 5.8: undokumentiert / teilweise / dokumentiert
DAUERN = ("1 Woche", "1 Monat", "3 Monate", "6 Monate", "12 Monate", "dauerhaft")
DAUER_MONATE = {"1 Woche": 0.25, "1 Monat": 1, "3 Monate": 3, "6 Monate": 6, "12 Monate": 12, "dauerhaft": 12}
DAUER_TAGE = {"1 Woche": 7, "1 Monat": 30, "3 Monate": 91, "6 Monate": 182, "12 Monate": 365, "dauerhaft": None}
ROLLEN = ("Geschäftsführer", "Betriebsleiter", "Meister", "technische Leitung", "Projektleitung", "Bauleitung",
          "Obermonteur", "Vorarbeiter", "kaufmännische Leitung", "Sonstige")
RISIKO = ("gering", "mittel", "hoch", "unbekannt")
BEDARF_ART = {"NOR-21": "Geschäftsführung", "NOR-22": "technische Betriebsleitung", "NOR-23": "kaufmännische Leitung"}
NOTEN = ("verantwortung", "entscheidung", "vertretung", "fachlich", "fuehrung", "nachfolge")
NOTE_FRAGE = {"verantwortung": "FUE-02", "entscheidung": "FUE-03", "vertretung": "FUE-04", "fachlich": "FUE-05",
              "fuehrung": "FUE-06", "nachfolge": "FUE-08"}
BERECHNET_BELEG = "aus Führungsrollen"

# Vorgaben ohne Quelle (5.8 / 5.9), im Verbundprofil aenderbar
ANNAHMEN = {
    "inhaber_gewichte": {"aufgaben": 35, "kunden": 20, "qualifikation": 15, "operativ": 10, "vertretung": 10,
                         "notfall": 10},
    "abwanderung_pct": {"1 Woche": 0, "1 Monat": 5, "3 Monate": 15, "6 Monate": 30, "12 Monate": 50, "dauerhaft": 70},
    "lohnnebenkosten_pct": 25.0,
    "recruiting_pct": 25.0,
    "interim_monatskosten": None,            # keine Vorgabe: ohne Eingabe ist das Kosten-Risiko "nicht berechenbar"
}
KOMPONENTEN = {"aufgaben": "Aufgabenmatrix (nur Inhaber, keine Vertretung)", "kunden": "Inhabergebundener Umsatz (INH-13)",
               "qualifikation": "Fachliche Qualifikation nur beim Inhaber (INH-A14)",
               "operativ": "Operativer Anteil (INH-02)", "vertretung": "Fehlende Vertretung (FUE-04)",
               "notfall": "Notfallhandbuch/Vollmachten (INH-14/15)"}
EINSTUFUNG = ((20, "gering"), (40, "mäßig"), (60, "erheblich"), (80, "hoch"), (100, "kritisch"))
MIN_AUFGABEN = 12                            # Aufgabenkomponente gilt als bekannt ab 12 beantworteten Aufgaben
VORLAEUFIG_UNTER = 0.7                       # Index "vorlaeufig", wenn < 70 % des Gewichts bekannt


class OrgFehler(ValueError):
    pass


def annahmen(profil=None):
    """Annahmen aus dem Verbundprofil, ergaenzt um die Vorgaben."""
    zp = (profil or {}).get("zielprofil") or {}
    a = copy.deepcopy(ANNAHMEN)
    for k in a:
        if isinstance(a[k], dict):
            a[k].update(zp.get(k) or {})
        elif k in zp:
            a[k] = zp[k]
    return a


# ---------------------------------------------------------------- Aufgabenmatrix

def aufgaben_fragen():
    return [f for f in K.fragen() if f["antworttyp"] == "aufgabe"]


def aufgabe_normalisieren(d):
    """dict -> geprueftes dict. Wirft OrgFehler."""
    aus = d.get("ausfuehrend")
    if aus not in AUSFUEHREND:
        raise OrgFehler(f"„Wer führt aus“: {', '.join(AUSFUEHREND)}.")
    doku = d.get("dokumentiert")
    if doku not in DOKU:
        raise OrgFehler("Dokumentiert: ja, teilweise oder nein.")
    bis = d.get("vertretung_bis") or ""
    vertretung = str(d.get("vertretung") or "").strip()
    if vertretung and bis not in DAUERN:
        bis = "dauerhaft"
    if not vertretung:
        bis = ""
    zeit = d.get("zeitanteil_inhaber")
    zeit = None if zeit in (None, "") or (isinstance(zeit, float) and zeit != zeit) else W.parse_zahl(zeit)
    if zeit is not None and not 0 <= zeit <= 100:
        raise OrgFehler("Zeitanteil Inhaber 0–100 %.")
    return {"ausfuehrend": aus, "vertretung": vertretung, "vertretung_bis": bis, "dokumentiert": doku,
            "zeitanteil_inhaber": zeit}


def aufgabe(a, fid):
    """Strukturierte Aufgabe oder None (leer, unbekannt, n. a. oder nur Rohtext aus dem Fragebogen)."""
    wo = a["antworten"].get(fid)
    if wo and wo.get("status") == "erfasst" and isinstance(wo.get("wert"), dict):
        try:
            return aufgabe_normalisieren(wo["wert"])
        except OrgFehler:
            return None
    return None


def inhaberaufgabe(x):
    return x["ausfuehrend"] in ("Inhaber", "Inhaber und Team")


def nur_inhaber(x):
    """Nur der Inhaber, keine Vertretung (Kern des Index)."""
    return x["ausfuehrend"] == "Inhaber" and not x["vertretung"]


def vertreten_fuer(x, dauer):
    """Ist die Aufgabe bei Ausfall des Inhabers fuer `dauer` abgedeckt?"""
    if x["ausfuehrend"] == "Team":
        return True
    if not x["vertretung"]:
        return False
    return DAUERN.index(x["vertretung_bis"] or "dauerhaft") >= DAUERN.index(dauer)


def matrix(a):
    """[(frage, aufgabe|None, wert_objekt)] fuer alle 17 Aufgaben."""
    return [(f, aufgabe(a, f["id"]), a["antworten"].get(f["id"])) for f in aufgaben_fragen()]


# ---------------------------------------------------------------- Index 5.8

def _erfasst(a, fid):
    wo = a["antworten"].get(fid)
    return wo if wo and wo.get("status") == "erfasst" else None


def _vollmachten_vorhanden(wo):
    if not wo:
        return None
    t = str(wo.get("wert") or "").strip().lower()
    return bool(t) and t not in ("keine", "nein", "-", "—", "niemand")


def index(a, profil=None):
    """Inhaberabhaengigkeitsindex 0-100 (nur bekannte Komponenten). Rueckgabe dict mit wert, einstufung,
    vorlaeufig, bekannt_anteil, komponenten [{key, text, gewicht, a, bekannt, grund}]."""
    g = annahmen(profil)["inhaber_gewichte"]
    komp = []

    def k(key, wert, grund):
        komp.append({"key": key, "text": KOMPONENTEN[key], "gewicht": float(g.get(key) or 0), "a": wert,
                     "bekannt": wert is not None, "grund": grund})

    # Aufgabenmatrix
    m = [(f, x, wo) for f, x, wo in matrix(a) if not (wo and wo.get("status") == "nicht_anwendbar")]
    bekannt = [x for _, x, _ in m if x]
    if len(bekannt) >= min(MIN_AUFGABEN, len(m)) and bekannt:
        summe = sum(DOKU_FAKTOR[x["dokumentiert"]] for x in bekannt if nur_inhaber(x))
        n_nur = sum(nur_inhaber(x) for x in bekannt)
        k("aufgaben", summe / len(bekannt), f"{n_nur} von {len(bekannt)} Aufgaben nur beim Inhaber, gewichtet nach "
                                            "Dokumentation")
    else:
        k("aufgaben", None, f"nur {len(bekannt)} von {len(m)} Aufgaben strukturiert erfasst (mind. {MIN_AUFGABEN})")
    # Kunden INH-13
    x = W.zahl(a["antworten"].get("INH-13"))
    k("kunden", None if x is None else min(max(x, 0), 100) / 100, "INH-13" if x is not None else "INH-13 fehlt")
    # Qualifikation INH-A14
    q = aufgabe(a, "INH-A14")
    if q is None:
        k("qualifikation", None, "INH-A14 fehlt")
    elif q["ausfuehrend"] == "Inhaber":
        k("qualifikation", 0.5 if q["vertretung"] else 1.0,
          "nur Inhaber, Ersatz in Aussicht" if q["vertretung"] else "nur über den Inhaber gesichert")
    else:
        k("qualifikation", 0.0, "auch außerhalb des Inhabers vorhanden")
    # Operativ INH-02
    x = W.zahl(a["antworten"].get("INH-02"))
    k("operativ", None if x is None else min(max(x, 0), 100) / 100, "INH-02" if x is not None else "INH-02 fehlt")
    # Vertretung FUE-04 (bestes Teammitglied)
    wo = a["antworten"].get("FUE-04")
    if wo and wo.get("status") == "nicht_anwendbar":
        k("vertretung", 1.0, "keine Führungsrolle neben dem Inhaber (FUE-04 n. a.)")
    else:
        x = W.zahl(wo)
        k("vertretung", None if x is None else 1 - min(max(x, 0), 5) / 5, "FUE-04" if x is not None else "FUE-04 fehlt")
    # Notfall INH-14/15
    hb, vm = _erfasst(a, "INH-14"), _vollmachten_vorhanden(_erfasst(a, "INH-15"))
    if hb is None or vm is None:
        k("notfall", None, "INH-14 oder INH-15 fehlt")
    else:
        n = (hb["wert"] is True) + bool(vm)
        k("notfall", {0: 1.0, 1: 0.5, 2: 0.0}[n], {0: "weder Notfallhandbuch noch Vollmachten", 1: "nur eines von beiden",
                                                   2: "Notfallhandbuch und Vollmachten vorhanden"}[n])
    gesamt = sum(c["gewicht"] for c in komp)
    gb = sum(c["gewicht"] for c in komp if c["bekannt"])
    wert = 100 * sum(c["gewicht"] * c["a"] for c in komp if c["bekannt"]) / gb if gb else None
    return {"wert": wert, "einstufung": einstufung(wert), "vorlaeufig": not gesamt or gb / gesamt < VORLAEUFIG_UNTER,
            "bekannt_anteil": gb / gesamt if gesamt else 0.0, "komponenten": komp}


def einstufung(wert):
    if wert is None:
        return "nicht berechenbar"
    for grenze, t in EINSTUFUNG:
        if wert <= grenze:
            return t
    return "kritisch"


# ---------------------------------------------------------------- Ausfallsimulation 5.8

def ausfall(a, profil=None):
    """Je Ausfalldauer: Aufgaben ohne Vertretung, Umsatz-, Kosten- und Liquiditaetsrisiko. Fehlende Eingaben -> None
    mit Grund."""
    an = annahmen(profil)
    js = F.jahre(a)
    jahr = js[-1] if js else None
    umsatz = F.roh(a, jahr, "umsatz") if jahr else None
    inh13 = W.zahl(a["antworten"].get("INH-13"))
    gebunden = umsatz * inh13 / 100 if umsatz is not None and inh13 is not None else None
    interim = an["interim_monatskosten"]
    m = [(f, x) for f, x, _ in matrix(a)]
    unbekannt = [f["id"] for f, x in m if x is None]
    erg = []
    for d in DAUERN:
        ohne = [f["id"] for f, x in m if x and not vertreten_fuer(x, d)]
        faktor = float(an["abwanderung_pct"].get(d) or 0) / 100
        liq, liq_grund = None, ""
        if "INH-A11" in ohne:                                 # ohne Rechnungen kein Zahlungseingang
            if DAUER_TAGE[d] is None:
                liq_grund = "Rechnungsstellung dauerhaft ohne Vertretung"
            elif umsatz is None:
                liq_grund = "Umsatz fehlt"
            else:
                liq = umsatz / 365 * DAUER_TAGE[d]
                liq_grund = f"Zahlungseingang verzögert um {DAUER_TAGE[d]} Tage (Umsatz ÷ 365 × Tage)"
        elif "INH-A11" in unbekannt:
            liq_grund = "INH-A11 nicht erfasst"
        else:
            liq = 0.0
            liq_grund = ("Rechnungsstellung vertreten; Mahnwesen ohne Vertretung – Zahlungsdauer (DSO) steigt"
                         if "INH-A12" in ohne else "Rechnungsstellung und Mahnwesen vertreten")
        erg.append({"dauer": d, "ohne_vertretung": ohne,
                    "umsatz_risiko": None if gebunden is None else gebunden * faktor,       # Jahresumsatz, der abwandert
                    "umsatz_grund": "" if gebunden is not None else "Umsatz oder INH-13 fehlt",
                    "kosten_risiko": 0.0 if not ohne else (None if interim is None else interim * DAUER_MONATE[d]),
                    "kosten_grund": "keine Aufgabe ohne Vertretung" if not ohne else
                    ("" if interim is not None else "Interimskosten je Monat im Verbundprofil nicht hinterlegt"),
                    "liquiditaet": liq, "liquiditaet_grund": liq_grund})
    return {"jahr": jahr, "gebundener_umsatz": gebunden, "unbekannt": unbekannt, "dauern": erg,
            "abwanderung_pct": an["abwanderung_pct"]}


# ---------------------------------------------------------------- Fuehrungsebene 5.9

def fuehrung(a):
    return a.setdefault("fuehrung", {"rollen": [], "bedarf": []})


def _note(x):
    if x in (None, "") or (isinstance(x, float) and x != x):
        return None
    z = W.parse_zahl(x)
    if z is None or not 0 <= z <= 5:
        raise OrgFehler(f"Note „{x}“: 0–5.")
    return int(round(z))


def rolle_normalisieren(r):
    if not str(r.get("kennung") or "").strip():
        raise OrgFehler("Jede Rolle braucht eine Kennung (z. B. MA-07, kein Name nötig).")
    rolle = r.get("rolle") if r.get("rolle") in ROLLEN else "Sonstige"
    ids = {f["id"] for f in aufgaben_fragen()}
    aufg = r.get("aufgaben") or []
    if isinstance(aufg, str):
        aufg = [x.strip() for x in aufg.replace(";", ",").split(",") if x.strip()]
    falsch = [x for x in aufg if x not in ids]
    if falsch:
        raise OrgFehler(f"Unbekannte Aufgabe(n): {', '.join(falsch)}.")
    doku = r.get("doku")
    return {"id": r.get("id") or "", "kennung": str(r["kennung"]).strip(), "rolle": rolle,
            **{n: _note(r.get(n)) for n in NOTEN},
            "doku": None if doku in (None, "") or (isinstance(doku, float) and doku != doku) else bool(doku),
            "bindung": str(r.get("bindung") or "").strip(),
            "abwanderung": r.get("abwanderung") if r.get("abwanderung") in RISIKO else "unbekannt",
            "aufgaben": sorted(set(aufg))}


def abdeckung(a):
    """Anteil der Inhaberaufgaben, die einer Rolle mit Vertretungsnote >= 3 zugeordnet sind."""
    inh = [f["id"] for f, x, _ in matrix(a) if x and inhaberaufgabe(x)]
    if not inh:
        return {"wert": None, "abgedeckt": [], "offen": [], "grund": "keine Inhaberaufgaben strukturiert erfasst"}
    faehig = {fid for r in fuehrung(a)["rollen"] if (r["vertretung"] or 0) >= 3 for fid in r["aufgaben"]}
    ab = [f for f in inh if f in faehig]
    return {"wert": len(ab) / len(inh), "abgedeckt": ab, "offen": [f for f in inh if f not in faehig], "grund": ""}


def bedarf_normalisieren(b):
    if b.get("art") not in BEDARF_ART:
        raise OrgFehler("Art des Führungsbedarfs: " + ", ".join(f"{k} {v}" for k, v in BEDARF_ART.items()) + ".")
    fte = W.parse_zahl(b.get("fte"))
    gehalt = W.parse_zahl(b.get("gehalt"))
    if fte is None or fte <= 0 or fte > 10:
        raise OrgFehler("FTE zwischen 0 und 10.")
    if gehalt is None or gehalt <= 0:
        raise OrgFehler("Jahresgehalt (brutto) fehlt.")
    quelle = str(b.get("quelle") or "").strip()
    if not quelle:
        raise OrgFehler("Quelle der Gehaltsannahme ist Pflicht (z. B. Angebot Personalberatung, Tarif, eigene Daten).")
    ue = W.parse_zahl(b.get("ueberlappung_monate")) or 0
    if not 0 <= ue <= 24:
        raise OrgFehler("Überlappung 0–24 Monate.")
    return {"art": b["art"], "bezeichnung": str(b.get("bezeichnung") or BEDARF_ART[b["art"]]).strip(), "fte": fte,
            "gehalt": gehalt, "quelle": quelle, "ueberlappung_monate": ue}


def bedarf_kosten(b, profil=None):
    """Laufend = FTE × Gehalt × (1 + Lohnnebenkosten); einmalig = FTE × Gehalt × Recruiting + Überlappung × Monat."""
    an = annahmen(profil)
    laufend = b["fte"] * b["gehalt"] * (1 + an["lohnnebenkosten_pct"] / 100)
    einmalig = b["fte"] * b["gehalt"] * an["recruiting_pct"] / 100 + b["ueberlappung_monate"] * laufend / 12
    return {"laufend": laufend, "einmalig": einmalig}


def fuehrung_setzen(a, rollen, bedarf, *, nutzer, rolle=""):
    """Ersetzt Rollen und Fuehrungsbedarf. Setzt FUE-01 ... FUE-10 und FUE-11 als berechnete Antworten.
    Rueckgabe: Anzahl Aenderungen."""
    from handwerk import prozess as P
    rn = [rolle_normalisieren(r) for r in rollen]
    bn = [bedarf_normalisieren(b) for b in bedarf]
    fu = fuehrung(a)
    nr = max([int(r["id"][2:]) for r in fu["rollen"] if str(r.get("id", "")).startswith("R-")] + [0])
    alt_ids = {r["id"] for r in fu["rollen"]}
    for r in rn:
        if r["id"] not in alt_ids:
            nr += 1
            r["id"] = f"R-{nr:03d}"
    if rn == fu["rollen"] and bn == fu["bedarf"]:
        return 0
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="fuehrung", aktion="geändert",
                    alt={"rollen": len(fu["rollen"]), "bedarf": len(fu["bedarf"])},
                    neu={"rollen": [f"{r['id']} {r['rolle']}" for r in rn], "bedarf": [b["art"] for b in bn]})
    fu["rollen"], fu["bedarf"] = rn, bn
    n = 1 + _abgeleitet(a, nutzer, rolle)
    P._beruehrt(a, 4, nutzer, rolle, "Führungsebene")
    return n


def _abgeleitet(a, nutzer, rolle):
    """FUE-01 ... FUE-11 aus den Rollen. Nur berechnete Antworten werden geloescht, wenn keine Rollen mehr da sind."""
    from handwerk import prozess as P
    fu = fuehrung(a)
    rn = fu["rollen"]
    neu = {}
    if rn:
        neu["FUE-01"] = [{"Rolle": r["rolle"], "Kennung": r["kennung"]} for r in rn]
        for n, fid in NOTE_FRAGE.items():
            noten = [r[n] for r in rn if r[n] is not None]
            neu[fid] = max(noten) if noten else None
        dok = [r["doku"] for r in rn]
        neu["FUE-07"] = None if any(d is None for d in dok) else all(dok)
        neu["FUE-09"] = "; ".join(f"{r['kennung']}: {r['bindung']}" for r in rn if r["bindung"]) or None
        ris = [r["abwanderung"] for r in rn if r["abwanderung"] != "unbekannt"]
        neu["FUE-10"] = max(ris, key=RISIKO.index) if ris else None
    if fu["bedarf"]:
        neu["FUE-11"] = [{"Rolle": b["bezeichnung"], "FTE": f"{b['fte']:g}", "Vollkosten": f"{bedarf_kosten(b)['laufend']:.0f}",
                          "Quelle der Gehaltsannahme": b["quelle"]} for b in fu["bedarf"]]
    n = 0
    for fid in ["FUE-01", *NOTE_FRAGE.values(), "FUE-07", "FUE-09", "FUE-10", "FUE-11"]:
        alt = a["antworten"].get(fid)
        berechnet = bool(alt and alt.get("herkunft") == "berechnet" and alt.get("beleg") == BERECHNET_BELEG)
        w = neu.get(fid)
        if w is None or w == []:
            if berechnet:
                n += bool(P.antwort_loeschen(a, fid, nutzer=nutzer, rolle=rolle, begruendung="Führungsrollen geändert"))
            continue
        n += bool(P.antwort_setzen(a, fid, W.wert(w, herkunft="berechnet", beleg=BERECHNET_BELEG, von=nutzer),
                                   nutzer=nutzer, rolle=rolle))
    return n


def fuehrung_als_bereinigung(a, profil=None, *, nutzer, rolle=""):
    """Legt je Art (NOR-21/22/23) eine nachhaltige E4-Bereinigung mit den laufenden Vollkosten an.
    Wirft OrgFehler, wenn bereits uebernommen (Posten "Führungsbedarf …"). Rueckgabe: angelegte IDs."""
    from handwerk import normalisierung as N
    fu = fuehrung(a)
    if not fu["bedarf"]:
        raise OrgFehler("Kein Führungsbedarf erfasst.")
    vorhanden = {str(b.get("posten") or "").lower() for b in N.liste(a)}
    je_art = {}
    for b in fu["bedarf"]:
        je_art.setdefault(b["art"], []).append(b)
    ids = []
    for art, bs in sorted(je_art.items()):
        posten = f"Führungsbedarf {BEDARF_ART[art]}"
        if posten.lower() in vorhanden:
            raise OrgFehler(f"„{posten}“ ist bereits als Bereinigung übernommen – erst dort löschen.")
    for art, bs in sorted(je_art.items()):
        summe = sum(bedarf_kosten(b, profil)["laufend"] for b in bs)
        quellen = "; ".join(sorted({b["quelle"] for b in bs}))
        b = N.anlegen(a, {"art": art, "jahr": "nachhaltig", "betrag": -round(summe, 2), "stufe": "E4",
                          "wirkt_auf": "ergebnis", "posten": f"Führungsbedarf {BEDARF_ART[art]}", "herkunft": "annahme",
                          "beleg": quellen, "begruendung": "Vollkosten laut Führungsbedarf: " + ", ".join(
                              f"{x['bezeichnung']} {x['fte']:g} FTE" for x in bs)}, nutzer=nutzer, rolle=rolle)
        ids.append(b["id"])
    return ids


def einmalkosten_fuehrung(a, profil=None):
    """Summe der einmaligen Kosten (Recruiting, Ueberlappung) - fuer den Kapitalbedarf (Etappe 3b)."""
    return sum(bedarf_kosten(b, profil)["einmalig"] for b in fuehrung(a)["bedarf"])


def aufgaben_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {fid: {ausfuehrend, vertretung, vertretung_bis, dokumentiert, zeitanteil_inhaber, herkunft, beleg}}
    oder {fid: None} zum Leeren. Erst alles pruefen, dann speichern. Rueckgabe: Anzahl Aenderungen."""
    from handwerk import prozess as P
    ids = {f["id"] for f in aufgaben_fragen()}
    neu = {}
    for fid, z in zeilen.items():
        if fid not in ids:
            raise OrgFehler(f"{fid} ist keine Aufgabe der Matrix.")
        if z is None:
            neu[fid] = None
            continue
        try:
            x = aufgabe_normalisieren(z)
        except OrgFehler as e:
            raise OrgFehler(f"{fid}: {e}") from e
        herk = z.get("herkunft") or "aussage_inhaber"
        if herk not in W.HERKUNFT:
            raise OrgFehler(f"{fid}: unbekannte Herkunft.")
        neu[fid] = W.wert(x, herkunft=herk, beleg=z.get("beleg") or "", von=nutzer)
    n = 0
    for fid, wo in neu.items():
        alt = a["antworten"].get(fid)
        if wo is None:
            if alt and alt.get("status") == "erfasst":
                n += bool(P.antwort_loeschen(a, fid, nutzer=nutzer, rolle=rolle, begruendung="Aufgabenmatrix geleert"))
            continue
        if alt and alt.get("status") == "erfasst" and alt.get("wert") == wo["wert"] \
                and alt.get("herkunft") == wo["herkunft"] and (alt.get("beleg") or "") == wo["beleg"]:
            continue
        n += bool(P.antwort_setzen(a, fid, wo, nutzer=nutzer, rolle=rolle))
    return n
