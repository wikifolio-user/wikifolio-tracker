"""Lieferanten, Markt und Zukunft, Synergieregister, Strategic Fit (Etappe 4b). Erwartungswerte handgerechnet.
Braucht nur pandas (CI-Schritt 1)."""
import unittest
from unittest import mock

from handwerk import akte as A
from handwerk import demo as DE
from handwerk import kataloge as K
from handwerk import normalisierung as N
from handwerk import prozess as P
from handwerk import scoring as SC
from handwerk import strategie as SG
from handwerk import werte as W


def _akte():
    return A.neue_akte("Test GmbH", "G02", nutzer="t")


def _setze(a, fid, w, herkunft="dokument"):
    P.antwort_setzen(a, fid, W.wert(w, herkunft=herkunft, beleg="B" if herkunft == "dokument" else ""), nutzer="t")


def _auto(a, kid, profil=None):
    return SC.kriterien(a, profil)[kid]["auto"]


def _lieferanten(a):
    _setze(a, "LIE-01", [{"Kennung": "l-1", "Kategorie": "SHK", "Volumen €/Jahr": "400.000"},
                         {"Kennung": "L-2", "Kategorie": "Elektro", "Volumen €/Jahr": "300.000"},
                         {"Kennung": "L-3", "Kategorie": "Hersteller", "Volumen €/Jahr": "200.000"},
                         {"Kennung": "L-4", "Kategorie": "Kleinteile", "Volumen €/Jahr": "100.000"}])
    _setze(a, "LIE-03", [{"Lieferant-Kennung": "L-3", "Art": "Herstellerbindung"},
                         {"Lieferant-Kennung": "L-4", "Art": "Einkaufsgemeinschaft"}])
    _setze(a, "LIE-04", [{"Lieferant-Kennung": "L-1", "Konditionen übertragbar": "nein"},
                         {"Lieferant-Kennung": "L-2", "Konditionen übertragbar": "Ja"}])


def _register(a):
    _setze(a, "SYN-01", [
        {"Bereich": "Einkauf", "Einsparung €/Jahr": "10.000", "Wahrscheinlichkeit %": "80",
         "Status": "vertraglich gesichert"},
        {"Bereich": "Service", "Einsparung €/Jahr": "20.000", "Umsetzungskosten €": "5.000",
         "Wahrscheinlichkeit %": "50", "Status": "geplant"},
        {"Bereich": "Vertrieb", "Einsparung €/Jahr": "1.000", "Zusatzgewinn €/Jahr": "4.000",
         "Zusatzumsatz €/Jahr": "40.000", "Wahrscheinlichkeit %": "40", "Status": "Geprüft"},
        {"Bereich": "Vertrieb", "Einsparung €/Jahr": "50.000", "Wahrscheinlichkeit %": "90", "Status": "Idee"},
        {"Bereich": "Lager", "Einsparung €/Jahr": "3.000", "Wahrscheinlichkeit %": "100", "Status": "realisiert"},
    ], "prognose")
    _setze(a, "SYN-02", [
        {"Art": "IT-Umstellung", "Kosten €/Jahr": "6.000", "Wahrscheinlichkeit %": "50"},
        {"Art": "Abwanderung", "Kosten €/Jahr": "2.000", "Wahrscheinlichkeit %": "50",
         "Begründung": "Vertrieb bleibt getrennt"},
    ], "prognose")


class Lieferanten(unittest.TestCase):
    def test_konzentration_und_bindungen(self):
        a = _akte()
        self.assertFalse(SG.lieferanten(a)["vorhanden"])
        _lieferanten(a)
        li = SG.lieferanten(a)
        self.assertEqual(li["basis"], "Volumen")
        self.assertAlmostEqual(li["top1"], 40.0)                 # 400 / 1.000
        self.assertAlmostEqual(li["top3"], 90.0)                 # (400 + 300 + 200) / 1.000
        z = {l["kennung"]: l for l in li["liste"]}
        self.assertEqual(z["L-1"]["uebertragbar"], "nein")      # Kennung wird normalisiert (l-1 -> L-1)
        self.assertEqual(z["L-2"]["uebertragbar"], "ja")
        self.assertTrue(z["L-3"]["blockiert"])
        self.assertFalse(z["L-4"]["blockiert"])                  # Einkaufsgemeinschaft bindet nicht
        self.assertEqual(li["nicht_uebertragbar"], ["L-1"])

    def test_anteil_als_basis(self):
        a = _akte()
        _setze(a, "LIE-01", [{"Kennung": "A", "Anteil %": "60"}, {"Kennung": "B", "Anteil %": "25"}])
        li = SG.lieferanten(a)
        self.assertEqual((li["basis"], li["top1"], li["top3"]), ("Anteil %", 60.0, 85.0))
        _setze(a, "LIE-01", [{"Kennung": "A", "Anteil %": "60"}, {"Kennung": "B"}])
        self.assertIsNone(SG.lieferanten(a)["top1"])

    def test_einkaufsvergleich(self):
        a = _akte()
        _lieferanten(a)
        with self.assertRaises(SG.StrategieFehler):
            SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4}}, nutzer="t")             # Quelle fehlt
        with self.assertRaises(SG.StrategieFehler):
            SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 150, "quelle": "x"}}, nutzer="t")
        with self.assertRaises(SG.StrategieFehler):
            SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4, "umstellung": -1, "quelle": "x"}}, nutzer="t")
        n = SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": "4", "umstellung": "1.500", "quelle": "Rahmenvertrag"},
                                  "L-3": {"vorteil_pct": 3, "quelle": "Angebot"},
                                  "L-9": {"vorteil_pct": 2, "quelle": "Angebot"},
                                  "L-4": {}}, nutzer="t")
        self.assertEqual(n, 3)
        self.assertEqual(SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4, "umstellung": 1500, "quelle": "Rahmenvertrag"},
                                               "L-3": {"vorteil_pct": 3, "quelle": "Angebot"},
                                               "L-9": {"vorteil_pct": 2, "quelle": "Angebot"}}, nutzer="t"), 0)
        self.assertIn("einkauf", [e["objekt"] for e in a["audit"]])
        v = SG.einkaufsvorteil(a)
        self.assertAlmostEqual(v["brutto_jahr"], 12000.0)        # 300.000 × 4 %; L-3 gebunden, L-9 unbekannt
        self.assertAlmostEqual(v["umstellung"], 1500.0)
        self.assertEqual(sorted(k for k, _ in v["ausgeschlossen"]), ["L-3", "L-9"])

    def test_einkauf_als_synergie_idee(self):
        a = _akte()
        _lieferanten(a)
        with self.assertRaises(SG.StrategieFehler):
            SG.synergie_aus_einkauf(a, nutzer="t")
        SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4, "quelle": "Rahmenvertrag"}}, nutzer="t")
        SG.synergie_aus_einkauf(a, nutzer="t")
        z = a["antworten"]["SYN-01"]["wert"]
        self.assertEqual((z[-1]["Bereich"], z[-1]["Status"], z[-1]["Einsparung €/Jahr"]), ("Einkauf", "Idee", "12000"))
        with self.assertRaises(SG.StrategieFehler):
            SG.synergie_aus_einkauf(a, nutzer="t")                # kein Duplikat
        sy = SG.synergien(a)
        self.assertEqual((sy["e5"], sy["e6"], sy["netto"]), (0, 0, 0))   # Ideen zaehlen nirgends

    def test_einkauf_nicht_im_inhaber_export(self):
        from handwerk import export_inhaber as X
        a = _akte()
        _lieferanten(a)
        SG.einkauf_setzen(a, {"L-2": {"vorteil_pct": 4, "quelle": "GEHEIM-Rahmenvertrag"}}, nutzer="t")
        self.assertNotIn("GEHEIM", repr(X.inhalt(a, set(range(1, 11)), nur_offene=False)))


class Zukunft(unittest.TestCase):
    def test_saldo_und_validierung(self):
        a = _akte()
        with self.assertRaises(SG.StrategieFehler):
            SG.zukunft_setzen(a, {"Wetter": {"1": 1}}, nutzer="t")
        with self.assertRaises(SG.StrategieFehler):
            SG.zukunft_setzen(a, {"KI": {"1": 3}}, nutzer="t")
        with self.assertRaises(SG.StrategieFehler):
            SG.zukunft_setzen(a, {"KI": {"1": 1.5}}, nutzer="t")
        self.assertTrue(SG.zukunft_setzen(a, {"Fachkräfte": {"1": -1, "3": "-2"}, "Energiewende": {"1": 2},
                                              "KI": {"1": None}}, nutzer="t"))
        z = SG.zukunft(a)
        self.assertEqual(z["saldo"]["1"], {"summe": 1, "n": 2, "mittel": 0.5})
        self.assertEqual(z["saldo"]["3"]["summe"], -2)
        self.assertEqual(z["saldo"]["5"]["n"], 0)
        self.assertEqual(z["treiber"], 2)                          # KI ohne Wert zaehlt nicht
        self.assertAlmostEqual(z["mittel"], -1 / 3)
        self.assertEqual(a["antworten"]["ZUK-01"]["herkunft"], "einschaetzung_pruefer")
        self.assertFalse(SG.zukunft_setzen(a, {"Fachkräfte": {"1": -1, "3": -2}, "Energiewende": {"1": 2}},
                                           nutzer="t"))
        SG.zukunft_setzen(a, {}, nutzer="t")
        self.assertEqual(SG.zukunft(a)["treiber"], 0)

    def test_investitionen(self):
        a = _akte()
        _setze(a, "ZUK-02", [{"Thema": "Schulung", "Betrag €": "18.000"}, {"Thema": "Software"}], "einschaetzung_pruefer")
        z = SG.zukunft(a)
        self.assertEqual((z["investitionen_summe"], z["investitionen_ohne_betrag"]), (18000.0, 1))

    def test_mar04_linear(self):
        a = _akte()
        sieben = {t: {"1": 2} for t in SG.TREIBER[:7]}
        SG.zukunft_setzen(a, sieben, nutzer="t")
        self.assertIsNone(_auto(a, "MAR-04")["note"])            # erst ab 8 Treibern
        for wert, note in ((2, 5), (1, 4), (0, 3), (-1, 1), (-2, 0)):
            # 2,5 + 1,25 × Ø, kaufmaennisch gerundet: +1 -> 3,75 -> 4; −1 -> 1,25 -> 1
            SG.zukunft_setzen(a, {t: {"1": wert, "10": wert} for t in SG.TREIBER[:8]}, nutzer="t")
            self.assertEqual(_auto(a, "MAR-04")["note"], note, wert)

    def test_mar03_foerderanteil(self):
        a = _akte()
        self.assertIsNone(_auto(a, "MAR-03")["note"])
        for x, note in ((51, 0), (50, 1), (36, 1), (35, 2), (22, 2), (20, 3), (11, 3), (10, 4), (4, 4), (3, 5), (0, 5)):
            _setze(a, "MAR-04", float(x), "einschaetzung_pruefer")
            self.assertEqual(_auto(a, "MAR-03")["note"], note, x)

    def test_quellenpflicht(self):
        a = _akte()
        for kid in SC.QUELLE_PFLICHT:
            with self.assertRaises(SC.ScoringFehler):
                SC.note_setzen(a, kid, status="bewertet", note=3, grundlage="dokument", begruendung="x", nutzer="t")
            SC.note_setzen(a, kid, status="unbekannt", begruendung="keine Daten", nutzer="t")
            SC.note_setzen(a, kid, status="bewertet", note=3, grundlage="dokument", begruendung="x",
                           nachweis="Statistisches Landesamt, Stand 2026", nutzer="t")
            self.assertEqual(SC.kriterien(a)[kid]["note"], 3)


class Synergien(unittest.TestCase):
    def test_register(self):
        a = _akte()
        self.assertFalse(SG.synergien(a)["vorhanden"])
        _register(a)
        sy = SG.synergien(a)
        self.assertEqual(sy["e5"], 10000)                          # vertraglich gesichert: ungewichtet
        self.assertAlmostEqual(sy["e6"], 12000)                    # 20.000 × 50 % + (1.000 + 4.000) × 40 %
        self.assertAlmostEqual(sy["negativ_summe"], 7000)          # 6.000 × 100 % (ohne Begruendung) + 2.000 × 50 %
        self.assertAlmostEqual(sy["netto"], 18000)                 # 10.000 + 12.000 + 3.000 − 7.000; Idee nicht
        self.assertAlmostEqual(sy["je_status"]["Idee"], 45000)
        self.assertEqual(sy["umsetzung_summe"], 5000)
        self.assertAlmostEqual(sy["synergiewert"], 63000)          # 8.000 + 10.000 + 2.000 + 45.000 + 3.000 − 5.000
        self.assertTrue(any("ohne Begründung" in h for h in sy["hinweise"]))

    def test_hinweise_bei_luecken(self):
        a = _akte()
        _setze(a, "SYN-01", [{"Bereich": "X", "Einsparung €/Jahr": "1000", "Status": "vielleicht"}], "prognose")
        _setze(a, "SYN-02", [{"Art": "Konflikte"}], "prognose")
        h = " ".join(SG.synergien(a)["hinweise"])
        for teil in ("Status fehlt", "Wahrscheinlichkeit", "Kosten je Jahr fehlen"):
            self.assertIn(teil, h)

    def test_als_bereinigung(self):
        a = _akte()
        with self.assertRaises(SG.StrategieFehler):
            SG.als_bereinigung(a, nutzer="t")
        _register(a)
        ids = SG.als_bereinigung(a, nutzer="t")
        self.assertEqual(len(ids), 3)
        b = {x["art"]: x for x in N.liste(a)}
        self.assertEqual((b["NOR-29"]["stufe"], b["NOR-29"]["betrag"]), ("E5", 10000))
        self.assertEqual((b["NOR-30"]["stufe"], b["NOR-30"]["betrag"]), ("E6", 12000))
        self.assertEqual((b["SYN-NEG"]["stufe"], b["SYN-NEG"]["betrag"]), ("E6", -7000))
        self.assertTrue(all(x["jahr"] == "nachhaltig" for x in b.values()))
        with self.assertRaises(SG.StrategieFehler):
            SG.als_bereinigung(a, nutzer="t")                       # nicht doppelt

    def test_str03_stufen(self):
        a = _akte()
        self.assertIsNone(_auto(a, "STR-03")["note"])
        _register(a)
        self.assertIsNone(_auto(a, "STR-03")["note"])               # E4 fehlt
        for netto, note in ((-1, 0), (0, 1), (4999, 2), (5000, 3), (9999, 3), (10000, 4), (19999, 4), (20000, 5)):
            with mock.patch.object(SC._Ctx, "e", lambda self, k: 100000.0), \
                    mock.patch.object(SG, "synergien", lambda a: {"vorhanden": True, "netto": netto}):
                self.assertEqual(_auto(a, "STR-03")["note"], note, netto)


class StrategicFit(unittest.TestCase):
    def test_integration(self):
        a = _akte()
        i = SG.integration(a, None)
        self.assertIn("SYN-04", i["grund"])
        self.assertIsNone(_auto(a, "STR-05")["note"])
        _setze(a, "IT-07", [{"System": "ERP", "Migrationsaufwand Personentage": "30"},
                            {"System": "Zeiterfassung", "Migrationsaufwand Personentage": "20"}], "einschaetzung_pruefer")
        i = SG.integration(a, {})
        self.assertEqual((i["bedarf"], i["quelle"]), (50.0, "IT-07"))
        self.assertIn("Verbundprofil", i["grund"])
        profil = {"zielprofil": {"integration_frei_pt": 100}}
        self.assertEqual(_auto(a, "STR-05", profil)["note"], 4)      # 0,5 -> > 0,4
        for bedarf, note in ((151, 0), (150, 1), (121, 1), (120, 2), (101, 2), (100, 3), (71, 3), (70, 4), (40, 5)):
            _setze(a, "SYN-04", bedarf, "einschaetzung_pruefer")
            self.assertEqual(_auto(a, "STR-05", profil)["note"], note, bedarf)
        self.assertEqual(SG.integration(a, profil)["quelle"], "SYN-04")

    def test_beitrag_str06(self):
        a = _akte()
        with self.assertRaises(SG.StrategieFehler):
            SG.beitrag_setzen(a, {"Region": 6}, nutzer="t")
        with self.assertRaises(SG.StrategieFehler):
            SG.beitrag_setzen(a, {"Golf": 3}, nutzer="t")
        SG.beitrag_setzen(a, {"Region": 4, "Kompetenzen": 3, "Fachkräfte": 4, "Ausbildung": 3}, nutzer="t")
        self.assertIsNone(_auto(a, "STR-06")["note"])               # 4 von 10 < 5
        SG.beitrag_setzen(a, {"Region": 4, "Kompetenzen": 3, "Fachkräfte": 4, "Ausbildung": 3, "Großprojekte": 2},
                          nutzer="t")
        self.assertEqual(_auto(a, "STR-06")["note"], 3)             # Ø 3,2
        SG.beitrag_setzen(a, {d: 5 for d in SG.BEITRAG[:4]} | {SG.BEITRAG[4]: 3}, nutzer="t")
        self.assertEqual(_auto(a, "STR-06")["note"], 5)             # Ø 4,6

    def test_spalten(self):
        self.assertIn("Status", K.spalten_fuer_liste(K.fragen_nach_id()["SYN-01"]))
        self.assertIn("Migrationsaufwand Personentage", K.spalten_fuer_liste(K.fragen_nach_id()["IT-07"]))
        self.assertEqual(K.spalten_fuer_liste(K.fragen_nach_id()["LIE-03"])[0], "Lieferant-Kennung")

    def test_demo(self):
        a = DE.demo_akte()
        kr = SC.kriterien(a)
        self.assertEqual(kr["MAR-03"]["auto"]["note"], 2)           # 22 % Foerderanteil
        self.assertIsNone(kr["MAR-04"]["auto"]["note"])             # nur 4 Treiber eingeschaetzt
        self.assertEqual(kr["STR-06"]["auto"]["note"], 3)           # Ø 19/6 = 3,17
        self.assertIsNone(kr["STR-05"]["auto"]["note"])             # Kapazitaet nicht im Profil
        self.assertEqual(SG.einkaufsvorteil(a)["brutto_jahr"], 9600.0)   # L-2 240.000 × 4 %, L-3 gebunden
        sy = SG.synergien(a)
        self.assertEqual((sy["e5"], sy["e6"], sy["negativ_summe"]), (9000.0, 12000.0, 6000.0))
        SC.bewerten(a)


if __name__ == "__main__":
    unittest.main()
