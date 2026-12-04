"""Tests Momentum-Systeme Etappe 1: Regelwerk konsistent, Kategorien sauber getrennt."""
import unittest

import momentum_regeln as MR

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False


class Regelwerk(unittest.TestCase):
    def test_konsistent(self):
        self.assertEqual(MR.pruefen(), [])

    def test_kategorie_a_nur_mit_gelesener_quelle(self):
        gelesen = {q["id"] for q in MR.QUELLEN if q["zugriff"] == "gelesen"}
        for r in MR.regeln(kategorie="A"):
            self.assertIn(r["quelle"], gelesen, r["id"])
            self.assertTrue(r["zitat"], r["id"])

    def test_martin_luk_ohne_a(self):
        # Keine Originalquelle zu Martin Luk inhaltlich ausgewertet -> keine A-Regel erlaubt
        self.assertEqual(MR.regeln(MR.ML, kategorie="A"), [])

    def test_playbook(self):
        pb = MR.playbook(MR.QM, "Breakout")
        self.assertIn("Einstieg", pb)
        ids = {r["id"] for v in pb.values() for r in v}
        self.assertIn("QB-08", ids)
        self.assertIn("QR-01", ids)            # allgemeine Regeln gehoeren dazu
        self.assertNotIn("QE-01", ids)

    def test_pruefen_findet_fehler(self):
        alt = list(MR.REGELN)
        try:
            MR.REGELN.append(MR._r("X-1", MR.QM, "alle", "Risiko", "t", "A", "Q-X", "zitat"))
            MR.REGELN.append(MR._r("X-2", MR.QM, "alle", "Risiko", "t", "D"))
            f = MR.pruefen()
            self.assertTrue(any("X-1" in x for x in f))
            self.assertTrue(any("X-2" in x for x in f))
        finally:
            MR.REGELN[:] = alt


def _app():
    import streamlit as st
    import momentum_ui
    store = st.session_state.setdefault("_store", {})

    def aktualisiere(pfad, f, default, msg):
        store[pfad] = f(store.get(pfad, default))
        return True, None
    momentum_ui.seite({"lesen": lambda p, d: (store.get(p, d), True), "aktualisiere": aktualisiere, "speichern": True})


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert - laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)")
class Oberflaeche(unittest.TestCase):
    def test_seite_und_erfassung(self):
        at = AppTest.from_function(_app, default_timeout=60).run()
        self.assertFalse(at.exception)
        t = " ".join(x.value for x in at.markdown)
        self.assertIn("QB-08", t)
        self.assertIn("Momentum-Systeme", t)
        at.text_area(key="mom_erf_aussage").set_value("Kauft Pullbacks an den 21 EMA")
        next(b for b in at.button if b.label == "Speichern").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["_store"]["state/momentum/erfassung.json"]["eintraege"]), 1)


if __name__ == "__main__":
    unittest.main()
