"""Tests ASIO Etappe 5: Selbsttest, Agentenstatus, Berichte und Funktionspruefung (Neustart, Abbruch,
API-Ausfall, Speicherausfall, Wiederherstellung)."""
import copy
import datetime
import unittest

import ti_asio as ASIO
import ti_asio_bericht as B
import ti_signale as SIG
from test_ti_agent import MATPLOTLIB, FakeSpeicher
from test_ti_asio import _k, _signal

JETZT = datetime.datetime(2026, 11, 30, 16, 0, tzinfo=datetime.timezone.utc)      # Montag
REKON = {"faelle": [{"index": "^NDX", "ebene": "1d", "richtung": "long", "kerze": "2020-01-02", "netto": 0.01,
                     "klasse": "erfolgreich"}]}


def _sp_mit_signal(herz_min=10):
    sp = FakeSpeicher()
    sid, d = _signal()
    kz = {("^GDAXI", "15m"): _k([(100, 100)] + [(100 + i, 101 + i) for i in range(8)])}
    import ti_agent as AG
    AG.asio_lauf(sp, [(sid, d)], kz, JETZT)
    sp.d[B.TRIGGER] = {"asio": {"zeit": (JETZT - datetime.timedelta(minutes=herz_min)).isoformat(), "fehler": None}}
    return sp


class Status(unittest.TestCase):
    def test_nicht_nachgewiesen_aktiv_gestoert(self):
        leer = FakeSpeicher()
        t = B.selbsttest(leer.lesen, JETZT, REKON)
        self.assertEqual(B.agent_status(t), "noch nicht nachgewiesen")
        sp = _sp_mit_signal()
        self.assertEqual(B.agent_status(B.selbsttest(sp.lesen, JETZT, REKON)), "aktiv")
        alt = _sp_mit_signal(herz_min=180)                                  # werktags 3 Std. kein Lauf
        self.assertEqual(B.agent_status(B.selbsttest(alt.lesen, JETZT, REKON)), "gestört")
        sp.d[ASIO.PFAD]["eintraege"][0]["daten"]["kurs"] = 1.0              # Log manipuliert
        t = B.selbsttest(sp.lesen, JETZT, REKON)
        self.assertEqual(B.agent_status(t), "gestört")
        self.assertIn("verändert", next(x for n, ok, x in t if n == "Signal-Log"))

    def test_wochenende_toleranz(self):
        sp = _sp_mit_signal(herz_min=60 * 40)
        samstag = datetime.datetime(2026, 11, 28, 12, 0, tzinfo=datetime.timezone.utc)
        sp.d[B.TRIGGER]["asio"]["zeit"] = (samstag - datetime.timedelta(hours=40)).isoformat()
        self.assertEqual(B.agent_status(B.selbsttest(sp.lesen, samstag, REKON)), "aktiv")

    def test_naechste_laeufe(self):
        fr = datetime.datetime(2026, 11, 27, 21, 50, tzinfo=datetime.timezone.utc)
        n15, nw = B.naechste_laeufe(fr)
        self.assertEqual((n15.weekday(), n15.hour), (0, 5))
        self.assertEqual((nw.weekday(), nw.hour, nw.minute), (6, 2, 41))


class Berichte(unittest.TestCase):
    def test_kennzahlen_und_text(self):
        sp = _sp_mit_signal()
        k = B.live_kennzahlen(sp.d[ASIO.PFAD])
        self.assertEqual((k["registriert"], k["ausgegeben"], k["abgeschlossen"]), (1, 1, 1))
        self.assertEqual(k["klassen"]["erfolgreich"], 1)
        d = B.inhalt(sp.lesen, JETZT, JETZT - datetime.timedelta(days=7), JETZT, REKON)
        t = B.text_bericht(d, "ASIO-Wochenbericht")
        for teil in ("SIGNALE IM ZEITRAUM", "LEBENSZYKLUS", "OPTIMIERUNG", "SELBSTTEST", "Keine Anlageberatung"):
            self.assertIn(teil, t)
        self.assertIn("<h3", B.html_bericht(t))

    def test_versand_ohne_doppelte(self):
        sp = _sp_mit_signal()
        gesendet = []

        def sende(b, t, h, pdf, name):
            gesendet.append((b, pdf, name))
            return True
        B.berichte_senden(sp, JETZT, sende, REKON)
        self.assertEqual(len(gesendet), 2)                                   # Woche + Monat (PDF)
        if MATPLOTLIB:
            self.assertTrue(gesendet[1][1][:5] == b"%PDF-")
        else:
            self.assertIsNone(gesendet[1][1])                                # ohne matplotlib: Bericht ohne PDF
        self.assertIn("2026-10", gesendet[1][2])
        B.berichte_senden(sp, JETZT + datetime.timedelta(hours=2), sende, REKON)
        self.assertEqual(len(gesendet), 2)                                   # keine Doppelten
        B.berichte_senden(sp, JETZT + datetime.timedelta(days=7), sende, REKON)   # 7.12.: neue Woche + Monat 11
        self.assertEqual(len(gesendet), 4)
        self.assertIn("2026-11", gesendet[3][2])

    def test_fehlversand_wird_wiederholt(self):
        sp = _sp_mit_signal()
        B.berichte_senden(sp, JETZT, lambda *a: False, REKON)
        self.assertNotIn("woche", sp.d.get(B.BERICHTE, {}))
        n = []
        B.berichte_senden(sp, JETZT, lambda *a: n.append(1) or True, REKON)
        self.assertEqual(len(n), 2)


class Funktionspruefung(unittest.TestCase):
    """Neustart, abgebrochener Lauf, API-Ausfall, Speicherausfall, Wiederherstellung aus Sicherung."""

    def test_abbruch_und_neustart_ohne_doppelte(self):
        import ti_agent as AG
        sp = FakeSpeicher()
        sid, d = _signal()
        AG.asio_lauf(sp, [(sid, d)], {}, JETZT)                              # Abbruch: noch keine Kerzen
        kz = {("^GDAXI", "15m"): _k([(100, 100)] + [(100 + i, 101 + i) for i in range(8)])}
        for _ in range(3):                                                   # Neustarts mit gleichem Stand
            AG.asio_lauf(sp, [(sid, d)], kz, JETZT)
        arten = [e["art"] for e in sp.d[ASIO.PFAD]["eintraege"]]
        self.assertEqual(arten, ["signal", "pruefung", "pruefung", "pruefung"])

    def test_speicherausfall(self):
        import ti_agent as AG

        class Kaputt(FakeSpeicher):
            def aktualisieren(self, *a, **k):
                raise ConnectionError("State-Repo nicht erreichbar")

            def lesen(self, *a, **k):
                raise ConnectionError("State-Repo nicht erreichbar")
        sid, d = _signal()
        h = AG.asio_lauf(Kaputt(), [(sid, d)], {}, JETZT)
        self.assertEqual(h["fehler"], "ConnectionError")                     # gemeldet, kein Absturz

    def test_api_ausfall_trigger_lauf(self):
        import ti_agent as AG
        import ti_trigger as TR
        from test_ti import _kerzen
        from test_ti_agent import _fake_get, JETZT as J
        sp = FakeSpeicher()
        ebenen = {eb: {"gewichte": {"long": {}, "short": {}}, "schwelle": [0.5, 0.5], "kennzahlen": {},
                       "waechter": {}, "horizont": "x"} for eb in TR.EBENEN}
        sp.d[AG.PFADE["trigger_modell"]] = {"stand": J.isoformat(), "indizes": {"^NDX": {"ebenen": ebenen}}}
        werte = [{"u": {"symbol": "^NDX"}, "e": {"kerzen": _kerzen(300, start=datetime.date(2025, 1, 2))}}]
        aus, plan = AG.trigger_lauf(sp, _fake_get(ausfall=True), J, werte, {"indizes": ["^NDX"]}, {})
        self.assertIn("asio", aus)
        self.assertIsNone(aus["asio"]["fehler"])
        self.assertEqual(aus["asio"]["neu"], 0)                              # ohne Daten keine Signale

    def test_wiederherstellung_aus_sicherung(self):
        import ti_agent as AG
        sp = _sp_mit_signal()
        sicherung = copy.deepcopy(sp.d)
        sid2, d2 = _signal(kerze="2026-11-30T11:00")
        AG.asio_lauf(sp, [(sid2, d2)], {}, JETZT)
        sp.d = copy.deepcopy(sicherung)                                      # Wiederherstellung
        self.assertEqual(SIG.kette_pruefen(sp.d[ASIO.PFAD]), (True, None))
        h = AG.asio_lauf(sp, [(sid2, d2)], {}, JETZT)                        # laeuft auf dem Stand weiter
        self.assertEqual((h["neu"], h["fehler"]), (1, None))
        self.assertEqual(SIG.kette_pruefen(sp.d[ASIO.PFAD]), (True, None))


if __name__ == "__main__":
    unittest.main()
