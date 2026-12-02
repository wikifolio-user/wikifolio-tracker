"""Tests Trading-Analyse: Verdichtung, Zeitrahmen-Analyse, Struktur, Zonen, Backtest (ohne Blick in die Zukunft,
Kosten, Stop), Positionsgroesse, Stop-Vorschlaege und die Oberflaeche."""
import datetime
import math
import unittest

import numpy as np

import trading_analyse as A

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False


def _kerzen(werte, start="2015-01-05"):
    d0 = datetime.date.fromisoformat(start)
    aus, d = [], d0
    for i, c in enumerate(werte):
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        o = werte[i - 1] if i else c
        aus.append([d.isoformat(), float(o), float(max(o, c) * 1.002), float(min(o, c) * 0.998), float(c), 1000.0])
        d += datetime.timedelta(days=1)
    return aus


def _welle(n=900, trend=0.0004, amp=0.06, periode=60):
    return [100 * math.exp(trend * i) * (1 + amp * math.sin(2 * math.pi * i / periode)) for i in range(n)]


class Kerzen(unittest.TestCase):
    def test_verdichten(self):
        k = _kerzen(list(range(100, 130)))                                   # 30 Handelstage = 6 Wochen
        w = A.verdichten(k, "W")
        self.assertEqual(len(w), 6)
        self.assertEqual(w[0][1], k[0][1])                                   # Eroeffnung = erste Tageseroeffnung
        self.assertEqual(w[0][4], k[4][4])                                   # Schluss = letzter Tag der Woche
        self.assertEqual(w[0][2], max(x[2] for x in k[:5]))
        self.assertEqual(w[0][5], 5000.0)
        m = A.verdichten(k, "M")
        self.assertEqual(len(m), 2)
        self.assertIs(A.verdichten(k, "T")[0], k[0])


class Analyse(unittest.TestCase):
    def test_aufwaerts_und_abwaerts(self):
        auf = A.analysieren(_kerzen(_welle(600, 0.001)))
        self.assertTrue(auf["ok"])
        self.assertEqual(auf["trend"], "Aufwärtstrend")
        self.assertGreater(auf["bewertung"], 0)
        ab = A.analysieren(_kerzen(_welle(600, -0.001)))
        self.assertEqual(ab["trend"], "Abwärtstrend")
        self.assertLess(ab["bewertung"], 0)
        self.assertFalse(A.analysieren(_kerzen(range(100, 120)))["ok"])
        kurz = A.analysieren(_kerzen(_welle(120, 0.001)))                    # ohne SMA 200
        self.assertIn("SMA 50", kurz["trend_text"])

    def test_struktur_und_bruch(self):
        h = np.array([10, 12, 11, 9, 11, 14, 12, 10, 12, 15, 13, 11, 10, 9.0])
        lo = h - 1
        c = h.copy()
        c[-1] = 8.5                                                          # unter dem letzten Tief
        s = A.struktur(h, lo, c, k=1)
        self.assertEqual((s["hochs"], s["tiefs"]), ("höher", "höher"))
        self.assertIn("abwärts", s["bruch"])

    def test_zonen(self):
        k = _kerzen(_welle(400, 0.0, 0.05, 40))
        o, h, lo, c = A._arrays(k)
        unten, oben = A.zonen(h, lo, c, float(np.nanmean(h - lo)))
        self.assertTrue(all(z["mitte"] < c[-1] for z in unten))
        self.assertTrue(all(z["mitte"] > c[-1] for z in oben))
        self.assertTrue(unten or oben)

    def test_gesamtbild(self):
        an = A.alle_zeitrahmen(_kerzen(_welle(1500, 0.0008)))
        self.assertEqual(set(an), {"T", "W", "M"})
        text, s = A.gesamtbild(an)
        self.assertGreater(s, 0)
        self.assertIn("positiv", text.lower())
        self.assertEqual(A.gesamtbild({"T": {"ok": False}})[0], "keine Analyse möglich")


class Backtest(unittest.TestCase):
    def test_kein_blick_in_die_zukunft(self):
        k = _kerzen(_welle(800, 0.0005))
        b = A.backtest(k, "kurs_sma", 0.0, None)
        sig = A.signale(k, "kurs_sma")
        idx = {x[0]: i for i, x in enumerate(k)}
        for t in b["trades"]:
            i = idx[t["von"]]
            self.assertTrue(sig[i - 1])                                      # Signal am Vortag
            self.assertAlmostEqual(t["einstieg"], k[i][1])                   # Kauf zur Eroeffnung
        # Aenderung der Zukunft aendert fruehere Entscheidungen nicht
        k2 = k[:600] + [[x[0], x[1] * 3, x[2] * 3, x[3] * 3, x[4] * 3, x[5]] for x in k[600:]]
        b2 = A.backtest(k2, "kurs_sma", 0.0, None)
        frueh = [t for t in b["trades"] if t["bis"] < k[599][0]]
        self.assertEqual(frueh, [t for t in b2["trades"] if t["bis"] < k[599][0]])

    def test_kosten_stop_und_halten(self):
        k = _kerzen(_welle(800, 0.0005, 0.08, 50))
        ohne = A.backtest(k, "macd", 0.0, None)
        mit = A.backtest(k, "macd", 0.002, None)
        self.assertLess(mit["strategie"]["gesamt"], ohne["strategie"]["gesamt"])
        # Einbruch im Tagesverlauf 3 Tage nach dem ersten Einstieg: Stop 5 % greift genau zum Stoppkurs
        erster = A.backtest(k, "kurs_sma", 0.0, None)["trades"][0]
        i = next(j for j, x in enumerate(k) if x[0] == erster["von"])
        k2 = [list(x) for x in k]
        k2[i + 3][3] = erster["einstieg"] * 0.9
        stop = A.backtest(k2, "kurs_sma", 0.0, 0.05)["trades"][0]
        self.assertEqual((stop["grund"], stop["bis"]), ("Stop-Loss", k[i + 3][0]))
        self.assertAlmostEqual(stop["ergebnis"], -0.05, places=6)
        # Luecke unter den Stop: Ausfuehrung zur (schlechteren) Eroeffnung
        k2[i + 3][1] = erster["einstieg"] * 0.92
        luecke = A.backtest(k2, "kurs_sma", 0.0, 0.05)["trades"][0]
        self.assertAlmostEqual(luecke["ergebnis"], -0.08, places=6)
        hh = A.backtest(k, "sma_kreuz", 0.0, None, start=k[300][0])
        self.assertAlmostEqual(hh["halten"]["gesamt"], k[-1][4] / k[300][1] - 1, places=6)
        self.assertEqual(hh["von"], k[300][0])
        self.assertFalse(A.backtest(k, "macd", start="2099-01-01")["ok"])
        with self.assertRaises(ValueError):
            A.signale(k, "unbekannt")

    def test_kennzahlen(self):
        kz = A.kennzahlen([1.0, 1.1, 0.99, 1.2], [{"grund": "Signal aus", "ergebnis": 0.1},
                                                {"grund": "Signal aus", "ergebnis": -0.05}])
        self.assertAlmostEqual(kz["gesamt"], 0.2)
        self.assertAlmostEqual(kz["max_dd"], 0.99 / 1.1 - 1)
        self.assertEqual(kz["trefferquote"], 0.5)


class Position(unittest.TestCase):
    def test_long_short_und_grenzen(self):
        p = A.positionsgroesse(10000, 1, 100, 95)
        self.assertEqual((p["richtung"], p["stueck"]), ("long", 20))
        self.assertEqual(p["risiko"], 100)
        self.assertEqual([z["kurs"] for z in p["ziele"]], [105, 110, 115])
        s = A.positionsgroesse(10000, 1, 100, 104)
        self.assertEqual((s["richtung"], s["stueck"]), ("short", 25))
        self.assertEqual(s["ziele"][0]["kurs"], 96)
        dax = A.positionsgroesse(10000, 1, 24000, 23500)
        self.assertEqual(dax["stueck"], 0)
        self.assertIn("nicht handelbar", dax["hinweis"])
        gross = A.positionsgroesse(10000, 5, 100, 99.9)
        self.assertIn("Hebel", gross["hinweis"])
        self.assertFalse(A.positionsgroesse(10000, 1, 100, 100)["ok"])

    def test_stop_vorschlaege(self):
        an = A.analysieren(_kerzen(_welle(600, 0.0008)))
        v = A.stop_vorschlaege(an, an["kurs"])
        self.assertTrue(v)
        self.assertTrue(all(0 < x < an["kurs"] for _, x in v))
        self.assertEqual(A.stop_vorschlaege({"ok": False}, 100), [])


class _Antwort:
    def __init__(self, d, code=200):
        self._d, self.status_code = d, code

    def json(self):
        return self._d


def _fake_get(url, params=None, headers=None, timeout=None):
    if "search" in url:
        return _Antwort({"quotes": [{"symbol": "AAPL", "shortname": "Apple Inc.", "exchDisp": "NASDAQ",
                                     "typeDisp": "Aktie"}]})
    k = _kerzen(_welle(1200, 0.0006), start="2022-01-03")
    ts = [int(datetime.datetime.fromisoformat(x[0] + "T15:00:00+00:00").timestamp()) for x in k]
    return _Antwort({"chart": {"result": [{"meta": {"exchangeTimezoneName": "UTC", "instrumentType": "INDEX",
                                                     "currency": "EUR"}, "timestamp": ts,
                                            "indicators": {"quote": [{"open": [x[1] for x in k],
                                                                      "high": [x[2] for x in k],
                                                                      "low": [x[3] for x in k],
                                                                      "close": [x[4] for x in k],
                                                                      "volume": [x[5] for x in k]}]}}]}})


def _app():
    import test_trading_analyse as T
    import trading_analyse_ui
    trading_analyse_ui.seite({"get": T._fake_get})


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert - laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)")
class Oberflaeche(unittest.TestCase):
    def test_bereiche_suche_backtest_position(self):
        at = AppTest.from_function(_app, default_timeout=90).run()
        self.assertFalse(at.exception)
        t = " ".join(x.value for x in at.markdown)
        self.assertIn("DAX 40", t)
        self.assertIn("Gesamtbild", t)
        at.segmented_control(key="ta_schnell").set_value("BTC-USD").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["ta_sym"], "BTC-USD")
        at.text_input(key="ta_suche").set_value("Apple").run()
        at.button(key="ta_suche_btn").click().run()
        at.button(key="ta_treffer_ok").click().run()
        self.assertEqual(at.session_state["ta_sym"], "AAPL")
        at.segmented_control(key="ta_teil").set_value("Strategie-Backtest").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Kaufen &amp; Halten" in x.value or "Kaufen & Halten" in x.value for x in at.markdown))
        at.selectbox(key="ta_strat").set_value("kombi").run()
        at.number_input(key="ta_stop").set_value(5.0).run()
        self.assertFalse(at.exception)
        at.segmented_control(key="ta_teil").set_value("Positionsgröße").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Stückzahl" in x.value for x in at.markdown))
        at.segmented_control(key="ta_stop_vor").set_value("2 × ATR (14)").run()
        self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
