"""Beteiligungsmodelle (Etappe 5a) und Rendite 5.11 - handgerechnet. Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import beteiligung as BT
from handwerk import szenarien as SZ
from test_hw_szenarien import _fall

Q = "Plan Test"


def _alle(note):
    return {m: note for m in BT.MERKMALE}


class Modelle(unittest.TestCase):
    def setUp(self):
        self.a = A.neue_akte("Test GmbH", "G02", nutzer="t")

    def test_vierzehn_mal_vierzehn(self):
        self.assertEqual(len(BT.MODELLE), 14)
        self.assertEqual(len(BT.MERKMALE), 14)
        self.assertEqual(self.a["beteiligung"], {})
        self.assertEqual(BT.merkmale({"zielprofil": {"beteiligung_merkmale": ["A", " ", "B"]}}), ("A", "B"))

    def test_begruendung_und_noten(self):
        with self.assertRaises(BT.BeteiligungFehler):
            BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": 3}, "", nutzer="t")
        with self.assertRaises(BT.BeteiligungFehler):
            BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": 6}, "x", nutzer="t")
        with self.assertRaises(BT.BeteiligungFehler):
            BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": 2.5}, "x", nutzer="t")
        with self.assertRaises(BT.BeteiligungFehler):
            BT.bewertung_setzen(self.a, "Leasing", {}, "", nutzer="t")
        self.assertTrue(BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": "4", "Haftung und Altlasten": None},
                                            "Verkäufer offen", nutzer="t"))
        self.assertEqual(self.a["beteiligung"]["Earn-out"]["noten"], {"Kapitalbedarf": 4})
        self.assertIn("beteiligungsmodell/Earn-out", [x["objekt"] for x in self.a["audit"]])
        self.assertFalse(BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": 4}, "Verkäufer offen", nutzer="t"))
        self.assertTrue(BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": None}, "", nutzer="t"))
        self.assertNotIn("Earn-out", self.a["beteiligung"])
        n = len(self.a["audit"])
        self.assertFalse(BT.bewertung_setzen(self.a, "Kapitalerhöhung", {}, "", nutzer="t"))   # leer bleibt leer
        self.assertEqual(len(self.a["audit"]), n)

    def test_eignung_und_akzeptanz(self):
        BT.bewertung_setzen(self.a, "Vollständige Übernahme", _alle(4), "a", nutzer="t")
        BT.bewertung_setzen(self.a, "Mehrheitsbeteiligung", _alle(3), "b", nutzer="t")   # 3,0 -> bedingt
        BT.bewertung_setzen(self.a, "Minderheitsbeteiligung", _alle(2), "c", nutzer="t")  # ungeeignet
        BT.bewertung_setzen(self.a, "Earn-out", {"Kapitalbedarf": 5}, "d", nutzer="t")    # unvollstaendig
        e = {z["modell"]: z for z in BT.eignung(self.a)["zeilen"]}
        self.assertEqual(e["Vollständige Übernahme"]["empfehlung"], "geeignet")
        self.assertIn("MOD-01", e["Vollständige Übernahme"]["grund"])
        self.assertEqual(e["Mehrheitsbeteiligung"]["empfehlung"], "bedingt geeignet")
        self.assertEqual(e["Minderheitsbeteiligung"]["empfehlung"], "ungeeignet")
        self.assertEqual(e["Earn-out"]["empfehlung"], "unvollständig")
        self.assertEqual(e["Kapitalerhöhung"]["empfehlung"], "nicht bewertet")
        self.assertEqual(BT.eignung(self.a)["rang"], ["Vollständige Übernahme", "Mehrheitsbeteiligung"])
        self.a["antworten"]["MOD-01"] = {"status": "erfasst", "wert": ["Mehrheitsbeteiligung"]}
        e = {z["modell"]: z for z in BT.eignung(self.a)["zeilen"]}
        self.assertEqual(e["Vollständige Übernahme"]["empfehlung"], "nicht empfohlen")    # harte Regel
        self.assertEqual(e["Mehrheitsbeteiligung"]["grund"], "")
        self.assertEqual(BT.eignung(self.a)["rang"], ["Mehrheitsbeteiligung"])

    def test_migration(self):
        a = A.neue_akte("Alt", "G02", nutzer="t")
        del a["beteiligung"]
        self.assertEqual(A.migrieren(a)["beteiligung"], {})


class Rendite(unittest.TestCase):
    def _fall(self, h=5):
        a, t = _fall(kredit=True)
        t["parameter"]["fk_anteil"]["mittel"] = 50            # Darlehen 300.000, 0 %, 10 Jahre -> 30.000 p. a.
        if h is not None:
            t["parameter"]["haltedauer"] = {"niedrig": None, "mittel": h, "hoch": None, "quelle": Q}
        return a, t

    def test_ohne_haltedauer_keine_rendite(self):
        a, t = self._fall(None)
        self.assertIn("Haltedauer", SZ.szenarien(a, t)["Base"]["rendite"]["grund"])

    def test_base_handgerechnet(self):
        a, t = self._fall()
        r = SZ.szenarien(a, t)["Base"]
        self.assertAlmostEqual(r["cashflow"], 70_000)          # 140.000 − 40.000 − 30.000
        re = r["rendite"]
        self.assertAlmostEqual(re["einsatz"], 300_000)
        self.assertAlmostEqual(re["amortisation"], 300 / 70)
        self.assertAlmostEqual(re["endwert"], 100_000 / 0.09 - 150_000)
        stroeme = [-300_000] + [70_000] * 4 + [70_000 + re["endwert"]]
        self.assertAlmostEqual(sum(x / (1 + re["irr"]) ** i for i, x in enumerate(stroeme)), 0, delta=1e-3)
        self.assertGreater(re["irr"], 0.3)

    def test_restschuld_und_irr(self):
        self.assertAlmostEqual(SZ.restschuld(300_000, 0, 10, 5), 150_000)
        self.assertEqual(SZ.restschuld(300_000, 5, 10, 10), 0.0)
        # Restschuld = Barwert der restlichen Annuitaeten
        from handwerk import bewertung as BW
        ann = BW.annuitaet(100_000, 5, 10)
        self.assertAlmostEqual(SZ.restschuld(100_000, 5, 10, 4), sum(ann / 1.05 ** k for k in range(1, 7)), places=4)
        self.assertAlmostEqual(SZ.irr([-100, 110]), 0.10, places=8)
        self.assertIsNone(SZ.irr([100, 10]))

    def test_nicht_amortisiert_und_wertsteigerung(self):
        a, t = self._fall(2)
        re = SZ.szenarien(a, t)["Base"]["rendite"]
        self.assertIsNone(re["amortisation"])                  # 2 × 70.000 < 300.000
        self.assertIsNotNone(re["irr"])                         # Endwert zaehlt
        self.assertEqual(SZ.wertsteigerung(a, t)["wert"], 0.0)  # ohne E5/E6-Bereinigungen


if __name__ == "__main__":
    unittest.main()
