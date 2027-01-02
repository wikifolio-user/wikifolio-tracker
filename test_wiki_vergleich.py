"""Tests fuer die Vergleichslinie des KI_Invest_System (wiki_vergleich) - ohne Netz."""
import datetime
import unittest

import wiki_vergleich as WV

D = datetime.date


def _antwort(paare, gmtoffset=3600):
    ts = [int(datetime.datetime.combine(d, datetime.time(9), datetime.timezone.utc).timestamp()) for d, _ in paare]
    return {"chart": {"result": [{"meta": {"gmtoffset": gmtoffset}, "timestamp": ts,
                                  "indicators": {"quote": [{"close": [c for _, c in paare]}]}}]}}


class _R:
    def __init__(self, daten, status=200):
        self._d, self.status_code = daten, status

    def json(self):
        return self._d


class Vergleich(unittest.TestCase):
    def test_schlusskurse_ueberspringt_luecken(self):
        k = WV.schlusskurse(_antwort([(D(2026, 12, 1), 10.0), (D(2026, 12, 2), None), (D(2026, 12, 3), 11.0)]))
        self.assertEqual(k, [(D(2026, 12, 1), 10.0), (D(2026, 12, 3), 11.0)])

    def test_skalieren_basis_am_oder_vor_dem_start(self):
        k = [(D(2026, 12, 4), 50.0), (D(2026, 12, 7), 55.0), (D(2026, 12, 8), 60.0)]
        # Start am Sonntag: Basis = Freitagsschluss
        l = WV.skalieren(k, D(2026, 12, 6), 100000)
        self.assertEqual(l[0], (D(2026, 12, 6), 100000.0))
        self.assertAlmostEqual(l[-1][1], 120000.0)
        self.assertIsNone(WV.skalieren(k, D(2026, 12, 1), 100000))

    def test_max_rueckgang(self):
        self.assertAlmostEqual(WV.max_rueckgang([100, 120, 90, 130, 117]), -25.0)
        self.assertEqual(WV.max_rueckgang([100, 110, 120]), 0.0)
        self.assertEqual(WV.max_rueckgang([]), 0.0)

    def test_kennzahlen_vergleich_nur_bis_letztem_depottag(self):
        depot = [(D(2026, 12, 1), 100000.0), (D(2026, 12, 10), 105000.0)]
        linie = [(D(2026, 12, 1), 100000.0), (D(2026, 12, 5), 90000.0), (D(2026, 12, 10), 102000.0),
                 (D(2026, 12, 20), 150000.0)]
        kz = WV.kennzahlen(depot, linie, 100000)
        self.assertAlmostEqual(kz["depot_pct"], 5.0)
        self.assertAlmostEqual(kz["vergleich_pct"], 2.0)
        self.assertAlmostEqual(kz["vorsprung_pp"], 3.0)
        self.assertAlmostEqual(kz["vergleich_dd"], -10.0)
        self.assertEqual(kz["vergleich_bis"], D(2026, 12, 10))
        self.assertIsNone(WV.kennzahlen([], linie, 100000))

    def test_depot_punkte(self):
        depot = {"start": "2026-12-01", "startkapital": 100000,
                 "historie": [["2026-12-01", 99980.5], ["2026-12-15", "kaputt"], ["2026-12-20", 101000]]}
        p = WV.depot_punkte(depot, 102000, D(2026, 12, 30))
        self.assertEqual(p, [(D(2026, 12, 1), 99980.5), (D(2026, 12, 20), 101000.0), (D(2026, 12, 30), 102000.0)])

    def test_abrufen_fehler_und_erfolg(self):
        paare = [(D(2026, 11, 25), 10.0), (D(2026, 12, 2), 11.0)]
        k, f = WV.abrufen("X", D(2026, 12, 1), lambda *a, **kw: _R(_antwort(paare)), heute=D(2026, 12, 3))
        self.assertIsNone(f)
        self.assertEqual(len(k), 2)

        def kaputt(*a, **kw):
            raise TimeoutError()
        self.assertEqual(WV.abrufen("X", D(2026, 12, 1), kaputt), ([], "TimeoutError"))
        self.assertEqual(WV.abrufen("X", D(2026, 12, 1), lambda *a, **kw: _R({}, 404))[1], "HTTP 404")

    def test_standard_mit_dividenden(self):
        self.assertIn(WV.STANDARD, WV.VERGLEICHE)
        self.assertTrue(WV.VERGLEICHE[WV.STANDARD][1])      # das Modelldepot bucht Dividenden


if __name__ == "__main__":
    unittest.main()
