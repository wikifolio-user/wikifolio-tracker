"""Integrationsplan Stufe 9 und Wertsteigerungsplan (Etappe 5c). Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import integration as IG
from handwerk import prozess as P
from handwerk import prozesse as PZ
from handwerk import wertsteigerung as WS
from test_hw_bewertung import _akte, _teil


class Integration(unittest.TestCase):
    def setUp(self):
        self.a = A.neue_akte("T", "G02", nutzer="t")

    def test_vorschlag_und_profil(self):
        self.assertEqual(tuple(IG.punkte()), IG.PHASEN)
        self.assertEqual(len(IG.PUNKTE["Tag 1"]), 8)
        prof = {"zielprofil": {"integration_punkte": {"Tag 1": ["A", "B"]}}}
        self.assertEqual(IG.punkte(prof)["Tag 1"], ("A", "B"))
        self.assertEqual(IG.punkte(prof)["30 Tage"], IG.PUNKTE["30 Tage"])

    def test_punkt_regeln_und_audit(self):
        p = IG.PUNKTE["Tag 1"][0]
        with self.assertRaises(IG.IntegrationFehler):
            IG.punkt_setzen(self.a, "Tag 1", p, status="erledigt", nutzer="t")
        with self.assertRaises(IG.IntegrationFehler):
            IG.punkt_setzen(self.a, "Tag 1", p, status="entfällt", nutzer="t")
        with self.assertRaises(IG.IntegrationFehler):
            IG.punkt_setzen(self.a, "Tag 1", "Erfunden", nutzer="t")
        self.assertFalse(IG.punkt_setzen(self.a, "Tag 1", p, nutzer="t"))         # leer bleibt leer
        self.assertTrue(IG.punkt_setzen(self.a, "Tag 1", p, verantwortlich="GF", status="erledigt",
                                        nachweis="Vollmacht vom 02.01.", nutzer="t"))
        self.assertFalse(IG.punkt_setzen(self.a, "Tag 1", p, verantwortlich="GF", status="erledigt",
                                         nachweis="Vollmacht vom 02.01.", nutzer="t"))
        self.assertIn(f"integration/Tag 1/{p}", [x["objekt"] for x in self.a["audit"]])

    def test_akte_behaelt_liste(self):
        prof = {"zielprofil": {"integration_punkte": {"Tag 1": ["A"]}}}
        IG.punkt_setzen(self.a, "Tag 1", "A", verantwortlich="GF", nutzer="t", profil=prof)
        self.assertEqual(IG.liste(self.a, None)["Tag 1"], ("A",))                  # auch ohne Profil

    def test_prozesse(self):
        with self.assertRaises(IG.IntegrationFehler):
            IG.prozess_setzen(self.a, "P-01", "zentralisieren", "", nutzer="t")
        with self.assertRaises(IG.IntegrationFehler):
            IG.prozess_setzen(self.a, "P-01", "outsourcen", "x", nutzer="t")
        self.assertTrue(IG.prozess_setzen(self.a, "P-14", "zentralisieren", "Rechnung im Shared Service", nutzer="t"))
        self.assertFalse(IG.prozess_setzen(self.a, "P-14", "zentralisieren", "Rechnung im Shared Service",
                                           nutzer="t"))
        self.assertEqual(IG.stand(self.a)["zentral"], 1)
        self.assertTrue(IG.prozess_setzen(self.a, "P-14", None, "", nutzer="t"))
        self.assertEqual(IG.stand(self.a)["zentral"], 0)

    def test_stufe_9(self):
        offen = P.offene_kriterien(self.a, 9)
        self.assertEqual(len(offen), 3)
        for ph, pl in IG.PUNKTE.items():
            for p in pl:
                IG.punkt_setzen(self.a, ph, p, verantwortlich="BM",
                                status="erledigt" if ph == "Tag 1" else "offen",
                                nachweis="ok" if ph == "Tag 1" else "", nutzer="t")
        for pid in PZ.PROZESSE:
            IG.prozess_setzen(self.a, pid, "bewusst eigenständig", "bleibt vor Ort", nutzer="t")
        self.assertEqual(P.offene_kriterien(self.a, 9), [])
        self.assertGreaterEqual(P.UMGESETZT_BIS, 9)

    def test_migration(self):
        del self.a["integration"]
        self.assertEqual(A.migrieren(self.a)["integration"], {})


class Wertsteigerung(unittest.TestCase):
    def test_zwanzig_hebel_ohne_vorgaben(self):
        self.assertEqual(len(WS.HEBEL), 20)
        t = WS.ergaenzen(_teil())
        self.assertEqual(t["wertsteigerung"], {})
        with self.assertRaises(WS.WertsteigerungFehler):
            WS.hebel_setzen(t, "Preisanpassung", {"ergebnis": 10_000}, "x")            # Wahrscheinlichkeit fehlt
        with self.assertRaises(WS.WertsteigerungFehler):
            WS.hebel_setzen(t, "Preisanpassung", {"ergebnis": 10_000, "wahrscheinlichkeit": 50}, "")
        with self.assertRaises(WS.WertsteigerungFehler):
            WS.hebel_setzen(t, "Preisanpassung", {"ergebnis": 1, "wahrscheinlichkeit": 150}, "x")
        with self.assertRaises(WS.WertsteigerungFehler):
            WS.hebel_setzen(t, "Zauberei", {"ergebnis": 1, "wahrscheinlichkeit": 50}, "x")
        WS.hebel_setzen(t, "Preisanpassung", {"ergebnis": None}, "")                   # leer -> nicht angesetzt
        self.assertEqual(t["wertsteigerung"], {})

    def test_wertaenderung_handgerechnet(self):
        a, t = _akte(), WS.ergaenzen(_teil())
        # i 10 %, g 1 %, Steuer 0 %: 9.000 × 50 % ÷ 9 % − 5.000 − 10.000 = 35.000
        WS.hebel_setzen(t, "Wartungs- und Serviceverträge", {"ergebnis": 9_000, "wahrscheinlichkeit": 50,
                                                              "kosten": 5_000, "invest": 10_000, "dauer": 12},
                        "Wartungsquote Verbund")
        au = WS.auswertung(a, t)
        self.assertAlmostEqual(au["zeilen"][0]["wertaenderung"], 35_000)
        self.assertAlmostEqual(au["summe"], 35_000)
        self.assertAlmostEqual(au["heute"], 100_000 / 0.09)                          # getrennt ausgewiesen
        self.assertAlmostEqual(au["ergebnis_gewichtet"], 4_500)

    def test_ohne_parameter_keine_wertaenderung(self):
        from handwerk import bewertung as BW
        t = WS.ergaenzen(BW.teil_ergaenzen(A.bewertung_leer()))
        WS.hebel_setzen(t, "Fördermittel", {"ergebnis": 1_000, "wahrscheinlichkeit": 100}, "Programm X")
        au = WS.auswertung(_akte(), t)
        self.assertIsNone(au["summe"])
        self.assertIn("Parameter", au["grund"])


if __name__ == "__main__":
    unittest.main()
