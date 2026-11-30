"""Tests Trading Intelligence Etappe 3: Zwischenspeicher, E-Mail (simulierter SMTP-Server), Hintergrundlauf mit
Datenfehlern und Systemausfaellen, Workflow. Kein Netz, keine echten E-Mails, keine Orders."""
import copy
import datetime
import os
import smtplib
import tempfile
import unittest

import ti_agent as AG
import ti_daten as TD
import ti_mail as M
import ti_signale as SIG
from test_ti import _kerzen
from test_ti_agenten import _Antwort, _modell

try:
    import matplotlib  # noqa: F401
    MATPLOTLIB = True
except ImportError:
    MATPLOTLIB = False

UTC = datetime.timezone.utc
TD.ABRUF_PAUSE = 0          # Tests ohne Wartezeiten zwischen Wiederholungen
AG.TRIGGER_NEUBERECHNUNG = False   # keine HistData-Abrufe in Tests
AG.LEBENSZYKLUS_REKON = {"faelle": []}   # Lebenszyklus in Lauf-Tests neutral (eigene Tests in test_ti_asio_lz)
M.SENDE_PAUSE = 0
JETZT = datetime.datetime(2026, 11, 27, 22, 30, tzinfo=UTC)


class FakeSMTP:
    gesendet, fehler_bis, auth_fehler = [], 0, False
    versuche = 0

    def __init__(self, host, port, timeout=None):
        FakeSMTP.versuche += 1
        if FakeSMTP.versuche <= FakeSMTP.fehler_bis:
            raise OSError("Netz weg")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        if FakeSMTP.auth_fehler:
            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, m):
        FakeSMTP.gesendet.append(m)

    @classmethod
    def zuruecksetzen(cls):
        cls.gesendet, cls.fehler_bis, cls.auth_fehler, cls.versuche = [], 0, False, 0


ENV = {"SMTP_USER": "absender@example.org", "SMTP_PASSWORD": "abcd efgh ijkl mnop", "MAIL_TO": "ziel@example.org"}


class Zwischenspeicher(unittest.TestCase):
    def test_zusammenfuehren(self):
        alt = _kerzen(300)
        neu = [list(k) for k in alt[-10:]] + [["2099-01-01", 1, 1, 1, 1, 1]]
        k, ok = TD.zusammenfuehren(alt, neu)
        self.assertTrue(ok)
        self.assertEqual(len(k), 301)
        verschoben = [[k_[0], k_[1], k_[2], k_[3], k_[4] * 0.97, k_[5]] for k_ in alt[-10:]]      # Dividende/Split
        self.assertFalse(TD.zusammenfuehren(alt, verschoben)[1])
        self.assertFalse(TD.zusammenfuehren(alt[:100], alt[-5:])[1])                                # grosse Luecke

    def test_laden_mit_speicher_und_ausfall(self):
        aufrufe = []
        kz = _kerzen(400, start=datetime.date(2025, 4, 1))

        def get(url, params=None, headers=None, timeout=None):
            aufrufe.append(params.get("period1"))
            if os.environ.get("_TI_AUSFALL"):
                return _Antwort({}, 503)
            p1 = datetime.datetime.fromtimestamp(params["period1"], UTC).date().isoformat()
            ks = [k for k in kz if k[0] >= p1]
            ts = [int(datetime.datetime.fromisoformat(k[0] + "T15:00:00+00:00").timestamp()) for k in ks]
            return _Antwort({"chart": {"result": [{"meta": {"exchangeTimezoneName": "UTC", "regularMarketPrice": 1.0},
                                                    "timestamp": ts, "indicators": {"quote": [{
                                                        "open": [k[1] for k in ks], "high": [k[2] for k in ks],
                                                        "low": [k[3] for k in ks], "close": [k[4] for k in ks],
                                                        "volume": [k[5] for k in ks]}]}}]}})
        uni = [{"id": "X", "symbol": "X", "name": "X", "klasse": "aktie"}]
        jetzt = datetime.datetime.fromisoformat(kz[-1][0] + "T23:00:00+00:00") + datetime.timedelta(days=1)
        w, sp, z = TD.werte_laden_mit_speicher(uni, get, jetzt, {})
        self.assertEqual((z["voll"], len(w[0]["e"]["kerzen"])), (1, 400))
        w, sp2, z = TD.werte_laden_mit_speicher(uni, get, jetzt, sp)
        self.assertEqual((z["kurz"], len(w[0]["e"]["kerzen"])), (1, 400))
        os.environ["_TI_AUSFALL"] = "1"
        try:
            w, sp3, z = TD.werte_laden_mit_speicher(uni, get, jetzt, sp2)
        finally:
            os.environ.pop("_TI_AUSFALL")
        self.assertEqual(z["fehler"], 1)
        self.assertEqual(len(w[0]["e"]["kerzen"]), 400)                  # alter Stand bleibt
        self.assertFalse(w[0]["p"]["ok"])                                # aber: keine neuen Einstiegssignale


def _eintrag():
    return {"symbol": "NVDA", "name": "NVIDIA", "isin": "US67066G1040", "technik": {"kurs": 150.0, "datum": "2026-11-27",
                                                                                     "marktphase": "Aufwärtstrend"},
            "makro": {"offene_risiken": ["Wirtschaftskalender nicht angebunden"]},
            "long": {"score": 91, "klasse": "Sehr interessantes Setup", "setup_texte": ["Wyckoff Spring"],
                     "marken": {"zone": [148, 151], "trigger": 151, "stop": 145, "ziele": [160, 170, 185],
                                "crv": [1.5, 3.2, 5.7], "crv_haupt": 3.2, "risiko_pct": 0.04},
                     "historie": {"20": {"n": 60, "n_eff": 40, "werte": 12, "quote": 0.7, "ki": [0.55, 0.81],
                                         "basis_quote": 0.55, "median": 0.03}},
                     "hist_validiert": True, "risiko": {"gruende": [], "faktoren": ["Kurslücken"]},
                     "audit": {"kritisch": [], "einwaende": ["Nur frühe Setups"]}}}


class Mail(unittest.TestCase):
    def setUp(self):
        FakeSMTP.zuruecksetzen()

    def test_konfiguration_ohne_klartext(self):
        self.assertIsNone(M.konfiguration({}))
        c = M.konfiguration(ENV)
        self.assertEqual((c["host"], c["port"], c["pw"], c["an"]), ("smtp.gmail.com", 465, "abcdefghijklmnop",
                                                                    "ziel@example.org"))

    def test_signalmail_enthaelt_alle_pflichtangaben(self):
        b, t, h = M.signal_mail("einstieg", _eintrag(), "long", "2026-11-27T22:30", True)
        self.assertIn("Einstiegsalarm", b)
        for teil in ("NVIDIA (NVDA", "Kurs / Zeit", "LONG", "Opportunity Score", "Marktphase", "Einstiegsspanne",
                     "Einstiegstrigger", "Stop-Loss", "Kursziele 1 / 2 / 3", "Chance-Risiko", "Zeithorizont",
                     "Technische Bestätigungen", "Historisch vergleichbare", "Trefferquote", "Gegenargumente",
                     "Risikofaktoren", "ansicht=trading&symbol=NVDA"):
            self.assertIn(teil, t, teil)
        self.assertIn("70 %", t)
        self.assertIn("cid:chart", h)
        self.assertIn("Was tun?", h)
        self.assertIn("#15803d", h)                                      # LONG gruen
        self.assertIn("PDF-Anhang", h)
        _, t2, _ = M.signal_mail("fruehwarnung", dict(_eintrag(), long=dict(_eintrag()["long"], hist_validiert=False)),
                                 "long", "x", False)
        self.assertIn("nicht statistisch validiert", t2)
        self.assertIn("NICHT validiert", t2)

    def test_chartbild_und_versand(self):
        x = _eintrag()["long"]
        k = _kerzen(400)
        x["marken"] = dict(x["marken"], zone=[k[-1][4] * 0.98, k[-1][4]], trigger=k[-1][4], stop=k[-1][4] * 0.9,
                           ziele=[k[-1][4] * 1.1, k[-1][4] * 1.2, k[-1][4] * 1.3])
        png = M.chart_png(k, x, "long", "Test")
        if MATPLOTLIB:
            self.assertTrue(png and png[:8] == b"\x89PNG\r\n\x1a\n")
        else:
            self.assertIsNone(png)                                       # ohne matplotlib: Mail ohne Bild
        cfg = M.konfiguration(ENV)
        b, t, h = M.signal_mail("einstieg", _eintrag(), "long", "x", True)
        ok, f = M.senden(cfg, M.nachricht(cfg, b, t, h, png), FakeSMTP, pause=0)
        self.assertTrue(ok)
        m = FakeSMTP.gesendet[0]
        self.assertEqual(m["To"], "ziel@example.org")
        if MATPLOTLIB:
            self.assertIn("image/png", m.as_string())
            pdf = M.pdf_bericht(M.signal_bericht("einstieg", _eintrag(), "long", "2026-11-27T22:30", True), k, x)
            self.assertTrue(pdf[:5] == b"%PDF-")
            self.assertGreaterEqual(pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page "), 3)   # Uebersicht, Detail-Chart, Signale
            vix = [[z[0], 20, 22, 18, 20 + (j % 7), 0] for j, z in enumerate(k)]
            self.assertTrue(M.chart_png(k, x, "long", "Index", vix)[:4] == b"\x89PNG")
            m2 = M.nachricht(cfg, b, t, h, png, pdf, "NVDA.pdf")
            self.assertIn("application/pdf", m2.as_string())
            self.assertIn("NVDA.pdf", m2.as_string())
        self.assertNotIn("abcd", m.as_string())                         # Passwort nie in der Nachricht
        FakeSMTP.zuruecksetzen()
        FakeSMTP.fehler_bis = 2
        self.assertTrue(M.senden(cfg, M.nachricht(cfg, "b", "t"), FakeSMTP, pause=0)[0])        # Wiederholung
        FakeSMTP.zuruecksetzen()
        FakeSMTP.auth_fehler = True
        ok, f = M.senden(cfg, M.nachricht(cfg, "b", "t"), FakeSMTP, pause=0)
        self.assertFalse(ok)
        self.assertIn("App-Passwort", f)

    def test_empfaenger_pruefung(self):
        self.assertEqual(M.konfiguration(dict(ENV, MAIL_TO="SMTP_USER"))["an"], "absender@example.org")
        self.assertIn("keine gültige", M.konfiguration(dict(ENV, MAIL_TO="SMTP_USER"))["an_hinweis"])
        self.assertEqual(M.konfiguration(dict(ENV, MAIL_TO=" a@b.de ; c@d.org"))["an"], "a@b.de, c@d.org")
        self.assertIsNone(M.konfiguration(ENV)["an_hinweis"])

        class Abgelehnt(FakeSMTP):
            def send_message(self, m):
                raise smtplib.SMTPRecipientsRefused({"x": (550, b"no")})
        ok, f = M.senden(M.konfiguration(ENV), M.nachricht(M.konfiguration(ENV), "b", "t"), Abgelehnt, pause=0)
        self.assertFalse(ok)
        self.assertIn("MAIL_TO", f)

    def test_duplikate_und_systempause(self):
        log = M.protokoll(None, [{"zeit": "2026-11-27T20:00:00+00:00", "schluessel": "a", "ok": True}])
        self.assertTrue(M.gesendet(log, "a"))
        self.assertFalse(M.gesendet(log, "b"))
        self.assertFalse(M.system_faellig(log, "a", JETZT))                   # 2,5 h her: noch Pause
        self.assertTrue(M.system_faellig(log, "a", JETZT + datetime.timedelta(hours=5)))


class FakeSpeicher:
    def __init__(self):
        self.d = {}

    def lesen(self, p, default):
        return copy.deepcopy(self.d.get(p, default))

    def aktualisieren(self, p, f, default, text):
        neu = f(copy.deepcopy(self.d.get(p, default)))
        if neu is None:                                   # wie github_store: None = nichts schreiben
            return True, self.d.get(p, default)
        self.d[p] = neu
        return True, neu

    def liste(self, ordner):
        return []


def _fake_get(ausfall=False):
    def get(url, params=None, headers=None, timeout=None):
        if ausfall:
            return _Antwort({}, 503)
        if "search" in url:
            return _Antwort({"quotes": []})
        sym = url.rsplit("/", 1)[-1]
        k = _kerzen(900, seed=sum(map(ord, sym)), start=datetime.date(2023, 3, 1))
        p1 = datetime.datetime.fromtimestamp(params["period1"], UTC).date().isoformat()
        k = [x for x in k if x[0] >= p1]
        ts = [int(datetime.datetime.fromisoformat(x[0] + "T15:00:00+00:00").timestamp()) for x in k]
        return _Antwort({"chart": {"result": [{"meta": {"exchangeTimezoneName": "UTC", "instrumentType": "EQUITY",
                                                         "regularMarketPrice": k[-1][4] if k else None},
                                                "timestamp": ts, "indicators": {"quote": [{
                                                    "open": [x[1] for x in k], "high": [x[2] for x in k],
                                                    "low": [x[3] for x in k], "close": [x[4] for x in k],
                                                    "volume": [x[5] for x in k]}]}}]}})
    return get


class Hintergrundlauf(unittest.TestCase):
    def setUp(self):
        FakeSMTP.zuruecksetzen()
        self.tmp = tempfile.mkdtemp()
        self._laden = AG.KAL.laden

    def tearDown(self):
        AG.KAL.laden = self._laden

    def _jetzt(self):
        k = _kerzen(900, start=datetime.date(2023, 3, 1))
        return datetime.datetime.fromisoformat(k[-1][0] + "T23:00:00+00:00")

    def test_lauf_mails_ohne_duplikate(self):
        AG.KAL.laden = lambda v: _modell(True)
        sp = FakeSpeicher()
        sp.d[AG.PFADE["einst"]] = {"score": 0, "crv": 0.0, "bestaetigungen": 0, "fruehwarnung_score": 1,
                                   "beobachtung_score": 0, "min_crv_veto": 0.0, "hist_validiert": False,
                                   "evidenz_gate": False,
                                   "max_risiko_pct": {k: 1 for k in ("aktie", "index", "krypto", "rohstoff", "devisen")}}
        jetzt = self._jetzt()
        st = AG.lauf(sp, _fake_get(), jetzt, os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        self.assertEqual(st["email"], "eingerichtet")
        self.assertGreater(st["mails"]["gesendet"], 0, st)
        n1 = len(FakeSMTP.gesendet)
        self.assertEqual(SIG.kette_pruefen(sp.d[SIG.PFAD]), (True, None))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "k.json")))
        self.assertTrue(all("Evidenz" in m["Subject"] or m["Subject"].startswith("[Trigger]") for m in FakeSMTP.gesendet))
        st2 = AG.lauf(sp, _fake_get(), jetzt, os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        self.assertEqual(len(FakeSMTP.gesendet), n1, "gleicher Stand darf keine weitere Mail auslösen")
        self.assertEqual(st2["mails"]["geplant"], 0)

    def test_evidenz_gate_sperrt_unbelegte_mails(self):
        AG.KAL.laden = lambda v: _modell(True)
        sp = FakeSpeicher()
        sp.d[AG.PFADE["einst"]] = {"score": 0, "crv": 0.0, "bestaetigungen": 0, "fruehwarnung_score": 1,
                                   "beobachtung_score": 0, "min_crv_veto": 0.0, "hist_validiert": False,
                                   "evidenz_min": "A",
                                   "max_risiko_pct": {k: 1 for k in ("aktie", "index", "krypto", "rohstoff", "devisen")}}
        AG.lauf(sp, _fake_get(), self._jetzt(), os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        werte = sp.d[AG.PFADE["scan"]]["werte"]
        for e in werte:
            for r in ("long", "short"):
                if e[r]["entscheidung"].get("email"):
                    self.assertEqual(e[r]["evidenz"]["stufe"], "A")
        self.assertFalse(any(m["Subject"].startswith(("[Einstiegsalarm]", "[Frühwarnung]")) and "Evidenz A" not in
                             m["Subject"] for m in FakeSMTP.gesendet))

    def test_nicht_validiertes_modell_keine_signalmails(self):
        AG.KAL.laden = lambda v: _modell(False)
        sp = FakeSpeicher()
        st = AG.lauf(sp, _fake_get(), self._jetzt(), os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        self.assertFalse(any(e[r]["entscheidung"]["stufe"] == "einstieg"
                             for e in sp.d[AG.PFADE["scan"]]["werte"] for r in ("long", "short")))
        self.assertFalse(any("Einstiegsalarm" in m["Subject"] for m in FakeSMTP.gesendet))
        self.assertIn("zustand", st)

    def test_datenausfall_systemmail_einmal(self):
        AG.KAL.laden = lambda v: _modell(False)
        sp = FakeSpeicher()
        st = AG.lauf(sp, _fake_get(ausfall=True), self._jetzt(), os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        self.assertEqual(st["zustand"], "gestört")
        self.assertEqual([m["Subject"][:16] for m in FakeSMTP.gesendet], ["[Systemstörung] "])
        AG.lauf(sp, _fake_get(ausfall=True), self._jetzt() + datetime.timedelta(minutes=15),
                os.path.join(self.tmp, "k.json"), FakeSMTP, ENV)
        self.assertEqual(len(FakeSMTP.gesendet), 1)                      # innerhalb von 6 Stunden nicht erneut
        self.assertEqual(sp.d[AG.PFADE["status"]]["zustand"], "gestört")

    def test_ohne_smtp_zugang(self):
        AG.KAL.laden = lambda v: _modell(False)
        sp = FakeSpeicher()
        st = AG.lauf(sp, _fake_get(ausfall=True), self._jetzt(), os.path.join(self.tmp, "k.json"), FakeSMTP, {})
        self.assertIn("nicht eingerichtet", st["email"])
        self.assertEqual(FakeSMTP.gesendet, [])
        self.assertFalse(sp.d[M.PFAD]["eintraege"][0]["ok"])

    def test_intraday_stop_fuer_gemeldetes_signal(self):
        sig = {"symbol": "X", "name": "X", "richtung": "long", "datum": "2026-11-20", "marken": {
            "trigger": 100, "stop": 95, "ziele": [105, 110, 120]}}
        db = SIG.anhaengen(SIG.leer(), [("signal", "s1", sig), ("verlauf", "s1", {"status": "aktiv", "ziele_erreicht": 0})])
        log = {"eintraege": [{"signal_id": "s1", "ok": True, "schluessel": "x"}]}
        werte = [{"u": {"symbol": "X"}, "e": {"meta": {"letzter_kurs": 94.0}}}]
        plan = AG.mails_planen({"zeit": "z", "werte": [], "ereignisse": []}, db, werte, log, {}, {}, JETZT)
        self.assertEqual([p["art"] for p in plan], ["invalidierung"])
        werte[0]["e"]["meta"]["letzter_kurs"] = 111.0
        plan = AG.mails_planen({"zeit": "z", "werte": [], "ereignisse": []}, db, werte, log, {}, {}, JETZT)
        self.assertEqual([p["art"] for p in plan], ["ausstieg"])
        self.assertIn("Kursziel 2", plan[0]["text"])
        ohne = AG.mails_planen({"zeit": "z", "werte": [], "ereignisse": []}, db, werte, {"eintraege": []}, {}, {}, JETZT)
        self.assertEqual(ohne, [])                                       # nie gemeldet -> keine Folgemail


class TestMail(unittest.TestCase):
    def setUp(self):
        FakeSMTP.zuruecksetzen()

    def test_testmail_mit_und_ohne_zugang(self):
        sp = FakeSpeicher()
        sp.d[AG.PFADE["scan"]] = {"werte": [_eintrag() | {"short": {"score": 0, "marken": None}}]}
        ok, f = AG.testmail(sp, JETZT, FakeSMTP, ENV, kerzen={"NVDA": _kerzen(300)})
        self.assertTrue(ok, f)
        m = FakeSMTP.gesendet[0]
        self.assertTrue(m["Subject"].startswith("[Test]"))
        self.assertIn("TEST – KEIN SIGNAL", m.get_body(("plain",)).get_content())
        if MATPLOTLIB:
            self.assertTrue(any(a.get_filename().startswith("TEST_") for a in m.iter_attachments()))
        self.assertEqual(sp.d[M.PFAD]["eintraege"][-1]["art"], "test")
        ok, f = AG.testmail(FakeSpeicher(), JETZT, FakeSMTP, {})
        self.assertFalse(ok)
        self.assertIn("nicht eingerichtet", f)
        b, t, h, wahl = M.test_mail({}, "z")
        self.assertIsNone(wahl)
        self.assertIn("funktioniert", t)


class Pruefung(unittest.TestCase):
    def test_alte_luecken_sperren_nicht(self):
        k = _kerzen(1500, start=datetime.date(2019, 1, 7))
        def mit_luecken(start):                     # 7 Bloecke zu je 8 fehlenden Handelstagen (> 7 Kalendertage)
            weg = {start + 20 * j + d for j in range(7) for d in range(8)}
            return [x for i, x in enumerate(k) if i not in weg]
        alt = mit_luecken(100)                                                          # Luecken nur 2019
        jetzt = datetime.datetime.fromisoformat(k[-1][0] + "T23:00:00+00:00") + datetime.timedelta(days=1)
        p = TD.pruefen({"kerzen": alt}, "aktie", jetzt)
        self.assertTrue(p["ok"], p["gruende"])
        neu = mit_luecken(1300)                                                         # frische Luecken
        p2 = TD.pruefen({"kerzen": neu}, "aktie", jetzt)
        self.assertFalse(p2["ok"])
        self.assertIn("letzten 3 Jahren", p2["gruende"][0])


class TriggerLauf(unittest.TestCase):
    def test_trigger_lauf_wechsel_und_mail(self):
        import json as _j
        import ti_trigger as TR
        sp = FakeSpeicher()
        ebenen = {eb: {"gewichte": {"long": {"L_ema": 1.0}, "short": {"S_ema": 1.0}}, "schwelle": [0.5, 0.5],
                       "kennzahlen": {}, "waechter": {}, "horizont": "x"} for eb in TR.EBENEN}
        sp.d[AG.PFADE["trigger_modell"]] = {"stand": JETZT.isoformat(), "indizes": {
            "^NDX": {"ebenen": ebenen, "konfluenz": {}}, "^GDAXI": {"ebenen": ebenen, "konfluenz": {}}}}
        k = _kerzen(600, start=datetime.date(2024, 1, 2))
        werte = [{"u": {"symbol": "^NDX"}, "e": {"kerzen": k}}, {"u": {"symbol": "^GDAXI"}, "e": {"kerzen": k}}]
        aus, plan = AG.trigger_lauf(sp, _fake_get(ausfall=True), JETZT, werte, {"indizes": ["^NDX"]}, {})
        self.assertEqual(list(aus["indizes"]), ["^NDX"])
        e = aus["indizes"]["^NDX"]
        self.assertIn(e["ebenen"]["1d"]["zustand"], TR.ZUSTAENDE.values())
        self.assertEqual(e["ebenen"]["5m"]["zustand"], "ABWARTEN")             # keine Intraday-Daten -> abwarten
        self.assertTrue(_j.dumps(sp.d[AG.PFADE["trigger"]]))
        # Wechsel des Tagestriggers auf BUY -> Mail; gleicher Stand -> keine weitere
        sp.d[AG.PFADE["trigger"]]["indizes"]["^NDX"]["ebenen"]["1d"]["zustand"] = "ABWARTEN"
        sp.d[AG.PFADE["trigger"]]["indizes"]["^NDX"]["gesamt"] = "ABWARTEN"
        aus["indizes"]["^NDX"]["ebenen"]["1d"]["zustand"] = "BUY"
        m = AG._trigger_mail("^NDX", aus["indizes"]["^NDX"], sp.d[AG.PFADE["trigger_modell"]]["indizes"]["^NDX"],
                             "Tag", JETZT)
        self.assertIn("[Trigger] BUY Nasdaq 100", m["betreff"])
        self.assertIn("1d", m["text"])
        self.assertIn("Keine Anlageberatung", m["text"])


class Workflow(unittest.TestCase):
    def test_workflow(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML nicht installiert")
        pfad = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".github", "workflows",
                            "trading-intelligence.yml")
        with open(pfad, encoding="utf-8") as f:
            text = f.read()
        w = yaml.safe_load(text)
        an = w.get("on") or w.get(True)
        self.assertIn("*/15 5-21 * * 1-5", [c["cron"] for c in an["schedule"]])
        schritte = w["jobs"]["scan"]["steps"]
        self.assertIn("python ti_agent.py", [s.get("run") for s in schritte])
        self.assertIn("${{ secrets.SMTP_PASSWORD }}", text)
        self.assertNotIn("@gmail.com", text)                             # keine Adresse im Repository
        self.assertTrue(an["workflow_dispatch"]["inputs"]["testmail"])
        self.assertIn("TI_TESTMAIL", text)


if __name__ == "__main__":
    unittest.main()
