"""Tests fuer die Signal-Spalte (aktien_signal) - ohne Netz."""
import datetime
import unittest
from zoneinfo import ZoneInfo

import aktien_signal as AS

BERLIN = ZoneInfo("Europe/Berlin")


def _antwort(tage, start=100.0, schritt=0.3, tz="Europe/Berlin", ende=None):
    """Yahoo-aehnliche Chart-Antwort: ein Kurs je Werktag (09:00 Ortszeit)."""
    z = ZoneInfo(tz)
    ts, o, h, lo, c = [], [], [], [], []
    k = start
    for d in tage:
        t = datetime.datetime.combine(d, datetime.time(9, 0), z)
        ts.append(int(t.timestamp()))
        o.append(k)
        k = max(1.0, k + schritt)
        c.append(k)
        h.append(max(o[-1], k) * 1.01)
        lo.append(min(o[-1], k) * 0.99)
    meta = {"exchangeTimezoneName": tz}
    if ende:
        meta["currentTradingPeriod"] = {"regular": {"end": int(ende.timestamp())}}
    return {"chart": {"result": [{"meta": meta, "timestamp": ts,
                                  "indicators": {"quote": [{"open": o, "high": h, "low": lo, "close": c}]}}]}}


def _werktage(bis, n):
    aus, d = [], bis
    while len(aus) < n:
        if d.weekday() < 5:
            aus.append(d)
        d -= datetime.timedelta(days=1)
    return list(reversed(aus))


class _Antwort:
    def __init__(self, daten, status=200):
        self._d, self.status_code = daten, status

    def json(self):
        return self._d


class Kerzen(unittest.TestCase):
    def test_laufende_tageskerze_zaehlt_nicht(self):
        heute = datetime.date(2026, 12, 29)          # Dienstag
        tage = _werktage(heute, 300)
        ende = datetime.datetime.combine(heute, datetime.time(17, 30), BERLIN)
        mittag = datetime.datetime.combine(heute, datetime.time(12, 0), BERLIN)
        k, _, _ = AS.tageskerzen(_antwort(tage, ende=ende), mittag)
        self.assertEqual(k[-1][0], "2026-12-28")
        abend = datetime.datetime.combine(heute, datetime.time(17, 55), BERLIN)
        k, _, _ = AS.tageskerzen(_antwort(tage, ende=ende), abend)
        self.assertEqual(k[-1][0], "2026-12-29")

    def test_laufende_woche_und_monat_fallen_weg(self):
        heute = datetime.date(2026, 12, 29)
        tage = [[d.isoformat(), 1, 1, 1, 1] for d in _werktage(heute, 80)]
        jetzt = datetime.datetime.combine(heute, datetime.time(20, 0), BERLIN)
        w = AS.verdichten(tage, "1wk", jetzt, BERLIN, datetime.time(17, 30))
        m = AS.verdichten(tage, "1mo", jetzt, BERLIN, datetime.time(17, 30))
        self.assertEqual(w[-1][0], "2026-12-21")     # Woche ab 28.12. laeuft noch
        self.assertEqual(m[-1][0][:7], "2026-11")    # Dezember laeuft noch
        # nach dem letzten Handelstag des Monats (Do 31.12.) ist der Dezember fertig
        silvester = datetime.date(2026, 12, 31)
        tage2 = [[d.isoformat(), 1, 1, 1, 1] for d in _werktage(silvester, 80)]
        spaet = datetime.datetime.combine(silvester, datetime.time(20, 0), BERLIN)
        self.assertEqual(AS.verdichten(tage2, "1mo", spaet, BERLIN, datetime.time(17, 30))[-1][0][:7], "2026-12")

    def test_laufender_tag_aendert_signal_nicht(self):
        """Waehrend des Handelstags springt das Signal nicht, egal wohin der Kurs laeuft."""
        heute = datetime.date(2026, 12, 29)
        tage = _werktage(heute, 4000)
        ende = datetime.datetime.combine(heute, datetime.time(17, 30), BERLIN)
        mittag = datetime.datetime.combine(heute, datetime.time(12, 0), BERLIN)
        normal = _antwort(tage, schritt=0.05, ende=ende)
        crash = _antwort(tage, schritt=0.05, ende=ende)
        q = crash["chart"]["result"][0]["indicators"]["quote"][0]
        q["close"][-1], q["low"][-1] = q["close"][-1] / 3, q["low"][-1] / 3
        a = AS.bewerten(*AS.tageskerzen(normal, mittag)[:1], mittag)
        b = AS.bewerten(*AS.tageskerzen(crash, mittag)[:1], mittag)
        self.assertEqual(a["tf"], b["tf"])


class Wertung(unittest.TestCase):
    def _sig(self, schritt):
        heute = datetime.date(2026, 12, 30)
        tage = _werktage(heute, 5200)
        jetzt = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=BERLIN)

        def get(url, params=None, headers=None, timeout=None):
            return _Antwort(_antwort(tage, start=5000 if schritt < 0 else 10, schritt=schritt))
        return AS.abrufen("TEST.DE", get, jetzt)

    def test_aufwaertstrend_bullisch(self):
        s = self._sig(0.2)
        self.assertGreater(s["wertung"], 0.5)
        self.assertEqual(s["k"], "sb")
        self.assertTrue(-100 <= s["punkte"] <= 100)
        self.assertEqual(set(s["tf"]), {"1d", "1wk", "1mo"})
        self.assertTrue(AS.chartbild(s).startswith("🟢 Stark bullisch · T"))

    def test_abwaertstrend_baerisch(self):
        s = self._sig(-0.5)
        self.assertLess(s["wertung"], -0.5)
        self.assertEqual(s["k"], "ss")

    def test_fehler_brechen_nicht_ab(self):
        def kaputt(*a, **k):
            raise ConnectionError("weg")
        s = AS.abrufen("X", kaputt)
        self.assertIsNone(s["wertung"])
        self.assertEqual(s["fehler"], "ConnectionError")
        self.assertEqual(AS.abrufen("X", lambda *a, **k: _Antwort({}, 404))["fehler"], "HTTP 404")
        self.assertEqual(AS.abrufen("", kaputt)["fehler"], "kein Börsenkürzel")
        self.assertEqual(AS.chartbild(s), "– keine Daten")

    def test_kurze_historie(self):
        heute = datetime.date(2026, 12, 30)
        jetzt = datetime.datetime(2027, 1, 2, tzinfo=BERLIN)
        def kerzen(n):
            return [[d.isoformat(), 10, 11, 9, 10 + i * 0.1] for i, d in enumerate(_werktage(heute, n))]
        s = AS.bewerten(kerzen(40), jetzt, BERLIN, datetime.time(17, 30))
        self.assertIsNone(s["wertung"])              # zu kurz fuer Linien und Indikatoren -> keine Daten
        self.assertEqual(AS.chartbild(s), "– keine Daten")
        s = AS.bewerten(kerzen(120), jetzt, BERLIN, datetime.time(17, 30))
        self.assertIsNotNone(s["wertung"])           # junger Wert: nur Tag zaehlt, keine Ausnahme
        self.assertIsNone(s["tf"]["1mo"])


if __name__ == "__main__":
    unittest.main()
