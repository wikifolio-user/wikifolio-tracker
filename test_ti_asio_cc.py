"""Tests ASIO Etappe 4: Varianten-Kontext, Vergleich, Freigaberegeln, Register, Rollback, Wochenlauf."""
import datetime
import random
import unittest

import numpy as np

import ti_asio as ASIO
import ti_asio_challenger as CC
import ti_signale as SIG
import ti_trigger as TR
from test_ti_agent import FakeSpeicher

T0 = datetime.datetime(2026, 11, 30, 3, 0, tzinfo=datetime.timezone.utc)


def _faelle(mittel, n_aus=320, n_hold=120, seed=1, trend=None):
    """unabhaengige 15m-Faelle (je 1 Tag Abstand) vor und ab 2025"""
    rnd = random.Random(seed)
    aus = []
    for i, (start, n) in enumerate((("2016-01-04", n_aus), ("2025-01-02", n_hold))):
        d0 = datetime.date.fromisoformat(start)
        for j in range(n):
            netto = mittel + rnd.gauss(0, 0.003)
            aus.append({"index": "^NDX", "ebene": "15m", "richtung": "long",
                        "kerze": f"{(d0 + datetime.timedelta(days=j)).isoformat()}T10:00", "netto": netto,
                        "mfe": max(netto, 0), "klasse": ASIO.klasse("15m", netto, max(netto, 0)),
                        "trend": trend or ("über SMA 200" if j % 2 else "unter SMA 200")})
    return aus


class Varianten(unittest.TestCase):
    def test_parameter_kontext(self):
        self.assertEqual(TR.QUANTIL, 0.97)
        with TR.parameter({"quantil": 0.99, "ohne": ["momentum"]}):
            self.assertEqual(TR.QUANTIL, 0.99)
            s = {x: np.zeros(5, int) for x in TR.T.LONG + TR.T.SHORT}
            nl, _, ns, _ = TR.signal_matrix({}, s)
            self.assertNotIn("L_rsi", nl)
            self.assertTrue(all(TR.familie(x) != "momentum" for x in nl + ns))
        self.assertEqual((TR.QUANTIL, TR.DAEMPFUNG, TR.AUSSCHLUSS), (0.97, 30, set()))

    def test_raum_fest(self):
        ids = [v["id"] for v in CC.raum()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[0], "nur_trend")
        self.assertIn("ohne_momentum", ids)


class Regeln(unittest.TestCase):
    def test_besser_freigabefaehig_schlechter_verworfen(self):
        champ = _faelle(0.0002, seed=1)
        gut = _faelle(0.0015, seed=2)
        schlecht = _faelle(-0.0005, seed=3)
        erg = CC.bewerten_lauf(champ, [({"id": "gut"}, gut), ({"id": "schlecht"}, schlecht)])
        st = {v["id"]: s for v, _, _, s in erg}
        self.assertEqual(st, {"gut": "freigabefähig", "schlecht": "verworfen"})
        rg = {n: b for n, _, b, _ in erg[0][2]}
        self.assertTrue(all(rg[n] for n in range(1, 10)))
        self.assertIsNone(rg[10])                                         # Freigabe nur durch den Nutzer

    def test_zu_wenig_daten_und_ueberfilterung(self):
        champ = _faelle(0.0002, seed=1)
        wenig = _faelle(0.003, n_aus=50, n_hold=20, seed=2)
        v, x, rg, s = CC.bewerten_lauf(champ, [({"id": "w"}, wenig)])[0]
        self.assertEqual(s, "verworfen")
        self.assertFalse(rg[0][2])                                        # Regel 1
        self.assertFalse(rg[3][2])                                        # Regel 4: < 50 % der Signale

    def test_trendfilter(self):
        f = _faelle(0.001)
        self.assertTrue(all(x["trend"] == "über SMA 200" for x in CC.nur_mit_trend(f)))


class Register(unittest.TestCase):
    def _reg(self):
        champ, gut = _faelle(0.0002, seed=1), _faelle(0.0015, seed=2)
        v = {"id": "q095", "params": {"quantil": 0.95}, "text": "lockerer", "zweck": "x"}
        return CC.eintragen(None, CC.bewerten_lauf(champ, [(v, gut)]), T0)

    def test_uebernehmen_ablehnen_zurueck(self):
        reg, log = self._reg()
        self.assertEqual(log[0][0], "test")
        self.assertEqual(reg["kandidaten"]["q095"]["status"], "freigabefähig")
        self.assertNotIn("q095", [v["id"] for v in CC.naechste(reg, 99)])  # nicht erneut testen
        reg2, l2 = CC.uebernehmen(reg, "q095", T0)
        self.assertEqual(reg2["aktiv"]["id"], "q095")
        self.assertEqual(l2[0][2]["wiederherstellung"]["id"], "champion")
        self.assertEqual(CC.uebernehmen(reg2, "q095", T0)[1], [])         # nur einmal
        reg3, l3 = CC.zurueck(reg2, T0)
        self.assertEqual(reg3["aktiv"]["id"], "champion")
        self.assertEqual(reg3["kandidaten"]["q095"]["status"], "zurückgenommen")
        self.assertEqual(CC.zurueck(reg3, T0)[1], [])                       # nichts mehr zurueckzunehmen
        reg4, l4 = CC.ablehnen(reg, "q095", T0)
        self.assertEqual(reg4["kandidaten"]["q095"]["status"], "abgelehnt")

    def test_automatische_ruecknahme_live(self):
        reg, _ = self._reg()
        reg, _ = CC.uebernehmen(reg, "q095", datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc))
        log = SIG.leer()
        eintr = []
        d0 = datetime.date(2026, 1, 5)
        for i in range(40):
            k = f"{(d0 + datetime.timedelta(days=i)).isoformat()}T10:00"
            sid = f"T-^NDX-15m-{k}-long"
            eintr.append(("signal", sid, {"index": "^NDX", "ebene": "15m", "richtung": "long", "kerze": k,
                                          "gruende": [], "regime": {}}))
            eintr.append(("pruefung", sid, {"punkt": 8, "netto": -0.002 - 0.0001 * (i % 3), "mfe": 0.0,
                                            "klasse": "fehlerhaft", "ende": True}))
        log = SIG.anhaengen(log, eintr)
        reg2, rueck = CC.live_pruefen(reg, log, T0)
        self.assertEqual(reg2["aktiv"]["id"], "champion")
        self.assertIn("signifikant negativ", rueck[0][2]["grund"])


class Wochenlauf(unittest.TestCase):
    def test_lauf_schreibt_register_log_modell(self):
        sp = FakeSpeicher()
        alt_f, alt_d = CC._faelle, CC._daten
        mails = []
        try:
            CC._daten = lambda *a, **k: ({"^NDX": {"1d": []}}, None, None)

            def faelle(kz, vix, fv, params, tages):
                if params.get("quantil") == 0.95:
                    return _faelle(0.0015, seed=2), {"^NDX": ({}, None)}
                return _faelle(0.0002, seed=1), {"^NDX": ({}, None)}
            CC._faelle = faelle
            reg, erg = CC.lauf(sp, T0, None, "x", sende=lambda b, t: mails.append(b), max_neu=2)
            self.assertEqual([v["id"] for v, _, _, _ in erg], ["nur_trend", "q095"])
            self.assertEqual(reg["kandidaten"]["q095"]["status"], "freigabefähig")
            self.assertIn(f"{CC.MODELL_ORDNER}/q095.json", sp.d)
            self.assertEqual(SIG.kette_pruefen(sp.d[CC.OPT_LOG]), (True, None))
            self.assertTrue(mails and "freigabefähig" in mails[0])
            reg2, erg2 = CC.lauf(sp, T0, None, "x", max_neu=2)                # naechste zwei, keine Wiederholung
            self.assertEqual([v["id"] for v, _, _, _ in erg2], ["q099", "d10"])
        finally:
            CC._faelle, CC._daten = alt_f, alt_d

    def test_dienst_laedt_aktive_variante(self):
        import ti_agent as AG
        sp = FakeSpeicher()
        sp.d[AG.PFADE["trigger_modell"]] = {"stand": T0.isoformat(), "indizes": {"^NDX": {}}}
        sp.d[f"{CC.MODELL_ORDNER}/q095.json"] = {"stand": T0.isoformat(), "indizes": {"^NDX": {"neu": 1}},
                                                 "variante": "q095"}
        reg = CC.leeres_register()
        reg["aktiv"] = {"id": "q095", "params": {"quantil": 0.95}, "modell_pfad": f"{CC.MODELL_ORDNER}/q095.json",
                        "seit": T0.isoformat()}
        sp.d[CC.REGISTER] = reg
        tm, _ = AG.trigger_modell_laden(sp, T0, None, [], {})
        self.assertEqual(tm["variante"], "q095")
        self.assertEqual(sp.d[AG.PFADE["trigger_modell"]]["indizes"]["^NDX"], {"neu": 1})

    def test_workflow(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML nicht installiert")
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".github", "workflows", "signal-intelligence.yml")
        w = yaml.safe_load(open(p, encoding="utf-8"))
        an = w.get("on") or w.get(True)
        self.assertIn("workflow_dispatch", an)
        schritte = " ".join(str(s.get("run", "")) for s in w["jobs"]["challenger"]["steps"])
        self.assertIn("python ti_asio_challenger.py", schritte)


if __name__ == "__main__":
    unittest.main()
