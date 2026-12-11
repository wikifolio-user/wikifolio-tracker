"""Etappe 6: Monitoring (Stufe 10) - Monatswerte, Plan-Ist, Fruehwarnregeln M-01..M-06, Nachpruefung (Vier Augen)."""
import datetime
import unittest

from handwerk import akte as A
from handwerk import monitoring as MO
from handwerk import prozess as P

GF = {"gf"}


def _akte():
    return A.neue_akte("Mon GmbH", "G02", nutzer="t")


def _monat(a, m, **ist):
    plan = ist.pop("plan", {})
    MO.monat_setzen(a, m, ist, plan, nutzer="t", rolle="finanz")


def _regeln(a):
    return {(w["regel"], w["monat"], w["stufe"]) for w in MO.warnungen(a)}


class Erfassung(unittest.TestCase):
    def test_validierung_und_audit(self):
        a = _akte()
        with self.assertRaises(MO.MonitoringFehler):
            MO.monat_setzen(a, "2026-13", {"umsatz": 1}, nutzer="t")
        with self.assertRaises(MO.MonitoringFehler):
            MO.monat_setzen(a, "2026-01", {"xyz": 1}, nutzer="t")
        with self.assertRaises(MO.MonitoringFehler):
            MO.monat_setzen(a, "2026-01", {"umsatz": -5}, nutzer="t")
        with self.assertRaises(MO.MonitoringFehler):
            MO.monat_setzen(a, "2026-01", {"krankenquote": 120}, nutzer="t")
        n = len(a["audit"])
        self.assertFalse(MO.monat_setzen(a, "2026-01", {"umsatz": None}, {"umsatz": float("nan")}, nutzer="t"))
        self.assertEqual(len(a["audit"]), n)
        self.assertTrue(MO.monat_setzen(a, "2026-01", {"umsatz": "100,5", "ebit": -3}, nutzer="t"))
        self.assertEqual(MO.daten(a)["monate"]["2026-01"]["ist"], {"umsatz": 100.5, "ebit": -3.0})
        self.assertFalse(MO.monat_setzen(a, "2026-01", {"umsatz": 100.5, "ebit": -3}, nutzer="t"))
        self.assertEqual(a["stufen"]["10"]["status"], "in_bearbeitung")
        self.assertTrue(MO.monat_setzen(a, "2026-01", {}, {}, nutzer="t"))      # leeren
        self.assertEqual(MO.monate(a), [])
        self.assertEqual(a["audit"][-1]["aktion"], "geleert")

    def test_plan_ist_und_vorjahr(self):
        a = _akte()
        _monat(a, "2025-03", umsatz=80)
        _monat(a, "2026-03", umsatz=90, plan={"umsatz": 100})
        z = {x["kennzahl"]: x for x in MO.plan_ist(a, "2026-03")}["umsatz"]
        self.assertEqual(z["abweichung"], -10)
        self.assertAlmostEqual(z["abweichung_pct"], -10)
        self.assertAlmostEqual(z["vorjahr_pct"], 12.5)
        self.assertEqual(len(MO.KENNZAHLEN), 16)


class Regeln(unittest.TestCase):
    def test_liquiditaet(self):
        a = _akte()
        _monat(a, "2026-01", liquide=99, material=50, personal=40, sonstige=10)
        self.assertIn(("M-01", "2026-01", "rot"), _regeln(a))
        _monat(a, "2026-01", liquide=100, material=50, personal=40, sonstige=10)
        self.assertNotIn("M-01", {r for r, _, _ in _regeln(a)})
        _monat(a, "2026-02", liquide=1)
        self.assertIn("M-01", MO.nicht_pruefbar(a, "2026-02"))      # Kosten fehlen -> nicht pruefbar, kein Alarm

    def test_umsatz_kumuliert_gelb_rot(self):
        a = _akte()
        _monat(a, "2026-01", umsatz=86, plan={"umsatz": 100})        # -14 % -> nichts
        self.assertEqual(_regeln(a), set())
        _monat(a, "2026-02", umsatz=80, plan={"umsatz": 100})        # kumuliert -17 % -> gelb
        self.assertIn(("M-02", "2026-02", "gelb"), _regeln(a))
        _monat(a, "2026-03", umsatz=40, plan={"umsatz": 100})        # kumuliert -31,3 % -> rot
        self.assertIn(("M-02", "2026-03", "rot"), _regeln(a))
        _monat(a, "2027-01", umsatz=100, plan={"umsatz": 100})       # neues Jahr: neu kumuliert
        self.assertNotIn(("M-02", "2027-01", "gelb"), _regeln(a))
        prof = {"zielprofil": {"monitoring_schwellen": {"umsatz_gelb": 10}}}
        self.assertIn("M-02", {w["regel"] for w in MO.warnungen(a, prof) if w["monat"] == "2026-01"})

    def test_ebit_auftrag_personal_synergien(self):
        a = _akte()
        for m, e in (("2025-12", -1), ("2026-01", -2)):
            _monat(a, m, ebit=e)
        self.assertNotIn("M-03", {r for r, _, _ in _regeln(a)})
        _monat(a, "2026-02", ebit=-1, umsatz=100, auftragsbestand=150,
               plan={"personal": 100, "synergien": 100}, personal=116, synergien=70)
        r = _regeln(a)
        self.assertIn(("M-03", "2026-02", "rot"), r)                 # ueber den Jahreswechsel
        self.assertIn(("M-04", "2026-02", "gelb"), r)
        self.assertIn(("M-05", "2026-02", "gelb"), r)
        self.assertIn(("M-06", "2026-02", "gelb"), r)

    def test_warnung_bearbeiten(self):
        a = _akte()
        _monat(a, "2026-01", liquide=1, material=50, personal=40, sonstige=10)
        with self.assertRaises(MO.MonitoringFehler):
            MO.warnung_bearbeiten(a, "M-01|2026-01", " ", nutzer="t")
        with self.assertRaises(MO.MonitoringFehler):
            MO.warnung_bearbeiten(a, "M-02|2026-01", "x", nutzer="t")
        self.assertTrue(MO.warnung_bearbeiten(a, "M-01|2026-01", "Kontokorrent erhöht", nutzer="t"))
        self.assertFalse(MO.warnung_bearbeiten(a, "M-01|2026-01", "Kontokorrent erhöht", nutzer="t"))
        self.assertEqual(MO.warnungen(a)[0]["bearbeitet"]["begruendung"], "Kontokorrent erhöht")


class Nachpruefung(unittest.TestCase):
    def _aufgenommen(self, am="2025-01-15T10:00:00"):
        a = _akte()
        a["stufen"]["8"]["status"] = "freigegeben"
        a["stufen"]["8"]["freigabe"] = {"von": "x", "am": am}
        return a

    def test_faellig_jaehrlich_und_bei_rot(self):
        self.assertEqual(MO.faellig(_akte()), [])                    # nicht aufgenommen
        a = self._aufgenommen()
        self.assertEqual(MO.faellig(a, heute=datetime.date(2025, 12, 1)), [])
        self.assertIn("12 Monate", MO.faellig(a, heute=datetime.date(2026, 1, 20))[0])
        b = self._aufgenommen(am="2025-11-01T00:00:00")
        _monat(b, "2026-01", liquide=1, material=50, personal=40, sonstige=10)
        self.assertEqual(MO.faellig(b, heute=datetime.date(2026, 3, 10)), [])
        self.assertIn("rote Warnung", MO.faellig(b, heute=datetime.date(2026, 4, 10))[0])
        MO.warnung_bearbeiten(b, "M-01|2026-01", "Gesellschafterdarlehen", nutzer="t")
        self.assertEqual(MO.faellig(b, heute=datetime.date(2026, 4, 10)), [])

    def test_vier_augen(self):
        a = self._aufgenommen()
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_setzen(a, MO.ERGEBNIS[0], "ok", nutzer="g", rollen={"bm"})
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_setzen(a, MO.ERGEBNIS[0], "", nutzer="g", rollen=GF)
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_setzen(a, "Maßnahmen erforderlich", "Umsatz schwach", nutzer="g", rollen=GF)
        MO.nachpruefung_setzen(a, MO.ERGEBNIS[0], "Plan erreicht", nutzer="g", rollen=GF)
        self.assertEqual(a["stufen"]["10"]["status"], "in_bearbeitung")
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_bestaetigen(a, "ok", nutzer="g", rollen=GF)       # gleiche Person
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_bestaetigen(a, "ok", nutzer="h", rollen={"finanz"})
        MO.nachpruefung_bestaetigen(a, "geprüft", nutzer="h", rollen={"bm"})
        self.assertIsNotNone(MO.letzte_bestaetigte(a))
        self.assertIsNone(MO.offene_nachpruefung(a))
        with self.assertRaises(MO.MonitoringFehler):
            MO.nachpruefung_bestaetigen(a, "ok", nutzer="h", rollen={"bm"})
        heute = datetime.date.fromisoformat(MO.letzte_bestaetigte(a)["bestaetigung"]["am"][:10])
        self.assertEqual(MO.faellig(a, heute=heute), [])

    def test_freigabe_stufe_10(self):
        a = self._aufgenommen()
        offen = P.offene_kriterien(a, 10)
        self.assertTrue(any("Monatswerte" in x for x in offen))
        self.assertTrue(any("Nachprüfung" in x for x in offen))
        _monat(a, "2026-01", liquide=1, material=50, personal=40, sonstige=10)
        self.assertTrue(any("Rote" in x for x in P.offene_kriterien(a, 10)))
        MO.warnung_bearbeiten(a, "M-01|2026-01", "Darlehen", nutzer="t")
        MO.nachpruefung_setzen(a, MO.ERGEBNIS[0], "ok", nutzer="g", rollen=GF)
        MO.nachpruefung_bestaetigen(a, "ok", nutzer="h", rollen=GF)
        self.assertEqual(MO.offene_kriterien(a), [])
        self.assertEqual(P.UMGESETZT_BIS, 10)


if __name__ == "__main__":
    unittest.main()
