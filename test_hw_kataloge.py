"""Konsistenzprüfung der Handwerk-Kataloge (Spezifikation Etappe 0, Testplan T-KAT-*)."""
import csv
import os
import unittest

KAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handwerk", "katalog")
CLUSTER = {"BH", "AB", "TGA", "WS", "WF", "DL", "KFZ", "LM"}
HERKUNFT = {
    "dokument", "aussage_inhaber", "aussage_mitarbeiter", "aussage_dritter",
    "beobachtung_pruefer", "einschaetzung_pruefer", "berechnet", "annahme",
    "prognose", "verdacht", "nicht_pruefbar",
}
TYPEN = {
    "text", "zahl", "betrag", "prozent", "jahr", "datum", "janein", "auswahl",
    "mehrfach", "note05", "liste", "aufgabe", "matrix", "pruefpunkt",
}
BEREICHE = {"ERT": 15, "LIQ": 10, "INH": 10, "MIT": 10, "FUE": 8, "KUN": 7, "AUF": 7,
            "PRZ": 6, "ANL": 4, "REC": 5, "MAR": 5, "KUL": 3, "STR": 5, "PRE": 5, "KOO": 0}


def lies(name):
    with open(os.path.join(KAT, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


class TestKataloge(unittest.TestCase):
    def setUp(self):
        self.fragen = lies("fragen.csv")
        self.kriterien = lies("kriterien.csv")
        self.gewerke = lies("gewerke.csv")
        self.dokumente = lies("dokumente.csv")

    def test_ids_eindeutig(self):
        for name, zeilen in (("fragen", self.fragen), ("kriterien", self.kriterien),
                             ("gewerke", self.gewerke), ("dokumente", self.dokumente)):
            ids = [z["id"] for z in zeilen]
            self.assertEqual(len(ids), len(set(ids)), name)

    def test_fragen_felder_gueltig(self):
        self.assertGreaterEqual(len(self.fragen), 300)
        for z in self.fragen:
            self.assertIn(z["antworttyp"], TYPEN, z["id"])
            self.assertIn(z["erwartete_herkunft"], HERKUNFT, z["id"])
            self.assertIn(int(z["stufe"]), range(1, 11), z["id"])
            p = z["pflicht_fuer_freigabe"]
            self.assertTrue(p == "-" or (p[0] == "S" and 1 <= int(p[1:]) <= 10), z["id"])
            if z["optionen"] and not z["optionen"].startswith("siehe"):
                teile = z["optionen"].split("|")
                self.assertGreaterEqual(len(teile), 2, z["id"])
                self.assertTrue(all(t.strip() for t in teile), z["id"])
            f = z["gewerkefilter"]
            self.assertTrue(f == "alle" or set(f.split(",")) <= CLUSTER, z["id"])

    def test_kriterium_verweise_existieren(self):  # T-KAT-01
        ids = {k["id"] for k in self.kriterien}
        fehlend = {z["kriterium"] for z in self.fragen if z["kriterium"]} - ids
        self.assertEqual(fehlend, set())

    def test_kriterien_bereiche_und_gewichte(self):
        for k in self.kriterien:
            self.assertIn(k["bereich"], BEREICHE, k["id"])
            self.assertEqual(int(k["bereichsgewicht"]), BEREICHE[k["bereich"]], k["id"])
            self.assertGreater(float(k["gewicht_im_bereich"].replace(",", ".")), 0, k["id"])
            for a in ("anker_0", "anker_3", "anker_5"):
                self.assertTrue(k[a].strip(), k["id"])
        self.assertEqual(sum(v for b, v in BEREICHE.items() if b != "KOO"), 100)
        for b in BEREICHE:
            self.assertTrue(any(k["bereich"] == b for k in self.kriterien), b)

    def test_gewerke(self):  # T-KAT-02
        self.assertEqual(len(self.gewerke), 37)
        for g in self.gewerke:
            self.assertIn(g["cluster"], CLUSTER, g["id"])

    def test_dokumente(self):
        ids = {k["id"] for k in self.kriterien}
        self.assertGreaterEqual(len(self.dokumente), 80)
        for d in self.dokumente:
            self.assertIn(int(d["anfordern_ab_stufe"]), range(1, 11), d["id"])
            for k in filter(None, d["kriterien"].split(";")):
                self.assertIn(k, ids, d["id"])


if __name__ == "__main__":
    unittest.main()
