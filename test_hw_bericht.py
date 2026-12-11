"""Etappe 5d: Abschlussbericht (40 Kapitel, PDF/Excel/Folien), Vergleich/Rangliste und Holding-Dashboard."""
import datetime
import importlib.util
import io
import unittest

from handwerk import bericht as B
from handwerk import demo as D
from handwerk import verbund as V

MIT_EXPORT = all(importlib.util.find_spec(m) for m in ("openpyxl", "reportlab"))


def _alle_texte(kap):
    for k in kap:
        for b in k["bloecke"]:
            if b[0] == "text":
                yield b[1]
            else:
                yield " ".join(b[1])
                for z in b[2]:
                    yield " ".join(str(x) for x in z)


class Bericht(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = D.demo_akte()

    def test_vierzig_kapitel_ohne_leere(self):
        kap = B.inhalt(self.a)
        self.assertEqual(len(kap), 40)
        self.assertEqual([k["nr"] for k in kap], list(range(1, 41)))
        for k in kap:
            self.assertTrue(k["bloecke"], k["titel"])

    def test_ohne_bewertungsteil_keine_betraege(self):
        kap = {k["nr"]: k for k in B.inhalt(self.a)}
        for nr in (35, 36, 37, 38):
            self.assertEqual(len(kap[nr]["bloecke"]), 1)
            self.assertIn("nicht entsperrt", kap[nr]["bloecke"][0][1])
        self.assertTrue(any("DEMO" in t for t in _alle_texte([kap[1]])))

    def test_mit_bewertungsteil(self):
        from test_hw_bewertung import _teil
        kap = {k["nr"]: k for k in B.inhalt(self.a, None, _teil())}
        self.assertEqual(kap[35]["bloecke"][0][0], "tabelle")
        self.assertIn("Kapitalbedarf", kap[36]["bloecke"][0][1])

    def test_fehlendes_ausdruecklich(self):
        from handwerk import akte as A
        leer = A.neue_akte("Leer GmbH", "G02", nutzer="t")
        kap = {k["nr"]: k for k in B.inhalt(leer)}
        self.assertIn("kein Geschäftsjahr", kap[13]["bloecke"][0][1])
        self.assertIn("noch nichts erfasst", kap[22]["bloecke"][0][1])
        self.assertIn("kein Entscheidungsstatus", " ".join(_alle_texte([kap[3]])))

    @unittest.skipUnless(MIT_EXPORT, "reportlab/openpyxl fehlen")
    def test_dateien(self):
        self.assertTrue(B.pdf(self.a).startswith(b"%PDF"))
        self.assertTrue(B.folien_pdf(self.a).startswith(b"%PDF"))
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(B.excel(self.a)))
        self.assertEqual(len(wb.sheetnames), 40)
        self.assertIn("Vertraulich", wb.worksheets[0].oddFooter.center.text)


class Verbund(unittest.TestCase):
    def _s(self, name, score, stichtag="2026-06-30", **x):
        s = {"name": name, "demo": False, "stichtag": stichtag, "score": score, "nicht_abschliessend": False,
             "aufgenommen": False, "stufe": 3, "entscheidung": "", "umsatz": None, "ebit": None,
             "kapitalbedarf": None, "synergien_geplant": 0, "synergien_realisiert": 0, "integration_pt": None}
        s.update(x)
        return s

    def test_momentaufnahme_ohne_details(self):
        s = V.momentaufnahme(D.demo_akte())
        for k in ("antworten", "audit", "dokumente"):
            self.assertNotIn(k, s)
        self.assertIsNone(s["kapitalbedarf"])
        self.assertTrue(s["demo"])

    def test_rangliste_und_vergleichbarkeit(self):
        heute = datetime.date(2026, 12, 1)
        r = V.rangliste([self._s("B", 60), self._s("A", 80, stichtag="2024-01-01"), self._s("C", None)],
                        heute=heute)
        self.assertEqual([x["name"] for x in r], ["A", "B", "C"])
        self.assertEqual([x["rang"] for x in r], [1, 2, None])
        self.assertFalse(r[0]["vergleichbar"])
        self.assertIn("Monate alt", r[0]["hinweise"][0])
        self.assertTrue(r[1]["vergleichbar"])
        prof = {"zielprofil": {"gueltigkeit_monate": 48}}
        self.assertEqual(V.veraltet(self._s("A", 1, stichtag="2024-01-01"), prof, heute), "")
        self.assertEqual(V.veraltet(self._s("A", 1, stichtag=""), None, heute), "kein Bewertungsstichtag")

    def test_dashboard(self):
        prof = {"zielprofil": {"invest_max": 1_000_000, "integration_frei_pt": 100}}
        xs = [self._s("A", 70, aufgenommen=True, umsatz=2e6, ebit=None),
              self._s("B", 60, kapitalbedarf=400_000, integration_pt=30, entscheidung="Aufnahme empfohlen"),
              self._s("C", 50, stufe=5)]
        d = V.dashboard(xs, prof)
        self.assertEqual(d["pipeline"]["anzahl"], 2)
        self.assertEqual(d["pipeline"]["je_stufe"], {3: 1, 5: 1})
        self.assertEqual(d["pipeline"]["empfohlen"], 1)
        self.assertEqual(d["verbund"]["umsatz"]["summe"], 2e6)
        self.assertEqual(d["verbund"]["ebit"]["fehlt"], 1)
        self.assertIn("Innenumsätze", d["verbund"]["hinweis"])
        self.assertEqual(d["kapital"]["spielraum"], 600_000)
        self.assertEqual(d["kapital"]["bedarf_pipeline"]["fehlt"], 1)
        self.assertEqual(d["integration"]["rest_pt"], 70)


if __name__ == "__main__":
    unittest.main()
