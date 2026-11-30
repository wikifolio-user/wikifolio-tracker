"""Tests ASIO Etappe 2: Muster-Statistik, Unabhaengigkeit, Signifikanz, Drift, Ursachen, Kalibrierung."""
import random
import unittest

import ti_asio as ASIO
import ti_asio_analyse as X


def _fall(tag, netto, eb="1d", r="long", idx="^NDX", trend="über SMA 200", vix=18.0, staerke=0.2, gruende=None,
          stunde=None, p_erst=None, mfe=None):
    kerze = tag if eb == "1d" else f"{tag}T{stunde or '11:00'}"
    band = ASIO.BAND[eb]
    f = {"index": idx, "ebene": eb, "richtung": r, "kerze": kerze, "netto": netto, "trend": trend, "vix": vix,
         "staerke": staerke, "gruende": gruende or ["L_rsi", "L_ema"], "mfe": mfe if mfe is not None else max(netto, 0)}
    f["klasse"] = ASIO.klasse(eb, netto, f["mfe"])
    f[f"p{ASIO.PRUEFPUNKTE[eb][0]}"] = p_erst if p_erst is not None else netto / 2
    _ = band
    return f


def _tage(n, start=2000):
    import datetime
    d0 = datetime.date(start, 1, 3)
    return [(d0 + datetime.timedelta(days=30 * i)).isoformat() for i in range(n)]


class Statistik(unittest.TestCase):
    def test_unabhaengigkeit(self):
        # 3 Trigger innerhalb von 28 Tagen = eine Marktbewegung
        f = [_fall("2020-01-02", 0.02), _fall("2020-01-05", 0.02), _fall("2020-01-20", 0.02), _fall("2020-03-01", -0.02)]
        k = X.kennzahlen(X.cluster_markieren(f))
        self.assertEqual((k["n"], k["n_eff"]), (4, 2))
        self.assertTrue(k["klein"])

    def test_signifikanz_und_bh(self):
        random.seed(1)
        gut = [_fall(t, 0.02 + random.uniform(-0.01, 0.01), gruende=["L_spring"]) for t in _tage(60)]
        zufall = [_fall(t, random.uniform(-0.02, 0.02), r="short", gruende=["S_rsi"]) for t in _tage(60)]
        z = {g["gruppe"]: g for g in X.gruppen(gut + zufall, "grund")}
        self.assertEqual(z[("^NDX", "1d", "long")]["bewertung"], "belegt positiv")
        self.assertNotEqual(z[("^NDX", "1d", "short")]["bewertung"], "belegt positiv")
        self.assertEqual(X.bh([0.001, 0.5, 0.04]), [True, False, True])        # 0,04 <= 0,1 * 2/3
        self.assertEqual(X.bh([0.001, 0.5, 0.09]), [True, False, False])
        self.assertIsNone(z[("^NDX", "1d", "long")]["pf"])                   # keine Verluste -> PF unbestimmt
        self.assertEqual(z[("^NDX", "1d", "long")]["serie"], 0)
        lo, hi = z[("^NDX", "1d", "long")]["quote_ki"]
        self.assertTrue(0 <= lo <= hi <= 1)

    def test_drift(self):
        alt = [_fall(t, 0.02) for t in _tage(40, 2000)]
        neu = [_fall(t, -0.02 + 0.001 * (i % 3)) for i, t in enumerate(_tage(25, 2024))]
        d = X.drift(X.cluster_markieren(alt + neu))
        self.assertEqual(d["status"], "verschlechtert")
        self.assertEqual(X.drift(X.cluster_markieren(alt[:5]))["status"], "zu wenig Daten")
        jv = X.jahresverlauf(alt + neu)
        self.assertEqual(jv[0]["jahr"], "2000")


class Ursachen(unittest.TestCase):
    def test_systematisch_vs_zufall(self):
        mit = [_fall(t, -0.02 if i % 4 else 0.02, trend="unter SMA 200") for i, t in enumerate(_tage(80, 1990))]
        ohne = [_fall(t, 0.02 if i % 4 else -0.02) for i, t in enumerate(_tage(80, 2000))]
        u = {x["merkmal"]: x for x in X.ursachen(mit + ohne)}
        self.assertTrue(u["gegen_trend"]["systematisch"])
        self.assertGreater(u["gegen_trend"]["fehlquote_mit"], u["gegen_trend"]["fehlquote_ohne"])
        self.assertNotIn("sofort_gegen", u)                          # Verlaufsmuster, keine Ursache
        vm = X.verlaufsmuster([_fall(t, -0.02, p_erst=-0.01) for t in _tage(5)])
        self.assertEqual(vm[0]["merkmal"], "sofort_gegen")
        self.assertEqual(vm[0]["anteil"], 1.0)

    def test_merkmale_intraday(self):
        f = _fall("2024-05-02", -0.001, eb="15m", idx="^GDAXI", stunde="09:15", gruende=["L_rsi"], vix=30)
        m = X.merkmale(f)
        self.assertTrue({"eroeffnung", "einzeln", "vix_hoch"} <= m)
        self.assertNotIn("gegen_trend", m)


class Kalibrierung(unittest.TestCase):
    def test_staerke(self):
        st = [0.1 + 0.001 * i for i in range(120)]
        f = [_fall(t, 0.001 + s * 0.05, staerke=s) for t, s in zip(_tage(120, 1990), st)]
        k = X.kalibrierung(f)
        self.assertEqual(k[0]["aussage"], "stärker = besser")
        flach = [_fall(t, 0.001 * (i % 5 - 2), staerke=s) for i, (t, s) in enumerate(zip(_tage(120, 1990), st))]
        self.assertEqual(X.kalibrierung(flach)[0]["aussage"], "kein belegter Unterschied")


class Regime(unittest.TestCase):
    def test_nur_bekannte_werte(self):
        tages = {"^NDX": [[f"2020-{m:02d}-{d:02d}", 1, 1, 1, 100 + i, 0] for i, (m, d) in
                          enumerate([(m, d) for m in range(1, 12) for d in (1, 10, 20)] * 1)]}
        tages["^NDX"] = [[f"2019-12-{d:02d}", 1, 1, 1, 50.0, 0] for d in range(1, 31)] * 7 + tages["^NDX"]
        tages["^NDX"].sort(key=lambda x: x[0])
        vix = [["2020-05-01", 0, 0, 0, 20.0, 0], ["2020-05-10", 0, 0, 0, 40.0, 0]]
        f = [{"index": "^NDX", "ebene": "15m", "kerze": "2020-05-10T10:00"},
             {"index": "^NDX", "ebene": "1d", "kerze": "2020-05-10"}]
        X.regime_ergaenzen(f, tages, vix)
        self.assertEqual(f[0]["vix"], 20.0)                           # intraday: VIX vom Vortag, nicht vom 10.
        self.assertEqual(f[1]["vix"], 20.0)
        self.assertIn(f[0]["trend"], ("über SMA 200", "unter SMA 200"))

    def test_echte_rekonstruktion(self):
        d = ASIO.rekonstruktion_laden()
        if not d:
            self.skipTest("keine Rekonstruktion")
        f = X.faelle_sammeln(d)
        self.assertGreater(len(f), 5000)
        self.assertTrue(all(x.get("trend") for x in f[:100]))
        g = X.gruppen(f, "grund")
        self.assertEqual(len(g), 20)                                  # 2 Indizes x 5 Ebenen x 2 Richtungen


if __name__ == "__main__":
    unittest.main()
