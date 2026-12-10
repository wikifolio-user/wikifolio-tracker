"""Bereinigung E1-E6 und Anlagen/Investitionsstau (Etappe 2b), handgerechnet. Braucht nur pandas (CI-Schritt 1)."""
import datetime
import unittest

from handwerk import akte as A
from handwerk import anlagen as AN
from handwerk import demo as DEMO
from handwerk import finanzen as F
from handwerk import normalisierung as N
from handwerk import werte as W


def _akte(ebit=200_000, afa=50_000):
    a = A.neue_akte("Test GmbH", "G02", nutzer="t")
    for k, v in (("umsatz", 2_000_000), ("ebit", ebit), ("abschreibungen", afa)):
        if v is not None:
            F.jahr_wert_setzen(a, 2024, k, W.wert(float(v), herkunft="dokument", beleg="JA"), nutzer="t")
    return a


def _b(art, betrag, stufe=None, ziel="ergebnis", jahr="nachhaltig", **kw):
    return dict(art=art, betrag=betrag, stufe=stufe or N.ARTEN[art][1], wirkt_auf=ziel, jahr=jahr,
                herkunft=kw.pop("herkunft", "annahme"), begruendung=kw.pop("begruendung", "Test"), **kw)


class Pruefung(unittest.TestCase):
    def test_pflichtangaben(self):
        a = _akte()
        for falsch, text in [
            (_b("NOR-06", 1000, begruendung=""), "Begründung"),
            (_b("NOR-06", 0), "Betrag"),
            (_b("NOR-06", -1000), "Vorzeichen"),            # private Ausgaben erhoehen das Ergebnis
            (_b("NOR-21", 1000), "Vorzeichen"),
            (_b("NOR-27", -1000), "positiven"),
            (_b("NOR-06", 1000, herkunft="dokument"), "Beleg"),
            (_b("NOR-06", 1000, jahr=1800), "Jahr"),
            (_b("NOR-06", 1000, stufe="E9"), "Stufe"),
            (_b("NOR-06", 1000, ziel="bruecke"), "nicht zulässig"),
            (_b("NOR-15", -1000, ziel=["ergebnis", "bruecke"]), "genau ein Ziel"),
            (_b("NOR-06", 1000, herkunft="geraten"), "Herkunft"),
        ]:
            with self.assertRaises(N.NormFehler, msg=text) as cm:
                N.anlegen(a, falsch, nutzer="t")
            self.assertIn(text, str(cm.exception))
        self.assertEqual(N.liste(a), [])

    def test_anlegen_audit_stufe4_und_loeschen(self):
        a = _akte()
        b = N.anlegen(a, _b("NOR-06", "12.000", herkunft="dokument", beleg="Konto 4900"), nutzer="t")
        self.assertEqual((b["id"], b["betrag"]), ("B-001", 12_000))
        self.assertIn("bereinigung/B-001", [e["objekt"] for e in a["audit"]])
        self.assertEqual(a["stufen"]["4"]["status"], "in_bearbeitung")
        with self.assertRaises(N.NormFehler):
            N.entfernen(a, "B-001", nutzer="t")                     # ohne Begruendung
        self.assertTrue(N.entfernen(a, "B-001", nutzer="t", begruendung="falsch erfasst"))
        self.assertEqual(N.liste(a), [])
        self.assertTrue(A.audit_ok(a)[0])

    def test_doppelzaehlung_zwei_ziele(self):                        # T-NOR-04 / T-NOR-05
        a = _akte()
        N.anlegen(a, _b("NOR-15", -60_000, posten="Investitionsstau Fuhrpark"), nutzer="t")
        with self.assertRaises(N.NormFehler) as cm:
            N.anlegen(a, _b("NOR-15", -60_000, ziel="bruecke", posten="investitionsstau fuhrpark "), nutzer="t")
        self.assertIn("mehreren Zielen", str(cm.exception))
        self.assertEqual(len(N.liste(a)), 1)

    def test_unternehmerlohn_nur_einmal(self):
        a = _akte()
        N.anlegen(a, _b("NOR-01", -90_000), nutzer="t")
        with self.assertRaises(N.NormFehler):
            N.anlegen(a, _b("NOR-02", -80_000), nutzer="t")
        with self.assertRaises(N.NormFehler):
            N.anlegen(a, _b("NOR-02", -80_000, jahr=2024), nutzer="t")   # nachhaltig gilt auch fuer 2024


class Wasserfall(unittest.TestCase):
    def test_handgerechnet(self):
        a = _akte(ebit=200_000, afa=50_000)
        N.anlegen(a, _b("NOR-06", 10_000), nutzer="t")                 # E2 +10.000
        N.anlegen(a, _b("NOR-12", 30_000, jahr=2023), nutzer="t")      # anderes Jahr -> wirkt nicht
        N.anlegen(a, _b("NOR-01", -80_000), nutzer="t")                # E3 -80.000
        N.anlegen(a, _b("NOR-27", 70_000), nutzer="t")                 # E3 50.000 - 70.000 = -20.000
        N.anlegen(a, _b("NOR-21", -110_000), nutzer="t")               # E4 -110.000 + 80.000 (UL entfaellt)
        N.anlegen(a, _b("NOR-29", 5_000), nutzer="t")                  # E5 +5.000
        N.anlegen(a, _b("NOR-15", -40_000, ziel="kapitalbedarf", posten="Stau"), nutzer="t")
        w = N.wasserfall(a, 2024)
        self.assertEqual(w["fehlt"], [])
        self.assertEqual(w["stufen"], {"E1": 200_000, "E2": 210_000, "E3": 110_000, "E4": 80_000,
                                       "E5": 85_000, "E6": 85_000})
        self.assertEqual([b["betrag"] for b in w["kapitalbedarf"]], [-40_000])
        self.assertEqual(N.summe_ziel(a, "kapitalbedarf"), -40_000)
        self.assertEqual(N.wasserfall(a, 2023)["stufen"]["E1"], None)   # kein EBIT 2023 -> nichts geraten

    def test_nur_differenz_wirkt_in_e4(self):                            # T-NOR-01
        a = _akte()
        N.anlegen(a, _b("NOR-01", -90_000), nutzer="t")
        N.anlegen(a, _b("NOR-21", -120_000), nutzer="t")
        w = N.wasserfall(a, 2024)
        self.assertEqual(w["stufen"]["E3"] - w["stufen"]["E4"], 30_000)

    def test_ohne_abschreibungen_kein_nor27(self):
        a = _akte(afa=None)
        N.anlegen(a, _b("NOR-27", 70_000), nutzer="t")
        w = N.wasserfall(a, 2024)
        self.assertEqual(w["stufen"]["E2"], 200_000)
        self.assertIsNone(w["stufen"]["E3"])
        self.assertTrue(any("Abschreibungen" in f for f in w["fehlt"]))

    def test_demo(self):
        a = DEMO.demo_akte()
        w = N.wasserfall(a, 2024)
        self.assertEqual(w["fehlt"], [])
        self.assertEqual(w["doppelzaehlung"], [])
        self.assertIsNotNone(w["stufen"]["E4"])


class Anlagen(unittest.TestCase):
    def _zeilen(self):
        return [
            dict(bezeichnung="Transporter 1", kategorie="Fahrzeug", wiederbeschaffungswert=40_000, restnutzung_jahre=0),
            dict(bezeichnung="Transporter 2", kategorie="Fahrzeug", wiederbeschaffungswert=45_000, restnutzung_jahre=1.5),
            dict(bezeichnung="Bagger", kategorie="Maschine", wiederbeschaffungswert=90_000, ersatz_jahr=2027,
                 reparaturbedarf=3_000),
            dict(bezeichnung="Server", kategorie="IT", wiederbeschaffungswert=10_000, restnutzung_jahre=4),
            dict(bezeichnung="Neue Halle", wiederbeschaffungswert=300_000, notwendig=False),
            dict(bezeichnung="Hebebühne", restnutzung_jahre=2),                 # Wert fehlt -> unvollstaendig
        ]

    def test_investitionsstau_handgerechnet(self):
        a = _akte()
        self.assertEqual(AN.setzen(a, self._zeilen(), nutzer="t"), 6)
        inv = AN.investitionsstau(a, datetime.date(2025, 1, 1))
        # Monate: T1 0 (ueberfaellig), T2 18, Bagger (2027-2025)*12+11 = 35, Server 48
        self.assertEqual(inv["horizonte"], {12: 43_000, 24: 88_000, 36: 178_000, 60: 188_000})
        self.assertEqual(inv["ueberfaellig_summe"], 40_000)
        self.assertEqual(inv["reparatur"], 3_000)
        self.assertEqual(inv["wachstum"], 300_000)                          # getrennt vom Ersatzbedarf
        self.assertEqual(len(inv["unvollstaendig"]), 1)

    def test_setzen_ids_audit_und_validierung(self):
        a = _akte()
        AN.setzen(a, self._zeilen()[:2], nutzer="t")
        self.assertEqual([x["id"] for x in AN.liste(a)], ["A-001", "A-002"])
        zeilen = [dict(x) for x in AN.liste(a)]
        self.assertEqual(AN.setzen(a, zeilen, nutzer="t"), 0)               # unveraendert -> kein Audit
        zeilen[0]["zustand"] = 2
        self.assertEqual(AN.setzen(a, zeilen[:1], nutzer="t"), 2)           # geaendert + geloescht
        self.assertEqual([x["id"] for x in AN.liste(a)], ["A-001"])
        for falsch in (dict(bezeichnung=""), dict(bezeichnung="X", zustand=7), dict(bezeichnung="X", buchwert=-1),
                       dict(bezeichnung="X", baujahr="abc")):
            with self.assertRaises(AN.AnlagenFehler):
                AN.setzen(a, [falsch], nutzer="t")
        self.assertEqual(len(AN.liste(a)), 1)
        self.assertTrue(A.audit_ok(a)[0])

    def test_import_csv(self):
        csv = "Anlage;Baujahr;Restbuchwert;Neupreis\nCaddy;2019;5.000;28.000\nKompressor;2015;0;3.500\n"
        zeilen, spalten = AN.import_erkennen("liste.csv", csv.encode("utf-8"))
        self.assertEqual([z["bezeichnung"] for z in zeilen], ["Caddy", "Kompressor"])
        a = _akte()
        AN.setzen(a, zeilen, nutzer="t")
        self.assertEqual(AN.liste(a)[0]["wiederbeschaffungswert"], 28_000)
        self.assertEqual(AN.liste(a)[0]["buchwert"], 5_000)
        with self.assertRaises(AN.AnlagenFehler):
            AN.import_erkennen("x.pdf", b"%PDF")

    def test_fahrzeuge_aus_anl03_nur_einmal(self):
        a = DEMO.demo_akte()
        n = len(AN.liste(a))
        self.assertEqual(AN.fahrzeuge_uebernehmen(a, nutzer="t"), 0)
        self.assertEqual(len(AN.liste(a)), n)


if __name__ == "__main__":
    unittest.main()
