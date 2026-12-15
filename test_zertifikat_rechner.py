"""Tests fuer zertifikat_rechner.py (Open-End-Knock-outs) und die Seite - ohne Netz."""
import unittest

import zertifikat_rechner as Z

try:
    from streamlit.testing.v1 import AppTest
except Exception:  # pragma: no cover - CI ohne Streamlit
    AppTest = None


def turbo(**x):
    p = {"richtung": Z.LONG, "kurs": 20000.0, "basispreis": 18000.0, "bezug": 0.01, "ko_gleich_basis": True,
         "brief": 20.10, "geld": 20.08, "waehrung": "EUR", "referenz_pct": 2.0, "aufschlag_pct": 3.0}
    p.update(x)
    return p


class Basispreis(unittest.TestCase):
    def test_long_steigt_short_faellt(self):
        b, ko = Z.basispreis_nach(turbo(), 365)
        self.assertAlmostEqual(b, 18000 * 1.05)
        self.assertEqual(b, ko)                                    # Turbo: Schwelle = Basispreis
        b, _ = Z.basispreis_nach(turbo(richtung=Z.SHORT, basispreis=22000.0), 365)
        self.assertAlmostEqual(b, 22000 * 0.99)                    # 2 % - 3 % = -1 %

    def test_mini_schwelle_wandert_mit(self):
        p = turbo(ko_gleich_basis=False, ko_schwelle=18500.0)
        b, ko = Z.basispreis_nach(p, 73)
        self.assertAlmostEqual(ko / b, 18500 / 18000)


class Preis(unittest.TestCase):
    def test_aufgeld_und_spread(self):
        p = turbo()
        self.assertAlmostEqual(Z.aufgeld(p), 0.10)
        r = Z.preis(p, 21000.0)
        self.assertAlmostEqual(r["brief"], 30.10)
        self.assertAlmostEqual(r["geld"], 30.08)
        self.assertAlmostEqual(r["hebel"], 21000 * 0.01 / 30.10)

    def test_rechnen_kurs_und_basispreis(self):
        p = turbo()
        r = Z.rechnen(p, 21000.0, tage=0, basispreis=18500.0, einsatz=2010.0)
        self.assertAlmostEqual(r["neu"]["geld"], (21000 - 18500) * 0.01 + 0.10 - 0.02)
        self.assertEqual(r["stueck"], 100)
        self.assertAlmostEqual(r["gv"], 100 * (25.08 - 20.10))
        self.assertAlmostEqual(r["basis_aenderung"], 500.0)
        self.assertAlmostEqual(r["kosten_tag"], 18000 * 0.05 / 365 * 0.01)

    def test_haltedauer_kostet(self):
        p = turbo()
        ohne = Z.rechnen(p, 20000.0, tage=0)["neu"]["geld"]
        mit = Z.rechnen(p, 20000.0, tage=90)["neu"]["geld"]
        self.assertAlmostEqual(ohne - mit, 18000 * 0.05 * 90 / 365 * 0.01)

    def test_knockout(self):
        self.assertTrue(Z.rechnen(turbo(), 17900.0)["neu"]["ausgeknockt"])
        self.assertEqual(Z.rechnen(turbo(), 17900.0)["neu"]["geld"], 0.0)
        m = turbo(ko_gleich_basis=False, ko_schwelle=18500.0, restwert=1.5)
        r = Z.rechnen(m, 18400.0)
        self.assertTrue(r["neu"]["ausgeknockt"])
        self.assertEqual(r["neu"]["geld"], 1.5)

    def test_short_und_fremdwaehrung(self):
        p = turbo(richtung=Z.SHORT, kurs=5000.0, basispreis=5500.0, bezug=0.1, brief=None, geld=None,
                  waehrung="USD", fx=1.25)
        r = Z.preis(p, 4900.0)
        self.assertAlmostEqual(r["brief"], 600 * 0.1 / 1.25)
        r2 = Z.preis(p, 4900.0, fx=1.0)
        self.assertAlmostEqual(r2["brief"], 60.0)
        self.assertAlmostEqual(Z.preis(dict(p, quanto=True), 4900.0)["brief"], 60.0)

    def test_pruefen(self):
        self.assertTrue(Z.pruefen(turbo(kurs=0)))
        self.assertTrue(Z.pruefen(turbo(kurs=17000.0)))           # schon ausgeknockt
        self.assertTrue(Z.pruefen(turbo(ko_gleich_basis=False, ko_schwelle=17000.0)))
        self.assertTrue(Z.pruefen(turbo(waehrung="USD")))           # Wechselkurs fehlt
        self.assertEqual(Z.pruefen(turbo()), [])

    def test_matrix_und_kurve(self):
        m = Z.matrix(turbo())
        mitte = m["prozente"].index(0)
        self.assertAlmostEqual(m["zeilen"][mitte][0][1], (20.08 / 20.10 - 1) * 100)
        self.assertTrue(m["zeilen"][0][0][2])                      # -10 % -> 18.000 = KO
        self.assertGreater(m["zeilen"][mitte][0][0], m["zeilen"][mitte][-1][0])   # Zeit kostet
        self.assertEqual(len(Z.kurve(turbo())), 81)
        self.assertAlmostEqual(Z.kurs_aus_zertifikat(turbo()), 18000 + 20.10 / 0.01)


def _ui_app():
    import streamlit as st
    import zertifikat_rechner_ui
    s = st.session_state
    if "zk_init" not in s:
        s.update({"zk_init": True, "zk_kurs": 20000.0, "zk_basispreis": 18000.0, "zk_bezug": 0.01, "zk_brief": 20.10,
                  "zk_geld": 20.08})
    zertifikat_rechner_ui.seite({})


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def test_seite(self):
        at = AppTest.from_function(_ui_app, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("Zertifikat dann", html)
        self.assertIn("Knock-out-Schwelle", html)
        self.assertIn("Basiswert", html)
        at.number_input(key="zk_pct").set_value(-12.0).run()
        self.assertIn("AUSGEKNOCKT", " ".join(m.value for m in at.markdown))

    def test_leer(self):
        at = AppTest.from_function(_ui_leer, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("größer als 0" in i.value for i in at.info))


def _ui_leer():
    import zertifikat_rechner_ui
    zertifikat_rechner_ui.seite({})
