"""Scoring, Datenqualitaet, Red Flags und W-14 ... W-16 (Etappe 3c, docs/handwerk/06_scoring.md).
Alle Erwartungswerte handgerechnet. Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import besichtigung as B
from handwerk import demo as DEMO
from handwerk import finanzen as F
from handwerk import organisation as O
from handwerk import prozess as P
from handwerk import redflags as RF
from handwerk import regeln as R
from handwerk import scoring as SC
from handwerk import werte as W


def _akte(gewerk="G02"):
    return A.neue_akte("Test GmbH", gewerk, nutzer="t")


def _setze(a, **werte):
    for fid, w in werte.items():
        P.antwort_setzen(a, fid.replace("_", "-"), W.wert(w, herkunft="dokument"), nutzer="t")


def _umsatz(a, jahre_werte, feld="umsatz", herkunft="dokument"):
    for j, v in jahre_werte.items():
        F.jahr_wert_setzen(a, j, feld, W.wert(float(v), herkunft=herkunft, beleg="JA"), nutzer="t")


def _kr(bereich_noten):
    """Kuenstliche Kriterienauswertung {kid: (gewicht, status, note, q)} -> Struktur wie SC.kriterien."""
    return {kid: {"bereich": kid[:3], "gewicht": g, "status": s, "note": n, "q": q}
            for kid, (g, s, n, q) in bereich_noten.items()}


class Treppen(unittest.TestCase):
    def test_treppen_und_verhaeltnis(self):
        st = ((10, 0), (5, 1))
        self.assertEqual(SC._treppe_gross(11, st), 0)
        self.assertEqual(SC._treppe_gross(10, st), 1)          # Grenze selbst ueberschreitet nicht
        self.assertEqual(SC._treppe_gross(5, st), 5)
        self.assertEqual(SC._treppe_klein(4.9, ((5, 1), (10, 3))), 1)
        self.assertEqual(SC._treppe_klein(10, ((5, 1), (10, 3))), 5)
        for r, n in ((0.19, 0), (0.2, 1), (0.59, 2), (0.79, 3), (0.99, 4), (1.0, 5), (3, 5)):
            self.assertEqual(SC._verhaeltnis_note(r), n, r)

    def test_pre_noten(self):
        # Preis/Grenzpreis 1,25 -> > 1,2 -> 1; Preis/EK-Wert 0,75 -> 5; DSCR 1,25 -> < 1,3 -> 3
        self.assertEqual(SC.pre_noten(1_250_000, 1_000_000, 1_666_667, 1.25),
                         {"PRE-01": 1, "PRE-02": 5, "PRE-05": 3})
        self.assertEqual(SC.pre_noten(None, 1, 1, None), {"PRE-01": None, "PRE-02": None, "PRE-05": None})
        self.assertEqual(SC.pre_noten(100, 0, -5, 0.9), {"PRE-01": None, "PRE-02": None, "PRE-05": 0})


class Gewichte(unittest.TestCase):
    def test_basis_summe_und_cluster(self):
        a = _akte()                                            # G02 -> Cluster TGA
        g = SC.bereichsgewichte(a)
        self.assertNotIn("KOO", g)
        self.assertEqual(SC.cluster_mix(a), {"TGA": 1.0})
        self.assertAlmostEqual(g["ERT"], 15.0 * SC.CLUSTER_FAKTOR["ERT"]["TGA"])
        basis = {b: d["gewicht"] for b, d in SC.bereiche_katalog().items() if b != "KOO"}
        self.assertAlmostEqual(sum(basis.values()), 100.0)

    def test_cluster_mix_anteilig(self):
        a = _akte()
        a["kopf"]["cluster_anteile"] = {"BH": "60", "DL": "40", "XX": "99"}
        self.assertEqual(SC.cluster_mix(a), {"BH": 0.6, "DL": 0.4})
        f = 0.6 * SC.CLUSTER_FAKTOR["LIQ"]["BH"] + 0.4 * SC.CLUSTER_FAKTOR["LIQ"]["DL"]
        self.assertAlmostEqual(SC.bereichsgewichte(a)["LIQ"], 10.0 * f)

    def test_kooperation_ersetzt_pre(self):
        a = _akte()
        self.assertFalse(SC.kooperation(a))
        _setze(a, MOD_01=["Kooperation ohne Kapital"])
        self.assertTrue(SC.kooperation(a))
        g = SC.bereichsgewichte(a)
        self.assertNotIn("PRE", g)
        self.assertAlmostEqual(g["KOO"], 5.0 * SC.CLUSTER_FAKTOR["KOO"]["TGA"])


class Formel(unittest.TestCase):
    def test_bereichsnote_abdeckung_bandbreite(self):
        # LIQ: Gewichte 2 (Note 4), 2 (Note 2), 1 (unbekannt), 1 (n. a.)
        kr = _kr({"LIQ-01": (2, "bewertet", 4, 1.0), "LIQ-02": (2, "bewertet", 2, 1.0),
                  "LIQ-03": (1, "unbekannt", None, 0.0), "LIQ-06": (1, "na", None, 0.0)})
        p, ab = SC._note_ueber(list(kr), kr)
        self.assertAlmostEqual(p, (2 * 4 + 2 * 2) / 4 / 5 * 100)          # 60
        self.assertAlmostEqual(ab, 4 / 5 * 100)                           # n. a. zaehlt nicht mit -> 80 %
        lo, _ = SC._note_ueber(list(kr), kr, 0)
        hi, _ = SC._note_ueber(list(kr), kr, 5)
        self.assertAlmostEqual(lo, 12 / 5 / 5 * 100)                      # 48
        self.assertAlmostEqual(hi, 17 / 5 / 5 * 100)                      # 68

    def test_nicht_bewertbar_unter_60_und_gesamt(self):
        a = _akte()
        g = SC.bereichsgewichte(a)
        kr = _kr({"ERT-01": (2, "bewertet", 5, 1.0), "ERT-02": (2, "unbekannt", None, 0.0),
                  "LIQ-01": (3, "bewertet", 3, 1.0), "LIQ-02": (2, "unbekannt", None, 0.0)})
        bs = SC.bereiche(a, kr)
        self.assertFalse(bs["ERT"]["bewertbar"])                          # 50 % < 60 %
        self.assertTrue(bs["LIQ"]["bewertbar"])                           # 60 %
        self.assertAlmostEqual(SC._gesamt(bs), 60.0)                      # nur LIQ zaehlt
        bs5 = SC.bereiche(a, kr, 5)
        erw = (g["ERT"] * (2 * 5 + 2 * 5) / 4 * 20 + g["LIQ"] * (3 * 3 + 2 * 5) / 5 * 20) / (g["ERT"] + g["LIQ"])
        self.assertAlmostEqual(SC._gesamt(bs5), erw)

    def test_datenqualitaet_nach_anteil(self):
        a = _akte()
        g = SC.bereichsgewichte(a)
        kr = _kr({"ERT-01": (3, "bewertet", 4, 1.0), "ERT-02": (1, "bewertet", 4, 0.4),
                  "LIQ-01": (1, "unbekannt", None, 0.0), "LIQ-02": (1, "na", None, 0.0)})
        w1, w2, w3 = g["ERT"] * 3 / 4, g["ERT"] * 1 / 4, g["LIQ"] * 1 / 1
        self.assertAlmostEqual(SC.datenqualitaet(a, kr), (w1 * 1.0 + w2 * 0.4) / (w1 + w2 + w3) * 100)

    def test_klassen_und_grenzen(self):
        self.assertEqual(SC.klasse(90), "Hervorragend geeignet")
        self.assertEqual(SC.klasse(89.99), "Sehr gut geeignet")
        self.assertEqual(SC.klasse(65), SC.KLASSE_AUFLAGEN)
        self.assertEqual(SC.klasse(10), "Nicht geeignet")
        self.assertIsNone(SC.klasse(None))
        self.assertEqual(SC.grenzen_zwischen(55, 85), 3)                  # 60, 70, 80
        self.assertEqual(SC.grenzen_zwischen(60, 70), 1)


class Eintraege(unittest.TestCase):
    def test_validierung(self):
        a = _akte()
        for kw in (dict(status="bewertet", note=3, grundlage="dokument", begruendung=""),
                   dict(status="bewertet", note=6, grundlage="dokument", begruendung="x"),
                   dict(status="bewertet", note=3, grundlage="verdacht", begruendung="x"),
                   dict(status="egal", begruendung="x")):
            with self.assertRaises(SC.ScoringFehler):
                SC.note_setzen(a, "MAR-01", nutzer="t", **kw)
        with self.assertRaises(SC.ScoringFehler):
            SC.note_setzen(a, "XXX-99", status="unbekannt", begruendung="x", nutzer="t")

    def test_uebersteuerung_mit_audit(self):
        a = _akte()
        _umsatz(a, {2024: 1_000_000})
        _setze(a, KUN_04=[{"Kennung": "K1", "Umsatz €/Jahr": "400.000", "Vertrag": "nein"}])
        kr = SC.kriterien(a)
        self.assertEqual((kr["KUN-01"]["note"], kr["KUN-01"]["quelle"]), (0, "automatisch"))   # 40 % > 35 %
        n = len(a["audit"])
        self.assertTrue(SC.note_setzen(a, "KUN-01", status="bewertet", note=2, grundlage="beobachtung_pruefer",
                                       begruendung="Rahmenvertrag bis 2029", nutzer="p"))
        self.assertFalse(SC.note_setzen(a, "KUN-01", status="bewertet", note=2, grundlage="beobachtung_pruefer",
                                        begruendung="Rahmenvertrag bis 2029", nutzer="p"))
        r = SC.kriterien(a)["KUN-01"]
        self.assertEqual((r["note"], r["quelle"], r["q"]), (2, "übersteuert", 0.7))
        e = a["audit"][n]
        self.assertEqual(e["neu"], {"status": "bewertet", "note": 2, "automatische_note": 0})
        self.assertTrue(SC.eintrag_loeschen(a, "KUN-01", nutzer="p"))
        self.assertEqual(SC.kriterien(a)["KUN-01"]["quelle"], "automatisch")

    def test_unbekannt_mit_grund_nie_erfunden(self):
        a = _akte()
        kr = SC.kriterien(a)
        self.assertEqual(kr["ERT-01"]["status"], "unbekannt")
        self.assertIn("E4", kr["ERT-01"]["grund"])
        self.assertIn("Ableitung nicht möglich", kr["KUN-04"]["grund"])
        self.assertIn("PER-01", kr["MIT-02"]["grund"])
        self.assertIn("manuelles Kriterium", kr["MAR-01"]["grund"])
        self.assertIsNone(SC.bewerten(a)["score"])

    def test_na_vier_augen(self):
        a = _akte()
        SC.note_setzen(a, "LIQ-06", status="na", begruendung="kein Kontokorrent", nutzer="p")
        self.assertEqual(SC.kriterien(a)["LIQ-06"]["status"], "na_offen")          # LIQ -> Vier-Augen
        with self.assertRaises(SC.ScoringFehler):
            SC.na_freigeben(a, "LIQ-06", nutzer="p")
        self.assertTrue(SC.na_freigeben(a, "LIQ-06", nutzer="q"))
        self.assertEqual(SC.kriterien(a)["LIQ-06"]["status"], "na")
        k = SC.katalog()
        klein = next(kid for kid, x in k.items() if not SC.vier_augen_na(x))
        SC.note_setzen(a, klein, status="na", begruendung="trifft nicht zu", nutzer="p")
        self.assertEqual(SC.kriterien(a)[klein]["status"], "na")


def _bewertbar_alles(a, note, grundlage="dokument"):
    for kid in SC.katalog():
        SC.note_setzen(a, kid, status="bewertet", note=note, grundlage=grundlage, begruendung="Test", nutzer="t",
                       nachweis="Quelle Test" if kid in SC.QUELLE_PFLICHT else "")


class Gesamt(unittest.TestCase):
    def test_score_klasse_und_deckel(self):
        a = _akte()
        _bewertbar_alles(a, 4)
        e = SC.bewerten(a)
        self.assertAlmostEqual(e["score"], 80.0)
        self.assertEqual(e["bandbreite"], (80.0, 80.0))
        self.assertAlmostEqual(e["datenqualitaet"], 100.0)
        self.assertEqual(e["klasse_roh"], "Sehr gut geeignet")
        # offene Klasse 2 deckelt auf "Aufnahme unter Auflagen pruefen"
        x = RF.anlegen(a, titel="Steuerprüfung offen", klasse=2, status="verdacht", massnahme="Bescheid abwarten",
                       begruendung="Hinweis StB", nutzer="t")
        e = SC.bewerten(a)
        self.assertEqual(e["klasse"], SC.KLASSE_AUFLAGEN)
        RF.erledigt_setzen(a, x["id"], nachweis="Bescheid vom 01.12.", nutzer="t")
        self.assertEqual(SC.bewerten(a)["klasse"], "Sehr gut geeignet")
        # bestaetigte Klasse 1 -> nicht geeignet
        RF.anlegen(a, titel="Zulassung fehlt", klasse=1, status="bestaetigt", begruendung="HWK-Auskunft", nutzer="t")
        self.assertEqual(SC.bewerten(a)["klasse"], "Nicht geeignet")

    def test_nicht_abschliessend_bei_schlechter_datenqualitaet(self):
        a = _akte()
        _bewertbar_alles(a, 3, grundlage="aussage_inhaber")
        e = SC.bewerten(a)
        self.assertAlmostEqual(e["datenqualitaet"], 40.0)
        self.assertTrue(any("Datenqualität" in g for g in e["nicht_abschliessend"]))

    def test_demo_rechnet(self):
        e = SC.bewerten(DEMO.demo_akte())
        self.assertIsNotNone(e["score"])
        lo, hi = e["bandbreite"]
        self.assertLessEqual(lo, e["score"])
        self.assertLessEqual(e["score"], hi)
        self.assertAlmostEqual(e["teilscores"]["Risikoscore"]["punkte"], 100 - 100 * 30000 / 147000)   # 4c-1


class RedFlags(unittest.TestCase):
    def _treffer(self, a, regel, noten=None):
        return [x for x in RF.ausloeser(a, noten or {})["treffer"] if x["regel"] == regel]

    def test_r01_eigenkapital(self):
        a = _akte()
        _umsatz(a, {2024: -50_000}, feld="eigenkapital")
        self.assertEqual(len(self._treffer(a, "R-01")), 1)
        _umsatz(a, {2024: 50_000}, feld="eigenkapital")
        self.assertIn("R-01", RF.ausloeser(a, {})["ok"])

    def test_r06_beteiligungen(self):
        a = _akte()
        self.assertIn("R-06", [r for r, _ in RF.ausloeser(a, {})["nicht_pruefbar"]])
        _setze(a, STA_17=[{"Gesellschafter-Kennung": "G-1", "Anteil %": "70"},
                          {"Gesellschafter-Kennung": "G-2", "Anteil %": "20"}])
        self.assertIn("90", self._treffer(a, "R-06")[0]["text"])
        _setze(a, STA_17=[{"Gesellschafter-Kennung": "G-1", "Anteil %": "70"},
                          {"Gesellschafter-Kennung": "G-2", "Anteil %": "30"}])
        self.assertFalse(self._treffer(a, "R-06"))

    def test_r07_finanzunterlagen(self):
        a = _akte()
        _umsatz(a, {2022: 1, 2023: 1})
        g = RF.r07_gruende(a)
        self.assertTrue(any("nur 2" in x for x in g))
        self.assertTrue(any("keine BWA" in x for x in g))

    def test_r15_index_und_uebergabe(self):
        a = _akte()
        self.assertIn("R-15", [r for r, _ in RF.ausloeser(a, {})["nicht_pruefbar"]])
        orig = O.index
        try:
            O.index = lambda a, profil=None: {"wert": 85.0}
            _setze(a, INH_10=3)
            self.assertEqual(len(self._treffer(a, "R-15")), 1)
            _setze(a, INH_10=6)
            self.assertFalse(self._treffer(a, "R-15"))
        finally:
            O.index = orig

    def test_r18_klasse_nach_vertrag(self):
        a = _akte()
        self.assertFalse(self._treffer(a, "R-18", {"KUN-01": 1}))
        _setze(a, KUN_04=[{"Kennung": "K1", "Umsatz €/Jahr": "400.000", "Vertrag": "nein"}])
        self.assertEqual(self._treffer(a, "R-18", {"KUN-01": 0})[0]["klasse"], 2)
        _setze(a, KUN_04=[{"Kennung": "K1", "Umsatz €/Jahr": "400.000", "Vertrag": "Rahmenvertrag"}])
        self.assertEqual(self._treffer(a, "R-18", {"KUN-01": 0})[0]["klasse"], 3)

    def test_register_validierung(self):
        a = _akte()
        with self.assertRaises(RF.RedFlagFehler):                          # K2 ohne Massnahme
            RF.anlegen(a, regel="R-07", titel="x", klasse=2, status="bestaetigt", begruendung="y", nutzer="t")
        with self.assertRaises(RF.RedFlagFehler):                          # R-09 ohne Fachmann
            RF.anlegen(a, regel="R-09", titel="x", klasse=1, status="bestaetigt", begruendung="eigene Meinung",
                       nutzer="t")
        with self.assertRaises(RF.RedFlagFehler):                          # Begruendung Pflicht
            RF.anlegen(a, titel="x", klasse=3, status="verdacht", begruendung=" ", nutzer="t")
        e = RF.anlegen(a, regel="R-09", titel="x", klasse=1, status="bestaetigt",
                       begruendung="Steuerberater X, Stellungnahme", nutzer="t")
        self.assertEqual(e["id"], "RF-001")
        with self.assertRaises(RF.RedFlagFehler):                          # je Regel nur ein Eintrag
            RF.anlegen(a, regel="R-09", titel="x", klasse=1, status="verdacht", begruendung="y", nutzer="t")
        with self.assertRaises(RF.RedFlagFehler):                          # erledigt braucht Massnahme
            RF.erledigt_setzen(a, "RF-001", nachweis="Doc", nutzer="t")
        self.assertTrue(RF.aendern(a, "RF-001", klasse=1, status="ausgeraeumt", massnahme="",
                                   begruendung="Steuerberater: unbegründet", nutzer="t"))
        self.assertFalse(RF.offen(e))

    def test_verdacht_k1_macht_nicht_abschliessend(self):
        a = _akte()
        _bewertbar_alles(a, 4)
        RF.anlegen(a, titel="Hinweis Schwarzarbeit", klasse=1, status="verdacht", begruendung="Aussage MA",
                   nutzer="t")
        e = SC.bewerten(a)
        self.assertEqual(e["klasse"], "Sehr gut geeignet")                # Verdacht deckelt nicht ...
        self.assertTrue(any("Verdacht" in g for g in e["nicht_abschliessend"]))   # ... ist aber nicht abschliessend

    def test_stufe4_bedingung(self):
        a = _akte()
        _setze(a, STA_17=[{"Gesellschafter-Kennung": "G-1", "Anteil %": "50"}])
        offen = RF.offene_kriterien(a)
        self.assertTrue(any("R-06" in x for x in offen))
        RF.anlegen(a, regel="R-06", titel="Eigentum", klasse=3, status="verdacht", begruendung="Liste unvollständig",
                   nutzer="t")
        self.assertFalse(any("R-06" in x for x in RF.offene_kriterien(a)))


class WRegeln(unittest.TestCase):
    def _w(self, a, regel):
        p = R.pruefen(a)
        return ([x for x in p["treffer"] if x["regel"] == regel], [x for x in p["ok"] if str(x).startswith(regel)])

    def test_w14_vertretung(self):
        a = _akte()
        O.aufgaben_setzen(a, {"INH-A01": {"ausfuehrend": "Inhaber", "vertretung": "MA-03", "vertretung_bis": "",
                                          "dokumentiert": "nein"}}, nutzer="t")
        rolle = dict(kennung="MA-03", rolle="Meister", verantwortung=3, entscheidung=2, vertretung=1, fachlich=4,
                     fuehrung=3, nachfolge=2, doku=True, bindung="unbefristet", abwanderung="mittel", aufgaben="")
        O.fuehrung_setzen(a, [rolle], [], nutzer="t")
        self.assertEqual(len(self._w(a, "W-14")[0]), 1)
        O.fuehrung_setzen(a, [{**rolle, "vertretung": 3}], [], nutzer="t")
        self.assertEqual(self._w(a, "W-14"), ([], ["W-14"]))

    def test_w15_kultur_und_kultur_setzen(self):
        a = _akte()
        ids = [f["id"] for f in B.kultur_merkmale()]
        with self.assertRaises(B.BesichtigungFehler):
            B.kultur_setzen(a, {ids[0]: {"inhaber": 7}}, nutzer="t")
        with self.assertRaises(B.BesichtigungFehler):
            B.kultur_setzen(a, {"STA-01": {"inhaber": 1}}, nutzer="t")
        self.assertEqual(B.kultur_setzen(a, {ids[0]: {"inhaber": 5, "mitarbeiter": 3}}, nutzer="t"), 1)
        self.assertEqual(B.kultur_setzen(a, {ids[0]: {"inhaber": 5, "mitarbeiter": 3}}, nutzer="t"), 0)
        self.assertEqual(len(self._w(a, "W-15")[0]), 1)                    # Differenz 2
        B.kultur_setzen(a, {ids[0]: {"inhaber": 4, "mitarbeiter": 3}}, nutzer="t")
        self.assertFalse(self._w(a, "W-15")[0])

    def test_w16_auftragsbestand(self):
        a = _akte()
        _umsatz(a, {2024: 1_000_000})
        _setze(a, AUF_01=[{"Auftrag": "A", "Verbindlichkeit": "verbindlich", "Volumen €": "1.600.000"}])
        self.assertEqual(len(self._w(a, "W-16")[0]), 1)                    # 1,6 > 1,5 × Umsatz
        _setze(a, AUF_01=[{"Auftrag": "A", "Verbindlichkeit": "verbindlich", "Volumen €": "1.500.000"}])
        self.assertEqual(self._w(a, "W-16"), ([], ["W-16"]))


class Migration(unittest.TestCase):
    def test_alte_akte_bekommt_felder(self):
        a = _akte()
        for k in ("kriterien", "redflags", "kultur_aussagen"):
            del a[k]
        A.migrieren(a)
        self.assertEqual((a["kriterien"], a["redflags"], a["kultur_aussagen"]), ({}, [], {}))


if __name__ == "__main__":
    unittest.main()
