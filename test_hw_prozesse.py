"""Prozessreife und IT (PRZ-01 ... PRZ-03, IT-Checkliste). Erwartungswerte handgerechnet.
Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import demo as DE
from handwerk import kataloge as K
from handwerk import prozess as P
from handwerk import prozesse as PZ
from handwerk import scoring as SC
from handwerk import werte as W


def _akte():
    return A.neue_akte("Test GmbH", "G02", nutzer="t")


def _setze(a, fid, w, herkunft="beobachtung_pruefer"):
    P.antwort_setzen(a, fid, W.wert(w, herkunft=herkunft, beleg="B" if herkunft == "dokument" else ""), nutzer="t")


def _auto(a, kid):
    return SC.kriterien(a)[kid]["auto"]


def _alle(n):
    return {d: n for d in PZ.DIMENSIONEN}


class Raster(unittest.TestCase):
    def test_setzen_und_validierung(self):
        a = _akte()
        with self.assertRaises(PZ.ProzessFehler):
            PZ.raster_setzen(a, {"P-99": {"noten": {"Effizienz": 3}}}, nutzer="t")
        with self.assertRaises(PZ.ProzessFehler):
            PZ.raster_setzen(a, {"P-01": {"noten": {"Effizienz": 6}}}, nutzer="t")
        with self.assertRaises(PZ.ProzessFehler):
            PZ.raster_setzen(a, {"P-01": {"noten": {"Effizienz": 2.5}}}, nutzer="t")
        with self.assertRaises(PZ.ProzessFehler):
            PZ.raster_setzen(a, {"P-01": {"na": True, "noten": {"Effizienz": 2}}}, nutzer="t")
        self.assertTrue(PZ.raster_setzen(a, {"P-01": {"noten": {"Effizienz": "3", "Dokumentation": None}},
                                             "P-02": {"noten": {}, "kopf": "nan"}}, nutzer="t"))
        self.assertEqual(PZ.raster_lesen(a), {"P-01": {"na": False, "noten": {"Effizienz": 3}, "kopf": ""}})
        self.assertEqual(a["antworten"]["PRZ-01"]["herkunft"], "beobachtung_pruefer")
        self.assertFalse(PZ.raster_setzen(a, {"P-01": {"noten": {"Effizienz": 3}}}, nutzer="t"))
        self.assertTrue(PZ.raster_setzen(a, {}, nutzer="t"))
        self.assertEqual(PZ.raster_lesen(a), {})

    def test_auswertung_und_prz01(self):
        a = _akte()
        z = {"P-01": {"noten": _alle(4)}, "P-02": {"noten": {"Effizienz": 1, "Dokumentation": 2}},
             "P-19": {"na": True}}
        PZ.raster_setzen(a, z, nutzer="t")
        r = PZ.raster(a)
        self.assertEqual((r["zutreffend"], r["bewertet"]), (24, 2))
        self.assertAlmostEqual(r["mittel"], 35 / 10)                    # 8 × 4 + 1 + 2 = 35 über 10 Noten
        self.assertAlmostEqual(r["je_dimension"]["Effizienz"], 2.5)
        self.assertEqual(r["schwaechste"][0]["id"], "P-02")
        self.assertIn("2 von 24", _auto(a, "PRZ-01")["grund"])        # erst ab der Haelfte
        for i in range(3, 15):                                          # 12 weitere mit Note 1: 14 von 24 >= 12
            z[f"P-{i:02d}"] = {"noten": _alle(1)}
        PZ.raster_setzen(a, z, nutzer="t")
        r = PZ.raster(a)
        self.assertEqual(r["bewertet"], 14)
        self.assertAlmostEqual(r["mittel"], (35 + 12 * 8) / 106)       # 131 / 106 = 1,236
        self.assertEqual(_auto(a, "PRZ-01")["note"], 1)

    def test_na_verringert_basis(self):
        a = _akte()
        z = {pid: {"na": True} for pid in list(PZ.PROZESSE)[2:]}         # nur P-01 und P-02 zutreffend
        z["P-01"] = {"noten": _alle(3)}
        PZ.raster_setzen(a, z, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-01")["note"], 3)                 # 1 von 2 = Haelfte
        z["P-01"] = {"noten": {"Effizienz": 3, "Skalierbarkeit": 4}}    # Ø 3,5 -> 4
        PZ.raster_setzen(a, z, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-01")["note"], 4)


class Kopfmonopole(unittest.TestCase):
    def test_vereinigung_und_stufen(self):
        a = _akte()
        self.assertIsNone(_auto(a, "PRZ-02")["note"])
        _setze(a, "PRZ-02", [{"Prozess": "Kalkulation", "Person-Kennung": "Inhaber"},
                             {"Prozess": "p-14", "Person-Kennung": "MA-03"},
                             {"Prozess": "Kältetechnik", "Person-Kennung": "MA-28"}])
        PZ.raster_setzen(a, {"P-02": {"noten": {"Effizienz": 2}, "kopf": "MA-07"},
                             "P-19": {"na": True, "kopf": "MA-09"}}, nutzer="t")    # n. a. zaehlt nicht
        km = {k["schluessel"]: k for k in PZ.kopfmonopole(a)}
        self.assertEqual(sorted(km), ["P-02", "P-14", "kältetechnik"])
        self.assertEqual(km["P-02"]["personen"], ["Inhaber", "MA-07"])
        self.assertEqual(km["P-02"]["quelle"], ["PRZ-02", "Raster"])
        self.assertEqual(_auto(a, "PRZ-02")["note"], 3)                  # 3 Prozesse: > 1, nicht > 3 -> 3

    def test_stufen(self):
        for n, note in ((0, 5), (1, 4), (2, 3), (3, 3), (4, 2), (5, 2), (6, 1), (8, 1), (9, 0)):
            a = _akte()
            _setze(a, "PRZ-02", [{"Prozess": f"Prozess {i}", "Person-Kennung": "X"} for i in range(n)] or
                   [{"Prozess": "", "Person-Kennung": ""}])
            self.assertEqual(_auto(a, "PRZ-02")["note"], note, n)

    def test_null_nur_mit_ausreichendem_raster(self):
        a = _akte()
        PZ.raster_setzen(a, {pid: {"noten": _alle(3)} for pid in list(PZ.PROZESSE)[:13]}, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-02")["note"], 5)                 # 13 von 25 bewertet, kein Kopfmonopol


class ITReife(unittest.TestCase):
    def test_checkliste_und_spanne(self):
        a = _akte()
        self.assertIsNone(_auto(a, "PRZ-03")["note"])
        with self.assertRaises(PZ.ProzessFehler):
            PZ.it_check_setzen(a, {"IT-C99": "ja"}, nutzer="t")
        with self.assertRaises(PZ.ProzessFehler):
            PZ.it_check_setzen(a, {"IT-C01": "vielleicht"}, nutzer="t")
        ks = list(PZ.IT_CHECKLISTE)
        n = PZ.it_check_setzen(a, {k: "ja" for k in ks[:7]} | {ks[7]: "nein", ks[8]: "unbekannt"}, nutzer="t")
        self.assertEqual(n, 9)
        self.assertIn("it_reife", [e["objekt"] for e in a["audit"]])
        r = PZ.it_reifegrad(a)
        self.assertEqual((r["min"], r["max"], len(r["offen"])), (70.0, 90.0, 2))   # 7 ja; 2 offen (1 leer)
        self.assertIsNone(_auto(a, "PRZ-03")["note"])                   # 70 -> 3,5 -> 4; 90 -> 4,5 -> 5
        self.assertIn("2 Punkte unbekannt", _auto(a, "PRZ-03")["grund"])
        PZ.it_check_setzen(a, {k: "ja" for k in ks[:7]} | {ks[7]: "nein", ks[8]: "nein", ks[9]: "nein"}, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-03")["note"], 4)                 # 70 ÷ 20 = 3,5 -> 4
        PZ.it_check_setzen(a, {k: "ja" for k in ks[:6]} | {k: "nein" for k in ks[6:]}, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-03")["note"], 3)                 # 60 ÷ 20 = 3
        PZ.it_check_setzen(a, {k: "ja" for k in ks[:6]} | {k: "nein" for k in ks[6:9]} | {ks[9]: "unbekannt"},
                           nutzer="t")
        self.assertIsNone(_auto(a, "PRZ-03")["note"])                   # 60–70 -> 3–4
        PZ.it_check_setzen(a, {k: "nein" for k in ks[:9]} | {ks[9]: "unbekannt"}, nutzer="t")
        self.assertIsNone(_auto(a, "PRZ-03")["note"])                   # 0–10 -> 0 bzw. 0,5 -> 1
        PZ.it_check_setzen(a, {k: "nein" for k in ks}, nutzer="t")
        self.assertEqual(_auto(a, "PRZ-03")["note"], 0)
        self.assertEqual(PZ.it_check_setzen(a, {k: "nein" for k in ks}, nutzer="t"), 0)


class ITUebersicht(unittest.TestCase):
    def test_hinweise(self):
        a = _akte()
        _setze(a, "IT-01", [{"Kategorie": "ERP", "Software": "X", "Kosten €/Jahr": "1.200"}], "dokument")
        _setze(a, "IT-05", [{"Software": "X", "übertragbar": "nein", "Kosten €/Jahr": "300"},
                            {"Software": "Y", "übertragbar": "ja"}], "dokument")
        _setze(a, "IT-02", [{"System": "X", "vollständiger Export": "Nein"}], "dokument")
        u = PZ.it_uebersicht(a)
        self.assertEqual((u["software"], u["lizenzen"], u["kosten_jahr"]), (1, 2, 1500.0))
        self.assertEqual((u["nicht_uebertragbar"], u["kein_export"]), (["X"], ["X"]))

    def test_spalten_und_export(self):
        from handwerk import export_inhaber as X
        self.assertEqual(K.spalten_fuer_liste(K.fragen_nach_id()["IT-01"])[1], "Software")
        self.assertEqual(K.spalten_fuer_liste(K.fragen_nach_id()["PRZ-02"]), ["Prozess", "Person-Kennung"])
        a = _akte()
        PZ.it_check_setzen(a, {"IT-C01": "ja"}, nutzer="t")
        PZ.raster_setzen(a, {"P-01": {"noten": {"Effizienz": 3}, "kopf": "GEHEIM-MA"}}, nutzer="t")
        self.assertNotIn("GEHEIM", repr(X.inhalt(a, set(range(1, 11)), nur_offene=False)))
        self.assertNotIn("IT-C01", repr(X.inhalt(a, set(range(1, 11)), nur_offene=False)))

    def test_alte_akte_migriert(self):
        a = _akte()
        del a["it_reife"]
        A.migrieren(a)
        self.assertEqual(a["it_reife"], {})

    def test_demo(self):
        a = DE.demo_akte()
        kr = SC.kriterien(a)
        self.assertEqual(kr["PRZ-01"]["auto"]["note"], 3)               # Ø 2,55 über 14 von 24 Prozessen
        self.assertEqual(kr["PRZ-02"]["auto"]["note"], 2)               # 4 Kopfmonopole (Kalkulation doppelt)
        self.assertIsNone(kr["PRZ-03"]["auto"]["note"])                 # Spanne 60–70
        SC.bewerten(a)


if __name__ == "__main__":
    unittest.main()
