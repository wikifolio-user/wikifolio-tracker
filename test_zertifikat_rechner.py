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


class Text(unittest.TestCase):
    def test_turbo_morgan_stanley(self):
        d = Z.aus_text("Morgan Stanley Turbo Open End Long\nBasiswert\nDAX\nKurs Basiswert 20.123,45 Pkt.\n"
                       "Basispreis\n18.250,30\nKnock-Out-Barriere\n18.250,30\nBezugsverhältnis 0,01\n"
                       "Geld 18,70 EUR\nBrief 18,72 EUR\nZinsanpassungssatz 3,50 %\nReferenzzinssatz 2,15 %")
        self.assertEqual(d, {"ko_schwelle": 18250.3, "basispreis": 18250.3, "bezug": 0.01, "geld": 18.7,
                             "brief": 18.72, "aufschlag_pct": 3.5, "referenz_pct": 2.15, "kurs": 20123.45,
                             "richtung": "long", "typ": "turbo", "basiswert": "DAX", "emittent": "Morgan Stanley"})

    def test_mini_future_short(self):
        d = Z.aus_text("Mini Future Short auf Gold\nStrike: 2.800,00\nStop-Loss-Barriere: 2.750,00\nRatio 10:1\n"
                       "Bid 5,10 Ask 5,12\nWährung des Basiswerts: USD")
        self.assertEqual((d["typ"], d["richtung"], d["bezug"], d["basispreis"], d["ko_schwelle"], d["waehrung"]),
                         ("mini", "short", 0.1, 2800.0, 2750.0, "USD"))

    def test_nichts(self):
        self.assertEqual(Z.aus_text("Hallo Welt"), {})


def _ui_app():
    import streamlit as st
    import zertifikat_rechner_ui
    s = st.session_state
    if "zk_init" not in s:
        s.update({"zk_init": True, "zk_kurs": 20000.0, "zk_basispreis": 18000.0, "zk_bezug": 0.01, "zk_brief": 20.10,
                  "zk_geld": 20.08})
    zertifikat_rechner_ui.seite({})


class Zielkurs(unittest.TestCase):
    P = {"richtung": "long", "kurs": 25728.48, "bezug": 0.01, "brief": 25.31, "waehrung": "USD", "quanto": False,
         "fx": 1.0767}

    def test_basispreis_aus_zertifikat(self):
        b = Z.basispreis_aus_zertifikat(self.P)
        self.assertAlmostEqual(b, 25728.48 - 25.31 * 1.0767 / 0.01, places=1)
        self.assertAlmostEqual(Z.basispreis_aus_zertifikat({**self.P, "richtung": "short"}),
                               25728.48 + 25.31 * 1.0767 / 0.01, places=1)
        self.assertIsNone(Z.basispreis_aus_zertifikat({**self.P, "brief": 0}))
        self.assertIsNone(Z.basispreis_aus_zertifikat({**self.P, "fx": None}))
        self.assertIsNone(Z.basispreis_aus_zertifikat({**self.P, "brief": 500.0}))     # waere negativ

    def test_basispreis_unmoeglich(self):
        self.assertTrue(Z.basispreis_unmoeglich({**self.P, "basispreis": 28001.0}))
        self.assertFalse(Z.basispreis_unmoeglich({**self.P, "basispreis": 23000.0}))
        self.assertTrue(Z.basispreis_unmoeglich({**self.P, "richtung": "short", "basispreis": 23000.0}))
        self.assertFalse(Z.basispreis_unmoeglich({**self.P, "basispreis": 0}))


def _ui_zielkurs():
    import streamlit as st
    import zertifikat_rechner_ui
    s = st.session_state
    if "zk_init" not in s:
        s.update({"zk_init": True, "zk_kurs": 25728.48, "zk_basispreis": 28001.0, "zk_bezug": 0.01,
                  "zk_brief": 25.31, "zk_geld": 25.30, "zk_waehrung": "USD", "zk_fx": 1.0767})
    zertifikat_rechner_ui.seite({})


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def test_zielkurs_im_basispreis(self):
        at = AppTest.from_function(_ui_zielkurs, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Meintest du einen Zielkurs", " ".join(w.value for w in at.warning))
        at.button(key="zk_ziel_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(at.number_input(key="zk_ziel").value, 28001.0)
        self.assertAlmostEqual(at.number_input(key="zk_basispreis").value, 23003.35, places=1)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("Zertifikat dann", html)
        self.assertIn("45,528", html)        # 30 Tage Haltedauer (Standard)

    def test_basispreis_berechnen(self):
        at = AppTest.from_function(_ui_zielkurs, default_timeout=60).run()
        at.button(key="zk_basis_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertAlmostEqual(at.number_input(key="zk_basispreis").value, 23003.35, places=1)
        self.assertIn("berechnet", " ".join(m.value for m in at.success))

    def test_seite(self):
        at = AppTest.from_function(_ui_app, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("Zertifikat dann", html)
        self.assertIn("Knock-out-Schwelle", html)
        self.assertIn("Basiswert", html)
        at.number_input(key="zk_ziel").set_value(17600.0).run()
        self.assertIn("AUSGEKNOCKT", " ".join(m.value for m in at.markdown))

    def test_text_einfuegen(self):
        at = AppTest.from_function(_ui_leer, default_timeout=60).run()
        at.text_area(key="zk_text").set_value("Turbo Long\nBasispreis 18.000,00\nBezugsverhältnis 100:1\n"
                                              "Brief 20,10\nGeld 20,08\nKurs Basiswert 20.000,00").run()
        at.button(key="zk_text_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(at.session_state["zk_bezug"], 0.01)
        self.assertIn("Zertifikat dann", " ".join(m.value for m in at.markdown))
        self.assertTrue(any("Zinsanpassungssatz" in x.value for x in at.success))

    def test_leer(self):
        at = AppTest.from_function(_ui_leer, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("größer als 0" in i.value for i in at.info))


def _ui_leer():
    import zertifikat_rechner_ui
    zertifikat_rechner_ui.seite({})
