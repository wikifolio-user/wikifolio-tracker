"""Oberflaeche der Handwerksbewertung (T-UI-01): Start ohne Akte, Demo-Akte durch alle Bereiche, Vorqualifizierung,
Formular, Speichern, Fragebogen, Freigabe. Laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)."""
import unittest

try:
    from streamlit.testing.v1 import AppTest
    import cryptography  # noqa: F401
    import openpyxl  # noqa: F401
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False


def _app():
    import handwerk_ui
    handwerk_ui.seite()


def _texte(at):
    return " ".join(x.value for x in at.markdown) + " " + " ".join(x.value for x in at.caption)


@unittest.skipUnless(OBERFLAECHE, "Streamlit/cryptography/openpyxl nicht installiert - laeuft in test_ui_rauch")
class Oberflaeche(unittest.TestCase):
    def test_demo_rundgang(self):
        import handwerk_ui as H
        at = AppTest.from_function(_app, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertIn("Noch keine Akte", _texte(at))
        at.button(key="hw_demo").click().run()
        self.assertFalse(at.exception)
        self.assertIn("DEMO-DATEN", _texte(at))
        for b in H.BEREICHE:
            at.selectbox(key="hw_bereich").set_value(b).run()
            self.assertFalse(at.exception, b)
            self.assertFalse(at.error, b)

        at.selectbox(key="hw_bereich").set_value("Vorqualifizierung (Stufe 2)").run()
        at.button(key="hw_vq").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Vorläufiger Score", _texte(at))
        self.assertIsNotNone(at.session_state["hw_akte"]["vorqualifizierung"])

        at.selectbox(key="hw_bereich").set_value("Stammdaten (Stufe 1)").run()
        knopf = [b for b in at.button if b.label == "💾 Antworten übernehmen"][0]
        knopf.click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)

        at.selectbox(key="hw_bereich").set_value("Stufen & Freigaben").run()
        at.button(key="hw_fg_e_1").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["hw_akte"]["stufen"]["1"]["status"], "zur_freigabe")

        at.selectbox(key="hw_bereich").set_value("Inhaber-Fragebogen").run()
        at.button(key="hw_fb_erzeugen").click().run()
        self.assertFalse(at.exception)
        xl, pdf = at.session_state["hw_fb_dateien"]
        self.assertTrue(xl.startswith(b"PK") and pdf.startswith(b"%PDF"))

        at.text_input(key="hw_pw1").input("Testpasswort-2026!")
        at.text_input(key="hw_pw2").input("Testpasswort-2026!").run()
        at.button(key="hw_erzeugen").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(at.session_state["hw_datei"].startswith(b"HWAKTE01"))

    def test_finanzen_rundgang(self):
        import handwerk_finanzen_ui as FU
        from handwerk import kennzahlen as KZ
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Finanzen (Stufe 4)").run()
        for t in FU.TEILE:
            at.radio(key="hw_fin_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.radio(key="hw_fin_teil").set_value("Kennzahlen").run()
        for g in KZ.GRUPPEN:
            at.selectbox(key="hw_kz_gruppe").set_value(g).run()
            self.assertFalse(at.exception, g)
        # Pruefregel W-10 (Demo 2023) -> Rueckfrage mit Regelbezug
        at.radio(key="hw_fin_teil").set_value("Prüfregeln").run()
        at.button(key="hw_rg_W-10_0").click().run()
        self.assertFalse(at.exception)
        self.assertIn("W-10", [r.get("regel") for r in at.session_state["hw_akte"]["rueckfragen"]])
        # Jahreswerte unveraendert uebernehmen -> keine Fehler, keine Aenderung
        at.radio(key="hw_fin_teil").set_value("Jahresabschlüsse").run()
        vorher = len(at.session_state["hw_akte"]["audit"])
        [b for b in at.button if b.label == "💾 Übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), vorher)
        # BWA-Editor unveraendert uebernehmen -> keine Aenderung
        at.radio(key="hw_fin_teil").set_value("BWA (Monate)").run()
        [b for b in at.button if b.label == "💾 Übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), vorher)
        at.selectbox(key="hw_bereich").set_value("Detailprüfung (Stufe 4)").run()
        from handwerk import kataloge as K
        for m in sorted({f["modul"] for f in K.fragen_fuer(stufe=4)})[:4]:
            at.selectbox(key="hw_s4_modul").set_value(m).run()
            self.assertFalse(at.exception, m)

    def test_pruefung_rundgang(self):
        """Etappe 2b: Bereinigung, Anlagen, Besichtigung mit der Demo-Akte."""
        import handwerk_pruefung_ui as PU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        self.assertFalse(at.exception)
        # Bereinigung: Wasserfall ohne Fehler, Doppelzaehlung wird abgelehnt
        at.selectbox(key="hw_bereich").set_value("Bereinigung E1–E6").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertTrue(any("Kaufpreisbasis" in m.value for m in at.markdown))
        # Anlagen: Editor unveraendert uebernehmen -> keine Aenderung
        at.selectbox(key="hw_bereich").set_value("Anlagen & Investitionsstau").run()
        self.assertFalse(at.exception)
        vorher = len(at.session_state["hw_akte"]["audit"])
        [b for b in at.button if b.label == "💾 Anlagen übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), vorher)
        at.button(key="hw_anl_kfz").click().run()               # Fahrzeuge schon uebernommen -> 0
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), vorher)
        # Besichtigung: alle Teile, Baustelle anlegen
        at.selectbox(key="hw_bereich").set_value("Besichtigung (Stufe 5)").run()
        for t in PU.BESICHTIGUNG_TEILE:
            at.radio(key="hw_bes_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.radio(key="hw_bes_teil").set_value("Baustellen").run()
        n = len(at.session_state["hw_akte"]["besichtigung"]["baustellen"])
        at.button(key="hw_bau_neu").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["hw_akte"]["besichtigung"]["baustellen"]), n + 1)
        at.selectbox(key="hw_bau_nr").set_value(n + 1).run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        at.selectbox(key="hw_bereich").set_value("Übersicht").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Kaufpreisbasis" in str(m.value) for m in at.markdown))

    def test_organisation_rundgang(self):
        """Etappe 3a: Inhaber & Organisation mit der Demo-Akte; unveraendertes Speichern aendert nichts."""
        import handwerk_organisation_ui as OU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Inhaber & Organisation").run()
        for t in OU.TEILE:
            at.radio(key="hw_org_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        akte = at.session_state["hw_akte"]
        vorher = len(akte["audit"])
        aufgabe = dict(akte["antworten"]["INH-A01"]["wert"])
        at.radio(key="hw_org_teil").set_value("Aufgabenmatrix").run()
        [b for b in at.button if b.label == "💾 Aufgabenmatrix übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        at.radio(key="hw_org_teil").set_value("Führungsebene").run()
        [b for b in at.button if b.label == "💾 Führungsebene übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), vorher)
        # Detailpruefung Inhaberabhaengigkeit: Aufgaben bleiben strukturiert
        at.selectbox(key="hw_bereich").set_value("Detailprüfung (Stufe 4)").run()
        at.selectbox(key="hw_s4_modul").set_value("Inhaberabhängigkeit").run()
        [b for b in at.button if b.label == "💾 Antworten übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["hw_akte"]["antworten"]["INH-A01"]["wert"], aufgabe)
        # Interview: Regeln W-01 ... W-08 mit Rueckfrage-Knopf
        at.selectbox(key="hw_bereich").set_value("Besichtigung (Stufe 5)").run()
        at.radio(key="hw_bes_teil").set_value("Interviews & weitere Fragen").run()
        self.assertFalse(at.exception)
        at.button(key="hw_rg_W-02_0").click().run()
        self.assertIn("W-02", [r.get("regel") for r in at.session_state["hw_akte"]["rueckfragen"]])

    def test_bewertungsteil_rundgang(self):
        """Etappe 3b: Bewertungsteil mit zweitem Passwort anlegen, alle Teile ohne Fehler, Status ohne Betraege."""
        import handwerk_bewertung_ui as BU
        from handwerk import akte as A
        from handwerk import bewertung as BW
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Bewertungsteil 🔒").run()
        self.assertFalse(at.exception)
        pw = [t for t in at.text_input if t.label in ("Passwort Bewertungsteil", "Wiederholen")]
        for t in pw:
            t.input("Zweites-Passwort-2026!")
        [b for b in at.button if b.label == "🔐 Bewertungsteil anlegen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        akte = at.session_state["hw_akte"]
        self.assertTrue(akte["bewertung_blob"])
        self.assertIsNotNone(akte["bewertung_status"])
        teil = at.session_state["hw_bewertung"]
        BW.parameter_setzen(teil, {k: {"mittel": 5, "quelle": "Test"} for k in
                                   ("basiszins", "marktrisikopraemie", "beta", "zuschlag_groesse", "zuschlag_inhaber",
                                    "zuschlag_fungibilitaet", "steuersatz", "fk_anteil", "fk_zins", "fk_laufzeit")}
                              | {"wachstum": {"mittel": 1, "quelle": "T"}})
        teil["zahlungen"] = [{"monat": 1, "art": "Kaufpreis", "betrag": 400_000.0, "bedingung": ""}]
        for t in BU.TEILE:
            at.radio(key="hw_bw_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        # Etappe 4c-2: Szenarien ohne Vorgaben - leeres Uebernehmen legt kein Szenario an
        at.radio(key="hw_bw_teil").set_value("Szenarien & Schocks").run()
        at.button(key="hw_bw_sz_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        at.button(key="hw_bw_sk_ok").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["hw_bewertung"]["szenarien"], {})
        at.radio(key="hw_bw_teil").set_value("Parameter").run()
        [b for b in at.button if b.label == "💾 Parameter übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        akte = at.session_state["hw_akte"]
        neu = A.bewertung_entschluesseln(akte["bewertung_blob"], "Zweites-Passwort-2026!")
        self.assertEqual(neu["parameter"]["beta"]["mittel"], 5)
        self.assertIn("ertragswert", akte["bewertung_status"]["verfahren"])
        self.assertTrue(akte["bewertung_status"]["kapitalbedarf"])
        self.assertNotIn("400000", str(akte["bewertung_status"]))
        self.assertEqual(akte["audit"][-1]["objekt"], "bewertungsteil")
        # Sperren entfernt Teil und Passwort aus der Sitzung
        at.button(key="hw_bw_zu").click().run()
        self.assertIsNone(at.session_state["hw_bewertung"])
        self.assertIsNone(at.session_state["hw_bw_schluessel"])

    def test_scoring_rundgang(self):
        """Etappe 3c: alle Teile ohne Fehler, eine Note eintragen, eine ausgeloeste Red Flag klassifizieren."""
        import handwerk_scoring_ui as SU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Risiken & Scoring").run()
        for t in SU.TEILE:
            at.radio(key="hw_sc_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        self.assertIn("Score", _texte(at) + " ".join(x.value for x in at.markdown))

        at.radio(key="hw_sc_teil").set_value("Kriterien").run()
        [t for t in at.text_area if t.label.startswith("Begründung")][0].input("Testbegründung")
        [b for b in at.button if b.label == "💾 Eintragen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(at.session_state["hw_akte"]["kriterien"]["ERT-01"]["begruendung"], "Testbegründung")

        at.radio(key="hw_sc_teil").set_value("Red Flags").run()
        vorher = len(at.session_state["hw_akte"]["redflags"])
        [t for t in at.text_input if t.label.startswith("Maßnahme")][0].input("Unterlagen anfordern")
        [t for t in at.text_input if t.label.startswith("Begründung")][0].input("Test")
        [b for b in at.button if b.label == "💾 Ins Register übernehmen"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["redflags"]), vorher + 1)

    def test_personal_recht_rundgang(self):
        """Etappe 4a: Personal & Kultur und Recht & Steuern ohne Fehler; einen Pruefpunkt speichern."""
        import handwerk_personal_ui as PU
        import handwerk_recht_ui as RU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Personal & Kultur").run()
        for t in PU.TEILE:
            at.radio(key="hw_pk_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.button(key="hw_pk_kul_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)

        at.selectbox(key="hw_bereich").set_value("Recht & Steuern").run()
        for m in RU.MODULE:
            at.radio(key="hw_pp_modul").set_value(m).run()
            self.assertFalse(at.exception, m)
            self.assertFalse(at.error, m)
        at.radio(key="hw_pp_modul").set_value("ST").run()
        at.selectbox(key="hw_pp_wahl").set_value("ST-02").run()
        [t for t in at.text_area if t.label.startswith("Befund")][0].input("Prüfung für 2027 angekündigt")
        [s for s in at.selectbox if s.label == "Status"][0].set_value("auffaellig")
        [b for b in at.button if b.label == "💾 Prüfpunkt speichern"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        w = at.session_state["hw_akte"]["antworten"]["ST-02"]["wert"]
        self.assertEqual((w["status"], w["befund"]), ("auffaellig", "Prüfung für 2027 angekündigt"))

    def test_markt_strategie_rundgang(self):
        """Etappe 4b: alle Teile ohne Fehler; Synergien als Bereinigung uebernehmen, Beitrag speichern."""
        import handwerk_strategie_ui as MU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Markt & Strategie").run()
        for t in MU.TEILE:
            at.radio(key="hw_sg_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.radio(key="hw_sg_teil").set_value("Synergien").run()
        at.button(key="hw_sg_syn_ber").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        arten = {b["art"] for b in at.session_state["hw_akte"]["bereinigungen"]}
        self.assertTrue({"NOR-29", "NOR-30", "SYN-NEG"} <= arten)
        at.radio(key="hw_sg_teil").set_value("Strategic Fit").run()
        at.button(key="hw_sg_bei_ok").click().run()
        self.assertFalse(at.exception)
        at.radio(key="hw_sg_teil").set_value("Lieferanten").run()
        at.button(key="hw_sg_ek_syn").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(at.session_state["hw_akte"]["antworten"]["SYN-01"]["wert"][-1]["Status"], "Idee")

    def test_prozesse_it_rundgang(self):
        """Prozesse & IT: alle Teile ohne Fehler; Raster und IT-Checkliste unveraendert speichern."""
        import handwerk_prozesse_ui as ZU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Prozesse & IT").run()
        for t in ZU.TEILE:
            at.radio(key="hw_pz_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.button(key="hw_pz_it_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        at.radio(key="hw_pz_teil").set_value("Prozessraster").run()
        at.button(key="hw_pz_ras_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(at.session_state["hw_akte"]["antworten"]["PRZ-01"]["wert"]["P-19"]["na"], True)

    def test_monitoring_rundgang(self):
        """Etappe 6: Monatswerte speichern ohne Aenderung legt nichts an; alle Teile ohne Fehler."""
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Monitoring (Stufe 10)").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        at.selectbox(key="hw_mo_monat").set_value("2026-03").run()
        n = len(at.session_state["hw_akte"]["audit"])
        at.button(key="hw_mo_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), n)
        for t in ("Plan-Ist", "Frühwarnungen", "Nachprüfung"):
            at.radio(key="hw_mo_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
            if t == "Frühwarnungen":
                self.assertTrue(any("M-02" in df.value.to_string() for df in at.dataframe))

    def test_verbund_rundgang(self):
        """Etappe 5d: Bericht erzeugen, aktuelle Akte vergleichen, Dashboard ohne Fehler."""
        at = AppTest.from_function(_app, default_timeout=120).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Abschlussbericht & Verbund").run()
        self.assertFalse(at.exception)
        at.button(key="hw_vb_erzeugen").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertTrue(at.session_state["hw_vb_dateien"]["pdf"].startswith(b"%PDF"))
        at.radio(key="hw_vb_teil").set_value("Vergleich & Rangliste").run()
        at.button(key="hw_vb_aktuell").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["hw_vb_liste"]), 1)
        self.assertNotIn("antworten", at.session_state["hw_vb_liste"][0])
        at.radio(key="hw_vb_teil").set_value("Holding-Dashboard").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)

    def test_integration_rundgang(self):
        """Etappe 5c: Checklisten und Prozesse ohne Fehler; Speichern ohne Aenderung legt nichts an."""
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Integration (Stufe 9)").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        for ph in ("Tag 1", "12 Monate"):
            at.selectbox(key="hw_ig_phase").set_value(ph).run()
            self.assertFalse(at.exception)
        n = len(at.session_state["hw_akte"]["audit"])
        at.button(key="hw_ig_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), n)
        at.radio(key="hw_ig_teil").set_value("Prozesse zentral/eigenständig").run()
        at.button(key="hw_ig_pz_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)

    def test_entscheidung_rundgang(self):
        """Etappe 5b: alle Teile ohne Fehler; Status setzen mit Begruendung; Sperre verhindert die Bestaetigung."""
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Entscheidung (Stufe 7–8)").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        for t in ("Status & Bestätigung", "Vertrag & Umsetzung (Stufe 8)", "Status & Bestätigung"):
            at.radio(key="hw_en_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
        at.selectbox[-1].set_value("Aufnahme empfohlen")
        [x for x in at.text_area if x.label.startswith("Begründung")][0].input("Test-Begründung")
        [b for b in at.button if b.label == "⚖️ Status setzen"][0].click().run()
        self.assertFalse(at.exception)
        d = at.session_state["hw_akte"]["entscheidung"]
        self.assertEqual(d["status"], "Aufnahme empfohlen")
        self.assertFalse(d["endgueltig"])
        self.assertTrue(at.error)                                   # Sperre: Demo hat offene Klasse 2

    def test_beteiligungsmodelle_rundgang(self):
        """Etappe 5a: beide Teile ohne Fehler, Empfehlung beachtet MOD-01, Speichern ohne Aenderung ist harmlos."""
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Beteiligungsmodelle").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        tabelle = next(d.value for d in at.dataframe if "Empfehlung" in d.value.columns)
        zeile = tabelle[tabelle["Modell"] == "Mehrheitsbeteiligung"].iloc[0]
        self.assertEqual(zeile["Empfehlung"], "geeignet")
        self.assertEqual(tabelle[tabelle["Modell"] == "Vollständige Übernahme"].iloc[0]["Empfehlung"],
                         "nicht empfohlen")
        n = len(at.session_state["hw_akte"]["audit"])
        at.button(key="hw_bt_ok").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["audit"]), n)
        at.radio(key="hw_bt_teil").set_value("Angaben des Verkäufers").run()
        self.assertFalse(at.exception)

    def test_risiken_massnahmen_rundgang(self):
        """Etappe 4c-1: Register und Massnahmenplan ohne Fehler; Risiko anlegen, Massnahme erfuellt melden."""
        import handwerk_risiko_ui as RU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.button(key="hw_demo").click().run()
        at.selectbox(key="hw_bereich").set_value("Risiken & Maßnahmen").run()
        for t in RU.TEILE:
            at.radio(key="hw_ri_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)
        at.radio(key="hw_ri_teil").set_value("Risikoregister").run()
        [t for t in at.text_input if t.label == "Beschreibung (Pflicht)"][0].input("Neuer Wettbewerber")
        [t for t in at.text_input if t.label == "Quelle (Pflicht)"][0].input("Beobachtung")
        [t for t in at.text_input if t.label == "Wahrscheinlichkeit %"][0].input("25")
        [t for t in at.text_input if t.label == "Schaden bei Eintritt €"][0].input("8000")
        [b for b in at.button if b.label == "💾 Risiko speichern"][0].click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(len(at.session_state["hw_akte"]["risiken"]), 4)
        at.radio(key="hw_ri_teil").set_value("Maßnahmenplan").run()
        at.selectbox(key="hw_mn_wahl").set_value("MN-001").run()
        at.text_input(key="hw_mn_nw").input("Schreiben Netzbetreiber vom 10.01.2027").run()
        at.button(key="hw_mn_erf").click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertEqual(at.session_state["hw_akte"]["massnahmen"][0]["freigabe"], "erfuellt")

    def test_finanzen_ohne_daten(self):
        import handwerk_finanzen_ui as FU
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.text_input(key="hw_neu_name").input("Leer GmbH").run()
        at.button(key="hw_neu_ok").click().run()
        at.selectbox(key="hw_bereich").set_value("Finanzen (Stufe 4)").run()
        for t in FU.TEILE:
            at.radio(key="hw_fin_teil").set_value(t).run()
            self.assertFalse(at.exception, t)
            self.assertFalse(at.error, t)

    def test_neue_akte(self):
        at = AppTest.from_function(_app, default_timeout=60).run()
        at.text_input(key="hw_neu_name").input("Beispiel Dach GmbH").run()
        at.selectbox(key="hw_neu_gew").set_value("G09").run()
        at.button(key="hw_neu_ok").click().run()
        self.assertFalse(at.exception)
        a = at.session_state["hw_akte"]
        self.assertEqual(a["kopf"]["gewerk_haupt"], "G09")
        self.assertFalse(a["demo"])
        self.assertEqual(a["antworten"]["STA-01"]["wert"], "Beispiel Dach GmbH")


if __name__ == "__main__":
    unittest.main()
