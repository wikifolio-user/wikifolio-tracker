"""Freigaben je Benutzer: Ein Benutzer sieht genau die Ansichten, die der Admin in der Benutzerverwaltung
eingeschaltet hat - auch Rechner und Marktansichten. Bilanzauswertung ist per Freigabe moeglich; Gesundheit,
Forschung, YouTube und Benutzerverwaltung bleiben nur fuer den Admin.

Startet die ganze App (wie test_ui_rauch) mit einem simulierten angemeldeten Benutzer; laeuft deshalb nur mit
Streamlit (CI: Schritt der Oberflaeche, eingebunden ueber test_ui_rauch)."""
import os
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(HIER, "audit", "harness")
try:
    import plotly  # noqa: F401
    import requests
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False


@unittest.skipUnless(OBERFLAECHE, "Streamlit/Plotly nicht installiert")
class Freigaben(unittest.TestCase):
    def _app(self, ansichten):
        sys.path.insert(0, HARNESS)
        import fake_net
        import login
        import seed_daten
        alt = (requests.get, requests.put, requests.delete, requests.post, getattr(requests, "_harness", False),
               login.gate, login.pruefen)
        tmp = tempfile.TemporaryDirectory()

        def aufraeumen():
            (requests.get, requests.put, requests.delete, requests.post, requests._harness,
             login.gate, login.pruefen) = alt
            tmp.cleanup()
            if HARNESS in sys.path:
                sys.path.remove(HARNESS)
        self.addCleanup(aufraeumen)
        fake_net.DUMP = os.path.join(tmp.name, "store_dump.json")
        fake_net.install()
        seed_daten.seed(fake_net)
        u = {"name": "test_bewerter", "rolle": "benutzer", "ansichten": ansichten, "aktiv": True}

        def gate(st, *a, **k):
            st.session_state["_nutzer"] = u
            st.session_state["login_name"] = u["name"]
            return u
        login.gate = gate
        login.pruefen = lambda st, *a, **k: u
        at = AppTest.from_file(os.path.join(HIER, "app.py"), default_timeout=180)
        at.secrets["GITHUB_REPO"] = "test/repo"
        at.secrets["GITHUB_TOKEN"] = "x"
        at.run()
        self.assertFalse(at.exception)
        return at

    def _menue(self, at):
        """Kacheln der Startseite (ohne Aktualisieren/Abmelden)."""
        return {b.label for b in at.button if b.label not in ("🔄", "Abmelden")}

    def test_nur_bilanz(self):
        at = self._app(["📑 Bilanzauswertung"])
        self.assertEqual(self._menue(at), {"📑 Bilanzauswertung", "📖 Begriffe"})     # Begriffe: fuer alle
        at.session_state["ansicht_aktiv"] = "🎯 Knock-out-Rechner"      # gesperrt -> bleibt auf der Startseite
        at.run()
        self.assertEqual(self._menue(at), {"📑 Bilanzauswertung", "📖 Begriffe"})
        at.session_state["ansicht_aktiv"] = "📑 Bilanzauswertung"
        at.run()
        self.assertFalse(at.exception)
        self.assertTrue(at.get("file_uploader"))

    def test_rechner_per_freigabe(self):
        at = self._app(["🎯 Knock-out-Rechner"])
        self.assertEqual(self._menue(at), {"🎯 Knock-out-Rechner", "📖 Begriffe"})

    def test_admin_ansichten_nicht_freigebbar(self):
        at = self._app(["❤️ Gesundheit", "🛰️ Trading Intelligence", "📑 Bilanzauswertung"])
        self.assertEqual(self._menue(at), {"📑 Bilanzauswertung", "📖 Begriffe"})


if __name__ == "__main__":
    unittest.main()
