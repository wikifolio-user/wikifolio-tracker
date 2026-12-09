"""Tests Board-Sicht der Firmenbewertung (Ampel, KPIs, Urteil, Matrix, Bilanzstruktur) - ohne Streamlit."""
import unittest

import bilanz_board as BRD
import firmenwert as F
from test_bilanz_bot import kontext


class Ampel(unittest.TestCase):
    def test_grenzen(self):
        self.assertEqual(BRD.stufe("eigenkapitalquote_pct", 5), "kritisch")
        self.assertEqual(BRD.stufe("eigenkapitalquote_pct", 15), "neutral")
        self.assertEqual(BRD.stufe("eigenkapitalquote_pct", 20), "gut")
        self.assertEqual(BRD.stufe("liquiditaet_2_grades_pct", 99.9), "kritisch")
        self.assertEqual(BRD.stufe("entschuldungsdauer_j", 5), "kritisch")
        self.assertEqual(BRD.stufe("entschuldungsdauer_j", 3), "neutral")
        self.assertEqual(BRD.stufe("entschuldungsdauer_j", -1), "gut")       # Nettokasse
        self.assertIsNone(BRD.stufe("working_capital", 1))
        self.assertIsNone(BRD.stufe("eigenkapitalquote_pct", None))

    def test_regeln_nur_fuer_bekannte_kennzahlen(self):
        for key in BRD.AMPEL:
            self.assertIn(key, F.KENNZAHLEN)
        self.assertEqual(set(BRD.MATRIX), set(BRD.AMPEL))


class Board(unittest.TestCase):
    def setUp(self):
        self.k = kontext()

    def test_kpis(self):
        kp = {x["key"]: x for x in BRD.kpis(self.k["jahre"], self.k["wj"], self.k["kennz"])}
        self.assertEqual([x[0] for x in BRD.KPIS], list(kp))
        u = kp["umsatz"]
        self.assertEqual((u["jahr"], u["wert"], u["alt"]), (2024, 2_100_000, 1_950_000))
        self.assertTrue(u["besser"])
        self.assertAlmostEqual(u["delta_rel"], 7.69, places=1)
        self.assertEqual(len(u["reihe"]), 3)
        self.assertEqual(kp["ebit"]["stufe"], "kritisch")                      # EBIT −32 %
        self.assertEqual(kp["liquiditaet_2_grades_pct"]["stufe"], "kritisch")

    def test_urteil_und_top(self):
        st, titel, _ = BRD.urteil(self.k["jahre"], self.k["wj"], self.k["kom"])
        self.assertEqual((st, titel), ("neutral", "Gemischt"))
        staerken, risiken = BRD.top(self.k["kom"])
        self.assertLessEqual(len(staerken), 3)
        self.assertIn("Liquidität 2. Grades", risiken[0])
        kom = [("kritisch", "a"), ("kritisch", "b"), ("kritisch", "c")]
        self.assertEqual(BRD.urteil(self.k["jahre"], self.k["wj"], kom)[0], "kritisch")
        self.assertEqual(BRD.urteil(self.k["jahre"], self.k["wj"], [("gut", "x")])[0], "gut")

    def test_matrix(self):
        m = BRD.matrix(self.k["jahre"], self.k["kennz"])
        self.assertEqual(m[0]["key"], "eigenkapitalquote_pct")
        self.assertEqual([z[0] for z in m[0]["zellen"]], [2022, 2023, 2024])
        self.assertTrue(all(z[2] in ("gut", "neutral", "kritisch") for z in m[0]["zellen"]))

    def test_bilanzstruktur(self):
        s = BRD.bilanzstruktur(self.k["wj"][2024])
        self.assertAlmostEqual(sum(p for _, _, p in s["aktiva"]), 100, places=6)
        self.assertAlmostEqual(sum(p for _, _, p in s["passiva"]), 100, places=6)
        self.assertIsNone(BRD.bilanzstruktur({}))


if __name__ == "__main__":
    unittest.main()
