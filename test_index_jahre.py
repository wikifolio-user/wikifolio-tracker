"""Tests fuer index_jahre.py (Jahres-/Monatsrenditen, Kennzahlen) und die Seite."""
import datetime
import unittest

import index_jahre as J

try:
    from streamlit.testing.v1 import AppTest
except Exception:  # pragma: no cover - CI ohne Streamlit
    AppTest = None

D = datetime.date


def taeglich(start, ende, f):
    d, aus = start, []
    while d <= ende:
        if d.weekday() < 5:
            aus.append((d, f(d)))
        d += datetime.timedelta(days=1)
    return aus


class Renditen(unittest.TestCase):
    def setUp(self):
        # 100 bis Ende 2023, 2024 +10 % (110), 2025 -20 % (88), 2026 bis heute 99
        def kurs(d):
            return 100.0 if d.year <= 2023 else 110.0 if d.year == 2024 else 88.0 if d.year == 2025 else 99.0
        self.r = taeglich(D(2023, 3, 1), D(2026, 6, 30), kurs)

    def test_jahre(self):
        jr = J.jahresrenditen(self.r)
        self.assertEqual(jr[2023], (0.0, False))              # erstes Jahr = Teiljahr
        self.assertEqual(jr[2024], (10.0, True))
        self.assertEqual(jr[2025], (-20.0, True))
        self.assertEqual(jr[2026], (12.5, False))             # laufendes Jahr

    def test_monate(self):
        m = J.monatsrenditen(self.r, 2024)
        self.assertEqual(m[0], 10.0)                           # Januar: 100 -> 110
        self.assertEqual(m[1:], [0.0] * 11)
        self.assertEqual(J.monatsrenditen(self.r, 2026)[6:], [None] * 6)
        self.assertEqual(J.monatsrenditen(self.r, 2023)[:2], [None, None])   # keine Basis vor Datenbeginn

    def test_kennzahlen(self):
        k = J.kennzahlen(self.r, D(2026, 7, 1))
        self.assertEqual(k["ytd"], 12.5)
        self.assertEqual(k["vom_hoch"], -10.0)
        self.assertEqual(k["bestes"], (2024, 10.0))
        self.assertEqual(k["schlechtestes"], (2025, -20.0))
        self.assertEqual((k["positiv"], k["jahre"]), (1, 2))
        self.assertFalse(k["veraltet"])
        self.assertTrue(J.kennzahlen(self.r, D(2026, 8, 1))["veraltet"])
        self.assertEqual(J.kennzahlen([]), {})

    def test_ytd_kurve_und_live(self):
        kurve = J.ytd_kurve(self.r)
        self.assertEqual(kurve[0][1], 12.5)
        r = J.mit_live(self.r, 101.0, "2026-07-01T14:00:00+00:00")
        self.assertEqual(r[-1], (D(2026, 7, 1), 101.0))
        self.assertEqual(J.mit_live(self.r, 101.0, "2026-06-01")[-1], self.r[-1])  # aelter -> ignoriert

    def test_eingaben(self):
        r = J.aus_kerzen([["2025-01-02", 1, 1, 1, 10.0], ["2025-01-03", 1, 1, 1, "x"], ["kaputt"]])
        self.assertEqual(r, [(D(2025, 1, 2), 10.0)])
        ms = int(datetime.datetime(2025, 1, 2, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        self.assertEqual(J.reihe([(ms, 5)]), [(D(2025, 1, 2), 5.0)])


def _ui_app():
    import datetime as dt
    import index_jahre_ui

    def kerzen(start_kurs):
        d, k, aus = dt.date(2022, 1, 3), start_kurs, []
        while d <= dt.date.today() - dt.timedelta(days=1):
            if d.weekday() < 5:
                k *= 1.0004
                aus.append([d.isoformat(), k, k, k, k])
            d += dt.timedelta(days=1)
        return {"kerzen": aus}
    ohlc = {"indizes": {"^GDAXI": kerzen(15000), "^GSPC": kerzen(4500), "^NDX": kerzen(15000)}}
    live = {"werte": {"^MDAXI": {"k": 101, "p": 100}, "^GDAXI": {"k": 25000, "p": 24900}}}

    def historie(iid):
        raise LookupError("laedt")
    index_jahre_ui.seite({"ohlc": lambda: ohlc, "indizes": lambda: live, "historie": historie})


def _ui_leer():
    import index_jahre_ui
    index_jahre_ui.seite({"ohlc": lambda: {}, "indizes": lambda: {}})


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def test_seite(self):
        at = AppTest.from_function(_ui_app, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        for text in ("DAX", "S&amp;P 500", "Nasdaq 100", "Seit 1.1.", "Ø p. a.", "Jahre im Plus", "MDAX"):
            self.assertIn(text, html)
        self.assertTrue(any("Dow Jones" in c.value and "MSCI World" in c.value for c in at.caption))
        self.assertTrue(at.get("plotly_chart"))

    def test_ohne_daten(self):
        at = AppTest.from_function(_ui_leer, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("Noch keine Indexdaten" in i.value for i in at.info))
