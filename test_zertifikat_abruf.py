"""Tests fuer zertifikat_abruf.py (ohne Netz: onvista und Gemini werden nachgebildet)."""
import json
import unittest
from unittest import mock

import zertifikat_abruf as A

try:
    from streamlit.testing.v1 import AppTest
except Exception:  # pragma: no cover
    AppTest = None

ISIN, WKN, NAME = "DE000MK6PKB3", "MK6PKB", "OPEN END TURBO LONG AUF NASDAQ 100"
GEMINI_TEXT = ('Hier die Daten: {"basispreis": 21000.5, "ko_schwelle": null, "bezugsverhaeltnis": 100, '
               '"zinsanpassungssatz_pct": 3.5, "referenzzins_pct": 4.3, "basiswert": "Nasdaq 100", '
               '"waehrung_basiswert": "USD", "quanto": false, "richtung": "long", "stand": "2026-12-15", '
               '"quelle": "Morgan Stanley"}')


class R:
    def __init__(self, code, daten=None):
        self.status_code, self._d, self.headers = code, daten, {}

    def json(self):
        if self._d is None:
            raise ValueError("kein JSON")
        return self._d


def onvista(detail_code=429):
    def get(url, params=None, headers=None, timeout=None):
        if url.endswith("/instruments/query"):
            return R(200, {"list": [{"isin": ISIN, "wkn": WKN, "name": NAME,
                                     "entitySubType": "KNOCKOUT_CERTIFICATE"}]})
        if "/derivatives/" in url:
            return R(detail_code, {"errorMessage": "Too many requests"})
        if "/instruments/DERIVATIVE/" in url:
            return R(200, {"instrument": {"name": NAME, "isin": ISIN, "wkn": WKN},
                           "quote": {"last": 27.76},
                           "quoteList": {"list": [
                               {"market": {"name": "Stuttgart"}, "last": 27.76, "bid": None, "ask": None},
                               {"market": {"name": "Morgan Stanley"}, "last": 25.305, "bid": 25.3, "ask": 25.31,
                                "datetimeLast": "2026-12-15T21:00:00.478+00:00"}]}})
        return R(404, {})
    return get


def gemini(text=GEMINI_TEXT, code=200, aufrufe=None):
    def post(url, headers=None, json=None, timeout=None):
        if aufrufe is not None:
            aufrufe.append((url, json))
        if code != 200:
            return R(code, {"error": {"message": "x"}})
        return R(200, {"candidates": [{"content": {"parts": [{"text": text}]},
                                       "groundingMetadata": {"groundingChunks": [
                                           {"web": {"uri": "https://example.org/a", "title": "morganstanley.com"}}]}}]})
    return post


# Nasdaq 21.000,5 Basispreis, Kurs 23.960, Bezug 0,01, EUR/USD 1,17 -> innerer Wert ca. 25,30 EUR
INDIZES = {"werte": {"^NDX": {"k": 23960.0}, "EURUSD=X": {"k": 1.17}}}


@mock.patch("time.sleep", lambda s: None)
class Abruf(unittest.TestCase):
    def test_name_auswerten(self):
        self.assertEqual(A.basiswert_aus_name(NAME), ("Nasdaq 100", "^NDX", "USD"))
        self.assertEqual(A.basiswert_aus_name("Mini Future Short auf MDAX")[0], "MDAX")
        self.assertEqual(A.richtung_aus_name("Turbo Put DAX"), "short")
        self.assertEqual(A.typ_aus_name("Mini Long"), "mini")
        self.assertEqual(A.typ_aus_name(NAME), "turbo")

    def test_kurse_onvista_emittent_zuerst(self):
        k = A.kurse_onvista(WKN, onvista())
        self.assertEqual((k["geld"], k["brief"], k["emittent"], k["richtung"]), (25.3, 25.31, "Morgan Stanley", "long"))
        self.assertEqual(k["markt"], "Morgan Stanley")

    def test_gemini_auswerten(self):
        g = A.gemini_auswerten(GEMINI_TEXT)
        self.assertEqual(g["basispreis"], 21000.5)
        self.assertAlmostEqual(g["bezug"], 0.01)
        self.assertNotIn("ko_schwelle", g)
        self.assertEqual((g["aufschlag_pct"], g["waehrung"], g["quanto"]), (3.5, "USD", False))
        self.assertEqual(A.gemini_auswerten("kein json"), {})
        self.assertEqual(A.gemini_auswerten('{"basispreis": "21.000,50", "bezugsverhaeltnis": 0.1}')["basispreis"],
                         21000.5)

    def test_abrufen_mit_gemini(self):
        aufrufe = []
        d = A.abrufen(ISIN, onvista(), gemini(aufrufe=aufrufe), "SCHLUESSEL", INDIZES)
        f = d["felder"]
        self.assertEqual((f["basispreis"], f["ko_schwelle"], f["typ"]), (21000.5, 21000.5, "turbo"))
        self.assertEqual((f["kurs"], f["fx"], f["brief"]), (23960.0, 1.17, 25.31))
        self.assertIn("Gemini-Suche", d["quellen"]["basispreis"])
        self.assertEqual(d["quellen"]["brief"], "onvista (Morgan Stanley)")
        self.assertEqual(d["warnungen"], [])
        self.assertEqual(d["links"], [("morganstanley.com", "https://example.org/a")])
        url, body = aufrufe[0]
        self.assertIn("generateContent", url)
        self.assertEqual(body["tools"], [{"google_search": {}}])
        self.assertIn(ISIN, body["contents"][0]["parts"][0]["text"])
        self.assertNotIn("SCHLUESSEL", json.dumps(d))

    def test_falscher_basispreis_warnt(self):
        text = GEMINI_TEXT.replace("21000.5", "19000")
        d = A.abrufen(ISIN, onvista(), gemini(text), "k", INDIZES)
        self.assertTrue(any("stimmen vermutlich nicht" in w for w in d["warnungen"]))
        text = GEMINI_TEXT.replace("21000.5", "25000")
        d = A.abrufen(ISIN, onvista(), gemini(text), "k", INDIZES)
        self.assertTrue(any("wertlos" in w for w in d["warnungen"]))

    def test_ohne_schluessel_und_gemini_fehler(self):
        d = A.abrufen(ISIN, onvista(), gemini(), None, INDIZES)
        self.assertNotIn("basispreis", d["felder"])
        self.assertEqual(d["felder"]["brief"], 25.31)
        self.assertTrue(any("GEMINI_API_KEY" in h for h in d["hinweise"]))
        d = A.abrufen(ISIN, onvista(), gemini(code=429), "k", INDIZES)
        self.assertTrue(any("Kontingent" in h for h in d["hinweise"]))

    def test_gemini_wiederholt_bei_ueberlastung(self):
        codes = [503, 200]

        def post(url, headers=None, json=None, timeout=None):
            c = codes.pop(0)
            return gemini()(url) if c == 200 else R(c, {})
        text, quellen = A.gemini_suche("k", "p", post, warten=lambda s: None)
        self.assertIn("basispreis", text)

    def test_onvista_detaildaten_bevorzugt(self):
        voll = {"basispreis": 21000.0, "ko_schwelle": 21000.0, "bezug": 0.01, "geld": 25.3, "brief": 25.31,
                "richtung": "long", "waehrung": "USD", "quanto": False, "name": NAME, "wkn": WKN,
                "emittent": "Morgan Stanley & Co.", "ausgeknockt": False}
        post = mock.Mock()
        with mock.patch("produktdaten.ko_produkt", return_value=voll):
            d = A.abrufen(ISIN, onvista(), post, "k", INDIZES)
        post.assert_not_called()
        self.assertEqual(d["quellen"]["basispreis"], "onvista")
        self.assertEqual(d["felder"]["emittent"], "Morgan Stanley")
        self.assertEqual(d["felder"]["typ"], "turbo")

    def test_unbekannte_kennung(self):
        import produktdaten as PD

        def get(url, params=None, headers=None, timeout=None):
            return R(200, {"list": []})
        with self.assertRaises(PD.ProduktFehler):
            A.abrufen("XX0000000000", get, gemini(), "k")

    def test_plausibel(self):
        f = {"richtung": "short", "kurs": 100.0, "basispreis": 120.0, "ko_schwelle": 125.0, "bezug": 1.0,
             "brief": 20.0, "waehrung": "EUR"}
        self.assertTrue(any("Short" in w for w in A.plausibel(f)))
        f["ko_schwelle"] = 115.0
        self.assertEqual(A.plausibel(f), [])
        f["bezug"] = 5.0
        self.assertTrue(any("ungewöhnlich" in w for w in A.plausibel(f)))


def _ui_abruf():
    import streamlit as st
    import zertifikat_rechner_ui

    class R:
        def __init__(self, code, daten):
            self.status_code, self._d, self.headers = code, daten, {}

        def json(self):
            return self._d

    def get(url, params=None, headers=None, timeout=None):
        if url.endswith("/instruments/query"):
            return R(200, {"list": [{"isin": "DE000MK6PKB3", "wkn": "MK6PKB", "name": "OPEN END TURBO LONG AUF "
                                     "NASDAQ 100", "entitySubType": "KNOCKOUT_CERTIFICATE"}]})
        if "/derivatives/" in url:
            return R(429, {})
        return R(200, {"instrument": {"name": "OPEN END TURBO LONG AUF NASDAQ 100", "isin": "DE000MK6PKB3",
                                      "wkn": "MK6PKB"},
                       "quoteList": {"list": [{"market": {"name": "Morgan Stanley"}, "bid": 25.3, "ask": 25.31}]}})

    def post(url, headers=None, json=None, timeout=None):
        return R(200, {"candidates": [{"content": {"parts": [{"text": '{"basispreis": 21000.5, '
                                                                        '"bezugsverhaeltnis": 0.01}'}]}}]})
    import time
    time.sleep = lambda s: None
    st.session_state.setdefault("zk_kennung", "MK6PKB")
    zertifikat_rechner_ui.seite({"get": get, "post": post, "gemini_key": "k",
                                 "indizes": lambda: {"werte": {"^NDX": {"k": 23960.0}, "EURUSD=X": {"k": 1.17}}}})


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def test_laden_per_wkn(self):
        at = AppTest.from_function(_ui_abruf, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        at.button(key="zk_laden_btn").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(at.number_input(key="zk_basispreis").value, 21000.5)
        self.assertEqual(at.number_input(key="zk_brief").value, 25.31)
        self.assertEqual(at.number_input(key="zk_kurs").value, 23960.0)
        self.assertEqual(at.selectbox(key="zk_waehrung").value, "USD")
        erfolg = " ".join(m.value for m in at.success)
        self.assertIn("Gemini-Suche", erfolg)
        self.assertIn("onvista (Morgan Stanley)", erfolg)


if __name__ == "__main__":
    unittest.main()
