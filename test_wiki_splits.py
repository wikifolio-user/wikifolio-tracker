"""Tests fuer die Split-Erkennung ueber Yahoo (wiki_splits) - ohne Netz."""
import datetime
import unittest

import wiki_idee as WI
import wiki_splits as WS

D = datetime.date


def _ts(d):
    return int(datetime.datetime.combine(d, datetime.time(13, 30), datetime.timezone.utc).timestamp())


class _R:
    def __init__(self, daten, status=200):
        self._d, self.status_code = daten, status

    def json(self):
        return self._d


def get_mit(splits):
    def get(url, params=None, headers=None, timeout=None):
        assert params["events"] == "splits"
        ev = {str(_ts(d)): {"date": _ts(d), "numerator": z, "denominator": n} for d, z, n in splits}
        return _R({"chart": {"result": [{"meta": {"gmtoffset": 0}, "events": {"splits": ev}}]}})
    return get


DEPOT = {"stand": "2026-03-01", "positionen": {
    "X": {"id": "X", "art": "aktie", "name": "Drei-Zwei AG", "kurs": 90.0, "stueck": 10},
    "Y": {"id": "Y", "art": "aktie", "name": "Zehn AG", "kurs": 1000.0, "stueck": 3}}}


class Splits(unittest.TestCase):
    def test_abrufen_nur_nach_stand(self):
        get = get_mit([(D(2026, 2, 20), 2, 1), (D(2026, 3, 10), 3, 2)])
        self.assertEqual(WS.abrufen("X", D(2026, 3, 1), D(2026, 6, 1), get), [(D(2026, 3, 10), 1.5)])

    def test_fehler_meldet_nichts(self):
        def kaputt(*a, **k):
            raise TimeoutError()
        self.assertEqual(WS.abrufen("X", D(2026, 3, 1), D(2026, 6, 1), kaputt), [])
        self.assertEqual(WS.abrufen("X", D(2026, 3, 1), D(2026, 6, 1), lambda *a, **k: _R({}, 404)), [])

    def test_drei_zu_zwei_wird_jetzt_erkannt(self):
        self.assertEqual(WI.split_verdacht(DEPOT, {"X": 60.0}), [])             # Kursgrenze allein: nichts
        m = WS.meldungen(DEPOT, {"X": [(D(2026, 3, 10), 1.5)], "Y": [(D(2026, 4, 1), 10.0)]})
        x = next(e for e in m if e["id"] == "X")
        self.assertEqual((x["verhaeltnis"], x["stueck"], x["stueck_neu"], x["tag"]), ("3:2", 10, 15, "2026-03-10"))
        y = next(e for e in m if e["id"] == "Y")
        self.assertEqual((y["verhaeltnis"], y["stueck_neu"]), ("10:1", 30))

    def test_reverse_split_und_zusammenfuehren(self):
        m = WS.meldungen(DEPOT, {"Y": [(D(2026, 4, 1), 0.1)]})
        self.assertEqual((m[0]["verhaeltnis"], m[0]["stueck_neu"]), ("1:10", 0))
        verdacht = WI.split_verdacht(DEPOT, {"Y": 10000.0, "X": 30.0})
        alle = WS.zusammenfuehren(verdacht, m)
        self.assertEqual(sorted(e["id"] for e in alle), ["X", "Y"])
        self.assertEqual(next(e for e in alle if e["id"] == "Y")["quelle"], "yahoo")   # Yahoo hat Vorrang

    def test_seit(self):
        self.assertEqual(WS.seit(DEPOT), D(2026, 3, 1))
        self.assertEqual(WS.seit({"start": "2026-01-05"}), D(2026, 1, 5))
        self.assertIsNone(WS.seit({}))


if __name__ == "__main__":
    unittest.main()
