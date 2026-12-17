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


if __name__ == "__main__":
    unittest.main()
