"""Szenarien, Einzelschocks, Belastungsgrenzen (Etappe 4c-2) - handgerechnet. Keine Vorgabewerte fuer Szenarien.
Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import bewertung as BW
from handwerk import szenarien as SZ
from test_hw_bewertung import _akte, _teil

# U 1.200.000, E4 100.000, AfA 40.000 -> EBITDA 140.000, Materialquote 0,5, liquide Mittel 50.000, Steuer 0 %


def _fall(kredit=False):
    a = _akte(materialaufwand=600_000.0)
    q = "Bankangebot Test"
    t = _teil(fk_anteil={"mittel": 100, "quelle": q}, fk_zins={"mittel": 0, "quelle": q},
              fk_laufzeit={"mittel": 10, "quelle": q})
    t["darlehen_abloesen"] = True
    if kredit:   # 600.000 Kaufpreis, 0 % Zins, 10 Jahre -> Annuitaet 60.000
        t["zahlungen"] = [{"monat": 1, "art": "Kaufpreis", "betrag": 600_000.0, "bedingung": ""}]
    SZ.ergaenzen(t)
    return a, t


class Szenarien(unittest.TestCase):
    def test_keine_vorgaben_nur_base(self):
        a, t = _fall()
        r = SZ.szenarien(a, t)
        self.assertTrue(r["Base"]["definiert"])
        self.assertEqual([n for n, x in r.items() if x["definiert"]], ["Base"])
        b = r["Base"]
        self.assertAlmostEqual(b["ergebnis"], 100_000)
        self.assertAlmostEqual(b["liquiditaet"], 150_000)        # 50.000 + (140.000 − 40.000)
        self.assertIsNone(b["dscr"])                              # kein Kapitaldienst
        self.assertAlmostEqual(b["wert"], 100_000 / 0.09)         # i 10 %, g 1 %

    def test_begruendung_pflicht_und_grenzen(self):
        a, t = _fall()
        with self.assertRaises(SZ.SzenarioFehler):
            SZ.szenario_setzen(t, "Bear", {"umsatz_pct": -10}, "")
        with self.assertRaises(BW.BewertungFehler):               # Unterklasse -> UI faengt sie
            SZ.szenario_setzen(t, "Bear", {"umsatz_pct": -200}, "x")
        with self.assertRaises(SZ.SzenarioFehler):
            SZ.szenario_setzen(t, "Fantasie", {}, "")
        SZ.szenario_setzen(t, "Bear", {"umsatz_pct": "-10", "marge_pp": None}, "Bauflaute laut Kammerbericht")
        self.assertEqual(t["szenarien"]["Bear"]["werte"], {"umsatz_pct": -10.0})
        SZ.szenario_setzen(t, "Bear", {"umsatz_pct": None}, "")   # leer -> wieder nicht definiert
        self.assertNotIn("Bear", t["szenarien"])

    def test_bear_handgerechnet(self):
        a, t = _fall(kredit=True)
        SZ.szenario_setzen(t, "Bear", {"umsatz_pct": -10, "personal_eur": 20_000, "dso_tage": 10,
                                       "invest_eur": 5_000, "zins_pp": 5}, "Test")
        r = SZ.szenarien(a, t)["Bear"]
        # Umsatz 1.080.000; Ergebnis 100.000 − 120.000 × 0,5 − 20.000 = 20.000; EBITDA 60.000
        self.assertAlmostEqual(r["umsatz"], 1_080_000)
        self.assertAlmostEqual(r["ergebnis"], 20_000)
        self.assertAlmostEqual(r["ebitda"], 60_000)
        kd = BW.annuitaet(600_000, 5, 10)
        self.assertAlmostEqual(r["kapitaldienst"], kd)
        self.assertAlmostEqual(r["dscr"], 20_000 / kd)
        cf = 20_000 - 5_000 - 1_080_000 / 365 * 10 - kd
        self.assertAlmostEqual(r["cashflow"], cf)
        self.assertAlmostEqual(r["liquiditaet"], 50_000 + cf)
        self.assertAlmostEqual(r["finanzierungsbedarf"], max(0.0, -(50_000 + cf)))
        self.assertTrue(r["kritisch"])

    def test_fehlende_basis(self):
        a, t = _fall()
        t["parameter"]["steuersatz"]["mittel"] = None
        r = SZ.szenarien(a, t)["Base"]
        self.assertIn("Steuersatz", " ".join(r["fehlt"]))
        a2 = _akte()                                              # ohne Materialaufwand
        _, t2 = _fall()
        self.assertTrue(any("Materialaufwand" in f for f in SZ.basis(a2, t2)["fehlt"]))
        self.assertEqual(SZ.schocks(a2, t2)["schocks"], {})


class Schocks(unittest.TestCase):
    def test_belastungsgrenzen_ohne_kredit(self):
        a, t = _fall()
        s = SZ.schocks(a, t)["schocks"]
        self.assertAlmostEqual(s["S-05"]["grenze"], 25, places=3)        # 150.000 − 6.000 × x = 0
        self.assertAlmostEqual(s["S-10"]["grenze"], 45.625, places=3)    # 1.200.000 ÷ 365 × x = 150.000
        self.assertAlmostEqual(s["S-06"]["grenze"], 25, places=3)        # 600.000 × x % = 150.000
        self.assertIsNone(s["S-08"]["grenze"])                           # 80.000 Forderungen < 150.000
        self.assertIn("Obergrenze", s["S-08"]["grenze_text"])
        self.assertIsNone(s["S-04"]["grenze"])                           # keine Kundendaten -> Grund
        self.assertTrue(s["S-04"]["grund"])
        self.assertIn("Synergien", s["S-16"]["grund"])

    def test_t_sze_01_dscr_grenze(self):
        """T-SZE-01: Bisektion trifft DSCR = 1,0 auf ±0,1 Prozentpunkte."""
        a, t = _fall(kredit=True)
        s = SZ.schocks(a, t)["schocks"]["S-05"]
        # DSCR = (100.000 − 6.000 × x) ÷ 60.000 = 1 -> x = 6,667 (Liquiditaet erst bei 15)
        self.assertAlmostEqual(s["grenze"], 20 / 3, delta=0.1)
        r = SZ.rechnen(a, t, {"umsatz_eur": -1_200_000 * (s["grenze"] + 0.1) / 100})
        self.assertLess(r["dscr"], 1.0)

    def test_staerke_und_bereits_kritisch(self):
        a, t = _fall(kredit=True)
        SZ.schock_setzen(t, {"S-05": "5", "S-06": None})
        self.assertEqual(t["schocks"], {"S-05": 5.0})
        e = SZ.schocks(a, t)["schocks"]["S-05"]["ergebnis"]
        self.assertAlmostEqual(e["ergebnis"], 70_000)
        with self.assertRaises(SZ.SzenarioFehler):
            SZ.schock_setzen(t, {"S-05": -1})
        SZ.szenario_setzen(t, "Base", {"personal_eur": 50_000}, "Ersatz Inhaber")   # DSCR 50.000/60.000 < 1
        s = SZ.schocks(a, t)["schocks"]["S-05"]
        self.assertEqual(s["grenze"], 0.0)
        self.assertIn("bereits", s["grenze_text"])

    def test_synergie_schocks(self):
        a, t = _fall()
        a["antworten"]["SYN-01"] = {"status": "erfasst", "wert": [{"Bereich": "Einkauf", "Beschreibung": "x", "Status": "realisiert",
                                              "Einsparung €/Jahr": 50_000, "Wahrscheinlichkeit %": 100}]}
        from handwerk import strategie as SG
        netto = SG.synergien(a)["netto"]
        self.assertGreater(netto, 0)
        self.assertEqual(netto, 50_000)
        SZ.szenario_setzen(t, "Base", {"synergien_pct": 100, "personal_eur": 120_000}, "Test")
        s = SZ.schocks(a, t)["schocks"]
        self.assertEqual(s["S-16"]["grund"], "")
        # Base: Ergebnis 100.000 − 120.000 + 50.000 = 30.000; Liquiditaet 50.000 + 30.000 = 80.000
        self.assertIsNone(s["S-16"]["grenze"])                           # 80.000 − 50.000 > 0
        SZ.szenario_setzen(t, "Base", {"synergien_pct": 100, "personal_eur": 170_000}, "Test")
        s = SZ.schocks(a, t)["schocks"]                                  # Liquiditaet 30.000 -> Grenze 60 %
        self.assertAlmostEqual(s["S-16"]["grenze"], 60, places=3)
        self.assertAlmostEqual(s["S-15"]["grenze"], 7.2, places=3)       # 60 % von 12 Monaten

if __name__ == "__main__":
    unittest.main()
