"""Risikoregister und Massnahmenplan mit Sperre (Etappe 4c-1). Erwartungswerte handgerechnet.
Braucht nur pandas (CI-Schritt 1)."""
import unittest
from unittest import mock

from handwerk import akte as A
from handwerk import demo as DE
from handwerk import redflags as RF
from handwerk import risiken as RI
from handwerk import scoring as SC


def _akte():
    return A.neue_akte("Test GmbH", "G02", nutzer="t")


def _r(**k):
    r = {"kategorie": "Personal", "beschreibung": "Meister geht", "quelle": "Interview", "wahrscheinlichkeit": 50,
         "schaden_erwartet": 20000}
    r.update(k)
    return r


def _rf(a, klasse=2, status="bestaetigt"):
    return RF.anlegen(a, titel="Test-Flag", klasse=klasse, status=status, massnahme="klären" if klasse == 2 else "",
                      begruendung="Test", nutzer="t")


class Register(unittest.TestCase):
    def test_validierung(self):
        a = _akte()
        for falsch in (_r(kategorie="Wetter"), _r(beschreibung=" "), _r(quelle=""), _r(wahrscheinlichkeit=101),
                       _r(wahrscheinlichkeit=""), _r(schaden_erwartet=-1), _r(schaden_max=10000),
                       _r(in_wert="irgendwo"), _r(red_flag="RF-999"), _r(restrisiko="riesig")):
            with self.assertRaises(RI.RisikoFehler, msg=str(falsch)):
                RI.risiko_anlegen(a, falsch, nutzer="t")
        r = RI.risiko_anlegen(a, _r(wahrscheinlichkeit="12,5", schaden_max="30.000"), nutzer="t")
        self.assertEqual((r["id"], r["wahrscheinlichkeit"], r["schaden_max"], r["in_wert"]), ("RI-001", 12.5, 30000.0, "nein"))
        self.assertIn("risiko/RI-001", [e["objekt"] for e in a["audit"]])

    def test_kategorien_aus_profil(self):
        a = _akte()
        p = {"zielprofil": {"risiko_kategorien": ["Eigene A", " "]}}
        self.assertEqual(RI.kategorien(p), ("Eigene A",))
        self.assertEqual(len(RI.kategorien(None)), 18)
        with self.assertRaises(RI.RisikoFehler):
            RI.risiko_anlegen(a, _r(), nutzer="t", profil=p)
        RI.risiko_anlegen(a, _r(kategorie="Eigene A"), nutzer="t", profil=p)

    def test_aendern_loeschen(self):
        a = _akte()
        RI.risiko_anlegen(a, _r(), nutzer="t")
        self.assertFalse(RI.risiko_aendern(a, "RI-001", _r(), nutzer="t"))
        self.assertTrue(RI.risiko_aendern(a, "RI-001", _r(wahrscheinlichkeit=60), nutzer="t"))
        RI.massnahme_anlegen(a, {"titel": "x", "prioritaet": "mittel", "verantwortlich": "bm", "risiko": "RI-001"},
                             nutzer="t")
        with self.assertRaises(RI.RisikoFehler):
            RI.risiko_loeschen(a, "RI-001", begruendung="weg", nutzer="t")       # mit Massnahme verknuepft
        RI.risiko_anlegen(a, _r(), nutzer="t")
        with self.assertRaises(RI.RisikoFehler):
            RI.risiko_loeschen(a, "RI-002", begruendung="", nutzer="t")
        RI.risiko_loeschen(a, "RI-002", begruendung="Doppelt", nutzer="t")
        self.assertEqual([r["id"] for r in RI.risiken(a)], ["RI-001"])

    def test_auswertung_und_score(self):
        a = _akte()
        RI.risiko_anlegen(a, _r(wahrscheinlichkeit=50, schaden_erwartet=20000, schaden_max=40000), nutzer="t")
        RI.risiko_anlegen(a, _r(wahrscheinlichkeit=10, schaden_erwartet=100000, schaden_max=500000), nutzer="t")
        RI.risiko_anlegen(a, _r(wahrscheinlichkeit=100, schaden_erwartet=30000, in_wert="bruecke"), nutzer="t")
        RI.risiko_anlegen(a, _r(wahrscheinlichkeit=5, schaden_erwartet=1000, existenzbedrohend=True), nutzer="t")
        self.assertIn("E4", RI.auswertung(a)["grund"])
        with mock.patch.object(RI, "_e4", lambda a: 100000.0), mock.patch.object(RI, "_eigenkapital", lambda a: 400000.0):
            au = RI.auswertung(a)
            self.assertAlmostEqual(au["erwartungswert_offen"], 10000 + 10000 + 50)   # 50 % × 20.000 + 10 % × 100.000 + 5 % × 1.000
            self.assertAlmostEqual(au["erwartungswert_im_wert"], 30000)
            self.assertAlmostEqual(au["score"], 100 - 100 * 20050 / 100000)
            self.assertEqual(au["existenzbedrohend"], ["RI-002", "RI-004"])       # 500.000 ≥ EK 400.000; markiert
            self.assertEqual(au["max_summe"], 40000 + 500000 + 30000 + 1000)
            sc = SC.bewerten(a)
            self.assertEqual(sc["existenzbedrohend"], ["RI-002", "RI-004"])
            self.assertAlmostEqual(sc["teilscores"]["Risikoscore"]["punkte"], 79.95)
        with mock.patch.object(RI, "_e4", lambda a: 10000.0):
            self.assertEqual(RI.auswertung(a)["score"], 0.0)                      # begrenzt auf 0
        self.assertEqual(RI.auswertung(_akte())["grund"], "Risikoregister leer")


class Massnahmen(unittest.TestCase):
    def test_validierung(self):
        a = _akte()
        for falsch in ({"titel": "", "prioritaet": "hoch", "verantwortlich": "bm"},
                       {"titel": "x", "prioritaet": "dringend", "verantwortlich": "bm"},
                       {"titel": "x", "prioritaet": "hoch", "verantwortlich": ""},
                       {"titel": "x", "prioritaet": "hoch", "verantwortlich": "bm", "frist": "31.01.2027"},
                       {"titel": "x", "prioritaet": "hoch", "verantwortlich": "bm", "abhaengig_von": "MN-009"},
                       {"titel": "x", "prioritaet": "hoch", "verantwortlich": "bm", "kosten": "-5"}):
            with self.assertRaises(RI.RisikoFehler, msg=str(falsch)):
                RI.massnahme_anlegen(a, falsch, nutzer="t")
        m = RI.massnahme_anlegen(a, {"titel": "x", "prioritaet": "zwingend", "verantwortlich": "bm",
                                     "frist": "2027-01-31", "kosten": "1.500"}, nutzer="t")
        self.assertEqual((m["id"], m["vor_aufnahme"], m["kosten"], m["freigabe"]), ("MN-001", True, 1500.0, "offen"))
        m2 = RI.massnahme_anlegen(a, {"titel": "y", "prioritaet": "niedrig", "verantwortlich": "bm",
                                      "abhaengig_von": "MN-001"}, nutzer="t")
        self.assertEqual((m2["abhaengig_von"], m2["vor_aufnahme"]), (["MN-001"], False))
        with self.assertRaises(RI.RisikoFehler):
            RI.erfuellt_setzen(a, "MN-002", nachweis="ok", nutzer="t")            # Abhaengigkeit offen

    def test_ablauf_vier_augen_und_sperre(self):
        a = _akte()
        rf = _rf(a)
        self.assertEqual(len(RI.sperre(a)), 1)                                   # offene Red Flag Klasse 2
        v = RI.vorschlaege(a)
        self.assertEqual((v[0]["prioritaet"], v[0]["vor_aufnahme"], v[0]["red_flag"]), ("zwingend", True, rf["id"]))
        m = RI.massnahme_anlegen(a, {**v[0], "verantwortlich": "bm"}, nutzer="p")
        self.assertEqual(RI.vorschlaege(a), [])
        with self.assertRaises(RI.RisikoFehler):
            RI.massnahme_anlegen(a, {**v[0], "verantwortlich": "bm"}, nutzer="p")   # doppelt zur Red Flag
        self.assertEqual(len(RI.sperre(a)), 2)                                   # Massnahme + Red Flag
        with self.assertRaises(RI.RisikoFehler):
            RI.freigeben(a, m["id"], nutzer="q", rollen={"bm"})                  # noch nicht erfuellt
        with self.assertRaises(RI.RisikoFehler):
            RI.erfuellt_setzen(a, m["id"], nachweis=" ", nutzer="p")
        RI.erfuellt_setzen(a, m["id"], nachweis="Schreiben vom 05.01.2027", nutzer="p")
        with self.assertRaises(RI.RisikoFehler):
            RI.freigeben(a, m["id"], nutzer="p", rollen={"bm"})                  # Vier-Augen
        with self.assertRaises(RI.RisikoFehler):
            RI.freigeben(a, m["id"], nutzer="q", rollen={"pruefer"})             # Rolle
        RI.freigeben(a, m["id"], nutzer="q", rollen={"gf"})
        self.assertEqual(RI.sperre(a), [])
        self.assertTrue(RF.register(a)[0]["erledigt"])                           # Red Flag mit erledigt
        self.assertEqual(SC.bewerten(a)["redflags"]["k2_offen"], [])
        # inhaltliche Aenderung hebt die Freigabe auf
        RI.massnahme_aendern(a, m["id"], {**m, "titel": "anders"}, nutzer="p")
        self.assertEqual(RI.massnahmen(a)[0]["freigabe"], "offen")
        self.assertEqual(len(RI.sperre(a)), 1)                                   # Massnahme wieder offen

    def test_vorschlaege(self):
        a = _akte()
        _rf(a, klasse=3)
        _rf(a, klasse=4)
        _rf(a, klasse=5)
        _rf(a, klasse=2, status="ausgeraeumt")
        RI.risiko_anlegen(a, _r(gegenmassnahme="Bindungsprämie", kosten_gegenmassnahme=5000), nutzer="t")
        RI.risiko_anlegen(a, _r(), nutzer="t")                                   # ohne Gegenmassnahme
        v = RI.vorschlaege(a)
        self.assertEqual([x["grund"][:12] for x in v], ["Red Flag RF-", "Red Flag RF-", "Risiko RI-00"])
        self.assertTrue(v[0]["titel"].startswith("Vertragliche Absicherung"))
        self.assertTrue(v[1]["titel"].startswith("Investition"))
        self.assertEqual((v[2]["titel"], v[2]["kosten"]), ("Bindungsprämie", 5000.0))
        self.assertEqual(RI.sperre(a), [])                                       # keine Klasse 2 offen


class Sonstiges(unittest.TestCase):
    def test_migration_und_export(self):
        from handwerk import export_inhaber as X
        a = _akte()
        del a["risiken"], a["massnahmen"]
        A.migrieren(a)
        self.assertEqual((a["risiken"], a["massnahmen"]), ([], []))
        RI.risiko_anlegen(a, _r(beschreibung="GEHEIM-Risiko"), nutzer="t")
        self.assertNotIn("GEHEIM", repr(X.inhalt(a, set(range(1, 11)), nur_offene=False)))

    def test_demo(self):
        a = DE.demo_akte()
        au = RI.auswertung(a)
        self.assertAlmostEqual(au["erwartungswert_offen"], 30000)               # 60 % × 40.000 + 20 % × 30.000
        self.assertEqual(au["existenzbedrohend"], [])                           # max. 120.000 < EK 700.000
        self.assertEqual(len(RI.sperre(a)), 2)                                  # zwingende Massnahme + Red Flag K2
        self.assertEqual(len(RI.vorschlaege(a)), 0)


if __name__ == "__main__":
    unittest.main()
