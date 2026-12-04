"""Trading Intelligence - Hintergrunddienst (GitHub Action alle 15 Minuten, .github/workflows/trading-intelligence.yml).

Ein Lauf:
  1. Universum: ISINs aus den Dashboard-Dateien des Admins und aller Benutzer (wie der Kurs-Agent), Zuordnung zu
     Yahoo-Symbolen (gespeichert in state/ti/symbole.json), Indizes und Standardliste.
  2. Kerzen: aus dem Zwischenspeicher (Actions-Cache, ti_cache/kerzen.json), nur die juengsten Tage nachladen;
     sonntags oder bei unpassender Ueberlappung die ganze Historie. Aktueller Kurs aus derselben Antwort.
  3. Die acht Agenten (ti_agenten.lauf), Signal-Datenbank fortschreiben (nur anhaengen).
  4. E-Mails (ti_mail): Fruehwarnung/Einstieg nach Entscheidung des Chief, Invalidierung/Ausstieg fuer bereits
     gemeldete Signale (auch innerhalb des Tages, wenn der aktuelle Kurs Stop oder Ziel erreicht), Systemstoerung.
  5. Scan, Status und Mail-Verlauf schreiben.
Fehler stoppen den Lauf nicht unbemerkt: der Supervisor-Status wird in jedem Fall geschrieben, kritische Stoerungen
gehen (hoechstens alle 6 Stunden) per E-Mail raus. Der naechste geplante Lauf startet automatisch neu.
Es werden niemals Orders ausgefuehrt.
"""
import datetime
import json
import logging
import os
import sys

import requests

import config
import github_store
import ti_agenten as A
import ti_asio as ASIO
import ti_asio_lebenszyklus as LZ
import ti_daten as TD
import ti_extern as EXT
import ti_kalibrierung as KAL
import ti_mail as M
import ti_score as S
import ti_signale as SIG

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("ti")

GITHUB_REPO = os.environ.get("STATE_REPO") or os.environ.get("GITHUB_REPOSITORY", "")
GITHUB_TOKEN = os.environ.get("GH_STATE_TOKEN", "")
BRANCH = config.GITHUB_STATE_BRANCH
CACHE = os.environ.get("TI_CACHE", "ti_cache/kerzen.json")
PFADE = {"scan": "state/ti/scan.json", "signale": SIG.PFAD, "status": "state/ti/status.json",
         "einst": "state/ti/einstellungen.json", "symbole": "state/ti/symbole.json", "mails": M.PFAD,
         "trigger": "state/ti/trigger.json", "trigger_modell": "state/ti/trigger_modell.json"}
HISTDATA_CACHE = os.environ.get("TI_HISTDATA", "ti_cache/histdata")
TRIGGER_NEUBERECHNUNG = True        # Tests schalten das ab (kein Netzabruf der HistData-Historie)
LEBENSZYKLUS_REKON = None           # Tests setzen eine eigene Rekonstruktion; None = ti_modelle/asio_rekonstruktion


class Speicher:
    """Zugriff auf das State-Repo (austauschbar fuer Tests)."""

    def lesen(self, pfad, default):
        d, _ = github_store.lese_json(GITHUB_REPO, BRANCH, pfad, GITHUB_TOKEN, default=default)
        return d

    def aktualisieren(self, pfad, aendern, default, text):
        return github_store.aktualisiere_json(GITHUB_REPO, BRANCH, pfad, GITHUB_TOKEN, aendern, default,
                                              message=f"ti: {text} [skip ci]")

    def liste(self, ordner):
        return github_store._liste(GITHUB_REPO, BRANCH, ordner, GITHUB_TOKEN)


def isins(sp):
    import kurs_agent as K
    aus = {}
    pfade = [f"state/{d}" for d in K.DATEIEN] + ["state/kurse/suche.json"]
    try:
        pfade += [p for p, _ in sp.liste("state/benutzer") if any(p.endswith("/" + d) for d in K.DATEIEN)]
    except Exception as ex:
        log.warning(f"Benutzerordner nicht lesbar: {type(ex).__name__}")
    for p in pfade:
        try:
            TD.isins_in(sp.lesen(p, None), aus)
        except Exception as ex:
            log.warning(f"{p} nicht lesbar: {type(ex).__name__}")
    return aus


def _cache_lesen(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _cache_schreiben(pfad, daten):
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, separators=(",", ":"))
    os.replace(tmp, pfad)


def mails_planen(scan, db, werte, log_alt, einst, modell, jetzt):
    """-> Liste geplanter Mails [{"art","schluessel","betreff","text","html","bild_von":(symbol, eintrag, r)|None,
    "signal_id"}] ohne Duplikate (bereits gesendete Schluessel fallen weg)."""
    plan = []
    zeit = scan["zeit"]
    je_symbol = {e["symbol"]: e for e in scan["werte"]}
    val = (modell or {}).get("validiert") or {}
    stand = SIG.stand(db)
    gemeldet = {e.get("signal_id") for e in (log_alt or {}).get("eintraege") or [] if e.get("ok") and e.get("signal_id")}
    for ev in scan.get("ereignisse") or []:
        sid = ev.get("signal_id")
        if ev["art"] in ("fruehwarnung", "einstieg") and ev.get("email_faellig", ev.get("aktualisierung") and sid in gemeldet):
            e = je_symbol.get(ev["symbol"])
            s = stand.get(sid)
            if not e or not s:
                continue
            r = s["signal"]["richtung"]
            schl = M.schluessel(sid, ev["art"], e[r]["klasse"], (e[r].get("marken") or {}).get("stop"))
            b, t, h = M.signal_mail(ev["art"], e, r, zeit, bool(val.get(r)))
            if ev.get("aktualisierung"):
                b = b.replace("]", " – Aktualisierung]", 1)
            plan.append({"art": ev["art"], "schluessel": schl, "betreff": b, "text": t, "html": h,
                         "bild_von": (e["symbol"], e[r], r), "signal_id": sid,
                         "bericht": M.signal_bericht(ev["art"], e, r, zeit, bool(val.get(r)))})
        elif ev["art"] in ("invalidierung", "ausstieg") and sid in gemeldet:
            s = stand.get(sid)
            if not s or not einst.get(f"mail_{ev['art']}", True):
                continue
            grund = (s.get("verlauf") or {}).get("grund") or SIG.STATUS_TEXT.get(ev.get("status"), ev.get("status"))
            schl = M.schluessel(sid, ev["art"], ev.get("status"), ev.get("ziele"))
            b, t, h = M.status_mail(ev["art"], s["signal"], ev.get("status"), grund, zeit,
                                    (s.get("verlauf") or {}).get("letzter_kurs"))
            plan.append({"art": ev["art"], "schluessel": schl, "betreff": b, "text": t, "html": h, "bild_von": None,
                         "signal_id": sid})
    # innerhalb des Tages: aktueller Kurs erreicht Stop oder Ziel eines gemeldeten, offenen Signals
    kurse = {w["u"]["symbol"]: (w["e"].get("meta") or {}).get("letzter_kurs") for w in werte}
    for sid, s in SIG.offen(stand).items():
        if sid not in gemeldet or s["status"] == "wartet":
            continue
        sig, mk = s["signal"], SIG.marken_aktuell(s)
        k = kurse.get(sig["symbol"])
        if not k:
            continue
        lang = sig["richtung"] == "long"
        if (lang and k <= mk["stop"]) or (not lang and k >= mk["stop"]):
            art, grund = "invalidierung", f"aktueller Kurs {M._de(k)} hat den Stop {M._de(mk['stop'])} erreicht (vorläufig, Tageskerze offen)"
        else:
            n = sum(1 for z in mk["ziele"] if (lang and k >= z) or (not lang and k <= z))
            erreicht = (s.get("verlauf") or {}).get("ziele_erreicht") or 0
            if n <= erreicht:
                continue
            art, grund = "ausstieg", f"aktueller Kurs {M._de(k)} hat Kursziel {n} erreicht (vorläufig)"
        if not einst.get(f"mail_{art}", True):
            continue
        schl = M.schluessel(sid, art, grund.split(" (")[0].split("hat ")[-1])
        b, t, h = M.status_mail(art, sig, s["status"], grund, zeit, k)
        plan.append({"art": art, "schluessel": schl, "betreff": b, "text": t, "html": h, "bild_von": None,
                     "signal_id": sid})
    return [p for p in plan if not M.gesendet(log_alt, p["schluessel"])][:M.MAX_JE_LAUF]


def _vix(sym, kerzen):
    """VIX-Kerzen fuer Index-Charts (Angst-Wende / Sorglosigkeits-Ende), sonst None."""
    return (kerzen or {}).get("^VIX") if sym and sym.startswith("^") and sym != "^VIX" else None


def mails_versenden(plan, werte, cfg, jetzt, smtp_klasse=None):
    kerzen = {w["u"]["symbol"]: w["e"].get("kerzen") or [] for w in werte}
    eintraege = []
    for p in plan:
        bild, pdf, sym, x = None, None, None, None
        if p.get("bild_von"):
            sym, x, r = p["bild_von"]
            try:
                bild = M.chart_png(kerzen.get(sym), x, r, f"{sym} · {r.upper()}"
                                   + (f" · Score {x['score']}" if x else ""), _vix(sym, kerzen))
            except Exception as ex:
                log.warning(f"Chart-Bild {sym}: {type(ex).__name__}")
        if p.get("bericht"):
            try:
                pdf = M.pdf_bericht(p["bericht"], kerzen.get(sym) if sym else None, x, _vix(sym, kerzen))
            except Exception as ex:
                log.warning(f"PDF {sym}: {type(ex).__name__}")
        if cfg:
            ok, fehler = M.senden(cfg, M.nachricht(cfg, p["betreff"], p["text"], p.get("html"), bild, pdf,
                                                   (p.get("bericht") or {}).get("dateiname", "bericht.pdf")),
                                  smtp_klasse)
        else:
            ok, fehler = False, "E-Mail nicht eingerichtet (Secrets SMTP_USER/SMTP_PASSWORD fehlen)"
        eintraege.append({"zeit": jetzt.isoformat(timespec="seconds"), "art": p["art"], "betreff": p["betreff"],
                          "schluessel": p["schluessel"], "signal_id": p.get("signal_id"),
                          **({"signal_ids": p["signal_ids"]} if p.get("signal_ids") else {}), "ok": ok, "fehler": fehler,
                          "bild": bool(bild), "pdf": bool(pdf)})
    return eintraege


def lauf(sp, get, jetzt, cache_pfad=CACHE, smtp_klasse=None, env=None):
    """Ein vollstaendiger Lauf. -> status (dict). Schreibt alles ueber sp."""
    einst = sp.lesen(PFADE["einst"], {}) or {}
    symbole = sp.lesen(PFADE["symbole"], {}) or {}
    db_alt = sp.lesen(PFADE["signale"], SIG.leer())
    mails_alt = sp.lesen(PFADE["mails"], {"eintraege": []})
    uni, cache = TD.universum_nach_einstellung(dict(A.EINSTELLUNGEN, **einst), lambda: isins(sp), get, cache=symbole)
    speicher = _cache_lesen(cache_pfad)
    voll = jetzt.weekday() == 6 and jetzt.hour < 12                    # sonntags ganze Historie (Dividenden/Splits)
    werte, speicher_neu, zaehler = TD.werte_laden_mit_speicher(uni, get, jetzt, speicher, voll)
    modell = KAL.laden(S.AKTIVES_MODELL)
    try:
        nachrichten = (sp.lesen("state/kurse/news.json", {}) or {}).get("eintraege") or []
        stimmung = A.stimmung_aus(sp.lesen("state/markt/ohlc.json", {}), sp.lesen("state/markt/sentiment.json", {}))
    except Exception:
        nachrichten, stimmung = [], {}
    scan, db_neu, status = A.lauf(werte, jetzt, modell, db_alt, nachrichten, stimmung, einst)
    scan["universum"] = {"gesamt": len(uni), "nicht_analysierbar": [
        {"name": u["name"], "grund": u["grund"]} for u in uni if u["grund"]]}
    status["zeit"], status["kerzen"] = scan["zeit"], zaehler

    def db_aendern(alt):
        alt = alt if isinstance(alt, dict) else SIG.leer()
        if alt == db_alt:
            return db_neu
        return A.signale_fortschreiben(alt, scan["werte"], werte, jetzt)[0]
    try:
        ok_db, db_geschrieben = sp.aktualisieren(PFADE["signale"], db_aendern, SIG.leer(), "Signale")
    except SIG.KettenFehler as ex:
        status["kritisch"].append(str(ex))
        ok_db, db_geschrieben = False, None
    if not ok_db:
        status["kritisch"].append("Signal-Datenbank konnte nicht geschrieben werden")
    cfg = M.konfiguration(env)
    status["email"] = ("eingerichtet" + (f" – {cfg['an_hinweis']}" if cfg.get("an_hinweis") else "")) if cfg else \
        "nicht eingerichtet (Secrets SMTP_USER/SMTP_PASSWORD fehlen)"
    plan = mails_planen(scan, db_geschrieben or db_neu, werte, mails_alt, dict(A.EINSTELLUNGEN, **einst), modell, jetzt)
    try:
        trig, tplan = trigger_lauf(sp, get, jetzt, werte, dict(A.EINSTELLUNGEN, **einst), mails_alt)
        status["trigger"] = {s_: {"gesamt": v.get("gesamt")} for s_, v in (trig.get("indizes") or {}).items()}
        plan += [p for p in tplan if not M.gesendet(mails_alt, p["schluessel"])]
    except Exception as ex:                                  # Trigger-Stoerung meldet der Supervisor
        log.exception("Trigger")
        status["kritisch"].append(f"Trigger: {type(ex).__name__}: {str(ex)[:150]}")
    if status["kritisch"]:
        status["zustand"] = "gestört"
        schl = M.schluessel("system", *sorted(status["kritisch"]))
        if M.system_faellig(mails_alt, schl, jetzt):
            b, t, _ = M.system_mail(status, scan["zeit"])
            plan.append({"art": "system", "schluessel": schl, "betreff": b, "text": t, "html": None, "bild_von": None})
    gesendet = mails_versenden(plan, werte, cfg, jetzt, smtp_klasse)
    if gesendet:
        sp.aktualisieren(PFADE["mails"], lambda alt: M.protokoll(alt, gesendet), {"eintraege": []}, "Mails")
    status["mails"] = {"geplant": len(plan), "gesendet": sum(1 for g in gesendet if g["ok"]),
                       "fehler": [g["fehler"] for g in gesendet if not g["ok"]][:3]}
    sp.aktualisieren(PFADE["scan"], lambda _: scan, {}, "Scan")
    sp.aktualisieren(PFADE["symbole"], lambda alt: dict(alt or {}, **cache), {}, "Symbole")
    sp.aktualisieren(PFADE["status"], lambda _: status, {}, "Status")
    _cache_schreiben(cache_pfad, speicher_neu)
    return status


def testmail(sp, jetzt, smtp_klasse=None, env=None, kerzen=None):
    """Einmalige Test-Mail (Workflow manuell starten, Haken "Test-Mail senden"). -> (ok, fehler)"""
    cfg = M.konfiguration(env)
    zeit = jetzt.isoformat(timespec="seconds")
    if not cfg:
        ok, fehler = False, "E-Mail nicht eingerichtet (Secrets SMTP_USER/SMTP_PASSWORD fehlen)"
        b = "[Test] Trading Intelligence"
    else:
        b, t, h, wahl = M.test_mail(sp.lesen(PFADE["scan"], {}), zeit)
        bild, pdf, name, vx = None, None, "test.pdf", None
        if wahl:
            e, r = wahl
            k = (kerzen or {}).get(e["symbol"]) or (_cache_lesen(CACHE).get(e["symbol"]) or {}).get("kerzen")
            try:
                vx = _vix(e["symbol"], kerzen) or (_cache_lesen(CACHE).get("^VIX") or {}).get("kerzen") \
                    if e["symbol"].startswith("^") else None
                bild = M.chart_png(k, e[r], r, f"TEST · {e['symbol']} · {r.upper()}", vx) if k else None
            except Exception:
                bild = None
            try:
                ber = M.signal_bericht("test", e, r, zeit, False)
                name = "TEST_" + ber["dateiname"]
                pdf = M.pdf_bericht(ber, k, e[r], vx if k else None)
            except Exception as ex:
                log.warning(f"Test-PDF: {type(ex).__name__}")
        ok, fehler = M.senden(cfg, M.nachricht(cfg, b, t, h, bild, pdf, name), smtp_klasse)
    sp.aktualisieren(PFADE["mails"], lambda alt: M.protokoll(alt, [{
        "zeit": zeit, "art": "test", "betreff": b, "schluessel": M.schluessel("test", zeit), "ok": ok,
        "fehler": fehler}]), {"eintraege": []}, "Test-Mail")
    return ok, fehler


def trigger_modell_laden(sp, jetzt, get, werte, einst, voll=None):
    """Trigger-Modell (Gewichte/Schwellen je Ebene): aus dem Speicher; zu Monatsbeginn (oder ohne Modell) neu
    berechnet - Walk-Forward nur aus Vergangenheit, mit HistData-Historie (Zwischenspeicher). Einfrieren moeglich."""
    import antizyklisch as AZ
    import ti_intraday as I
    import ti_trigger as TR
    import ti_asio_challenger as CC
    tm = sp.lesen(PFADE["trigger_modell"], None)
    if not tm:
        tm = TR.paket_modell()
    # ASIO Champion/Challenger: aktive Variante aus dem Register (Uebernahme/Ruecknahme wirkt sofort)
    akt = (sp.lesen(CC.REGISTER, None) or {}).get("aktiv") or {}
    if akt.get("modell_pfad") and (tm or {}).get("variante") != akt.get("id"):
        m = sp.lesen(akt["modell_pfad"], None)
        if m and m.get("indizes"):
            tm = dict(m, variante=akt["id"])
            sp.aktualisieren(PFADE["trigger_modell"], lambda _: tm, {}, f"Trigger-Modell: Variante {akt['id']}")
            log.info(f"ASIO: Variante {akt['id']} aktiv")
    faellig = not tm or (tm.get("stand") or "")[:7] < jetzt.strftime("%Y-%m")
    if voll is None:
        voll = faellig and not einst.get("gewichte_einfrieren")
    if not voll or not TRIGGER_NEUBERECHNUNG:
        return tm, False
    import requests as _rq
    se = _rq.Session()
    kerzen = {w["u"]["symbol"]: w["e"].get("kerzen") or [] for w in werte}
    fv, _ = AZ.fg_verlauf(sp.lesen("state/markt/sentiment.json", {}))
    fv = [(d, v) for d, v in fv if d >= (AZ.belastbar_ab(fv) or d)]
    erg, konf, minuten_je = {}, {}, {}
    for sym in I.INDIZES:                             # Historie schrittweise laden (hoechstens 8 Dateien je Lauf)
        st_ = {}
        minuten_je[sym] = I.histdata_laden(se, sym, jetzt, HISTDATA_CACHE, max_neu=8, status=st_)
        if not st_.get("vollstaendig"):
            log.info(f"HistData {sym}: noch {st_.get('fehlend')} Dateien - Modell wird spaeter neu berechnet")
            return tm, False
    with TR.parameter(akt.get("params")):              # monatliche Neuberechnung mit den Parametern der aktiven Variante
        for sym in I.INDIZES:
            k = TR.kerzen_je_ebene(sym, minuten_je[sym], kerzen.get(sym) or [], get, jetzt)
            erg[sym], konf[sym] = TR.alles(sym, k, kerzen.get("^VIX"), fv)
        neu = TR.modell(erg, konf, jetzt.isoformat(timespec="seconds"))
    if akt.get("id") and akt["id"] != "champion":
        neu["variante"] = akt["id"]
    sp.aktualisieren(PFADE["trigger_modell"], lambda _: json.loads(json.dumps(neu, default=float)), {}, "Trigger-Modell")
    protokoll = {"zeit": jetzt.isoformat(timespec="seconds"), "alt": (tm or {}).get("stand"), "neu": neu["stand"]}
    sp.aktualisieren("state/ti/trigger_modell_protokoll.json",
                     lambda alt: {"eintraege": ((alt or {}).get("eintraege") or [])[-200:] + [protokoll]},
                     {"eintraege": []}, "Trigger-Modell Protokoll")
    return neu, True


def trigger_lauf(sp, get, jetzt, werte, einst, mails_alt):
    """Live-Trigger je ausgewaehltem Index und Ebene + Gesamt; Verlauf und Mails bei Wechsel auf BUY/SHORT."""
    import antizyklisch as AZ
    import ti_intraday as I
    import ti_trigger as TR
    tm, neu = trigger_modell_laden(sp, jetzt, get, werte, einst)
    if not tm:
        return {"zeit": jetzt.isoformat(timespec="seconds"), "indizes": {}, "hinweis": "kein Trigger-Modell"}, []
    kerzen = {w["u"]["symbol"]: w["e"].get("kerzen") or [] for w in werte}
    fv, _ = AZ.fg_verlauf(sp.lesen("state/markt/sentiment.json", {}))
    alt = sp.lesen(PFADE["trigger"], {}) or {}
    aus = {"zeit": jetzt.isoformat(timespec="seconds"), "modell_stand": tm.get("stand"), "modell_neu": neu,
           "indizes": {}}
    plan, wechsel = [], []
    asio_kerzen, asio_neu = {}, []                        # ASIO: Kerzen fuer die Nachkontrolle, neue Signale
    lz_state, lz_warn = lebenszyklus_lauf(sp, jetzt)      # ASIO Etappe 3: Status je Muster (Sperren/Einschraenken)
    ext_log = sp.lesen(EXT.PFAD, SIG.leer())             # eingetragene MOB-Marken (projekt30)
    if lz_warn:
        plan.append(lz_warn)
    vers = ASIO.versionen(einst, tm.get("stand"))
    import ti_asio_challenger as CC
    akt_var = (sp.lesen(CC.REGISTER, None) or {}).get("aktiv") or {}
    vers["variante"] = akt_var.get("id") or "champion"
    auswahl = [s_ for s_ in (einst.get("indizes") or list(I.INDIZES)) if s_ in I.INDIZES]
    for sym in auswahl:
        mi = ((tm.get("indizes") or {}).get(sym)) or {}
        ebenen = {}
        for eb in TR.EBENEN:
            if eb == "1d":
                k = kerzen.get(sym) or []
                fg = TR.fg_reihe([x[0] for x in k], fv) if fv else None
                ebenen[eb] = TR.live(k, eb, (mi.get("ebenen") or {}).get(eb), kerzen.get("^VIX"), fg)
            else:
                k = I.yahoo_intraday(sym, eb, get, jetzt)
                ebenen[eb] = TR.live(k, eb, (mi.get("ebenen") or {}).get(eb))
            asio_kerzen[(sym, eb)] = k
            ebenen[eb].pop("zustaende", None)
        g, anz = TR.gesamt(ebenen)
        aus["indizes"][sym] = {"name": I.INDIZES[sym]["name"], "ebenen": ebenen, "gesamt": g, "gesamt_anzahl": anz}
        vorher = ((alt.get("indizes") or {}).get(sym) or {})
        for art, jetzt_z, vorher_z in [("gesamt", g, vorher.get("gesamt"))] + [
                (eb, ebenen[eb]["zustand"], ((vorher.get("ebenen") or {}).get(eb) or {}).get("zustand"))
                for eb in TR.EBENEN]:
            if jetzt_z != vorher_z and vorher_z is not None:
                w_ = {"zeit": aus["zeit"], "index": sym, "ebene": art, "von": vorher_z, "zu": jetzt_z}
                if art in ebenen and jetzt_z in ("BUY", "SHORT"):      # fuer die Signaluebersicht: wodurch, wo
                    e_ = ebenen[art]
                    rr = "long" if jetzt_z == "BUY" else "short"
                    w_.update({"kerze": e_.get("zeit"), "kurs": e_.get("kurs"),
                               "gruende": [[a_, float(b_)] for a_, b_ in (e_.get(f"{rr}_aktiv") or [])[:6] if b_ > 0],
                               "gegen": [[a_, float(b_)] for a_, b_ in
                                         (e_.get("short_aktiv" if rr == "long" else "long_aktiv") or [])[:4] if b_ > 0]})
                wechsel.append(w_)
        gate = einst.get("evidenz_gate", True)
        mindest = einst.get("evidenz_min", "A")
        ev = {eb: {r: TR.evidenz(((mi.get("ebenen") or {}).get(eb) or {}).get("trigger"), eb, r,
                                 TR.kosten_aus(einst, eb))
                   for r in ("long", "short")} for eb in TR.EBENEN}
        aus["indizes"][sym]["evidenz"] = ev
        kf = (mi.get("konfluenz") or {}).get("kennzahlen") or {}
        if g in ("BUY", "SHORT") and g != vorher.get("gesamt"):
            kg = kf.get(f"{'long' if g == 'BUY' else 'short'}_ergebnis_1d") or {}
            # Gesamt-Trigger: im Backtest bisher zu selten (n < 20) -> mit Evidenz-Gate keine Mail
            if not gate or (kg.get("n") or 0) >= TR.EVIDENZ_MIN_N and (kg.get("mittel") or 0) > 0:
                plan.append(_trigger_mail(sym, aus["indizes"][sym], mi, "Gesamt", jetzt))
        neu_eb, lz_grund = [], {}
        reg = ASIO.regime(kerzen.get(sym), kerzen.get("^VIX"))
        try:                                                # externe Marken (projekt30) nahe am Kurs: Hinweis in Mails
            aus["indizes"][sym]["extern_nahe"] = EXT.nahe(ext_log, sym, ebenen["15m"].get("kurs")
                                                          or ebenen["1d"].get("kurs"), jetzt)
        except Exception:
            pass
        # projekt30: Bezug jedes neuen Triggers zu MOB-Marken (bestaetigt / gegen) - fuer Mail, Uebersicht und ASIO
        mob = {}
        for eb in TR.EBENEN:
            z = ebenen[eb]["zustand"]
            if z in ("BUY", "SHORT") and z != ((vorher.get("ebenen") or {}).get(eb) or {}).get("zustand"):
                try:
                    mob[eb] = EXT.mob_bezug(ext_log, sym, "long" if z == "BUY" else "short",
                                            ebenen[eb].get("kurs"), jetzt)
                except Exception:
                    mob[eb] = None
        aus["indizes"][sym]["mob"] = {eb: m_ for eb, m_ in mob.items() if m_}
        for w_ in wechsel:
            if w_.get("index") == sym and mob.get(w_.get("ebene")):
                w_["mob"] = mob[w_["ebene"]]
        # Je Ebene (5/15/30/60 min, Tag): Mail beim Wechsel auf BUY/SHORT, wenn die Ebene in dieser Richtung
        # mindestens die eingestellte Evidenzstufe hat (ohne Gate: Tagesebene wie bisher per Waechter)
        for eb in TR.EBENEN:
            z = ebenen[eb]["zustand"]
            if z not in ("BUY", "SHORT") or z == ((vorher.get("ebenen") or {}).get(eb) or {}).get("zustand"):
                continue
            r = "long" if z == "BUY" else "short"
            if gate:
                ok = TR.stufe_erlaubt(ev[eb][r]["stufe"], mindest)
            else:
                w = ((((mi.get("ebenen") or {}).get(eb) or {}).get("waechter") or {}).get(r) or {}).get("status")
                ok = eb == "1d" and w == "zuverlässig"
            if ok and akt_var.get("filter") == "nur_mit_trend" and (r == "long") != (reg.get("trend") == "über SMA 200"):
                ok, lz_grund[eb] = False, f"Variante {akt_var.get('id')}: nur Signale mit dem Trend"
            elif ok:
                ok, lz_grund[eb], hinweis = LZ.erlaubt(lz_state, sym, eb, r, reg.get("trend"))
                if hinweis:
                    aus["indizes"][sym].setdefault("lz_hinweis", {})[eb] = hinweis
            if ok and not _kuerzlich_gemeldet(mails_alt, f"trigger:{sym}:{eb}:{r}", jetzt, eb):
                neu_eb.append(eb)
        # ASIO: jeden neuen BUY/SHORT-Trigger registrieren - ausgegeben (Mail) oder gefiltert (nur protokolliert)
        for eb in TR.EBENEN:
            z = ebenen[eb]["zustand"]
            if z not in ("BUY", "SHORT") or z == ((vorher.get("ebenen") or {}).get(eb) or {}).get("zustand") \
                    or not ebenen[eb].get("zeit"):
                continue
            r = "long" if z == "BUY" else "short"
            if eb in neu_eb:
                status, grund = "ausgegeben", "Mail"
            elif gate and not TR.stufe_erlaubt(ev[eb][r]["stufe"], mindest):
                status, grund = "gefiltert", f"Evidenz {ev[eb][r]['stufe']} unter Mindeststufe {mindest}"
            elif lz_grund.get(eb):
                status, grund = "gefiltert", lz_grund[eb]
            else:
                status, grund = "gefiltert", "Flattersperre oder Regel ohne Gate"
            k_ = TR.kosten_aus(einst, eb)
            sd = ASIO.signal_daten(sym, I.INDIZES[sym]["name"], eb, ebenen[eb], r, ev[eb][r], status, grund, einst,
                                   vers, reg, jetzt, 0.0 if k_ is None else k_)
            sd["mob"] = mob.get(eb)                     # Bezug zu projekt30-Marken (fuer die Auswertung in ASIO)
            asio_neu.append((ASIO.signal_id(sym, eb, ebenen[eb]["zeit"], r), sd))
        # mehrere Ebenen im selben Lauf -> eine Sammelmail je Index (weniger Mails, alles auf einen Blick)
        if len(neu_eb) == 1:
            plan.append(_trigger_mail(sym, aus["indizes"][sym], mi, "Tag" if neu_eb[0] == "1d" else neu_eb[0],
                                      jetzt, neu_eb[0]))
        elif neu_eb:
            plan.append(_sammel_mail(sym, aus["indizes"][sym], mi, neu_eb, jetzt))
    verlauf = ((alt.get("verlauf") or []) + wechsel)[-1000:]
    aus["verlauf"] = verlauf
    aus["asio"] = asio_lauf(sp, asio_neu, asio_kerzen, jetzt)
    em = extern_lauf(sp, {s_: asio_kerzen.get((s_, "15m")) or [] for s_ in auswahl}, aus, jetzt)
    if em:
        plan.append(em)
    kv = kanal_agent(sp, get, jetzt)                    # projekt30-Kanal: neue Analysevideos melden
    if kv:
        plan.append(kv)
    sp.aktualisieren(PFADE["trigger"], lambda _: json.loads(json.dumps(aus, default=float)), {}, "Trigger")
    return aus, [p for p in plan if p]


_REKON = {}


def lebenszyklus_lauf(sp, jetzt):
    """ASIO Etappe 3: Muster neu bewerten, automatisch abstufen/einschraenken/sperren, Lockerungen nur vorschlagen.
    -> (state, Warn-Mail-Plan oder None). Fehler stoppen den Lauf nicht (dann gilt der gespeicherte Zustand)."""
    import ti_asio_analyse as X
    alt = sp.lesen(LZ.PFAD, None) or LZ.leer()
    try:
        if LEBENSZYKLUS_REKON is not None:
            _REKON["d"] = LEBENSZYKLUS_REKON
        elif "d" not in _REKON:
            _REKON["d"] = ASIO.rekonstruktion_laden() or {}
        faelle = X.faelle_sammeln(_REKON["d"], sp.lesen(ASIO.PFAD, SIG.leer()))
        if not faelle:
            return alt, None
        neu, eintraege = LZ.abgleichen(alt, LZ.bewerten(faelle), jetzt)
    except Exception as ex:
        log.warning(f"ASIO-Lebenszyklus: {type(ex).__name__}: {ex}")
        return alt, None

    def ohne_stand(s):
        return {k: v for k, v in (s or {}).items() if k != "stand"}
    if eintraege or ohne_stand(neu) != ohne_stand(alt):
        try:
            sp.aktualisieren(LZ.LOG_PFAD, lambda l_: LZ.log_anhaengen(
                l_ if isinstance(l_, dict) and isinstance(l_.get("eintraege"), list) else SIG.leer(), eintraege,
                jetzt.isoformat(timespec="seconds")) if eintraege else None, SIG.leer(), "ASIO-Änderungslog")
            sp.aktualisieren(LZ.PFAD, lambda _: neu, LZ.leer(), "ASIO-Lebenszyklus")
        except SIG.KettenFehler as ex:              # Aenderungslog manipuliert: Zustand nicht aendern, melden
            log.error(f"ASIO-Lebenszyklus: {ex}")
            return alt, None
    w = LZ.warn_mail(eintraege, _muster_name)
    if not w:
        return neu, None
    betreff, text = w
    return neu, {"art": "system", "schluessel": M.schluessel("asio-lz", *[(a, k, d.get("zeit")) for a, k, d in eintraege]),
                 "betreff": betreff, "text": text, "html": None, "bild_von": None, "signal_id": None}


def _muster_name(k):
    import ti_intraday as I
    import ti_trigger as TR
    sym, eb, r = LZ._teile(k)
    return f"{I.INDIZES.get(sym, {}).get('name', sym)} · {TR.EBENE_NAME.get(eb, eb)} · {r.upper()}"


def extern_lauf(sp, kerzen15, trigger_aus, jetzt):
    """Eingetragene MOB-Marken pruefen (erreicht, gehalten/gebrochen) -> Mail-Plan bei neu erreichten Marken."""
    erg = {}

    def aendern(alt):
        lg = alt if isinstance(alt, dict) and isinstance(alt.get("eintraege"), list) else SIG.leer()
        neu = EXT.pruefen(lg, kerzen15, jetzt)
        erg["neu"] = neu
        if not neu:
            return None
        erg["log"] = SIG.anhaengen(lg, neu, jetzt.isoformat(timespec="seconds"))
        return erg["log"]
    try:
        sp.aktualisieren(EXT.PFAD, aendern, SIG.leer(), "Externe Marken")
    except Exception as ex:
        log.warning(f"Externe Marken: {type(ex).__name__}: {ex}")
        return None
    if not erg.get("neu"):
        return None
    import ti_intraday as I
    m = EXT.mail_erreicht(erg["neu"], erg["log"], (trigger_aus or {}).get("indizes"),
                          lambda s_: I.INDIZES.get(s_, {}).get("name", s_))
    if not m:
        return None
    betreff, text = m
    ids = [k for a, k, _ in erg["neu"] if a == "erreicht"]
    return {"art": "marke", "schluessel": M.schluessel("marke", *ids), "betreff": betreff, "text": text,
            "html": None, "bild_von": None, "signal_id": None, "signal_ids": [f"marke:{k}" for k in ids]}


def kanal_agent(sp, get, jetzt):
    """Kanal-Agent projekt30.de: neue Videos erkennen, alte (nicht erreichte) Marken ablaufen lassen, Mail mit
    Direktlink zum Eintragen. -> Mail-Plan oder None. Fehler stoppen den Lauf nicht."""
    try:
        alt_z = sp.lesen(EXT.VIDEO_PFAD, {}) or {}
        neu, zust = EXT.kanal_pruefen(get, alt_z, jetzt)
        if {k: v for k, v in zust.items() if k != "letzte_pruefung"} != \
                {k: v for k, v in alt_z.items() if k != "letzte_pruefung"}:   # nur bei Aenderung schreiben
            sp.aktualisieren(EXT.VIDEO_PFAD, lambda _: zust, {}, "Kanal-Agent projekt30")
        an = [v for v in neu if EXT.ist_analyse(v["titel"])]
        if not an:
            return None
        abg = []

        def ablauf(alt):
            lg = alt if isinstance(alt, dict) and isinstance(alt.get("eintraege"), list) else SIG.leer()
            e = EXT.ablauf_durch_neues_video(lg, max(an, key=lambda v: v["datum"]), jetzt)
            abg.extend(e)
            return SIG.anhaengen(lg, e, jetzt.isoformat(timespec="seconds")) if e else None
        sp.aktualisieren(EXT.PFAD, ablauf, SIG.leer(), "Externe Marken: Ablauf")
        m = EXT.mail_neues_video(an, M.APP_URL, len(abg))
    except Exception as ex:
        log.warning(f"Kanal-Agent: {type(ex).__name__}: {ex}")
        return None
    if not m:
        return None
    return {"art": "marke", "schluessel": M.schluessel("video", *[v["id"] for v in an]), "betreff": m[0],
            "text": m[1], "html": None, "bild_von": None, "signal_id": None}


def asio_lauf(sp, neue_signale, kerzen, jetzt):
    """ASIO Etappe 1: neue Signale registrieren und offene Signale nachkontrollieren (append-only, Hash-Kette).
    -> Herzschlag {"zeit", "neu", "pruefungen", "offen", "fehler"}"""
    herz = {"zeit": jetzt.isoformat(timespec="seconds"), "neu": 0, "pruefungen": 0, "offen": None, "fehler": None}

    def aendern(alt):
        log = alt if isinstance(alt, dict) and isinstance(alt.get("eintraege"), list) else SIG.leer()
        ok, nr = SIG.kette_pruefen(log)
        if not ok:
            raise SIG.KettenFehler(f"ASIO-Log ab Eintrag {nr} verändert – Schreiben verweigert")
        neu = ASIO.registrieren(log, neue_signale)
        zwischen = SIG.anhaengen(log, neu, herz["zeit"]) if neu else log
        pr = ASIO.nachkontrolle(zwischen, kerzen, jetzt)
        herz["neu"], herz["pruefungen"] = len(neu), len(pr)
        fertig = SIG.anhaengen(zwischen, pr, herz["zeit"]) if pr else zwischen
        herz["offen"] = sum(1 for s in ASIO.stand(fertig).values() if not s["ende"])
        return fertig if (neu or pr) else None          # nichts Neues -> kein Schreibvorgang
    try:
        sp.aktualisieren(ASIO.PFAD, aendern, SIG.leer(), "ASIO-Log")
    except SIG.KettenFehler as ex:                 # manipuliertes Log: nichts schreiben, Stoerung melden
        herz["fehler"] = str(ex)
        log.error(f"ASIO: {ex}")
    except Exception as ex:
        herz["fehler"] = type(ex).__name__
        log.warning(f"ASIO: {type(ex).__name__}: {ex}")
    return herz


def _kuerzlich_gemeldet(log, sid, jetzt, eb):
    """Sperre gegen Flattern: dieselbe Ebene/Richtung hoechstens einmal je Haltedauer (Tag: 5 Tage) melden."""
    sperre = {"5m": 1, "15m": 2, "30m": 4, "60m": 7, "1d": 120}.get(eb, 4)
    for e in reversed((log or {}).get("eintraege") or []):
        if (e.get("signal_id") == sid or sid in (e.get("signal_ids") or [])) and e.get("ok"):
            try:
                t = datetime.datetime.fromisoformat(e["zeit"])
            except (KeyError, ValueError):
                continue
            return (jetzt - t).total_seconds() < sperre * 3600
    return False


def _trigger_mail(sym, d, mi, art, jetzt, eb=None):
    """Mail bei Wechsel auf BUY/SHORT (Gesamt oder eine Ebene) mit Begruendung je Ebene und Backtest-Kennzahlen."""
    import ti_trigger as TR
    if eb:
        return _ebenen_mail(sym, d, mi, eb, jetzt)
    z = d["gesamt"] if art == "Gesamt" else d["ebenen"]["1d"]["zustand"]
    r = "long" if z == "BUY" else "short"
    zeilen = []
    for eb in TR.EBENEN:
        e = d["ebenen"].get(eb) or {}
        m = ((mi.get("ebenen") or {}).get(eb)) or {}
        kz = (m.get("kennzahlen") or {}).get(f"{r}_alle") or {}
        w = ((m.get("waechter") or {}).get(r) or {}).get("status", "–")
        gr = ", ".join(T_name(x) for x, _ in (e.get(f"{r}_aktiv") or [])[:4]) or "–"
        zeilen.append(f"{eb:>4}: {e.get('zustand', '–'):<13} seit {e.get('seit', '–')} · Signale: {gr} · Backtest "
                      f"{kz.get('n', 0)} Trigger, {_q(kz.get('quote'))} positiv (Basis {_q(kz.get('basis_quote'))}), "
                      f"Ø {_p(kz.get('mittel'))} · Wächter: {w}")
    kf = ((mi.get("konfluenz") or {}).get("kennzahlen") or {}).get(f"{r}_ergebnis_1d") or {}
    betreff = f"[Trigger] {z} {d['name']} – {art}" + (f" ({d['gesamt_anzahl']}/5 Ebenen)" if art == "Gesamt" else "")
    text = (f"{art}-Trigger {z} für {d['name']} ({jetzt.isoformat(timespec='minutes')}).\n\n" + "\n".join(zeilen)
            + f"\n\nGesamt-Trigger im Backtest (bis Schluss nächster Handelstag): {kf.get('n', 0)} Fälle, "
              f"{_q(kf.get('quote'))} positiv, Ø {_p(kf.get('mittel'))}.\n"
            f"Chart: {M.link(sym, r)}\n\nKeine Anlageberatung. Es werden keine Orders ausgeführt.")
    lang = r == "long"
    karte = {"titel": f"{z} · {d['name']}", "richtung": r, "test": False, "link": M.link(sym, r),
             "untertitel": f"{art}-Trigger · {sym} · {jetzt.isoformat(timespec='minutes')}",
             "tun": (f"{'Kauf' if lang else 'Short'}-Trigger ausgelöst"
                     + (f" auf {d['gesamt_anzahl']} von 5 Zeitebenen" if art == "Gesamt" else " auf Tagesebene")
                     + " – Lage im Chart prüfen. Es wird keine Order ausgeführt."),
             "kacheln": [("Ebenen aktiv", f"{d.get('gesamt_anzahl', '–')} / 5"),
                         ("Backtest-Fälle", str(kf.get("n", 0))), ("davon positiv", _q(kf.get("quote"))),
                         ("Ø Ergebnis", _p(kf.get("mittel")))],
             "guete": (("gruen" if (d.get("evidenz") or {}).get("1d", {}).get(r, {}).get("stufe") == "A" else "gelb"),
                       ((d.get("evidenz") or {}).get("1d", {}).get(r, {}).get("text") or "Evidenz unbekannt")
                       + " (Tagesebene, nicht überlappende Trigger seit 1990)"),
             "warum": "; ".join(dict.fromkeys(T_name(x) for eb in TR.EBENEN for x, _ in
                                               ((d["ebenen"].get(eb) or {}).get(f"{r}_aktiv") or [])[:3])) or None,
             "details": [(eb, zl.split(": ", 1)[1]) for eb, zl in zip(TR.EBENEN, zeilen)] + [("Dashboard", M.link(sym, r))],
             "dateiname": f"{sym.lstrip('^')}_trigger_{jetzt.strftime('%Y-%m-%d_%H%M')}.pdf"}
    return {"art": "einstieg", "schluessel": M.schluessel("trigger", sym, art, z, d["ebenen"]["5m"].get("zeit")),
            "betreff": betreff, "text": text, "html": M.karte_html(karte), "bild_von": (sym, None, r),
            "signal_id": None, "bericht": karte}


def _ebenen_mail(sym, d, mi, eb, jetzt):
    """Trigger-Mail fuer eine Ebene (Daytrading 5-60 min oder Tag) mit Evidenz und Haltedauer."""
    import ti_trigger as TR
    e = d["ebenen"].get(eb) or {}
    z = e.get("zustand")
    r = "long" if z == "BUY" else "short"
    lang = r == "long"
    ev = ((d.get("evidenz") or {}).get(eb) or {}).get(r) or {}
    name = TR.EBENE_NAME[eb]
    gruende = [T_name(x) for x, b in (e.get(f"{r}_aktiv") or [])[:5] if b > 0]
    gegen = [T_name(x) for x, b in (e.get("short_aktiv" if lang else "long_aktiv") or [])[:3] if b > 0]
    andere = ", ".join(f"{TR.EBENE_NAME[x]}: {(d['ebenen'].get(x) or {}).get('zustand', '–')}" for x in TR.EBENEN
                       if x != eb)
    stat = (f"{ev.get('n', 0)} frühere Trigger, {_q(ev.get('quote'))} positiv, Ø {_p(ev.get('mittel'))} je Trigger "
            f"(Kosten {_p(ev.get('kosten'))}, nicht überlappend)")
    hinweis = (d.get("lz_hinweis") or {}).get(eb)
    nahe_m = d.get("extern_nahe") or []
    mb = (d.get("mob") or {}).get(eb)
    betreff = (("⭐ MOB-bestätigt · " if (mb or {}).get("bezug") == "bestätigt" else "")
               + f"[Trigger {name}] {z} {d['name']} · Evidenz {ev.get('stufe', '–')}"
               + (" · ⚠️ gegen MOB-Marke" if (mb or {}).get("bezug") == "gegen" else "")
               + (f" · {hinweis}" if hinweis else ""))
    kurs = e.get("kurs")
    text = (f"{name}-Trigger {z} für {d['name']} ({e.get('zeit') or jetzt.isoformat(timespec='minutes')}).\n"
            f"Kurs bei Auslösung: {M._de(kurs)}\nHaltedauer im Backtest: {TR.HALTEDAUER[eb]}\n"
            f"{ev.get('text', '')}: {stat}\nTragende Signale: {', '.join(gruende) or '–'}\n"
            f"Dagegen: {', '.join(gegen) or '–'}\nAndere Ebenen: {andere}\n"
            + (f"projekt30: {'BESTÄTIGT durch' if mb['bezug'] == 'bestätigt' else 'ACHTUNG – gegen'} {mb['grund']}\n"
               if mb else "")
            + (f"Nahe MOB-Marken (projekt30): {'; '.join(x['art_text'] + ' ' + M._de(x['wert'], 0) for x in nahe_m)}\n"
               if nahe_m else "") + f"Chart: {M.link(sym, r)}\n\n"
            "Keine Anlageberatung. Es werden keine Orders ausgeführt.")
    karte = {"titel": f"{z} · {d['name']} · {name}", "richtung": r, "test": False, "link": M.link(sym, r),
             "untertitel": f"Trigger {name} · {sym} · Kerze {e.get('zeit') or '–'} · Kurs {M._de(kurs)}",
             "tun": (f"{'Kauf' if lang else 'Short'}-Signal auf {name}: im Backtest im Schnitt "
                     f"{'gelohnt' if (ev.get('mittel') or 0) > 0 else 'nicht gelohnt'} bei einer Haltedauer von "
                     f"{TR.HALTEDAUER[eb]}. Lage im Chart prüfen."),
             "kacheln": [("Kurs", M._de(kurs)), ("Haltedauer", TR.HALTEDAUER[eb].replace("ca. ", "")),
                         ("Treffer früher", _q(ev.get("quote"))), ("Ø je Trigger", _p(ev.get("mittel")))],
             "guete": ({"A": "gruen", "B": "gelb"}.get(ev.get("stufe"), "rot"),
                       (ev.get("text") or "Evidenz unbekannt") + f" – {stat}"),
             "warum": ", ".join(gruende) or None,
             "details": [("Ebene", name), ("Evidenz", f"{ev.get('text', '–')}: {stat}"),
                         ("Untere 90-%-Grenze je Trigger", _p(ev.get("unten"))),
                         ("Tragende Signale", ", ".join(gruende) or "–"), ("Dagegen", ", ".join(gegen) or "–"),
                         ("Andere Ebenen", andere)]
                        + ([("projekt30-Bezug", ("bestätigt durch " if mb["bezug"] == "bestätigt" else "gegen ")
                             + mb["grund"])] if mb else [])
                        + ([("Nahe MOB-Marken (projekt30)", "; ".join(f"{x['art_text']} {M._de(x['wert'], 0)}"
                                                                      for x in nahe_m))] if nahe_m else [])
                        + [("Dashboard", M.link(sym, r))],
             "dateiname": f"{sym.lstrip('^')}_{eb}_{jetzt.strftime('%Y-%m-%d_%H%M')}.pdf"}
    return {"art": "einstieg", "schluessel": M.schluessel("trigger", sym, eb, z, e.get("zeit")),
            "betreff": betreff, "text": text, "html": M.karte_html(karte), "bild_von": (sym, None, r),
            "signal_id": f"trigger:{sym}:{eb}:{r}", "bericht": karte}


def _sammel_mail(sym, d, mi, ebenen, jetzt):
    """Eine Mail fuer mehrere gleichzeitig ausgeloeste Ebenen eines Index (je Ebene eine Karte)."""
    import ti_trigger as TR
    teile = [_ebenen_mail(sym, d, mi, eb, jetzt) for eb in ebenen]
    kurz = " · ".join(f"{TR.EBENE_NAME[eb]} {(d['ebenen'].get(eb) or {}).get('zustand')} "
                      f"({(((d.get('evidenz') or {}).get(eb) or {}).get('long' if (d['ebenen'].get(eb) or {}).get('zustand') == 'BUY' else 'short') or {}).get('stufe', '–')})"
                      for eb in ebenen)
    beste = min(teile, key=lambda p: "ABC".index(p["betreff"].rsplit("Evidenz ", 1)[-1][:1] or "C"))
    return {"art": "einstieg", "schluessel": M.schluessel("trigger-sammel", *[p["schluessel"] for p in teile]),
            "betreff": ("⭐ MOB-bestätigt · " if any(((d.get("mob") or {}).get(eb) or {}).get("bezug") == "bestätigt"
                                                    for eb in ebenen) else "") + f"[Trigger] {d['name']}: {kurz}",
            "text": "\n\n――――――――\n\n".join(p["text"] for p in teile),
            "html": "<br>".join(p["html"] if p is beste else
                                p["html"].replace("<img src='cid:chart' style='max-width:100%' alt='Chart'>", "")
                                for p in teile),
            "bild_von": beste["bild_von"], "signal_id": None, "signal_ids": [p["signal_id"] for p in teile],
            "bericht": dict(beste["bericht"], details=[z for p in teile for z in p["bericht"]["details"]
                                                       if z[0] != "Dashboard"] + [("Dashboard", M.link(sym, "long"))])}


def T_name(x):
    import ti_technik as T
    return {"FG_extreme_angst": "Fear & Greed extreme Angst", "FG_extreme_gier": "Fear & Greed extreme Gier"}.get(
        x, T.NAMEN.get(x, x))


def _q(x):
    return "–" if x is None else f"{round(x * 100)} %"


def _p(x):
    return "–" if x is None else f"{x * 100:+.2f} %".replace(".", ",")


def main():
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    if not GITHUB_REPO or not GITHUB_TOKEN:
        log.error("STATE_REPO/GH_STATE_TOKEN fehlen")
        return 1
    sp = Speicher()
    test_fehler = None
    if str(os.environ.get("TI_TESTMAIL", "")).lower() == "true":
        ok, test_fehler = testmail(sp, jetzt)
        hinweis = (M.konfiguration() or {}).get("an_hinweis")
        log.info(("Test-Mail gesendet" if ok else f"Test-Mail fehlgeschlagen: {test_fehler}")
                 + (f" · {hinweis}" if hinweis else ""))
    try:
        status = lauf(sp, requests.get, jetzt)
    except Exception as ex:                          # letzter Schutz: Stoerung dokumentieren und melden
        log.exception("Lauf abgebrochen")
        status = {"zeit": jetzt.isoformat(timespec="seconds"), "zustand": "gestört",
                  "kritisch": [f"Lauf abgebrochen: {type(ex).__name__}: {str(ex)[:200]}"], "agenten": {}, "quellen": {}}
        try:
            sp.aktualisieren(PFADE["status"], lambda _: status, {}, "Status (Fehler)")
            mails_alt = sp.lesen(PFADE["mails"], {"eintraege": []})
            schl = M.schluessel("system", *status["kritisch"])
            cfg = M.konfiguration()
            if cfg and M.system_faellig(mails_alt, schl, jetzt):
                b, t, _ = M.system_mail(status, status["zeit"])
                ok, fehler = M.senden(cfg, M.nachricht(cfg, b, t))
                sp.aktualisieren(PFADE["mails"], lambda alt: M.protokoll(alt, [{
                    "zeit": status["zeit"], "art": "system", "betreff": b, "schluessel": schl, "ok": ok,
                    "fehler": fehler}]), {"eintraege": []}, "Mails")
        except Exception:
            log.exception("Status/Systemmail nicht geschrieben")
        return 1
    log.info(f"Lauf fertig: {status.get('zustand')} · Mails {status.get('mails')}")
    if test_fehler:
        log.error(f"Test-Mail fehlgeschlagen: {test_fehler}")
        return 1                                    # der Scan lief trotzdem; der Lauf meldet den Mail-Fehler
    return 0


if __name__ == "__main__":
    sys.exit(main())
