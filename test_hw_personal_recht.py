"""Pruefpunkte Recht/Steuern mit Fachfreigabe, Personal und Kultur (Etappe 4a). Erwartungswerte handgerechnet.
Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import organisation as O
from handwerk import personal as PE
from handwerk import prozess as P
from handwerk import pruefpunkte as PP
from handwerk import redflags as RF
from handwerk import scoring as SC
from handwerk import werte as W


def _akte():
    return A.neue_akte("Test GmbH", "G02", nutzer="t")


def _setze(a, fid, w, herkunft="dokument"):
    P.antwort_setzen(a, fid, W.wert(w, herkunft=herkunft), nutzer="t")


def _treffer(a, regel):
    return [x for x in RF.ausloeser(a, {})["treffer"] if x["regel"] == regel]


class Pruefpunkte(unittest.TestCase):
    def test_setzen_und_validierung(self):
        a = _akte()
        with self.assertRaises(PP.PruefpunktFehler):
            PP.setzen(a, "STA-01", status="offen", befund="x", nutzer="p")
        with self.assertRaises(PP.PruefpunktFehler):
            PP.setzen(a, "RE-01", status="kritisch", befund=" ", nutzer="p")       # Befund Pflicht
        with self.assertRaises(PP.PruefpunktFehler):
            PP.setzen(a, "RE-01", status="egal", befund="x", nutzer="p")
        self.assertTrue(PP.setzen(a, "RE-01", status="unauffaellig", befund="", nutzer="p"))
        self.assertFalse(PP.setzen(a, "RE-01", status="unauffaellig", befund="", nutzer="p"))
        self.assertEqual(PP.status(a, "RE-01"), "unauffaellig")
        self.assertEqual(a["stufen"]["4"]["status"], "in_bearbeitung")
        self.assertIn("antwort/RE-01", [e["objekt"] for e in a["audit"]])

    def test_fachfreigabe(self):
        a = _akte()
        PP.setzen(a, "ST-01", status="offen", befund="Bescheid fehlt", nutzer="p")
        with self.assertRaises(PP.PruefpunktFehler):                                # offen nicht freigebbar
            PP.freigeben(a, "ST-01", nutzer="s", rollen={"steuer"})
        PP.setzen(a, "ST-01", status="unauffaellig", befund="", nutzer="p")
        with self.assertRaises(PP.PruefpunktFehler):                                # falsche Rolle
            PP.freigeben(a, "ST-01", nutzer="s", rollen={"recht"})
        with self.assertRaises(PP.PruefpunktFehler):                                # Vier-Augen
            PP.freigeben(a, "ST-01", nutzer="p", rollen={"steuer"})
        self.assertTrue(PP.freigeben(a, "ST-01", nutzer="p", rollen={"steuer"}, vier_augen=False))
        self.assertFalse(PP.freigeben(a, "ST-01", nutzer="s", rollen={"steuer"}))   # schon frei
        self.assertEqual(a["antworten"]["ST-01"]["fachlich_bestaetigt_von"], "p")
        self.assertEqual(a["audit"][-1]["aktion"], "fachlich freigegeben")
        PP.setzen(a, "ST-01", status="auffaellig", befund="Stundung 2025", nutzer="p")  # Aenderung hebt Freigabe auf
        self.assertIsNone(PP.lesen(a, "ST-01")["freigabe"])

    def test_freitext_und_stufe4(self):
        a = _akte()
        _setze(a, "RE-02", "Auszug liegt vor", herkunft="aussage_inhaber")         # z. B. aus dem Fragebogen
        self.assertIsNone(PP.lesen(a, "RE-02")["status"])
        self.assertEqual(PP.offene_kriterien(a), ["Prüfpunkt RE-02 ist nicht klassifiziert (Bereich Recht & Steuern)."])
        PP.setzen(a, "RE-02", status="offen", befund="Gesellschafterliste fehlt", nutzer="p")
        self.assertEqual(PP.offene_kriterien(a), ["Prüfpunkt RE-02 ist offen (Bereich Recht & Steuern)."])
        PP.setzen(a, "RE-07", status="offen", befund="unklar", nutzer="p")          # ohne Pflicht: blockiert nicht
        PP.setzen(a, "RE-05", status="kritisch", befund="x", nutzer="p")            # Pflicht erst S6
        self.assertEqual(len(PP.offene_kriterien(a)), 1)
        PP.setzen(a, "RE-02", status="unauffaellig", befund="", nutzer="p")
        self.assertEqual(PP.offene_kriterien(a), ["Prüfpunkt RE-02 ohne fachliche Freigabe (Bereich Recht & Steuern)."])
        PP.freigeben(a, "RE-02", nutzer="r", rollen={"recht"})
        self.assertEqual(PP.offene_kriterien(a), [])
        self.assertFalse([k for k in P.offene_kriterien(a, 4) if k.startswith("Prüfpunkt")])

    def test_export_ohne_pruefergebnis(self):
        from handwerk import export_inhaber as X
        a = _akte()
        PP.setzen(a, "ST-01", status="kritisch", befund="Rückstand Umsatzsteuer", nutzer="p")
        z = [x for x in X.inhalt(a, {4}, nur_offene=False)["fragen"] if x[0] == "ST-01"]
        self.assertTrue(z)
        self.assertNotIn("kritisch", str(z))
        self.assertNotIn("Rückstand", str(z))

    def test_kriterium_note(self):
        a = _akte()
        # REC-05: RE-10 (ohne Pflicht), RE-11 (Pflicht S4)
        self.assertIsNone(PP.kriterium_note(a, "REC-05")[0])                       # RE-11 fehlt
        PP.setzen(a, "RE-11", status="unauffaellig", befund="", nutzer="p")
        self.assertEqual(PP.kriterium_note(a, "REC-05")[0], 5)
        PP.setzen(a, "RE-10", status="auffaellig", befund="Auflage BG", nutzer="p")
        self.assertEqual(PP.kriterium_note(a, "REC-05")[0], 3)
        PP.setzen(a, "RE-10", status="offen", befund="Auflage BG", nutzer="p")
        self.assertIsNone(PP.kriterium_note(a, "REC-05")[0])
        PP.setzen(a, "RE-11", status="kritisch", befund="keine Unterweisungen", nutzer="p")
        self.assertEqual(PP.kriterium_note(a, "REC-05")[0], 0)                     # kritisch schlaegt offen
        PP.setzen(a, "RE-18", status="na", befund="keine personenbezogenen Daten", nutzer="p")
        self.assertIsNone(PP.kriterium_note(a, "REC-07")[0])                       # nur n. a.
        kr = SC.kriterien(a)
        self.assertEqual((kr["REC-05"]["note"], kr["REC-05"]["quelle"]), (0, "automatisch"))
        self.assertNotIn("REC-03", SC.OFFEN_GRUND)

    def test_redflags_aus_pruefpunkten(self):
        a = _akte()
        nicht = lambda: [r for r, _ in RF.ausloeser(a, {})["nicht_pruefbar"]]       # noqa: E731
        self.assertTrue({"R-02", "R-03", "R-04", "R-13"} <= set(nicht()))
        PP.setzen(a, "ST-01", status="kritisch", befund="USt-Rückstand", nutzer="p")
        self.assertEqual(_treffer(a, "R-02")[0]["klasse"], 2)
        PP.setzen(a, "RE-03", status="unauffaellig", befund="", nutzer="p")
        self.assertIn("R-04", nicht())                                              # RE-06 fehlt noch
        PP.setzen(a, "RE-06", status="na", befund="keine Zulassung nötig", nutzer="p")
        self.assertIn("R-04", RF.ausloeser(a, {})["ok"])
        PP.setzen(a, "RE-10", status="kritisch", befund="BG-Beiträge offen", nutzer="p")
        self.assertEqual(len(_treffer(a, "R-03")), 1)
        PP.setzen(a, "ST-04", status="kritisch", befund="Hinweis Barumsätze", nutzer="p")
        self.assertEqual(_treffer(a, "R-13")[0]["status"], "verdacht")             # nie als Tatsache


class Personal(unittest.TestCase):
    def _liste(self, a, baender):
        _setze(a, "PER-01", [{"Kennung": f"MA-{i:02d}", "Qualifikation": "Geselle", "Vollzeitanteil": "1",
                              "produktiv": "ja", "Altersband": b} for i, b in enumerate(baender, 1)])

    def test_struktur_und_ruhestand_spanne(self):
        a = _akte()
        self.assertFalse(PE.ruhestand(a)["vorhanden"])
        self.assertIn("PER-01", SC.kriterien(a)["MIT-02"]["grund"])
        self._liste(a, ["60+"] * 2 + ["55–59"] * 3 + ["35–44"] * 15)              # 20 Koepfe
        s = PE.struktur(a)
        self.assertEqual((s["koepfe"], s["fte"], s["produktiv"]), (20, 20.0, 20))
        r = PE.ruhestand(a)
        self.assertEqual((r["sicher"], r["moeglich"]), (2, 3))
        self.assertAlmostEqual(r["anteil_min"], 10.0)
        self.assertAlmostEqual(r["anteil_max"], 25.0)
        # 10 % -> Note 4, 25 % -> Note 2: Spanne -> unbekannt mit Grund, keine erfundene Note
        k = SC.kriterien(a)["MIT-02"]
        self.assertEqual(k["status"], "unbekannt")
        self.assertIn("Note 2–4", k["grund"])
        _setze(a, "PER-13", 3, herkunft="annahme")                                 # 15 % -> Note 3
        k = SC.kriterien(a)["MIT-02"]
        self.assertEqual((k["note"], k["q"]), (3, 0.4))

    def test_ruhestand_eindeutig(self):
        a = _akte()
        self._liste(a, ["60+"] + ["35–44"] * 19)                                   # 5 % -> Note 5
        k = SC.kriterien(a)["MIT-02"]
        self.assertEqual(k["note"], 5)

    def test_schluesselpersonen_haltequote_verlust(self):
        a = _akte()
        _setze(a, "PER-11", [{"Kennung": "ma-07", "Grund": "Meister", "Ersetzbarkeit in Monaten": "9",
                              "Abwanderungsrisiko mit Begründung": "Hoch, Angebot Wettbewerber"},
                             {"Kennung": "MA-09", "Grund": "Techniker", "Ersetzbarkeit in Monaten": "6",
                              "Abwanderungsrisiko mit Begründung": "gering"}], herkunft="einschaetzung_pruefer")
        O.fuehrung_setzen(a, [dict(kennung="MA-07", rolle="Meister", abwanderung="mittel", bindung="Prämie"),
                              dict(kennung="MA-12", rolle="Sonstige", abwanderung="mittel")], [], nutzer="t")
        sp = PE.schluesselpersonen(a)
        self.assertEqual([p["kennung"] for p in sp["personen"]], ["MA-07", "MA-09", "MA-12"])
        self.assertEqual(sp["personen"][0]["risiko"], "hoch")                       # PER-11 geht vor
        self.assertEqual(sp["personen"][0]["bindung"], "Prämie")
        self.assertEqual(sp["je_risiko"], {"gering": 1, "mittel": 1, "hoch": 1, "unbekannt": 0})
        self.assertAlmostEqual(sp["erwartet_bleiben"], (40 + 95 + 75) / 100)        # 2,1
        self.assertAlmostEqual(sp["haltequote_pct"], 70.0)
        v = sp["verlust"]
        self.assertEqual((v["max_monate"], v["summe_monate"], v["ohne_angabe"]), (9, 15, 1))
        self.assertAlmostEqual(v["erwartete_luecke_monate"], 9 * 0.6 + 6 * 0.05)    # 5,7
        self.assertEqual(SC.kriterien(a)["MIT-05"]["note"], 3)                     # 1 x hoch
        profil = {"zielprofil": {"haltequote_pct": {"hoch": 20, "mittel": 50}}}
        sp2 = PE.schluesselpersonen(a, profil)
        self.assertAlmostEqual(sp2["haltequote_pct"], (20 + 95 + 50) / 3)

    def test_mit05_stufen(self):
        a = _akte()
        self.assertIn("keine Schlüsselpersonen", SC.kriterien(a)["MIT-05"]["grund"])
        for risiken, note in ((["hoch", "hoch"], 0), (["gering", "mittel"], 4), (["gering"], 5)):
            _setze(a, "PER-11", [{"Kennung": f"MA-{i}", "Abwanderungsrisiko mit Begründung": r}
                                 for i, r in enumerate(risiken)])
            self.assertEqual(SC.kriterien(a)["MIT-05"]["note"], note, risiken)
        _setze(a, "PER-11", [{"Kennung": "MA-1", "Abwanderungsrisiko mit Begründung": "weiß nicht"}])
        self.assertEqual(SC.kriterien(a)["MIT-05"]["status"], "unbekannt")

    def test_krankenquote_und_ueberstunden(self):
        a = _akte()
        for x, n in ((10.5, 0), (10, 1), (8.3, 1), (8.25, 2), (6.5, 3), (5.0, 4), (3.5, 5)):
            _setze(a, "PER-04", x)
            self.assertEqual(SC.kriterien(a)["MIT-06"]["note"], n, x)
        self._liste_n(a, 10)
        for h, n in ((1700, 0), (1600, 1), (800, 3), (400, 4), (200, 5)):
            _setze(a, "PER-05", [{"Stunden": str(h), "Tage": "50"}])
            self.assertEqual(SC.kriterien(a)["MIT-07"]["note"], n, h)
        self.assertAlmostEqual(PE.ueberstunden(a)["tage_je_ma"], 5.0)

    def _liste_n(self, a, n):
        _setze(a, "PER-01", [{"Kennung": f"MA-{i}"} for i in range(n)])


class Kultur(unittest.TestCase):
    def test_setzen_behaelt_andere_quellen(self):
        a = _akte()
        self.assertEqual(PE.kultur_setzen(a, {"KUL-09": {"fakt": 4, "pruefer": 2}}, nutzer="t"), 1)
        PE.kultur_setzen(a, {"KUL-09": {"inhaber": 5, "mitarbeiter": 3}}, nutzer="t")
        self.assertEqual(a["kultur_aussagen"]["KUL-09"], {"fakt": 4, "inhaber": 5, "mitarbeiter": 3, "pruefer": 2})
        with self.assertRaises(PE.PersonalFehler):
            PE.kultur_setzen(a, {"KUL-09": {"fakt": 6}}, nutzer="t")
        PE.kultur_setzen(a, {"KUL-09": {q: None for q in PE.QUELLEN}}, nutzer="t")
        self.assertNotIn("KUL-09", a["kultur_aussagen"])

    def test_verdichtung_und_kriterium(self):
        a = _akte()
        PE.kultur_setzen(a, {"KUL-12": {"fakt": 4, "pruefer": 2}, "KUL-13": {"inhaber": 1, "mitarbeiter": 3}},
                         nutzer="t")
        tab = PE.kultur_tabelle(a)
        self.assertAlmostEqual(tab["KUL-12"]["note"], (4 * 1.0 + 2 * 0.7) / 1.7)    # 3,18
        self.assertAlmostEqual(tab["KUL-13"]["note"], 2.0)
        n, _, _, herk = PE.kultur_kriterium(a, "KUL-01")                          # 2 von 3 Merkmalen
        self.assertEqual(n, round((3.176470588 + 2.0) / 2))                       # Ø 2,59 -> 3
        self.assertIn("aussage_mitarbeiter", herk)
        self.assertIsNone(PE.kultur_kriterium(a, "KUL-05")[0])
        # Antwort im Fragenformular fuellt die Quelle ihrer Herkunft
        _setze(a, "KUL-14", 5, herkunft="beobachtung_pruefer")
        self.assertEqual(PE.kultur_tabelle(a)["KUL-14"]["pruefer"], 5)
        self.assertEqual(SC.kriterien(a)["KUL-01"]["note"], 3)                     # (3,18 + 2 + 5) / 3 = 3,39
        self.assertEqual(SC.kriterien(a)["KUL-04"]["grund"], "noch nicht bewertet (manuelles Kriterium)")

    def test_annahmen_aus_profil(self):
        self.assertEqual(PE.annahmen()["haltequote_pct"], {"gering": 95.0, "mittel": 75.0, "hoch": 40.0})
        self.assertEqual(PE.annahmen({"zielprofil": {"haltequote_pct": {"gering": 90, "xx": 1}}})["haltequote_pct"]
                         ["gering"], 90.0)


if __name__ == "__main__":
    unittest.main()
