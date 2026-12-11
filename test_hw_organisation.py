"""Inhaber und Organisation (Etappe 3a): Aufgabenmatrix, Index 5.8 und Ausfallsimulation handgerechnet,
Fuehrungsebene 5.9, Kunden/Auftraege/Projekte/Gewaehrleistung, Rueckfrage-Regeln W-01 ... W-08.
Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import demo as DEMO
from handwerk import finanzen as F
from handwerk import geschaeft as G
from handwerk import normalisierung as N
from handwerk import organisation as O
from handwerk import prozess as P
from handwerk import regeln as R
from handwerk import werte as W


def _akte():
    a = A.neue_akte("Test GmbH", "G02", nutzer="t")
    F.jahr_wert_setzen(a, 2024, "umsatz", W.wert(1_200_000.0, herkunft="dokument", beleg="JA"), nutzer="t")
    F.jahr_wert_setzen(a, 2024, "ebit", W.wert(150_000.0, herkunft="dokument", beleg="JA"), nutzer="t")
    return a


def _aufg(aus="Inhaber", vertretung="", bis="", doku="nein"):
    return {"ausfuehrend": aus, "vertretung": vertretung, "vertretung_bis": bis, "dokumentiert": doku}


def _setze(a, **werte):
    for fid, w in werte.items():
        P.antwort_setzen(a, fid.replace("_", "-"), W.wert(w, herkunft="aussage_inhaber"), nutzer="t")


def _matrix_12(a):
    """12 bekannte Aufgaben: 6 nur Inhaber undokumentiert, 2 nur Inhaber dokumentiert, 4 Team (u. a. INH-A14)."""
    ids = [f["id"] for f in O.aufgaben_fragen()]
    z = {}
    for i, fid in enumerate(["INH-A01", "INH-A02", "INH-A03", "INH-A04", "INH-A05", "INH-A06"]):
        z[fid] = _aufg()
    z["INH-A07"] = _aufg(doku="ja")
    z["INH-A09"] = _aufg(doku="ja")
    for fid in ("INH-A08", "INH-A11", "INH-A12", "INH-A14"):
        z[fid] = _aufg("Team", doku="ja")
    assert set(z) <= set(ids) and len(z) == 12
    O.aufgaben_setzen(a, z, nutzer="t")


class Aufgabenmatrix(unittest.TestCase):
    def test_validierung_und_audit(self):
        a = _akte()
        for falsch in (_aufg(aus="Chef"), _aufg(doku="vielleicht"), {**_aufg(), "zeitanteil_inhaber": 120}):
            with self.assertRaises(O.OrgFehler):
                O.aufgaben_setzen(a, {"INH-A01": falsch}, nutzer="t")
        with self.assertRaises(O.OrgFehler):
            O.aufgaben_setzen(a, {"STA-01": _aufg()}, nutzer="t")
        self.assertEqual(O.aufgaben_setzen(a, {"INH-A01": _aufg(vertretung="MA-03")}, nutzer="t"), 1)
        self.assertEqual(O.aufgabe(a, "INH-A01")["vertretung_bis"], "dauerhaft")       # Vorgabe bei Vertretung
        self.assertEqual(O.aufgaben_setzen(a, {"INH-A01": _aufg(vertretung="MA-03")}, nutzer="t"), 0)
        self.assertEqual(O.aufgaben_setzen(a, {"INH-A01": None}, nutzer="t"), 1)
        self.assertIsNone(O.aufgabe(a, "INH-A01"))
        self.assertEqual(a["stufen"]["4"]["status"], "in_bearbeitung")
        self.assertTrue(A.audit_ok(a)[0])

    def test_rohtext_ist_nicht_strukturiert(self):
        a = _akte()
        _setze(a, INH_A01="macht alles der Chef")
        self.assertIsNone(O.aufgabe(a, "INH-A01"))
        self.assertIn("macht alles", W.anzeige(a["antworten"]["INH-A01"]))


class Index(unittest.TestCase):
    def test_handgerechnet(self):
        a = _akte()
        _matrix_12(a)
        _setze(a, INH_13=30, INH_02=50, FUE_04=4, INH_14=True, INH_15="Prokura MA-12")
        ix = O.index(a)
        k = {c["key"]: c["a"] for c in ix["komponenten"]}
        self.assertAlmostEqual(k["aufgaben"], (6 * 1.0 + 2 * 0.4) / 12)
        self.assertEqual((k["kunden"], k["qualifikation"], k["operativ"], k["notfall"]), (0.3, 0.0, 0.5, 0.0))
        self.assertAlmostEqual(k["vertretung"], 0.2)
        # 100 × (35 × 0,5667 + 20 × 0,3 + 15 × 0 + 10 × 0,5 + 10 × 0,2 + 10 × 0) ÷ 100 = 32,83
        self.assertAlmostEqual(ix["wert"], 32.8333, places=3)
        self.assertEqual((ix["einstufung"], ix["vorlaeufig"]), ("mäßig", False))

    def test_vorlaeufig_und_unbekannt(self):
        a = _akte()
        self.assertIsNone(O.index(a)["wert"])
        _setze(a, INH_13=50)                                    # nur 20 von 100 Gewicht bekannt
        ix = O.index(a)
        self.assertEqual(ix["wert"], 50.0)
        self.assertTrue(ix["vorlaeufig"])
        O.aufgaben_setzen(a, {"INH-A01": _aufg()}, nutzer="t")   # 1 Aufgabe reicht nicht (mind. 12)
        self.assertIsNone({c["key"]: c["a"] for c in O.index(a)["komponenten"]}["aufgaben"])

    def test_qualifikation_und_gewichte_aus_profil(self):
        a = _akte()
        O.aufgaben_setzen(a, {"INH-A14": _aufg(vertretung="MA-07")}, nutzer="t")
        self.assertEqual({c["key"]: c["a"] for c in O.index(a)["komponenten"]}["qualifikation"], 0.5)
        O.aufgaben_setzen(a, {"INH-A14": _aufg()}, nutzer="t")
        _setze(a, INH_13=10)
        profil = {"zielprofil": {"inhaber_gewichte": {"kunden": 0, "qualifikation": 10}}}
        self.assertEqual(O.index(a, profil)["wert"], 100.0)     # nur Qualifikation zaehlt (a = 1)

    def test_einstufung_grenzen(self):
        self.assertEqual([O.einstufung(x) for x in (0, 20, 20.1, 60, 80.5, None)],
                         ["gering", "gering", "mäßig", "erheblich", "kritisch", "nicht berechenbar"])


class Ausfall(unittest.TestCase):
    def test_handgerechnet(self):
        a = _akte()
        O.aufgaben_setzen(a, {"INH-A01": _aufg(), "INH-A11": _aufg(vertretung="MA-12", bis="1 Monat"),
                              "INH-A12": _aufg("Team")}, nutzer="t")
        _setze(a, INH_13=25)                                    # gebunden 300.000 €
        profil = {"zielprofil": {"interim_monatskosten": 10_000}}
        d = {x["dauer"]: x for x in O.ausfall(a, profil)["dauern"]}
        self.assertEqual(d["1 Monat"]["ohne_vertretung"], ["INH-A01"])
        self.assertEqual(d["3 Monate"]["ohne_vertretung"], ["INH-A01", "INH-A11"])
        self.assertEqual(d["1 Monat"]["umsatz_risiko"], 300_000 * 0.05)
        self.assertEqual(d["dauerhaft"]["umsatz_risiko"], 300_000 * 0.70)
        self.assertEqual(d["3 Monate"]["kosten_risiko"], 30_000)
        self.assertEqual(d["1 Monat"]["liquiditaet"], 0.0)                  # Rechnungen vertreten
        self.assertAlmostEqual(d["3 Monate"]["liquiditaet"], 1_200_000 / 365 * 91)
        self.assertIsNone(d["dauerhaft"]["liquiditaet"])
        self.assertIsNone(O.ausfall(a)["dauern"][2]["kosten_risiko"])        # ohne Interimskosten: nicht berechenbar


class Fuehrung(unittest.TestCase):
    ROLLE = dict(kennung="MA-07", rolle="Meister", verantwortung=3, entscheidung=2, vertretung=4, fachlich=5,
                 fuehrung=3, nachfolge=2, doku=True, bindung="unbefristet", abwanderung="mittel",
                 aufgaben="INH-A02, INH-A06")
    BEDARF = dict(art="NOR-21", bezeichnung="GF", fte=1, gehalt=100_000, quelle="Tarif X", ueberlappung_monate=6)

    def test_rollen_abdeckung_und_fue_antworten(self):
        a = _akte()
        O.aufgaben_setzen(a, {"INH-A02": _aufg(), "INH-A06": _aufg("Inhaber und Team"), "INH-A07": _aufg(),
                              "INH-A08": _aufg("Team")}, nutzer="t")
        O.fuehrung_setzen(a, [self.ROLLE, dict(kennung="MA-12", abwanderung="hoch", vertretung=2, doku=False)], [],
                          nutzer="t")
        self.assertEqual([r["id"] for r in O.fuehrung(a)["rollen"]], ["R-001", "R-002"])
        ab = O.abdeckung(a)
        self.assertAlmostEqual(ab["wert"], 2 / 3)                         # A02, A06 von A02, A06, A07
        self.assertEqual(ab["offen"], ["INH-A07"])
        ant = a["antworten"]
        self.assertEqual((ant["FUE-04"]["wert"], ant["FUE-05"]["wert"], ant["FUE-07"]["wert"], ant["FUE-10"]["wert"]),
                         (4, 5, False, "hoch"))
        self.assertEqual(ant["FUE-04"]["herkunft"], "berechnet")
        O.fuehrung_setzen(a, [], [], nutzer="t")                          # Rollen weg -> berechnete Antworten weg
        self.assertNotIn("FUE-04", ant)
        self.assertTrue(A.audit_ok(a)[0])

    def test_validierung(self):
        a = _akte()
        for r in (dict(kennung=""), dict(kennung="X", vertretung=7), dict(kennung="X", aufgaben="INH-A99")):
            with self.assertRaises(O.OrgFehler):
                O.fuehrung_setzen(a, [r], [], nutzer="t")
        for b in ({**self.BEDARF, "quelle": ""}, {**self.BEDARF, "gehalt": None}, {**self.BEDARF, "art": "NOR-01"}):
            with self.assertRaises(O.OrgFehler):
                O.fuehrung_setzen(a, [], [b], nutzer="t")

    def test_bedarf_kosten_und_bereinigung(self):
        a = _akte()
        N.anlegen(a, dict(art="NOR-01", jahr="nachhaltig", betrag=-80_000, stufe="E3", wirkt_auf="ergebnis",
                          herkunft="annahme", begruendung="UL"), nutzer="t")
        O.fuehrung_setzen(a, [], [self.BEDARF], nutzer="t")
        k = O.bedarf_kosten(O.fuehrung(a)["bedarf"][0])
        self.assertEqual(k["laufend"], 125_000)                          # 100.000 × 1,25
        self.assertEqual(k["einmalig"], 25_000 + 6 * 125_000 / 12)       # Recruiting + 6 Monate Ueberlappung
        self.assertEqual(O.einmalkosten_fuehrung(a), k["einmalig"])
        self.assertEqual(a["antworten"]["FUE-11"]["wert"][0]["Vollkosten"], "125000")
        ids = O.fuehrung_als_bereinigung(a, nutzer="t")
        self.assertEqual(len(ids), 1)
        w = N.wasserfall(a, 2024)
        self.assertEqual(w["stufen"]["E3"] - w["stufen"]["E4"], 45_000)  # nur Differenz 125.000 − 80.000
        with self.assertRaises(O.OrgFehler):                              # nicht doppelt
            O.fuehrung_als_bereinigung(a, nutzer="t")


class Geschaeft(unittest.TestCase):
    def test_kunden_und_auftraege(self):
        a = _akte()
        _setze(a, KUN_04=[{"Kennung": "K1", "Umsatz €/Jahr": "240.000", "Inhabergebunden": "ja"},
                          {"Kennung": "K2", "Umsatz €/Jahr": "120.000", "Inhabergebunden": "nein"}],
               AUF_01=[{"Auftrag": "A", "Verbindlichkeit": "verbindlich", "Volumen €": "300.000"},
                       {"Auftrag": "B", "Verbindlichkeit": "Anfrage", "Volumen €": "50.000"},
                       {"Auftrag": "C", "Verbindlichkeit": "irgendwas", "Volumen €": "10"}])
        ku = G.kunden(a)
        self.assertEqual((ku["top1"], ku["top3"], ku["inhabergebunden"]), (20.0, 30.0, ["K1"]))
        au = G.auftragsbestand(a)
        self.assertEqual(au["reichweite_monate"], 3.0)                    # 300.000 ÷ 100.000
        self.assertEqual((au["je_klasse"]["Anfrage"], au["ohne_klasse"]), (50_000, 1))
        self.assertFalse(G.kunden(_akte())["vorhanden"])

    def test_projekte_und_gewaehrleistung(self):
        a = _akte()
        _setze(a, PRJ_01=[{"Projekt": "P1", "Auftragswert €": "100.000"}, {"Projekt": "P2", "Auftragswert €": "50.000"}],
               PRJ_03=[{"Projekt": "P1", "bisherige Kosten €": "70.000", "erwartete Restkosten €": "40.000"}],
               PRJ_04=[{"Projekt": "p1", "Nachtrag genehmigt €": "5.000", "Nachtrag offen €": "9.000"}],
               GEW_02=[{"Projekt": "X", "min €": "1000", "wahrscheinlich €": "2000", "max €": "5000"},
                       {"Projekt": "Y", "min €": "3000", "wahrscheinlich €": "1000", "max €": "4000"},
                       {"Projekt": "Z", "Beschreibung": "ohne Zahlen"}])
        pr = G.projekte(a)
        self.assertEqual(pr["projekte"][0]["ergebnis"], -5_000)            # 100 + 5 − 70 − 40
        self.assertEqual((pr["verlustprojekte"], pr["unvollstaendig"]), (["P1"], ["P2"]))
        gw = G.gewaehrleistung(a)
        self.assertEqual(gw["summe"], {"min": 4_000, "wahrscheinlich": 3_000, "max": 9_000})
        self.assertEqual((gw["ohne_schaetzung"], gw["unplausibel"]), (["Z"], ["Y"]))


class RegelnInterview(unittest.TestCase):
    def _regeln(self, a):
        return {t["regel"] for t in R.pruefen(a)["treffer"] if R.STUFE[t["regel"]] == 5}

    def test_erst_mit_interview(self):
        a = _akte()
        _setze(a, INH_10=24)
        self.assertEqual(self._regeln(a), set())
        self.assertTrue(any(x.startswith("W-01") for x in R.pruefen(a)["nicht_pruefbar"]))

    def test_ausloesend_und_nicht(self):
        a = _akte()
        _setze(a, INT_24=6, INH_10=12, INT_25="MA-07")                   # W-01 (INH-12 leer), W-02
        self.assertEqual(self._regeln(a), {"W-01", "W-02", "W-07"})
        _setze(a, INH_12=[{"MA-Kennung": "MA-07"}], INT_24=24, INT_15="Kalkulation nach Schema X")
        self.assertEqual(self._regeln(a), set())
        _setze(a, INH_13=5, KUN_04=[{"Kennung": f"K{i}", "Inhabergebunden": "ja"} for i in range(3)])
        self.assertIn("W-03", self._regeln(a))
        _matrix_12(a)
        O.aufgaben_setzen(a, {f: _aufg() for f in ("INH-A08", "INH-A11", "INH-A12", "INH-A14")}, nutzer="t")
        self.assertIn("W-04", self._regeln(a))                            # 12 nur Inhaber, INT-26 leer
        _setze(a, INT_26="MA-07 übernimmt")
        self.assertNotIn("W-04", self._regeln(a))
        _setze(a, BES_13=[{"Beschreibung": "Dach"}])
        self.assertIn("W-05", self._regeln(a))
        _setze(a, FIN_16=[{"Jahr": "2023", "Betrag": "50000", "Grund": "Großprojekt"}])
        self.assertIn("W-06", self._regeln(a))

    def test_w08_intern_mit_eigenen_vorjahren(self):
        a = _akte()
        _setze(a, INT_27="nein")
        for j, mat in ((2022, 300_000), (2023, 310_000), (2024, 420_000)):
            F.jahr_wert_setzen(a, j, "umsatz", W.wert(1_000_000.0, herkunft="dokument", beleg="JA"), nutzer="t")
            F.jahr_wert_setzen(a, j, "materialaufwand", W.wert(float(mat), herkunft="dokument", beleg="JA"), nutzer="t")
        t = [x for x in R.pruefen(a)["treffer"] if x["regel"] == "W-08"]
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["an"], "intern")                            # keine Frage an den Inhaber

    def test_stufe5_kriterium(self):
        a = DEMO.demo_akte()
        krit = P.offene_kriterien(a, 5)
        self.assertTrue(any("W-01 … W-08" in k for k in krit))
        for t in R.offene_treffer(a, 5):
            P.rueckfrage_anlegen(a, t["rueckfrage"], an=t["an"], regel=t["regel"], nutzer="t")
        self.assertFalse(any("W-01 … W-08" in k for k in P.offene_kriterien(a, 5)))
        self.assertEqual(len([k for k in P.offene_kriterien(a, 4) if not k.startswith(("Red Flag", "Prüfpunkt"))]), 1)  # W-10


class Demo(unittest.TestCase):
    def test_demo_und_migration(self):
        a = DEMO.demo_akte()
        ix = O.index(a)
        self.assertIsNotNone(ix["wert"])
        self.assertFalse(ix["vorlaeufig"])
        self.assertTrue(A.audit_ok(a)[0])
        b = A.neue_akte("x", "G02", nutzer="t")
        b.pop("fuehrung")
        A.migrieren(b)
        self.assertEqual(b["fuehrung"], {"rollen": [], "bedarf": []})


if __name__ == "__main__":
    unittest.main()
