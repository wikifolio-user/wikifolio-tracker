"""Datenschutzhinweis: Platzhalter ohne Secrets, Angaben aus den Secrets, fuer alle sichtbar, auf der Anmeldeseite."""
import os
import unittest

import datenschutz as DS

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:     # CI-Schritt ohne Streamlit: Oberflaechentest laeuft im Schritt test_ui_rauch
    OBERFLAECHE = False

HIER = os.path.dirname(os.path.abspath(__file__))


class _Secrets(dict):
    pass


class _St:
    def __init__(self, secrets=None, kaputt=False):
        self._s, self._kaputt = _Secrets(secrets or {}), kaputt
        self.ausgabe = []

    @property
    def secrets(self):
        if self._kaputt:
            raise FileNotFoundError("keine secrets.toml")
        return self._s

    def markdown(self, t, **_):
        self.ausgabe.append(("md", t))

    def warning(self, t, **_):
        self.ausgabe.append(("warn", t))


class Hinweis(unittest.TestCase):
    def test_platzhalter_ohne_secrets(self):
        for st in (_St(), _St(kaputt=True), _St({"datenschutz": {"verantwortlicher": " "}})):
            self.assertEqual(DS.angaben(st), (DS.PLATZHALTER, DS.PLATZHALTER))
        st = _St()
        DS.seite(st)
        self.assertEqual(st.ausgabe[1][0], "warn")
        self.assertIn(DS.PLATZHALTER, st.ausgabe[-1][1])

    def test_angaben_aus_secrets(self):
        st = _St({"datenschutz": {"verantwortlicher": "Erika Beispiel", "kontakt": "kontakt@example.org"}})
        DS.seite(st, ueberschrift=False)
        self.assertEqual([a for a, _ in st.ausgabe], ["md"])
        text = st.ausgabe[0][1]
        self.assertIn("Erika Beispiel", text)
        self.assertNotIn(DS.PLATZHALTER, text)

    def test_inhalt(self):
        t = DS.markdown()
        for wort in ("GitHub", "Streamlit", "Discord", "Google Fonts", "Gemini", "Angemeldet bleiben", "Hash",
                     "Art. 6 Abs. 1 lit. b", "Aufsichtsbehörde", "3 Monaten", "Handwerksbewertung"):
            self.assertIn(wort, t)
        self.assertNotIn("{", t)


class Einbindung(unittest.TestCase):
    def test_app_und_login(self):
        with open(os.path.join(HIER, "app.py"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('("Hilfe", [ANSICHT_GLOSSAR, ANSICHT_DS])', app)
        self.assertIn("if ansicht in (ANSICHT_GLOSSAR, ANSICHT_DS):", app)      # fuer alle sichtbar
        self.assertIn("datenschutz.seite(st", app)
        with open(os.path.join(HIER, "login.py"), encoding="utf-8") as f:
            login = f.read()
        self.assertIn("_datenschutz_link(st)\n    st.stop()", login)


def _anmeldeseite():
    import streamlit as st
    import login
    login.gate(st, lambda p, d=None: d, lambda p, d=None: d, lambda *a, **k: True, None)


@unittest.skipUnless(OBERFLAECHE, "Streamlit fehlt")
class Anmeldeseite(unittest.TestCase):
    def test_hinweis_vor_der_anmeldung(self):
        import login
        at = AppTest.from_function(_anmeldeseite, default_timeout=60)
        at.secrets["login"] = {"admin_benutzer": "admin", "admin_passwort_hash": login.passwort_hash("test-test-1")}
        at.run()
        self.assertFalse(at.exception)
        self.assertIn("🔒 Datenschutzhinweis", [e.label for e in at.expander])
        self.assertTrue(any("Streamlit Community Cloud" in m.value for m in at.markdown))


if __name__ == "__main__":
    unittest.main()
