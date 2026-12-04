"""Tests Index-Systeme Phase 0: Register konsistent, Machbarkeit, Oberflaeche."""
import unittest

import index_regeln as IR

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False


class Register(unittest.TestCase):
    def test_konsistent(self):
        self.assertEqual(IR.pruefen(), [])

    def test_a_nur_primaer(self):
        for r in IR.regeln(kategorie="A"):
            q = next(x for x in IR.QUELLEN if x["id"] == r["quelle"])
            self.assertTrue(q["art"].startswith("primär"), r["id"])
        # Valentini: nur Sekundaerquelle -> keine A-Regel
        self.assertEqual(IR.regeln("Fabio Valentini", "A"), [])

    def test_henrik(self):
        ht = IR.regeln(IR.HT)
        self.assertTrue(ht)
        self.assertFalse([r["id"] for r in ht if r["kategorie"] in ("A", "B")])  # nur Sekundaerquellen
        self.assertEqual([v[0] for v in IR.HT_VARIANTEN], [f"HT-0{i}" for i in range(1, 6)])
        self.assertEqual(next(r for r in ht if r["id"] == "HTR-11")["kategorie"], "D")

    def test_machbarkeit(self):
        self.assertEqual(IR.machbarkeit({"quellen": 3, "regeln": 3, "automatisierbar": 3, "daten": 0}), (9, "hoch"))
        self.assertEqual(IR.rangfolge()[0]["name"], "Linda Bradford Raschke")
        self.assertEqual(len(IR.TRADER), 12)

    def test_pruefen_findet_fehler(self):
        alt = list(IR.REGELN)
        try:
            IR.REGELN.append(IR._r("X-1", "Al Brooks", "alle", "Risiko", "t", "A", "I-VALENTINI-MC", "z"))
            self.assertTrue(any("X-1" in f for f in IR.pruefen()))
        finally:
            IR.REGELN[:] = alt


def _app():
    import streamlit as st
    import index_ui
    store = st.session_state.setdefault("_store", {})
    index_ui.seite({"lesen": lambda p, d: (store.get(p, d), True), "speichern": True,
                    "aktualisiere": lambda p, f, d, m: (store.__setitem__(p, f(store.get(p, d))) or True, None)})


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert - laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)")
class Oberflaeche(unittest.TestCase):
    def test_seite(self):
        at = AppTest.from_function(_app, default_timeout=60).run()
        self.assertFalse(at.exception)
        t = " ".join(x.value for x in at.markdown)
        self.assertIn("Linda Bradford Raschke", t)
        self.assertIn("LR-01", t)
        at.selectbox(key="idx_trader").set_value("Al Brooks").run()
        self.assertFalse(at.exception)
        self.assertIn("AB-01", " ".join(x.value for x in at.markdown))
        at.selectbox(key="idx_trader").set_value("Henrik Thomas").run()
        self.assertFalse(at.exception)
        self.assertIn("HTR-05", " ".join(x.value for x in at.markdown))


if __name__ == "__main__":
    unittest.main()
