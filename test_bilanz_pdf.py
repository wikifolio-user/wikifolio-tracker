"""Tests Board-PDF der Firmenbewertung: entsteht lokal mit reportlab, auch bei wenigen oder schwierigen Daten."""
import importlib.util
import io
import unittest

import bilanz_pdf as BP
import firmenwert as F
from test_bilanz_bot import kontext

PYPDF = importlib.util.find_spec("pypdf") is not None


def _pdf(k, **kw):
    return BP.bericht("Test GmbH", "Handel", k["jahre"], k["wj"], k["kennz"], k["kom"], k["bew"], k["hinweise"],
                      k["tr"], **kw)


class BoardPdf(unittest.TestCase):
    def test_vollstaendig(self):
        k = kontext(kaufpreis=520_000)
        pdf = _pdf(k, quali={"kunden": "gut", "inhaber": "kritisch"}, annahmen={"bereinigung": 20_000})
        self.assertTrue(pdf.startswith(b"%PDF"))
        if PYPDF:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(pdf))
            self.assertGreaterEqual(len(r.pages), 8)
            text = " ".join(p.extract_text() for p in r.pages)
            for teil in ("Test GmbH", "VERTRAULICH", "Executive Summary", "Gesamtbild", "Wertkorridor",
                         "Kaufpreis", "Checkliste", "Ampel-Grenzen", "Seite 2 von"):
                self.assertIn(teil.upper() if teil == "Executive Summary" else teil, text)
            self.assertEqual(r.metadata.subject, "Vertraulich")

    def test_ein_jahr_ohne_wert(self):
        k = kontext()
        j = k["jahre"][-1]
        wj = {j: dict(k["wj"][j], ebit=-50_000.0, jahresueberschuss=-60_000.0)}
        kennz = {n: {j: d[j]} for n, d in k["kennz"].items() if j in d}
        bew = F.bewerten([j], wj)
        pdf = BP.bericht("", "", [j], wj, kennz, F.kommentar([j], wj, kennz, {}, bew), bew, [], {})
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_dateiname(self):
        self.assertTrue(BP.dateiname("Müller & Söhne GmbH", 2024).startswith("Board-Bericht_M"))
        self.assertTrue(BP.dateiname("", 2024).startswith("Board-Bericht_Firma_2024_"))
        self.assertNotIn("/", BP.dateiname("a/b", 2024))

    def test_sonderzeichen(self):
        self.assertEqual(BP._roh("−5 % → ≥ 3 🟢"), "-5 % -> >= 3 ")


if __name__ == "__main__":
    unittest.main()
