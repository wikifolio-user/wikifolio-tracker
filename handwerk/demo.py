"""Demo-Akte mit ERFUNDENEN Daten (Kennzeichen demo=True). Dient zum Ausprobieren und fuer Tests.
Die Oberflaeche zeigt auf jeder Seite und in jedem Export "DEMO-DATEN - nicht real"."""
import datetime

from handwerk import akte as A
from handwerk import anlagen as AN
from handwerk import besichtigung as BS
from handwerk import dokumente as D
from handwerk import finanzen as F
from handwerk import normalisierung as N
from handwerk import prozess as P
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
    return a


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
