"""Red Flags mit Klassen 1-5 und Status Verdacht / bestaetigt / ausgeraeumt (Etappe 3c, docs/handwerk/06_scoring.md
6.5). Die Regeln R-01 ... R-23 sind deterministische Ausloeser und erzeugen nur VORSCHLAEGE; erst die Uebernahme
durch den Pruefer (Klasse, Status, Begruendung) legt einen Eintrag im Register an. Ein Verdacht wird nie als
Tatsache dargestellt. Klasse 2 braucht eine Massnahme und gilt erst mit Nachweis als erledigt.

R-02, R-03, R-04 und R-13 beruhen (auch) auf dem Status der Pruefpunkte Recht/Steuern (handwerk/pruefpunkte.py,
Etappe 4a); solange diese nicht klassifiziert sind, gelten sie als "nicht pruefbar". Red Flags lassen sich jederzeit
manuell erfassen.
"""
from handwerk import audit
from handwerk import finanzen as F
from handwerk import werte as W

KLASSEN = {1: "Zwingendes Aufnahmehindernis", 2: "Vor Aufnahme zu klären", 3: "Durch Vertrag absicherbar",
           4: "Durch Investition behebbar", 5: "Nach Aufnahme optimierbar"}
STATUS = {"verdacht": "Verdacht, ungeprüft", "bestaetigt": "bestätigt", "ausgeraeumt": "ausgeräumt"}
REGELN = {
    "R-01": ("Zahlungsunfähigkeit/Überschuldung", 1), "R-02": ("Steuerschulden", 2), "R-03": ("SV-Rückstände", 1),
    "R-04": ("Fehlende Zulassung", 1), "R-05": ("Technische Betriebsleitung nicht gesichert", 2),
    "R-06": ("Eigentumsverhältnisse ungeklärt", 2), "R-07": ("Fehlende Finanzunterlagen", 2),
    "R-08": ("Widersprüchliche Zahlen", 2), "R-09": ("Hinweise auf Manipulation", 1),
    "R-10": ("Nicht offengelegte Verbindlichkeiten", 2), "R-11": ("Existenzbedrohender Rechtsstreit", 1),
    "R-12": ("Massive Gewährleistungsrisiken", 2), "R-13": ("Schwarzarbeit", 1), "R-14": ("Arbeitsschutzmängel", 2),
    "R-15": ("Extreme Inhaberabhängigkeit", 2), "R-16": ("Schlüsselmitarbeiter ungesichert", 3),
    "R-17": ("Verlustbringendes Großprojekt", 2), "R-18": ("Extreme Kundenabhängigkeit", 3),
    "R-19": ("Massiver Investitionsstau", 4), "R-20": ("Fehlende Liquidität", 2),
    "R-21": ("Unvereinbare Vorstellungen", 1), "R-22": ("Liquidationswert > Ertragswert", 3),
    "R-23": ("Kaufpreis über Grenzpreis", 3),
}
NUR_VERDACHT = ("R-09", "R-13")             # nur durch Fachmann zu bestaetigen
SCHWELLE_R10 = 5.0                          # % Abweichung Darlehensliste vs. Bankverbindlichkeiten


class RedFlagFehler(ValueError):
    pass


def register(a):
    return a.setdefault("redflags", [])


# ---------------------------------------------------------------- Ausloeser

def ausloeser(a, noten, profil=None):
    """{"treffer": [{regel, titel, text, klasse, status}], "ok": [regel], "nicht_pruefbar": [(regel, grund)]}.
    noten: effektive Kriteriennoten {kid: note|None}."""
    from handwerk import kennzahlen as KZ
    from handwerk import organisation as O
    from handwerk import pruefpunkte as PP
    from handwerk import regeln as RG
    treffer, ok, offen = [], [], []

    def t(regel, text, klasse=None, status="bestaetigt"):
        treffer.append({"regel": regel, "titel": REGELN[regel][0], "text": text,
                        "klasse": klasse or REGELN[regel][1], "status": "verdacht" if regel in NUR_VERDACHT else status})

    def note_regel(regel, kid, bedingung, text, klasse=None):
        n = noten.get(kid)
        if n is None:
            offen.append((regel, f"{kid} ist nicht bewertet"))
        elif bedingung(n):
            t(regel, f"{kid} = {n}: {text}", klasse)
        else:
            ok.append(regel)

    def pp_regel(regel, pids, was):
        k, alle = PP.kritisch(a, *pids)
        if k:
            t(regel, f"{was}: Prüfpunkt {', '.join(k)} kritisch.")
        elif alle:
            ok.append(regel)
        else:
            offen.append((regel, f"Prüfpunkte {', '.join(pids)} nicht (alle) klassifiziert (Bereich Recht & Steuern)"))

    js = F.jahre(a)
    j = js[-1] if js else None
    fz = F.finanzierung(a, KZ.stichtag(a))
    # R-01
    ek = F.roh(a, j, "eigenkapital") if j else None
    gd = (fz["gesellschafterdarlehen"] or {}).get("mit_rangruecktritt") or 0.0
    bw = F.bwa_auswertung(a)
    linie = (fz["kontokorrent"] or {}).get("linie")
    if ek is None and not bw["tief"]:
        offen.append(("R-01", "Eigenkapital (Abschluss) und Kontostände (BWA) fehlen"))
    elif ek is not None and ek + gd < 0:
        t("R-01", f"Eigenkapital {j} bilanziell negativ, auch mit Rangrücktritt ({_e(ek + gd)}).")
    elif bw["tief"] and bw["tief"][1] < 0 and linie is not None and -bw["tief"][1] >= linie:
        t("R-01", f"Tiefster Kontostand {bw['tief'][0]} {_e(bw['tief'][1])} schöpft die Kontokorrentlinie "
                  f"({_e(linie)}) aus.")
    else:
        ok.append("R-01")
    pp_regel("R-02", ("ST-01",), "Steuerrückstände")
    # R-03: LIQ-08 = 0 oder Pruefpunkte SOKA (RE-09) / Berufsgenossenschaft (RE-10) kritisch
    k03, alle03 = PP.kritisch(a, "RE-09", "RE-10")
    n08 = noten.get("LIQ-08")
    if k03 or n08 == 0:
        t("R-03", "; ".join((["LIQ-08 = 0: Steuer- und SV-Rückstände kritisch"] if n08 == 0 else [])
                            + [f"Prüfpunkt {p} kritisch" for p in k03]) + ".")
    elif n08 is not None or alle03:
        ok.append("R-03")
    else:
        offen.append(("R-03", "LIQ-08 nicht bewertet und Prüfpunkte RE-09/RE-10 nicht klassifiziert"))
    pp_regel("R-04", ("RE-03", "RE-06"), "Eintragung/Zulassung")
    note_regel("R-05", "INH-03", lambda n: n == 0, "fachliche Betriebsleitung nicht unabhängig vom Inhaber gesichert.")
    # R-06
    st17 = a["antworten"].get("STA-17")
    zeilen = st17.get("wert") if st17 and st17.get("status") == "erfasst" and isinstance(st17.get("wert"), list) else None
    if not zeilen:
        offen.append(("R-06", "Beteiligungsverhältnisse STA-17 fehlen"))
    else:
        anteile = [W.parse_zahl(F._spalte(z, "Anteil")) for z in zeilen]
        if None in anteile:
            t("R-06", "STA-17: nicht jeder Gesellschafter hat einen Anteil in %.")
        elif abs(sum(anteile) - 100) > 0.01:
            t("R-06", f"STA-17: Anteile ergeben {sum(anteile):g} % statt 100 %.")
        else:
            ok.append("R-06")
    # R-07
    r07 = r07_gruende(a)
    if r07:
        t("R-07", "; ".join(r07) + ".")
    else:
        ok.append("R-07")
    # R-08 / R-09 aus den Widerspruchsregeln
    w = RG.pruefen(a)
    w1011 = [x for x in w["treffer"] if x["regel"] in ("W-10", "W-11")]
    if w1011:
        t("R-08", " ".join(f"{x['regel']}: {x['text']}" for x in w1011))
    else:
        ok.append("R-08")
    w12 = [x for x in w["treffer"] if x["regel"] == "W-12"]
    if w12:
        t("R-09", "W-12: " + " ".join(x["text"] for x in w12) + " – Verdacht, ungeprüft; nur durch Fachmann bestätigen.")
    else:
        ok.append("R-09")
    # R-10
    bank = F.roh(a, j, "bankverbindlichkeiten") if j else None
    d = fz["darlehen"]
    if bank is None or not d:
        offen.append(("R-10", "Bankverbindlichkeiten (Abschluss) oder Darlehensliste FIN-05 fehlen"))
    elif bank and abs(d["restschuld"] - bank) / bank * 100 > SCHWELLE_R10:
        t("R-10", f"Darlehensliste FIN-05 Restschuld {_e(d['restschuld'])} ≠ Bankverbindlichkeiten {j} {_e(bank)} "
                  f"(> {SCHWELLE_R10:g} %; Kontokorrent zum Stichtag prüfen).")
    else:
        ok.append("R-10")
    note_regel("R-11", "REC-03", lambda n: n == 0, "Rechtsstreit mit existenzbedrohendem Streitwert.")
    note_regel("R-12", "REC-02", lambda n: n <= 1, "Gewährleistungsrisiko hoch im Verhältnis zum Ergebnis.")
    pp_regel("R-13", ("RE-12", "ST-04"), "Hinweis auf Schwarzarbeit/Scheinselbstständigkeit")
    note_regel("R-14", "REC-05", lambda n: n == 0, "Arbeitsschutz kritisch.")
    # R-15
    ix = O.index(a, profil)["wert"]
    h10 = W.zahl(a["antworten"].get("INH-10"))
    if ix is None or h10 is None:
        offen.append(("R-15", "Inhaberabhängigkeitsindex oder Übergabedauer INH-10 fehlt"))
    elif ix > 80 and h10 < 6:
        t("R-15", f"Index {ix:.0f} > 80 und Übergabephase {h10:g} < 6 Monate.")
    else:
        ok.append("R-15")
    note_regel("R-16", "MIT-05", lambda n: n <= 1, "Schlüsselpersonen ungesichert.")
    note_regel("R-17", "AUF-03", lambda n: n == 0, "erwartete Projektverluste > 50 % des Ergebnisses E3.")
    # R-18: Klasse 2, wenn der groesste Kunde ohne Vertrag ist
    from handwerk import geschaeft as G
    n18 = noten.get("KUN-01")
    if n18 is None:
        offen.append(("R-18", "KUN-01 ist nicht bewertet"))
    elif n18 == 0:
        ohne = G.kunden(a).get("top1_vertrag") is False
        t("R-18", "größter Kunde > 35 % des Umsatzes" + (" und ohne Vertrag." if ohne else "."), 2 if ohne else 3)
    else:
        ok.append("R-18")
    note_regel("R-19", "ANL-01", lambda n: n == 0, "Investitionsstau 36 Monate > 2 × EBITDA (E3).")
    note_regel("R-20", "LIQ-07", lambda n: n == 0, "Liquiditätstiefpunkt negativ.")
    note_regel("R-21", "KUL-04", lambda n: n == 0, "Erwartungen des Inhabers mit dem Verbund nicht vereinbar.")
    bs = a.get("bewertung_status") or {}
    if "liquidation_ueber_fortfuehrung" not in bs:
        offen.append(("R-22", "Bewertungsteil noch nicht berechnet"))
    elif bs["liquidation_ueber_fortfuehrung"]:
        t("R-22", "Liquidationswert liegt über einem Fortführungswert (Bewertungsteil 🔒).")
    else:
        ok.append("R-22")
    note_regel("R-23", "PRE-01", lambda n: n <= 1, "Kaufpreisvorstellung deutlich über dem Grenzpreis.")
    return {"treffer": treffer, "ok": ok, "nicht_pruefbar": offen}


def _e(x):
    return f"{x:,.0f} €".replace(",", ".")


def r07_gruende(a):
    """R-07: < 3 Jahresabschluesse oder keine BWA aus den letzten 12 Monaten vor dem Stichtag."""
    from handwerk import kennzahlen as KZ
    g = []
    n = len([j for j in F.jahre(a) if F.roh(a, j, "umsatz") is not None])
    if n < 3:
        g.append(f"nur {n} Jahresabschluss/-abschlüsse mit Umsatz (mind. 3)")
    st = KZ.stichtag(a)
    grenze = f"{st.year - 1:04d}-{st.month:02d}"
    if not any(m > grenze for m in F.bwa_monate(a)):
        g.append(f"keine BWA aus den 12 Monaten vor dem Stichtag {st.strftime('%d.%m.%Y')}")
    return g


# ---------------------------------------------------------------- Register

def _naechste_id(a):
    n = max([int(x["id"].split("-")[1]) for x in register(a)] or [0]) + 1
    return f"RF-{n:03d}"


def _pruefen(klasse, status, massnahme, begruendung, regel):
    if klasse not in KLASSEN:
        raise RedFlagFehler("Klasse 1–5 wählen.")
    if status not in STATUS:
        raise RedFlagFehler("Status: Verdacht, bestätigt oder ausgeräumt.")
    if regel in NUR_VERDACHT and status == "bestaetigt" and "fachmann" not in begruendung.lower() \
            and "steuerberater" not in begruendung.lower() and "anwalt" not in begruendung.lower():
        raise RedFlagFehler(f"{regel} darf nur nach Prüfung durch einen Fachmann bestätigt werden – bitte in der "
                            "Begründung nennen (z. B. „Steuerberater X, Stellungnahme vom …“).")
    if not str(begruendung or "").strip():
        raise RedFlagFehler("Begründung ist Pflicht.")
    if klasse == 2 and status != "ausgeraeumt" and not str(massnahme or "").strip():
        raise RedFlagFehler("Klasse 2 braucht eine zwingende Maßnahme vor Aufnahme.")


def anlegen(a, *, regel=None, titel, text="", klasse, status, massnahme="", begruendung, nutzer, rolle=""):
    if regel is not None and regel not in REGELN:
        raise RedFlagFehler(f"Unbekannte Regel {regel}.")
    if regel and any(x["regel"] == regel for x in register(a)):
        raise RedFlagFehler(f"{regel} ist bereits im Register.")
    if not str(titel or "").strip():
        raise RedFlagFehler("Titel ist Pflicht.")
    _pruefen(klasse, status, massnahme, begruendung, regel)
    e = {"id": _naechste_id(a), "regel": regel, "titel": titel.strip(), "text": str(text or "").strip(),
         "klasse": klasse, "klasse_vorschlag": REGELN[regel][1] if regel else None, "status": status,
         "massnahme": str(massnahme or "").strip(), "erledigt": None, "begruendung": begruendung.strip(),
         "von": nutzer, "am": W.jetzt()}
    register(a).append(e)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"redflag/{e['id']}", aktion="angelegt",
                    neu={"regel": regel, "klasse": klasse, "status": status}, begruendung=e["begruendung"])
    return e


def _finde(a, rid):
    for x in register(a):
        if x["id"] == rid:
            return x
    raise RedFlagFehler(f"{rid} nicht gefunden.")


def aendern(a, rid, *, klasse, status, massnahme, begruendung, nutzer, rolle=""):
    e = _finde(a, rid)
    _pruefen(klasse, status, massnahme, begruendung, e["regel"])
    alt = {k: e[k] for k in ("klasse", "status", "massnahme")}
    neu = {"klasse": klasse, "status": status, "massnahme": str(massnahme or "").strip()}
    if alt == neu:
        return False
    e.update(neu, begruendung=begruendung.strip())
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"redflag/{rid}", aktion="geändert", alt=alt, neu=neu,
                    begruendung=e["begruendung"])
    return True


def erledigt_setzen(a, rid, *, nachweis, nutzer, rolle=""):
    """Massnahme mit Nachweis erledigt (Klasse 2 gibt damit die Sperre frei)."""
    e = _finde(a, rid)
    if not str(nachweis or "").strip():
        raise RedFlagFehler("Nachweis ist Pflicht (Dokument, Datum, wer).")
    if not e["massnahme"]:
        raise RedFlagFehler("Erst eine Maßnahme eintragen.")
    e["erledigt"] = {"nachweis": nachweis.strip(), "von": nutzer, "am": W.jetzt()}
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"redflag/{rid}", aktion="Maßnahme erledigt",
                    begruendung=e["erledigt"]["nachweis"])
    return True


def offen(e):
    """Wirkt noch: nicht ausgeraeumt und Massnahme nicht erledigt."""
    return e["status"] != "ausgeraeumt" and not e.get("erledigt")


# ---------------------------------------------------------------- Lage fuer Scoring und Freigabe

def unklassifiziert(a, noten, profil=None, aus=None):
    """Ausgeloeste Regeln ohne Eintrag im Register."""
    aus = aus or ausloeser(a, noten, profil)
    im = {x["regel"] for x in register(a) if x["regel"]}
    return [x for x in aus["treffer"] if x["regel"] not in im]


def lage(a, noten, profil=None):
    aus = ausloeser(a, noten, profil)
    reg = register(a)
    return {"ausloeser": aus, "unklassifiziert": unklassifiziert(a, noten, profil, aus),
            "k1_bestaetigt": [x["id"] for x in reg if x["klasse"] == 1 and x["status"] == "bestaetigt" and offen(x)],
            "k1_verdacht": [x["id"] for x in reg if x["klasse"] == 1 and x["status"] == "verdacht"]
            + [x["regel"] for x in unklassifiziert(a, noten, profil, aus) if x["klasse"] == 1 and x["status"] == "verdacht"],
            "k2_offen": [x["id"] for x in reg if x["klasse"] == 2 and offen(x)],
            "r07_offen": any(x["regel"] == "R-07" for x in aus["treffer"])}


def offene_kriterien(a, profil=None):
    """Freigabe Stufe 4 (07): alle ausgeloesten Red Flags sind klassifiziert (im Register)."""
    from handwerk import scoring as SC
    noten = {k: r["note"] for k, r in SC.kriterien(a, profil).items()}
    u = unklassifiziert(a, noten, profil)
    return [f"Red Flag {x['regel']} ({x['titel']}) ist ausgelöst, aber nicht klassifiziert (Bereich Risiken & "
            "Scoring)." for x in u]
