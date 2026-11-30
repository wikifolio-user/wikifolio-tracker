"""Tests Trading Intelligence Etappe 2: Signal-Datenbank, Paper-Trading, Agenten, Scan-Durchlauf, Oberflaeche.
Synthetische Kurse, keine echten Abrufe, keine E-Mails, keine Orders."""
import copy
import datetime
import json
import random
import unittest

import ti_agenten as A
import ti_kalibrierung as KAL
import ti_score as S
import ti_signale as SIG
import ti_technik as T
from test_ti import _kerzen

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False

UTC = datetime.timezone.utc


def _signal(richtung="long", datum="2026-01-05", trigger=101, stop=95, ziele=(105, 110, 120)):
    return {"symbol": "X", "name": "X", "richtung": richtung, "datum": datum, "score": 80, "klasse_score": "x",
            "stufe": "fruehwarnung", "setups": [["L_spring", 2]], "marktphase": "Aufwärtstrend",
            "marken": {"trigger": trigger, "stop": stop, "ziele": list(ziele), "einstieg": trigger}}


def _k(d, o, h, lo, c):
    return [d, o, h, lo, c, 1000]


class Datenbank(unittest.TestCase):
    def test_nur_anhaengen_und_manipulation_erkannt(self):
        db = SIG.anhaengen(SIG.leer(), [("signal", "a", _signal())], "2026-01-05T22:00:00+00:00")
        db2 = SIG.anhaengen(db, [("verlauf", "a", {"status": "aktiv"})])
        self.assertEqual(len(db["eintraege"]), 1)                       # alte Fassung unveraendert
        self.assertEqual(SIG.kette_pruefen(db2), (True, None))
        boese = copy.deepcopy(db2)
        boese["eintraege"][0]["daten"]["score"] = 99                    # nachtraeglich geschoenter Score
        self.assertEqual(SIG.kette_pruefen(boese), (False, 0))
        with self.assertRaises(SIG.KettenFehler):
            SIG.anhaengen(boese, [("verlauf", "a", {"status": "ziel3"})])
        geloescht = copy.deepcopy(db2)
        geloescht["eintraege"].pop(0)
        self.assertFalse(SIG.kette_pruefen(geloescht)[0])
        st = SIG.stand(db2)
        self.assertEqual(st["a"]["status"], "aktiv")

    def test_paper_trading_verlauf(self):
        s = {"signal": _signal(), "aktualisierungen": [], "verlauf": None, "status": "wartet"}
        k = [_k("2026-01-05", 100, 100, 99, 100)]
        self.assertEqual(SIG.verfolgen(s, k)["status"], "wartet")
        nie = k + [_k(f"2026-01-0{6 + j}", 100, 100.5, 99, 100) for j in range(3)]
        self.assertEqual(SIG.verfolgen(s, nie)["status"], "verfallen")
        ziel = k + [_k("2026-01-06", 100, 102, 99, 101.5), _k("2026-01-07", 101.5, 111, 101, 110)]
        v = SIG.verfolgen(s, ziel)
        self.assertEqual((v["status"], v["ziele_erreicht"], v["einstieg"]), ("ziel2", 2, 101))
        stop = ziel[:2] + [_k("2026-01-07", 101, 130, 90, 92)]           # Stop und Ziel am selben Tag: Stop zaehlt
        v = SIG.verfolgen(s, stop)
        self.assertEqual(v["status"], "gestoppt")
        self.assertAlmostEqual(v["ergebnis_r"], -1.0)
        kurz = {"signal": _signal("short", trigger=99, stop=105, ziele=(95, 90, 80)), "aktualisierungen": [],
                "verlauf": None, "status": "wartet"}
        v = SIG.verfolgen(kurz, k + [_k("2026-01-06", 99.5, 100, 94, 94.5)])
        self.assertEqual((v["status"], v["einstieg"]), ("ziel1", 99))
        self.assertGreater(v["ergebnis_r"], 0)

    def test_wesentliche_aenderung_und_auswertung(self):
        alt = {"klasse": "Starkes Setup", "marken": {"stop": 95, "trigger": 101}}
        self.assertFalse(SIG.wesentlich_geaendert(alt, {"klasse": "Starkes Setup", "marken": {"stop": 95.5,
                                                                                               "trigger": 101}}, 2))
        self.assertTrue(SIG.wesentlich_geaendert(alt, {"klasse": "Starkes Setup", "marken": {"stop": 92,
                                                                                              "trigger": 101}}, 2))
        self.assertTrue(SIG.wesentlich_geaendert(alt, {"klasse": "Sehr interessantes Setup", "marken": alt["marken"]}, 2))
        db = SIG.anhaengen(SIG.leer(), [("signal", "a", _signal()), ("verlauf", "a", {"status": "ziel2", "ergebnis_r": 1.5}),
                                        ("signal", "b", _signal()), ("verlauf", "b", {"status": "gestoppt", "ergebnis_r": -1})])
        aus = SIG.auswertung(SIG.stand(db))
        self.assertEqual(aus["gesamt"]["long"]["n"], 2)
        self.assertEqual(aus["setup"]["L_spring"]["quote"], 0.5)


def _werte(n=900, symbole=("AAA", "BBB", "^GSPC"), veraltet=()):
    aus = []
    for nr, sym in enumerate(symbole):
        k = _kerzen(n, seed=40 + nr, start=datetime.date(2022, 1, 3))
        u = {"id": sym, "symbol": sym, "name": f"Wert {sym}", "klasse": "index" if sym.startswith("^") else "aktie",
             "quelle": "test", "isin": None, "grund": None}
        p = {"ok": sym not in veraltet, "gruende": ["letzte Kerze 9 Tage alt"] if sym in veraltet else []}
        aus.append({"u": u, "e": {"kerzen": k, "meta": {"waehrung": "USD"}}, "p": p})
    return aus


def _modell(validiert=True):
    """Kleines Modell aus synthetischen Faellen (nur fuer Tests)."""
    rnd = random.Random(1)
    fl = []
    for r in ("long", "short"):
        ids = T.LONG if r == "long" else T.SHORT
        for _ in range(300):
            x = {s_: rnd.choice([0, 0.5, 1]) for s_ in ids}
            x.update(bestaetigungen=rnd.randint(0, 3), crv=rnd.random() * 4)
            fl.append({"richtung": r, "datum": "2010-01-01", "x": x, "sim": {"r": x["crv"] - 1 + rnd.gauss(0, 1)}})
    m = KAL.kalibrieren(fl, "2019-01-01", "test")
    m["validiert"] = {"long": validiert, "short": validiert}
    return m


class Agenten(unittest.TestCase):
    JETZT = datetime.datetime(2026, 6, 1, 22, 0, tzinfo=UTC)

    def test_risiko_veto_und_short_risiken(self):
        w = A.B.vorbereiten(_werte())[0][0]
        i = w["ind"]["n"] - 1
        mk = T.marken(w["ind"], i, "long", [0.05, 0.1, 0.2])
        ok = A.risiko(w, i, "long", mk, {}, A.EINSTELLUNGEN)
        self.assertIn("veto", ok)
        schlecht = dict(mk, risiko_pct=0.5, crv_haupt=0.5)
        r = A.risiko(w, i, "long", schlecht, {}, A.EINSTELLUNGEN)
        self.assertTrue(r["veto"])
        self.assertEqual(len(r["gruende"]), 2)
        mk_s = T.marken(w["ind"], i, "short", [0.05, 0.1, 0.2])
        rs = A.risiko(w, i, "short", mk_s, {}, A.EINSTELLUNGEN)
        self.assertTrue(any("unbegrenzter Verlust" in f for f in rs["faktoren"]))
        self.assertTrue(A.risiko(w, i, "long", None, {}, A.EINSTELLUNGEN)["veto"])

    def test_auditor_findet_fehler(self):
        w = A.B.vorbereiten(_werte())[0][0]
        i = w["ind"]["n"] - 1
        mk = T.marken(w["ind"], i, "long", [0.05, 0.1, 0.2])
        bew = {"bestaetigungen": 2, "setups": [("L_spring", 2), ("L_divergenz", 2)]}
        gut = A.auditor(w, i, "long", bew, mk, {}, _modell(True), self.JETZT)
        self.assertTrue(gut["ok"], gut["kritisch"])
        self.assertTrue(any("Vergleichsbasis" in e for e in gut["einwaende"]))
        falsch = dict(mk, stop=mk["einstieg"] * 1.1, ziele=[mk["einstieg"] * 0.9])
        a = A.auditor(w, i, "long", bew, falsch, {}, _modell(True), self.JETZT)
        self.assertGreaterEqual(len(a["kritisch"]), 2)
        nv = A.auditor(w, i, "long", bew, mk, {}, _modell(False), self.JETZT)
        self.assertFalse(nv["ok"])
        self.assertTrue(any("nicht validiert" in k for k in nv["kritisch"]))
        w2 = dict(w, p={"ok": False, "gruende": ["letzte Kerze 9 Tage alt"]})
        self.assertFalse(A.auditor(w2, i, "long", bew, mk, {}, _modell(True), self.JETZT)["ok"])

    def test_chief_stufen(self):
        e = A.EINSTELLUNGEN
        bew = {"score": 90, "crv": 3.5, "bestaetigungen": 2, "hist_validiert": True, "setups": [("L_spring", 2)]}
        ris_ok, aud_ok = {"veto": False, "gruende": []}, {"ok": True, "kritisch": []}
        self.assertEqual(A.chief(bew, ris_ok, aud_ok, e, True, True)["stufe"], "einstieg")
        self.assertEqual(A.chief(bew, {"veto": True, "gruende": ["x"]}, aud_ok, e, True, True)["stufe"], "beobachtung")
        # Modell nicht validiert, sonst alles erfuellt: Fruehwarnung per Mail (ausdruecklich gekennzeichnet), kein Einstieg
        nicht = A.chief(bew, ris_ok, {"ok": False, "kritisch": ["Modell nicht validiert"]}, dict(e, evidenz_gate=False),
                        True, True)
        self.assertEqual((nicht["stufe"], nicht["email"]), ("fruehwarnung", True))
        # Evidenz-Gate (Standard): ohne Evidenzstufe A keine Mail, Stufe bleibt im Dashboard sichtbar
        ev_a = {"stufe": "A", "text": "x", "gruende": []}
        self.assertTrue(A.chief(bew, ris_ok, aud_ok, e, True, True, None, dict(ev_a, stufe="C"))["email"])  # Standard: alle
        gesperrt = A.chief(bew, ris_ok, {"ok": False, "kritisch": ["Modell nicht validiert"]}, dict(e, evidenz_min="B"),
                           True, True, None, dict(ev_a, stufe="C"))
        self.assertEqual((gesperrt["stufe"], gesperrt["email"]), ("fruehwarnung", False))
        self.assertIn("Evidenzstufe B", gesperrt["grund"])
        self.assertTrue(A.chief(bew, ris_ok, aud_ok, e, True, True, None, ev_a)["email"])
        self.assertTrue(A.chief(bew, ris_ok, aud_ok, e, True, True, None, dict(ev_a, stufe="B"))["email"])
        self.assertFalse(A.chief(bew, ris_ok, aud_ok, dict(e, evidenz_min="A"), True, True, None,
                                 dict(ev_a, stufe="B"))["email"])
        weitere = A.chief(bew, ris_ok, {"ok": False, "kritisch": ["Modell nicht validiert", "Stop falsch"]}, e, True, True)
        self.assertEqual((weitere["stufe"], weitere["email"]), ("fruehwarnung", False))
        schwach = A.chief(dict(bew, crv=2.0), ris_ok, {"ok": False, "kritisch": ["Modell nicht validiert"]}, e, True, True)
        self.assertFalse(schwach["email"])
        self.assertNotEqual(A.chief(bew, ris_ok, aud_ok, e, True, False)["stufe"], "einstieg")   # Daten veraltet
        self.assertEqual(A.chief(dict(bew, score=50), ris_ok, aud_ok, e, True, True)["stufe"], "kein")

    def test_evidenzstufe(self):
        stat = {"L_spring": {"alle": {"bestaetigt_lern": {"mittel_r": 0.1}, "bestaetigt_test": {"trades": 78,
                                                                                               "mittel_r": 0.14}}},
                "L_struktur": {"alle": {"bestaetigt_lern": {"mittel_r": -0.1}, "bestaetigt_test": {"trades": 300,
                                                                                                  "mittel_r": 0.3}}}}
        self.assertEqual(A.S.evidenz([("L_spring", 2)], [{"text": "k"}], False, stat)["stufe"], "A")
        self.assertEqual(A.S.evidenz([("L_spring", 2)], None, False, stat)["stufe"], "B")
        self.assertEqual(A.S.evidenz([("L_spring", 1)], None, False, stat)["stufe"], "C")      # nur frueh
        self.assertEqual(A.S.evidenz([("L_struktur", 2)], None, False, stat)["stufe"], "C")    # Lernzeitraum im Minus
        self.assertEqual(A.S.evidenz([], None, True, stat)["stufe"], "B")

    def test_supervisor_faengt_fehler(self):
        sup = A.Supervisor()
        self.assertIsNone(sup.ausfuehren("technik", lambda: 1 / 0))
        self.assertEqual(sup.ausfuehren("risiko", lambda: 5), 5)
        b = sup.bericht({"werte": 10, "abruf_fehler": 5})
        self.assertEqual(b["agenten"]["technik"]["status"], "Fehler")
        self.assertIn("ZeroDivisionError", b["agenten"]["technik"]["fehler"][0])
        self.assertEqual(b["zustand"], "gestört")
        self.assertEqual(len(b["kritisch"]), 2)

    def test_lauf_ohne_doppelte_signale(self):
        m = _modell(True)
        einst = {"score": 0, "crv": 0.0, "bestaetigungen": 0, "fruehwarnung_score": 1, "beobachtung_score": 0,
                 "min_crv_veto": 0.0, "max_risiko_pct": {"aktie": 1, "index": 1}, "universum": "alle"}
        scan, db, status = A.lauf(_werte(), self.JETZT, m, None, [], {}, einst)
        self.assertEqual(len(scan["werte"]), 3)
        self.assertEqual(status["zustand"], "ok", status["kritisch"])
        self.assertTrue(json.dumps(scan, default=str))
        n1 = len([e for e in db["eintraege"] if e["art"] == "signal"])
        _, db2, _ = A.lauf(_werte(), self.JETZT, m, db, [], {}, einst)
        n2 = len([e for e in db2["eintraege"] if e["art"] == "signal"])
        self.assertEqual(n1, n2)                                         # gleicher Stand: keine neuen Signale
        self.assertEqual(SIG.kette_pruefen(db2), (True, None))
        self.assertEqual(db2["eintraege"][:len(db["eintraege"])], db["eintraege"])

    def test_veraltete_daten_kein_einstieg(self):
        m = _modell(True)
        einst = {"score": 0, "crv": 0.0, "bestaetigungen": 0, "min_crv_veto": 0.0, "max_risiko_pct": {"aktie": 1, "index": 1},
                 "universum": "alle"}
        scan, _, _ = A.lauf(_werte(veraltet=("AAA",)), self.JETZT, m, None, [], {}, einst)
        e = next(x for x in scan["werte"] if x["symbol"] == "AAA")
        for r in ("long", "short"):
            self.assertNotEqual(e[r]["entscheidung"]["stufe"], "einstieg")
            self.assertLessEqual(e[r]["score"], 59)

    def test_datenausfall_und_systemfehler(self):
        werte = _werte()
        werte.append({"u": {"id": "CCC", "symbol": "CCC", "name": "C", "klasse": "aktie"},
                      "e": {"kerzen": [], "fehler": "HTTP 503"}, "p": {"ok": False, "gruende": ["Abruf fehlgeschlagen"]}})
        scan, _, status = A.lauf(werte, self.JETZT, _modell(False), None, [], {}, {"universum": "alle"})
        self.assertEqual(status["quellen"]["abruf_fehler"], 1)
        self.assertEqual(len(scan["werte"]), 3)                          # Wert ohne Daten wird nicht bewertet
        self.assertFalse(any(e[r]["entscheidung"]["stufe"] == "einstieg" for e in scan["werte"] for r in ("long", "short")))
        kaputt = _werte()
        kaputt[0]["e"]["kerzen"][-1][4] = "kaputt"                       # fehlerhafte Berechnung im Scanner
        _, _, st2 = A.lauf(kaputt, self.JETZT, _modell(False), None, [], {}, {"universum": "alle"})
        self.assertEqual(st2["agenten"]["scanner"]["status"], "Fehler")
        self.assertEqual(st2["zustand"], "gestört")

    def test_long_und_short_am_selben_tag(self):
        e = {"symbol": "X", "name": "X", "klasse": "index", "technik": {"datum": "2026-01-05", "kurs": 1, "marktphase": "",
                                                                         "atr": 1}, "makro": {}}
        for r in ("long", "short"):
            e[r] = {"entscheidung": {"stufe": "fruehwarnung", "email": True}, "marken": {
                "stop": 1, "trigger": 1, "ziele": [2, 3, 4]}, "score": 80, "klasse": "x", "setups": [], "historie": {},
                "risiko": {}, "audit": {}}
        db, ev = A.signale_fortschreiben(None, [e], [], self.JETZT)
        self.assertEqual(sorted(x["richtung"] for x in ev), ["long", "short"])     # beide erlaubt
        kerzen = [{"u": {"symbol": "X"}, "e": {"kerzen": [["2026-01-05", 1, 1, 1, 1, 0]]}}]
        db2, ev2 = A.signale_fortschreiben(db, [e], kerzen, self.JETZT)
        self.assertEqual(ev2, [])                                                  # keine gegenseitige Invalidierung
        self.assertEqual(len(SIG.offen(SIG.stand(db2))), 2)
        e2 = copy.deepcopy(e)
        e2["technik"]["datum"] = "2026-01-06"                                      # Gegensignal eines spaeteren Tags
        e2["long"]["entscheidung"]["stufe"] = "kein"
        db3, ev3 = A.signale_fortschreiben(db2, [e2], kerzen, self.JETZT)
        self.assertIn("invalidierung", [x["art"] for x in ev3])

    def test_chief_kombi_signal(self):
        bew = {"score": 40, "crv": 1.0, "bestaetigungen": 1, "hist_validiert": False, "setups": [("L_rsi", 2)]}
        k = [{"text": "RSI-Wende aufwärts + Trend auf"}]
        ris, aud = {"veto": False, "gruende": []}, {"ok": False, "kritisch": ["Score-Modell für long nicht validiert"]}
        ch = A.chief(bew, ris, aud, A.EINSTELLUNGEN, True, True, k)
        self.assertEqual((ch["stufe"], ch["email"], ch.get("kombi")), ("einstieg", True, True))
        self.assertEqual(A.chief(bew, {"veto": True, "gruende": ["x"]}, aud, A.EINSTELLUNGEN, True, True, k)["stufe"],
                         "beobachtung")
        self.assertNotEqual(A.chief(bew, ris, aud, A.EINSTELLUNGEN, True, False, k)["stufe"], "einstieg")

    def test_nur_ausgewaehlte_indizes(self):
        werte = _werte(symbole=("AAA", "^GSPC", "^NDX", "^GDAXI"))
        scan, _, _ = A.lauf(werte, self.JETZT, _modell(False), None, [], {})                  # Standard: NDX + DAX
        self.assertEqual(sorted(e["symbol"] for e in scan["werte"]), ["^GDAXI", "^NDX"])
        scan, _, _ = A.lauf(werte, self.JETZT, _modell(False), None, [], {}, {"indizes": ["^GSPC"]})
        self.assertEqual([e["symbol"] for e in scan["werte"]], ["^GSPC"])
        scan, _, _ = A.lauf(werte, self.JETZT, _modell(False), None, [], {}, {"universum": "alle"})
        self.assertEqual(len(scan["werte"]), 4)
        # offene Signale eines nicht mehr ueberwachten Werts werden mit Vermerk geschlossen (nur anhaengen)
        einst_alle = {"universum": "alle", "score": 0, "crv": 0.0, "bestaetigungen": 0, "fruehwarnung_score": 1,
                      "beobachtung_score": 0, "min_crv_veto": 0.0, "max_risiko_pct": {"aktie": 1, "index": 1}}
        _, db, _ = A.lauf(werte, self.JETZT, _modell(True), None, [], {}, einst_alle)
        offen_aaa = SIG.offen(SIG.stand(db), "AAA")
        self.assertTrue(offen_aaa)
        if offen_aaa:
            _, db2, _ = A.lauf(werte, self.JETZT, _modell(True), db, [], {}, dict(einst_alle, universum="indizes"))
            st2 = SIG.stand(db2)
            for sid in offen_aaa:
                self.assertEqual(st2[sid]["status"], "invalidiert")
                self.assertEqual(st2[sid]["verlauf"]["grund"], "Wert wird nicht mehr überwacht")
            self.assertEqual(db2["eintraege"][:len(db["eintraege"])], db["eintraege"])
            # gestoerter Lauf (keine Ergebnisse) schliesst nichts
            db3, _ = A.signale_fortschreiben(db, [], [], self.JETZT)
            self.assertEqual(len(SIG.offen(SIG.stand(db3))), len(SIG.offen(SIG.stand(db))))
        uni, _ = A.TD.universum_nach_einstellung({"universum": "indizes"}, lambda: {"US0378331005": {}}, None)
        self.assertEqual(sorted(u["symbol"] for u in uni), ["^DJI", "^GDAXI", "^GSPC", "^NDX", "^VIX"])

    def test_makro_meldungen(self):
        w = {"u": {"name": "NVIDIA CORP. DL-,001", "symbol": "NVDA"}}
        m = A.makro(w, [{"titel": "Nvidia übertrifft Erwartungen"}, {"titel": "DAX schließt fester"}], {"vix": 20})
        self.assertEqual(len(m["meldungen"]), 1)
        self.assertTrue(m["offene_risiken"])


class _Antwort:
    def __init__(self, daten, status=200):
        self.status_code, self._d = status, daten

    def json(self):
        return self._d


def _fake_get(url, params=None, headers=None, timeout=None):
    if "search" in url:
        return _Antwort({"quotes": []})
    sym = url.rsplit("/", 1)[-1]
    k = _kerzen(800, seed=sum(map(ord, sym)), start=datetime.date(2023, 3, 1))
    ts = [int(datetime.datetime.fromisoformat(x[0] + "T15:00:00+00:00").timestamp()) for x in k]
    return _Antwort({"chart": {"result": [{"meta": {"exchangeTimezoneName": "UTC", "instrumentType": "EQUITY",
                                                     "currency": "USD"}, "timestamp": ts,
                                            "indicators": {"quote": [{"open": [x[1] for x in k], "high": [x[2] for x in k],
                                                                      "low": [x[3] for x in k], "close": [x[4] for x in k],
                                                                      "volume": [x[5] for x in k]}]}}]}})


def _app():
    import copy as _c
    import streamlit as st
    import test_ti_agenten as T_
    import ti_ui
    sp = st.session_state.setdefault("_speicher", {})

    def lesen(p, d):
        return _c.deepcopy(sp.get(p, d)), True

    def akt(p, f, d=None, msg=""):
        neu = f(_c.deepcopy(sp.get(p, d)))
        if neu is None:                                  # wie github_store: None = nichts schreiben
            return True, sp.get(p, d)
        sp[p] = neu
        return True, sp[p]
    ti_ui.seite({"lesen": lesen, "aktualisiere": akt, "speichern": True, "get": T_._fake_get, "isins": lambda: {},
                 "ohlc": lambda: {}, "sentiment": lambda: {}, "news": lambda: {"eintraege": []}})


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert - laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)")
class Oberflaeche(unittest.TestCase):
    def test_scan_bereiche_chart_einstellungen(self):
        at = AppTest.from_function(_app, default_timeout=240).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["ti_bereich"], "Signalübersicht")  # Signalübersicht zuerst
        self.assertTrue(any("Was wurde wann" in str(c.proto) for c in at.get("plotly_chart"))
                        or any("Keine Trigger" in x.value for x in at.info))
        at.number_input(key="ti_ext_wert").set_value(24000.0)
        at.button(key="FormSubmitter:ti_ext_form-Marke speichern").click().run()
        self.assertFalse(at.exception)
        elog = at.session_state["_speicher"]["state/ti/extern_marken.json"]
        self.assertEqual(elog["eintraege"][-1]["art"], "marke")
        self.assertEqual(elog["eintraege"][-1]["daten"]["wert"], 24000.0)
        self.assertEqual(SIG.kette_pruefen(elog), (True, None))
        for zr in ("1 Woche", "Alles"):
            at.segmented_control(key="ti_ueb_zr").set_value(zr).run()
            self.assertFalse(at.exception, zr)
        at.selectbox(key="ti_ueb_ri").set_value("short").run()
        at.selectbox(key="ti_ueb_ev").set_value("A").run()
        self.assertFalse(at.exception)
        at.segmented_control(key="ti_bereich").set_value("Übersicht").run()
        self.assertTrue(any("Noch kein Scan" in x.value for x in at.info))
        at.button(key="ti_scan_btn").click().run()
        self.assertFalse(at.exception)
        sp = at.session_state["_speicher"]
        self.assertIn("state/ti/scan.json", sp)
        self.assertEqual(SIG.kette_pruefen(sp["state/ti/signale.json"]), (True, None))
        self.assertEqual(sorted(e["symbol"] for e in sp["state/ti/scan.json"]["werte"]), ["^GDAXI", "^NDX"])
        at.segmented_control(key="ti_bereich").set_value("Signal-Qualität").run()
        self.assertFalse(at.exception)
        import ti_asio_lebenszyklus as LZ
        k = LZ.schluessel("^NDX", "1d", "short")
        at.session_state["_speicher"][LZ.PFAD] = {
            "version": "v1", "stand": "2026-11-30T12:00:00+00:00", "ruecknahmen": {},
            "muster": {k: {"status": "gesperrt", "grund": "Test", "nur_mit_trend": False, "kennzahlen": {"n_eff": 54},
                           "seit": "2026-11-30T12:00:00+00:00", "automatisch": True}},
            "vorschlaege": {LZ.schluessel("^GDAXI", "1d", "long"): {"status": "validiert", "nur_mit_trend": False,
                                                                   "grund": "x", "kennzahlen": {}}}}
        at.session_state["_speicher"][LZ.PFAD]["muster"][LZ.schluessel("^GDAXI", "1d", "long")] = {
            "status": "gesperrt", "grund": "alt", "nur_mit_trend": False, "kennzahlen": {"n_eff": 43}}
        at.run()
        self.assertFalse(at.exception)
        at.button(key="ti_lz_zur_btn").click().run()                      # Ruecknahme des ersten gesperrten
        self.assertFalse(at.exception)
        lz_log = at.session_state["_speicher"][LZ.LOG_PFAD]
        self.assertEqual(lz_log["eintraege"][-1]["art"], "ruecknahme")
        at.button(key="ti_lz_ok_" + LZ.schluessel("^GDAXI", "1d", "long")).click().run()
        self.assertEqual(at.session_state["_speicher"][LZ.PFAD]["muster"][LZ.schluessel("^GDAXI", "1d", "long")]
                         ["status"], "validiert")
        self.assertEqual(SIG.kette_pruefen(at.session_state["_speicher"][LZ.LOG_PFAD]), (True, None))
        import ti_asio_challenger as CC
        reg = CC.leeres_register()
        reg["kandidaten"]["q095"] = {"status": "freigabefähig", "text": "lockerer", "zweck": "z", "params":
                                     {"quantil": 0.95}, "filter": None, "regeln": [[1, "Daten", True, "ok"]],
                                     "kurz": {"holdout_champion": 0.0001, "holdout_challenger": 0.001, "p": 0.01},
                                     "modell_pfad": f"{CC.MODELL_ORDNER}/q095.json"}
        at.session_state["_speicher"][CC.REGISTER] = reg
        at.session_state["_speicher"]["state/ti/trigger_modell.json"] = {"stand": "x", "indizes": {}}
        at.run()
        at.button(key="ti_cc_ok_q095").click().run()
        self.assertFalse(at.exception)
        sp_ = at.session_state["_speicher"]
        self.assertEqual(sp_[CC.REGISTER]["aktiv"]["id"], "q095")
        self.assertIn(f"{CC.MODELL_ORDNER}/sicherung_champion.json", sp_)          # Wiederherstellungspunkt
        at.button(key="ti_cc_zurueck").click().run()
        self.assertEqual(at.session_state["_speicher"][CC.REGISTER]["aktiv"]["id"], "champion")
        self.assertEqual(SIG.kette_pruefen(at.session_state["_speicher"][CC.OPT_LOG]), (True, None))
        at.segmented_control(key="ti_bereich").set_value("ASIO-Agent").run()
        self.assertFalse(at.exception)
        at.button(key="ti_asio_pdf_btn").click().run()
        self.assertFalse(at.exception)
        try:
            import matplotlib  # noqa: F401
            self.assertTrue(at.session_state["ti_asio_pdf"][:5] == b"%PDF-")
        except ImportError:
            self.assertIsNone(at.session_state["ti_asio_pdf"])                 # ohne matplotlib: Hinweis statt PDF
        at.segmented_control(key="ti_bereich").set_value("Signal-Qualität").run()
        at.selectbox(key="ti_q_art").set_value("hauptsignal").run()
        at.segmented_control(key="ti_q_idx").set_value("^GDAXI").run()
        self.assertFalse(at.exception)
        for b in ("Signalübersicht", "ASIO-Agent", "Signal-Qualität", "Trigger", "Super-Chancen", "Indizes", "Historie", "Scanner", "Long", "Short", "Watchlist", "Signale", "Performance", "Agenten", "E-Mails",
                  "Einstellungen"):
            at.segmented_control(key="ti_bereich").set_value(b).run()
            self.assertFalse(at.exception, b)
        at.number_input(key="ti_e_score").set_value(90)
        at.button(key="FormSubmitter:ti_einst_form-Speichern").click().run()
        self.assertEqual(at.session_state["_speicher"]["state/ti/einstellungen.json"]["score"], 90)
        at.segmented_control(key="ti_bereich").set_value("Long").run()
        btn = [b for b in at.button if b.key and b.key.startswith("ti_ch_long_")]
        if btn:
            btn[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(any(c.key == "ti_chart" for c in at.get("plotly_chart")))


if __name__ == "__main__":
    unittest.main()
