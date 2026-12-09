"""Tests Firmenbewertung: automatische Erkennung (Tabelle, PDF, DATEV-SuSa), Zusammenfuehren mehrerer Dateien,
Kennzahlen je Jahr, Bewertung und Datenschutz (kein Netzwerkcode in den Modulen der Seite)."""
import importlib.util
import io
import re
import unittest
from pathlib import Path

import pandas as pd

import bilanz_import as I
import firmenwert as F

SUSA = """Summen- und Saldenliste Dezember 2024;;;;
Konto;Beschriftung;Soll;Haben;Saldo;S/H
0440;Maschinen;;;300.000,00;S
1200;Forderungen aLuL;;;80.000,00;S
1800;Bank;;;50.000,00;S
2000;Gezeichnetes Kapital;;;25.000,00;H
2970;Gewinnvortrag;;;95.000,00;H
3070;Sonstige Rückstellungen;;;10.000,00;H
3150;Verbindlichkeiten ggü Kreditinstituten;;;150.000,00;H
3300;Verbindlichkeiten aLuL;;;60.000,00;H
4400;Erlöse 19 % USt;;;500.000,00;H
5400;Wareneingang;;;200.000,00;S
6000;Löhne und Gehälter;;;150.000,00;S
6220;Abschreibungen Sachanlagen;;;30.000,00;S
6310;Miete;;;40.000,00;S
7310;Zinsaufwand;;;6.000,00;S
7610;Gewerbesteuer;;;14.000,00;S
9000;Saldenvorträge;;;0;S
"""


# Die Rechen-Tests im CI laufen ohne openpyxl/pypdf (die kommen erst im Schritt der Oberflaeche) - Tabellen
# werden deshalb als CSV getestet, echte Excel-/PDF-Dateien nur, wenn die Bibliothek installiert ist.
OPENPYXL = importlib.util.find_spec("openpyxl") is not None
PYPDF = importlib.util.find_spec("pypdf") is not None


def _csv(zeilen):
    return "\n".join(";".join("" if v is None else str(v) for v in z) for z in zeilen).encode("utf-8")


def _xlsx(zeilen):
    b = io.BytesIO()
    pd.DataFrame(zeilen).to_excel(b, index=False, header=False)
    return b.getvalue()


UNORDENTLICH = [["Firma – Abschluss in TEUR", None, None, None], [None] * 4,
                ["Position", "GJ 2024", "VJ 2023", "Veränderung %"],
                ["A. Anlagevermögen", 720, 410, 75], ["Bilanzsumme", 1250, 980, 2], ["Eigenkapital", 310, 285, 1],
                ["Umsatzerlöse", 2100, 1950, 1], ["Sonstiges", 1, 2, 3]]


def _werte(e):
    return {z["key"]: z["werte"] for z in e["zeilen"] if z["key"]}


class Zuordnen(unittest.TestCase):
    def test_varianten(self):
        for text, key, min_s in (("A. Anlagevermögen", "anlagevermoegen", 1.0),
                                 ("Summe Anlagevermögen", "anlagevermoegen", 0.9),
                                 ("Umsatzerloese", "umsatz", 1.0),
                                 ("Verbindlichkeiten gegenüber Kreditinstituten", "bankverbindlichkeiten", 1.0),
                                 ("13. Zinsen und ähnliche Aufwendungen", "zinsaufwand", 1.0),
                                 ("Eigenkapital gesamt", "eigenkapital", 0.9)):
            k, s = I.zuordnen(text)
            self.assertEqual(k, key, text)
            self.assertGreaterEqual(s, min_s, text)

    def test_unbekannt(self):
        self.assertEqual(I.zuordnen("Materialaufwand")[0], None)
        self.assertEqual(I.zuordnen("12,5")[0], None)

    def test_periode(self):
        self.assertEqual(I.periode_aus_kopf("31.12.2024"), 2024)
        self.assertEqual(I.periode_aus_kopf("GJ 2023"), 2023)
        self.assertEqual(I.periode_aus_kopf("Vorjahr", 2024), 2023)
        self.assertEqual(I.periode_aus_kopf("Aktuell", 2024), 2024)
        self.assertIsNone(I.periode_aus_kopf("Veränderung %", 2024))


class Tabelle(unittest.TestCase):
    def test_unordentlich_mit_teur(self):
        e = I.erkennen("x.csv", _csv(UNORDENTLICH), 2024)
        self.assertEqual(e["perioden"], [2024, 2023])
        self.assertEqual(e["faktor"], 1000)
        w = _werte(e)
        self.assertEqual(w["anlagevermoegen"], [720000.0, 410000.0])
        self.assertEqual(w["umsatz"], [2100000.0, 1950000.0])

    @unittest.skipUnless(OPENPYXL, "openpyxl nicht installiert - laeuft mit requirements.txt")
    def test_excel_datei(self):
        e = I.erkennen("x.xlsx", _xlsx(UNORDENTLICH), 2024)
        self.assertEqual((e["perioden"], e["faktor"]), ([2024, 2023], 1000))
        self.assertEqual(_werte(e)["anlagevermoegen"], [720000.0, 410000.0])

    def test_ohne_kopf_nutzt_geschaeftsjahr(self):
        csv = "Bilanzsumme;1.000;900\nEigenkapital;300;250\nUmsatzerlöse;2.000;1.800\n"
        e = I.erkennen("x.csv", csv.encode(), 2025)
        self.assertEqual(e["perioden"], [2025, 2024])

    def test_doppelte_position_groesster_betrag(self):
        e = I.erkennen("x.csv", _csv([
            ["Position", "2024", "2023"], ["Forderungen und sonstige Vermögensgegenstände", 300, 280],
            ["Forderungen aus Lieferungen und Leistungen", 240, 260], ["Bilanzsumme", 1000, 900]]), 2024)
        self.assertEqual(_werte(e)["forderungen"], [300.0, 280.0])
        self.assertTrue(any("ignoriert" in z["notiz"] for z in e["zeilen"]))

    def test_unlesbar(self):
        with self.assertRaises(ValueError):
            I.erkennen("x.docx", b"abc", 2024)
        with self.assertRaises(ValueError):
            I.erkennen("x.csv", b"nur;text\nohne;zahlen\n", 2024)


class Susa(unittest.TestCase):
    def test_skr04(self):
        e = I.erkennen("susa.csv", SUSA.encode(), 2024)
        self.assertEqual((e["format"], e["rahmen"], e["perioden"]), ("susa", "SKR04", [2024]))
        w = {k: v[0] for k, v in _werte(e).items()}
        self.assertEqual(w["anlagevermoegen"], 300000.0)
        self.assertEqual(w["umsatz"], 500000.0)
        self.assertEqual(w["jahresueberschuss"], 60000.0)            # 500 − 200 − 150 − 30 − 40 − 6 − 14
        self.assertEqual(w["ebit"], 80000.0)                          # vor Zinsen und Steuern
        self.assertEqual(w["eigenkapital"], 180000.0)                 # 25 + 95 + Jahresergebnis 60
        self.assertEqual(w["bankverbindlichkeiten"], 150000.0)

    def test_rahmen_raten(self):
        self.assertEqual(I.kontenrahmen_raten([(8400, "", -100.0), (4400, "", 5.0)]), "SKR03")
        self.assertEqual(I.kontenrahmen_raten([(4400, "", -100.0)]), "SKR04")


class Pdf(unittest.TestCase):
    def test_textzeilen(self):
        text = ("Bilanz zum 31.12.2024\nAngaben in EUR 31.12.2024 31.12.2023\n"
                "A. Anlagevermögen 720.000,00 410.000,00\nSumme Aktiva 1.250.000,00 980.000,00\n"
                "1. Umsatzerlöse 2.100.000,00 1.950.000,00\n17. Jahresüberschuss 62.000,00 (5.000,00)\n")
        e = I.pdf_erkennen(text, 2024)
        self.assertEqual(e["perioden"], [2024, 2023])
        w = _werte(e)
        self.assertEqual(w["umsatz"], [2100000.0, 1950000.0])
        self.assertEqual(w["jahresueberschuss"], [62000.0, -5000.0])

    @unittest.skipUnless(PYPDF, "pypdf nicht installiert - laeuft mit requirements.txt")
    def test_echtes_pdf(self):
        try:
            from reportlab.pdfgen import canvas
        except ImportError:
            self.skipTest("reportlab fehlt")
        b = io.BytesIO()
        c = canvas.Canvas(b)
        for i, t in enumerate(["Angaben in TEUR 2024 2023", "Bilanzsumme 1.250 980", "Umsatzerlöse 2.100 1.950"]):
            c.drawString(40, 800 - 18 * i, t)
        c.save()
        e = I.erkennen("ja.pdf", b.getvalue(), 2024)
        self.assertEqual(_werte(e)["bilanzsumme"], [1250000.0, 980000.0])

    def test_leeres_pdf(self):
        e = I.pdf_erkennen("", 2024)
        self.assertFalse(e["zeilen"])
        self.assertIn("Gescannte", e["hinweise"][0])


class Zusammenfuehren(unittest.TestCase):
    def test_mehrere_dateien_und_summen(self):
        a = {"datei": "a", "perioden": [2024, 2023],
             "zeilen": [{"key": "umsatz", "werte": [100.0, 90.0]}, {"key": "forderungen", "werte": [10.0, 9.0]},
                        {"key": "forderungen", "werte": [5.0, None]}, {"key": None, "werte": [1.0, 1.0]}]}
        b = {"datei": "b", "perioden": [2022], "zeilen": [{"key": "umsatz", "werte": [80.0]}]}
        w, h = I.zusammenfuehren([a, b])
        self.assertEqual(w["umsatz"], {2024: 100.0, 2023: 90.0, 2022: 80.0})
        self.assertEqual(w["forderungen"], {2024: 15.0, 2023: 9.0})
        self.assertEqual(h, [])


def _beispiel_werte():
    return {"bilanzsumme": {2022: 920e3, 2023: 980e3, 2024: 1250e3},
            "anlagevermoegen": {2022: 400e3, 2023: 410e3, 2024: 720e3},
            "umlaufvermoegen": {2022: 520e3, 2023: 570e3, 2024: 530e3},
            "liquide_mittel": {2022: 180e3, 2023: 190e3, 2024: 150e3},
            "forderungen": {2022: 230e3, 2023: 260e3, 2024: 240e3},
            "eigenkapital": {2022: 240e3, 2023: 285e3, 2024: 310e3},
            "bankverbindlichkeiten": {2022: 300e3, 2023: 270e3, 2024: 470e3},
            "verbindlichkeiten_kurzfristig": {2022: 340e3, 2023: 380e3, 2024: 420e3},
            "verbindlichkeiten_langfristig": {2022: 300e3, 2023: 270e3, 2024: 470e3},
            "umsatz": {2022: 1800e3, 2023: 1950e3, 2024: 2100e3},
            "ebit": {2022: 130e3, 2023: 140e3, 2024: 95e3},
            "abschreibungen": {2022: 33e3, 2023: 35e3, 2024: 60e3},
            "zinsaufwand": {2022: 12e3, 2023: 11e3, 2024: 18e3},
            "jahresueberschuss": {2022: 85e3, 2023: 98e3, 2024: 62e3}}


class Bewertung(unittest.TestCase):
    def setUp(self):
        self.jahre, self.wj, self.k, self.h = F.kennzahlen_je_jahr(_beispiel_werte())

    def test_kennzahlen(self):
        self.assertEqual(self.jahre, [2022, 2023, 2024])
        self.assertEqual(self.k["eigenkapitalquote_pct"][2024], 24.8)
        self.assertEqual(self.k["nettofinanzschulden"][2024], 320000.0)
        self.assertEqual(self.k["entschuldungsdauer_j"][2024], round(320000 / 155000, 2))
        self.assertEqual(self.k["zinsdeckung_x"][2024], round(95 / 18, 2))

    def test_trends(self):
        t = F.trends(self.jahre, self.wj, self.k)
        self.assertEqual(t["umsatz_cagr_pct"], 8.0)
        self.assertEqual(t["ebit_marge_pct"]["veraenderung"], -2.7)

    def test_bewertung(self):
        b = F.bewerten(self.jahre, self.wj, 4, 7, kapzins_pct=12, quali={}, kaufpreis=600000)
        ebit = (130e3 + 140e3 + 95e3) / 3
        self.assertAlmostEqual(b["ebit_basis"], ebit)
        self.assertAlmostEqual(b["multiplikator"]["ek"][0], ebit * 4 - 320000)
        self.assertAlmostEqual(b["quali_faktor"], -0.1)               # 10 x "unbekannt" (−1 %)
        self.assertAlmostEqual(b["ertragswert"]["wert"], (85e3 + 98e3 + 62e3) / 3 / 0.12)
        self.assertAlmostEqual(b["ertragswert"]["steuerlich"], (85e3 + 98e3 + 62e3) / 3 * 13.75)
        self.assertEqual(b["substanzwert"], 310e3)
        self.assertEqual(b["kaufpreis_lage"], "innerhalb der Spanne")

    def test_quali_grenzen(self):
        self.assertEqual(F.quali_faktor({k: "kritisch" for k, _, _ in F.CHECKLISTE}), -0.30)
        self.assertEqual(F.quali_faktor({k: "gut" for k, _, _ in F.CHECKLISTE}), 0.15)

    def test_negatives_ebit(self):
        wj = {2024: {"ebit": -10.0, "jahresueberschuss": -20.0, "eigenkapital": 100.0}}
        b = F.bewerten([2024], wj)
        self.assertNotIn("multiplikator", b)
        self.assertNotIn("ertragswert", b)
        self.assertTrue(b["hinweise"])

    def test_kommentar(self):
        kom = F.kommentar(self.jahre, self.wj, self.k, F.trends(self.jahre, self.wj, self.k))
        texte = " ".join(t for _, t in kom)
        self.assertIn("Liquidität 2. Grades", texte)
        self.assertIn(("kritisch", "EBIT-Marge von 7,2 % auf 4,5 %."), kom)

    def test_abgeleitete_werte(self):
        jahre, wj, k, h = F.kennzahlen_je_jahr({"anlagevermoegen": {2024: 100.0}, "umlaufvermoegen": {2024: 50.0},
                                               "verbindlichkeiten": {2024: 80.0}, "jahresueberschuss": {2024: 10.0},
                                               "steuern": {2024: 4.0}, "zinsaufwand": {2024: 1.0}})
        self.assertEqual(wj[2024]["bilanzsumme"], 150.0)
        self.assertEqual(wj[2024]["verbindlichkeiten_kurzfristig"], 80.0)
        self.assertEqual(wj[2024]["ebit"], 15.0)
        self.assertTrue(any("kurzfristig" in x for x in h))


class Datenschutz(unittest.TestCase):
    def test_kein_netzwerkcode(self):
        """Die Seite darf keine Daten nach aussen schicken: kein HTTP-Client, keine KI-Anbieter."""
        for datei in ("bilanz.py", "bilanz_import.py", "firmenwert.py", "bilanz_ui.py", "bilanz_bot.py",
                      "bilanz_board.py", "bilanz_pdf.py"):
            text = Path(datei).read_text(encoding="utf-8")
            for muster in (r"\bimport requests\b", r"\burllib\b", r"\bhttpx\b", r"https?://", r"\bsocket\b",
                           r"anthropic|openai|mistral|gemini|groq"):
                self.assertIsNone(re.search(muster, text, re.I), f"{datei}: {muster}")


if __name__ == "__main__":
    unittest.main()
