"""Handwerksbewertung Etappe 1 - Rechenkern ohne Zusatzpakete: Wert-Objekte, Audit-Kette, Stufen und
Freigaben, Unterlagen-Relevanz, Vorqualifizierung (Testplan docs/handwerk/11_testplan.md)."""
import copy
import unittest

from handwerk import akte as A
from handwerk import audit as AU
from handwerk import demo as DEMO
from handwerk import dokumente as D
from handwerk import kataloge as K
from handwerk import prozess as P
from handwerk import vorqualifizierung as V
from handwerk import werte as W

ALLE = set(P.ROLLEN)


class Werte(unittest.TestCase):
    def test_parse_zahl(self):
        faelle = {"1.234.567,89": 1234567.89, "1,234,567.89": 1234567.89, "12,5": 12.5, "3.5": 3.5, "1.234": 1234,
                  "€ 3.000": 3000, "12 %": 12, "-7,25": -7.25, "(500)": -500, "0.5": 0.5, "": None, "abc": None,
                  None: None, 42: 42.0, True: None}
        for roh, soll in faelle.items():
            self.assertEqual(W.parse_zahl(roh), soll, roh)

    def test_wert_unbekannt_braucht_begruendung(self):
        with self.assertRaises(W.WertFehler):
            W.wert(status="unbekannt")
        wo = W.wert(status="unbekannt", begruendung="liegt nicht vor")
        self.assertIsNone(wo["wert"])
        self.assertTrue(W.ist_erledigt(wo))
        self.assertIsNone(W.zahl(wo))                      # T-WRT-01: unbekannt ist nie 0
        self.assertEqual(W.anzeige(wo), "unbekannt")

    def test_wert_leer_und_herkunft(self):
        with self.assertRaises(W.WertFehler):
            W.wert("  ")
        with self.assertRaises(W.WertFehler):
            W.wert(5, herkunft="geraten")
        self.assertEqual(W.zahl(W.wert("1.000,5")), 1000.5)
        self.assertFalse(W.ist_erledigt(None))


class Audit(unittest.TestCase):
    def test_kette_und_manipulation(self):                 # T-AUD-01
        p = []
        for i in range(5):
            AU.anhaengen(p, nutzer="x", rolle="bm", objekt=f"o{i}", aktion="a", neu=i)
        self.assertEqual(AU.pruefen(p), (True, None))
        q = copy.deepcopy(p)
        q[2]["neu"] = 99
        self.assertEqual(AU.pruefen(q), (False, 3))
        r = copy.deepcopy(p)
        del r[1]
        self.assertFalse(AU.pruefen(r)[0])


def _akte_stufe1_fertig():
    a = A.neue_akte("Test GmbH", "G01", nutzer="anna", rolle="bm")
    for f in P.offene_pflichtfragen(a, 1):
        if f["antworttyp"] == "janein":
            wo = W.wert(False, herkunft="einschaetzung_pruefer")
        else:
            wo = W.wert(status="unbekannt", herkunft=f["erwartete_herkunft"], begruendung="Test")
        P.antwort_setzen(a, f["id"], wo, nutzer="anna")
    return a


class Stufen(unittest.TestCase):
    def test_pflicht_und_freigabe_mit_vier_augen(self):
        a = A.neue_akte("Test GmbH", "G01", nutzer="anna", rolle="bm")
        ok, hind = P.freigabe_moeglich(a, 1)
        self.assertFalse(ok)
        self.assertIn("Pflichtfrage", hind[0])
        with self.assertRaises(P.ProzessFehler):
            P.einreichen(a, 1, nutzer="anna", rollen=ALLE)
        a = _akte_stufe1_fertig()
        self.assertEqual(a["stufen"]["1"]["status"], "in_bearbeitung")
        P.einreichen(a, 1, nutzer="anna", rollen={"bm"})
        with self.assertRaises(P.ProzessFehler):            # Vier-Augen-Prinzip
            P.freigeben(a, 1, nutzer="anna", rollen={"bm"})
        with self.assertRaises(P.ProzessFehler):            # falsche Rolle
            P.freigeben(a, 1, nutzer="bernd", rollen={"technik"})
        P.freigeben(a, 1, nutzer="bernd", rollen={"bm"})
        self.assertEqual(a["stufen"]["1"]["status"], "freigegeben")
        self.assertEqual(P.aktuelle_stufe(a), 2)
        self.assertEqual(AU.pruefen(a["audit"]), (True, None))

    def test_einzelbetrieb_ohne_vier_augen(self):
        a = _akte_stufe1_fertig()
        P.einreichen(a, 1, nutzer="anna", rollen=ALLE)
        P.freigeben(a, 1, nutzer="anna", rollen=ALLE, vier_augen=False)
        self.assertFalse(a["stufen"]["1"]["freigabe"]["vier_augen"])

    def test_aenderung_nach_freigabe_setzt_zurueck(self):
        a = _akte_stufe1_fertig()
        P.einreichen(a, 1, nutzer="anna", rollen=ALLE)
        P.freigeben(a, 1, nutzer="bernd", rollen=ALLE)
        P.antwort_setzen(a, "STA-06", W.wert(1999, herkunft="dokument"), nutzer="anna")
        self.assertEqual(a["stufen"]["1"]["status"], "in_bearbeitung")
        self.assertIsNone(a["stufen"]["1"]["freigabe"])
        # gleiche Antwort noch einmal: keine Aenderung, kein Audit-Eintrag
        n = len(a["audit"])
        self.assertFalse(P.antwort_setzen(a, "STA-06", W.wert(1999, herkunft="dokument"), nutzer="anna"))
        self.assertEqual(len(a["audit"]), n)

    def test_reihenfolge_und_spaetere_stufen(self):
        a = _akte_stufe1_fertig()
        self.assertEqual(P.UMGESETZT_BIS, max(P.STUFEN_ROLLEN))    # Etappe 6: alle Stufen umgesetzt
        ok, hind = P.freigabe_moeglich(a, 3)                        # Reihenfolge: Stufe 2 fehlt
        self.assertFalse(ok)
        a["stufen"]["3"]["status"] = "zur_freigabe"
        with self.assertRaises(P.ProzessFehler):            # Stufe 2 noch nicht freigegeben
            P.freigeben(a, 3, nutzer="x", rollen=ALLE)

    def test_zurueckweisen_braucht_begruendung(self):
        a = _akte_stufe1_fertig()
        P.einreichen(a, 1, nutzer="anna", rollen=ALLE)
        with self.assertRaises(P.ProzessFehler):
            P.zurueckweisen(a, 1, nutzer="bernd", rollen=ALLE, begruendung=" ")
        P.zurueckweisen(a, 1, nutzer="bernd", rollen=ALLE, begruendung="Rechtsform belegen")
        self.assertEqual(a["stufen"]["1"]["status"], "in_bearbeitung")

    def test_stufe3_kriterien(self):
        a = DEMO.demo_akte()
        hind = P.offene_kriterien(a, 3)
        self.assertTrue(any("NDA-02" in h for h in hind))
        P.antwort_setzen(a, "NDA-02", W.wert("2026-11-30", herkunft="dokument"), nutzer="x")
        P.antwort_setzen(a, "NDA-05", W.wert(True, herkunft="einschaetzung_pruefer"), nutzer="x")
        self.assertEqual(P.offene_kriterien(a, 3), [])
        P.dokument_setzen(a, "D-F03", status="Angefordert", frist="", nutzer="x")
        self.assertTrue(any("ohne Frist" in h for h in P.offene_kriterien(a, 3)))

    def test_rollen(self):
        p = A.verbundprofil_standard()
        self.assertEqual(P.rollen_von(p, "wer"), ALLE)            # Einzelbetrieb
        p["rollen"] = {"anna": ["bm", "unsinn"]}
        self.assertEqual(P.rollen_von(p, "anna"), {"bm"})
        self.assertEqual(P.rollen_von(p, "bernd"), set())


class Unterlagen(unittest.TestCase):
    def test_relevanz_nach_rechtsform_und_cluster(self):
        a = A.neue_akte("X", "G35")                                # Baeckerei -> LM
        ids = {d["id"] for d in D.liste(a)}
        self.assertIn("D-R16", ids)                                # Lebensmittelkontrollen
        self.assertNotIn("D-R15", ids)                             # Installateurverzeichnis nur TGA
        P.antwort_setzen(a, "STA-04", W.wert("Einzelunternehmen", herkunft="dokument"), nutzer="x")
        ids = {d["id"] for d in D.liste(a)}
        self.assertNotIn("D-R01", ids)                             # Gesellschaftsvertrag
        self.assertNotIn("D-R02", ids)                             # Gesellschafterliste
        P.kopf_setzen(a, "bilanzierung", "euer", nutzer="x")
        ids = {d["id"] for d in D.liste(a)}
        self.assertNotIn("D-F06", ids)
        self.assertIn("D-F07", ids)

    def test_anfordern_und_ueberfaellig(self):
        a = A.neue_akte("X", "G02")
        n = D.anfordern(a, ["D-F01", "D-F02"], "2000-01-01", nutzer="x")
        self.assertEqual(n, 2)
        self.assertEqual(D.anfordern(a, ["D-F01"], "2000-01-01", nutzer="x"), 0)   # nicht doppelt
        z = D.zusammenfassung(a)
        self.assertEqual(z["ueberfaellig"], 2)
        P.dokument_setzen(a, "D-F01", status="Geprüft", nutzer="x")
        self.assertEqual(D.zusammenfassung(a)["erledigt"], 1)
        with self.assertRaises(P.ProzessFehler):
            P.dokument_setzen(a, "D-F01", status="erfunden", nutzer="x")

    def test_dateien_grenzen(self):
        a = A.neue_akte("X", "G02")
        h = P.datei_anhaengen(a, "D-F01", "abschluss.pdf", b"%PDF-1.4 test", nutzer="x")
        self.assertEqual(P.datei_inhalt(a, h), b"%PDF-1.4 test")
        with self.assertRaises(P.ProzessFehler):
            P.datei_anhaengen(a, "D-F01", "virus.exe", b"x", nutzer="x")
        with self.assertRaises(P.ProzessFehler):
            P.datei_anhaengen(a, "D-F01", "gross.pdf", b"x" * 20, nutzer="x", max_mb=0.00001)
        self.assertTrue(P.datei_entfernen(a, "D-F01", h, nutzer="x"))
        self.assertNotIn(h, a["dateien"])


class Vorqualifizierung(unittest.TestCase):
    def test_noten_wie_katalog(self):
        self.assertEqual([V.note_ert01(x) for x in (-1, 0, 1.9, 2, 5.9, 8.99, 9, None)], [0, 0, 1, 2, 3, 4, 5, None])
        self.assertEqual([V.note_liq01(x) for x in (6, 5, 4.5, 3.5, 2.5, 1.5, 1, 0)], [0, 1, 1, 2, 3, 4, 5, 5])
        self.assertEqual([V.note_liq02(x) for x in (-1, 5, 15, 25, 35, 40)], [0, 1, 2, 3, 4, 5])
        self.assertEqual([V.note_str02(km, 100) for km in (25, 50, 75, 100, 150, 151)], [5, 4, 3, 2, 1, 0])
        kat = K.kriterium_nach_id()
        self.assertIn("<9→4", kat["ERT-01"]["ableitung"])
        self.assertIn(">5→0", kat["LIQ-01"]["ableitung"])
        self.assertIn("<40→4", kat["LIQ-02"]["ableitung"])
        self.assertIn("≤150→1", kat["STR-02"]["ableitung"])

    def test_demo_ohne_ko(self):
        a = DEMO.demo_akte()
        p = A.verbundprofil_standard()
        p["zielprofil"]["gewerke_kern"] = ["G02"]
        e = V.berechnen(a, p)
        self.assertFalse(e["ko"])
        self.assertEqual(e["noten"], {"STR-01": 5, "STR-02": 5, "ERT-01": 4, "LIQ-01": 5, "LIQ-02": 4})
        self.assertEqual(e["abdeckung"], 100.0)
        # (15*3*4 + 10*2*5 + 10*2*4 + 5*1*5 + 5*1*5)/5*100 / (15*3 + 10*2 + 10*2 + 5 + 5)
        self.assertAlmostEqual(e["score"], round((180 + 100 + 80 + 25 + 25) / 5 * 100 / 95, 1))
        V.uebernehmen(a, e, nutzer="x")
        self.assertIs(a["antworten"]["VQ-01"]["wert"], True)
        self.assertEqual(a["antworten"]["VQ-03"]["herkunft"], "berechnet")

    def test_ko_und_unbekannt(self):
        a = A.neue_akte("X", "G23")
        p = A.verbundprofil_standard()
        p["zielprofil"]["gewerke_ausgeschlossen"] = ["G23"]
        e = V.berechnen(a, p)
        self.assertTrue(e["ko"])
        self.assertEqual(e["noten"]["STR-01"], 0)
        self.assertIsNone(e["noten"]["ERT-01"])                     # unbekannt bleibt unbekannt
        self.assertEqual(e["score"], 0.0)
        self.assertLess(e["abdeckung"], 100)
        V.uebernehmen(a, e, nutzer="x")
        self.assertIs(a["antworten"]["VQ-01"]["wert"], False)
        self.assertEqual(a["antworten"]["VQ-03"]["status"], "unbekannt")   # unklar -> unbekannt, nie ja/nein
        self.assertTrue(any("Ausschluss" in h for h in P.offene_kriterien(a, 2)))
        P.stufe_feld_setzen(a, 2, "ausnahme_ko", "Strategische Ausnahme laut GF", nutzer="x")
        self.assertEqual(P.offene_kriterien(a, 2), [])

    def test_ausschlusskriterium_angekreuzt(self):
        a = DEMO.demo_akte()
        p = A.verbundprofil_standard()
        P.antwort_setzen(a, "VQ-07", W.wert([V.KEINES], herkunft="einschaetzung_pruefer"), nutzer="x")
        self.assertFalse(any(x["pruefung"] == "Ausschlusskriterium" for x in V.berechnen(a, p)["pruefungen"]))
        P.antwort_setzen(a, "VQ-07", W.wert(["Laufendes Insolvenzverfahren"], herkunft="einschaetzung_pruefer"),
                         nutzer="x")
        self.assertTrue(V.berechnen(a, p)["ko"])

    def test_umsatzklasse_ohne_zahlen(self):
        a = A.neue_akte("X", "G02")
        P.antwort_setzen(a, "STA-15", W.wert("<0,5 Mio."), nutzer="x")
        e = V.berechnen(a, A.verbundprofil_standard())
        self.assertEqual({x["pruefung"]: x["status"] for x in e["pruefungen"]}["Umsatz"], "verletzt")


class Demo(unittest.TestCase):
    def test_demo_gekennzeichnet_und_schluessig(self):
        a = DEMO.demo_akte()
        self.assertTrue(a["demo"])
        self.assertIn("DEMO", a["kopf"]["name"])
        self.assertEqual(P.offene_pflichtfragen(a, 1), [])
        self.assertEqual(AU.pruefen(a["audit"]), (True, None))


if __name__ == "__main__":
    unittest.main()
