"""Tests fuer investitionsrechner.py (Kauf, Entnahme durch Verkauf, Steuer, Zinseszins, Loeser, Link)."""
import datetime
import unittest

import investitionsrechner as I

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:          # CI-Lauf ohne Streamlit
    OBERFLAECHE = False

START = "2027-01-01"


def p_(**kw):
    pos = kw.pop("positionen", None) or [{"name": "A", "wkn": "AAA111", "kurs": 100.0, "anteil": 100,
                                          "steigerung": 8.0}]
    basis = {"kapital": 100_000, "ganze": False, "entnahme": 0, "jahre": 10, "start": START, "positionen": pos}
    basis.update(kw)
    return I.bereinigen(basis)


class Eingaben(unittest.TestCase):
    def test_bereinigen_grenzen(self):
        p = I.bereinigen({"kapital": "-5", "jahre": 999, "entnahme": "abc", "start": "kaputt",
                          "positionen": [{"anteil": 150, "steigerung": -90, "teilfreistellung": 20}, "x"]})
        self.assertEqual(p["kapital"], 0)
        self.assertEqual(p["jahre"], I.MAX_JAHRE)
        self.assertEqual(p["entnahme"], I.STANDARD["entnahme"])
        self.assertEqual(p["start"], "")
        self.assertEqual(len(p["positionen"]), 1)
        self.assertEqual(p["positionen"][0]["anteil"], 100)
        self.assertEqual(p["positionen"][0]["steigerung"], -50)
        self.assertEqual(p["positionen"][0]["teilfreistellung"], 0)

    def test_pruefen(self):
        self.assertEqual(I.pruefen(p_()), [])
        f = I.pruefen(p_(positionen=[{"name": "A", "kurs": 0, "anteil": 60}]))
        self.assertTrue(any("Kein Kurs" in x for x in f))
        self.assertTrue(any("100 %" in x for x in f))
        self.assertTrue(I.pruefen(p_(kapital=0, positionen=[])))


class Kauf(unittest.TestCase):
    def test_ganze_stueck_und_rest(self):
        p = p_(kapital=10_000, ganze=True, gebuehr_fix=5, gebuehr_pct=0.25,
               positionen=[{"kurs": 333.0, "anteil": 60}, {"kurs": 47.5, "anteil": 40}])
        pos, rest = I.kauf(p)
        # 6000 - 5 = 5995 / 1.0025 / 333 = 17,96 -> 17 Stueck
        self.assertEqual(pos[0]["stueck"], 17)
        self.assertAlmostEqual(pos[0]["kosten"], 17 * 333 * 1.0025 + 5, places=6)
        self.assertEqual(pos[1]["stueck"], 83)          # (4000-5)/1.0025/47.5 = 83,9
        self.assertAlmostEqual(rest, 10_000 - pos[0]["kosten"] - pos[1]["kosten"], places=6)
        self.assertGreater(rest, 0)
        self.assertAlmostEqual(pos[0]["einstand"], pos[0]["kosten"] / 17)

    def test_bruchstuecke_ohne_rest(self):
        pos, rest = I.kauf(p_())
        self.assertAlmostEqual(pos[0]["stueck"], 1000.0)
        self.assertAlmostEqual(rest, 0.0)


class Simulation(unittest.TestCase):
    def test_zinseszins_ohne_entnahme(self):
        r = I.simulieren(p_())
        self.assertAlmostEqual(r["endwert"], 100_000 * 1.08 ** 10, places=2)
        self.assertEqual(r["ampel"], I.GRUEN)
        self.assertEqual(len(r["jahre"]), 10)
        self.assertAlmostEqual(r["jahre"][0]["ende"], 108_000, places=2)
        self.assertEqual(r["monate"][0]["datum"], datetime.date(2027, 2, 1))

    def test_entnahme_unter_zuwachs_kapital_waechst(self):
        r = I.simulieren(p_(entnahme=400))
        self.assertEqual(r["ampel"], I.GRUEN)
        self.assertAlmostEqual(r["summe_entnahme"], 400 * 120, places=4)
        self.assertGreater(r["endwert"], 100_000)
        self.assertLess(r["monate"][-1]["stueck"][0], 1000)        # Stueck werden verkauft

    def test_entnahme_ueber_zuwachs_schrumpft(self):
        r = I.simulieren(p_(entnahme=800))
        self.assertEqual(r["ampel"], I.GELB)
        self.assertLess(r["endwert"], 100_000)
        self.assertEqual(r["erster_rueckgang"], 1)

    def test_kapital_aufgebraucht(self):
        r = I.simulieren(p_(entnahme=2000, jahre=10, positionen=[{"kurs": 10, "anteil": 100, "steigerung": 0}]))
        self.assertEqual(r["ampel"], I.ROT)
        self.assertEqual(r["leer_monat"], 51)                       # 100.000 / 2.000 = 50 volle Monate
        self.assertAlmostEqual(r["summe_entnahme"], 100_000, places=4)
        self.assertFalse(r["jahre"][4]["gedeckt"])

    def test_entnahme_start_spaeter(self):
        r = I.simulieren(p_(entnahme=500, entnahme_start=13))
        self.assertEqual(r["jahre"][0]["entnahme"], 0)
        self.assertAlmostEqual(r["jahre"][1]["entnahme"], 6000, places=4)

    def test_ganze_stueck_ueberschuss_bleibt_im_konto(self):
        p = p_(ganze=True, entnahme=150, jahre=1, positionen=[{"kurs": 1000, "anteil": 100, "steigerung": 0}])
        r = I.simulieren(p)
        m1 = r["monate"][0]
        self.assertEqual(m1["stueck"][0], 99)                       # ein ganzes Stueck verkauft
        self.assertAlmostEqual(m1["cash"], 850)
        self.assertEqual(r["monate"][1]["stueck"][0], 99)           # Monat 2 aus dem Konto
        self.assertAlmostEqual(r["summe_entnahme"], 1800)
        self.assertAlmostEqual(r["endwert"], 100_000 - 1800)

    def test_ganze_stueck_kein_haengen_bei_restbetrag(self):
        # krumme Kurse und Steuer erzeugen Rundungsreste - die Rechnung muss enden und alles decken
        p = p_(ganze=True, steuer=True, entnahme=333.33, jahre=30, positionen=[
            {"kurs": 7.3, "anteil": 50, "steigerung": 9.1}, {"kurs": 1234.567, "anteil": 50, "steigerung": 3.3}])
        r = I.simulieren(p)
        self.assertIsNone(r["leer_monat"])
        self.assertAlmostEqual(r["summe_entnahme"], 333.33 * 360, delta=0.01 * 360)
        self.assertIsNotNone(I.max_entnahme(p))

    def test_mehrere_positionen_gewicht_bleibt(self):
        p = p_(entnahme=300, positionen=[{"kurs": 50, "anteil": 70, "steigerung": 6},
                                         {"kurs": 200, "anteil": 30, "steigerung": 6}])
        r = I.simulieren(p)
        m = r["monate"][-1]
        w = [s * k for s, k in zip(m["stueck"], m["kurse"])]
        self.assertAlmostEqual(w[0] / sum(w), 0.7, places=6)


class Steuer(unittest.TestCase):
    def test_ohne_gewinn_keine_steuer(self):
        r = I.simulieren(p_(steuer=True, entnahme=500, positionen=[{"kurs": 10, "anteil": 100, "steigerung": 0}]))
        self.assertEqual(r["summe_steuer"], 0)

    def test_netto_entnahme_mit_steuer(self):
        # Kurs verdoppelt sich sofort (ueber Steigerung nicht moeglich) - daher Einstand niedrig setzen:
        p = p_(steuer=True, pauschbetrag=0, entnahme=1000, jahre=1,
               positionen=[{"kurs": 100, "anteil": 100, "steigerung": 100}])
        r = I.simulieren(p)
        self.assertAlmostEqual(r["summe_entnahme"], 12_000, places=4)   # netto voll ausgezahlt
        self.assertGreater(r["summe_steuer"], 0)
        self.assertAlmostEqual(r["summe_verkauf"] - r["summe_steuer"], 12_000, places=4)

    def test_pauschbetrag_deckt(self):
        p = p_(steuer=True, entnahme=1000, jahre=1, positionen=[{"kurs": 100, "anteil": 100, "steigerung": 10}])
        r = I.simulieren(p)
        self.assertEqual(r["summe_steuer"], 0)          # Gewinnanteil im ersten Jahr < 1.000 EUR

    def test_teilfreistellung_senkt_steuer(self):
        def steuer(tf):
            return I.simulieren(p_(steuer=True, pauschbetrag=0, entnahme=2000, jahre=5, positionen=[
                {"kurs": 100, "anteil": 100, "steigerung": 15, "teilfreistellung": tf}]))["summe_steuer"]
        self.assertLess(steuer(30), steuer(0))

    def test_versteuern_verlusttopf(self):
        st_, frei, topf = I._versteuern(-500, 1000, 0, 0.25)
        self.assertEqual((st_, frei, topf), (0.0, 1000, 500))
        st_, frei, topf = I._versteuern(2000, 1000, 500, 0.25)
        self.assertAlmostEqual(st_, 500 * 0.25)
        self.assertEqual((frei, topf), (0, 0))

    def test_brutto_fuer_netto(self):
        g = I._brutto_fuer_netto(1000, 0.5, 0, 0.25)
        self.assertAlmostEqual(g - 0.5 * g * 0.25, 1000)
        self.assertEqual(I._brutto_fuer_netto(1000, 0.5, 600, 0.25), 1000)


class Loeser(unittest.TestCase):
    def test_max_entnahme_kapitalerhalt(self):
        p = p_()
        e = I.max_entnahme(p)
        # monatlicher Zuwachs bei 8 % p. a.: 100.000 * (1,08^(1/12) - 1) = 643,40
        self.assertAlmostEqual(e, 100_000 * (1.08 ** (1 / 12) - 1), delta=0.02)
        self.assertGreaterEqual(I.simulieren(p, entnahme=e)["endwert"], 100_000 - 0.01)
        self.assertAlmostEqual(I.monatszuwachs_start(p), 643.40, delta=0.01)

    def test_max_entnahme_ziel(self):
        p = p_()
        e0 = I.max_entnahme(p, ziel=0)
        e1 = I.max_entnahme(p, ziel=150_000)
        self.assertGreater(e0, I.max_entnahme(p))
        self.assertLess(e1, I.max_entnahme(p))
        self.assertIsNone(I.max_entnahme(p, ziel=10_000_000))

    def test_noetige_steigerung(self):
        p = p_(entnahme=500)
        d, gew = I.noetige_steigerung(p, 200_000)
        r = I.simulieren(p, steigerung_plus=d)
        self.assertGreaterEqual(r["endwert"], 200_000 - 0.01)
        self.assertAlmostEqual(gew, 8 + d, places=2)

    def test_noetiges_kapital(self):
        p = p_(entnahme=500)
        k = I.noetiges_kapital(p, 250_000)
        self.assertGreaterEqual(I.simulieren(p, kapital=k)["endwert"], 250_000 - 0.01)
        self.assertLess(I.simulieren(p, kapital=k - 50)["endwert"], 250_000)


class Speichern(unittest.TestCase):
    def test_link_hin_und_zurueck(self):
        p = p_(steuer=True, entnahme=750.5, positionen=[{"name": "Ö-Test", "wkn": "LS9V6P", "kurs": 203.4,
                                                          "anteil": 100, "steigerung": 9.5, "teilfreistellung": 30}])
        self.assertEqual(I.aus_link(I.in_link(p)), p)
        self.assertIsNone(I.aus_link("%%%kaputt"))
        self.assertIsNone(I.aus_link("bnVsbA"))          # "null"

    def test_szenarien(self):
        d = I.szenario_setzen(None, "Plan A", p_(), "2027-01-01")
        d = I.szenario_setzen(d, "Plan B", p_(entnahme=100), "2027-01-02")
        d = I.szenario_setzen(d, "Plan A", p_(entnahme=200), "2027-01-03")
        self.assertEqual([s["name"] for s in d["szenarien"]], ["Plan A", "Plan B"])
        self.assertEqual(d["szenarien"][0]["p"]["entnahme"], 200)
        self.assertEqual([s["name"] for s in I.szenario_entfernen(d, "Plan A")["szenarien"]], ["Plan B"])
        self.assertEqual(I.szenarien_bereinigen("x"), I.leer())


def _ui_app():
    """Investitionsrechner mit erfundenem Testkurs (keine Kursquelle, kein Speicher)."""
    import streamlit as st

    import investitionsrechner_ui

    st.session_state.setdefault("ir_p", {"kapital": 50_000, "entnahme": 300, "jahre": 15, "ziel": 80_000,
                                         "positionen": [{"name": "Test-wikifolio", "wkn": "LS9TST",
                                                         "instrument_id": "1", "kurs": 120.0, "anteil": 100,
                                                         "steigerung": 7}]})
    investitionsrechner_ui.seite({"suche": lambda q: [], "live_kurs": lambda iid: 120.0, "historie": None,
                                  "lesen": lambda p, d: d, "aktualisiere": None, "pfad": "x", "speichern": False,
                                  "app_url": "https://beispiel.invalid"})


@unittest.skipUnless(OBERFLAECHE, "Streamlit fehlt")
class Oberflaeche(unittest.TestCase):
    def test_rechnet_und_zeigt_ampel(self):
        at = AppTest.from_function(_ui_app, default_timeout=90)
        at.run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("ir-ampel", html)
        self.assertGreaterEqual(len(at.dataframe), 2)

    def test_steuer_und_speichern(self):
        at = AppTest.from_function(_ui_app, default_timeout=90)
        at.run()
        at.checkbox(key="ir_steuer").check().run()
        self.assertFalse(at.exception, at.exception)
        at.text_input(key="ir_sz_name").input("Plan A").run()
        at.button(key="ir_sz_speichern").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(len(at.session_state["ir_szenarien_lokal"]["szenarien"]), 1)


if __name__ == "__main__":
    unittest.main()
