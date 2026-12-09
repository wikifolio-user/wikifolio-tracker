"""Tests Frage-Bot der Firmenbewertung: Themen-Erkennung, Antworten aus den berechneten Zahlen, kein Erfinden.
Laeuft ohne Streamlit, openpyxl und Netzwerk (Beispieldaten als CSV)."""
import unittest

import bilanz_bot as BOT
import bilanz_import as I
import firmenwert as F

CSV = """Position;2022;2023;2024
Bilanzsumme;1000000;1100000;1250000
Anlagevermögen;400000;410000;720000
Umlaufvermögen;600000;690000;530000
Forderungen;250000;280000;200000
Liquide Mittel;100000;120000;80000
Eigenkapital;260000;320000;310000
Kurzfristige Verbindlichkeiten;290000;340000;301000
Bankverbindlichkeiten;270000;270000;470000
Umsatzerlöse;1800000;1950000;2100000
EBIT;130000;140000;95000
Abschreibungen;35000;35000;60000
Zinsaufwand;11000;11000;18000
Jahresüberschuss;80000;90000;62000
"""


def kontext(kaufpreis=None):
    e = I.erkennen("test.csv", CSV.encode("utf-8"), 2024)
    werte, h = I.zusammenfuehren([e])
    jahre, wj, kennz, h2 = F.kennzahlen_je_jahr(werte)
    tr = F.trends(jahre, wj, kennz)
    bew = F.bewerten(jahre, wj, kaufpreis=kaufpreis)
    return {"jahre": jahre, "wj": wj, "kennz": kennz, "tr": tr, "bew": bew,
            "kom": F.kommentar(jahre, wj, kennz, tr, bew), "hinweise": h + h2 + F.pruefhinweise(jahre, wj),
            "firma": "Test GmbH"}


class Themen(unittest.TestCase):
    def test_laengster_begriff_gewinnt(self):
        self.assertEqual(BOT.themen("Wie hoch ist die EBIT-Marge?"), ["ebit_marge_pct"])
        self.assertEqual(BOT.themen("EBITDA"), ["ebitda"])
        self.assertEqual(BOT.themen("Liquidität 3. Grades"), ["liquiditaet_3_grades_pct"])

    def test_mehrere_und_umlaute(self):
        self.assertEqual(BOT.themen("Umsatz und Rückstellungen"), ["umsatz", "rueckstellungen"])

    def test_tippfehler(self):
        self.assertEqual(BOT.themen("eigenkaptalquote"), ["eigenkapitalquote_pct"])

    def test_themen(self):
        self.assertEqual(BOT.themen("Was ist die Firma wert?"), ["_wert"])
        self.assertEqual(BOT.themen("Welche Risiken gibt es?"), ["_risiken"])
        self.assertEqual(BOT.themen("blabla"), [])


class Antworten(unittest.TestCase):
    def setUp(self):
        self.k = kontext()

    def test_kennzahl_mit_vorjahr_und_erklaerung(self):
        a = BOT.antwort("Eigenkapitalquote?", self.k)
        self.assertIn("Eigenkapitalquote 2024: 24,8 %", a)
        self.assertIn("Vorjahr 2023", a)
        self.assertIn("Formel:", a)

    def test_jahre_vergleich(self):
        a = BOT.antwort("Umsatz 2022 und 2024", self.k)
        self.assertIn("Umsatz 2022: 1.800.000 €", a)
        self.assertIn("Umsatz 2024: 2.100.000 €", a)
        self.assertIn("+16,7 %", a)

    def test_fehlende_position_wird_nicht_erfunden(self):
        a = BOT.antwort("Wie hoch sind die Vorräte?", self.k)
        self.assertIn("liegt für diese Firma nicht vor", a)

    def test_wert_und_kaufpreis(self):
        self.assertIn("Wertspanne für das Eigenkapital", BOT.antwort("Was ist die Firma wert?", self.k))
        self.assertIn("noch kein Kaufpreis", BOT.antwort("Kaufpreis?", self.k))
        a = BOT.antwort("Ist der Kaufpreis ok?", kontext(kaufpreis=900_000))
        self.assertIn("über der Spanne", a)

    def test_keine_kaufempfehlung(self):
        a = BOT.antwort("Soll ich kaufen?", self.k)
        self.assertIn("Kaufempfehlung gebe ich nicht", a)

    def test_unbekannt_und_hilfe(self):
        self.assertIn("finde ich nichts", BOT.antwort("Wetter morgen", self.k))
        self.assertIn("Zum Beispiel", BOT.antwort("Hilfe", self.k))
        self.assertIn("noch keine Zahlen", BOT.antwort("Umsatz", {"jahre": []}))

    def test_alle_beispiele_beantwortbar(self):
        for frage in BOT.BEISPIELE:
            self.assertTrue(BOT.themen(frage), frage)
            self.assertNotIn("finde ich nichts", BOT.antwort(frage, self.k), frage)

    def test_jede_kennzahl_erklaert(self):
        for key in list(F.KENNZAHLEN) + list(I.NAMEN):
            self.assertIn(key, BOT.ERKLAERUNG, key)
            self.assertIn(key, BOT.SYNONYME, key)


if __name__ == "__main__":
    unittest.main()
