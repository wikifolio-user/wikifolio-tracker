"""Datenschutz der Handwerksbewertung (T-DSG-01): keine Netzwerk- oder KI-Aufrufe im Quelltext, keine
Fehlermeldung nach aussen. Die Daten gehoeren zu Firmen, die gekauft werden sollen."""
import os
import re
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
DATEIEN = [os.path.join("handwerk", f) for f in sorted(os.listdir(os.path.join(HIER, "handwerk"))) if f.endswith(".py")]
DATEIEN += ["handwerk_ui.py", "handwerk_finanzen_ui.py", "handwerk_pruefung_ui.py", "handwerk_organisation_ui.py",
            "handwerk_bewertung_ui.py", "handwerk_scoring_ui.py", "handwerk_personal_ui.py", "handwerk_recht_ui.py",
            "handwerk_strategie_ui.py", "handwerk_prozesse_ui.py", "handwerk_risiko_ui.py", "handwerk_beteiligung_ui.py", "handwerk_entscheidung_ui.py", "handwerk_integration_ui.py",
            "handwerk_verbund_ui.py", "handwerk_monitoring_ui.py",
            "bilanz_import.py", "bilanz.py"]          # Importer, den handwerk.finanzen fuer Jahresabschluesse nutzt
VERBOTEN = [r"\bimport requests\b", r"\burllib\b", r"\bhttpx\b", r"https?://", r"\bsocket\b", r"\baiohttp\b",
            r"anthropic|openai|mistral|gemini|groq", r"notify_app_error", r"github_store|gh_write", r"\bki_anbieter\b"]


class Datenschutz(unittest.TestCase):
    def test_keine_netz_oder_ki_aufrufe(self):
        self.assertGreaterEqual(len(DATEIEN), 9)
        for d in DATEIEN:
            with open(os.path.join(HIER, d), encoding="utf-8") as f:
                text = f.read()
            for muster in VERBOTEN:
                self.assertIsNone(re.search(muster, text, re.I), f"{d}: {muster}")

    def test_app_meldet_fehler_der_ansicht_nicht(self):
        with open(os.path.join(HIER, "app.py"), encoding="utf-8") as f:
            app = f.read()
        block = app[app.index("if gewaehlte_ansicht == ANSICHT_HW:"):]
        block = block[:block.index("lade_fertig()")]
        self.assertIn("handwerk_ui.seite()", block)
        self.assertNotIn("notify_app_error", block)


if __name__ == "__main__":
    unittest.main()
