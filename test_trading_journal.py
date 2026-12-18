"""Tests fuer trading_journal.py (Rechenkern) - ohne Streamlit, ohne Netz."""
import datetime
import importlib.util
import unittest

import trading_journal as J


def trade(**kw):
    roh = {"datum": "2026-12-14", "zeit": "15:40", "instrument": "NQ", "markt": "Futures", "richtung": "long",
           "entry": 100.0, "stop": 90.0, "ziel": 130.0, "exit": 120.0, "menge": 2, "punktwert": 5.0, "gebuehren": 4.0}
    roh.update(kw)
    return J.normalisieren(roh)


class Hilfen(unittest.TestCase):
    def test_zahl(self):
        self.assertEqual(J.zahl("1.234,56"), 1234.56)
        self.assertEqual(J.zahl("1.085"), 1.085)
        self.assertEqual(J.zahl("−12,30 €"), -12.3)
        self.assertEqual(J.zahl("1,234.5"), 1234.5)
        self.assertIsNone(J.zahl("abc"))
        self.assertIsNone(J.zahl(float("nan")))
        self.assertIsNone(J.zahl(True))

    def test_datum_zeit(self):
        self.assertEqual(J.datum("15.12.2026"), "2026-12-15")
        self.assertEqual(J.datum("2026-12-15 09:30"), "2026-12-15")
        self.assertEqual(J.datum(datetime.datetime(2026, 1, 2, 9)), "2026-01-02")
        self.assertIsNone(J.datum("31.02.2026"))
        self.assertEqual(J.uhrzeit("9:05"), "09:05")
        self.assertEqual(J.uhrzeit("25:00"), "")

    def test_session_richtung(self):
        self.assertEqual(J.session_aus_zeit("08:59"), "Asia")
        self.assertEqual(J.session_aus_zeit("09:00"), "London")
        self.assertEqual(J.session_aus_zeit("15:30"), "New York")
        self.assertEqual(J.session_aus_zeit("23:00"), "Asia")
        self.assertEqual(J.richtung("Sell"), "short")
        self.assertEqual(J.richtung("Kauf"), "long")
        self.assertIsNone(J.richtung("?"))


class Berechnung(unittest.TestCase):
    def test_abgeleitet_long(self):
        d = J.abgeleitet(trade(), kapital=10000)
        self.assertEqual(d["brutto"], 200.0)            # (120-100) x 2 x 5
        self.assertEqual(d["netto"], 196.0)             # - 4 Gebuehren
        self.assertEqual(d["risiko"], 100.0)            # |100-90| x 2 x 5
        self.assertEqual(d["risiko_pct"], 1.0)
        self.assertEqual(d["crv"], 3.0)                 # 30 / 10
        self.assertEqual(d["r"], 1.96)
        self.assertEqual(d["pnl_pct"], 1.96)
        self.assertEqual(d["session_eff"], "New York")

    def test_abgeleitet_short_und_direkt(self):
        d = J.abgeleitet(trade(richtung="short", stop=110.0, ziel=80.0, exit=95.0))
        self.assertEqual(d["brutto"], 50.0)
        self.assertIsNone(d["pnl_pct"])                 # ohne Kapital keine Prozente
        d = J.abgeleitet(trade(pnl_eur=-75.5, gebuehren=1.5, risiko_eur=50))
        self.assertEqual((d["brutto"], d["netto"], d["risiko"], d["r"]), (-75.5, -77.0, 50.0, -1.54))

    def test_pruefen(self):
        f, h = J.pruefen(J.normalisieren({"datum": "x", "richtung": "?"}))
        self.assertEqual(len(f), 4)
        f, h = J.pruefen(trade(stop=105.0))
        self.assertEqual(f, [])
        self.assertTrue(any("Stop-Loss" in x for x in h))
        f, _ = J.pruefen(trade(schluss_datum="2026-12-01"))
        self.assertTrue(any("Schluss-Datum" in x for x in f))

    def test_kennzahlen(self):
        ts = [trade(datum="2026-12-01", exit=120.0),                    # +196
              trade(datum="2026-12-02", exit=95.0),                     # -50-4 = -54
              trade(datum="2026-12-02", zeit="16:00", exit=85.0),       # -150-4 = -154
              trade(datum="2026-12-03", exit=110.0, regeln_ok=False)]   # +96
        k = J.kennzahlen(ts, kapital=10000)
        self.assertEqual((k["anzahl"], k["gewinner"], k["verlierer"]), (4, 2, 2))
        self.assertEqual(k["netto"], 84.0)
        self.assertEqual(k["gebuehren"], 16.0)
        self.assertEqual(k["brutto"], 100.0)
        self.assertEqual(k["winrate"], 50.0)
        self.assertEqual(k["profit_factor"], round(292 / 208, 2))
        self.assertEqual((k["avg_gewinn"], k["avg_verlust"]), (146.0, -104.0))
        self.assertEqual(k["rr"], round(146 / 104, 2))
        self.assertEqual(k["groesster_gewinn"]["netto"], 196.0)
        self.assertEqual(k["groesster_verlust"]["netto"], -154.0)
        self.assertEqual(k["dd"]["max_eur"], 208.0)                    # 10196 -> 9988
        self.assertAlmostEqual(k["dd"]["max_pct"], 208 / 10196 * 100, places=2)
        self.assertEqual(k["dd"]["phase"]["beginn"], "2026-12-01")
        self.assertIsNone(k["dd"]["phase"]["ende"])                    # neues Hoch noch nicht erreicht
        self.assertEqual(k["regelquote"], 0.0)
        self.assertEqual(k["tage"], 3)
        self.assertEqual(k["rendite_pct"], 0.84)

    def test_kennzahlen_leer_und_nur_gewinne(self):
        k = J.kennzahlen([])
        self.assertEqual((k["anzahl"], k["netto"], k["winrate"], k["profit_factor"]), (0, 0, None, None))
        k = J.kennzahlen([trade()])
        self.assertEqual(k["profit_factor"], float("inf"))

    def test_drawdown_erholt(self):
        dd = J.drawdown([("2026-01-01", 100), ("2026-01-02", -50), ("2026-01-05", -30), ("2026-01-09", 200)], 1000)
        self.assertEqual(dd["max_eur"], 80)
        self.assertEqual(dd["phase"], {"beginn": "2026-01-01", "tief": "2026-01-05", "tiefe": 80, "ende": "2026-01-09",
                                       "tage": 8})

    def test_tage_und_perioden(self):
        ts = [trade(datum="2026-12-14", setup="ORB"), trade(datum="2026-12-14", exit=95.0, setup="VWAP"),
              trade(datum="2026-12-01"), trade(datum="2025-12-31")]
        td = J.tage(ts)
        self.assertEqual(td["2026-12-14"]["anzahl"], 2)
        self.assertEqual(td["2026-12-14"]["winrate"], 50)
        self.assertEqual(td["2026-12-14"]["setups"], ["ORB", "VWAP"])
        p = J.perioden(ts, "2026-12-15")
        self.assertEqual(p["tag"]["anzahl"], 0)
        self.assertEqual(p["woche"]["netto"], 142.0)
        self.assertEqual(p["monat"]["anzahl"], 3)
        self.assertEqual(p["jahr"]["anzahl"], 3)
        self.assertEqual(J.summe_zeitraum(td, "2026-12-01", "2026-12-31")["anzahl"], 3)
        self.assertEqual(J.tagesreihe(ts)[-1][2], round(196 * 3 - 54, 2))

    def test_handelstag_schliessung(self):
        t = trade(datum="2026-12-14", schluss_datum="2026-12-16")
        self.assertEqual(J.handelstag(t), "2026-12-14")
        self.assertEqual(J.handelstag(t, "schliessung"), "2026-12-16")
        self.assertEqual(list(J.tage([t], tag_nach="schliessung")), ["2026-12-16"])

    def test_monatsraster(self):
        w = J.monatsraster(2026, 12)
        self.assertEqual(w[0][0], None)                                 # 1.12.2026 ist ein Dienstag
        self.assertEqual(w[0][1], datetime.date(2026, 12, 1))
        self.assertEqual(sum(1 for woche in w for d in woche if d), 31)
        self.assertEqual(J.farbe_tag(None), "leer")
        self.assertEqual(J.farbe_tag(0), "neutral")


class Bestand(unittest.TestCase):
    def test_speichern_bearbeiten_doppelt(self):
        d = J.leer()
        d, t, f, _ = J.speichern_trade(d, {"datum": "14.12.2026", "instrument": "DAX", "richtung": "long",
                                           "pnl_eur": "120,50"})
        self.assertEqual(f, [])
        self.assertEqual(len(d["trades"]), 1)
        d2, _, f, _ = J.speichern_trade(d, {"datum": "14.12.2026", "instrument": "DAX", "richtung": "long",
                                            "pnl_eur": "120,50"})
        self.assertTrue(f and "bereits" in f[0])
        d, t2, f, _ = J.speichern_trade(d, {"id": t["id"], "notizen": "nachgetragen"})
        self.assertEqual(f, [])
        self.assertEqual(len(d["trades"]), 1)
        self.assertEqual((t2["notizen"], t2["pnl_eur"], t2["erstellt"]), ("nachgetragen", 120.5, t["erstellt"]))
        d = J.loeschen(d, [t["id"]])
        self.assertEqual(d["trades"], [])

    def test_bereinigen_und_einstellungen(self):
        d = J.bereinigen({"einstellungen": {"kapital": "10.000", "tag_nach": "x", "fremd": 1},
                          "trades": [{"id": "a"}, {"id": "a"}, "kaputt", {"x": 1}]})
        self.assertEqual(len(d["trades"]), 1)
        self.assertEqual(d["einstellungen"]["kapital"], 10.0)            # einzelner Punkt = Dezimalpunkt
        self.assertEqual(d["einstellungen"]["tag_nach"], "eroeffnung")
        self.assertNotIn("fremd", d["einstellungen"])
        self.assertEqual(J.bereinigen(None)["trades"], [])

    def test_filtern(self):
        ts = [trade(datum="2026-12-01", setup="ORB", notizen="zu früh"), trade(datum="2026-12-10", instrument="ES"),
              trade(datum="2026-12-20", richtung="short", stop=110.0, ziel=80.0)]
        self.assertEqual(len(J.filtern(ts, "2026-12-05", "2026-12-31")), 2)
        self.assertEqual(len(J.filtern(ts, instrument=["ES"])), 1)
        self.assertEqual(len(J.filtern(ts, setup=["–"])), 2)
        self.assertEqual(len(J.filtern(ts, richtung_="short")), 1)
        self.assertEqual(len(J.filtern(ts, suche="FRÜH")), 1)
        self.assertEqual(len(J.filtern(ts, session=["New York"])), 3)


class Import(unittest.TestCase):
    CSV = ("Datum;Uhrzeit;Instrument;Richtung;Entry;Stop-Loss;Exit;Positionsgröße;Gebühren €;Setup;Spalte X\n"
           "14.12.2026;15:40;NQ;Long;21.500,25;21.480,00;21.530,75;1;2,50;ORB;egal\n"
           "14.12.2026;15:40;NQ;Long;21.500,25;21.480,00;21.530,75;1;2,50;ORB;egal\n"
           "15.12.2026;10:00;DAX;Short;24000;24050;23950;2;3;;\n"
           "kaputt;;;;;;;;;;\n").encode("cp1252")

    def test_csv_import(self):
        koepfe, zeilen = J.tabelle_lesen(self.CSV, "trades.csv")
        r = J.importieren(J.leer(), koepfe, zeilen)
        self.assertEqual(len(r["neu"]), 2)
        self.assertEqual(r["doppelt"], 1)
        self.assertEqual(r["fehler"][0][0], 5)
        self.assertTrue(any("Spalte X" in h for h in r["hinweise"]))
        t = r["neu"][0]
        self.assertEqual((t["datum"], t["entry"], t["gebuehren"], t["setup"]), ("2026-12-14", 21500.25, 2.5, "ORB"))
        self.assertEqual(J.abgeleitet(t)["netto"], 28.0)
        d = J.uebernehmen(J.leer(), r["neu"])
        r2 = J.importieren(d, koepfe, zeilen)
        self.assertEqual((len(r2["neu"]), r2["doppelt"]), (0, 3))

    @unittest.skipIf(importlib.util.find_spec("openpyxl") is None, "openpyxl fehlt")
    def test_excel_import_und_export(self):
        import pandas as pd
        import io
        d = J.uebernehmen(J.leer(), [trade(), trade(datum="2026-12-15", exit=95.0, regeln_verletzt="Kein Rache-Trade")])
        zeilen = J.export_zeilen(d["trades"], 10000)
        self.assertEqual(zeilen[0]["G/V netto €"], 196.0)
        self.assertEqual(zeilen[1]["Regelkonform"], "nein")
        puffer = io.BytesIO()
        pd.DataFrame(zeilen).to_excel(puffer, index=False)
        koepfe, z = J.tabelle_lesen(puffer.getvalue(), "export.xlsx")
        r = J.importieren(J.leer(), koepfe, z)
        self.assertEqual(len(r["neu"]), 2)
        self.assertEqual(r["neu"][1]["regeln_verletzt"], ["Kein Rache-Trade"])
        self.assertEqual(J.importieren(d, koepfe, z)["doppelt"], 2)

    def test_pflichtspalten(self):
        with self.assertRaises(ValueError):
            J.importieren(J.leer(), ["Datum", "Preis"], [])
        with self.assertRaises(ValueError):
            J.tabelle_lesen(b"", "x.csv")


class Analysen(unittest.TestCase):
    def setUp(self):
        # 3 Trades im Dezember (2 Tage), 1 im November; netto: +196, -54, +96, +46
        self.ts = [trade(datum="2026-12-14", zeit="15:40", setup="ORB"),
                   trade(datum="2026-12-14", zeit="09:15", exit=95.0, setup="VWAP", richtung="long"),
                   trade(datum="2026-12-16", zeit="16:05", exit=110.0, setup="ORB", instrument="ES"),
                   trade(datum="2026-11-30", zeit="15:00", exit=105.0, setup="ORB", richtung="short",
                         entry=110.0, stop=120.0, ziel=90.0)]

    def test_perioden_grenzen_und_schritte(self):
        d = datetime.date(2026, 12, 16)
        self.assertEqual(J.periode_grenzen("woche", d), (datetime.date(2026, 12, 14), datetime.date(2026, 12, 20)))
        self.assertEqual(J.periode_grenzen("monat", "2026-02-10"),
                         (datetime.date(2026, 2, 1), datetime.date(2026, 2, 28)))
        self.assertEqual(J.periode_grenzen("monat", d)[1], datetime.date(2026, 12, 31))
        self.assertEqual(J.periode_grenzen("jahr", d), (datetime.date(2026, 1, 1), datetime.date(2026, 12, 31)))
        self.assertEqual(J.periode_verschieben("monat", "2026-03-31", -1), datetime.date(2026, 2, 28))
        self.assertEqual(J.periode_verschieben("monat", "2026-12-05", 1), datetime.date(2027, 1, 5))
        self.assertEqual(J.periode_verschieben("monat", "2026-01-05", -1), datetime.date(2025, 12, 5))
        self.assertEqual(J.periode_verschieben("jahr", "2028-02-29", 1), datetime.date(2029, 2, 28))
        self.assertEqual(J.periode_verschieben("woche", d, -1), datetime.date(2026, 12, 9))
        self.assertEqual(J.periode_schluessel("woche", "2026-12-31"), "2026-W53")
        self.assertEqual(J.periode_schluessel("woche", "2027-01-01"), "2026-W53")
        self.assertEqual(J.periode_schluessel("monat", d), "2026-12")

    def test_periodenvergleich(self):
        v = J.periodenvergleich(self.ts, "monat", "2026-12-20")
        self.assertEqual((v["von"], v["bis"], v["vvon"], v["vbis"]),
                         ("2026-12-01", "2026-12-31", "2026-11-01", "2026-11-30"))
        self.assertEqual((v["jetzt"]["netto"], v["vorher"]["netto"], v["diff"]["netto"]), (238.0, 46.0, 192.0))
        self.assertEqual((v["jetzt"]["anzahl"], v["diff"]["anzahl"]), (3, 2))
        self.assertIsNone(v["diff"]["profit_factor"])                    # Vormonat ohne Verlust -> PF unendlich
        w = J.periodenvergleich(self.ts, "woche", "2026-12-16")
        self.assertEqual((w["vvon"], w["vbis"], w["vorher"]["netto"]), ("2026-12-07", "2026-12-13", 0))

    def test_periodenliste(self):
        m = J.periodenliste(self.ts, "monat", kapital=10000.0)
        self.assertEqual([x["schluessel"] for x in m], ["2026-12", "2026-11"])
        self.assertEqual((m[0]["netto"], m[0]["handelstage"], m[0]["rendite_pct"]), (238.0, 2, 2.38))
        self.assertEqual(m[0]["bester_tag"], ("2026-12-14", 142.0))
        self.assertEqual(m[0]["schlechtester_tag"], ("2026-12-16", 96.0))
        self.assertEqual((m[0]["winrate"], m[0]["profit_factor"]), (66.7, 5.41))
        tage_ = J.periodenliste(self.ts, "tag")
        self.assertEqual(len(tage_), 3)
        self.assertNotIn("bester_tag", tage_[0])

    def test_aufschluesseln(self):
        a = {w["gruppe"]: w for w in J.aufschluesseln(self.ts, "setup")}
        self.assertEqual((a["ORB"]["anzahl"], a["ORB"]["netto"], a["VWAP"]["netto"]), (3, 338.0, -54.0))
        self.assertEqual(a["ORB"]["anteil"], 75.0)
        wt = J.aufschluesseln(self.ts, "wochentag")
        self.assertEqual([w["gruppe"] for w in wt], ["Montag", "Mittwoch"])   # 30.11. und 14.12. sind Montage
        self.assertEqual(wt[0]["anzahl"], 3)
        st_ = J.aufschluesseln(self.ts + [trade(zeit="")], "stunde")
        self.assertEqual([w["gruppe"] for w in st_], ["09:00–09:59", "15:00–15:59", "16:00–16:59",
                                                       "– ohne Angabe –"])
        self.assertEqual(st_[1]["anzahl"], 2)
        rl = {w["gruppe"]: w["netto"] for w in J.aufschluesseln(self.ts, "richtung")}
        self.assertEqual(rl, {"Long": 238.0, "Short": 46.0})
        se = {w["gruppe"]: w["anzahl"] for w in J.aufschluesseln(self.ts, "session")}
        self.assertEqual(se, {"New York": 3, "London": 1})

    def test_entwicklung(self):
        r = J.entwicklung(self.ts, kapital=1000.0, fenster=2)
        self.assertEqual([x["tag"] for x in r], ["2026-11-30", "2026-12-14", "2026-12-14", "2026-12-16"])
        self.assertEqual([x["netto"] for x in r], [46.0, -54.0, 196.0, 96.0])   # 09:15 vor 15:40
        self.assertEqual([x["kumuliert"] for x in r], [46.0, -8.0, 188.0, 284.0])
        self.assertEqual([x["drawdown"] for x in r], [0.0, -54.0, 0.0, 0.0])
        self.assertEqual(r[1]["drawdown_pct"], round(-54 / 1046 * 100, 2))
        self.assertEqual([x["winrate"] for x in r], [100.0, 50.0, 66.7, 75.0])
        self.assertEqual(r[3]["profit_factor"], round(338 / 54, 2))
        self.assertEqual([x["winrate_gleitend"] for x in r], [None, 50.0, 50.0, 100.0])
        self.assertIsNone(r[3]["pf_gleitend"])                         # letzte 2 ohne Verlust
        self.assertEqual(J.entwicklung([]), [])


class Etappe3(unittest.TestCase):
    def setUp(self):
        self.e = J.einstellungen({"einstellungen": {"kapital": 10000.0, "tageslimit": 100.0, "setups": ["ORB"],
                                                    "max_trades_tag": 2}})

    def test_kurve_und_note(self):
        self.assertEqual(J._kurve(1.5, J.VERHAELTNIS_KURVE), 60.0)
        self.assertEqual(J._kurve(0.2, J.VERHAELTNIS_KURVE), 0.0)
        self.assertEqual(J._kurve(5, J.VERHAELTNIS_KURVE), 100.0)
        self.assertEqual([J.score_note(x) for x in (85, 70, 55, 10, None)],
                         ["Sehr gut", "Gut", "Ausbaufähig", "Schwach", "–"])

    def test_einstellungen_gewichte(self):
        e = J.einstellungen({"einstellungen": {"score_gewichte": {"regeln": "50", "pf": -3, "crv": 500}}})
        self.assertEqual((e["score_gewichte"]["regeln"], e["score_gewichte"]["pf"], e["score_gewichte"]["crv"],
                          e["score_gewichte"]["risiko"]), (50.0, 0.0, 100.0, 15.0))
        self.assertEqual((e["max_risiko_pct"], e["max_trades_tag"]), (1.0, 0))

    def test_score_faktoren(self):
        # Risiko je Trade: |100-90| * 2 * 5 = 100 € = 1 % von 10.000
        ts = [trade(datum="2026-12-14", regeln_ok=True, setup="ORB", emotion_einstieg="Ruhig"),      # +196
              trade(datum="2026-12-14", zeit="16:00", exit=80.0, regeln_ok=False, setup="ORB",
                    emotion_einstieg="FOMO"),                                                           # -204
              trade(datum="2026-12-15", exit=110.0, regeln_ok=True, setup="VWAP"),                     # +96
              trade(datum="2026-12-16", exit=95.0, setup="ORB", stop=None, risiko_eur=None)]           # -54
        sc = J.trading_score(ts, self.e)
        f = {x["key"]: x for x in sc["faktoren"]}
        self.assertEqual(f["regeln"]["wert"], 66.7)
        # Stop 3/4 = 75, Risiko <= 1 % 3/3 = 100, Verlust <= Risiko*1,1: 204 > 110 -> 0/1 = 0 -> Mittel 58,3
        self.assertEqual(f["risiko"]["wert"], 58.3)
        # 3 Tage: 14.12. -8, 15.12. +96, 16.12. -54 -> 1/3 Gewinntage = 33 % -> (33,3-30)/40*100 = 8,3
        self.assertEqual(f["konstanz"]["wert"], 8.3)
        # PF 292 / 258 = 1,13 -> 40 + 0,13*40 = 45,3
        self.assertEqual(f["pf"]["wert"], 45.3)
        self.assertEqual(f["crv"]["wert"], 100.0)                # CRV 3 bei 3 Trades, beim 4. ohne Stop keins
        self.assertEqual(f["disziplin"]["wert"], 75.0)           # Emotion 1/2 = 50, max 2 Trades/Tag 3/3 = 100
        self.assertEqual(f["setups"]["wert"], 75.0)              # definiertes Setup ORB bei 3/4, kein Setup >= 5
        self.assertEqual(f["tageslimit"]["wert"], 100.0)
        erwartet = round((66.7 * 20 + 58.3 * 15 + 8.3 * 10 + 45.3 * 15 + 100 * 10 + 75 * 10 + 75 * 10 + 100 * 10)
                         / 100)
        self.assertEqual(sc["score"], erwartet)
        self.assertEqual(sc["anzahl"], 4)

    def test_score_ohne_daten_und_gewichte(self):
        self.assertIsNone(J.trading_score([], self.e)["score"])
        e = J.einstellungen({"einstellungen": {"score_gewichte": {k: 0 for k, _n, _g in J.SCORE_FAKTOREN}
                                                | {"pf": 10}}})
        sc = J.trading_score([trade()], e)                         # nur Gewinner -> PF 100
        self.assertEqual(sc["score"], 100)
        self.assertIsNone({x["key"]: x for x in sc["faktoren"]}["tageslimit"]["wert"])

    def test_score_setup_erwartungswert_und_verlauf(self):
        hist = [trade(datum=f"2026-11-{10 + i:02d}", setup="ORB") for i in range(5)] + \
               [trade(datum=f"2026-11-{20 + i:02d}", setup="Fade", exit=95.0) for i in range(5)]
        f = {x["key"]: x for x in J.trading_score(hist, self.e)["faktoren"]}
        self.assertEqual(f["setups"]["wert"], 50.0)              # definiert 5/10 = 50, positiv 5/10 = 50
        v = J.score_verlauf(hist, self.e, "woche")
        self.assertEqual([w["schluessel"] for w in v][0], "2026-W46")
        self.assertTrue(all(0 <= w["score"] <= 100 for w in v))
        self.assertEqual(sum(w["anzahl"] for w in v), 10)

    def test_setups(self):
        d = J.leer()
        d, f = J.setup_speichern(d, "  ", {})
        self.assertTrue(f)
        d, f = J.setup_speichern(d, "ORB", {"beschreibung": "Opening Range", "aktiv": False})
        self.assertIsNone(f)
        d, _t, _f, _h = J.speichern_trade(d, dict(trade(setup="VWAP"), id=None))
        self.assertEqual(J.setup_namen(d), ["ORB", "VWAP"])
        self.assertEqual(J.setup_info(d, "ORB")["beschreibung"], "Opening Range")
        self.assertFalse(J.setup_info(d, "ORB")["aktiv"])
        u = {w["name"]: w for w in J.setup_uebersicht(d)}
        self.assertEqual((u["ORB"]["anzahl"], u["VWAP"]["anzahl"], u["VWAP"]["netto"]), (0, 1, 196.0))
        self.assertFalse(u["VWAP"]["definiert"])
        d = J.setup_entfernen(d, "ORB")
        self.assertEqual((d["einstellungen"]["setups"], d["setup_infos"]), ([], {}))
        self.assertEqual(d["trades"][0]["setup"], "VWAP")
        self.assertIn("setup_infos", J.bereinigen(d))

    def test_journal(self):
        d = J.leer()
        d, j = J.journal_speichern(d, "17.12.2026", {"plan": "Nur ORB", "stimmung": 4, "fokus": 9,
                                                       "tags": "geduldig, #news, geduldig"})
        self.assertEqual((j["plan"], j["stimmung"], j["fokus"], j["tags"]), ("Nur ORB", 4, None, ["geduldig", "news"]))
        self.assertIn("2026-12-17", d["journal"])
        d, _ = J.journal_speichern(d, "2026-12-16", {"fehler": "FOMO-Einstieg"})
        self.assertEqual([t for t, _j in J.journal_liste(d)], ["2026-12-17", "2026-12-16"])
        self.assertEqual([t for t, _j in J.journal_liste(d, "fomo")], ["2026-12-16"])
        self.assertEqual([t for t, _j in J.journal_liste(d, "NEWS")], ["2026-12-17"])
        d, j = J.journal_speichern(d, "2026-12-16", {"fehler": "  "})
        self.assertIsNone(j)
        self.assertNotIn("2026-12-16", d["journal"])
        with self.assertRaises(ValueError):
            J.journal_speichern(d, "kein datum", {})

    def test_erkenntnisse(self):
        ts = ([trade(datum="2026-12-14", setup="ORB") for _ in range(3)] +
              [trade(datum="2026-12-15", setup="Fade", exit=95.0, regeln_ok=False) for _ in range(3)] +
              [trade(datum="2026-12-16", exit=70.0, setup="Fade", emotion_einstieg="FOMO") for _ in range(3)])
        e = J.einstellungen({"einstellungen": {"tageslimit": 200.0}})
        r = J.erkenntnisse(ts, e)
        self.assertTrue(any("ORB" in x for x in r["staerken"]))
        text = " ".join(r["schwaechen"])
        self.assertIn("Fade", text)
        self.assertIn("Regelverstöße: 3 Trades", text)
        self.assertIn("negativer Emotion", text)
        self.assertIn("größer als das geplante Risiko", text)      # Exit 70: -304 € bei 100 € Risiko
        self.assertIn("Tageslimit an 1 Tag(en)", text)

    def test_statistik_tabellen(self):
        ts = [trade(datum="2026-12-14", setup="ORB"), trade(datum="2026-11-14", exit=95.0)]
        tab = J.statistik_tabellen(ts, self.e)
        for blatt in ("Kennzahlen", "Trading-Score", "Tage", "Wochen", "Monate", "Jahre", "Setups", "Instrumente",
                      "Sessions", "Wochentage", "Uhrzeiten", "Long-Short", "Score-Verlauf", "Trades"):
            self.assertIn(blatt, tab)
        k = {z["Kennzahl"]: z["Wert"] for z in tab["Kennzahlen"]}
        self.assertEqual((k["Trades"], k["Net P&L €"]), (2, 142.0))
        self.assertEqual([z["Zeitraum"] for z in tab["Monate"]], ["2026-11", "2026-12"])
        self.assertEqual(len(tab["Trading-Score"]), 8)

    def test_broker_vorbereitung(self):
        d = J.leer()
        roh = [{"datum": "2026-12-14", "instrument": "NQ", "richtung": "long", "pnl_eur": 50, "extern_id": "T-1"},
               {"datum": "2026-12-14", "instrument": "NQ", "richtung": "long", "pnl_eur": 60, "extern_id": "T-1"},
               {"datum": "2026-12-15", "instrument": "ES", "richtung": "short", "pnl_eur": -20, "extern_id": "T-2"}]
        erg = J.broker_import(d, roh, "testbroker")
        self.assertEqual((len(erg["neu"]), erg["doppelt"]), (2, 1))
        self.assertEqual(erg["neu"][0]["quelle"], "broker:testbroker")
        d = J.uebernehmen(d, erg["neu"])
        self.assertEqual(J.broker_import(d, roh, "testbroker")["doppelt"], 3)
        # CSV mit Trade-ID-Spalte: gleiche ID -> doppelt, auch bei anderem G/V
        erg = J.importieren(d, ["Datum", "Instrument", "Richtung", "G/V brutto €", "Trade-ID"],
                            [["16.12.2026", "NQ", "long", "70", "T-2"], ["16.12.2026", "NQ", "long", "70", "T-3"]])
        self.assertEqual((len(erg["neu"]), erg["doppelt"], erg["neu"][0]["quelle"]), (1, 1, "import"))
        self.assertEqual(J.ohne_doppelte(d, erg["neu"] + erg["neu"]), erg["neu"])
        d2, _t, f, _h = J.speichern_trade(d, {"datum": "2026-12-20", "instrument": "X", "richtung": "long",
                                               "pnl_eur": 1, "extern_id": "T-1"})
        self.assertIn("Trade-ID T-1", f[0])
        self.assertIn("Trade-ID (Broker)", J.export_zeilen(d["trades"])[0])


class Etappe4(unittest.TestCase):
    def test_periode_details(self):
        ts = [trade(datum="2026-12-14", setup="ORB", regeln_ok=True),                     # +196, New York
              trade(datum="2026-12-14", zeit="09:30", exit=95.0, setup="VWAP"),           # -54, London
              trade(datum="2026-12-16", exit=110.0, setup="ORB", regeln_ok=False)]       # +96
        p = J.periode_details(ts)
        self.assertEqual((p["handelstage"], p["avg_tag"], p["gewinntage"], p["verlusttage"]), (2, 119.0, 2, 0))
        self.assertEqual((p["bestes_setup"]["gruppe"], p["bestes_setup"]["netto"]), ("ORB", 292.0))
        self.assertEqual(p["schwaechstes_setup"]["gruppe"], "VWAP")
        self.assertEqual(p["regelquote"], 50.0)
        self.assertEqual({x["gruppe"]: x["netto"] for x in p["sessions"]}, {"New York": 292.0, "London": -54.0})
        einzeln = J.periode_details([trade(setup="ORB")])
        self.assertIsNone(einzeln["schwaechstes_setup"])
        leer = J.periode_details([])
        self.assertEqual((leer["handelstage"], leer["avg_tag"], leer["bestes_setup"]), (0, None, None))


try:
    from streamlit.testing.v1 import AppTest
except Exception:  # pragma: no cover
    AppTest = None


def _ui_app():
    import copy
    import streamlit as st
    import trading_journal_ui
    s = st.session_state
    s.setdefault("_speicher", {})
    s.setdefault("_schreibvorgaenge", 0)

    def lesen(pfad, default):
        return copy.deepcopy(s["_speicher"].get(pfad, default))

    def aktualisiere(pfad, aendern, default=None, message=""):
        neu = aendern(copy.deepcopy(s["_speicher"].get(pfad, default)))
        if neu is None:
            return True, s["_speicher"].get(pfad, default)
        s["_speicher"][pfad] = copy.deepcopy(neu)
        s["_schreibvorgaenge"] += 1
        return True, neu
    trading_journal_ui.seite({"lesen": lesen, "aktualisiere": aktualisiere, "pfad": "state/trading_journal.json",
                              "bildpfad": lambda tid, art: f"state/trading_journal/bilder/{tid}_{art}.json",
                              "speichern": True})


def _mit_trades(at):
    heute = datetime.date.today()
    d = J.leer()
    d["einstellungen"]["kapital"] = 10000.0
    for i, (exit_, setup) in enumerate(((120.0, "ORB"), (95.0, "VWAP"), (110.0, "ORB"))):
        d, _t, f, _h = J.speichern_trade(d, {"datum": heute.replace(day=1 + i).isoformat(), "zeit": "15:40",
                                             "instrument": "NQ", "markt": "Futures", "richtung": "long",
                                             "entry": 100.0, "stop": 90.0, "ziel": 130.0, "exit": exit_,
                                             "menge": 2, "punktwert": 5.0, "gebuehren": 4.0, "setup": setup})
        assert not f, f
    at.session_state["_speicher"] = {"state/trading_journal.json": d}
    return at


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def _texte(self, at):
        return " ".join([m.value for m in at.markdown] + [x.value for x in at.success] + [x.value for x in at.error]
                        + [x.value for x in at.caption])

    def test_leer_ohne_beispieldaten(self):
        at = AppTest.from_function(_ui_app, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Noch keine Trades", self._texte(at))
        for seite in ("Trading-Kalender", "Trade-Übersicht", "Einstellungen", "Trade hinzufügen"):
            at.session_state["tj_seite"] = seite
            at.run()
            self.assertFalse(at.exception, (seite, at.exception))

    def test_formular_speichern(self):
        at = AppTest.from_function(_ui_app, default_timeout=60)
        at.session_state["tj_seite"] = "Trade hinzufügen"
        at.run()
        at.text_input(key="tj_f_instrument").set_value("DAX")
        at.number_input(key="tj_f_entry").set_value(24000.0)
        at.number_input(key="tj_f_stop").set_value(23950.0)
        at.number_input(key="tj_f_ziel").set_value(24150.0)
        at.number_input(key="tj_f_exit").set_value(24100.0)
        at.number_input(key="tj_f_menge").set_value(1.0)
        at.number_input(key="tj_f_gebuehren").set_value(2.0)
        at.checkbox(key="tj_f_regel_Kein Rache-Trade").uncheck()
        at.run()
        self.assertIn("98,00", self._texte(at))                          # Vorschau Netto live
        at.button(key="tj_f_speichern_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Trade gespeichert", self._texte(at))
        d = at.session_state["_speicher"]["state/trading_journal.json"]
        t = d["trades"][0]
        self.assertEqual((t["instrument"], t["entry"], t["regeln_ok"], t["regeln_verletzt"]),
                         ("DAX", 24000.0, False, ["Kein Rache-Trade"]))
        self.assertEqual(at.text_input(key="tj_f_instrument").value, "")      # Formular geleert
        at.session_state["tj_seite"] = "Dashboard"
        at.run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("+98,00 €", self._texte(at))

    def test_dashboard_und_kalender(self):
        at = _mit_trades(AppTest.from_function(_ui_app, default_timeout=60)).run()
        self.assertFalse(at.exception, at.exception)
        text = self._texte(at)
        self.assertIn("+238,00 €", text)                                 # 196 - 54 + 96
        self.assertIn("Profit Factor", text)
        self.assertIn("Max. Drawdown", text)
        import datetime
        tag = datetime.date.today().replace(day=2)
        at.button(key=f"tj_k_{tag.strftime('%Y%m%d')}").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Tages-G/V", self._texte(at))
        self.assertTrue(any("VWAP" in e.label for e in at.expander))
        at.session_state["tj_seite"] = "Trading-Kalender"
        at.run()
        for ansicht in ("Jahr", "Woche", "Tag"):
            at.session_state["tj_kal_ansicht"] = ansicht
            at.run()
            self.assertFalse(at.exception, (ansicht, at.exception))
        at.button(key="tj_kal_zurueck").click().run()
        self.assertFalse(at.exception, at.exception)

    def test_bearbeiten_und_loeschen(self):
        at = _mit_trades(AppTest.from_function(_ui_app, default_timeout=60))
        at.session_state["tj_seite"] = "Trade-Übersicht"
        at.run()
        self.assertFalse(at.exception, at.exception)
        tid = at.session_state["_speicher"]["state/trading_journal.json"]["trades"][0]["id"]
        at.button(key=f"tj_bearb_liste_{tid}").click().run()
        self.assertEqual(at.session_state["tj_seite"], "Trade hinzufügen")
        self.assertEqual(at.text_input(key="tj_f_instrument").value, "NQ")
        at.text_area(key="tj_f_notizen").set_value("zu früh raus").run()
        at.button(key="tj_f_speichern_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        d = at.session_state["_speicher"]["state/trading_journal.json"]
        self.assertEqual(len(d["trades"]), 3)
        self.assertEqual(next(t for t in d["trades"] if t["id"] == tid)["notizen"], "zu früh raus")
        at.session_state["tj_seite"] = "Trade-Übersicht"
        at.run()
        at.button(key=f"tj_del_liste_{tid}").click().run()
        self.assertEqual(len(at.session_state["_speicher"]["state/trading_journal.json"]["trades"]), 2)

    def test_einstellungen(self):
        at = AppTest.from_function(_ui_app, default_timeout=60)
        at.session_state["tj_seite"] = "Einstellungen"
        at.run()
        at.number_input(key="tj_e_kapital").set_value(25000.0)
        at.text_area(key="tj_e_setups").set_value("ORB\nVWAP Reclaim")
        at.button(key="tj_e_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        e = at.session_state["_speicher"]["state/trading_journal.json"]["einstellungen"]
        self.assertEqual((e["kapital"], e["setups"]), (25000.0, ["ORB", "VWAP Reclaim"]))

    def test_analysen(self):
        at = _mit_trades(AppTest.from_function(_ui_app, default_timeout=60))
        at.session_state["tj_seite"] = "Analysen"
        at.run()
        self.assertFalse(at.exception, at.exception)
        text = self._texte(at)
        self.assertIn("+238,00 €", text)                                 # Monat der Trades, Vormonat leer
        self.assertIn("Vergleich mit Vormonat", text)
        for art in ("Woche", "Tag", "Jahr", "Monat"):
            at.session_state["tj_an_art"] = art
            at.run()
            self.assertFalse(at.exception, (art, at.exception))
        at.button(key="tj_an_zurueck").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("keine Trades", " ".join(x.value for x in at.info))
        at.button(key="tj_an_heute").click().run()
        import trading_journal as J_
        for nach in J_.AUFSCHLUESSELUNG:
            at.selectbox(key="tj_an_nach").set_value(nach).run()
            self.assertFalse(at.exception, (nach, at.exception))
        at.selectbox(key="tj_an_nach").set_value("setup").run()
        self.assertIn("Stärkste Gruppe", self._texte(at))
        self.assertIn("ORB", " ".join(str(df.value) for df in at.dataframe))
        at.select_slider(key="tj_an_fenster").set_value(10).run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Ø Ergebnis je Handelstag", self._texte(at))
        self.assertIn("Bestes Setup", self._texte(at))
        for b_art in ("Woche", "Jahr"):
            at.session_state["tj_an_balken"] = b_art
            at.run()
            self.assertFalse(at.exception, (b_art, at.exception))

    def test_etappe3_seiten(self):
        at = _mit_trades(AppTest.from_function(_ui_app, default_timeout=60))
        at.run()
        self.assertIn("Trading-Score", self._texte(at))                  # Karte im Dashboard
        for seite in ("Trading-Score", "Strategien & Setups", "Journal", "Reports"):
            at.session_state["tj_seite"] = seite
            at.run()
            self.assertFalse(at.exception, (seite, at.exception))
        at.session_state["tj_seite"] = "Trading-Score"
        at.run()
        self.assertIn("So wird der Score berechnet", " ".join(x.label for x in at.expander))
        for art in ("Tag", "Monat"):
            at.session_state["tj_sc_art"] = art
            at.run()
            self.assertFalse(at.exception, (art, at.exception))
        # Strategien & Setups: anlegen, beschreiben, entfernen
        at.session_state["tj_seite"] = "Strategien & Setups"
        at.run()
        at.text_input(key="tj_st_neu").set_value("Breakout").run()
        at.button(key="tj_st_neu_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        d = at.session_state["_speicher"]["state/trading_journal.json"]
        self.assertIn("Breakout", d["einstellungen"]["setups"])
        self.assertEqual(at.selectbox(key="tj_st_wahl").value, "Breakout")
        at.text_area(key="tj_st_einstieg_Breakout").set_value("Bruch des Vortageshochs").run()
        at.button(key="tj_st_speichern").click().run()
        d = at.session_state["_speicher"]["state/trading_journal.json"]
        self.assertEqual(d["setup_infos"]["Breakout"]["einstieg"], "Bruch des Vortageshochs")
        at.selectbox(key="tj_st_wahl").set_value("ORB").run()
        self.assertFalse(at.exception, at.exception)
        self.assertIn("Letzte Trades mit ORB", self._texte(at))
        at.button(key="tj_st_entfernen").click().run()
        d = at.session_state["_speicher"]["state/trading_journal.json"]
        self.assertNotIn("ORB", d["einstellungen"]["setups"])
        self.assertTrue(any(t["setup"] == "ORB" for t in d["trades"]))      # Trades unveraendert
        # Journal
        import datetime
        at.session_state["tj_seite"] = "Journal"
        at.run()
        tag = at.date_input(key="tj_jn_tag").value.isoformat()
        at.text_area(key=f"tj_jn_plan_{tag}").set_value("Nur A-Setups").run()
        at.select_slider(key=f"tj_jn_stimmung_{tag}").set_value(4).run()
        at.button(key="tj_jn_speichern").click().run()
        self.assertFalse(at.exception, at.exception)
        j = at.session_state["_speicher"]["state/trading_journal.json"]["journal"][tag]
        self.assertEqual((j["plan"], j["stimmung"]), ("Nur A-Setups", 4))
        self.assertTrue(any(tag[8:] in x.label for x in at.expander))
        at.button(key="tj_jn_loeschen").click().run()
        self.assertNotIn(tag, at.session_state["_speicher"]["state/trading_journal.json"]["journal"])
        # Kalender-Tag -> Journal
        at.session_state["tj_seite"] = "Dashboard"
        at.run()
        t2 = datetime.date.today().replace(day=2)
        at.button(key=f"tj_k_{t2.strftime('%Y%m%d')}").click().run()
        at.button(key="tj_tag_journal").click().run()
        self.assertEqual((at.session_state["tj_seite"], at.date_input(key="tj_jn_tag").value), ("Journal", t2))
        # Reports
        at.session_state["tj_seite"] = "Reports"
        at.run()
        self.assertFalse(at.exception, at.exception)
        text = self._texte(at)
        self.assertIn("Stärken", text)
        self.assertIn("Schwächen", text)
        at.selectbox(key="tj_rep_blatt").set_value("Monate").run()
        self.assertFalse(at.exception, at.exception)

    def test_einstellungen_score(self):
        at = AppTest.from_function(_ui_app, default_timeout=60)
        at.session_state["tj_seite"] = "Einstellungen"
        at.run()
        at.number_input(key="tj_e_maxtrades").set_value(3)
        at.number_input(key="tj_e_gw_pf").set_value(40.0)
        at.text_area(key="tj_e_negemo").set_value("FOMO\nGier")
        at.run()
        at.button(key="tj_e_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        e = at.session_state["_speicher"]["state/trading_journal.json"]["einstellungen"]
        self.assertEqual((e["max_trades_tag"], e["score_gewichte"]["pf"], e["score_gewichte"]["regeln"],
                          e["negative_emotionen"]), (3, 40.0, 20.0, ["FOMO", "Gier"]))


if __name__ == "__main__":
    unittest.main()
