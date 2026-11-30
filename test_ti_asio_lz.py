"""Tests ASIO Etappe 3: Lebenszyklus, automatische Sperre/Einschraenkung, Freigabe, Ruecknahme, Wirkung."""
import datetime
import unittest

import ti_asio_lebenszyklus as LZ
import ti_signale as SIG
from test_ti_asio_analyse import _fall, _tage

T0 = datetime.datetime(2026, 11, 30, 12, 0, tzinfo=datetime.timezone.utc)
K = LZ.schluessel("^NDX", "1d", "long")


def _schlecht(n=40, start=1990):
    return [_fall(t, -0.02 + 0.004 * (i % 3)) for i, t in enumerate(_tage(n, start))]


def _gut(n=40, start=1990):
    return [_fall(t, 0.02 + 0.004 * (i % 3)) for i, t in enumerate(_tage(n, start))]


class Bewerten(unittest.TestCase):
    def test_stati(self):
        self.assertEqual(LZ.bewerten(_schlecht())[K]["status"], "gesperrt")
        self.assertEqual(LZ.bewerten(_gut())[K]["status"], "validiert")
        self.assertEqual(LZ.bewerten(_gut(12))[K]["status"], "in Beobachtung")
        self.assertEqual(LZ.bewerten(_gut(5))[K]["status"], "neu")

    def test_nur_mit_trend(self):
        mit = [_fall(t, 0.02, trend="über SMA 200") for t in _tage(40, 1990)]
        gegen = [_fall(t, -0.02 if i % 3 else 0.01, trend="unter SMA 200") for i, t in enumerate(_tage(40, 2000))]
        b = LZ.bewerten(mit + gegen)[K]
        self.assertTrue(b["nur_mit_trend"])
        self.assertIn("gegen den Trend", b["trend_grund"])


class Abgleich(unittest.TestCase):
    def test_sperre_automatisch_lockerung_nur_mit_freigabe(self):
        st, log = LZ.abgleichen(None, LZ.bewerten(_schlecht()), T0)
        self.assertEqual(st["muster"][K]["status"], "gesperrt")
        self.assertEqual(log[0][0], "status")
        ok, grund, _ = LZ.erlaubt(st, "^NDX", "1d", "long", "über SMA 200")
        self.assertFalse(ok)
        self.assertIn("gesperrt", grund)
        # Daten werden gut -> nur Vorschlag, Sperre bleibt
        st2, log2 = LZ.abgleichen(st, LZ.bewerten(_gut()), T0)
        self.assertEqual(st2["muster"][K]["status"], "gesperrt")
        self.assertEqual([a for a, _, _ in log2], ["vorschlag"])
        self.assertIn(K, st2["vorschlaege"])
        st3, log3 = LZ.abgleichen(st2, LZ.bewerten(_gut()), T0)        # kein doppelter Vorschlag
        self.assertEqual(log3, [])
        st4, log4 = LZ.freigeben(st3, K, T0)
        self.assertEqual(st4["muster"][K]["status"], "validiert")
        self.assertEqual(log4[0][2]["wiederherstellung"]["status"], "gesperrt")    # Wiederherstellungspunkt
        self.assertTrue(LZ.erlaubt(st4, "^NDX", "1d", "long")[0])
        self.assertEqual(LZ.ablehnen(st4, K, T0)[1], [])

    def test_ruecknahme(self):
        st, _ = LZ.abgleichen(None, LZ.bewerten(_schlecht()), T0)
        st2, log = LZ.zuruecknehmen(st, K, T0)
        self.assertEqual(st2["muster"][K]["status"], "auffällig")
        self.assertEqual(log[0][0], "ruecknahme")
        self.assertTrue(LZ.erlaubt(st2, "^NDX", "1d", "long")[0])
        st3, log3 = LZ.abgleichen(st2, LZ.bewerten(_schlecht()), T0)   # gleiche Daten: keine neue Sperre
        self.assertEqual(st3["muster"][K]["status"], "auffällig")
        st4, _ = LZ.abgleichen(st3, LZ.bewerten(_schlecht(55)), T0)    # 10+ neue Faelle: wieder gepruefte Sperre
        self.assertEqual(st4["muster"][K]["status"], "gesperrt")

    def test_einschraenkung_wirkt(self):
        st = {"muster": {K: {"status": "in Validierung", "nur_mit_trend": True}}}
        self.assertFalse(LZ.erlaubt(st, "^NDX", "1d", "long", "unter SMA 200")[0])
        self.assertTrue(LZ.erlaubt(st, "^NDX", "1d", "long", "über SMA 200")[0])
        self.assertFalse(LZ.erlaubt(st, "^NDX", "1d", "long", None)[0])                 # Trend unbekannt
        st = {"muster": {K: {"status": "verschlechtert"}}}
        self.assertIn("verschlechtert", LZ.erlaubt(st, "^NDX", "1d", "long")[2])

    def test_warn_mail(self):
        st, log = LZ.abgleichen(None, LZ.bewerten(_schlecht()), T0)
        b, t = LZ.warn_mail(log, lambda k: k)
        self.assertIn("1 Muster gesperrt", b)
        self.assertIn("GESPERRT", t)
        self.assertIsNone(LZ.warn_mail([("status", K, {"zu": "validiert"})], str))


class Dienst(unittest.TestCase):
    def test_lauf_schreibt_nur_bei_aenderung(self):
        import ti_agent as AG
        from test_ti_agent import FakeSpeicher
        sp = FakeSpeicher()
        alt = AG.LEBENSZYKLUS_REKON
        try:
            faelle = _schlecht()
            for f in faelle:
                f["index"] = "^NDX"
            AG.LEBENSZYKLUS_REKON = {"faelle": faelle}
            st, warn = AG.lebenszyklus_lauf(sp, T0)
            self.assertEqual(st["muster"][K]["status"], "gesperrt")
            self.assertIn("[ASIO]", warn["betreff"])
            self.assertEqual(SIG.kette_pruefen(sp.d[LZ.LOG_PFAD]), (True, None))
            n = len(sp.d[LZ.LOG_PFAD]["eintraege"])
            st2, warn2 = AG.lebenszyklus_lauf(sp, T0)
            self.assertIsNone(warn2)
            self.assertEqual(len(sp.d[LZ.LOG_PFAD]["eintraege"]), n)
            sp.d[LZ.LOG_PFAD]["eintraege"][0]["daten"]["zu"] = "validiert"           # manipuliert
            AG.LEBENSZYKLUS_REKON = {"faelle": _gut()}
            st3, _ = AG.lebenszyklus_lauf(sp, T0)
            self.assertEqual(st3["muster"][K]["status"], "gesperrt")              # nichts geaendert
        finally:
            AG.LEBENSZYKLUS_REKON = alt


if __name__ == "__main__":
    unittest.main()
