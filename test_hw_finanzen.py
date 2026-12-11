"""Finanzen der Handwerksbewertung (Etappe 2a): Import, BWA, Finanzierung, Kennzahlen (handgerechnet),
Working Capital, "profitabel, aber illiquide", Pruefregeln W-10 ... W-13. Braucht nur pandas (CI-Schritt 1)."""
import datetime
import unittest

from handwerk import akte as A
from handwerk import audit as AU
from handwerk import demo as DEMO
from handwerk import finanzen as F
from handwerk import kennzahlen as KZ
from handwerk import prozess as P
from handwerk import regeln as R
from handwerk import werte as W


def _leer():
    return A.neue_akte("Test GmbH", "G02", nutzer="t")


def _setze(a, jahr, **werte):
    for k, v in werte.items():
        F.jahr_wert_setzen(a, jahr, k, W.wert(float(v), herkunft="dokument", beleg="Test"), nutzer="t")


class Jahreswerte(unittest.TestCase):
    def test_setzen_audit_und_stufe4(self):
        a = _leer()
        self.assertTrue(F.jahr_wert_setzen(a, 2024, "umsatz", W.wert(1e6, herkunft="dokument"), nutzer="t"))
        self.assertFalse(F.jahr_wert_setzen(a, 2024, "umsatz", W.wert(1e6, herkunft="dokument"), nutzer="t"))
        self.assertIn("finanzen/2024/umsatz", [e["objekt"] for e in a["audit"]])
        self.assertEqual(a["stufen"]["4"]["status"], "in_bearbeitung")
        self.assertEqual(a["antworten"]["FIN-01"]["wert"], [{"Eintrag": "2024"}])     # automatisch berechnet
        self.assertEqual(a["antworten"]["FIN-01"]["herkunft"], "berechnet")
        self.assertTrue(A.audit_ok(a)[0])
        self.assertTrue(F.jahr_wert_setzen(a, 2024, "umsatz", None, nutzer="t"))
        self.assertEqual(F.jahre(a), [])

    def test_unbekannt_ist_nicht_null(self):            # T-WRT-01
        a = _leer()
        _setze(a, 2024, umsatz=1_000_000, personalaufwand=400_000)
        F.jahr_wert_setzen(a, 2024, "bestandsveraenderung",
                           W.wert(status="unbekannt", begruendung="nicht ausgewiesen"), nutzer="t")
        kz = KZ.berechnen(a, 2024)
        self.assertIsNone(kz["personalquote"]["wert"])
        self.assertEqual(kz["personalquote"]["fehlt"], [F.FELDER["bestandsveraenderung"][0]])
        self.assertIsNone(kz["ebit_marge"]["wert"])

    def test_fehler(self):
        a = _leer()
        with self.assertRaises(F.FinanzFehler):
            F.jahr_wert_setzen(a, 2024, "gibtsnicht", W.wert(1.0), nutzer="t")
        with self.assertRaises(F.FinanzFehler):
            F.jahr_wert_setzen(a, 1800, "umsatz", W.wert(1.0), nutzer="t")
        with self.assertRaises(F.FinanzFehler):
            F.jahr_wert_setzen(a, 2024, "umsatz", W.wert("viel"), nutzer="t")

    def test_ebitda_ebit_ergaenzt(self):
        a = _leer()
        _setze(a, 2024, ebit=100, abschreibungen=40)
        self.assertEqual(F.wert(a, 2024, "ebitda"), (140, "berechnet: EBIT + Abschreibungen"))
        b = _leer()
        _setze(b, 2024, ebitda=140, abschreibungen=40)
        self.assertEqual(F.wert(b, 2024, "ebit")[0], 100)
        self.assertEqual(F.wert(b, 2023, "ebit"), (None, ""))

    def test_migration_ergaenzt_finanzen(self):
        alt = {"schema_version": 1, "kopf": {}, "antworten": {}, "stufen": {}, "audit": []}
        self.assertEqual(A.migrieren(alt)["finanzen"], {"jahre": {}, "bwa": {}})


class Import(unittest.TestCase):
    CSV = ("Position;2024;2023\nUmsatzerlöse;1.000.000;900.000\nMaterialaufwand;400.000;350.000\n"
           "Forderungen aus Lieferungen und Leistungen;100.000;90.000\n"
           "Verbindlichkeiten aus Lieferungen und Leistungen;50.000;45.000\nBetriebsergebnis;80.000;70.000\n"
           "Irgendwas Seltsames;5;6\n").encode()

    def test_csv_ueber_bilanz_import(self):
        v = F.import_erkennen("abschluss.csv", self.CSV)
        self.assertEqual(v["perioden"], [2024, 2023])
        felder = {z["roh"]: z["feld"] for z in v["zeilen"]}
        self.assertEqual(felder["Forderungen aus Lieferungen und Leistungen"], "forderungen_lul")
        self.assertEqual(felder["Verbindlichkeiten aus Lieferungen und Leistungen"], "verbindlichkeiten_lul")
        self.assertEqual(felder["Materialaufwand"], "materialaufwand")
        self.assertIsNone(felder["Irgendwas Seltsames"])
        a = _leer()
        n, hinweise = F.import_uebernehmen(a, v, jahre_zuordnung=[2024, 2023], nutzer="t")
        self.assertEqual(n, 10)
        self.assertEqual(hinweise, [])
        wo = F.jahr_wo(a, 2023, "umsatz")
        self.assertEqual((wo["wert"], wo["herkunft"], wo["beleg"]), (900_000.0, "dokument", "abschluss.csv"))
        self.assertEqual(F.jahre(a), [2023, 2024])

    def test_doppelt_und_spalte_ignorieren(self):
        v = {"datei": "x.csv", "perioden": [2024, None],
             "zeilen": [{"roh": "Umsatz", "feld": "umsatz", "werte": [10.0, 9.0]},
                        {"roh": "Erlöse", "feld": "umsatz", "werte": [11.0, 8.0]}]}
        a = _leer()
        n, h = F.import_uebernehmen(a, v, jahre_zuordnung=[2024, None], nutzer="t")
        self.assertEqual(n, 1)
        self.assertEqual(F.roh(a, 2024, "umsatz"), 10.0)
        self.assertEqual(len(h), 1)
        with self.assertRaises(F.FinanzFehler):
            F.import_uebernehmen(a, v, jahre_zuordnung=[2024], nutzer="t")


class BWA(unittest.TestCase):
    def test_monat_parse(self):
        for roh, soll in [("2024-01", "2024-01"), ("01/2024", "2024-01"), ("1.2024", "2024-01"), ("Jan 2024", "2024-01"),
                          ("Januar 24", "2024-01"), ("März 2023", "2023-03"), ("Dez. 2022", "2022-12"),
                          ("01/24", "2024-01"), (datetime.date(2024, 3, 5), "2024-03"), ("1.50", None),
                          ("2024", None), ("Umsatz", None), (3.5, None), ("13/2024", None)]:
            self.assertEqual(F.monat_parse(roh), soll, roh)

    def test_import_monate_als_spalten(self):
        csv = "Position;01/2024;02/2024\nUmsatzerlöse;100;200\nPersonalkosten;50;60\nKontostand;-5;10\nFoo;1;2\n"
        v = F.bwa_import_erkennen("bwa.csv", csv.encode())
        self.assertEqual(v["monate"]["2024-02"], {"umsatz": 200.0, "personalaufwand": 60.0, "kontostand": 10.0})
        self.assertEqual(v["nicht_zugeordnet"], ["Foo"])

    def test_import_monate_als_zeilen(self):
        csv = "Monat;Umsatz;Material;Umsatz laut USt-VA\n2024-01;100;30;100\n2024-02;110;35;111\n"
        v = F.bwa_import_erkennen("bwa.csv", csv.encode())
        self.assertEqual(v["monate"]["2024-01"], {"umsatz": 100.0, "materialaufwand": 30.0, "ust_umsatz": 100.0})
        with self.assertRaises(F.FinanzFehler):
            F.bwa_import_erkennen("bwa.csv", b"a;b\n1;2\n")
        with self.assertRaises(F.FinanzFehler):
            F.bwa_import_erkennen("bwa.pdf", b"%PDF")

    def test_setzen_luecken_und_fin02(self):
        a = _leer()
        for i in range(35):
            F.bwa_setzen(a, F._monat_plus("2022-01", i), {"umsatz": 100}, nutzer="t")
        self.assertEqual(F.bwa_lueckenlos(a), 35)
        self.assertNotIn("FIN-02", a["antworten"])            # unter 36 Monaten setzt das System nichts
        F.bwa_setzen(a, "2024-12", {"umsatz": 100}, nutzer="t")
        self.assertEqual(F.bwa_lueckenlos(a), 36)
        self.assertIs(a["antworten"]["FIN-02"]["wert"], True)
        self.assertFalse(F.bwa_setzen(a, "2024-12", {"umsatz": 100}, nutzer="t"))
        self.assertTrue(F.bwa_setzen(a, "2024-06", {}, nutzer="t"))  # leer = Monat entfernen
        self.assertEqual(F.bwa_lueckenlos(a), 6)
        self.assertEqual(F.bwa_jahressumme(a, 2024, "umsatz"), (None, 11))
        self.assertEqual(F.bwa_jahressumme(a, 2023, "umsatz"), (1200, 12))
        with self.assertRaises(F.FinanzFehler):
            F.bwa_setzen(a, "2024-13", {"umsatz": 1}, nutzer="t")
        with self.assertRaises(F.FinanzFehler):
            F.bwa_setzen(a, "2024-01", {"gibtsnicht": 1}, nutzer="t")

    def test_auswertung(self):
        a = _leer()
        stände = [100, 80, -20, 40, 60, 100, 120, 140, 100, 90, 70, 120]      # Ø 83,33; Minimum -20 im März
        for m, k in enumerate(stände, 1):
            F.bwa_setzen(a, f"2024-{m:02d}", {"kontostand": k, "umsatz": 100 if m != 7 else 200}, nutzer="t")
        e = F.bwa_auswertung(a)
        self.assertEqual(e["tief"], ("2024-03", -20))
        self.assertEqual(e["negativ"], ["2024-03"])
        self.assertAlmostEqual(e["liquiditaets_abschlag"], 1000 / 12 + 20)
        self.assertAlmostEqual(e["saison"][7], 200 / (1300 / 12))


class Finanzierung(unittest.TestCase):
    def test_summen_faelligkeit_unvollstaendig(self):
        a = _leer()
        P.antwort_setzen(a, "FIN-05", W.wert([
            {"Gläubigerart": "Bank", "Restschuld €": "100.000", "Zins %": "5", "Tilgung €/Jahr": "20.000",
             "Laufzeit bis": "2025-06", "Change of Control": "ja"},
            {"Gläubigerart": "Bank", "Restschuld €": "50.000", "Zins %": "", "Tilgung €/Jahr": "10.000",
             "Laufzeit bis": "31.12.2030"}], herkunft="dokument"), nutzer="t")
        P.antwort_setzen(a, "FIN-06", W.wert([{"Gegenstand": "Lkw", "Rate €/Monat": "1.000", "Restwert €": "5.000"}],
                                             herkunft="dokument"), nutzer="t")
        P.antwort_setzen(a, "FIN-07", W.wert([{"Bank": "B", "Linie €": "200.000", "Max. Ausnutzung €": "150.000"}],
                                             herkunft="dokument"), nutzer="t")
        P.antwort_setzen(a, "FIN-08", W.wert([{"Höhe €": "30.000", "Rangrücktritt": "ja"},
                                              {"Höhe €": "10.000", "Rangrücktritt": "nein"}], herkunft="dokument"), nutzer="t")
        fz = F.finanzierung(a, datetime.date(2025, 1, 15))
        d = fz["darlehen"]
        self.assertEqual(d["restschuld"], 150_000)
        self.assertEqual(d["zins_pa"], 5_000)                  # nur Zeile 1: 100.000 × 5 %
        self.assertEqual(d["kapitaldienst_pa"], 35_000)        # 5.000 + 20.000 + 10.000
        self.assertEqual(d["faellig_bis"], {12: 100_000, 24: 100_000, 36: 100_000})
        self.assertEqual(d["unvollstaendig"], [2])
        self.assertEqual(d["change_of_control"], 1)
        self.assertEqual(fz["leasing"]["rate_pa"], 12_000)
        self.assertEqual(fz["kontokorrent"]["ausnutzung_max"], 150_000)
        self.assertIsNone(fz["kontokorrent"]["ausnutzung_mittel"])
        self.assertEqual(fz["gesellschafterdarlehen"], {"anzahl": 2, "mit_rangruecktritt": 30_000,
                                                        "ohne_rangruecktritt": 10_000})
        self.assertTrue(fz["hinweise"])

    def test_leer(self):
        fz = F.finanzierung(_leer())
        self.assertIsNone(fz["darlehen"])
        self.assertIsNone(KZ.schuldendienst(_leer()))


class Kennzahlen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = DEMO.demo_akte()

    def test_handgerechnet_demo_2024(self):
        kz = KZ.berechnen(self.a, 2024)
        w = {k: v["wert"] for k, v in kz.items()}
        self.assertAlmostEqual(w["ebit_marge"], 285_000 / 3_900_000 * 100)                  # 7,31 %
        self.assertAlmostEqual(w["ebitda_marge"], (285_000 + 145_000) / 3_900_000 * 100)     # aus EBIT + AfA
        self.assertAlmostEqual(w["personalquote"], 1_450_000 / (3_900_000 + 25_000) * 100)   # ÷ Gesamtleistung
        self.assertAlmostEqual(w["rohertrag"], 3_900_000 + 25_000 - 1_320_000 - 350_000)
        self.assertAlmostEqual(w["dso"], 610_000 / 3_900_000 * 365)
        self.assertAlmostEqual(w["dpo"], 250_000 / (1_320_000 + 350_000) * 365)
        self.assertAlmostEqual(w["dio"], 290_000 / 1_320_000 * 365)
        self.assertAlmostEqual(w["auftragsreichweite"], 1_350_000 / ((3_420_000 + 3_650_000 + 3_900_000) / 3 / 12))
        self.assertAlmostEqual(w["stundensatz_real"], 1_540_000 / 24_800)
        self.assertAlmostEqual(w["db_je_std"], (3_900_000 - 1_320_000 - 350_000 - 1_050_000) / 24_800)
        self.assertAlmostEqual(w["fahrzeugalter"], sum(2024 - (2016 + i % 8) for i in range(16)) / 16)
        self.assertAlmostEqual(w["cash_conversion"], 255_000 / 430_000 * 100)
        self.assertIsNone(w["nachtragsquote"])                     # Eingaben fehlen in der Demo
        self.assertTrue(kz["nachtragsquote"]["fehlt"])

    def test_vorjahre_ohne_betriebsdaten(self):
        kz = KZ.berechnen(self.a, 2022, letztes=2024)
        self.assertIsNone(kz["umsatz_je_ma"]["wert"])           # kein STA-14-Ersatz fuer Vorjahre
        self.assertIsNone(kz["auftragsreichweite"]["wert"])
        self.assertIsNone(kz["fahrzeugalter"]["wert"])

    def test_ersatz_aus_fragen_nur_aktuelles_jahr(self):
        a = _leer()
        _setze(a, 2024, umsatz=2_000_000)
        P.antwort_setzen(a, "STA-14", W.wert(20, herkunft="aussage_inhaber"), nutzer="t")
        kz = KZ.berechnen(a, 2024)
        self.assertEqual(kz["umsatz_je_ma"]["wert"], 100_000)
        self.assertIn("STA-14", kz["umsatz_je_ma"]["hinweis"][0])

    def test_mittel_3j(self):
        self.assertEqual(KZ.mittel_3j([1, 2, 3]), 2)
        self.assertAlmostEqual(KZ.mittel_3j([1, 2, 3], gewichtet=True), (1 + 4 + 9) / 6)
        self.assertIsNone(KZ.mittel_3j([None, 2, 3]))
        self.assertIsNone(KZ.mittel_3j([2, 3]))
        u = KZ.uebersicht(self.a)
        m = [u["werte"][j]["ebit_marge"]["wert"] for j in (2022, 2023, 2024)]
        self.assertAlmostEqual(u["vergleich"]["ebit_marge"]["d3j"], sum(m) / 3)
        self.assertAlmostEqual(u["vergleich"]["ebit_marge"]["delta"], m[2] - m[1])

    def test_division_durch_null(self):
        a = _leer()
        _setze(a, 2024, umsatz=0, ebit=10)
        kz = KZ.berechnen(a, 2024)
        self.assertIsNone(kz["ebit_marge"]["wert"])
        self.assertIn("Nenner ist 0", kz["ebit_marge"]["fehlt"])

    def test_schuldendienst_demo(self):
        sd = KZ.schuldendienst(self.a)
        self.assertEqual(sd["nfv"], 430_000 - 120_000)
        kd = 300_000 * 0.038 + 130_000 * 0.019 + 60_000 + 26_000 + (2_400 + 350) * 12
        self.assertAlmostEqual(sd["kapitaldienst"], kd)
        self.assertAlmostEqual(sd["kd_deckung"], 430_000 / kd)

    def test_working_capital_demo(self):
        wc = KZ.working_capital(self.a, wachstum=300_000)
        self.assertEqual(wc["nwc"], 290_000 + 610_000 + 85_000 - 250_000 - 120_000)
        self.assertAlmostEqual(wc["wachstum_bedarf"], 615_000 / 3_900_000 * 300_000)
        self.assertAlmostEqual(wc["ccc"], wc["dso"] + wc["dio"] - wc["dpo"])
        self.assertIsNone(KZ.working_capital(_leer()))


class Liquiditaet(unittest.TestCase):
    def test_profitabel_aber_illiquide(self):
        a = _leer()
        self.assertEqual(KZ.liquiditaetswarnung(a)["status"], "nicht prüfbar")
        _setze(a, 2024, ebit=100_000, operativer_cashflow=50_000, liquide_mittel=50_000, forderungen_lul=100_000,
               verbindlichkeiten_kurzfristig=100_000)
        for m in range(1, 13):
            F.bwa_setzen(a, f"2024-{m:02d}", {"kontostand": 10_000}, nutzer="t")
        self.assertEqual(KZ.liquiditaetswarnung(a)["status"], "nein")
        _setze(a, 2024, liquide_mittel=10_000)                 # (10 + 100) ÷ 100 = 110 % -> weiter ok
        self.assertEqual(KZ.liquiditaetswarnung(a)["status"], "nein")
        _setze(a, 2024, forderungen_lul=50_000)                # (10 + 50) ÷ 100 = 60 % -> Treffer
        lw = KZ.liquiditaetswarnung(a)
        self.assertEqual(lw["status"], "ja")
        self.assertIn("60 %", lw["gruende"][0])
        _setze(a, 2024, ebit=-1)
        self.assertEqual(KZ.liquiditaetswarnung(a)["status"], "nein")

    def test_demo_negativer_monat(self):
        lw = KZ.liquiditaetswarnung(DEMO.demo_akte())
        self.assertEqual(lw["status"], "ja")
        self.assertIn("negativer Monatsendstand", lw["gruende"][0])

    def test_fehlende_daten_nicht_pruefbar(self):
        a = _leer()
        _setze(a, 2024, ebit=100_000)
        lw = KZ.liquiditaetswarnung(a)
        self.assertEqual(lw["status"], "nicht prüfbar")
        self.assertEqual(len(lw["fehlt"]), 3)


def _s4(erg):
    """Nur die Finanzregeln der Stufe 4 (W-10 ... W-13)."""
    fin = ("W-10", "W-11", "W-12", "W-13")
    return {"treffer": [t for t in erg["treffer"] if t["regel"] in fin],
            "nicht_pruefbar": [x for x in erg["nicht_pruefbar"] if x[:4] in fin]}


class Regeln(unittest.TestCase):                             # T-REG: je Regel ausloesend und nicht ausloesend
    def test_demo_nur_w10_2023(self):
        erg = _s4(R.pruefen(DEMO.demo_akte()))
        self.assertEqual([(t["regel"], t["text"][:4]) for t in erg["treffer"]], [("W-10", "2023")])
        self.assertEqual(erg["nicht_pruefbar"], [])

    def test_leere_akte_nicht_pruefbar(self):
        erg = R.pruefen(_leer())
        self.assertEqual(erg["treffer"], [])
        self.assertEqual(len(_s4(erg)["nicht_pruefbar"]), 4)

    def test_w11_w13(self):
        a = DEMO.demo_akte()
        _setze(a, 2024, personalaufwand=1_800_000)              # Σ AG-Kosten 1.448.000 -> 19,6 % Abweichung
        P.antwort_setzen(a, "STA-14", W.wert(30, herkunft="aussage_inhaber"), nutzer="t")
        regeln = {t["regel"] for t in _s4(R.pruefen(a))["treffer"]}
        self.assertEqual(regeln, {"W-10", "W-11", "W-13"})

    def test_w11_grenze(self):
        a = DEMO.demo_akte()
        _setze(a, 2024, personalaufwand=1_448_000 / 1.0999)     # knapp unter 10 % -> kein Treffer
        self.assertNotIn("W-11", {t["regel"] for t in R.pruefen(a)["treffer"]})
        _setze(a, 2024, personalaufwand=1_448_000 / 1.1001)     # knapp darueber -> Treffer
        self.assertIn("W-11", {t["regel"] for t in R.pruefen(a)["treffer"]})

    def test_w12(self):
        a = DEMO.demo_akte()
        u = F.bwa_wert(a, "2024-05", "umsatz")
        F.bwa_setzen(a, "2024-05", {"umsatz": u, "ust_umsatz": u - 300_000}, beleg="Test", nutzer="t")
        self.assertIn("W-12", {t["regel"] for t in R.pruefen(a)["treffer"]})
        b = DEMO.demo_akte()
        P.antwort_setzen(b, "FIN-20", W.wert(False, herkunft="aussage_inhaber"), nutzer="t")
        self.assertIn("W-12", {t["regel"] for t in R.pruefen(b)["treffer"]})

    def test_stufe4_kriterien(self):
        a = DEMO.demo_akte()
        self.assertIn("1 Prüfregel-Treffer ohne Rückfrage (Bereich Finanzen → Prüfregeln).", P.offene_kriterien(a, 4))
        t = R.offene_treffer(a, 4)[0]
        P.rueckfrage_anlegen(a, t["rueckfrage"], regel=t["regel"], nutzer="t")
        self.assertEqual(R.offene_treffer(a, 4), [])
        rest = P.offene_kriterien(a, 4)                    # nur noch Red Flags (3c) und Pruefpunkte (4a)
        self.assertTrue(rest and all(k.startswith(("Red Flag", "Prüfpunkt")) for k in rest))
        from handwerk import redflags as RF
        from handwerk import scoring as SC
        noten = {k: r["note"] for k, r in SC.kriterien(a).items()}
        for x in RF.unklassifiziert(a, noten):
            RF.anlegen(a, regel=x["regel"], titel=x["titel"], text=x["text"], klasse=x["klasse"], status=x["status"],
                       massnahme="klären", begruendung="Test", nutzer="t")
        from handwerk import pruefpunkte as PP
        PP.setzen(a, "ST-02", status="auffaellig", befund="Prüfung angekündigt", nutzer="t")
        for p in PP.uebersicht(a):
            if p["erfasst"] and not p["freigabe"]:
                PP.freigeben(a, p["id"], nutzer="fach", rollen={"recht", "steuer"})
        self.assertEqual(P.offene_kriterien(a, 4), [])
        self.assertIn("Es ist noch kein Geschäftsjahr mit Umsatz und EBIT erfasst (Bereich Finanzen).",
                      P.offene_kriterien(_leer(), 4))
        self.assertTrue(AU.pruefen(a["audit"])[0])


if __name__ == "__main__":
    unittest.main()
