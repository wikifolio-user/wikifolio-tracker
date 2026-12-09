"""Tests Bilanzauswertung: Einlesen (deutsche Zahlen, Synonyme), Kennzahlen, Pruefhinweise und die Oberflaeche
(Beispieldaten -> Vorschau -> Bestaetigung -> Auswertung)."""
import io
import unittest

import bilanz as B

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:
    OBERFLAECHE = False

CSV = """Position;Aktuell;Vorjahr
Bilanzsumme;1.250.000;980.000
A. Anlagevermögen;720.000,00;410.000,00
B. Umlaufvermögen;530.000;570.000
Forderungen;240.000;260.000
Liquide Mittel;150.000;190.000
Eigenkapital;310.000;285.000
Kurzfristige Verbindlichkeiten;420.000;380.000
Langfristige Verbindlichkeiten;470.000;270.000
Umsatzerlöse;2.100.000;1.950.000
EBIT;95.000;140.000
Jahresüberschuss;62.000;98.000
Sonstiges Zeug;1;2
"""


def _daten(csv=CSV):
    return B.auswertung_erstellen(io.StringIO(csv), "Muster GmbH", "Handwerk", 2025, "", name="x.csv")


class Einlesen(unittest.TestCase):
    def test_deutsche_zahlen(self):
        self.assertEqual(B._zahl("1.250.000,50"), 1250000.5)
        self.assertEqual(B._zahl("1.250.000"), 1250000.0)
        self.assertEqual(B._zahl("-5.000"), -5000.0)
        self.assertEqual(B._zahl("1250.5"), 1250.5)
        self.assertIsNone(B._zahl("-"))
        self.assertIsNone(B._zahl(""))

    def test_synonyme_und_gliederung(self):
        werte, unbekannt = B.daten_einlesen(io.StringIO(CSV), "x.csv")
        self.assertEqual(werte["anlagevermoegen"]["aktuell"], 720000.0)
        self.assertEqual(werte["umsatz"]["vorjahr"], 1950000.0)
        self.assertEqual(unbekannt, ["Sonstiges Zeug"])


class Kennzahlen(unittest.TestCase):
    def test_werte(self):
        k = _daten()["kennzahlen"]
        self.assertEqual(k["eigenkapitalquote_pct"], {"aktuell": 24.8, "vorjahr": 29.1})
        self.assertEqual(k["liquiditaet_2_grades_pct"]["aktuell"], 92.9)
        self.assertEqual(k["liquiditaet_3_grades_pct"]["aktuell"], 126.2)
        self.assertEqual(k["anlagendeckungsgrad_2_pct"]["aktuell"], 108.3)
        self.assertEqual(k["ebit_marge_pct"]["aktuell"], 4.5)
        self.assertEqual(k["working_capital"]["aktuell"], 110000.0)

    def test_gesamtverbindlichkeiten_ergaenzt(self):
        self.assertEqual(_daten()["bilanz"]["verbindlichkeiten"], {"aktuell": 890000.0, "vorjahr": 650000.0})

    def test_division_durch_null(self):
        d = _daten(CSV.replace("Eigenkapital;310.000;285.000", "Eigenkapital;0;285.000"))
        self.assertIsNone(d["kennzahlen"]["verschuldungsgrad_pct"]["aktuell"])


class Pruefhinweise(unittest.TestCase):
    def test_spruenge_und_unbekannt(self):
        h = " | ".join(_daten()["pruefhinweise"])
        self.assertIn("Starke Veränderung bei Anlagevermögen", h)
        self.assertIn("Sonstiges Zeug", h)
        self.assertNotIn("Pflichtposition", h)

    def test_fehlende_pflicht_und_negatives_ek(self):
        d = _daten("Position;Aktuell;Vorjahr\nEigenkapital;-5.000;10.000\n")
        h = " | ".join(d["pruefhinweise"])
        self.assertIn("Pflichtposition fehlt: Umsatz", h)
        self.assertIn("Negatives Eigenkapital", h)


class ZahlenCheck(unittest.TestCase):
    def test_erfundene_zahl(self):
        d = _daten()
        t = "Die EK-Quote sank von 29,1 % auf 24,8 %, Umsatz 2.100.000 €. Erfunden: 61,7 %. In 3 Punkten."
        self.assertEqual(B.zahlen_im_text_pruefen(t, d), ["61,7"])


def _app():
    import bilanz_ui
    bilanz_ui.seite()


@unittest.skipUnless(OBERFLAECHE, "Streamlit nicht installiert - laeuft im CI-Schritt der Oberflaeche (test_ui_rauch)")
class Oberflaeche(unittest.TestCase):
    def test_beispiel_vorschau_und_auswertung(self):
        at = AppTest.from_function(_app, default_timeout=60).run()
        self.assertFalse(at.exception)
        at.button(key="bil_beispiel").click().run()
        self.assertFalse(at.exception)
        t = " ".join(x.value for x in at.markdown)
        self.assertIn("Erkennung prüfen", t)
        self.assertNotIn("Eigenkapitalquote 2024", t)          # erst nach Bestaetigung wird gerechnet
        at.button(key="bil_ok").click().run()
        self.assertFalse(at.exception)
        t = " ".join(x.value for x in at.markdown)
        self.assertIn("Eigenkapitalquote 2024", t)
        self.assertIn("Wertspanne Eigenkapital", t)
        self.assertIn("Liquidität 2. Grades", t)
        self.assertIn("Board-Übersicht", t)                      # Board-Tab mit Urteil, KPIs und Matrix
        self.assertIn("Gesamtbild:", t)
        self.assertIn("brd-matrix", t)
        self.assertFalse(any("PDF-Bericht konnte nicht" in w.value for w in at.warning))
        # Frage-Bot (lokal, ohne KI)
        at.chat_input(key="bil_chat_ein").set_value("Wie hoch ist die Eigenkapitalquote?").run()
        self.assertFalse(at.exception)
        antworten = [m for m in at.chat_message if m.name == "assistant"]
        self.assertTrue(any("Faustregel" in x.value for m in antworten for x in m.markdown))


if __name__ == "__main__":
    unittest.main()
