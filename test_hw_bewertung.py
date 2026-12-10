"""Bewertung (Etappe 3b): Verfahren, Bruecke, Kapitalbedarf 36 Monate, Grenzpreis mit DSCR - handgerechnet.
Keine erfundenen Marktparameter: alle Parameter kommen aus dem Test. Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import bewertung as BW
from handwerk import finanzen as F
from handwerk import normalisierung as N
from handwerk import prozess as P
from handwerk import werte as W

ABSCHLUSS = {"umsatz": 1_200_000.0, "ebit": 100_000.0, "abschreibungen": 40_000.0, "bankverbindlichkeiten": 100_000.0,
             "liquide_mittel": 50_000.0, "vorraete": 20_000.0, "forderungen_lul": 80_000.0,
             "bilanzsumme": 500_000.0, "eigenkapital": 200_000.0}
# i = (3 + 5·1 + 1 + 0,5 + 0,5) % = 10 %; g = 1 %; Steuern 0 % -> EV = 100.000 / 9 % = 1.111.111,11
PARAM = {"basiszins": {"niedrig": 4, "mittel": 3, "hoch": 2, "quelle": "Test"},
         "marktrisikopraemie": {"mittel": 5, "quelle": "Test"}, "beta": {"mittel": 1, "quelle": "Test"},
         "zuschlag_groesse": {"mittel": 1, "quelle": "Test"}, "zuschlag_inhaber": {"mittel": 0.5, "quelle": "Test"},
         "zuschlag_fungibilitaet": {"mittel": 0.5, "quelle": "Test"}, "wachstum": {"mittel": 1, "quelle": "Test"},
         "steuersatz": {"mittel": 0, "quelle": "Test"}}


def _akte(**extra):
    a = A.neue_akte("Test GmbH", "G02", nutzer="t")
    for k, v in {**ABSCHLUSS, **extra}.items():
        if v is not None:
            F.jahr_wert_setzen(a, 2024, k, W.wert(v, herkunft="dokument", beleg="JA"), nutzer="t")
    return a


def _teil(**param):
    teil = BW.teil_ergaenzen(A.bewertung_leer())
    BW.parameter_setzen(teil, {**PARAM, **param})
    return teil


class Parameter(unittest.TestCase):
    def test_quelle_pflicht_und_vorgaben(self):
        teil = BW.teil_ergaenzen(A.bewertung_leer())
        with self.assertRaises(BW.BewertungFehler):
            BW.parameter_setzen(teil, {"basiszins": {"mittel": 3}})
        with self.assertRaises(BW.BewertungFehler):
            BW.parameter_setzen(teil, {"basiszins": {"niedrig": 3, "quelle": "x"}})
        with self.assertRaises(BW.BewertungFehler):
            BW.parameter_setzen(teil, {"beta": {"mittel": "abc", "quelle": "x"}})
        BW.parameter_setzen(teil, {"dscr_min": {"mittel": "1,5"}, "steuersatz": {"niedrig": 1, "mittel": 30,
                                                                                  "quelle": "StB"}})
        self.assertEqual(BW.p(teil, "dscr_min"), 1.5)
        self.assertIsNone(teil["parameter"]["steuersatz"]["niedrig"])        # keine Spanne beim Steuersatz
        self.assertEqual(BW.p(teil, "reserve_monate"), 2.0)                  # Vorgabe laut Spezifikation
        self.assertIsNone(BW.p(teil, "basiszins"))                           # keine erfundene Vorgabe

    def test_ohne_parameter_nicht_berechenbar(self):
        a = _akte()
        v = BW.verfahren(a, BW.teil_ergaenzen(A.bewertung_leer()))
        self.assertEqual(v["berechnet"], [])
        self.assertIn("Basiszins %", v["verfahren"]["ertragswert"]["fehlt"])


class Verfahren(unittest.TestCase):
    def test_bew01_ertragswert(self):
        self.assertAlmostEqual(BW.ewige_rente(100_000, 0.10, 0.01), 1_111_111.11, places=2)
        with self.assertRaises(BW.BewertungFehler):
            BW.ewige_rente(100_000, 0.01, 0.01)
        e = BW.ertragswert(_akte(), _teil())
        self.assertAlmostEqual(e["werte"]["mittel"], 100_000 / 0.09, places=2)
        self.assertAlmostEqual(e["werte"]["niedrig"], 100_000 / 0.10, places=2)     # Basiszins 4 %
        self.assertAlmostEqual(e["werte"]["hoch"], 100_000 / 0.08, places=2)        # Basiszins 2 %
        self.assertEqual(e["fehlt"], [])

    def test_steuern(self):
        e = BW.ertragswert(_akte(), _teil(steuersatz={"mittel": 30, "quelle": "StB"}))
        self.assertAlmostEqual(e["werte"]["mittel"], 70_000 / 0.09, places=2)

    def test_awh_nicht_verifiziert(self):
        teil = _teil(awh_basiszins={"mittel": 4, "quelle": "T"}, awh_risikozuschlag={"mittel": 5, "quelle": "T"},
                     awh_individuell={"mittel": 1, "quelle": "T"})
        e = BW.awh(_akte(), teil)
        self.assertAlmostEqual(e["werte"]["mittel"], 1_000_000.0, places=2)          # 100.000 / 10 %, g = 0
        self.assertTrue(any("nicht verifiziert" in h for h in e["hinweis"]))
        teil["awh_verifiziert"] = {"von": "x", "quelle": "Handbuch"}
        self.assertFalse(any("nicht verifiziert" in h for h in BW.awh(_akte(), teil)["hinweis"]))

    def test_dcf_handgerechnet(self):
        teil = _teil(wacc={"mittel": 10, "quelle": "T"})
        teil["planung"] = BW.planung_normalisieren([
            {"jahr": 2026, "ebit": 100_000, "afa": 40_000, "invest": 40_000, "delta_nwc": 0},
            {"jahr": "2025", "ebit": "100.000", "afa": 40_000, "invest": 40_000, "delta_nwc": 0}])
        self.assertEqual([r["jahr"] for r in teil["planung"]], [2025, 2026])
        soll = 100_000 / 1.1 + 100_000 / 1.21 + 100_000 * 1.01 / 0.09 / 1.21
        self.assertAlmostEqual(BW.dcf(_akte(), teil)["werte"]["mittel"], soll, places=2)
        with self.assertRaises(BW.BewertungFehler):
            BW.planung_normalisieren([{"jahr": 2025, "ebit": 1}])

    def test_bew02_multiplikator_gesperrt(self):
        a, teil = _akte(), _teil()
        m = BW.multiplikator(a, teil, "EBIT")
        self.assertTrue(m["gesperrt"])
        self.assertIsNone(m["werte"]["mittel"])
        with self.assertRaises(BW.BewertungFehler):
            BW.vergleich_normalisieren([{"bezeichnung": "X", "basis": "EBIT", "multiple": 5}])     # ohne Quelle
        teil["vergleich"] = BW.vergleich_normalisieren(
            [{"bezeichnung": f"T{i}", "basis": "EBIT", "multiple": m, "quelle": "Kaufvertrag"} for i, m in
             enumerate((7, 4, 5))] + [{"bezeichnung": "D", "basis": "ebitda", "multiple": 3, "quelle": "Studie"}])
        m = BW.multiplikator(a, teil, "EBIT")
        self.assertEqual(m["werte"], {"niedrig": 400_000, "mittel": 500_000, "hoch": 700_000})
        self.assertEqual(BW.multiplikator(a, teil, "EBITDA")["werte"]["mittel"], 420_000)   # (100 + 40) · 3

    def test_ebitda_mit_reinvestitionsbedarf(self):
        a = _akte()
        N.anlegen(a, {"art": "NOR-27", "jahr": "nachhaltig", "betrag": 50_000, "herkunft": "annahme", "stufe": "E3", "wirkt_auf": "ergebnis",
                      "begruendung": "Reinvest"}, nutzer="t")
        e4 = N.wasserfall(a, 2024)["stufen"]["E4"]
        self.assertEqual(e4, 90_000)                                          # 100 + 40 − 50
        self.assertEqual(BW._ebitda(a, _teil()), 140_000)                     # E4 + 50, nicht E4 + 40

    def test_substanz_und_liquidation(self):
        a, teil = _akte(), _teil()
        self.assertIsNone(BW.substanz(a, teil)["werte"]["mittel"])
        with self.assertRaises(BW.BewertungFehler):
            BW.zeitwerte_normalisieren([{"bezeichnung": "Halle", "wert": 1, "herkunft": "Schätzung"}])
        teil["zeitwerte"] = BW.zeitwerte_normalisieren([{"bezeichnung": "Halle", "wert": 300_000,
                                                          "herkunft": "Gutachten"}])
        self.assertEqual(BW.substanz(a, teil)["werte"]["mittel"], 100_000)   # 300 + 20 + 80 − (500 − 200)
        teil["liquidation"] = BW.liquidation_normalisieren([
            {"bezeichnung": "Verkauf", "art": "Erlös", "niedrig": 1_300_000, "mittel": 1_500_000},
            {"bezeichnung": "Sozialplan", "art": "Kosten", "mittel": 30_000}])
        v = BW.verfahren(a, teil)
        self.assertEqual(v["verfahren"]["liquidation"]["werte"], {"niedrig": 970_000, "mittel": 1_170_000,
                                                                  "hoch": 1_170_000})
        self.assertTrue(any("Ertragswert" in h for h in v["hinweise"]))    # 1,17 Mio. > 1,11 Mio.
        self.assertEqual(set(v["berechnet"]), {"ertragswert", "substanz", "liquidation"})


class Bruecke(unittest.TestCase):
    def test_bew03_handgerechnet(self):
        a, teil = _akte(), _teil()
        N.anlegen(a, {"art": "NOR-16", "jahr": "nachhaltig", "betrag": -20_000, "herkunft": "annahme", "stufe": "E3", "wirkt_auf": "bruecke",
                      "begruendung": "Rückstellung fehlt"}, nutzer="t")
        teil["bruecke"] = BW.bruecke_normalisieren([
            {"bezeichnung": "Pension", "art": "Pensionsrückstellungen", "min": -60_000, "wahrscheinlich": -40_000,
             "max": -30_000, "quelle": "Gutachten"},
            {"art": "Nicht betriebsnotwendiges Vermögen", "wahrscheinlich": 25_000, "quelle": "Wertgutachten"}])
        br = BW.bruecke(a, teil)
        # NFV −50.000; NOR-16 −20.000; Pension −60/−40/−30; Vermoegen +25.000
        self.assertEqual(br["summe"], {"niedrig": -105_000, "mittel": -85_000, "hoch": -75_000})
        ek = BW.eigenkapitalwerte(a, teil)["ertragswert"]
        self.assertAlmostEqual(ek["mittel"], 100_000 / 0.09 - 85_000, places=2)
        self.assertAlmostEqual(ek["niedrig"], 100_000 / 0.10 - 105_000, places=2)
        with self.assertRaises(BW.BewertungFehler):
            BW.bruecke_normalisieren([{"art": "Sonstiges", "wahrscheinlich": 1}])          # Quelle fehlt

    def test_ohne_nfv_kein_ek_wert(self):
        a = _akte(bankverbindlichkeiten=None)
        teil = _teil()
        self.assertTrue(BW.bruecke(a, teil)["fehlt"])
        self.assertIsNone(BW.eigenkapitalwerte(a, teil)["ertragswert"]["mittel"])


class Kapitalbedarf(unittest.TestCase):
    def test_kap01_earnout_spitze(self):
        a = _akte(operativer_cashflow=120_000.0)
        teil = _teil(reserve_monate={"mittel": 0})
        with self.assertRaises(BW.BewertungFehler):
            BW.zahlungen_normalisieren([{"monat": 24, "art": "Earn-out", "betrag": 1}])       # ohne Bedingung
        with self.assertRaises(BW.BewertungFehler):
            BW.zahlungen_normalisieren([{"monat": 37, "art": "Kaufpreis", "betrag": 1}])
        teil["zahlungen"] = BW.zahlungen_normalisieren([
            {"monat": 1, "art": "Kaufpreis", "betrag": 500_000},
            {"monat": 24, "art": "Earn-out", "betrag": 300_000, "bedingung": "EBIT 2027 ≥ 150.000 €"}])
        kb = BW.kapitalbedarf(a, teil)
        # Monat 1: 500.000 − 10.000; bis Monat 23: −22 · 10.000 = 270.000; Monat 24: +300.000 − 10.000
        self.assertAlmostEqual(kb["monate"][0]["kumuliert"], 490_000)
        self.assertEqual(kb["monat_spitze"], 24)
        self.assertAlmostEqual(kb["spitze"], 560_000)
        ohne = BW.kapitalbedarf(a, teil, earnout=False)
        self.assertEqual(ohne["monat_spitze"], 1)
        self.assertAlmostEqual(ohne["spitze"], 490_000)

    def test_reserve_und_hinweis_ohne_cashflow(self):
        a, teil = _akte(), _teil()
        kb = BW.kapitalbedarf(a, teil)
        self.assertAlmostEqual(kb["je_art"]["Liquiditätsreserve"], 2 * (1_200_000 - 100_000) / 12)
        self.assertTrue(any("Operativer Cashflow fehlt" in h for h in kb["hinweise"]))

    def test_keine_doppelzaehlung_investitionsstau(self):
        a, teil = _akte(), _teil()
        N.anlegen(a, {"art": "NOR-15", "jahr": "nachhaltig", "betrag": -60_000, "herkunft": "annahme", "stufe": "E3",
                      "wirkt_auf": "kapitalbedarf", "begruendung": "Stau"}, nutzer="t")
        kb = BW.kapitalbedarf(a, teil)
        self.assertNotIn("Investitionsstau", kb["je_art"])
        self.assertEqual(kb["je_art"]["Bereinigung B-001"], 60_000)


class Grenzpreis(unittest.TestCase):
    def _teil(self):
        teil = _teil(bear_abschlag={"mittel": 0, "quelle": "T"}, fk_anteil={"mittel": 100, "quelle": "T"},
                     fk_zins={"mittel": 0, "quelle": "T"}, fk_laufzeit={"mittel": 10, "quelle": "T"})
        teil["darlehen_abloesen"] = True
        teil["zahlungen"] = BW.zahlungen_normalisieren([
            {"monat": 1, "art": "Kaufpreis", "betrag": 800_000},
            {"monat": 1, "art": "Transaktionskosten", "betrag": 11_111.11}])
        return teil

    def test_bew04_gesenkt_bis_dscr(self):
        a, teil = _akte(), self._teil()
        gp = BW.grenzpreis(a, teil)
        # EK = 1.111.111,11 − 50.000; − 11.111,11 Aufnahmekosten = 1.050.000
        self.assertAlmostEqual(gp["vor_finanzierung"], 1_050_000, places=0)
        # DSCR = (140.000 − 0 − 40.000) ÷ (Preis ÷ 10) ≥ 1,3  ->  Preis ≤ 769.230,77
        self.assertEqual(gp["finanzierung"], "gesenkt")
        self.assertAlmostEqual(gp["grenzpreis"], 1_000_000 / 1.3, delta=1)
        self.assertGreaterEqual(gp["dscr"], 1.3)

    def test_bestanden_und_nicht_geprueft(self):
        a, teil = _akte(), self._teil()
        teil["parameter"]["fk_anteil"]["mittel"] = 50.0                    # DSCR = 1e6 / (0,5 · 1,05 Mio.) = 1,9
        gp = BW.grenzpreis(a, teil)
        self.assertEqual(gp["finanzierung"], "bestanden")
        self.assertAlmostEqual(gp["grenzpreis"], 1_050_000, places=0)
        del teil["parameter"]["fk_zins"]
        gp = BW.grenzpreis(a, teil)
        self.assertEqual(gp["finanzierung"], "nicht geprüft")
        self.assertIsNone(gp["grenzpreis"])

    def test_kaufpreis_ueber_grenzpreis(self):
        a, teil = _akte(), self._teil()
        P.antwort_setzen(a, "STA-23", W.wert(900_000.0, herkunft="aussage_inhaber"), nutzer="t")
        kv = BW.kaufpreis_vergleich(a, BW.grenzpreis(a, teil))
        self.assertTrue(kv["ueber"])


class StatusUndFreigabe(unittest.TestCase):
    def test_status_ohne_betraege_und_kriterien(self):
        a = _akte()
        self.assertTrue(BW.offene_kriterien(a))
        teil = Grenzpreis._teil(Grenzpreis())
        teil["zeitwerte"] = [{"bezeichnung": "Halle", "wert": 300_000.0, "herkunft": "Gutachten"}]
        s = BW.status(a, teil)
        self.assertEqual(set(s), {"verfahren", "kapitalbedarf", "grenzpreis", "finanzierung", "awh_verifiziert",
                                  "am", "pre_noten", "liquidation_ueber_fortfuehrung"})
        self.assertFalse(any(isinstance(v, float) for v in s.values()))   # keine Betraege im Pruefteil
        a["bewertung_status"] = s
        self.assertEqual(BW.offene_kriterien(a), [])
        self.assertEqual([h for h in P.offene_kriterien(a, 6) if "Bewert" in h or "Grenz" in h], [])
        a["bewertung_status"] = {**s, "verfahren": ["ertragswert"]}
        self.assertIn("Mindestens zwei", BW.offene_kriterien(a)[0])

    def test_migration(self):
        a = _akte()
        del a["bewertung_status"]
        A.migrieren(a)
        self.assertIsNone(a["bewertung_status"])


class NorAbgleich(unittest.TestCase):
    def test_pflichtfrage_aus_bereinigungen(self):
        a = _akte()
        b = N.anlegen(a, {"art": "NOR-01", "jahr": "nachhaltig", "betrag": -95_000, "herkunft": "annahme", "stufe": "E3",
                          "wirkt_auf": "ergebnis", "begruendung": "Unternehmerlohn"}, nutzer="t")
        w = a["antworten"]["NOR-01"]
        self.assertEqual((w["wert"], w["herkunft"]), (-95_000, "berechnet"))
        N.entfernen(a, b["id"], nutzer="t", begruendung="falsch")
        self.assertNotIn("NOR-01", a["antworten"])

    def test_eigene_antwort_bleibt(self):
        a = _akte()
        P.antwort_setzen(a, "NOR-02", W.wert(1.0, herkunft="aussage_inhaber"), nutzer="t")
        N.anlegen(a, {"art": "NOR-02", "jahr": "nachhaltig", "betrag": -5_000, "herkunft": "annahme", "stufe": "E3", "wirkt_auf": "ergebnis",
                      "begruendung": "x"}, nutzer="t")
        self.assertEqual(a["antworten"]["NOR-02"]["wert"], 1.0)


if __name__ == "__main__":
    unittest.main()
