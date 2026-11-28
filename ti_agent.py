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
import ti_daten as TD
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
         "einst": "state/ti/einstellungen.json", "symbole": "state/ti/symbole.json", "mails": M.PFAD}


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
                         "bild_von": (e["symbol"], e[r], r), "signal_id": sid})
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


def mails_versenden(plan, werte, cfg, jetzt, smtp_klasse=None):
    kerzen = {w["u"]["symbol"]: w["e"].get("kerzen") or [] for w in werte}
    eintraege = []
    for p in plan:
        bild = None
        if p.get("bild_von"):
            sym, x, r = p["bild_von"]
            try:
                bild = M.chart_png(kerzen.get(sym), x, r, f"{sym} · {r.upper()} · Score {x['score']}")
            except Exception as ex:
                log.warning(f"Chart-Bild {sym}: {type(ex).__name__}")
        if cfg:
            ok, fehler = M.senden(cfg, M.nachricht(cfg, p["betreff"], p["text"], p.get("html"), bild), smtp_klasse)
        else:
            ok, fehler = False, "E-Mail nicht eingerichtet (Secrets SMTP_USER/SMTP_PASSWORD fehlen)"
        eintraege.append({"zeit": jetzt.isoformat(timespec="seconds"), "art": p["art"], "betreff": p["betreff"],
                          "schluessel": p["schluessel"], "signal_id": p.get("signal_id"), "ok": ok, "fehler": fehler,
                          "bild": bool(bild)})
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
    status["email"] = "eingerichtet" if cfg else "nicht eingerichtet (Secrets SMTP_USER/SMTP_PASSWORD fehlen)"
    plan = mails_planen(scan, db_geschrieben or db_neu, werte, mails_alt, dict(A.EINSTELLUNGEN, **einst), modell, jetzt)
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
        bild = None
        if wahl:
            e, r = wahl
            k = (kerzen or {}).get(e["symbol"]) or (_cache_lesen(CACHE).get(e["symbol"]) or {}).get("kerzen")
            try:
                bild = M.chart_png(k, e[r], r, f"TEST · {e['symbol']} · {r.upper()}") if k else None
            except Exception:
                bild = None
        ok, fehler = M.senden(cfg, M.nachricht(cfg, b, t, h, bild), smtp_klasse)
    sp.aktualisieren(PFADE["mails"], lambda alt: M.protokoll(alt, [{
        "zeit": zeit, "art": "test", "betreff": b, "schluessel": M.schluessel("test", zeit), "ok": ok,
        "fehler": fehler}]), {"eintraege": []}, "Test-Mail")
    return ok, fehler


def main():
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    if not GITHUB_REPO or not GITHUB_TOKEN:
        log.error("STATE_REPO/GH_STATE_TOKEN fehlen")
        return 1
    sp = Speicher()
    if str(os.environ.get("TI_TESTMAIL", "")).lower() == "true":
        ok, fehler = testmail(sp, jetzt)
        log.info("Test-Mail gesendet" if ok else f"Test-Mail fehlgeschlagen: {fehler}")
        if not ok:
            return 1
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
