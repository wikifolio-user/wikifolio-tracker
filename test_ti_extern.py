"""Tests externe Analysen (projekt30): RSS, MOB-Marken, Erreichen, Bewertung (Regeln extern v1), Mail, UI-Log."""
import datetime
import unittest

import ti_extern as EXT
import ti_signale as SIG

JETZT = datetime.datetime(2026, 11, 30, 9, 0, tzinfo=datetime.timezone.utc)        # 10:00 Berlin

RSS = """<feed><entry><yt:videoId>abc123</yt:videoId><title>Dax/ USA Analyse: Wird die 27.000 zum Widerstand?
</title><published>2026-11-15T10:00:00+00:00</published></entry>
<entry><yt:videoId>def456</yt:videoId><title>Dax/ USA Analyse ab 30.11.2026: Alle MOB- Marken im Video!</title>
<published>2026-11-29T10:00:00+00:00</published></entry></feed>"""


class _A:
    def __init__(self, t, code=200):
        self.text, self.status_code = t, code


def _k15(werte, start="2026-11-30T10:15"):
    t0 = datetime.datetime.fromisoformat(start)
    return [[(t0 + datetime.timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M"), o, h, l, c, 0]
            for i, (o, h, l, c) in enumerate(werte)]


def _log(*marken):
    eintr = [("marke", f"M{i}", d) for i, d in enumerate(marken)]
    return SIG.anhaengen(SIG.leer(), eintr, JETZT.isoformat())


class Videos(unittest.TestCase):
    def test_rss_und_zahlen(self):
        v = EXT.videos(lambda url, timeout=None: _A(RSS))
        self.assertEqual([x["id"] for x in v], ["abc123", "def456"])
        self.assertEqual(v[0]["zahlen"], [27000.0])
        self.assertEqual(v[1]["zahlen"], [])                                 # Datum/Jahr ist keine Marke
        self.assertEqual(EXT.videos(lambda url, timeout=None: (_ for _ in ()).throw(OSError())), [])
        self.assertEqual(EXT.zahlen("Marke 23850 und 24.120, Jahr 2026"), [23850.0, 24120.0])


class Marken(unittest.TestCase):
    def test_erreicht_und_gehalten(self):
        d = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", jetzt=JETZT)
        log = _log(d)
        k = _k15([(24100, 24120, 24050, 24060), (24060, 24070, 23990, 24010), (24010, 24150, 24000, 24140)])
        neu = EXT.pruefen(log, {"^GDAXI": k}, JETZT)
        self.assertEqual([a for a, _, _ in neu], ["erreicht", "bewertung"])
        self.assertEqual(neu[1][2]["ergebnis"], "gehalten")                   # 24150 >= 24000 * 1,005
        log = SIG.anhaengen(log, neu)
        self.assertEqual(EXT.pruefen(log, {"^GDAXI": k}, JETZT), [])          # nichts doppelt
        self.assertEqual(EXT.bilanz(log)["Unterstützung"]["gehalten"], 1)

    def test_gebrochen_neutral_nicht_erreicht_ziel(self):
        gebr = EXT.marke_daten("^GDAXI", 24000, "long", "2026-12-07", jetzt=JETZT)
        k = _k15([(24050, 24060, 23990, 24000), (24000, 24010, 23870, 23880)])
        neu = EXT.pruefen(_log(gebr), {"^GDAXI": k}, JETZT)
        self.assertEqual(neu[-1][2]["ergebnis"], "gebrochen")
        wid = EXT.marke_daten("^GDAXI", 24000, "widerstand", "2026-12-07", jetzt=JETZT)
        flach = _k15([(23990, 24005, 23980, 24000)] + [(24000, 24010, 23990, 24000)] * 110)
        neu = EXT.pruefen(_log(wid), {"^GDAXI": flach}, JETZT)
        self.assertEqual(neu[-1][2]["ergebnis"], "neutral")                   # 3 Handelstage ohne 0,5 %
        alt = EXT.marke_daten("^GDAXI", 30000, "ziel", "2026-11-29", jetzt=JETZT - datetime.timedelta(days=3))
        neu = EXT.pruefen(_log(alt), {"^GDAXI": k}, JETZT)
        self.assertEqual(neu[0][2]["ergebnis"], "nicht erreicht")
        ziel = EXT.marke_daten("^GDAXI", 23900, "ziel", "2026-12-07", jetzt=JETZT)
        neu = EXT.pruefen(_log(ziel), {"^GDAXI": k}, JETZT)
        self.assertEqual(neu[-1][2]["ergebnis"], "Ziel erreicht")

    def test_nur_kerzen_nach_eintrag(self):
        d = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", jetzt=JETZT)
        vorher = _k15([(24050, 24060, 23990, 24000)], start="2026-11-30T09:30")   # vor dem Eintragen (10:00)
        self.assertEqual(EXT.pruefen(_log(d), {"^GDAXI": vorher}, JETZT), [])

    def test_deaktiviert_nahe_mail(self):
        d = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", video="Video X", jetzt=JETZT)
        log = _log(d)
        self.assertEqual(len(EXT.nahe(log, "^GDAXI", 24050, JETZT)), 1)
        self.assertEqual(EXT.nahe(log, "^GDAXI", 25000, JETZT), [])
        k = _k15([(24050, 24060, 23990, 24000)])
        neu = EXT.pruefen(log, {"^GDAXI": k}, JETZT)
        log2 = SIG.anhaengen(log, neu)
        b, t = EXT.mail_erreicht(neu, log2, {"^GDAXI": {"ebenen": {"15m": {"zustand": "BUY"}}}}, lambda s: "DAX 40")
        self.assertIn("[MOB-Marke erreicht] DAX 40 24.000", b)
        self.assertIn("15m: BUY", t)
        self.assertIn("Video X", t)
        aus = SIG.anhaengen(log, [("deaktiviert", "M0", {})])
        self.assertEqual(EXT.pruefen(aus, {"^GDAXI": k}, JETZT), [])


class Dienst(unittest.TestCase):
    def test_extern_lauf_mail_einmal(self):
        import ti_agent as AG
        from test_ti_agent import FakeSpeicher
        sp = FakeSpeicher()
        sp.d[EXT.PFAD] = _log(EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", jetzt=JETZT))
        k = _k15([(24050, 24060, 23990, 24000)])
        p = AG.extern_lauf(sp, {"^GDAXI": k}, {"indizes": {}}, JETZT)
        self.assertEqual(p["art"], "marke")
        self.assertIn("MOB-Marke erreicht", p["betreff"])
        self.assertIsNone(AG.extern_lauf(sp, {"^GDAXI": k}, {"indizes": {}}, JETZT))
        self.assertEqual(SIG.kette_pruefen(sp.d[EXT.PFAD]), (True, None))


if __name__ == "__main__":
    unittest.main()
