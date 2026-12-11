"""Demo-Akte mit ERFUNDENEN Daten (Kennzeichen demo=True). Dient zum Ausprobieren und fuer Tests.
Die Oberflaeche zeigt auf jeder Seite und in jedem Export "DEMO-DATEN - nicht real"."""
import datetime

from handwerk import akte as A
from handwerk import anlagen as AN
from handwerk import besichtigung as BS
from handwerk import dokumente as D
from handwerk import finanzen as F
from handwerk import normalisierung as N
from handwerk import organisation as O
from handwerk import personal as PE
from handwerk import pruefpunkte as PP
from handwerk import redflags as RF
from handwerk import risiken as RI
from handwerk import prozess as P
from handwerk import prozesse as PZ
from handwerk import strategie as SG
from handwerk import werte as W

NAME = "Muster Haustechnik GmbH (DEMO)"


def demo_akte(nutzer="demo"):
    a = A.neue_akte(NAME, "G02", aufnahmeform="mehrheit", nutzer=nutzer, rolle="bm", demo=True)
    P.kopf_setzen(a, "cluster_anteile", {"TGA": 100}, nutzer=nutzer)
    inhaber = "aussage_inhaber"
    doku = "dokument"
    angaben = {
        "STA-01": (NAME, doku), "STA-02": ("Geschäftsführender Gesellschafter", inhaber),
        "STA-03": ("Kontakt nur intern hinterlegt (Demo)", inhaber), "STA-04": ("GmbH", doku),
        "STA-05": ("HRB 00000 (Demo)", doku), "STA-06": (1994, doku), "STA-07": ("00000 Musterstadt", doku),
        "STA-09": ("Radius 40 km um Musterstadt", inhaber), "STA-10": ("G02", inhaber),
        "STA-13": ([{"Geschäftsmodell": "Sanierung", "Umsatzanteil %": "55"},
                    {"Geschäftsmodell": "Wartung", "Umsatzanteil %": "30"},
                    {"Geschäftsmodell": "Neubau", "Umsatzanteil %": "15"}], inhaber),
        "STA-14": (28, inhaber), "STA-15": ("2,5–5 Mio.", inhaber), "STA-16": (2, doku),
        "STA-17": ([{"Gesellschafter-Kennung": "G-1", "Anteil %": "70"},
                    {"Gesellschafter-Kennung": "G-2", "Anteil %": "30"}], doku),
        "STA-18": ("Keine Holding; Betriebsimmobilie im Privatvermögen von G-1", doku),
        "STA-19": ("Nachfolge", inhaber), "STA-20": ("Kein familieninterner Nachfolger", inhaber),
        "STA-21": ("Mehrheitsverkauf", inhaber), "STA-25": ("2027-07-01", inhaber),
        "STA-26": ("Übergangsphase 1–3 Jahre", inhaber), "STA-27": ("Mehrheit", "einschaetzung_pruefer"),
        "STA-29": (False, "einschaetzung_pruefer"),
        "VQ-02": (18, "einschaetzung_pruefer"),
        "VQ-04": (4, "einschaetzung_pruefer"), "VQ-05": (3, "einschaetzung_pruefer"),
        "VQ-06": (4, "einschaetzung_pruefer"), "VQ-08": (True, inhaber),
        "VQ-09": ([{"Jahr": "2023", "Umsatz €": "3.650.000", "EBITDA €": "390.000", "EBIT €": "250.000",
                    "Eigenkapitalquote %": "31", "Nettofinanzverschuldung €": "420.000"},
                   {"Jahr": "2024", "Umsatz €": "3.900.000", "EBITDA €": "430.000", "EBIT €": "285.000",
                    "Eigenkapitalquote %": "33", "Nettofinanzverschuldung €": "380.000"}], doku),
    }
    for fid, (w, h) in angaben.items():
        begr = "Prüfereinschätzung nach Erstgespräch (Demo)" if h == "einschaetzung_pruefer" else ""
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, begruendung=begr, von=nutzer), nutzer=nutzer, rolle="bm")
    P.antwort_setzen(a, "STA-23", W.wert(status="unbekannt", herkunft=inhaber,
                                         begruendung="Inhaber nennt noch keinen Preis (Demo)"), nutzer=nutzer)
    frist = (datetime.date.today() + datetime.timedelta(days=21)).isoformat()
    D.anfordern(a, ["D-F01", "D-F02", "D-P01", "D-R04"], frist, nutzer=nutzer, rolle="bm")
    P.dokument_setzen(a, "D-F01", status="Eingegangen", nutzer=nutzer, rolle="bm")
    P.rueckfrage_anlegen(a, "Bitte die Wartungsverträge mit Laufzeiten als Liste nachreichen.", an="inhaber",
                         frage_id="KUN-05", nutzer=nutzer, rolle="bm")
    _demo_finanzen(a, nutzer)
    _demo_pruefung(a, nutzer)
    _demo_organisation(a, nutzer)
    _demo_personal_recht(a, nutzer)
    _demo_strategie(a, nutzer)
    _demo_prozesse(a, nutzer)
    _demo_risiken(a, nutzer)
    _demo_beteiligung(a, nutzer)
    _demo_monitoring(a, nutzer)
    return a


# Aufgabenmatrix (erfunden): 11 Aufgaben nur beim Inhaber, Rechnungsstellung mit Vertretung bis 1 Monat.
_AUFGABEN = {
    "INH-A01": ("Inhaber", "", "", "nein"), "INH-A02": ("Inhaber und Team", "MA-07", "dauerhaft", "teilweise"),
    "INH-A03": ("Inhaber", "", "", "nein"), "INH-A04": ("Inhaber", "MA-07", "3 Monate", "teilweise"),
    "INH-A05": ("Team", "", "", "ja"), "INH-A06": ("Inhaber und Team", "MA-07", "dauerhaft", "teilweise"),
    "INH-A07": ("Inhaber", "", "", "nein"), "INH-A08": ("Team", "", "", "ja"),
    "INH-A09": ("Inhaber", "", "", "nein"), "INH-A10": ("Inhaber", "", "", "teilweise"),
    "INH-A11": ("Inhaber", "MA-12", "1 Monat", "ja"), "INH-A12": ("Inhaber", "", "", "teilweise"),
    "INH-A13": ("Inhaber", "", "", "nein"), "INH-A14": ("Inhaber", "MA-07", "dauerhaft", "ja"),
    "INH-A15": ("Inhaber", "", "", "nein"), "INH-A16": ("Inhaber", "", "", "nein"),
    "INH-A17": ("Inhaber", "", "", "nein"),
}


def _demo_organisation(a, nutzer):
    """Inhaber, Fuehrung, Kunden, Auftraege, Projekte, Gewaehrleistung (erfunden). Das Interview hat begonnen,
    daher greifen einzelne Rueckfrage-Regeln W-01 ... W-08."""
    O.aufgaben_setzen(a, {fid: {"ausfuehrend": x[0], "vertretung": x[1], "vertretung_bis": x[2], "dokumentiert": x[3],
                                "herkunft": "aussage_inhaber"} for fid, x in _AUFGABEN.items()}, nutzer=nutzer, rolle="bm")
    O.fuehrung_setzen(a, [
        dict(kennung="MA-07", rolle="Meister", verantwortung=3, entscheidung=2, vertretung=3, fachlich=4, fuehrung=3,
             nachfolge=2, doku=False, bindung="unbefristet, keine Bindungsprämie", abwanderung="mittel",
             aufgaben=["INH-A02", "INH-A04", "INH-A06", "INH-A14"]),
        dict(kennung="MA-12", rolle="Sonstige", verantwortung=2, entscheidung=1, vertretung=2, fachlich=3, fuehrung=1,
             nachfolge=1, doku=True, bindung="Teilzeit Büro", abwanderung="gering", aufgaben=["INH-A11"]),
    ], [dict(art="NOR-21", bezeichnung="Geschäftsführung", fte=1, gehalt=95_000,
             quelle="Angebot Personalberatung (Demo-Annahme)", ueberlappung_monate=3)], nutzer=nutzer, rolle="bm")
    inhaber, doku = "aussage_inhaber", "dokument"
    angaben = {
        "INH-01": (58, inhaber), "INH-02": (60, inhaber), "INH-13": (8, inhaber), "INH-14": (False, inhaber),
        "INH-15": ("Prokura Büroleitung (MA-12) für Bank A", doku), "INH-10": (18, inhaber),
        "INH-12": ([{"MA-Kennung": "MA-07", "Qualifikation": "Meister SHK", "Bereitschaft": "offen"}], inhaber),
        "KUN-04": ([{"Kennung": f"K-{i:02d}", "Segment": seg, "Umsatz €/Jahr": str(u), "Inhabergebunden": g}
                    for i, (seg, u, g) in enumerate([("Hausverwaltung", 420_000, "ja"), ("gewerblich", 310_000, "ja"),
                                                    ("öffentlich", 260_000, "nein"), ("Hausverwaltung", 190_000, "ja"),
                                                    ("privat", 90_000, "nein")], 1)], doku),
        "AUF-01": ([{"Auftrag": "A-1", "Verbindlichkeit": "verbindlich", "Volumen €": "640.000"},
                    {"Auftrag": "A-2", "Verbindlichkeit": "verbindlich", "Volumen €": "380.000"},
                    {"Auftrag": "A-3", "Verbindlichkeit": "Rahmen ohne Abruf", "Volumen €": "250.000"},
                    {"Auftrag": "A-4", "Verbindlichkeit": "offenes Angebot", "Volumen €": "520.000"}], doku),
        "PRJ-01": ([{"Projekt": "P-23", "Auftragswert €": "480.000", "Fertigstellungsgrad %": "60"},
                    {"Projekt": "P-31", "Auftragswert €": "210.000", "Fertigstellungsgrad %": "85"}], doku),
        "PRJ-03": ([{"Projekt": "P-23", "bisherige Kosten €": "270.000", "erwartete Restkosten €": "160.000"},
                    {"Projekt": "P-31", "bisherige Kosten €": "205.000", "erwartete Restkosten €": "30.000"}], doku),
        "PRJ-04": ([{"Projekt": "P-31", "Nachtrag genehmigt €": "10.000", "Nachtrag offen €": "18.000"}], doku),
        "GEW-02": ([{"Projekt": "P-11", "Beschreibung": "Undichtigkeit Heizkreis", "min €": "2000",
                     "wahrscheinlich €": "5000", "max €": "12000"},
                    {"Projekt": "P-17", "Beschreibung": "Hydraulischer Abgleich fehlt", "min €": "1000",
                     "wahrscheinlich €": "3000", "max €": "6000"}], doku),
        "INT-24": (12, inhaber), "INT-25": ("MA-07 könnte die Technik übernehmen", inhaber),
    }
    for fid, (w, h) in angaben.items():
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, von=nutzer), nutzer=nutzer, rolle="bm")


# Erfundene Abschluss- und Betriebsdaten (Demo). 2023 weicht bewusst von der BWA ab (zeigt Regel W-10),
# Februar 2024 hat einen negativen Kontostand (zeigt "profitabel, aber illiquide").
_ABSCHLUSS = {
    2022: dict(umsatz=3_420_000, bestandsveraenderung=15_000, materialaufwand=1_150_000, fremdleistungen=310_000,
               personalaufwand=1_330_000, kfz_aufwand=120_000, abschreibungen=135_000, ebit=225_000, zinsaufwand=28_000,
               steuern=60_000, jahresueberschuss=137_000, bilanzsumme=1_900_000, eigenkapital=560_000,
               vorraete=260_000, forderungen_lul=520_000, liquide_mittel=180_000, verbindlichkeiten_lul=210_000,
               erhaltene_anzahlungen=90_000, verbindlichkeiten_kurzfristig=520_000, bankverbindlichkeiten=520_000,
               operativer_cashflow=260_000, investitionen=150_000),
    2023: dict(umsatz=3_650_000, bestandsveraenderung=-20_000, materialaufwand=1_240_000, fremdleistungen=330_000,
               personalaufwand=1_390_000, kfz_aufwand=128_000, abschreibungen=140_000, ebit=250_000, zinsaufwand=26_000,
               steuern=68_000, jahresueberschuss=156_000, bilanzsumme=2_010_000, eigenkapital=630_000,
               vorraete=275_000, forderungen_lul=560_000, liquide_mittel=150_000, verbindlichkeiten_lul=230_000,
               erhaltene_anzahlungen=110_000, verbindlichkeiten_kurzfristig=560_000, bankverbindlichkeiten=480_000,
               operativer_cashflow=240_000, investitionen=170_000),
    2024: dict(umsatz=3_900_000, bestandsveraenderung=25_000, materialaufwand=1_320_000, fremdleistungen=350_000,
               personalaufwand=1_450_000, kfz_aufwand=134_000, abschreibungen=145_000, ebit=285_000, zinsaufwand=24_000,
               steuern=78_000, jahresueberschuss=183_000, bilanzsumme=2_120_000, eigenkapital=700_000,
               vorraete=290_000, forderungen_lul=610_000, liquide_mittel=120_000, verbindlichkeiten_lul=250_000,
               erhaltene_anzahlungen=120_000, verbindlichkeiten_kurzfristig=600_000, bankverbindlichkeiten=430_000,
               operativer_cashflow=255_000, investitionen=160_000,
               koepfe=28, produktive_fte=21, anwesenheitsstunden_produktiv=33_600, verrechenbare_stunden=26_900,
               abgerechnete_stunden=24_800, lohnerloese=1_540_000, lohneinzelkosten=1_050_000, angebote_anzahl=610,
               auftraege_anzahl=340, angebote_wert=6_100_000, auftraege_wert=3_700_000,
               auftragsbestand_gewichtet=1_350_000, wiederkehrender_umsatz=820_000, wartungsvertraege_bestand=410,
               wartungsvertraege_kuendigungen=18, fahrzeuge_anzahl=16, azubis=3, abgaenge=2,
               belegschaft_durchschnitt=27.5),
}
_SAISON = (0.75, 0.80, 0.95, 1.05, 1.10, 1.10, 1.05, 0.95, 1.05, 1.10, 1.05, 1.05)
_BWA_FAKTOR = {2022: 1.0, 2023: 0.93, 2024: 1.01}


def _demo_finanzen(a, nutzer):
    for jahr, werte in _ABSCHLUSS.items():
        for feld, x in werte.items():
            F.jahr_wert_setzen(a, jahr, feld, W.wert(float(x), herkunft="dokument", sicherheit="hoch",
                                                     beleg=f"Jahresabschluss {jahr} (Demo)", von=nutzer),
                               nutzer=nutzer, rolle="finanz")
    summe = sum(_SAISON)
    konto = 160_000.0
    for jahr, fak in _BWA_FAKTOR.items():
        u_jahr = _ABSCHLUSS[jahr]["umsatz"] * fak
        for m, s in enumerate(_SAISON, 1):
            u = round(u_jahr * s / summe, 2)
            konto += (s - 1.0) * 180_000 + 2_000
            k = -25_000.0 if (jahr, m) == (2024, 2) else round(konto, 2)
            F.bwa_setzen(a, f"{jahr}-{m:02d}", {"umsatz": u, "materialaufwand": round(u * 0.34, 2),
                                                 "personalaufwand": round(_ABSCHLUSS[jahr]["personalaufwand"] / 12, 2),
                                                 "kontostand": k, "ust_umsatz": u},
                         herkunft="dokument", beleg=f"BWA {jahr} (Demo)", nutzer=nutzer, rolle="finanz")
    doku = "dokument"
    listen = {
        "FIN-05": [{"Gläubigerart": "Hausbank", "Restschuld €": "300.000", "Zins %": "3,8", "Tilgung €/Jahr": "60.000",
                    "Laufzeit bis": "2029-06", "Sicherheiten": "Grundschuld (Demo)", "Change of Control": "ja"},
                   {"Gläubigerart": "Förderbank", "Restschuld €": "130.000", "Zins %": "1,9",
                    "Tilgung €/Jahr": "26.000", "Laufzeit bis": "2026-09", "Sicherheiten": "Haftungsfreistellung",
                    "Change of Control": "nein"}],
        "FIN-06": [{"Gegenstand": "Transporter (4 Stück)", "Rate €/Monat": "2.400", "Laufzeit bis": "2027-03",
                    "Restwert €": "36.000"},
                   {"Gegenstand": "Kehrmaschine", "Rate €/Monat": "350", "Laufzeit bis": "2026-01", "Restwert €": "2.000"}],
        "FIN-07": [{"Bank": "Hausbank", "Linie €": "250.000", "Ø Ausnutzung €": "60.000", "Max. Ausnutzung €": "190.000",
                    "Kündbarkeit": "jederzeit"}],
        "FIN-08": [{"Gesellschafter-Kennung": "G-1", "Höhe €": "80.000", "Rangrücktritt": "ja", "Zins %": "0"}],
        "PER-01": [{"Kennung": f"MA-{i:02d}", "Funktion": f, "Qualifikation": q, "Vollzeitanteil": "1",
                    "produktiv": "ja" if p else "nein", "Eintrittsjahr": str(2000 + i % 23), "Altersband": b,
                    "Arbeitgeberkosten": str(k)}
                   for i, (f, q, p, b, k) in enumerate(
                       [("Meister", "Meister", True, "45–54", 78_000)] * 3 + [("Monteur", "Geselle", True, "35–44", 54_000)] * 16
                       + [("Helfer", "Helfer", True, "25–34", 38_000)] * 2 + [("Azubi", "Azubi", True, "<25", 18_000)] * 3
                       + [("Büro", "kaufmännisch", False, "45–54", 52_000)] * 3 + [("Kundendienst", "Techniker", True, "55–59", 64_000)], 1)],
        "ANL-03": [{"Typ": "Transporter", "Baujahr": str(2016 + i % 8), "km": str(40_000 + 9_000 * i), "Antrieb": "Diesel",
                    "Eigentum/Leasing": "Leasing" if i < 4 else "Eigentum", "TÜV/UVV": "gültig"} for i in range(16)],
    }
    for fid, w in listen.items():
        P.antwort_setzen(a, fid, W.wert(w, herkunft=doku, beleg="Unterlagen Demo", von=nutzer), nutzer=nutzer, rolle="finanz")
    P.antwort_setzen(a, "FIN-20", W.wert(True, herkunft="aussage_inhaber", von=nutzer), nutzer=nutzer, rolle="finanz")
    P.antwort_setzen(a, "WC-04", W.wert(85_000.0, herkunft="aussage_inhaber", von=nutzer), nutzer=nutzer, rolle="finanz")



def _demo_pruefung(a, nutzer):
    """Bereinigungen, Anlagen und Besichtigung (erfunden). Die Besichtigung ist bewusst nicht abgeschlossen."""
    for b in [
        dict(art="NOR-06", jahr="nachhaltig", betrag=12_000, stufe="E2", wirkt_auf="ergebnis", herkunft="dokument",
             beleg="Kontenblatt 4900 (Demo)", begruendung="Private Reisekosten über den Betrieb gebucht (Demo)"),
        dict(art="NOR-12", jahr=2023, betrag=40_000, stufe="E2", wirkt_auf="ergebnis", herkunft="dokument",
             beleg="Nachkalkulation Projekt P-17 (Demo)", begruendung="Einmaliger Verlust Großprojekt (Demo)"),
        dict(art="NOR-01", jahr="nachhaltig", betrag=-95_000, stufe="E3", wirkt_auf="ergebnis", herkunft="annahme",
             begruendung="Kalkulatorischer Unternehmerlohn, Inhaber ohne marktgerechtes Gehalt (Demo-Annahme)"),
        dict(art="NOR-27", jahr="nachhaltig", betrag=170_000, stufe="E3", wirkt_auf="ergebnis",
             herkunft="einschaetzung_pruefer", begruendung="Fuhrpark und Werkzeuge: Ø Ersatzbedarf (Demo)"),
        dict(art="NOR-21", jahr="nachhaltig", betrag=-125_000, stufe="E4", wirkt_auf="ergebnis", herkunft="annahme",
             begruendung="Neue Geschäftsführung, Vollkosten (Demo-Annahme)"),
        dict(art="NOR-15", jahr="nachhaltig", betrag=-60_000, stufe="E3", wirkt_auf="kapitalbedarf",
             herkunft="beobachtung_pruefer", posten="Investitionsstau Fuhrpark",
             begruendung="Zwei Transporter überfällig (Demo)"),
    ]:
        N.anlegen(a, b, nutzer=nutzer, rolle="finanz")
    AN.fahrzeuge_uebernehmen(a, nutzer=nutzer, rolle="technik")
    zeilen = [dict(x) for x in AN.liste(a)]
    for i, x in enumerate(zeilen):
        x.update(wiederbeschaffungswert=42_000, zustand=2 if i < 2 else 3, restnutzung_jahre=max(0, (x["baujahr"] or 2020) - 2018))
    zeilen += [
        dict(kategorie="Maschine", bezeichnung="Rohrbiegemaschine", baujahr=2009, wiederbeschaffungswert=18_000,
             zustand=2, restnutzung_jahre=1, reparaturbedarf=2_500, eigentum="eigen", notwendig=True,
             herkunft="beobachtung_pruefer"),
        dict(kategorie="Messgerät", bezeichnung="Abgasmessgerät", baujahr=2021, wiederbeschaffungswert=6_500, zustand=4,
             restnutzung_jahre=5, eigentum="eigen", notwendig=True, herkunft="dokument", beleg="Prüfprotokoll (Demo)"),
        dict(kategorie="IT", bezeichnung="Mobile Zeiterfassung (geplant)", wiederbeschaffungswert=25_000,
             notwendig=False, eigentum="eigen", herkunft="aussage_inhaber"),
        dict(kategorie="Hebebühne", bezeichnung="Scherenarbeitsbühne", baujahr=2012, eigentum="miete", notwendig=True,
             herkunft="beobachtung_pruefer"),
    ]
    AN.setzen(a, zeilen, nutzer=nutzer, rolle="technik")
    BS.beobachtung_anlegen(a, dict(ort="Betrieb", bereich="Lager", art="dokumentierter_mangel", prioritaet="mittel",
                                   text="Regale ohne Standsicherheitsprüfung", beleg="Prüfbuch fehlt (Demo)",
                                   kosten_schaetzung=3_500), nutzer=nutzer, rolle="technik")
    BS.beobachtung_anlegen(a, dict(ort="Betrieb", bereich="Werkstatt", art="subjektiver_eindruck", prioritaet="gering",
                                   text="Werkstatt wirkt beengt, Abläufe kreuzen sich"), nutzer=nutzer, rolle="technik")
    BS.beobachtung_anlegen(a, dict(ort="Betrieb", bereich="Fahrzeuge", art="positiv", prioritaet="gering",
                                   text="Fahrzeuge einheitlich bestückt, Bestandslisten im Fahrzeug"),
                           nutzer=nutzer, rolle="technik")
    nr = BS.baustelle_anlegen(a, nutzer=nutzer, rolle="technik")
    BS.baustelle_antwort_setzen(a, nr, "BAU-01", W.wert("P-23, Heizungstausch MFH, Bauabschnitt 2 (Demo)",
                                                        herkunft="beobachtung_pruefer"), nutzer=nutzer, rolle="technik")
    BS.baustelle_antwort_setzen(a, nr, "BAU-02", W.wert(4, herkunft="beobachtung_pruefer"), nutzer=nutzer, rolle="technik")


def _demo_personal_recht(a, nutzer):
    """Personal, Kultur und einige Pruefpunkte (erfunden). Bewusst unvollstaendig: nicht alle Pruefpunkte sind
    erfasst, nur einer ist fachlich freigegeben (durch eine zweite Demo-Person)."""
    doku = "dokument"
    for fid, w, h in [
        ("PER-04", 5.8, doku),
        ("PER-05", [{"Stunden": "1.450", "Tage": "160"}], doku),
        ("PER-11", [{"Kennung": "MA-07", "Grund": "Meister, Kundendienst-Leitung", "Ersetzbarkeit in Monaten": "9",
                     "Abwanderungsrisiko mit Begründung": "mittel – keine Bindungsprämie"},
                    {"Kennung": "MA-28", "Grund": "einziger Techniker Kältetechnik", "Ersetzbarkeit in Monaten": "12",
                     "Abwanderungsrisiko mit Begründung": "hoch – Ruhestand in Sicht"}], "einschaetzung_pruefer"),
    ]:
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, beleg="Unterlagen Demo" if h == doku else "", von=nutzer),
                         nutzer=nutzer, rolle="personal")
    PE.kultur_setzen(a, {
        "KUL-01": {"inhaber": 4, "mitarbeiter": 3, "pruefer": 3}, "KUL-03": {"inhaber": 4, "mitarbeiter": 2},
        "KUL-04": {"mitarbeiter": 3, "pruefer": 3}, "KUL-05": {"mitarbeiter": 4, "pruefer": 4},
        "KUL-09": {"fakt": 4, "pruefer": 4}, "KUL-10": {"inhaber": 5, "mitarbeiter": 4},
        "KUL-11": {"fakt": 3, "pruefer": 2}, "KUL-12": {"inhaber": 3, "mitarbeiter": 2},
        "KUL-13": {"inhaber": 2, "pruefer": 2},
    }, nutzer=nutzer, rolle="personal")
    for pid, status, befund in [
        ("RE-01", "unauffaellig", ""), ("RE-02", "unauffaellig", ""),
        ("RE-03", "unauffaellig", "Eintragung Anlage A Nr. 24 (Demo)"),
        ("RE-06", "auffaellig", "Installateurverzeichnis Gas: Verlängerung beantragt, Bestätigung fehlt (Demo)"),
        ("RE-11", "auffaellig", "Gefährdungsbeurteilungen 2 Jahre alt (Demo)"),
        ("ST-01", "unauffaellig", ""),
        ("ST-02", "offen", "Lohnsteuer-Außenprüfung angekündigt (Demo)"),
    ]:
        PP.setzen(a, pid, status=status, befund=befund, beleg="Unterlagen Demo", nutzer=nutzer, rolle="pruefer")
    PP.freigeben(a, "ST-01", nutzer="demo-stb", rollen={"steuer"}, rolle="steuer")


def _demo_strategie(a, nutzer):
    """Lieferanten, Markt, Synergien (erfunden). Zukunftsmatrix bewusst nur teilweise ausgefuellt (unter der
    Mindestzahl Treiber), freie Integrationskapazitaet ist nicht im Demo-Profil -> STR-05 bleibt offen."""
    for fid, w, h in [
        ("LIE-01", [{"Kennung": "L-1", "Kategorie": "Großhandel SHK", "Volumen €/Jahr": "620.000", "Anteil %": "52"},
                    {"Kennung": "L-2", "Kategorie": "Elektro", "Volumen €/Jahr": "240.000", "Anteil %": "20"},
                    {"Kennung": "L-3", "Kategorie": "Wärmepumpen Hersteller", "Volumen €/Jahr": "210.000",
                     "Anteil %": "18"},
                    {"Kennung": "L-4", "Kategorie": "Werkzeug, Kleinteile", "Volumen €/Jahr": "120.000",
                     "Anteil %": "10"}], "dokument"),
        ("LIE-03", [{"Lieferant-Kennung": "L-3", "Art": "Herstellerbindung", "Laufzeit bis": "2027-12-31",
                     "Details": "Fachpartnervertrag mit Mindestumsatz (Demo)"}], "dokument"),
        ("LIE-04", [{"Lieferant-Kennung": "L-1", "Konditionen übertragbar": "nein", "Eigentumsvorbehalt": "verlängert"},
                    {"Lieferant-Kennung": "L-2", "Konditionen übertragbar": "ja", "Eigentumsvorbehalt": "einfach"}],
         "dokument"),
        ("MAR-04", 22.0, "einschaetzung_pruefer"),
        ("ZUK-02", [{"Thema": "Kältemittelschein, Wärmepumpen-Schulung", "Betrag €": "18.000", "Zeitpunkt": "2027"},
                    {"Thema": "Mobile Auftragserfassung", "Betrag €": "25.000", "Zeitpunkt": "2027"}],
         "einschaetzung_pruefer"),
        ("SYN-01", [{"Bereich": "Einkauf", "Beschreibung": "Verbund-Rahmenvertrag Elektro", "Einsparung €/Jahr": "9.000",
                     "Wahrscheinlichkeit %": "100", "Status": "vertraglich gesichert", "Verantwortlich": "Einkauf"},
                    {"Bereich": "Kundendienst", "Beschreibung": "Gemeinsame Notdienst-Rufbereitschaft",
                     "Einsparung €/Jahr": "20.000", "Umsetzungskosten €": "5.000", "Wahrscheinlichkeit %": "60",
                     "Status": "geplant", "Verantwortlich": "Leitung Service"},
                    {"Bereich": "Vertrieb", "Beschreibung": "Wärmepumpen für Kunden der Schwesterfirma",
                     "Zusatzumsatz €/Jahr": "150.000", "Zusatzgewinn €/Jahr": "15.000", "Wahrscheinlichkeit %": "30",
                     "Status": "Idee"}], "prognose"),
        ("SYN-02", [{"Art": "IT-Umstellung", "Beschreibung": "Lizenz Verbund-ERP", "Kosten €/Jahr": "6.000"}],
         "prognose"),
    ]:
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, beleg="Unterlagen Demo" if h == "dokument" else "",
                                        von=nutzer), nutzer=nutzer, rolle="pruefer")
    SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4, "umstellung": 1500, "quelle": "Rahmenvertrag Verbund (Demo)"},
                          "L-3": {"vorteil_pct": 3, "quelle": "Angebot (Demo)"}}, nutzer=nutzer, rolle="pruefer")
    SG.zukunft_setzen(a, {"Fachkräfte": {"1": -1, "3": -1, "5": -2, "10": -2},
                          "Energiewende": {"1": 1, "3": 2, "5": 2, "10": 1},
                          "Sanierung": {"1": 1, "3": 1, "5": 2, "10": 2},
                          "Digitalisierung": {"3": 1, "5": 1}}, nutzer=nutzer, rolle="pruefer")
    SG.beitrag_setzen(a, {"Gewerkeergänzung": 4, "Region": 3, "Kompetenzen": 4, "Kundengruppen": 3,
                          "Fachkräfte": 2, "Ausbildung": 3}, nutzer=nutzer, rolle="pruefer")


def _demo_prozesse(a, nutzer):
    """Prozessraster (erfunden): 14 von 24 zutreffenden Prozessen bewertet, Notdienst n. a.; 4 Kopfmonopole.
    IT-Checkliste 6 ja, 3 nein, 1 unbekannt -> Spanne 60-70, Note 3-4: PRZ-03 bleibt bewusst offen."""
    noten = {   # Dokumentation, Standardisierung, Effizienz, Fehleranfaelligkeit, Digitalisierung, Verantwortl., Vertr., Skal.
        "P-01": (2, 3, 3, 3, 3, 4, 1, 2), "P-02": (1, 2, 3, 2, 2, 4, 0, 1), "P-03": (3, 3, 3, 3, 3, 4, 3, 3),
        "P-04": (2, 2, 2, 2, 1, 3, 2, 2), "P-05": (2, 2, 3, 3, 2, 3, 2, 2), "P-06": (2, 3, 3, 3, 3, 3, 2, 3),
        "P-08": (1, 2, 2, 2, 1, 3, 1, 1), "P-10": (3, 4, 3, 3, 2, 4, 3, 3), "P-11": (2, 2, 2, 2, 2, 3, 2, 2),
        "P-14": (3, 4, 4, 4, 4, 4, 2, 4), "P-15": (3, 4, 3, 4, 3, 3, 3, 4), "P-17": (2, 3, 3, 3, 2, 4, 2, 2),
        "P-18": (3, 3, 3, 3, 3, 4, 3, 3), "P-23": (1, 1, 2, 2, 2, 2, 0, 1),
    }
    zeilen = {pid: {"noten": dict(zip(PZ.DIMENSIONEN, n))} for pid, n in noten.items()}
    zeilen["P-19"] = {"na": True}
    zeilen["P-02"]["kopf"] = "Inhaber"
    zeilen["P-23"]["kopf"] = "Inhaber"
    zeilen["P-08"]["kopf"] = "MA-07"
    PZ.raster_setzen(a, zeilen, nutzer=nutzer, rolle="pruefer")
    for fid, w, h in [
        ("PRZ-02", [{"Prozess": "Kalkulation", "Person-Kennung": "Inhaber"},
                    {"Prozess": "Wärmepumpen-Inbetriebnahme", "Person-Kennung": "MA-28"}], "beobachtung_pruefer"),
        ("IT-01", [{"Kategorie": "Handwerkersoftware", "Software": "Branchenpaket (Demo)",
                    "Nutzung (voll/teilweise/nicht)": "teilweise", "Kosten €/Jahr": "2.400"},
                   {"Kategorie": "Zeiterfassung", "Software": "Zeit-App (Demo)", "Nutzung (voll/teilweise/nicht)": "voll",
                    "Kosten €/Jahr": "900"}], "dokument"),
        ("IT-05", [{"Software": "Branchenpaket (Demo)", "übertragbar": "nein", "Laufzeit bis": "2027-06-30"}], "dokument"),
        ("IT-02", [{"System": "Branchenpaket (Demo)", "Formate": "CSV", "vollständiger Export": "teilweise"}], "dokument"),
    ]:
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, beleg="Unterlagen Demo" if h == "dokument" else "",
                                        von=nutzer), nutzer=nutzer, rolle="pruefer")
    PZ.it_check_setzen(a, {"IT-C01": "ja", "IT-C02": "ja", "IT-C03": "nein", "IT-C04": "nein", "IT-C05": "ja",
                           "IT-C06": "ja", "IT-C07": "nein", "IT-C08": "unbekannt", "IT-C09": "ja", "IT-C10": "ja"},
                       nutzer=nutzer, rolle="pruefer")


def _demo_risiken(a, nutzer):
    """Risikoregister und Massnahmen (erfunden). Eine Red Flag Klasse 2 mit zwingender Massnahme: die Sperre ist aktiv."""
    for r in [
        {"kategorie": "Personal", "beschreibung": "Kältetechniker MA-28 geht in Ruhestand", "quelle": "Interview (Demo)",
         "wahrscheinlichkeit": 60, "schaden_erwartet": 40000, "schaden_max": 90000, "zeitraum": "36 Monate",
         "gegenmassnahme": "Nachfolger ausbilden, Bindungsprämie", "kosten_gegenmassnahme": 15000,
         "verantwortlich": "personal", "restrisiko": "mittel"},
        {"kategorie": "Gewährleistung", "beschreibung": "Wärmepumpen-Serie mit Reklamationen", "quelle": "GEW-02 (Demo)",
         "wahrscheinlichkeit": 30, "schaden_erwartet": 25000, "schaden_max": 60000, "in_wert": "bruecke"},
        {"kategorie": "Zulassungen", "beschreibung": "Eintrag Installateurverzeichnis Gas nicht bestätigt",
         "quelle": "Prüfpunkt RE-06 (Demo)", "wahrscheinlichkeit": 20, "schaden_erwartet": 30000,
         "schaden_max": 120000, "erkennbarkeit": "gut"},
    ]:
        RI.risiko_anlegen(a, r, nutzer=nutzer, rolle="pruefer")
    rf = RF.anlegen(a, titel="Gas-Zulassung nicht nachgewiesen (Demo)", klasse=2, status="bestaetigt",
                    massnahme="Bestätigung Installateurverzeichnis vorlegen", begruendung="RE-06 auffällig (Demo)",
                    nutzer=nutzer, rolle="pruefer")
    RI.massnahme_anlegen(a, {"titel": "Bestätigung Installateurverzeichnis Gas vorlegen", "prioritaet": "zwingend",
                             "verantwortlich": "bm", "frist": "2027-01-31", "red_flag": rf["id"],
                             "nachweis_erforderlich": "Schreiben Netzbetreiber"}, nutzer=nutzer, rolle="bm")
    RI.massnahme_anlegen(a, {"titel": "Nachfolger Kältetechnik ausbilden", "prioritaet": "mittel",
                             "verantwortlich": "personal", "kosten": 15000, "risiko": "RI-001"}, nutzer=nutzer,
                         rolle="personal")


def _demo_beteiligung(a, nutzer):
    """Beteiligungsmodelle (erfunden): Akzeptanz MOD-01 und Noten fuer zwei Modelle."""
    from handwerk import beteiligung as BT
    P.antwort_setzen(a, "MOD-01", W.wert(["Mehrheitsbeteiligung", "Schrittweise Übernahme", "Earn-out"],
                                         herkunft="aussage_inhaber", von=nutzer), nutzer=nutzer, rolle="bm")
    noten = dict(zip(BT.MERKMALE, (4, 4, 3, 3, 5, 4, 3, 4, 4, 3, 3, 3, 3, 5)))
    BT.bewertung_setzen(a, "Mehrheitsbeteiligung", noten, "Inhaber bleibt 3 Jahre mit 30 % beteiligt (Demo)",
                        nutzer=nutzer, rolle="bm")
    BT.bewertung_setzen(a, "Vollständige Übernahme", dict(zip(BT.MERKMALE, (2,) * 14)),
                        "Verkäufer lehnt Vollverkauf ab (Demo)", nutzer=nutzer, rolle="bm")


def _demo_monitoring(a, nutzer):
    """Monitoring (erfunden): vier Monate Ist/Plan; Umsatz bleibt hinter dem Plan (gelbe Fruehwarnung M-02)."""
    from handwerk import monitoring as MO
    plan = {"umsatz": 330000, "material": 120000, "personal": 140000, "sonstige": 40000, "ebit": 25000,
            "synergien": 2000}
    for i, (umsatz, liquide) in enumerate(((290000, 420000), (275000, 400000), (265000, 380000), (270000, 370000))):
        ist = {"umsatz": umsatz, "material": umsatz * 0.33, "personal": 140000, "sonstige": 41000,
               "ebit": umsatz * 0.67 - 181000, "liquide": liquide, "kontokorrent": 0,
               "forderungen": 410000, "verbindlichkeiten": 150000, "auftragsbestand": 1100000,
               "auftragseingang": 290000, "mitarbeitende": 28, "abgaenge": 1 if i == 2 else 0, "krankenquote": 5.5,
               "reklamationen": 2, "synergien": 1800}
        MO.monat_setzen(a, f"2026-{i + 1:02d}", ist, plan, nutzer=nutzer, rolle="finanz")
