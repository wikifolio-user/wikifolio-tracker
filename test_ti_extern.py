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


class KanalAgent(unittest.TestCase):
    def test_erster_lauf_still_dann_neu(self):
        get = lambda url, timeout=None: _A(RSS)
        neu, z = EXT.kanal_pruefen(get, {}, JETZT)
        self.assertEqual(neu, [])                                            # erster Lauf: keine Mail-Flut
        self.assertEqual(sorted(z["ids"]), ["abc123", "def456"])
        rss2 = RSS.replace("<feed>", "<feed><entry><yt:videoId>neu789</yt:videoId><title>Dax/ USA Analyse ab "
                                     "7.12.2026: Marke 23.500?</title><published>2026-12-06T10:00:00+00:00</published>"
                                     "</entry>")
        neu, z2 = EXT.kanal_pruefen(lambda url, timeout=None: _A(rss2), z, JETZT)
        self.assertEqual([v["id"] for v in neu], ["neu789"])
        self.assertEqual(neu[0]["zahlen"], [23500.0])
        self.assertEqual(EXT.kanal_pruefen(lambda url, timeout=None: _A(rss2), z2, JETZT)[0], [])
        b, t = EXT.mail_neues_video(neu, "https://app.example", 2)
        self.assertIn("[projekt30] Neue Analyse", b)
        self.assertIn("extern_video=neu789", t)
        self.assertIn("extern_marken=23500", t)
        self.assertIn("2 noch nicht erreichte", t)
        self.assertIsNone(EXT.mail_neues_video([{"titel": "Aktie XY im Check", "zahlen": []}], "x"))

    def test_ablauf_alter_marken(self):
        alt = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-31", jetzt=JETZT)
        erreicht = EXT.marke_daten("^GDAXI", 24100, "widerstand", "2026-12-31", jetzt=JETZT)
        log = _log(alt, erreicht)
        log = SIG.anhaengen(log, [("erreicht", "M1", {"kerze": "2026-11-30T11:00", "kurs": 24100})])
        e = EXT.ablauf_durch_neues_video(log, {"datum": "2026-12-06"}, JETZT)
        self.assertEqual([(a, k) for a, k, _ in e], [("deaktiviert", "M0")])  # erreichte Marke wird weiter bewertet
        self.assertEqual(EXT.ablauf_durch_neues_video(log, {"datum": "2026-11-30"}, JETZT), [])

    def test_dienst_kanal_agent(self):
        import ti_agent as AG
        from test_ti_agent import FakeSpeicher
        sp = FakeSpeicher()
        self.assertIsNone(AG.kanal_agent(sp, lambda url, timeout=None: _A(RSS), JETZT))
        sp.d[EXT.PFAD] = _log(EXT.marke_daten("^GDAXI", 24000, "long", "2026-12-31", jetzt=JETZT))
        rss2 = RSS.replace("<feed>", "<feed><entry><yt:videoId>neu789</yt:videoId><title>Dax/ USA Analyse neu"
                                     "</title><published>2026-12-06T10:00:00+00:00</published></entry>")
        p = AG.kanal_agent(sp, lambda url, timeout=None: _A(rss2), JETZT)
        self.assertIn("Neue Analyse", p["betreff"])
        self.assertEqual(sp.d[EXT.PFAD]["eintraege"][-1]["art"], "deaktiviert")
        self.assertIsNone(AG.kanal_agent(sp, lambda url, timeout=None: _A(rss2), JETZT))


class MobBezug(unittest.TestCase):
    def test_bestaetigt_gegen_ohne(self):
        u = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", jetzt=JETZT)
        w = EXT.marke_daten("^GDAXI", 24300, "widerstand", "2026-12-07", jetzt=JETZT)
        log = _log(u, w)
        b = EXT.mob_bezug(log, "^GDAXI", "long", 24050, JETZT)
        self.assertEqual((b["bezug"], b["wert"]), ("bestätigt", 24000))
        self.assertIn("Unterstützung 24.000", b["grund"])
        g = EXT.mob_bezug(log, "^GDAXI", "long", 24250, JETZT)
        self.assertEqual((g["bezug"], g["wert"]), ("gegen", 24300))           # BUY direkt unter Widerstand
        self.assertEqual(EXT.mob_bezug(log, "^GDAXI", "short", 24280, JETZT)["bezug"], "bestätigt")
        self.assertIsNone(EXT.mob_bezug(log, "^GDAXI", "long", 25000, JETZT))
        self.assertIsNone(EXT.mob_bezug(log, "^NDX", "long", 24050, JETZT))

    def test_kuerzlich_erreicht(self):
        u = EXT.marke_daten("^GDAXI", 24000, "unterstuetzung", "2026-12-07", jetzt=JETZT)
        log = SIG.anhaengen(_log(u), [("erreicht", "M0", {"zeit": JETZT.isoformat(), "kerze": "2026-11-30T10:15",
                                                          "kurs": 24000})])
        spaeter = JETZT + datetime.timedelta(hours=1)
        self.assertEqual(EXT.mob_bezug(log, "^GDAXI", "long", 24300, spaeter)["bezug"], "bestätigt")  # 1,25 % weg
        self.assertIsNone(EXT.mob_bezug(log, "^GDAXI", "long", 24300, JETZT + datetime.timedelta(hours=3)))

    def test_mail_und_auswertung(self):
        import datetime as dt
        import ti_agent as AG
        import ti_asio_analyse as X
        import ti_trigger as TR
        d = {"name": "DAX 40", "gesamt": "ABWARTEN", "gesamt_anzahl": 1,
             "ebenen": {eb: {"zustand": "BUY" if eb == "15m" else "ABWARTEN", "zeit": "2026-11-30T10:30",
                             "kurs": 24050.0, "long_aktiv": [["L_rsi", 0.2]], "short_aktiv": []} for eb in TR.EBENEN},
             "evidenz": {"15m": {"long": {"stufe": "B", "n": 100, "mittel": 0.001, "quote": 0.5, "unten": -0.001,
                                          "kosten": 0.0, "text": "Evidenz B"}}},
             "mob": {"15m": {"bezug": "bestätigt", "grund": "Unterstützung 24.000 (-0,21 %)", "wert": 24000}}}
        p = AG._trigger_mail("^GDAXI", d, {}, "15m", dt.datetime(2026, 11, 30, 10, 45, tzinfo=dt.timezone.utc), "15m")
        self.assertTrue(p["betreff"].startswith("⭐ MOB-bestätigt"))
        self.assertIn("BESTÄTIGT durch Unterstützung 24.000", p["text"])
        d["mob"]["15m"]["bezug"] = "gegen"
        p = AG._trigger_mail("^GDAXI", d, {}, "15m", dt.datetime(2026, 11, 30, 10, 45, tzinfo=dt.timezone.utc), "15m")
        self.assertIn("⚠️ gegen MOB-Marke", p["betreff"])
        f = {"index": "^GDAXI", "ebene": "15m", "richtung": "long", "kerze": "2026-11-30T10:30", "mob": "bestätigt"}
        self.assertEqual(X.schluessel(f, "mob"), [("^GDAXI", "15m", "long", "MOB-bestätigt")])
        self.assertEqual(X.schluessel(dict(f, mob=None), "mob")[0][3], "ohne MOB-Bezug")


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
