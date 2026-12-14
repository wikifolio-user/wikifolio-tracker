"""Tests fuer anlage_check.py (Anlage-Check: Kennzahlen, Vergleich, Beimischung, Ampel-Methodik)."""
import datetime
import math
import unittest

import anlage_check as A

try:
    from streamlit.testing.v1 import AppTest
    OBERFLAECHE = True
except ImportError:          # CI-Lauf ohne Streamlit
    OBERFLAECHE = False

T0 = datetime.date(2022, 1, 3)


def reihe_aus(renditen, start=100.0, t0=T0):
    """Handelstage (Mo-Fr) mit vorgegebenen Tagesrenditen."""
    aus, k, d = [(t0, start)], start, t0
    for r in renditen:
        d += datetime.timedelta(days=1)
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        k *= 1 + r
        aus.append((d, k))
    return aus


def gleichmaessig(tage, pa, start=100.0):
    r = (1 + pa) ** (1 / 252) - 1
    return reihe_aus([r] * tage, start)


class Kursreihe(unittest.TestCase):
    def test_roh_je_tag_letzter_kurs(self):
        ts = datetime.datetime(2024, 5, 2, 10, tzinfo=A.BERLIN).timestamp() * 1000
        roh = [(ts, 10), (ts + 3600_000, 11), (ts + 86400_000, 12), (ts, 0), (None, 5), ("x",), (ts, "abc")]
        r = A.reihe_aus_roh(roh)
        self.assertEqual(r, [(datetime.date(2024, 5, 2), 11.0), (datetime.date(2024, 5, 3), 12.0)])

    def test_zu_kurz(self):
        self.assertEqual(A.kennzahlen(gleichmaessig(10, 0.1)), {})
        self.assertEqual(A.bewerten({})["gesamt"]["ampel"], A.GRAU)


class Kennzahlen(unittest.TestCase):
    def test_gleichmaessiger_anstieg(self):
        k = A.kennzahlen(gleichmaessig(800, 0.10))
        self.assertAlmostEqual(k["rendite_pa"], 10.0, delta=1.0)
        self.assertEqual(k["maxdd"], 0.0)
        self.assertEqual(k["dd_akt"], 0.0)
        self.assertEqual(k["tage_unter_hoch"], 0)
        self.assertEqual(k["gewinnmonate"], 100)
        self.assertEqual(k["roll12_positiv"], 100)
        self.assertAlmostEqual(k["vola"], 0.0, delta=0.1)
        self.assertIsNone(k["sharpe"])          # ohne Schwankung nicht definiert

    def test_rueckgang_und_erholung(self):
        # 100 Tage +, 50 Tage -1 %, dann 300 Tage +0.2 %
        r = A.kennzahlen(reihe_aus([0.003] * 100 + [-0.01] * 50 + [0.002] * 300))
        self.assertAlmostEqual(r["maxdd"], (0.99 ** 50 - 1) * 100, delta=0.2)
        self.assertGreater(r["laengste_erholung"], 50)
        self.assertLess(r["schlechtester_monat"], 0)

    def test_kein_pa_unter_einem_jahr(self):
        k = A.kennzahlen(gleichmaessig(150, 0.5))
        self.assertIsNone(k["rendite_pa"])
        self.assertIsNone(k["sharpe"])
        self.assertGreater(k["perf_gesamt"], 0)

    def test_drawdowns_laufend(self):
        reihe = [(T0 + datetime.timedelta(days=i), k) for i, k in enumerate([100, 120, 90, 100, 110])]
        mdd, laengste, unter, akt = A.drawdowns(reihe)
        self.assertAlmostEqual(mdd, -25.0)
        self.assertEqual(unter, 3)
        self.assertEqual(laengste, 3)
        self.assertAlmostEqual(akt, (110 / 120 - 1) * 100)

    def test_beste3_anteil(self):
        monate = [((2024, m), r) for m, r in zip(range(1, 9), [10, 10, 10, 0, 0, 0, 0, 0])]
        self.assertAlmostEqual(A._beste3_anteil(monate), 100.0)
        self.assertIsNone(A._beste3_anteil([((2024, m), -1) for m in range(1, 9)]))


class Vergleich(unittest.TestCase):
    def test_gleiche_reihe_korrelation_1(self):
        import random
        rnd = random.Random(1)
        r = [rnd.gauss(0.0004, 0.01) for _ in range(300)]
        a = reihe_aus(r)
        v = A.vergleich(a, a)
        self.assertAlmostEqual(v["korrelation"], 1.0, places=6)
        self.assertAlmostEqual(v["beta"], 1.0, places=6)
        self.assertTrue(v["rollierend"])

    def test_gegenlaeufig(self):
        import random
        rnd = random.Random(2)
        r = [rnd.gauss(0, 0.01) for _ in range(300)]
        v = A.vergleich(reihe_aus(r), reihe_aus([-x for x in r]))
        self.assertLess(v["korrelation"], -0.99)
        self.assertGreater(v["schwach_anlage"], 0)
        self.assertLess(v["schwach_basis"], 0)

    def test_zu_wenig_gemeinsam(self):
        a = gleichmaessig(100, 0.1)
        b = reihe_aus([0.001] * 100, t0=datetime.date(2030, 1, 1))
        self.assertEqual(A.vergleich(a, b), {})
        self.assertEqual(A.beimischung(a, b), [])

    def test_beimischung_eckwerte(self):
        import random
        rnd = random.Random(3)
        a = reihe_aus([rnd.gauss(0.001, 0.02) for _ in range(400)])
        b = reihe_aus([rnd.gauss(0.0003, 0.01) for _ in range(400)])
        z = A.beimischung(a, b, anteile=(0, 100))
        ka, kb = A.kennzahlen(a), A.kennzahlen(b)
        self.assertAlmostEqual(z[0]["perf_gesamt"], kb["perf_gesamt"], delta=0.05)
        self.assertAlmostEqual(z[1]["perf_gesamt"], ka["perf_gesamt"], delta=0.05)
        self.assertAlmostEqual(z[0]["maxdd"], kb["maxdd"], delta=0.05)

    def test_beimischung_streut(self):
        # gegenlaeufige Anlage senkt die Schwankung des Pakets
        import random
        rnd = random.Random(4)
        r = [rnd.gauss(0.0005, 0.01) for _ in range(400)]
        zeilen = A.beimischung(reihe_aus([-x + 0.001 for x in r]), reihe_aus(r))
        self.assertLess(zeilen[3]["vola"], zeilen[0]["vola"])
        eff = A.beimischung_effekt(zeilen)
        self.assertLess(eff["vola"], 0)


class Methodik(unittest.TestCase):
    def test_ampel_grenzen(self):
        self.assertEqual(A.ampel("maxdd", -20.0), A.GRUEN)
        self.assertEqual(A.ampel("maxdd", -20.1), A.GELB)
        self.assertEqual(A.ampel("maxdd", -35.1), A.ROT)
        self.assertEqual(A.ampel("vola", 20.0), A.GRUEN)
        self.assertEqual(A.ampel("vola", 30.0), A.GELB)
        self.assertEqual(A.ampel("vola", 30.1), A.ROT)
        self.assertEqual(A.ampel("korrelation", 0.9), A.ROT)
        self.assertEqual(A.ampel("jahre", None), A.GRAU)

    def test_kriterien_vollstaendig(self):
        bereiche = {b for b, _, _ in A.BEREICHE}
        self.assertEqual(sum(g for _, _, g in A.BEREICHE), 100)
        for s, ber, titel, gruen, gelb, hoeher, _e, erkl in A.KRITERIEN:
            self.assertIn(ber, bereiche)
            self.assertTrue(erkl)
            self.assertTrue(gruen >= gelb if hoeher else gruen <= gelb, s)
        for ber in bereiche:
            self.assertTrue(any(k[1] == ber for k in A.KRITERIEN), ber)

    def test_robuste_anlage_gruen(self):
        import random
        rnd = random.Random(5)
        a = reihe_aus([rnd.gauss(0.0005, 0.005) for _ in range(1000)])
        b = A.bewerten(A.kennzahlen(a))
        self.assertEqual(b["gesamt"]["ampel"], A.GRUEN)
        self.assertNotIn("passung", [x["bereich"] for x in b["bereiche"]])
        self.assertTrue(any("Vergleichswert" in h for h in b["gesamt"]["hinweise"]))

    def test_ko_regel_risiko(self):
        k = {"rendite_pa": 20, "perf_1j": 20, "maxdd": -60, "vola": 45, "sharpe": 2, "sortino": 3, "calmar": 2,
             "gewinnmonate": 80, "schlechtester_monat": -5, "beste3_anteil": 30, "roll12_positiv": 100,
             "laengste_erholung": 50, "dd_akt": 0, "sma200": 5, "jahre": 5}
        b = A.bewerten(k)
        risiko = next(x for x in b["bereiche"] if x["bereich"] == "risiko")
        self.assertEqual(risiko["ampel"], A.ROT)
        self.assertEqual(b["gesamt"]["ampel"], A.GELB)          # Punkte reichten fuer gruen, K.-o. begrenzt
        self.assertGreaterEqual(b["gesamt"]["punkte"], A.GRENZE_GESAMT[0])
        self.assertTrue(any("K.-o." in h for h in b["gesamt"]["hinweise"]))

    def test_kurze_historie_vorlaeufig(self):
        k = A.kennzahlen(gleichmaessig(120, 0.2))
        b = A.bewerten(k)
        self.assertTrue(b["gesamt"]["vorlaeufig"])
        jahre = next(x for x in b["kriterien"] if x["schluessel"] == "jahre")
        self.assertEqual(jahre["ampel"], A.ROT)

    def test_rendite_nachhaltigkeit(self):
        self.assertEqual(A.messwerte({"rendite_pa": None, "perf_1j": 70})[0]["rendite_plausibel"], 70)
        self.assertEqual(A.ampel("rendite_plausibel", 70), A.ROT)
        self.assertEqual(A.ampel("rendite_plausibel", 25), A.GRUEN)

    def test_mit_vergleich_passung(self):
        import random
        rnd = random.Random(6)
        r = [rnd.gauss(0.0004, 0.01) for _ in range(600)]
        a, basis = reihe_aus(r), reihe_aus([x * 0.9 + 0.0001 for x in r])
        b = A.bewerten(A.kennzahlen(a), A.vergleich(a, basis), A.beimischung(a, basis))
        kor = next(x for x in b["kriterien"] if x["schluessel"] == "korrelation")
        self.assertEqual(kor["ampel"], A.ROT)
        self.assertIn("passung", [x["bereich"] for x in b["bereiche"]])

    def test_staerken_schwaechen(self):
        b = {"kriterien": [{"ampel": A.GRUEN, "t": 1}, {"ampel": A.ROT, "t": 2}, {"ampel": A.GELB}]}
        g, r = A.staerken_schwaechen(b)
        self.assertEqual([x["t"] for x in g], [1])
        self.assertEqual([x["t"] for x in r], [2])

    def test_deterministisch(self):
        a = gleichmaessig(700, 0.12)
        self.assertEqual(A.bewerten(A.kennzahlen(a)), A.bewerten(A.kennzahlen(a)))


class SeitErstellung(unittest.TestCase):
    def test_vor_der_kursreihe(self):
        a = gleichmaessig(100, 0.3, start=150.0)          # Kursreihe beginnt erst bei 150
        e = A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=500), 100.0)
        self.assertTrue(e["vor_reihe"])
        self.assertAlmostEqual(e["perf"], (a[-1][1] / 100 - 1) * 100, places=1)
        self.assertIsNotNone(e["pa"])
        self.assertGreater(e["jahre"], 1.3)

    def test_ungueltig(self):
        a = gleichmaessig(100, 0.1)
        self.assertEqual(A.seit_erstellung(a, None), {})
        self.assertEqual(A.seit_erstellung(a, a[-1][0]), {})
        self.assertEqual(A.seit_erstellung(a, a[0][0], "x"), {})
        self.assertIsNone(A.seit_erstellung(a, a[-1][0] - datetime.timedelta(days=100))["pa"])

    def test_1_jahr_und_sharpe_aus_erstellung(self):
        import random
        rnd = random.Random(11)                                 # Boersenkurse erst seit gut 3 Monaten
        a = reihe_aus([0.0016 + rnd.gauss(0, 0.015) for _ in range(70)], start=180.0)
        k = A.kennzahlen(a)
        e = A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=480))
        self.assertIsNotNone(e["perf_1j"])
        self.assertGreater(e["perf_1j"], 30)                    # 100 -> 180 in 16 Monaten, dann +50 % p. a.
        m, q = A.messwerte(k, erst=e)
        self.assertEqual((m["perf_1j"], q["perf_1j"]), (e["perf_1j"], A.ERSTELLUNG))
        self.assertEqual(q["sharpe"], A.ERSTELLUNG)
        self.assertGreater(m["sharpe"], 1)
        bew = A.bewerten(k, prog=A.prognose(k, a, e), erst=e)
        rend = {x["schluessel"]: x for x in bew["kriterien"]}
        self.assertEqual(rend["rendite_pa"]["quelle"], A.ERSTELLUNG)
        self.assertEqual(rend["perf_1j"]["quelle"], A.ERSTELLUNG)
        self.assertEqual(rend["sharpe"]["quelle"], A.ERSTELLUNG)
        # Ohne Luecke bis zur Kursreihe bzw. bei langer Reihe keine Schaetzung
        self.assertIsNone(A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=100))["perf_1j"])

    def test_messwerte_nutzen_erstellung(self):
        a = gleichmaessig(80, 0.5, start=180.0)
        k = A.kennzahlen(a)
        e = A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=500))
        m, q = A.messwerte(k, erst=e)
        self.assertEqual(m["rendite_pa"], e["pa"])
        self.assertEqual(q["rendite_pa"], A.ERSTELLUNG)
        self.assertEqual(m["jahre"], e["jahre"])


class MonatsHochrechnung(unittest.TestCase):
    def test_zwoelfmal_aufgezinst(self):
        m = A.monats_hochrechnung([((2025, i), 3.0) for i in range(1, 7)])
        self.assertEqual(m["monate"], 6)
        self.assertAlmostEqual(m["rendite_1j"], (1.03 ** 12 - 1) * 100, places=1)
        self.assertEqual(m["p10"], m["p90"])                         # keine Streuung -> keine Spanne
        self.assertEqual(m["gewinnmonate"], 6)

    def test_nur_letzte_12_und_spanne(self):
        werte = [((2024, 1), -50.0)] + [((2025, i), r) for i, r in enumerate([5, -2, 4, 1, 6, -3, 2, 3, 0, 4, 2, 1], 1)]
        m = A.monats_hochrechnung(werte)
        self.assertEqual(m["monate"], 12)                            # der -50-%-Monat faellt heraus
        self.assertLess(m["p10"], m["rendite_1j"])
        self.assertLess(m["rendite_1j"], m["p90"])

    def test_zu_wenig_monate(self):
        self.assertEqual(A.monats_hochrechnung([((2025, 1), 2.0), ((2025, 2), 1.0)]), {})
        self.assertEqual(A.monats_hochrechnung(None), {})

    def test_in_prognose(self):
        a = gleichmaessig(200, 0.4)
        pr = A.prognose(A.kennzahlen(a), a)
        self.assertGreater(pr["monats"]["rendite_1j"], pr["rendite_pa"])  # ungedaempft schneller als das Modell


class Prognose(unittest.TestCase):
    def test_daempfung_richtung_anker(self):
        import random
        rnd = random.Random(7)
        a = reihe_aus([rnd.gauss(0.004, 0.01) for _ in range(80)])
        k = A.kennzahlen(a)
        pr = A.prognose(k, a)
        self.assertLess(pr["rendite_pa"], pr["eigen_pa"])           # kurzer Hoehenflug wird gedaempft
        self.assertGreater(pr["rendite_pa"], A.ANKER * 100)
        self.assertLess(pr["gewicht"], 15)                          # ~0,3 J. -> Gewicht ~9 %
        h1 = pr["horizonte"][0]
        self.assertLess(h1["p10"], h1["median"])
        self.assertLess(h1["median"], h1["p90"])
        self.assertLess(pr["maxdd_p10"], pr["maxdd_median"])
        self.assertLess(pr["maxdd_median"], 0)
        self.assertEqual(len(pr["pfad"]), 37)

    def test_deterministisch(self):
        a = gleichmaessig(100, 0.2)
        k = A.kennzahlen(a)
        self.assertEqual(A.prognose(k, a), A.prognose(k, a))

    def test_mehr_historie_mehr_gewicht(self):
        a = gleichmaessig(100, 0.4, start=200.0)
        k = A.kennzahlen(a)
        kurz = A.prognose(k, a)
        e = A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=700))
        lang = A.prognose(k, a, e)
        self.assertEqual(lang["basis"], "seit Erstellung")
        self.assertGreater(lang["gewicht"], kurz["gewicht"])

    def test_zu_wenig(self):
        self.assertEqual(A.prognose({}, []), {})

    def test_fuellt_luecken_und_markiert(self):
        import random
        rnd = random.Random(8)
        a = reihe_aus([rnd.gauss(0.001, 0.02) for _ in range(80)])
        k = A.kennzahlen(a)
        ohne = A.bewerten(k)
        mit = A.bewerten(k, prog=A.prognose(k, a))
        self.assertGreater(mit["gesamt"]["abdeckung"], ohne["gesamt"]["abdeckung"])
        self.assertGreater(mit["gesamt"]["prognose"], 3)
        sharpe = next(x for x in mit["kriterien"] if x["schluessel"] == "sharpe")
        self.assertEqual(sharpe["quelle"], A.PROGNOSE)
        vola = next(x for x in mit["kriterien"] if x["schluessel"] == "vola")
        self.assertEqual(vola["quelle"], A.IST)                     # Gemessenes bleibt
        mdd = next(x for x in mit["kriterien"] if x["schluessel"] == "maxdd")
        self.assertEqual((mdd["wert"], mdd["quelle"]), (k["maxdd"], A.IST))   # Gemessenes geht vor
        self.assertTrue(any("Prognosegestützt" in h for h in mit["gesamt"]["hinweise"]))


class Hochrechnung(unittest.TestCase):
    def test_echte_monate_plus_prognose(self):
        import random
        rnd = random.Random(21)
        a = reihe_aus([0.003 + rnd.gauss(0, 0.012) for _ in range(66)])        # ~3 Monate, deutlich im Plus
        k = A.kennzahlen(a)
        pr = A.prognose(k, a)
        h = A.hochrechnung_1j(k, pr)
        rest = 1 - k["tage"] / 365.25
        self.assertAlmostEqual(h, ((1 + k["perf_gesamt"] / 100) * (1 + pr["rendite_pa"] / 100) ** rest - 1) * 100,
                               places=0)
        self.assertGreater(h, k["perf_gesamt"])                    # mehr als bisher, weil noch Monate fehlen
        linear = ((1 + k["perf_gesamt"] / 100) ** (365.25 / k["tage"]) - 1) * 100
        self.assertLess(h, linear)                                 # aber weit unter dem linearen Hochziehen
        bew = A.bewerten(k, prog=pr)
        w = {x["schluessel"]: x for x in bew["kriterien"]}
        self.assertEqual((w["rendite_pa"]["wert"], w["rendite_pa"]["quelle"]), (h, A.HOCHRECHNUNG))
        self.assertEqual(w["perf_1j"]["quelle"], A.HOCHRECHNUNG)

    def test_nicht_bei_erstellung_oder_langer_reihe(self):
        a = gleichmaessig(70, 0.3, start=150.0)
        k = A.kennzahlen(a)
        e = A.seit_erstellung(a, a[0][0] - datetime.timedelta(days=500))
        m, q = A.messwerte(k, prog=A.prognose(k, a, e), erst=e)
        self.assertEqual(q["rendite_pa"], A.ERSTELLUNG)
        lang = gleichmaessig(400, 0.1)
        self.assertIsNone(A.hochrechnung_1j(A.kennzahlen(lang), A.prognose(A.kennzahlen(lang), lang)))
        self.assertIsNone(A.hochrechnung_1j({"tage": 30, "perf_gesamt": 5}, {"rendite_pa": 8}))


class Entnahmeplan(unittest.TestCase):
    def test_ohne_schwankung_wie_rechnung(self):
        # 0 % Rendite, 0 Schwankung: 120.000 € reichen fuer 1.000 €/Monat genau 10 Jahre
        e = A.entnahmeplan(120000, 1000, 10, 0, 0, pfade=50)
        self.assertEqual(e["erfolg_wkt"], 100)
        self.assertAlmostEqual(e["end_median"], 0, delta=1)
        self.assertEqual(A.entnahmeplan(120000, 1001, 10, 0, 0, pfade=50)["erfolg_wkt"], 0)
        self.assertAlmostEqual(e["sicher_entnahme"], 1000, delta=2)
        self.assertEqual(len(e["fan"]), 11)

    def test_mehr_entnahme_weniger_sicher(self):
        a = A.entnahmeplan(100000, 300, 25, 7, 18, pfade=300)
        b = A.entnahmeplan(100000, 800, 25, 7, 18, pfade=300)
        self.assertGreater(a["erfolg_wkt"], b["erfolg_wkt"])
        self.assertGreater(a["end_median"], b["end_median"])
        self.assertEqual(A.entnahme_ampel(a["erfolg_wkt"]), A.GRUEN)
        self.assertEqual(A.entnahme_ampel(b["erfolg_wkt"]), A.ROT)
        self.assertLess(b["sicher_entnahme"], 800)
        self.assertEqual(a, A.entnahmeplan(100000, 300, 25, 7, 18, pfade=300))          # fester Startwert
        spaeter = A.entnahmeplan(100000, 800, 25, 7, 18, start_jahre=10, pfade=300)
        self.assertGreater(spaeter["erfolg_wkt"], b["erfolg_wkt"])                      # erst wachsen lassen

    def test_dynamik_und_ungueltig(self):
        ohne = A.entnahmeplan(100000, 500, 20, 5, 0, pfade=20)
        mit = A.entnahmeplan(100000, 500, 20, 5, 0, dynamik_pa=3, pfade=20)
        self.assertLess(mit["end_median"], ohne["end_median"])
        self.assertEqual(A.entnahmeplan(0, 500, 20, 5, 10), {})
        self.assertEqual(A.entnahmeplan(1000, 5, 0, 5, 10), {})
        self.assertEqual(A.entnahmeplan("x", 5, 10, 5, 10), {})

    def test_hohe_rendite_laeuft_zum_ziel(self):
        konst = A.entnahmeplan(100000, 0, 30, 25, 0, pfade=10)
        fade = A.entnahmeplan(100000, 0, 30, 25, 0, pfade=10, ziel_pa=8)
        self.assertAlmostEqual(konst["rendite_mittel"], 25, delta=0.1)
        self.assertLess(fade["rendite_mittel"], 11)
        self.assertGreater(fade["rendite_mittel"], 8)
        self.assertLess(fade["end_median"], konst["end_median"] / 20)

    def test_liste_speichert_plan(self):
        d = A.eintrag_setzen(A.leer(), {"instrument_id": "1", "name": "X", "entnahme": {"aktiv": True, "kapital": 5,
                                                                                        "boese": 1}})
        self.assertEqual(d["eintraege"][0]["entnahme"], {"aktiv": True, "kapital": 5})


class WochenKorrelation(unittest.TestCase):
    def test_zeitversatz_taeglich_null_woechentlich_hoch(self):
        # Anlage folgt dem Vergleich mit einem Tag Versatz: taeglich kaum Gleichlauf, woechentlich deutlich
        import random
        rnd = random.Random(9)
        r = [rnd.gauss(0, 0.01) for _ in range(400)]
        basis = reihe_aus(r)
        anlage = reihe_aus([0.0] + r[:-1])
        v = A.vergleich(anlage, basis)
        self.assertLess(abs(v["korrelation_tag"]), 0.2)
        self.assertGreater(v["korrelation_woche"], 0.6)
        self.assertEqual(v["korrelation_basis"], "Wochen")
        self.assertEqual(v["korrelation"], v["korrelation_woche"])


class IndexVergleich(unittest.TestCase):
    def test_gemeinsamer_zeitraum(self):
        a = gleichmaessig(300, 0.30)
        idx = {"Index A": gleichmaessig(300, 0.10), "Index B": gleichmaessig(300, 0.40), "Leer": []}
        ix = A.index_vergleich(a, idx)
        self.assertEqual(ix["anzahl"], 2)
        self.assertEqual(ix["geschlagen"], 1)
        za, zb = ix["zeilen"]
        self.assertEqual(za["basis"], "gemeinsamer Zeitraum")
        self.assertEqual(za["ampel"], A.GRUEN)
        self.assertEqual(zb["ampel"], A.ROT)
        self.assertGreater(za["vorsprung"], 0)
        self.assertAlmostEqual(ix["vorsprung"], (za["vorsprung"] + zb["vorsprung"]) / 2, places=0)
        self.assertEqual(ix["anlage"][0][1], 100.0)
        self.assertAlmostEqual(za["kurve"][0][1], 100.0)

    def test_seit_erstellung_vor_der_kursreihe(self):
        import random
        rnd = random.Random(4)
        index = reihe_aus([0.0004 + rnd.gauss(0, 0.01) for _ in range(500)])     # ~2 Jahre Index
        anlage = [p for p in reihe_aus([0.002 + rnd.gauss(0, 0.012) for _ in range(500)], start=100.0)
                  if p[0] >= index[0][0] + datetime.timedelta(days=600)]       # Boersenkurse erst spaet
        e = A.seit_erstellung(anlage, index[0][0] + datetime.timedelta(days=10))
        ix = A.index_vergleich(anlage, {"Welt": index}, e)
        z = ix["zeilen"][0]
        self.assertEqual(z["basis"], "seit Erstellung p. a.")
        self.assertAlmostEqual(z["vorsprung"], e["pa"] - z["pa_index_erst"], places=0)
        self.assertEqual(ix["start"], e["datum"])
        self.assertEqual(ix["anlage"][0], (e["datum"], 100.0))
        bew = A.bewerten(A.kennzahlen(anlage), erst=e, ix=ix)
        k = next(x for x in bew["kriterien"] if x["schluessel"] == "index_vorsprung")
        self.assertEqual((k["wert"], k["quelle"]), (ix["vorsprung"], A.ERSTELLUNG))

    def test_ohne_indizes_kein_kriterium(self):
        a = gleichmaessig(100, 0.1)
        self.assertEqual(A.index_vergleich(a, {}), {})
        self.assertEqual(A.index_vergleich(a, {"X": gleichmaessig(10, 0.1)}), {})
        schl = [x["schluessel"] for x in A.bewerten(A.kennzahlen(a))["kriterien"]]
        self.assertNotIn("index_vorsprung", schl)


class MeinErgebnis(unittest.TestCase):
    def test_gewinn_und_vorsprung(self):
        a = gleichmaessig(600, 0.20)
        b = gleichmaessig(600, 0.05)
        kauf = a[100][0]
        e = A.mein_ergebnis(a, kauf, a[100][1], stueck=10, basis=b)
        self.assertGreater(e["perf"], 0)
        self.assertAlmostEqual(e["gewinn"], 10 * (a[-1][1] - a[100][1]), places=1)
        self.assertGreater(e["vorsprung"], 0)
        self.assertEqual(e["ampel"], A.GRUEN)

    def test_ohne_vergleich_und_fehler(self):
        a = gleichmaessig(100, -0.2)
        e = A.mein_ergebnis(a, a[0][0], a[0][1])
        self.assertEqual(e["ampel"], A.ROT)
        self.assertIsNone(e["perf_pa"])
        self.assertEqual(A.mein_ergebnis(a, a[-1][0] + datetime.timedelta(days=5), 10), {})
        self.assertEqual(A.mein_ergebnis(a, a[0][0], "x"), {})
        self.assertEqual(A.mein_ergebnis(a, a[0][0], 0), {})


class Liste(unittest.TestCase):
    def test_setzen_ersetzen_entfernen(self):
        d = A.eintrag_setzen(None, {"instrument_id": 5, "name": "A"})
        d = A.eintrag_setzen(d, {"instrument_id": "7", "name": "B"})
        d = A.eintrag_setzen(d, {"instrument_id": "5", "name": "A2", "notiz": "x" * 900})
        self.assertEqual([e["name"] for e in d["eintraege"]], ["A2", "B"])
        self.assertEqual(len(d["eintraege"][0]["notiz"]), 500)
        d = A.eintrag_entfernen(d, 7)
        self.assertEqual([e["instrument_id"] for e in d["eintraege"]], ["5"])

    def test_eingaben_merken(self):
        d = A.eintrag_setzen(A.leer(), {"instrument_id": "1", "name": "X"})
        d = A.eingaben_setzen(d, {"instrument_id": "7", "name": "Neu", "wkn": "LS9"},
                              {"kaufkurs": "120,5", "stueck": 3, "erstellung": "2025-05-15", "startindex": 100,
                               "entnahme": {"aktiv": True, "kapital": 5000, "x": 1}, "boese": 1})
        self.assertEqual(len(d["eintraege"]), 1)                            # Liste bleibt
        e = d["eingaben"]["7"]
        self.assertEqual((e["kaufkurs"], e["stueck"], e["erstellung"]), (None, 3.0, "2025-05-15"))
        self.assertEqual(e["entnahme"], {"aktiv": True, "kapital": 5000})
        self.assertNotIn("boese", e)
        self.assertEqual(d["zuletzt"]["instrument_id"], "7")
        d2 = A.eintrag_entfernen(A.eintrag_setzen(d, {"instrument_id": "2"}), "1")  # Eingaben ueberleben Listenpflege
        self.assertIn("7", d2["eingaben"])
        self.assertEqual(d2["zuletzt"]["name"], "Neu")
        self.assertEqual(A.bereinigen({"eingaben": "x", "zuletzt": {"name": "ohne id"}}), A.leer())

    def test_bereinigen_kaputt(self):
        self.assertEqual(A.bereinigen("x"), A.leer())
        self.assertEqual(A.bereinigen({"eintraege": [1, {"name": "ohne id"}]}), A.leer())

    def test_kurzfassung(self):
        a = gleichmaessig(500, 0.1)
        k = A.kennzahlen(a)
        z = A.kurzfassung(A.bewerten(k), k, a[-1][0])
        self.assertIn(z["ampel"], (A.GRUEN, A.GELB, A.ROT))
        self.assertTrue(math.isfinite(z["punkte"]))


def _ui_app():
    """Anlage-Check mit erfundenen Testkursen (keine Kursquelle, kein Speicher)."""
    import datetime as dt
    import random

    import streamlit as st

    import anlage_check_ui

    def roh(saat, mu, sigma, n=700):
        rnd = random.Random(saat)
        t = dt.datetime(2023, 1, 2, 18).timestamp() * 1000
        k, aus = 100.0, []
        for i in range(n):
            k *= 1 + rnd.gauss(mu, sigma)
            aus.append((t + i * 86400_000, k))
        return aus
    daten = {"1": roh(1, 0.002, 0.02), "2": roh(2, 0.0004, 0.01), "3": roh(3, 0.003, 0.015, n=70),
             "4": roh(4, 0.003, 0.015, n=70)}

    def historie(iid):
        if iid not in daten:
            raise LookupError("laedt")
        return daten[iid]
    st.session_state.setdefault("ac_anlage", {"instrument_id": "1", "name": "Test-wikifolio", "wkn": "LS9TST",
                                              "isin": "", "kategorie": "wikifolio"})
    anlage_check_ui.seite({"suche": lambda q: [], "historie": historie, "lesen": lambda p, d: d,
                           "aktualisiere": None, "pfad": "x", "speichern": False,
                           "vergleiche": {"Mein wikifolio": "2", "Fehlt": "9"},
                           "indizes": {"Welt (X)": "2", "Ohne Kurse (Y)": "9"},
                           "auflegung": lambda iid: {"datum": "2022-06-01", "kurs": 100.0} if iid == "3" else None,
                           "auflegung_speichern": lambda iid, d, k: st.session_state.__setitem__(
                               "test_gemerkt", (iid, str(d), k)) or True})


@unittest.skipUnless(OBERFLAECHE, "Streamlit fehlt")
class Oberflaeche(unittest.TestCase):
    def _lauf(self):
        at = AppTest.from_function(_ui_app, default_timeout=90)
        at.run()
        self.assertFalse(at.exception, at.exception)
        return at

    def test_pruefen_mit_vergleich(self):
        at = self._lauf()
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("ac-gesamt", html)
        self.assertIn("Passung zum Vergleich", html)
        self.assertGreaterEqual(len(at.dataframe), 3)      # Kriterien, Beimischung, Methodik ...

    def test_ohne_vergleich_und_speichern(self):
        at = self._lauf()
        at.selectbox(key="ac_basis").select(anlage_check_ui_ohne()).run()
        self.assertFalse(at.exception)
        self.assertNotIn("Passung zum Vergleich", " ".join(m.value for m in at.markdown))
        at.button(key="ac_speichern").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Gespeichert.", [s.value for s in at.success])
        self.assertEqual(len(at.session_state["ac_liste_lokal"]["eintraege"]), 1)

    def test_kurze_historie_prognose_und_erstellung(self):
        at = AppTest.from_function(_ui_app, default_timeout=90)
        at.session_state["ac_anlage"] = {"instrument_id": "3", "name": "Neu-wikifolio", "wkn": "LS9NEU",
                                         "isin": "", "kategorie": "wikifolio"}
        at.run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("ac-dash", html)
        self.assertIn("ac-tag", html)                         # Prognose-/Erstellungs-Marken im Dashboard
        self.assertIn("Seit Erstellung", html)                # vorbelegt aus h["auflegung"]
        self.assertIn("Kursprognose", " ".join(str(c.proto) for c in at.get("plotly_chart")))
        self.assertNotIn("– %", html)
        self.assertEqual(str(at.date_input(key="ac_ed_3").value), "2022-06-01")

    def test_indizes(self):
        at = self._lauf()
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("schlägt", html)
        self.assertIn("Vorsprung zu großen Indizes", html)
        self.assertIn("Im Vergleich zu den großen Indizes", html)
        self.assertIn("Vs. große Indizes", html)
        self.assertIn("Prognose 1 J. (monatsbasiert)", html)
        self.assertIn("Prognose p. a. (vorsichtig)", html)
        self.assertTrue(any("Noch ohne Kurse: Ohne Kurse (Y)" in c.value for c in at.caption))
        self.assertIn("Kursprognose", " ".join(str(c.proto) for c in at.get("plotly_chart")))

    def test_ohne_erstellungsdatum_hinweis_und_merken(self):
        import datetime as dt
        at = AppTest.from_function(_ui_app, default_timeout=90)
        at.session_state["ac_anlage"] = {"instrument_id": "4", "name": "Ohne-Datum", "wkn": "LS9OHN",
                                         "isin": "", "kategorie": "wikifolio"}
        at.run()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("Erstellungsdatum fehlt" in w.value for w in at.warning))
        at.date_input(key="ac_ed_4").set_value(dt.date(2022, 1, 3)).run()
        self.assertFalse(any("Erstellungsdatum fehlt" in w.value for w in at.warning))
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("seit Erstellung", html)
        at.button(key="ac_merken_4").click().run()
        self.assertEqual(at.session_state["test_gemerkt"], ("4", "2022-01-03", 100.0))

    def test_entnahmeplan(self):
        at = self._lauf()
        at.toggle(key="ac_en_an_1").set_value(True).run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("Plan hält bis zum Ende", html)
        self.assertIn("Sichere Entnahme", html)
        self.assertIn("simulierte Verl", " ".join(str(c.proto) for c in at.get("plotly_chart")))
        at.button(key="ac_speichern").click().run()
        self.assertEqual(at.session_state["ac_liste_lokal"]["eintraege"][0]["entnahme"]["entnahme"], 500.0)

    def test_eingaben_bleiben_gespeichert(self):
        at = self._lauf()
        self.assertNotIn("eingaben", at.session_state["ac_liste_lokal"] if "ac_liste_lokal" in at.session_state
                         else {})                                           # erster Lauf: nichts schreiben
        at.number_input(key="ac_kk_1").set_value(123.45).run()
        at.number_input(key="ac_st_1").set_value(2.0).run()
        self.assertFalse(at.exception, at.exception)
        gemerkt = at.session_state["ac_liste_lokal"]["eingaben"]["1"]
        self.assertEqual((gemerkt["kaufkurs"], gemerkt["stueck"]), (123.45, 2.0))
        # neue Sitzung mit demselben Speicher: Anlage und Eingaben sind wieder da
        speicher = at.session_state["ac_liste_lokal"]
        neu = AppTest.from_function(_ui_app, default_timeout=90)
        neu.session_state["ac_liste_lokal"] = speicher
        neu.session_state["ac_anlage"] = None
        neu.run()
        self.assertFalse(neu.exception, neu.exception)
        self.assertEqual(neu.number_input(key="ac_kk_1").value, 123.45)
        self.assertEqual(neu.number_input(key="ac_st_1").value, 2.0)

    def test_fehlende_kurse(self):
        at = self._lauf()
        at.selectbox(key="ac_basis").select("Fehlt").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("geladen" in c.value for c in at.caption))


def anlage_check_ui_ohne():
    import anlage_check_ui
    return anlage_check_ui.OHNE


if __name__ == "__main__":
    unittest.main()
