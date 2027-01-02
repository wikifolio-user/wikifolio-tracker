"""Tests fuer die Dividenden-Buchung des KI_Invest_System (wiki_dividenden) - ohne Netz."""
import datetime
import unittest

import wiki_dividenden as WD
import wiki_idee as WI

D = datetime.date


def _ts(d):
    return int(datetime.datetime.combine(d, datetime.time(8), datetime.timezone.utc).timestamp())


class _R:
    def __init__(self, daten, status=200):
        self._d, self.status_code = daten, status

    def json(self):
        return self._d


def fake_get(divs, waehrung=None, fx=None, suche=None, fehler=()):
    """divs: {symbol: [(ex, betrag)]}, waehrung: {symbol: code}, fx: {code: kurs je Euro}, suche: {isin: symbol}"""
    waehrung, fx, suche = waehrung or {}, fx or {}, suche or {}

    def get(url, params=None, headers=None, timeout=None):
        if "/v1/finance/search" in url:
            s = suche.get(params["q"])
            return _R({"quotes": [{"symbol": s, "quoteType": "ETF"}] if s else []})
        sym = url.split("/chart/")[1]
        if sym in fehler:
            raise ConnectionError()
        if sym.startswith("EUR") and sym.endswith("=X"):
            k = fx[sym[3:6]]
            tage = [D(2026, 1, 1) + datetime.timedelta(days=i) for i in range(400)]
            return _R({"chart": {"result": [{"meta": {}, "timestamp": [_ts(t) for t in tage],
                                             "indicators": {"quote": [{"close": [k] * len(tage)}]}}]}})
        ev = {str(_ts(ex)): {"amount": b, "date": _ts(ex)} for ex, b in divs.get(sym, [])}
        return _R({"chart": {"result": [{"meta": {"currency": waehrung.get(sym, "EUR"), "gmtoffset": 0},
                                         "timestamp": [], "events": {"dividends": ev},
                                         "indicators": {"quote": [{"close": []}]}}]}})
    return get


def depot():
    """Start 01.03., Umschichtung 01.06. (SAP 10 -> 20 Stueck, AAPL neu 5, ULVR raus), heute: SAP 20, AAPL 5."""
    return {"start": "2026-03-01", "startkapital": 100000, "kasse": 100.0, "wert": 100000.0,
            "positionen": {
                "SAP.DE": {"id": "SAP.DE", "art": "aktie", "name": "SAP", "ticker": "SAP.DE", "stueck": 20},
                "AAPL": {"id": "AAPL", "art": "aktie", "name": "Apple", "ticker": "AAPL", "stueck": 5},
                "E1": {"id": "E1", "art": "etf", "name": "Welt-ETF", "ticker": "", "isin": "IE00TEST", "stueck": 10}},
            "laeufe": [
                {"datum": "2026-03-01", "zeit": "2026-03-01T10:00", "auftraege": [
                    {"aktion": "Neu", "id": "SAP.DE", "name": "SAP", "art": "aktie", "vorher": 0, "nachher": 10},
                    {"aktion": "Neu", "id": "ULVR.L", "name": "Unilever", "art": "aktie", "vorher": 0, "nachher": 30},
                    {"aktion": "Neu", "id": "E1", "name": "Welt-ETF", "art": "etf", "isin": "IE00TEST", "vorher": 0,
                     "nachher": 10}]},
                {"datum": "2026-06-01", "zeit": "2026-06-01T10:00", "auftraege": [
                    {"aktion": "Raus", "id": "ULVR.L", "name": "Unilever", "art": "aktie", "vorher": 30, "nachher": 0},
                    {"aktion": "Kauf", "id": "SAP.DE", "name": "SAP", "art": "aktie", "vorher": 10, "nachher": 20},
                    {"aktion": "Neu", "id": "AAPL", "name": "Apple", "art": "aktie", "vorher": 0, "nachher": 5},
                    {"aktion": "Korrektur", "id": "_kasse", "name": "Kasse", "art": "kasse", "vorher": 1,
                     "nachher": 2}]}]}


class Bestand(unittest.TestCase):
    def test_stueck_vor_ex_tag(self):
        d = depot()
        self.assertEqual(WD.stueck_vor(d, "SAP.DE", D(2026, 5, 6)), 10)    # vor der Umschichtung
        self.assertEqual(WD.stueck_vor(d, "SAP.DE", D(2026, 6, 1)), 10)    # Kauf am Ex-Tag zaehlt nicht
        self.assertEqual(WD.stueck_vor(d, "SAP.DE", D(2026, 6, 2)), 20)
        self.assertEqual(WD.stueck_vor(d, "ULVR.L", D(2026, 5, 14)), 30)   # inzwischen verkauft
        self.assertEqual(WD.stueck_vor(d, "ULVR.L", D(2026, 8, 6)), 0)
        self.assertEqual(WD.stueck_vor(d, "AAPL", D(2026, 5, 11)), 0)      # erst spaeter gekauft
        self.assertEqual(WD.stueck_vor(d, "SAP.DE", D(2026, 3, 1)), 0)     # Starttag = Kauftag

    def test_zeitraum(self):
        d = depot()
        self.assertEqual(WD.zeitraum(d, D(2026, 12, 31)), (D(2026, 2, 28), D(2026, 12, 30)))
        d["dividenden_bis"] = "2026-12-30"
        self.assertEqual(WD.zeitraum(d, D(2026, 12, 31)), (D(2026, 12, 30), D(2026, 12, 30)))

    def test_werte_im_zeitraum_mit_verkauften(self):
        w = WD.werte_im_zeitraum(depot(), D(2026, 2, 28))
        self.assertEqual(set(w), {"SAP.DE", "AAPL", "E1", "ULVR.L"})     # ohne "_kasse"


class Pruefen(unittest.TestCase):
    def get(self):
        return fake_get({"SAP.DE": [(D(2026, 5, 6), 2.5)], "AAPL": [(D(2026, 5, 11), 0.26), (D(2026, 8, 10), 0.27)],
                         "ULVR.L": [(D(2026, 5, 14), 40.0), (D(2026, 8, 6), 40.0)], "ETF1.DE": [(D(2026, 6, 18), 0.5)]},
                        {"AAPL": "USD", "ULVR.L": "GBp"}, {"USD": 1.25, "GBP": 0.8}, {"IE00TEST": "ETF1.DE"})

    def test_pruefen_betraege(self):
        erg = WD.pruefen(depot(), D(2026, 12, 31), self.get(), parallel=1)
        z = {(x["id"], x["ex"]): x for x in erg["zeilen"]}
        self.assertEqual(z[("SAP.DE", "2026-05-06")]["betrag"], 25.0)              # 10 x 2,50 €
        self.assertEqual(z[("AAPL", "2026-08-10")]["betrag"], round(5 * 0.27 / 1.25, 2))
        self.assertNotIn(("AAPL", "2026-05-11"), z)                               # noch nicht gehalten
        self.assertEqual(z[("ULVR.L", "2026-05-14")]["betrag"], round(30 * 40 / 100 / 0.8, 2))   # Pence -> GBP -> €
        self.assertNotIn(("ULVR.L", "2026-08-06"), z)                             # schon verkauft
        self.assertEqual(z[("E1", "2026-06-18")]["betrag"], 5.0)                  # ETF ueber die ISIN
        self.assertEqual(erg["fehlend"], [])

    def test_abzug_und_fehler(self):
        get = fake_get({"SAP.DE": [(D(2026, 5, 6), 2.5)]}, fehler=("AAPL",))
        erg = WD.pruefen(depot(), D(2026, 12, 31), get, abzug_pct=25, parallel=2)
        sap = next(x for x in erg["zeilen"] if x["id"] == "SAP.DE")
        self.assertEqual((sap["brutto"], sap["betrag"]), (25.0, 18.75))
        gruende = {f["id"]: f["grund"] for f in erg["fehlend"]}
        self.assertEqual(gruende["AAPL"], "ConnectionError")
        self.assertEqual(gruende["E1"], "nicht gefunden")


class Luecke(unittest.TestCase):
    def test_gekuerzter_verlauf_meldet_luecke(self):
        d = depot()
        self.assertIsNone(WD.verlauf_luecke(d, D(2026, 2, 28)))                     # 2 Laeufe, nichts gekuerzt
        d["laeufe"] = [{"datum": f"2026-{m:02d}-{t:02d}", "auftraege": []} for m in range(4, 9) for t in (1, 5, 9, 13, 17, 21)]
        self.assertEqual(WD.verlauf_luecke(d, D(2026, 2, 28)), D(2026, 4, 1))
        self.assertIsNone(WD.verlauf_luecke(d, D(2026, 5, 1)))                      # Zeitraum beginnt danach


class Splits(unittest.TestCase):
    def test_dividende_vor_split_zurueckgerechnet(self):
        ex, split = D(2026, 3, 5), D(2026, 6, 10)

        def get(url, params=None, headers=None, timeout=None):
            self.assertIn("splits", params["events"])
            return _R({"chart": {"result": [{"meta": {"currency": "USD", "gmtoffset": 0}, "events": {
                "dividends": {"1": {"amount": 0.004, "date": _ts(ex)}, "2": {"amount": 0.01, "date": _ts(D(2026, 9, 1))}},
                "splits": {"3": {"numerator": 10, "denominator": 1, "date": _ts(split)}}}}]}})
        liste, w, f = WD.dividenden("NVDA", D(2026, 1, 1), D(2026, 12, 30), get)
        self.assertEqual(f, None)
        self.assertAlmostEqual(liste[0][1], 0.04)            # vor dem Split: echter Betrag je alter Aktie
        self.assertAlmostEqual(liste[1][1], 0.01)            # nach dem Split: unveraendert


class Buchen(unittest.TestCase):
    def test_buchen_und_doppelt_verhindern(self):
        d = depot()
        erg = WD.pruefen(d, D(2026, 12, 31), Pruefen().get(), parallel=1)
        basis = WI.signatur(d)
        zeilen = [dict(z) for z in erg["zeilen"]] + [{"id": "X", "name": "von Hand", "betrag": 3.0}]
        neu = WD.buchen(d, erg, zeilen, basis, WI.signatur, "2026-12-31T10:00")
        summe = round(sum(z["betrag"] for z in zeilen), 2)
        self.assertAlmostEqual(neu["kasse"], round(100 + summe, 2))
        self.assertAlmostEqual(neu["wert"], round(100000 + summe, 2))
        self.assertEqual(neu["dividenden_bis"], "2026-12-30")
        self.assertEqual(neu["dividenden"][-1]["summe"], summe)
        self.assertEqual(neu["vorher"]["kasse"], 100.0)                           # rueckgaengig moeglich
        self.assertEqual(WI.rueckgaengig(neu)["kasse"], 100.0)
        # gleich danach erneut pruefen: nichts mehr offen
        self.assertEqual(WD.pruefen(neu, D(2026, 12, 31), Pruefen().get(), parallel=1)["zeilen"], [])
        # Stand inzwischen geaendert -> keine Buchung
        self.assertIsNone(WD.buchen(dict(d, wert=1.0), erg, zeilen, basis, WI.signatur, "x"))
        self.assertEqual(WD.summe_gebucht(neu), summe)

    def test_null_betraege_zaehlen_nicht(self):
        d = depot()
        erg = {"von": D(2026, 2, 28), "bis": D(2026, 12, 30)}
        neu = WD.buchen(d, erg, [{"id": "A", "betrag": 0}, {"id": "B", "betrag": None}], WI.signatur(d),
                        WI.signatur, "t")
        self.assertEqual((neu["kasse"], neu["dividenden"][-1]["zeilen"]), (100.0, []))
        self.assertEqual(neu["dividenden_bis"], "2026-12-30")


if __name__ == "__main__":
    unittest.main()
