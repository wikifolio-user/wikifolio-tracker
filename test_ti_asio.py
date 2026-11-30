"""Tests ASIO Etappe 1: Signal-Log (append-only), Nachkontrolle nach Regeln v1, Rekonstruktion."""
import datetime
import unittest

import numpy as np

import ti_asio as ASIO
import ti_signale as SIG

JETZT = datetime.datetime(2026, 11, 30, 16, 0, tzinfo=datetime.timezone.utc)


def _k(werte, start="2026-11-30T09:00", minuten=15):
    t0 = datetime.datetime.fromisoformat(start)
    return [[(t0 + datetime.timedelta(minutes=minuten * i)).strftime("%Y-%m-%dT%H:%M"), o, max(o, c) + 1,
             min(o, c) - 1, c, 0] for i, (o, c) in enumerate(werte)]


def _signal(kerze="2026-11-30T09:00", eb="15m", r="long", kosten=0.0, erkannt=JETZT):
    e = {"zeit": kerze, "kurs": 100.0, "L": 0.4, "S": 0.0, "schwelle": [0.3, 0.3],
         "long_aktiv": [["L_rsi", 0.2], ["L_ema", 0.1]], "short_aktiv": [["S_rsi", 0.05]]}
    ev = {"stufe": "B", "n": 80, "mittel": 0.001, "unten": -0.0004, "quote": 0.55, "kosten": kosten}
    d = ASIO.signal_daten("^GDAXI", "DAX 40", eb, e, r, ev, "ausgegeben", "Mail", {"evidenz_min": "C"},
                          ASIO.versionen({}, "2026-11-28"), {"trend": "über SMA 200"}, erkannt, kosten)
    return ASIO.signal_id("^GDAXI", eb, kerze, r), d


class Regeln(unittest.TestCase):
    def test_klasse_und_messen(self):
        self.assertEqual(ASIO.klasse("15m", 0.001, 0.002), "erfolgreich")
        self.assertEqual(ASIO.klasse("15m", -0.001, 0.0), "fehlerhaft")
        self.assertEqual(ASIO.klasse("15m", 0.0001, 0.002), "teilweise erfolgreich")
        self.assertEqual(ASIO.klasse("15m", 0.0001, 0.0001), "neutral")
        self.assertEqual(ASIO.klasse("1d", None, None), "nicht bewertbar")
        k = _k([(100, 100), (101, 102), (102, 103)])
        brutto, mfe, mae, kurs = ASIO.messen(k, 0, "long", 2)           # Einstieg Eroeffnung 101, Schluss 103
        self.assertAlmostEqual(brutto, 103 / 101 - 1)
        self.assertAlmostEqual(ASIO.messen(k, 0, "short", 2)[0], 101 / 103 - 1)
        self.assertIsNone(ASIO.messen(k, 0, "long", 3))                 # Kerze fehlt noch

    def test_regeln_fest(self):
        self.assertEqual(ASIO.REGELN_VERSION, "v1")
        for eb, p in ASIO.PRUEFPUNKTE.items():
            import ti_trigger as TR
            self.assertEqual(p[-1], TR.HORIZONT[eb], eb)                # letzter Pruefpunkt = Haltedauer


class Log(unittest.TestCase):
    def test_registrieren_nachkontrolle_append_only(self):
        sid, d = _signal()
        neu = ASIO.registrieren(SIG.leer(), [(sid, d), (sid, d)])
        self.assertEqual(len(neu), 1)                                     # keine Doppelten
        log = SIG.anhaengen(SIG.leer(), neu, JETZT.isoformat())
        self.assertEqual(ASIO.registrieren(log, [(sid, d)]), [])
        self.assertIsNone(d["wahrscheinlichkeit"])                        # nicht kalibriert -> keine Zahl
        # erst 3 Kerzen da: Pruefpunkt 2 (30 min) bewertbar, 4 und 8 noch nicht
        kz = {("^GDAXI", "15m"): _k([(100, 100), (100, 101), (101, 102)])}
        pr = ASIO.nachkontrolle(log, kz, JETZT)
        self.assertEqual([p[2]["punkt"] for p in pr], [2])
        log = SIG.anhaengen(log, pr, JETZT.isoformat())
        self.assertEqual(ASIO.nachkontrolle(log, kz, JETZT), [])         # nichts doppelt
        # alle 9 Kerzen da: 4 und 8, Ende mit Klasse
        kz = {("^GDAXI", "15m"): _k([(100, 100)] + [(100 + i, 101 + i) for i in range(8)])}
        pr = ASIO.nachkontrolle(log, kz, JETZT)
        self.assertEqual([p[2]["punkt"] for p in pr], [4, 8])
        self.assertTrue(pr[-1][2]["ende"])
        self.assertEqual(pr[-1][2]["klasse"], "erfolgreich")
        log = SIG.anhaengen(log, pr, JETZT.isoformat())
        self.assertEqual(SIG.kette_pruefen(log), (True, None))
        st = ASIO.stand(log)[sid]
        self.assertEqual(st["signal"]["kurs"], 100.0)                     # Ausgangsdaten unveraendert
        self.assertEqual(sorted(st["pruefungen"]), [2, 4, 8])
        z = ASIO.zeilen(log)[0]
        self.assertEqual(z["klasse"], "erfolgreich")
        self.assertIn("nach 2 Std.", z)
        # Manipulation wird erkannt
        log["eintraege"][0]["daten"]["kurs"] = 90.0
        with self.assertRaises(SIG.KettenFehler):
            SIG.anhaengen(log, [("pruefung", sid, {})])

    def test_kosten_und_nicht_bewertbar(self):
        sid, d = _signal(kosten=0.01)
        log = SIG.anhaengen(SIG.leer(), ASIO.registrieren(SIG.leer(), [(sid, d)]), JETZT.isoformat())
        kz = {("^GDAXI", "15m"): _k([(100, 100)] + [(100, 100.5)] * 8)}
        pr = ASIO.nachkontrolle(log, kz, JETZT)
        self.assertEqual(pr[-1][2]["klasse"], "fehlerhaft")              # +0,5 % brutto, 1 % Kosten
        sid2, d2 = _signal(kerze="2026-11-01T09:00", erkannt=JETZT - datetime.timedelta(days=10))
        log2 = SIG.anhaengen(SIG.leer(), ASIO.registrieren(SIG.leer(), [(sid2, d2)]), JETZT.isoformat())
        nb = ASIO.nachkontrolle(log2, kz, JETZT)
        self.assertEqual(nb[0][0], "nicht_bewertbar")
        log2 = SIG.anhaengen(log2, nb, JETZT.isoformat())
        self.assertEqual(ASIO.stand(log2)[sid2]["ende"]["klasse"], "nicht bewertbar")

    def test_asio_lauf_im_dienst(self):
        import ti_agent as AG
        from test_ti_agent import FakeSpeicher
        sp = FakeSpeicher()
        sid, d = _signal()
        kz = {("^GDAXI", "15m"): _k([(100, 100)] + [(100 + i, 101 + i) for i in range(8)])}
        h = AG.asio_lauf(sp, [(sid, d)], kz, JETZT)
        self.assertEqual((h["neu"], h["pruefungen"], h["offen"], h["fehler"]), (1, 3, 0, None))
        h2 = AG.asio_lauf(sp, [(sid, d)], kz, JETZT)
        self.assertEqual((h2["neu"], h2["pruefungen"]), (0, 0))
        sp.d[ASIO.PFAD]["eintraege"][0]["daten"]["richtung"] = "short"    # manipuliert -> verweigert, gemeldet
        h3 = AG.asio_lauf(sp, [], kz, JETZT)
        self.assertIn("verändert", h3["fehler"])


class Rekonstruktion(unittest.TestCase):
    def test_aus_backtest(self):
        n = 30
        c = np.linspace(100, 130, n)
        ind = {"datum": [f"2024-01-{i + 1:02d}" for i in range(n)], "o": c - 0.5, "h": c + 1, "l": c - 1, "c": c,
               "n": n}
        bt = {"ind": ind, "trigger": [{"zeit": "2024-01-02", "richtung": "long", "kurs": float(c[1]), "L": 0.5,
                                       "S": 0.0, "gruende": [("L_rsi", 0.2)]},
                                      {"zeit": "2024-01-25", "richtung": "short", "kurs": float(c[24]), "L": 0.0,
                                       "S": 0.4, "gruende": [("S_rsi", 0.2)]}]}
        f = ASIO.aus_backtest("^NDX", "1d", bt)
        self.assertEqual(f[0]["klasse"], "erfolgreich")
        self.assertIn("p20", f[0])
        self.assertEqual(f[1]["klasse"], "offen")                         # Haltedauer noch nicht vorbei
        z = ASIO.zusammenfassen([x for x in f if x["klasse"] != "offen"])
        self.assertEqual(z[("1d", "long")]["erfolgreich"], 1)


if __name__ == "__main__":
    unittest.main()
