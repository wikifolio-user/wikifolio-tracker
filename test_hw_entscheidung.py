"""Entscheidung Stufe 7/8 (Etappe 5b): Vorschlag 6.8 Zeile fuer Zeile, Vier-Augen, Sperre, Stufenkriterien.
Braucht nur pandas (CI-Schritt 1)."""
import unittest

from handwerk import akte as A
from handwerk import demo as D
from handwerk import entscheidung as EN
from handwerk import prozess as P
from handwerk import redflags as RF


def _e(score, *, nicht=(), k1=(), k2=(), pre01=None, bereiche=None):
    bs = {b: {"punkte": p, "bewertbar": p is not None} for b, p in (bereiche or {}).items()}
    return {"score": score, "bereiche": bs, "nicht_abschliessend": list(nicht),
            "redflags": {"k1_bestaetigt": list(k1), "k1_verdacht": [], "k2_offen": list(k2)},
            "kriterien": {"PRE-01": {"note": pre01}}}


def _v(e, a=None, profil=None, kb=None):
    return EN.vorschlag(a or A.neue_akte("T", "G02", nutzer="t"), profil, kb, e)["status"]


class Vorschlag(unittest.TestCase):
    def test_tabelle_6_8(self):
        self.assertEqual(_v(_e(90, k1=["RF-001"])), "Aufnahme abgelehnt")
        self.assertEqual(_v(_e(90, nicht=["Datenqualität 40 < 60"])), "Weitere Prüfung erforderlich")
        self.assertEqual(_v(_e(None)), "Weitere Prüfung erforderlich")
        self.assertEqual(_v(_e(65, pre01=1)), "Kaufpreis nachverhandeln")
        self.assertEqual(_v(_e(55, bereiche={"STR": 80, "PRE": 40, "LIQ": 70})), "Strategische Kooperation prüfen")
        self.assertEqual(_v(_e(75)), "Aufnahme empfohlen")
        self.assertEqual(_v(_e(75, k2=["RF-002"])), "Aufnahme unter Auflagen empfohlen")
        self.assertEqual(_v(_e(62)), "Aufnahme unter Auflagen empfohlen")
        self.assertEqual(_v(_e(45)), "Aufnahme zurückstellen")
        self.assertEqual(_v(_e(30)), "Aufnahme abgelehnt")

    def test_sanierung_r01_r20(self):
        a = A.neue_akte("T", "G02", nutzer="t")
        RF.anlegen(a, regel="R-20", titel="x", klasse=2, status="bestaetigt", massnahme="m", begruendung="b",
                   nutzer="t")
        self.assertEqual(_v(_e(80, k2=["RF-001"]), a), "Sanierung vor Aufnahme erforderlich")

    def test_budgetregel_nur_mit_betrag(self):
        prof = {"zielprofil": {"invest_max": 1_000_000}}
        v = EN.vorschlag(A.neue_akte("T", "G02", nutzer="t"), prof, None, _e(65))
        self.assertEqual(v["status"], "Aufnahme unter Auflagen empfohlen")
        self.assertIn("Score ≥ 60, Kapitalbedarf > Budget", v["nicht_pruefbar"])
        self.assertEqual(_v(_e(65), profil=prof, kb=1_200_000), "Alternative Beteiligungsstruktur prüfen")
        self.assertEqual(_v(_e(65), profil=prof, kb=800_000), "Aufnahme unter Auflagen empfohlen")


class Setzen(unittest.TestCase):
    def setUp(self):
        self.a = A.neue_akte("T", "G02", nutzer="t")

    def test_rollen_begruendung_vier_augen(self):
        with self.assertRaises(EN.EntscheidungFehler):
            EN.setzen(self.a, "Aufnahme empfohlen", "gut", nutzer="x", rollen={"bm"})
        with self.assertRaises(EN.EntscheidungFehler):
            EN.setzen(self.a, "Aufnahme empfohlen", " ", nutzer="x", rollen={"gf"})
        with self.assertRaises(EN.EntscheidungFehler):
            EN.setzen(self.a, "Aufnahme unter Auflagen empfohlen", "gut", nutzer="x", rollen={"gf"})
        EN.setzen(self.a, "Aufnahme empfohlen", "Score 75, keine Klasse 2", vorschlag_status="Aufnahme empfohlen",
                  nutzer="anna", rollen={"gf"})
        self.assertFalse(EN.daten(self.a)["endgueltig"])
        self.assertTrue(any("nicht endgültig" in x for x in P.offene_kriterien(self.a, 7)))
        with self.assertRaises(EN.EntscheidungFehler):                  # dieselbe Person
            EN.bestaetigen(self.a, "ok", nutzer="anna", rollen={"gf"})
        with self.assertRaises(EN.EntscheidungFehler):                  # falsche Rolle
            EN.bestaetigen(self.a, "ok", nutzer="ben", rollen={"pruefer"})
        EN.bestaetigen(self.a, "einverstanden", nutzer="ben", rollen={"bm"})
        self.assertTrue(EN.daten(self.a)["endgueltig"])
        self.assertEqual(P.offene_kriterien(self.a, 7), [])
        self.assertEqual([x["objekt"] for x in self.a["audit"] if x["objekt"] == "entscheidung"],
                         ["entscheidung", "entscheidung"])
        EN.setzen(self.a, "Aufnahme zurückstellen", "neue Lage", nutzer="anna", rollen={"gf"})
        self.assertFalse(EN.daten(self.a)["endgueltig"])               # neu setzen = neu bestaetigen

    def test_einzelbetrieb_ohne_vier_augen(self):
        EN.setzen(self.a, "Aufnahme abgelehnt", "zu klein", nutzer="anna", rollen={"gf"})
        EN.bestaetigen(self.a, "ok", nutzer="anna", rollen={"gf"}, vier_augen=False)
        self.assertFalse(EN.daten(self.a)["bestaetigung"]["vier_augen"])

    def test_sperre_in_demo(self):
        a = D.demo_akte()
        EN.setzen(a, "Aufnahme empfohlen", "Test", nutzer="anna", rollen={"gf"})
        self.assertTrue(EN.sperre(a))
        with self.assertRaises(EN.EntscheidungFehler) as cm:
            EN.bestaetigen(a, "ok", nutzer="ben", rollen={"gf"})
        self.assertIn("Sperre", str(cm.exception))
        EN.setzen(a, "Aufnahme zurückstellen", "erst klären", nutzer="anna", rollen={"gf"})
        self.assertEqual(EN.sperre(a), [])                                # Sperre gilt nur fuer Empfehlungen
        EN.bestaetigen(a, "ok", nutzer="ben", rollen={"gf"})

    def test_stufe_8(self):
        offen = P.offene_kriterien(self.a, 8)
        self.assertTrue(any("endgültige Aufnahmeempfehlung" in x for x in offen))
        self.assertTrue(any("Vertragsfreigabe" in x for x in offen))
        with self.assertRaises(EN.EntscheidungFehler):
            EN.vertraege_vermerken(self.a, "Kaufvertrag", "", nutzer="t")
        EN.setzen(self.a, "Aufnahme empfohlen", "gut", nutzer="anna", rollen={"gf"})
        EN.bestaetigen(self.a, "ok", nutzer="ben", rollen={"gf"})
        EN.vertraege_vermerken(self.a, "Kaufvertrag durch Kanzlei geprüft", "2027-01-15", nutzer="t")
        self.assertEqual(P.offene_kriterien(self.a, 8), [])
        self.assertGreaterEqual(P.UMGESETZT_BIS, 8)
        EN.setzen(self.a, "Aufnahme empfohlen", "erneut", nutzer="anna", rollen={"gf"})
        self.assertIn("umsetzung", EN.daten(self.a))                     # Vermerk bleibt erhalten

    def test_migration(self):
        a = A.neue_akte("T", "G02", nutzer="t")
        del a["entscheidung"]
        self.assertEqual(A.migrieren(a)["entscheidung"], {})


if __name__ == "__main__":
    unittest.main()
