"""Tests fuer mail_trades.py (Erkennung, Postfach nur lesend, Auswertung, Simulation) und die Seite."""
import unittest
from email.message import EmailMessage

import mail_trades as M

try:
    from streamlit.testing.v1 import AppTest
except Exception:  # pragma: no cover - CI ohne Streamlit
    AppTest = None


def eml(betreff, text, datum="Mon, 01 Dec 2025 09:30:00 +0100", absender="Service <signale@stock3.com>",
        mid="<a@x>", html=False):
    m = EmailMessage()
    m["Subject"], m["From"], m["Date"], m["Message-ID"] = betreff, absender, datum, mid
    if html:
        m.set_content("")
        m.add_alternative(f"<html><body><p>{text}</p></body></html>", subtype="html")
    else:
        m.set_content(text)
    return m.as_bytes()


class Zahlen(unittest.TestCase):
    def test_formate(self):
        self.assertEqual(M.zahl("1.234,56"), 1234.56)
        self.assertEqual(M.zahl("1234.56"), 1234.56)
        self.assertEqual(M.zahl("12,5"), 12.5)
        self.assertEqual(M.zahl("1,234.50"), 1234.5)
        self.assertIsNone(M.zahl("abc"))


class Erkennen(unittest.TestCase):
    def test_kauf_vollstaendig(self):
        m = M.mail_lesen(eml("Kauf: Siemens Energy", "Wir kaufen 50 Stück Siemens Energy (ISIN DE000ENER6Y0) "
                                                     "zu 98,40 EUR. Stop 88,00, Ziel 120,00."))
        t = M.erkennen(m)
        self.assertEqual(t["art"], M.KAUF)
        self.assertEqual(t["name"], "Siemens Energy")
        self.assertEqual(t["isin"], "DE000ENER6Y0")
        self.assertEqual((t["stueck"], t["kurs"], t["stop"], t["ziel"]), (50.0, 98.4, 88.0, 120.0))
        self.assertEqual(t["betrag"], 4920.0)
        self.assertEqual(t["datum"], "2025-12-01")
        self.assertTrue(t["vollstaendig"])
        self.assertNotIn("text", t)                        # kein Mailtext im Ergebnis

    def test_verkauf_html_und_wkn(self):
        m = M.mail_lesen(eml("Teilverkauf Nvidia", "Teilverkauf: Nvidia WKN 918422 – 10 Stk. zu 1.050,00 €",
                             html=True))
        t = M.erkennen(m)
        self.assertEqual(t["art"], M.VERKAUF)
        self.assertEqual(t["wkn"], "918422")
        self.assertEqual((t["stueck"], t["kurs"], t["waehrung"]), (10.0, 1050.0, "EUR"))

    def test_kein_trade(self):
        self.assertIsNone(M.erkennen({"betreff": "Ihr Wochenausblick", "text": "Der DAX schwankt."}))

    def test_verkauf_vor_kauf(self):
        self.assertEqual(M.erkennen({"betreff": "Verkauf nach Kauf im Mai", "text": ""})["art"], M.VERKAUF)


class FakeImap:
    log = []

    def __init__(self, host):
        FakeImap.log = [("host", host)]

    def login(self, u, p):
        if p != "richtig":
            raise Exception("auth")

    def select(self, ordner, readonly=False):
        FakeImap.log.append(("select", ordner, readonly))
        return "OK", [b"2"]

    def search(self, charset, *krit):
        FakeImap.log.append(("search",) + krit)
        return "OK", [b"1 2"]

    def fetch(self, n, was):
        FakeImap.log.append(("fetch", was))
        roh = eml("Kauf: Allianz", "10 Stück zu 250,00 EUR", mid=f"<{n.decode()}@x>") if n == b"1" else \
            eml("Newsletter", "Nichts", mid="<n@x>")
        return "OK", [(b"1 (BODY[] {1}", roh), b")"]

    def store(self, *a):  # pragma: no cover - darf nie aufgerufen werden
        raise AssertionError("Postfach darf nicht veraendert werden")

    def logout(self):
        FakeImap.log.append(("logout",))


class Postfach(unittest.TestCase):
    def test_nur_lesend(self):
        import datetime
        mails = M.postfach_abrufen("imap.test", "u", "richtig", "stock3.com", datetime.date(2025, 1, 5),
                                   imap_klasse=FakeImap)
        self.assertEqual(len(mails), 2)
        self.assertIn(("select", "INBOX", True), FakeImap.log)
        self.assertIn(("search", "FROM", '"stock3.com"', "SINCE", "05-Jan-2025"), FakeImap.log)
        self.assertTrue(all(x[1] == "(BODY.PEEK[])" for x in FakeImap.log if x[0] == "fetch"))
        self.assertEqual(FakeImap.log[-1], ("logout",))
        trades, rest = M.auswerten_mails(mails)
        self.assertEqual([t["name"] for t in trades], ["Allianz"])
        self.assertEqual([r["betreff"] for r in rest], ["Newsletter"])

    def test_falsches_passwort_ohne_zugangsdaten_in_meldung(self):
        with self.assertRaises(RuntimeError) as c:
            M.postfach_abrufen("imap.test", "u", "geheim123", imap_klasse=FakeImap)
        self.assertNotIn("geheim123", str(c.exception))


def tr(i, art, datum, stueck, kurs, name="A", betreff=""):
    return {"id": str(i), "datum": datum, "art": art, "name": name, "isin": None, "wkn": None, "stueck": stueck,
            "kurs": kurs, "betreff": betreff}


class Auswertung(unittest.TestCase):
    def test_bestand_und_realisiert(self):
        t = [tr(1, M.KAUF, "2025-01-02", 10, 100), tr(2, M.KAUF, "2025-02-02", 10, 120),
             tr(3, M.VERKAUF, "2025-03-02", 5, 130)]
        b = M.bestand(t)[0]
        self.assertEqual(b["stueck"], 15)
        self.assertAlmostEqual(b["einstand"], 110)
        self.assertAlmostEqual(b["realisiert"], 100)
        k = M.kennzahlen(t)
        self.assertEqual((k["kaeufe"], k["verkaeufe"], k["offen"]), (2, 1, 1))
        self.assertEqual(M.monate(t)[0][0], "2025-01")

    def test_zusammenfuehren_ohne_doppelte(self):
        d = M.zusammenfuehren(M.leer(), [tr(1, M.KAUF, "2025-01-02", 1, 1)], [{"id": "x", "betreff": "N"}], "s")
        d = M.zusammenfuehren(d, [tr(1, M.KAUF, "2025-01-02", 1, 1)], [], "s")
        self.assertEqual(len(d["trades"]), 1)
        self.assertEqual(len(d["nicht_erkannt"]), 1)
        self.assertEqual(M.bereinigen({"trades": [{"id": "1", "art": "Quatsch"}]})["trades"], [])


class Nachbilden(unittest.TestCase):
    def test_simulation(self):
        t = [tr(1, M.KAUF, "2025-01-02", None, 100), tr(2, M.VERKAUF, "2025-02-02", None, 110),
             tr(3, M.KAUF, "2025-03-02", None, 50, "B"), tr(4, M.VERKAUF, "2025-04-02", None, 60, "C")]
        r = M.nachbilden(t, kapital=10000, je_trade=1000, gebuehr=1)
        self.assertEqual([o["stueck"] for o in r["orders"]], [10, 10, 20])
        self.assertAlmostEqual(r["realisiert"], 100)
        self.assertEqual(r["uebersprungen"][0][2], "kein Bestand")
        self.assertAlmostEqual(r["gesamt"], 10000 + 100 - 3)
        self.assertEqual(len(r["offen"]), 1)

    def test_teilverkauf(self):
        t = [tr(1, M.KAUF, "2025-01-02", None, 100), tr(2, M.VERKAUF, "2025-02-02", None, 100, betreff="Teilverkauf A")]
        r = M.nachbilden(t, 10000, 1000, 0)
        self.assertEqual(r["orders"][1]["stueck"], 5)


def _ui_app():
    import mail_trades_ui
    mail_trades_ui.seite({"secrets": lambda n: "", "speichern": False})


@unittest.skipIf(AppTest is None, "Streamlit fehlt")
class Seite(unittest.TestCase):
    def test_ohne_postfach_und_einfuegen(self):
        at = AppTest.from_function(_ui_app, default_timeout=60).run()
        self.assertFalse(at.exception, at.exception)
        self.assertTrue(any("MAIL_IMAP_USER" in i.value for i in at.info))
        at.text_area(key="mt_text").set_value("Kauf: Allianz\n10 Stück zu 250,00 EUR").run()
        at.button(key="mt_manuell").click().run()
        self.assertFalse(at.exception, at.exception)
        html = " ".join(m.value for m in at.markdown)
        self.assertIn("Allianz", html)
        self.assertIn("Erkannte Trades", html)
        self.assertIn("Interactive Brokers", " ".join(str(d.value) for d in at.dataframe))
