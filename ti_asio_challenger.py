"""ASIO Etappe 4 - Champion/Challenger: Varianten der Signaltechnik im Hintergrund testen, nur mit Freigabe uebernehmen.

Champion   = die aktive, freigegebene Variante des Trigger-Modells (Standard: Quantil 0,97, Daempfung 30, alle Signale).
Challenger = eine Variante aus dem festen Optimierungsraum v1 (unten). Jede Variante wird nur EINMAL getestet; das
             Ergebnis (auch ein Misserfolg) steht im Optimierungslog. Verworfene Varianten werden nicht erneut getestet.

Gleiche Bedingungen: Champion und Challenger laufen im selben Lauf auf denselben Kerzen (Walk-Forward, nur
Vergangenheit), werden nach denselben Regeln v1 (ti_asio) bewertet und auf unabhaengigen Faellen verglichen.
Zeitraeume: Auswahl = bis 2024-12-31, Pruefzeitraum (Holdout) = ab 2025-01-01. Der Holdout wird je Variante nur einmal
ausgewertet.

Freigaberegeln v1 - ein Challenger ist nur "freigabefaehig", wenn ALLE erfuellt sind:
  1 Datengrundlage   je mindestens 300 (Auswahl) und 100 (Holdout) unabhaengige Faelle
  2 Out-of-Sample    Holdout: Ø je Signal besser, einseitiger Welch-Test p < 0,10 (Benjamini-Hochberg ueber den Lauf)
  3 Walk-Forward     auch im Auswahlzeitraum besser
  4 keine Ueberanpassung  in mindestens 2 von 3 Dritteln des Auswahlzeitraums besser und mindestens 50 % der Signale
  5 wirtschaftlich   Holdout: mind. +0,01 %-Punkte je Signal und Summe aller Ergebnisse nicht kleiner
  6 Risiko           Holdout: groesster Rueckgang hoechstens 20 % tiefer, laengste Verlustserie hoechstens +2
  7 Stresstests      in Krisenfenstern (2011-08, 2015-08, 2018-Q4, 2020-02/04, 2022) nicht schlechter als -0,05 %-Punkte
                     (unter 10 Faellen: nicht pruefbar, zaehlt als bestanden und wird so ausgewiesen)
  8 Wiederherstellungspunkt  das bisherige Champion-Modell wird vor der Uebernahme gesichert (bei Aktivierung)
  9 dokumentiert     Eintrag im Optimierungslog (Hash-Kette)
 10 Freigabe         Uebernahme NUR durch den Nutzer in der App (keine automatische Aufwertung)
Automatische Ruecknahme (erlaubt, da Abstufung): wenn ein uebernommener Challenger live nach mind. 30 unabhaengigen
Faellen signifikant negativ ist (t <= -1,96), wird der vorherige Champion wiederhergestellt.
Keine realen Trades; alle Ergebnisse sind simuliert, ohne Kosten.
"""
import datetime
import json
import math
import os

import ti_asio as ASIO
import ti_asio_analyse as X
import ti_signale as SIG

REGISTER = "state/ti/asio_register.json"
OPT_LOG = "state/ti/asio_optimierung.json"
MODELL_ORDNER = "state/ti/asio_modelle"
RAUM_VERSION = "v1"
HOLDOUT = "2025-01-01"
MAX_JE_LAUF = 2
STRESS = [("2011-08-01", "2011-10-31", "Euro-Schuldenkrise"), ("2015-08-10", "2015-09-30", "China-Abwertung"),
          ("2018-10-01", "2018-12-31", "Zinsangst 2018"), ("2020-02-19", "2020-04-30", "Covid-Crash"),
          ("2022-01-01", "2022-12-31", "Bärenmarkt 2022")]
FAMILIEN_TEXT = {"momentum": "Momentum (RSI/MACD)", "trend": "Trend (EMA/SMA)", "extrem": "Extremwerte",
                 "bollinger": "Bollinger", "fehlausbruch": "Fehlausbrüche", "struktur": "Marktstruktur",
                 "volumen": "Volumen", "ausbruch": "Ausbrüche", "kerze": "Umkehrkerzen", "muster": "Chartmuster",
                 "luecke": "Kurslücken", "sentiment": "VIX-Signale", "widerstand": "Widerstand",
                 "fear_greed": "Fear & Greed"}


def raum():
    """Optimierungsraum v1 in fester Reihenfolge (jede Variante hat einen klaren, messbaren Zweck)."""
    v = [{"id": "nur_trend", "params": {}, "filter": "nur_mit_trend",
          "text": "Nur Signale mit dem Trend (Long über / Short unter SMA 200)",
          "zweck": "Fehlerursache „gegen den Trend“ (Etappe 2) für alle Muster beheben"},
         {"id": "q095", "params": {"quantil": 0.95}, "text": "Auslöseschwelle lockerer (Quantil 0,95)",
          "zweck": "mehr, früher erkannte Signale – lohnt sich das?"},
         {"id": "q099", "params": {"quantil": 0.99}, "text": "Auslöseschwelle strenger (Quantil 0,99)",
          "zweck": "weniger, dafür stärkere Signale"},
         {"id": "d10", "params": {"daempfung": 10}, "text": "Gewichte reagieren schneller (Dämpfung 10)",
          "zweck": "neue Muster schneller berücksichtigen"},
         {"id": "d60", "params": {"daempfung": 60}, "text": "Gewichte stabiler (Dämpfung 60)",
          "zweck": "Zufallsschwankungen weniger übernehmen"}]
    for fam, text in FAMILIEN_TEXT.items():
        v.append({"id": f"ohne_{fam}", "params": {"ohne": [fam]}, "text": f"ohne {text}",
                  "zweck": f"Ablationstest: Bringt die Familie „{text}“ einen Beitrag?"})
    return v


def leeres_register():
    import ti_trigger as TR
    return {"version": RAUM_VERSION, "aktiv": {"id": "champion", "params": dict(TR.CHAMPION), "filter": None,
                                               "seit": None, "modell_pfad": None, "text": "Standard (Champion v1)"},
            "historie": [], "kandidaten": {}, "getestet": [], "letzter_lauf": None}


def naechste(register, n=MAX_JE_LAUF):
    """Noch nicht getestete Varianten (verworfene/getestete kommen nicht erneut)."""
    g = set((register or {}).get("getestet") or [])
    return [v for v in raum() if v["id"] not in g][:n]


# ---------------------------------------------------------------------------------------------------- Vergleich
def _eff(faelle):
    return [f for f in X.cluster_markieren([dict(f) for f in faelle if f.get("netto") is not None]) if f.get("erster")]


def _kz(w):
    n = len(w)
    if not n:
        return {"n": 0, "mittel": None, "summe": 0.0, "sd": None, "dd": 0.0, "serie": 0}
    m = sum(w) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in w) / (n - 1)) if n > 1 else 0.0
    s = spitze = dd = 0.0
    serie = best = 0
    for x in w:
        s += x
        spitze = max(spitze, s)
        dd = min(dd, s - spitze)
        serie = serie + 1 if x <= 0 else 0
        best = max(best, serie)
    return {"n": n, "mittel": m, "summe": sum(w), "sd": sd, "dd": dd, "serie": best}


def _welch_p(a, b):
    """einseitig: P(a > b) nicht nur Zufall -> p"""
    if a["n"] < 2 or b["n"] < 2 or a["sd"] is None or b["sd"] is None:
        return 1.0
    se = math.sqrt(a["sd"] ** 2 / a["n"] + b["sd"] ** 2 / b["n"])
    if se <= 0:
        return 1.0
    t = (a["mittel"] - b["mittel"]) / se
    return 0.5 * math.erfc(t / math.sqrt(2))


def _zeitraum(faelle, von=None, bis=None):
    return [f for f in faelle if (von is None or str(f["kerze"])[:10] >= von) and (bis is None or str(f["kerze"])[:10] < bis)]


def vergleichen(champ, chall):
    """Kennzahlen beider Varianten je Zeitraum (unabhaengige Faelle, zeitlich sortiert) -> dict"""
    ce, he = _eff(champ), _eff(chall)

    def w(fl):
        return [f["netto"] for f in sorted(fl, key=lambda f: str(f["kerze"]))]
    aus = {"auswahl": {"champion": _kz(w(_zeitraum(ce, bis=HOLDOUT))), "challenger": _kz(w(_zeitraum(he, bis=HOLDOUT)))},
           "holdout": {"champion": _kz(w(_zeitraum(ce, von=HOLDOUT))), "challenger": _kz(w(_zeitraum(he, von=HOLDOUT)))}}
    alle = sorted({str(f["kerze"])[:10] for f in ce if str(f["kerze"])[:10] < HOLDOUT})
    if alle:
        g1, g2 = alle[len(alle) // 3], alle[2 * len(alle) // 3]
        aus["drittel"] = [{"champion": _kz(w(_zeitraum(ce, a, b))), "challenger": _kz(w(_zeitraum(he, a, b)))}
                          for a, b in ((None, g1), (g1, g2), (g2, HOLDOUT))]
    aus["stress"] = [{"name": n, "champion": _kz(w(_zeitraum(ce, a, b))), "challenger": _kz(w(_zeitraum(he, a, b)))}
                     for a, b, n in STRESS]
    aus["anteil_signale"] = (len(he) / len(ce)) if ce else None
    aus["p_holdout"] = _welch_p(aus["holdout"]["challenger"], aus["holdout"]["champion"])
    return aus


def regeln(v, p_bh_ok):
    """Freigaberegeln v1 -> Liste (nr, name, bestanden, text)"""
    a, h = v["auswahl"], v["holdout"]
    ca, cc = a["champion"], a["challenger"]
    ha, hc = h["champion"], h["challenger"]

    def d(x, y):
        return None if x["mittel"] is None or y["mittel"] is None else x["mittel"] - y["mittel"]
    r = []
    r.append((1, "Datengrundlage", min(ca["n"], cc["n"]) >= 300 and min(ha["n"], hc["n"]) >= 100,
              f"Auswahl {cc['n']}/{ca['n']}, Holdout {hc['n']}/{ha['n']} unabhängige Fälle (Challenger/Champion)"))
    dh = d(hc, ha)
    r.append((2, "Out-of-Sample", dh is not None and dh > 0 and p_bh_ok,
              f"Holdout Δ Ø {dh * 100:+.3f} %-Pkt., p = {v['p_holdout']:.3f}" if dh is not None else "keine Daten"))
    da = d(cc, ca)
    r.append((3, "Walk-Forward", da is not None and da > 0,
              f"Auswahl Δ Ø {da * 100:+.3f} %-Pkt." if da is not None else "keine Daten"))
    besser = sum(1 for x in v.get("drittel") or [] if (d(x["challenger"], x["champion"]) or 0) > 0)
    anteil = v.get("anteil_signale") or 0
    r.append((4, "keine Überanpassung", besser >= 2 and anteil >= 0.5,
              f"besser in {besser} von 3 Dritteln, {anteil * 100:.0f} % der Signale"))
    r.append((5, "wirtschaftlich relevant", dh is not None and dh >= 0.0001 and hc["summe"] >= ha["summe"],
              f"Δ {dh * 100 if dh is not None else 0:+.3f} %-Pkt. je Signal, Summe {hc['summe'] * 100:+.1f} % vs. "
              f"{ha['summe'] * 100:+.1f} %"))
    r.append((6, "Risiko", hc["dd"] >= 1.2 * ha["dd"] and hc["serie"] <= ha["serie"] + 2,
              f"größter Rückgang {hc['dd'] * 100:.1f} % vs. {ha['dd'] * 100:.1f} %, Verlustserie {hc['serie']} vs. "
              f"{ha['serie']}"))
    st_ok, st_txt = True, []
    for s in v.get("stress") or []:
        c, k = s["champion"], s["challenger"]
        if min(c["n"], k["n"]) < 10:
            st_txt.append(f"{s['name']}: nicht prüfbar")
            continue
        dd = k["mittel"] - c["mittel"]
        st_txt.append(f"{s['name']}: {dd * 100:+.3f}")
        if dd < -0.0005:
            st_ok = False
    r.append((7, "Stresstests", st_ok, "; ".join(st_txt)))
    r.append((8, "Wiederherstellungspunkt", True, "bisheriges Modell wird bei Übernahme gesichert"))
    r.append((9, "dokumentiert", True, "Eintrag im Optimierungslog"))
    r.append((10, "Freigabe durch dich", None, "Übernahme nur per Knopf in der App"))
    return r


def bewerten_lauf(champ_faelle, varianten):
    """varianten: [(variante, faelle)] -> [(variante, vergleich, regeln, status)] mit BH ueber den Lauf."""
    vgl = [(v, vergleichen(champ_faelle, f)) for v, f in varianten]
    ok = X.bh([x["p_holdout"] for _, x in vgl]) if vgl else []
    aus = []
    for (v, x), p_ok in zip(vgl, ok):
        rg = regeln(x, p_ok)
        status = "freigabefähig" if all(b for _, _, b, _ in rg if b is not None) else "verworfen"
        aus.append((v, x, rg, status))
    return aus


# ---------------------------------------------------------------------------------------------------- Filter-Variante
def nur_mit_trend(faelle):
    return [f for f in faelle if f.get("trend") and ((f["richtung"] == "long") == (f["trend"] == "über SMA 200"))]


# ---------------------------------------------------------------------------------------------------- Register
def eintragen(register, ergebnisse, jetzt):
    """Ergebnisse ins Register + Log-Eintraege [(art, id, daten)]"""
    reg = json.loads(json.dumps(register or leeres_register()))
    zeit = jetzt.isoformat(timespec="seconds")
    log = []
    for v, x, rg, status in ergebnisse:
        daten = {"zeit": zeit, "variante": v, "champion": reg["aktiv"]["id"], "status": status,
                 "regeln": [list(r) for r in rg], "vergleich": _rund(x), "raum": RAUM_VERSION, "holdout_ab": HOLDOUT}
        reg["kandidaten"][v["id"]] = {"status": status, "zeit": zeit, "text": v["text"], "zweck": v["zweck"],
                                      "params": v.get("params"), "filter": v.get("filter"),
                                      "regeln": daten["regeln"], "kurz": _kurz(x),
                                      "modell_pfad": f"{MODELL_ORDNER}/{v['id']}.json" if status == "freigabefähig"
                                      and not v.get("filter") else None}
        if v["id"] not in reg["getestet"]:
            reg["getestet"].append(v["id"])
        log.append(("test", v["id"], daten))
    reg["letzter_lauf"] = zeit
    return reg, log


def _rund(x):
    return json.loads(json.dumps(x, default=float), parse_float=lambda s: round(float(s), 7))


def _kurz(x):
    h = x["holdout"]
    return {"holdout_champion": h["champion"]["mittel"], "holdout_challenger": h["challenger"]["mittel"],
            "n_champion": h["champion"]["n"], "n_challenger": h["challenger"]["n"], "p": x["p_holdout"]}


def uebernehmen(register, vid, jetzt, wer="Nutzer"):
    """Freigabe durch den Nutzer: Challenger wird aktiv, der bisherige Champion bleibt als Wiederherstellungspunkt."""
    reg = json.loads(json.dumps(register or leeres_register()))
    k = reg["kandidaten"].get(vid)
    if not k or k["status"] != "freigabefähig":
        return reg, []
    zeit = jetzt.isoformat(timespec="seconds")
    alt = reg["aktiv"]
    reg["historie"].append(dict(alt, bis=zeit, sicherung=f"{MODELL_ORDNER}/sicherung_{alt['id']}.json"))
    reg["aktiv"] = {"id": vid, "params": k.get("params") or {}, "filter": k.get("filter"), "seit": zeit,
                    "modell_pfad": k.get("modell_pfad"), "text": k["text"]}
    k["status"] = "übernommen"
    return reg, [("aktivierung", vid, {"zeit": zeit, "wer": wer, "von": alt["id"], "wiederherstellung": alt})]


def ablehnen(register, vid, jetzt, wer="Nutzer"):
    reg = json.loads(json.dumps(register or leeres_register()))
    k = reg["kandidaten"].get(vid)
    if not k or k["status"] != "freigabefähig":
        return reg, []
    k["status"] = "abgelehnt"
    return reg, [("ablehnung", vid, {"zeit": jetzt.isoformat(timespec="seconds"), "wer": wer})]


def zurueck(register, jetzt, wer="Nutzer", grund="Rücknahme durch den Nutzer"):
    """Rollback zum vorherigen Champion (manuell oder automatisch)."""
    reg = json.loads(json.dumps(register or leeres_register()))
    if not reg["historie"]:
        return reg, []
    alt = reg["aktiv"]
    vor = reg["historie"].pop()
    zeit = jetzt.isoformat(timespec="seconds")
    reg["aktiv"] = {k: v for k, v in vor.items() if k != "bis"}
    reg["aktiv"]["seit"] = zeit
    reg["aktiv"]["modell_pfad"] = vor.get("sicherung") or vor.get("modell_pfad")
    if alt["id"] in reg["kandidaten"]:
        reg["kandidaten"][alt["id"]]["status"] = "zurückgenommen"
    return reg, [("ruecknahme", alt["id"], {"zeit": zeit, "wer": wer, "grund": grund, "zu": reg["aktiv"]["id"],
                                            "wiederherstellung": alt})]


def live_pruefen(register, log_asio, jetzt):
    """Automatische Ruecknahme: aktiver Challenger live signifikant negativ (mind. 30 unabhaengige Faelle)."""
    reg = register or leeres_register()
    akt = reg.get("aktiv") or {}
    if akt.get("id") in (None, "champion") or not akt.get("seit"):
        return reg, []
    f = [x for x in X.faelle_sammeln({}, log_asio) if str(x.get("kerze")) >= akt["seit"][:16]]
    eff = _eff(f)
    k = _kz([x["netto"] for x in eff])
    if k["n"] >= 30 and k["sd"] and k["mittel"] / (k["sd"] / math.sqrt(k["n"])) <= -1.96:
        return zurueck(reg, jetzt, "ASIO (automatisch)",
                       f"live signifikant negativ: Ø {k['mittel'] * 100:+.3f} % bei {k['n']} unabhängigen Fällen")
    return reg, []


# ---------------------------------------------------------------------------------------------------- Lauf
def lauf(sp, jetzt, get, cache_ordner, kerzen_quelle=None, sende=None, max_neu=MAX_JE_LAUF):
    """Woechentlicher Lauf: Champion + bis zu max_neu Challenger auf denselben Daten -> Register, Log, Modelle.
    kerzen_quelle(sym) -> {ebene: kerzen} (Tests); sonst HistData + Yahoo."""
    import ti_trigger as TR
    reg = sp.lesen(REGISTER, None) or leeres_register()
    reg, rueck = live_pruefen(reg, sp.lesen(ASIO.PFAD, SIG.leer()), jetzt)
    neu = naechste(reg, max_neu)
    log_eintr = list(rueck)
    ergebnisse = []
    if neu:
        kz, vix, fv = _daten(get, jetzt, cache_ordner, kerzen_quelle, sp)
        tages = {s: k.get("1d") or [] for s, k in kz.items()}
        champ, champ_erg = _faelle(kz, vix, fv, reg["aktiv"].get("params"), tages)
        if reg["aktiv"].get("filter") == "nur_mit_trend":
            champ = nur_mit_trend(champ)
        var = []
        for v in neu:
            if v.get("filter") == "nur_mit_trend":
                var.append((v, nur_mit_trend(champ), None))
            else:
                f, erg = _faelle(kz, vix, fv, v["params"], tages)
                var.append((v, f, erg))
        ergebnisse = bewerten_lauf(champ, [(v, f) for v, f, _ in var])
        for (v, _, erg), (_, _, _, status) in zip(var, ergebnisse):
            if status == "freigabefähig" and erg is not None:
                with TR.parameter(v["params"]):
                    m = TR.modell({s_: e for s_, (e, _) in erg.items()}, {s_: k for s_, (_, k) in erg.items()},
                                  jetzt.isoformat(timespec="seconds"))
                m["variante"] = v["id"]
                sp.aktualisieren(f"{MODELL_ORDNER}/{v['id']}.json", lambda _, m=m: json.loads(json.dumps(m, default=float)),
                                 {}, f"ASIO-Modell {v['id']}")
        reg, le = eintragen(reg, ergebnisse, jetzt)
        log_eintr += le
    else:
        reg = dict(reg, letzter_lauf=jetzt.isoformat(timespec="seconds"))
    if log_eintr:
        sp.aktualisieren(OPT_LOG, lambda l_: SIG.anhaengen(
            l_ if isinstance(l_, dict) and isinstance(l_.get("eintraege"), list) else SIG.leer(), log_eintr,
            jetzt.isoformat(timespec="seconds")), SIG.leer(), "ASIO-Optimierungslog")
    sp.aktualisieren(REGISTER, lambda _: reg, leeres_register(), "ASIO-Register")
    frei = [v for v, _, _, s in ergebnisse if s == "freigabefähig"]
    if sende and (frei or rueck):
        zeilen = [f"FREIGABE MÖGLICH – {v['text']} ({v['zweck']})" for v in frei]
        zeilen += [f"ZURÜCKGENOMMEN – {d.get('grund')}" for _, _, d in rueck]
        sende("[ASIO] " + (f"{len(frei)} Challenger freigabefähig" if frei else "Challenger zurückgenommen"),
              "ASIO Champion/Challenger:\n\n- " + "\n- ".join(zeilen) + "\n\nÜbernahme nur durch dich in der App "
              "(Trading Intelligence → Signal-Qualität → Optimierung). Keine Anlageberatung, keine Orders.")
    return reg, ergebnisse


def _daten(get, jetzt, cache_ordner, kerzen_quelle, sp=None):
    import requests

    import antizyklisch as AZ
    import ti_daten as TD
    import ti_intraday as I
    import ti_trigger as TR
    if kerzen_quelle:
        kz = {s: kerzen_quelle(s) for s in I.INDIZES}
        return kz, None, None
    fv = None
    if sp is not None:                                    # Fear & Greed wie im Live-Modell
        fv, _ = AZ.fg_verlauf(sp.lesen("state/markt/sentiment.json", {}))
        fv = [(d, v) for d, v in fv if d >= (AZ.belastbar_ab(fv) or d)] or None
    se = requests.Session()
    vix = TD.kerzen_abrufen("^VIX", get, jetzt).get("kerzen")
    kz = {}
    for sym in I.INDIZES:
        minuten = I.histdata_laden(se, sym, jetzt, cache_ordner)
        tag = TD.kerzen_abrufen(sym, get, jetzt).get("kerzen")
        kz[sym] = TR.kerzen_je_ebene(sym, minuten, tag, get, jetzt)
    return kz, vix, fv


def _faelle(kz, vix, fv, params, tages):
    """Backtest einer Variante auf allen Ebenen beider Indizes -> (Faelle nach Regeln v1 mit Trend, Ergebnisse)"""
    import ti_trigger as TR
    faelle, erg_alle = [], {}
    with TR.parameter(params):
        for sym, k in kz.items():
            erg, konf = TR.alles(sym, k, vix, fv)
            erg_alle[sym] = (erg, konf)
            for eb, bt in erg.items():
                faelle += ASIO.aus_backtest(sym, eb, bt, 0.0)
    X.regime_ergaenzen(faelle, tages, vix or [])
    return [f for f in faelle if f["klasse"] != "offen"], erg_alle


def main():
    """Woechentlicher Workflow (signal-intelligence.yml): python ti_asio_challenger.py"""
    import logging

    import requests

    import ti_agent as AG
    import ti_mail as M
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not AG.GITHUB_REPO or not AG.GITHUB_TOKEN:
        logging.error("STATE_REPO/GH_STATE_TOKEN fehlen")
        return 1
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    sp = AG.Speicher()
    cfg = M.konfiguration()

    def sende(betreff, text):
        if cfg:
            ok, fehler = M.senden(cfg, M.nachricht(cfg, betreff, text))
            logging.info("Mail gesendet" if ok else f"Mail fehlgeschlagen: {fehler}")
    reg, erg = lauf(sp, jetzt, requests.get, os.environ.get("TI_HISTDATA", "ti_cache/histdata"), sende=sende)
    for v, _, _, s in erg:
        logging.info(f"{v['id']}: {s}")
    logging.info(f"aktiv: {reg['aktiv']['id']} · getestet: {len(reg['getestet'])} von {len(raum())}")
    # ASIO Etappe 5: Wochenbericht (jede Woche) und Monatsbericht als PDF (einmal je Monat)
    import ti_asio_bericht as B

    def sende_bericht(betreff, text, html, pdf, pdf_name):
        if not cfg:
            logging.info("Bericht nicht gesendet: E-Mail nicht eingerichtet")
            return False
        ok, fehler = M.senden(cfg, M.nachricht(cfg, betreff, text, html, None, pdf, pdf_name or "bericht.pdf"))
        logging.info(f"{betreff}: " + ("gesendet" if ok else f"fehlgeschlagen ({fehler})"))
        return ok
    B.berichte_senden(sp, jetzt, sende_bericht)
    test = B.selbsttest(sp.lesen, jetzt)
    for n, ok, t in test:
        logging.info(f"Selbsttest {n}: {'ok' if ok else 'FEHLER' if ok is False else 'nicht prüfbar'} – {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
