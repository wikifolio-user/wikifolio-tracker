"""Tests Trading Intelligence - Intraday-Daten (HistData/Yahoo) und BUY/SHORT-Trigger (5/15/30/60 Min., Tag).
Synthetische Daten, kein Netz, keine Orders."""
import datetime
import io
import os
import tempfile
import unittest
import zipfile

import numpy as np

import ti_intraday as I
import ti_trigger as TR
from test_ti import _kerzen

UTC = datetime.timezone.utc


def _minuten(tage=3, start=datetime.datetime(2024, 3, 4, 13, 0, tzinfo=UTC)):
    """1-Minuten-Werte (UTC) ueber mehrere Tage, 13:00-22:00 UTC (deckt NY 9:30-16:00 ab)."""
    aus, p = [], 100.0
    for d in range(tage):
        t0 = start + datetime.timedelta(days=d)
        for m in range(9 * 60):
            t = t0 + datetime.timedelta(minutes=m)
            p *= 1 + 0.0001 * ((m * 7919) % 13 - 6) / 6
            aus.append((int(t.timestamp()), p, p * 1.0005, p * 0.9995, p))
    return aus


class Intraday(unittest.TestCase):
    def test_zip_parsen(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("DAT_ASCII_NSXUSD_M1_2024.csv", "20240102 093000;100;101;99;100.5;0\n20240102 093100;x;1;1;1;0\n")
        m = I.minuten_aus_zip(buf.getvalue())
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0][0], int(datetime.datetime(2024, 1, 2, 14, 30, tzinfo=UTC).timestamp()))   # EST -> UTC

    def test_zusammenfassen_nur_handelszeit_ohne_laufende_kerze(self):
        m = _minuten(2)
        k = I.zusammenfassen(m, "^NDX", 30)
        self.assertEqual(k[0][0], "2024-03-04T09:30")
        self.assertEqual(sum(1 for x in k if x[0].startswith("2024-03-04")), 13)          # 9:30-16:00 = 13 x 30 min
        self.assertTrue(all("09:30" <= x[0][11:] < "16:00" for x in k))
        jetzt = datetime.datetime(2024, 3, 5, 15, 10, tzinfo=UTC)                         # 10:10 New York
        k2 = I.zusammenfassen(m, "^NDX", 30, jetzt)
        self.assertEqual(k2[-1][0], "2024-03-05T09:30")                                   # 10:00-Kerze laeuft noch
        self.assertAlmostEqual(k[0][2], max(x[2] for x in m if datetime.datetime.fromtimestamp(x[0], UTC).strftime(
            "%H:%M") >= "14:30" and datetime.datetime.fromtimestamp(x[0], UTC).strftime("%H:%M") < "15:00"
            and datetime.datetime.fromtimestamp(x[0], UTC).date() == datetime.date(2024, 3, 4)))
        d = I.zusammenfassen(m, "^GDAXI", 60)
        self.assertTrue(all("09:00" <= x[0][11:] < "17:30" for x in d))

    def test_verbinden(self):
        hist = [["2024-03-04T09:30", 1, 1, 1, 1, 0], ["2024-03-05T09:30", 1, 1, 1, 1, 0]]
        jung = [["2024-03-05T09:30", 2, 2, 2, 2, 0], ["2024-03-06T09:30", 3, 3, 3, 3, 0]]
        self.assertEqual([k[0] for k in I.verbinden(hist, jung)], ["2024-03-04T09:30", "2024-03-05T09:30",
                                                                   "2024-03-06T09:30"])
        self.assertEqual(I.verbinden([], jung), jung)

    def test_histdata_laden_schrittweise(self):
        aufrufe = []

        class Antwort:
            def __init__(self, text="", content=b"", code=200):
                self.text, self.content, self.status_code = text, content, code

        class Session:
            def get(self, url, headers=None, timeout=None):
                aufrufe.append(url)
                return Antwort('<input type="hidden" name="tk" id="tk" value="abc" />'
                               '<input type="hidden" name="date" id="date" value="2024" />')

            def post(self, url, data=None, headers=None, timeout=None):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as z:
                    z.writestr("x.csv", "20240102 093000;100;101;99;100.5;0\n")
                return Antwort(content=buf.getvalue())
        ordner = tempfile.mkdtemp()
        jetzt = datetime.datetime(2026, 3, 15, tzinfo=UTC)
        st = {}
        I.histdata_laden(Session(), "^NDX", jetzt, ordner, pause=0, max_neu=4, status=st)
        self.assertFalse(st["vollstaendig"])
        self.assertEqual(len(aufrufe), 4)
        for _ in range(10):
            I.histdata_laden(Session(), "^NDX", jetzt, ordner, pause=0, max_neu=4, status=st)
            if st["vollstaendig"]:
                break
        self.assertTrue(st["vollstaendig"])
        n = len(aufrufe)
        I.histdata_laden(Session(), "^NDX", jetzt, ordner, pause=0, max_neu=4, status=st)
        self.assertEqual(len(aufrufe) - n, 2)                    # nur die beiden juengsten Monate neu
        self.assertEqual(len(os.listdir(ordner)), len(I.perioden(jetzt)))


class Trigger(unittest.TestCase):
    def test_gewichte_nur_aus_vergangenheit(self):
        y = np.random.RandomState(1).normal(0, 0.01, 2000)
        M = np.zeros((2000, 1), bool)
        M[::40, 0] = True
        st = TR.Statistik(y, M, 5)
        w1 = st.gewichte(1000)
        y2 = y.copy()
        y2[996:] += 0.5                                           # Zukunft (und Ergebnisse, die erst danach feststehen)
        self.assertEqual(TR.Statistik(y2, M, 5).gewichte(1000)[0], w1[0])
        y3 = y.copy()
        y3[M[:, 0]] += 0.02                                       # Signal mit echtem Vorteil
        self.assertGreater(TR.Statistik(y3, M, 5).gewichte(1500)[0], 0.3)

    def test_zustand_und_gesamt(self):
        self.assertEqual(TR.zustand(1, 0, 0.5, 0.5), 1)
        self.assertEqual(TR.zustand(0, 1, 0.5, 0.5), -1)
        self.assertEqual(TR.zustand(1, 1, 0.5, 0.5), 2)
        self.assertEqual(TR.zustand(0.1, 0.1, 0.5, 0.5), 0)
        z = {e: {"zustand": "BUY"} for e in ("5m", "15m", "30m")}
        z.update({"60m": {"zustand": "ABWARTEN"}, "1d": {"zustand": "ABWARTEN"}})
        self.assertEqual(TR.gesamt(z), ("BUY", 3))
        z["1d"] = {"zustand": "SHORT"}
        self.assertEqual(TR.gesamt(z)[0], "UNEINHEITLICH")

    def _intraday(self, n_tage, minuten, seed):
        k = _kerzen(n_tage * (390 // minuten), seed=seed, start=datetime.date(2020, 1, 6))
        aus, t = [], datetime.datetime(2020, 1, 6, 9, 30)
        je_tag = 390 // minuten
        for j, x in enumerate(k):
            tag = t.date() + datetime.timedelta(days=(j // je_tag))
            while tag.weekday() >= 5:
                tag += datetime.timedelta(days=2)
            zeit = datetime.datetime.combine(tag, datetime.time(9, 30)) + datetime.timedelta(minutes=(j % je_tag) * minuten)
            aus.append([zeit.strftime("%Y-%m-%dT%H:%M")] + x[1:])
        return aus

    def test_backtest_konfluenz_live(self):
        alt = dict(TR.WARMUP_KERZEN)
        try:
            TR.WARMUP_KERZEN.update({"5m": 2000, "15m": 800, "30m": 400, "60m": 300, "1d": 400})
            kz = {"5m": self._intraday(80, 5, 1), "15m": self._intraday(80, 15, 2), "30m": self._intraday(80, 30, 3),
                  "60m": self._intraday(160, 60, 4), "1d": _kerzen(1500, seed=5, start=datetime.date(2014, 1, 6))}
            erg, konf = TR.alles("^NDX", kz)
            self.assertEqual(set(erg), set(TR.EBENEN))
            for eb, e in erg.items():
                for t in e["trigger"]:
                    self.assertIn(t["richtung"], ("long", "short"))
                    self.assertTrue(t["gruende"])                 # jeder Trigger nennt seine Ausloeser
                z = TR.zusammenfassung(e)
                self.assertIn(z["zustand"], TR.ZUSTAENDE.values())
                self.assertIn("long_alle", z["kennzahlen"])
            self.assertIn(konf["gesamt"], TR.ZUSTAENDE.values())
            m = TR.modell({"^NDX": erg}, {"^NDX": konf}, "2026-11-01T00:00:00+00:00")
            import json
            m = json.loads(json.dumps(m, default=float))
            lv = TR.live(kz["60m"], "60m", m["indizes"]["^NDX"]["ebenen"]["60m"])
            self.assertEqual(lv["zustand"], m["indizes"]["^NDX"]["ebenen"]["60m"]["zustand"])   # gleicher Stand
            self.assertIn("Trigger", TR.markdown(m))
            # kein Repainting: Zustaende einer gekuerzten Reihe = Anfang der vollen Reihe
            e_voll = TR.backtest(kz["60m"], "60m")
            e_teil = TR.backtest(kz["60m"][:-300], "60m")
            n = len(e_teil["zustand"])
            self.assertTrue(np.array_equal(e_teil["zustand"], e_voll["zustand"][:n]))
        finally:
            TR.WARMUP_KERZEN.update(alt)

    def test_waechter(self):
        tr = [{"richtung": "long", "ergebnis": 0.01 if i % 3 else -0.01} for i in range(40)]
        w = TR.waechter(tr, {"long_alle": {"basis_quote": 0.5}, "short_alle": {"basis_quote": 0.5}})
        self.assertEqual(w["long"]["status"], "zuverlässig")
        self.assertEqual(w["short"]["status"], "zu wenige Trigger")
        tr2 = [{"richtung": "long", "ergebnis": -0.01 if i % 3 else 0.01} for i in range(40)]
        self.assertEqual(TR.waechter(tr2, {"long_alle": {"basis_quote": 0.5}})["long"]["status"], "unzuverlässig")


if __name__ == "__main__":
    unittest.main()


class Evidenz(unittest.TestCase):
    def _tr(self, werte, start="2000-01-03", tage=30, r="long"):
        d = datetime.date.fromisoformat(start)
        return [{"zeit": (d + datetime.timedelta(days=tage * i)).isoformat(), "richtung": r, "ergebnis": w}
                for i, w in enumerate(werte)]

    def test_stufen_nach_kosten(self):
        gut = self._tr([0.03, 0.01, 0.02, -0.01, 0.025] * 6)
        self.assertEqual(TR.evidenz(gut, "1d", "long")["stufe"], "A")
        knapp = self._tr([0.0011, 0.0009] * 15)                       # brutto im Plus, nach 0,1 % Kosten nicht
        self.assertEqual(TR.evidenz(knapp, "1d", "long")["stufe"], "C")
        wenige = self._tr([0.03, 0.02, 0.01])
        self.assertEqual(TR.evidenz(wenige, "1d", "long")["stufe"], "B")
        self.assertEqual(TR.evidenz(gut, "1d", "short")["stufe"], "C")
        # ueberlappende Trigger (alle 5 Tage) zaehlen auf Tagesebene nur einmal je 28 Tage
        dicht = self._tr([0.02] * 60, tage=5)
        self.assertLess(TR.evidenz(dicht, "1d", "long")["n"], 12)

    def test_echtes_modell_dax_ndx(self):
        import json
        import os
        pfad = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle", "trigger_modell.json")
        m = json.load(open(pfad, encoding="utf-8"))
        ndx_s = TR.evidenz(m["indizes"]["^NDX"]["ebenen"]["1d"]["trigger"], "1d", "short")
        self.assertEqual(ndx_s["stufe"], "C")                          # Audit: NDX Tag Short negativ
        dax_l = TR.evidenz(m["indizes"]["^GDAXI"]["ebenen"]["1d"]["trigger"], "1d", "long")
        self.assertEqual(dax_l["stufe"], "A")                          # Audit: einzige Kombination mit KI > 0


class EbenenMail(unittest.TestCase):
    def test_kosten_und_stufen(self):
        tr = [{"zeit": f"2024-01-{d:02d}T10:00", "richtung": "long", "ergebnis": 0.0004} for d in range(1, 29)]
        self.assertEqual(TR.evidenz(tr, "15m", "long", 0.0)["stufe"], "A")         # ohne Kosten im Plus
        self.assertEqual(TR.evidenz(tr, "15m", "long", 0.0005)["stufe"], "C")      # mit 0,05 % nicht
        self.assertTrue(TR.stufe_erlaubt("B", "B") and TR.stufe_erlaubt("A", "B"))
        self.assertFalse(TR.stufe_erlaubt("C", "B") or TR.stufe_erlaubt("B", "A"))
        self.assertEqual(TR.kosten_aus({"kosten_intraday": 0.0}, "5m"), 0.0)
        self.assertIsNone(TR.kosten_aus({}, "1d"))

    def test_ebenen_mail_und_flattersperre(self):
        import datetime as dt
        import ti_agent as AG
        d = {"name": "DAX 40", "gesamt": "ABWARTEN", "gesamt_anzahl": 1,
             "ebenen": {eb: {"zustand": "BUY" if eb == "30m" else "ABWARTEN", "zeit": "2026-11-30T10:30",
                             "kurs": 19000.0, "long_aktiv": [["L_rsi", 0.2]], "short_aktiv": []} for eb in TR.EBENEN},
             "evidenz": {"30m": {"long": {"stufe": "B", "n": 95, "mittel": 0.0012, "quote": 0.55, "unten": -0.0007,
                                          "kosten": 0.0, "text": "Evidenz B"}}}}
        p = AG._trigger_mail("^GDAXI", d, {}, "30m", dt.datetime(2026, 11, 30, 10, 45, tzinfo=dt.timezone.utc), "30m")
        self.assertIn("[Trigger 30 Minuten] BUY DAX 40", p["betreff"])
        self.assertIn("Evidenz B", p["betreff"])
        self.assertIn("ca. 4 Stunden", p["text"])
        self.assertEqual(p["signal_id"], "trigger:^GDAXI:30m:long")
        jetzt = dt.datetime(2026, 11, 30, 12, 0, tzinfo=dt.timezone.utc)
        log = {"eintraege": [{"zeit": "2026-11-30T10:45:00+00:00", "signal_id": p["signal_id"], "ok": True}]}
        self.assertTrue(AG._kuerzlich_gemeldet(log, p["signal_id"], jetzt, "30m"))     # innerhalb 4 Std.
        self.assertFalse(AG._kuerzlich_gemeldet(log, p["signal_id"], jetzt + dt.timedelta(hours=4), "30m"))


class SammelMail(unittest.TestCase):
    def test_mehrere_ebenen_eine_mail(self):
        import datetime as dt
        import ti_agent as AG
        d = {"name": "Nasdaq 100", "gesamt": "ABWARTEN", "gesamt_anzahl": 2,
             "ebenen": {eb: {"zustand": "BUY" if eb in ("15m", "30m") else "ABWARTEN", "zeit": "2026-11-30T15:00",
                             "kurs": 21000.0, "long_aktiv": [["L_rsi", 0.2]], "short_aktiv": []} for eb in TR.EBENEN},
             "evidenz": {"15m": {"long": {"stufe": "C", "n": 100, "mittel": -0.0002, "quote": 0.46, "unten": -0.001,
                                          "kosten": 0.0, "text": "Evidenz C"}},
                         "30m": {"long": {"stufe": "B", "n": 80, "mittel": 0.0019, "quote": 0.57, "unten": -0.0004,
                                          "kosten": 0.0, "text": "Evidenz B"}}}}
        p = AG._sammel_mail("^NDX", d, {}, ["15m", "30m"], dt.datetime(2026, 11, 30, 15, 10, tzinfo=dt.timezone.utc))
        self.assertIn("15 Minuten BUY (C)", p["betreff"])
        self.assertIn("30 Minuten BUY (B)", p["betreff"])
        self.assertEqual(p["signal_ids"], ["trigger:^NDX:15m:long", "trigger:^NDX:30m:long"])
        self.assertEqual(p["html"].count("cid:chart"), 1)                      # Chart nur einmal
        self.assertIn("30 Minuten", p["bericht"]["titel"])                     # PDF zur besten Evidenz
        log = {"eintraege": [{"zeit": "2026-11-30T15:10:00+00:00", "signal_ids": p["signal_ids"], "ok": True}]}
        self.assertTrue(AG._kuerzlich_gemeldet(log, "trigger:^NDX:15m:long",
                                               dt.datetime(2026, 11, 30, 16, 0, tzinfo=dt.timezone.utc), "15m"))


class Uebersicht(unittest.TestCase):
    def test_signal_liste_backtest_und_live(self):
        import ti_ui as U
        mi = {"ebenen": {"30m": {"trigger": [{"zeit": "2026-11-20T10:00", "richtung": "long", "kurs": 100.0,
                                              "gruende": [["L_rsi", 0.2]], "gegen": [], "ergebnis": 0.004,
                                              "mfe": 0.006, "mae": -0.001}]}}}
        live = {"verlauf": [
            {"zeit": "2026-11-28T15:00:00+00:00", "index": "^GDAXI", "ebene": "15m", "von": "ABWARTEN", "zu": "SHORT",
             "kerze": "2026-11-28T15:45", "kurs": 101.0, "gruende": [["S_rsi", 0.3]], "gegen": []},
            {"zeit": "2026-11-28T15:00:00+00:00", "index": "^NDX", "ebene": "15m", "von": "ABWARTEN", "zu": "BUY"},
            {"zeit": "2026-11-28T15:00:00+00:00", "index": "^GDAXI", "ebene": "5m", "von": "BUY", "zu": "ABWARTEN"},
            {"zeit": "2026-11-20T09:15:00+00:00", "index": "^GDAXI", "ebene": "30m", "von": "ABWARTEN", "zu": "BUY",
             "kerze": "2026-11-20T10:00"}]}                             # schon im Backtest -> nicht doppelt
        liste, ev = U.signal_liste("^GDAXI", mi, live, {"kosten_intraday": 0.0, "kosten_tag": 0.0})
        self.assertEqual([(x["ebene"], x["richtung"], x["quelle"]) for x in liste],
                         [("15m", "short", "live"), ("30m", "long", "Backtest")])
        self.assertEqual(liste[1]["ergebnis"], 0.004)
        self.assertIn(liste[0]["evidenz"], "ABC")
