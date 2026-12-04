"""Tests Marktbewertung (Shiller-KGV, Buffett-Barometer) - ohne Netz."""
import datetime
import io
import unittest

import ti_bewertung as BW

JETZT = datetime.datetime(2026, 12, 4, 12, tzinfo=datetime.timezone.utc)


class Antwort:
    def __init__(self, code=200, text="", content=b""):
        self.status_code, self.text, self.content = code, text, content


def shiller_zeilen(n=1700, start=1881):
    kopf = [["U.S. Stock Price Data"], [], ["", "S&P", "Dividend", "Earnings", "CPI", "Date", "Long", "Real", "Real",
                                               "Real Total", "Real", "Real TR", "Cyclically", "", "Cyclically"],
            ["", "Comp.", "", "", "", "", "Interest", "", "", "Return", "", "Scaled", "Adjusted", "", "Adjusted TR"],
            ["Date", "P", "D", "E", "CPI", "Fraction", "Rate GS10", "Price", "Dividend", "Price", "Earnings",
             "Earnings", "CAPE", "", "TR CAPE"]]
    zeilen = []
    for i in range(n):
        j, m = start + i // 12, i % 12 + 1
        datum = float(f"{j}.{m:02d}")              # 1881.1 = Oktober (wie in Shillers Datei)
        cape = 10 + 20 * (i % 240) / 240           # 10 .. 30, 20-Jahres-Zyklus
        tr = 100 * 1.06 ** (i / 12)
        zeilen.append([datum, 10 + i, 0, 0, 0, 0, 0, 0, 0, tr, 0, 0, cape if i < n - 2 else "", "", 0])
    return kopf + zeilen


class Fred(unittest.TestCase):
    def test_csv_und_quote(self):
        bip = BW.fred_csv("observation_date,GDP\n2026-01-01,32000\n2026-04-01,32500\n2026-07-01,33056.203\n")
        akt = BW.fred_csv("observation_date,NCBEILQ027S\n2026-01-01,.\n2026-04-01,83050847\n")
        self.assertEqual(len(bip), 3)
        self.assertEqual(akt, [("2026-04-01", 83050847.0)])
        q = BW.buffett_reihe(bip, akt)
        self.assertEqual(len(q), 1)
        self.assertAlmostEqual(q[0][1], 83050.847 / 32500 * 100, places=6)

    def test_quartalsende(self):
        self.assertEqual(BW.quartalsende("2026-04-01"), "2026-06-30")
        self.assertEqual(BW.quartalsende("2026-10-01"), "2026-12-31")

    def test_abruf_und_schaetzung(self):
        texte = {"GDP": "observation_date,GDP\n2026-04-01,32500\n2026-07-01,33000\n",
                 "NCBEILQ027S": "observation_date,NCBEILQ027S\n2026-04-01,83000000\n"}
        d = BW.buffett_abrufen(lambda url, **k: Antwort(text=texte[url.split("id=")[1]]), JETZT)
        self.assertEqual(d["reihe"][-1][0], "2026-04-01")
        kerzen = [["2026-06-30", 0, 0, 0, 100.0, 0], ["2026-12-03", 0, 0, 0, 110.0, 0]]
        s = BW.buffett_schaetzen(d, kerzen)
        self.assertAlmostEqual(s["wert"], 83000 * 1.1 / 33000 * 100, places=6)
        self.assertEqual(s["basis"], "2026-06-30")
        self.assertIsNone(BW.buffett_schaetzen(d, kerzen[:1]))     # kein neuerer Kurs -> keine Schaetzung

    def test_fred_fehler(self):
        with self.assertRaises(RuntimeError):
            BW.fred_reihe("GDP", lambda url, **k: Antwort(503))


class Shiller(unittest.TestCase):
    def test_zeilen(self):
        d = BW.cape_aus_zeilen(shiller_zeilen())
        self.assertEqual(d["cape"][0][0], "1881-01")
        self.assertEqual(d["cape"][9][0], "1881-10")               # 1881.1 -> Oktober
        self.assertEqual(len(d["cape"]), 1698)                     # letzte 2 Monate ohne CAPE
        self.assertEqual(len(d["tr"]), 1700)
        self.assertEqual(d["preis"][0], ["1881-01", 10.0])

    def test_ohne_kopf(self):
        with self.assertRaises(ValueError):
            BW.cape_aus_zeilen([["a", "b"], [1, 2]])

    def test_datei_xlsx(self):
        try:
            import openpyxl
        except ImportError:                       # CI-Unit-Job ohne openpyxl; der UI-Job installiert requirements.txt
            self.skipTest("openpyxl nicht installiert")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Data"
        for z in shiller_zeilen(300):
            ws.append([None if c == "" else c for c in z])
        puffer = io.BytesIO()
        wb.save(puffer)
        d = BW.cape_aus_datei(puffer.getvalue(), "ie_data.xlsx")
        self.assertEqual(len(d["cape"]), 298)

    def test_link(self):
        html = '<a href="https://img1.wsimg.com/blobby/go/x/downloads/ie_data.xls?ver=1&amp;a=2">Data</a>'
        self.assertEqual(BW.shiller_link(html), "https://img1.wsimg.com/blobby/go/x/downloads/ie_data.xls?ver=1&a=2")
        self.assertIsNone(BW.shiller_link("<a href='x.pdf'>"))

    def test_abruf_fehler_meldet(self):
        def get(url, **k):
            raise ConnectionError("reset")
        d, fehler = BW.cape_abrufen(get, JETZT)
        self.assertIsNone(d)
        self.assertIn("shillerdata.com", fehler)
        self.assertIn("ConnectionError", fehler)

    def test_schaetzung_und_rendite(self):
        d = BW.cape_aus_zeilen(shiller_zeilen())
        ym = d["cape"][-1][0]
        kerzen = [[ym + "-05", 0, 0, 0, 100.0, 0], [ym + "-20", 0, 0, 0, 100.0, 0], ["2099-01-02", 0, 0, 0, 120.0, 0]]
        s = BW.cape_schaetzen(d, kerzen)
        self.assertAlmostEqual(s["wert"], d["cape"][-1][1] * 1.2, places=6)
        tab = BW.rendite_nach_cape(d)
        self.assertEqual(len(tab), 5)
        self.assertTrue(all(abs(z["mittel"] - 0.06) < 1e-6 for z in tab))   # konstante 6 % p.a.
        self.assertLessEqual(tab[0]["bis"], tab[-1]["von"])


class Auswertung(unittest.TestCase):
    def test_kennzahl_und_zonen(self):
        reihe = [[f"2000-{i:02d}", float(i)] for i in range(1, 11)]
        k = BW.kennzahl(reihe)
        self.assertEqual(k["perzentil"], 100.0)
        self.assertEqual(k["zone"], "extrem hoch")
        k2 = BW.kennzahl(reihe, {"wert": 1.0, "datum": "2001-01-01"})
        self.assertTrue(k2["geschaetzt"])
        self.assertEqual(k2["zone"], "historisch günstig")
        self.assertIsNone(BW.kennzahl([]))
        self.assertEqual(BW.zone(None)[0], "–")

    def test_braucht_abruf(self):
        self.assertTrue(BW.braucht_abruf({}, JETZT, 1))
        self.assertFalse(BW.braucht_abruf({"abruf": "2026-12-04T06:00:00+00:00"}, JETZT, 1))
        self.assertTrue(BW.braucht_abruf({"abruf": "2026-11-01T06:00:00+00:00"}, JETZT, 7))


if __name__ == "__main__":
    unittest.main()
