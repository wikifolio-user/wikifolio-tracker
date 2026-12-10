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
