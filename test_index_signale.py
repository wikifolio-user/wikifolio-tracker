"""Tests fuer index_signale.py (Rechenkern) und index_signale_ui.py (Oberflaeche, ohne Netz)."""
import datetime
import math
import unittest
from zoneinfo import ZoneInfo

import index_signale as S

BERLIN = ZoneInfo("Europe/Berlin")
NY = ZoneInfo("America/New_York")


def _antwort(punkte, kurs=None, zeit=None):
    """Yahoo-artige Antwort aus [(datetime, o, h, l, c)]."""
    return {"chart": {"result": [{
        "meta": {"regularMarketPrice": kurs, "regularMarketTime": int(zeit.timestamp()) if zeit else None},
        "timestamp": [int(p[0].timestamp()) for p in punkte],
        "indicators": {"quote": [{"open": [p[1] for p in punkte], "high": [p[2] for p in punkte],
                                  "low": [p[3] for p in punkte], "close": [p[4] for p in punkte]}]}}]}}


def _tage(n, start=100.0, schritt=0.5, ab=datetime.date(2020, 1, 1)):
    """n Werktags-Kerzen mit stetigem Trend."""
    aus, d, c = [], ab, start
    while len(aus) < n:
        if d.weekday() < 5:
            o = c
            c = c + schritt
            aus.append([d.isoformat(), o, max(o, c) + 0.2, min(o, c) - 0.2, c])
        d += datetime.timedelta(days=1)
    return aus


class Parsen(unittest.TestCase):
    def test_intraday_nur_handelszeit_und_abgeschlossen(self):
        tag = datetime.date(2026, 12, 29)
        p = [(datetime.datetime.combine(tag, datetime.time(8, 45), BERLIN), 1, 2, 0.5, 1.5),   # vor Handelsbeginn
             (datetime.datetime.combine(tag, datetime.time(9, 0), BERLIN), 10, 12, 9, 11),
             (datetime.datetime.combine(tag, datetime.time(9, 15), BERLIN), 11, 13, 10, 12),
             (datetime.datetime.combine(tag, datetime.time(9, 28), BERLIN), 12, 14, 11, 13.5)]   # Live-Zeile
        jetzt = datetime.datetime.combine(tag, datetime.time(9, 29), BERLIN)
        e = S.yahoo_parsen(_antwort(p, 13.5, jetzt), "^GDAXI", "15m", jetzt)
        self.assertEqual([k[0] for k in e["kerzen"]], ["2026-12-29T09:00"])
        self.assertEqual(e["laufend"][0], "2026-12-29T09:15")          # 9:28 auf das 9:15-Raster gelegt
        self.assertEqual(e["laufend"][2], 14)                           # Hoch aus beiden Zeilen
        self.assertEqual(e["kurs"], 13.5)
        spaeter = datetime.datetime.combine(tag, datetime.time(9, 31), BERLIN)
        e = S.yahoo_parsen(_antwort(p, 13.5, jetzt), "^GDAXI", "15m", spaeter)
        self.assertEqual(len(e["kerzen"]), 2)
        self.assertIsNone(e["laufend"])

    def test_tag_unvollstaendig_und_ohne_kurs(self):
        p = [(datetime.datetime(2026, 12, 28, 9, 0, tzinfo=BERLIN), 10, 11, 9, 10.5),
             (datetime.datetime(2026, 12, 29, 9, 0, tzinfo=BERLIN), None, None, None, None)]
        jetzt = datetime.datetime(2026, 12, 29, 12, 0, tzinfo=BERLIN)
        e = S.yahoo_parsen(_antwort(p), "^GDAXI", "1d", jetzt)
        self.assertEqual([k[0] for k in e["kerzen"]], ["2026-12-28"])
        self.assertEqual(e["kurs"], 10.5)                               # ohne Meta-Kurs: letzter Schluss

    def test_tage_aus_stunden_ergaenzt(self):
        tage = [["2026-12-28", 10, 11, 9, 10.5]]
        h1 = {"kerzen": [["2026-12-29T09:00", 10, 12, 9.5, 11], ["2026-12-29T17:00", 11, 13, 10, 12.5]],
              "laufend": None}
        jetzt = datetime.datetime(2026, 12, 30, 1, 0, tzinfo=BERLIN)
        aus, lauf = S.tage_ergaenzen(tage, None, h1, "^GDAXI", jetzt)
        self.assertEqual(aus[-1], ["2026-12-29", 10, 13, 9.5, 12.5])
        self.assertIsNone(lauf)
        aus, lauf = S.tage_ergaenzen(tage, None, h1, "^GDAXI", datetime.datetime(2026, 12, 29, 15, 0, tzinfo=BERLIN))
        self.assertEqual(len(aus), 1)
        self.assertEqual(lauf[0], "2026-12-29")


class Buendeln(unittest.TestCase):
    def test_vier_stunden_ab_handelsbeginn(self):
        k = [[f"2026-12-29T{h:02d}:00", 10 + h, 20 + h, 5 + h, 11 + h] for h in range(9, 18)]
        jetzt = datetime.datetime(2026, 12, 29, 18, 0, tzinfo=BERLIN)
        aus = S.buendeln(k, 240, "^GDAXI", jetzt)
        self.assertEqual([a[0] for a in aus], ["2026-12-29T09:00", "2026-12-29T13:00"])
        self.assertEqual(aus[0][1:], [19, 32, 14, 23])                  # o aus 9 Uhr, c aus 12 Uhr
        self.assertEqual(aus[1][4], 28)

    def test_laufendes_buendel_faellt_weg(self):
        k = [["2026-12-29T09:30", 1, 2, 0.5, 1.5], ["2026-12-29T10:30", 1, 2, 0.5, 1.5]]
        jetzt = datetime.datetime(2026, 12, 29, 11, 45, tzinfo=NY)
        self.assertEqual(S.buendeln(k, 240, "^GSPC", jetzt), [])

    def test_woche_und_monat(self):
        tage = _tage(30, ab=datetime.date(2026, 11, 2))
        jetzt = datetime.datetime(2026, 12, 30, 1, 0, tzinfo=BERLIN)
        w = S.verdichten(tage, "1wk", "^GDAXI", jetzt)
        m = S.verdichten(tage, "1mo", "^GDAXI", jetzt)
        self.assertEqual(w[0][0], "2026-11-02")
        self.assertTrue(all(datetime.date.fromisoformat(x[0]).weekday() == 0 for x in w))
        self.assertEqual(len(m), 1)                                     # Dezember laeuft noch


class Analyse(unittest.TestCase):
    def test_aufwaertstrend_stark_bullisch(self):
        a = S.analysieren(_tage(700))
        self.assertEqual(a["stufe"], "Stark bullisch")
        self.assertEqual(a["wertung"], 1.0)
        self.assertEqual(a["ordnung"], {"EMA": "auf", "SMA": "auf"})
        self.assertEqual(a["ziele"]["oben"], [])
        self.assertEqual(a["ziele"]["unten"][0][0], "EMA 50")
        self.assertTrue(any("über allen 6" in x for x in a["saetze"]))

    def test_abwaertstrend_und_ziele(self):
        a = S.analysieren(_tage(700, start=1000, schritt=-0.5), kurs=None)
        self.assertEqual(a["stufe"], "Stark bärisch")
        self.assertEqual(len(a["ziele"]["oben"]), 3)
        self.assertEqual(a["ziele"]["unten"], [])
        n, w, p = a["ziele"]["oben"][0]
        self.assertGreater(w, a["kurs"])
        self.assertGreater(p, 0)

    def test_zu_wenig_historie(self):
        a = S.analysieren(_tage(120))
        self.assertIsNone(a["linien"][("SMA", 200)]["wert"])
        self.assertIn("zu wenig Historie", a["linien"][("SMA", 200)]["grund"])
        self.assertNotIn("SMA", a["kreuz"])
        self.assertFalse(a["linien"][("EMA", 50)]["eingeschwungen"])

    def test_frisches_golden_cross(self):
        k = _tage(400, start=500, schritt=-1) + _tage(130, start=100, schritt=3, ab=datetime.date(2024, 1, 1))
        a = S.analysieren(k)
        self.assertEqual(a["kreuz"]["EMA"]["art"], "golden")
        self.assertIsNotNone(a["kreuz"]["EMA"]["vor"])

    def test_stufen_und_gesamt(self):
        self.assertEqual(S.stufe(0.5)[0], "Stark bullisch")
        self.assertEqual(S.stufe(0.1)[0], "Bullisch")
        self.assertEqual(S.stufe(0.0)[0], "Neutral")
        self.assertEqual(S.stufe(-0.1)[0], "Bärisch")
        self.assertEqual(S.stufe(-0.5)[0], "Stark bärisch")
        self.assertEqual(S.stufe(None)[0], "Keine Daten")
        w, t, _ = S.gesamt({"1d": {"wertung": 1.0}, "15m": {"wertung": -1.0}, "1wk": None})
        self.assertAlmostEqual(w, (3 - 1) / 4)


class Marken(unittest.TestCase):
    def test_fibonacci(self):
        f = S.fib_stufen(100, 200, "auf", "x")
        werte = {round(x["stufe"], 3): x["wert"] for x in f}
        self.assertAlmostEqual(werte[0.382], 161.8)
        self.assertAlmostEqual(werte[0.5], 150)
        self.assertAlmostEqual(werte[1.618], 261.8)
        self.assertTrue(any(x["name"].startswith("38,2 % Korrektur") for x in f))
        g = S.fib_stufen(100, 200, "ab", "x")
        self.assertAlmostEqual({round(x["stufe"], 3): x["wert"] for x in g}[0.618], 161.8)
        self.assertEqual(S.fib_stufen(200, 100), [])
        auto = S.fib_auto(_tage(200), 120)
        self.assertEqual(auto["richtung"], "auf")

    def test_pivots(self):
        p = S.pivots(["d", 0, 110, 90, 100])
        self.assertAlmostEqual(p["P"], 100)
        self.assertAlmostEqual(p["R1"], 110)
        self.assertAlmostEqual(p["S1"], 90)

    def test_marken_und_naechste(self):
        tage = _tage(700)
        tage[-5:] = [[k[0], k[1] + 30, k[2] + 30, k[3] + 30, k[4] + 30] for k in tage[-5:]]   # Gap Up
        roh = {"1d": {"kerzen": tage, "kurs": tage[-1][4], "kurs_zeit": datetime.datetime(2022, 1, 1, tzinfo=BERLIN),
                      "laufend": None}, "fehler": []}
        ia = S.index_analyse(roh, "^GDAXI", datetime.datetime(2030, 1, 1, tzinfo=BERLIN))
        liste = S.marken(ia, None, [{"id": "a", "name": "Mein Ziel", "kurs": tage[-1][4] * 1.1}],
                         [{"id": "b", "name": "H1", "tief": 100, "hoch": 200, "richtung": "auf"}])
        arten = {m["art"] for m in liste}
        self.assertTrue({"linie", "gap", "fib", "hochtief", "pivot", "eigene"} <= arten)
        self.assertEqual(liste, sorted(liste, key=lambda m: -m["wert"]))
        ob, un = S.naechste(liste, 2)
        self.assertTrue(all(m["wert"] > ia["kurs"] for m in ob))
        self.assertTrue(all(m["wert"] <= ia["kurs"] for m in un))
        self.assertTrue(any("Mein Ziel" == m["name"] for m in liste))
        nur = S.marken(ia, {"eigene"}, [{"id": "a", "name": "X", "kurs": 5}])
        self.assertEqual([m["name"] for m in nur], ["X"])
        self.assertIn("Gesamtbild", S.zusammenfassung(ia, liste))

    def test_gleiche_buendeln(self):
        b = S.buendeln_gleiche([{"name": "A", "wert": 100.0, "art": "hochtief"},
                                {"name": "B", "wert": 100.001, "art": "fib"},
                                {"name": "C", "wert": 90.0, "art": "gap"}])
        self.assertEqual([m["name"] for m in b], ["A · B", "C"])


class EigeneDaten(unittest.TestCase):
    def test_hinzufuegen_entfernen(self):
        d, f = S.marke_hinzufuegen(None, "^GDAXI", "Ziel", "31.400,50")
        self.assertIsNone(f)
        self.assertEqual(d["marken"]["^GDAXI"][0]["kurs"], 31400.5)
        self.assertIsNotNone(S.marke_hinzufuegen(d, "^GDAXI", "", "1")[1])
        self.assertIsNotNone(S.marke_hinzufuegen(d, "^GDAXI", "x", "abc")[1])
        self.assertIsNotNone(S.marke_hinzufuegen(d, "FOO", "x", "1")[1])
        d, f = S.fib_hinzufuegen(d, "^NDX", "H1", "22.841", "30.762", "ab")
        self.assertIsNone(f)
        self.assertIsNotNone(S.fib_hinzufuegen(d, "^NDX", "x", "2", "1")[1])
        eid = d["marken"]["^GDAXI"][0]["id"]
        d = S.entfernen(d, "marken", "^GDAXI", eid)
        self.assertNotIn("^GDAXI", d["marken"])
        self.assertEqual(len(d["fibs"]["^NDX"]), 1)
        self.assertEqual(S.normalisieren({"marken": {"FOO": [{"id": 1}]}, "x": 1}), S.leer())

    def test_format(self):
        self.assertEqual(S.de(28298.5), "28.298,50")
        self.assertEqual(S.pct(1.234), "+1,23 %")
        self.assertEqual(S.de(float("nan")), "–")



class Indikatoren(unittest.TestCase):
    def test_reihen_und_wertung_aufwaerts(self):
        import index_indikatoren as IND
        k, c = [], 100.0
        for i in range(400):       # beschleunigter Anstieg (bei einer exakt linearen Reihe waere MACD = Signal)
            o, c = c, c * 1.002
            k.append([(datetime.date(2020, 1, 1) + datetime.timedelta(days=i)).isoformat(), o, c + 0.1, o - 0.1, c])
        a = IND.auswerten(k)
        self.assertEqual(set(a["stimmen"]), {"macd", "rsi", "wt", "sqz", "dmi"})
        self.assertGreater(a["werte"]["rsi"], 50)
        self.assertGreater(a["werte"]["pdi"], a["werte"]["mdi"])
        self.assertGreaterEqual(a["werte"]["adx"], IND.ADX_TREND)
        self.assertGreater(a["wertung"], 0.5)
        self.assertEqual(IND.auswerten(k[:30])["wertung"], None)

    def test_macd_wavetrend_dmi_abwaerts(self):
        import numpy as np

        import index_indikatoren as IND
        k = _tage(400, start=1000, schritt=-0.5)
        a = IND.auswerten(k)
        self.assertLess(a["wertung"], 0)
        _, h, lo, c = IND._arr(k)
        pdi, mdi, adx = IND.dmi(h, lo, c)
        self.assertTrue(np.nanmax(adx) <= 100 and np.nanmin(adx) >= 0)
        self.assertLess(pdi[-1], mdi[-1])

    def test_squeeze_bei_seitwaerts(self):
        import math as m

        import index_indikatoren as IND
        k, d = [], datetime.date(2020, 1, 1)
        for i in range(200):        # erst grosse, dann winzige Schwankungen -> Squeeze
            amp = 20 if i < 150 else 0.2
            c = 100 + amp * m.sin(i / 2)
            k.append([(d + datetime.timedelta(days=i)).isoformat(), c, c + 2, c - 2, c])   # weite Kerzen, enge Schluesse
        _, h, lo, c = IND._arr(k)
        _, an = IND.squeeze(h, lo, c)
        self.assertEqual(an[-1], 1.0)

    def test_trendlinie_richtung(self):
        import index_indikatoren as IND
        _, _, _, c = IND._arr(_tage(100))
        _, r = IND.trendlinie(c, "EMA", 20)
        self.assertEqual(r[-1], 1)

    def test_zusatz_zeitrahmen(self):
        import index_indikatoren as IND
        t = _tage(10)
        self.assertEqual(len(IND.tage_buendeln(t, 4)), 2)
        self.assertEqual(IND.tage_buendeln(t, 4)[0][4], t[3][4])
        ia = {"symbol": "^GDAXI", "kerzen": {"1d": t, "1wk": t[:6]}}
        self.assertEqual(len(IND.chart_kerzen(ia, "2wk", S.buendeln)), 3)
        self.assertEqual(IND.chart_kerzen(ia, "1d", S.buendeln), t)

    def test_doppeltop_und_ex(self):
        import index_indikatoren as IND

        def reihe(werte):
            d, aus = datetime.date(2026, 1, 1), []
            for i, c in enumerate(werte):
                aus.append([(d + datetime.timedelta(days=i)).isoformat(), c, c + 0.5, c - 0.5, c])
            return aus
        auf = [100 + i for i in range(20)]
        ab = [120 - i for i in range(10)]
        mitte = [110 + i for i in range(10)]
        top = auf + ab + mitte + [120 - i for i in range(15)]           # zwei Hochs bei ~120
        m = IND.muster(reihe(top))
        tops = [x for x in m if x["art"] == "top"]
        self.assertEqual(len(tops), 1)
        self.assertTrue(tops[0]["name"].startswith("Doppeltop"))
        self.assertFalse(tops[0]["ex"])
        self.assertLess(tops[0]["nacken"], tops[0]["wert"])
        m = IND.muster(reihe(top + [110 + 2 * i for i in range(10)]))  # spaeter ueberwunden
        self.assertTrue(any(x["name"].startswith("(Ex) Doppeltop") for x in m))

    def test_ath_abstand(self):
        import index_indikatoren as IND
        ath, _, p = IND.ath_abstand([["2026-01-01", 1, 200, 1, 150]], 150)
        self.assertEqual(ath, 200)
        self.assertAlmostEqual(p, -25)

    def test_kombi(self):
        self.assertEqual(S.kombi(1.0, 0.0), 0.5)
        self.assertEqual(S.kombi(1.0, None), 1.0)
        self.assertEqual(S.kombi(1.0, -1.0, "ind"), -1.0)
        self.assertEqual(S.kombi(1.0, -1.0, "linien"), 1.0)


try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except Exception:          # CI ohne Streamlit
    OBERFLAECHE = False


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert")
class Seite(unittest.TestCase):
    @staticmethod
    def _app():
        import datetime as dt

        import index_signale_ui as U

        class Antwort:
            status_code = 200

            def __init__(self, d):
                self.d = d

            def json(self):
                return self.d

        def get(url, params=None, **_):
            jetzt = dt.datetime.now(dt.timezone.utc)
            iv = params["interval"]
            schritt = {"15m": dt.timedelta(minutes=15), "60m": dt.timedelta(hours=1)}.get(iv, dt.timedelta(days=1))
            n = 900 if iv != "1d" else 1500
            ts, o, h, lo, c = [], [], [], [], []
            t, wert = jetzt - schritt * n * 3, 1000.0
            while t < jetzt - schritt:
                t += schritt
                wert += 0.3
                ts.append(int(t.timestamp()))
                o.append(wert - 0.3)
                h.append(wert + 1)
                lo.append(wert - 1.3)
                c.append(wert)
            return Antwort({"chart": {"result": [{"meta": {"regularMarketPrice": wert,
                                                           "regularMarketTime": ts[-1]},
                                                  "timestamp": ts, "indicators": {"quote": [
                                                      {"open": o, "high": h, "low": lo, "close": c}]}}]}})

        U.seite({"get": get, "direkt": True, "speichern": False})

    def test_seite_und_eigene_marke(self):
        at = AppTest.from_function(self._app, default_timeout=120)
        at.run()
        self.assertFalse(at.exception, [str(e.value) for e in at.exception])
        text = " ".join(m.value for m in at.markdown)
        self.assertIn("Signal-Matrix", text)
        self.assertIn("Nikkei 225", text)
        self.assertIn("Stark bullisch", text)
        at.text_input(key="is_m_name").input("Mein Ziel")
        at.text_input(key="is_m_kurs").input("99.999")
        at.button[[b.label for b in at.button].index("➕ Marke hinzufügen")].click()
        at.run()
        self.assertFalse(at.exception, [str(e.value) for e in at.exception])
        self.assertEqual(at.session_state["is_daten"]["marken"]["^GDAXI"][0]["name"], "Mein Ziel")
        at.pills(key="is_art").set_value("EMA")
        at.run()
        self.assertFalse(at.exception, [str(e.value) for e in at.exception])
        for tf in ("4h", "2h", "4d", "2wk"):
            at.selectbox(key="is_chart_tf").set_value(tf)
            at.run()
            self.assertFalse(at.exception, [str(e.value) for e in at.exception])
        at.pills(key="is_quelle").set_value("ind")
        at.multiselect(key="is_felder").set_value(["macd", "rsi", "adx"])
        at.run()
        self.assertFalse(at.exception, [str(e.value) for e in at.exception])


if __name__ == "__main__":
    unittest.main()
