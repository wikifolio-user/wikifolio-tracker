"""Handwerksbewertung: verschluesselte Akte, Bewertungsteil, Verbundprofil und Inhaber-Export/-Import.
Braucht cryptography/openpyxl (requirements.txt) - laeuft daher im CI-Schritt der Oberflaeche (test_ui_rauch)."""
import io
import json
import unittest

from handwerk import akte as A
from handwerk import demo as DEMO
from handwerk import prozess as P
from handwerk import werte as W

try:
    import cryptography  # noqa: F401
    KRYPTO = True
except ImportError:
    KRYPTO = False
try:
    import openpyxl
    import pypdf
    EXCEL = True
except ImportError:
    EXCEL = False

PW = "Testpasswort-2026!"


class Passwort(unittest.TestCase):
    def test_regeln(self):
        self.assertTrue(A.passwort_pruefen("kurz"))
        self.assertTrue(A.passwort_pruefen("nurkleinbuchstaben"))
        self.assertEqual(A.passwort_pruefen(PW), [])
        self.assertEqual(A.passwort_pruefen("ein sehr langer satz ohne alles"), [])


@unittest.skipUnless(KRYPTO, "cryptography nicht installiert - laeuft im CI-Schritt der Oberflaeche")
class Akte(unittest.TestCase):
    def test_rundlauf(self):                                  # T-AKT-01
        a = DEMO.demo_akte()
        blob, v = A.akte_speichern(a, PW, nutzer="anna")
        self.assertTrue(blob.startswith(A.MAGIC_AKTE))
        self.assertNotIn(b"Muster", blob)                    # kein Klartext in der Datei
        b = A.akte_laden(blob, PW)
        self.assertEqual(b["antworten"], json.loads(json.dumps(a["antworten"])))
        self.assertEqual(b["version"], v)
        self.assertEqual(A.audit_ok(b), (True, None))

    def test_falsches_passwort_und_manipulation(self):       # T-AKT-02/03
        blob, _ = A.akte_speichern(DEMO.demo_akte(), PW)
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(blob, PW + "x")
        kaputt = bytearray(blob)
        kaputt[60] ^= 1
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(bytes(kaputt), PW)
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(b"HWVERB01" + blob[8:], PW)          # falscher Dateityp
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(b"zu kurz", PW)

    def test_schwaches_passwort_abgelehnt(self):
        with self.assertRaises(A.AkteFehler):
            A.akte_speichern(DEMO.demo_akte(), "kurz")

    def test_salt_je_speichern_neu(self):
        a = DEMO.demo_akte()
        self.assertNotEqual(A.akte_speichern(a, PW)[0][8:36], A.akte_speichern(a, PW)[0][8:36])

    def test_bewertungsteil_getrennt(self):                  # T-AKT-04
        a = DEMO.demo_akte()
        teil = A.bewertung_leer()
        teil["kaufpreis_obergrenze_vorlaeufig"] = 1_234_567.0
        teil["verhandlungsnotizen"] = "GEHEIM-OBERGRENZE"
        a["bewertung_blob"] = A.bewertung_verschluesseln(teil, "Zweites-Passwort-99")
        blob, _ = A.akte_speichern(a, PW)
        b = A.akte_laden(blob, PW)                            # Pruefteil ohne zweites Passwort lesbar
        self.assertNotIn("GEHEIM", json.dumps(b))
        with self.assertRaises(A.AkteFehler):
            A.bewertung_entschluesseln(b["bewertung_blob"], PW)
        t = A.bewertung_entschluesseln(b["bewertung_blob"], "Zweites-Passwort-99")
        self.assertEqual(t["verhandlungsnotizen"], "GEHEIM-OBERGRENZE")

    def test_verbundprofil(self):
        p = A.verbundprofil_standard()
        p["zielprofil"]["gewerke_kern"] = ["G01"]
        p["rollen"] = {"anna": ["gf"]}
        q = A.verbund_laden(A.verbund_speichern(p, PW), PW)
        self.assertEqual(q["zielprofil"]["gewerke_kern"], ["G01"])
        self.assertFalse(q["standard"])
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(A.verbund_speichern(p, PW), PW)        # Profil ist keine Akte

    def test_unbekannte_schemaversion(self):
        a = DEMO.demo_akte()
        a["schema_version"] = 999
        blob = A.verschluesseln(a, PW, A.MAGIC_AKTE)
        with self.assertRaises(A.AkteFehler):
            A.akte_laden(blob, PW)


GEHEIM = "INTERN-XYZ-4711"


def _akte_mit_internem():
    a = DEMO.demo_akte()
    a["bewertung_blob"] = "QkFTRTY0LUlOVEVSTi1YWVo="           # darf nicht in den Export
    P.antwort_setzen(a, "VQ-04", W.wert(2, herkunft="einschaetzung_pruefer", beleg=GEHEIM), nutzer="x")
    P.antwort_setzen(a, "STA-20", W.wert("Nachfolge " + GEHEIM, herkunft="einschaetzung_pruefer"), nutzer="x")
    P.rueckfrage_anlegen(a, "Interne Frage " + GEHEIM, an="intern", nutzer="x")
    a["vorqualifizierung"] = {"score": 12.3, "ko": True, "hinweis": GEHEIM}
    return a


@unittest.skipUnless(EXCEL, "openpyxl/pypdf nicht installiert - laeuft im CI-Schritt der Oberflaeche")
class InhaberExport(unittest.TestCase):
    def _texte_excel(self, xl):
        wb = openpyxl.load_workbook(io.BytesIO(xl))
        return " ".join(str(c) for ws in wb for row in ws.iter_rows(values_only=True) for c in row if c is not None)

    def test_positivliste(self):                               # T-EXP-01
        from handwerk import export_inhaber as X
        a = _akte_mit_internem()
        xl = X.excel(a, {1, 2, 3, 4, 5}, nur_offene=False)
        t = self._texte_excel(xl)
        self.assertNotIn(GEHEIM, t)
        self.assertNotIn("12.3", t)
        self.assertNotIn("VQ-04", t)                             # Pruefereinschaetzung, keine Inhaberfrage
        self.assertIn("STA-01", t)
        self.assertIn("Wartungsverträge", t)                     # Rueckfrage an Inhaber
        self.assertIn("DEMO-DATEN", t)
        pdf = X.pdf(a, {1, 2, 3, 4, 5}, nur_offene=False)
        text = " ".join(s.extract_text() for s in pypdf.PdfReader(io.BytesIO(pdf)).pages)
        self.assertNotIn(GEHEIM, text)
        self.assertIn("Fragebogen", text)

    def test_rundlauf_import_mit_konflikt(self):
        from handwerk import export_inhaber as X
        a = DEMO.demo_akte()
        xl = X.excel(a, {1, 4}, nur_offene=False)
        wb = openpyxl.load_workbook(io.BytesIO(xl))
        ws = wb[X.BLATT]
        antworten = {"STA-14": "31", "STA-06": "1994", "INH-01": "55", "STA-23": "unbekannt",
                     "STA-04": "Genossenschaft", "INH-14": "ja"}
        for row in ws.iter_rows(min_row=4):
            if row[0].value in antworten:
                row[4].value = antworten[row[0].value]
        ws.append(["XX-99", "", "", "", "Wert", "", ""])
        buf = io.BytesIO()
        wb.save(buf)
        vs = {v["id"]: v for v in X.importieren(a, buf.getvalue())}
        self.assertTrue(vs["STA-14"]["konflikt"])               # 28 -> 31: nicht still ueberschreiben
        self.assertTrue(vs["STA-06"]["gleich"])
        self.assertEqual(vs["INH-01"]["wert_objekt"]["wert"], 55.0)
        self.assertEqual(vs["INH-01"]["wert_objekt"]["herkunft"], "aussage_inhaber")
        self.assertIs(vs["INH-14"]["wert_objekt"]["wert"], True)
        self.assertEqual(vs["STA-04"]["fehler"], "keine der Optionen")
        self.assertIsNotNone(vs["XX-99"]["fehler"])
        n = X.uebernehmen(a, list(vs.values()), {"INH-01", "INH-14", "STA-04", "XX-99"}, nutzer="x")
        self.assertEqual(n, 2)
        self.assertEqual(a["antworten"]["STA-04"]["wert"], "GmbH")      # fehlerhafte Zeile nicht uebernommen
        self.assertEqual(a["antworten"]["STA-14"]["wert"], 28)          # Konflikt nicht ausgewaehlt

    def test_falsche_datei(self):
        from handwerk import export_inhaber as X
        wb = openpyxl.Workbook()
        buf = io.BytesIO()
        wb.save(buf)
        with self.assertRaises(ValueError):
            X.importieren(DEMO.demo_akte(), buf.getvalue())
        with self.assertRaises(ValueError):
            X.importieren(DEMO.demo_akte(), b"keine excel datei")


if __name__ == "__main__":
    unittest.main()
