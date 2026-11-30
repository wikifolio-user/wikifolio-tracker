"""ASIO - Autonomous Signal Intelligence & Optimization Agent, Etappe 1: Signal-Log und Nachkontrolle.

Jeder BUY/SHORT-Trigger (alle Ebenen, Nasdaq 100 und DAX) wird beim Entstehen in einem unveraenderbaren Log
registriert (state/ti/asio_log.json, Hash-Kette wie die Signal-Datenbank) - mit allen Ausgangsdaten, BEVOR die
spaetere Kursentwicklung bekannt ist. Danach prueft jeder Lauf die offenen Signale an festen Pruefpunkten und haengt
das Ergebnis als NEUEN Eintrag an (nichts wird ueberschrieben).

Bewertungsregeln v1 (festgelegt 2026-11-30, vor jeder Auswertung; Aenderungen nur als neue Version):
  Einstieg  = Eroeffnung der Kerze nach dem Signal (wie im Backtest), Ergebnis in Signalrichtung, netto nach den
              beim Signal gespeicherten Kosten.
  Pruefpunkte (Kerzen nach dem Signal): 5m 3/6/12 (15 min, 30 min, 1 Std.), 15m 2/4/8, 30m 2/4/8, 60m 1/4/7,
              Tag 1/3/5/10/20. Der letzte Pruefpunkt ist die Haltedauer (Signalgueltigkeit).
  Klasse am Ende (Band je Ebene: 5m 0,05 %, 15m 0,08 %, 30m 0,10 %, 60m 0,15 %, Tag 0,50 %):
      erfolgreich          Ergebnis >= +Band
      teilweise erfolgreich  |Ergebnis| < Band, aber bester Zwischenstand >= 2 x Band
      neutral              |Ergebnis| < Band
      fehlerhaft           Ergebnis <= -Band
      nicht bewertbar      Signalkerze oder Folgekerzen nicht verfuegbar (z. B. Datenluecke) nach 7 Tagen
Status eines Signals: "ausgegeben" (Mail) oder "gefiltert" (nur protokolliert, z. B. Evidenz unter der Mindeststufe
oder Flattersperre). Es gibt keine ausgefuehrten Trades - Ergebnisse sind simuliert.

Rueckwirkend: rekonstruieren() bewertet alle Walk-Forward-Trigger des Backtests (nur damals bekannte Daten) nach
denselben Regeln -> ti_modelle/asio_rekonstruktion.json.gz (klar als "rekonstruiert" gekennzeichnet).
"""
import datetime
import gzip
import hashlib
import json
import os

import ti_signale as SIG

PFAD = "state/ti/asio_log.json"
REKON_PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle", "asio_rekonstruktion.json.gz")
REGELN_VERSION = "v1"
PRUEFPUNKTE = {"5m": [3, 6, 12], "15m": [2, 4, 8], "30m": [2, 4, 8], "60m": [1, 4, 7], "1d": [1, 3, 5, 10, 20]}
PUNKT_TEXT = {"5m": {3: "15 min", 6: "30 min", 12: "1 Std."}, "15m": {2: "30 min", 4: "1 Std.", 8: "2 Std."},
              "30m": {2: "1 Std.", 4: "2 Std.", 8: "4 Std."}, "60m": {1: "1 Std.", 4: "4 Std.", 7: "1 Tag"},
              "1d": {1: "1 Tag", 3: "3 Tage", 5: "1 Woche", 10: "2 Wochen", 20: "4 Wochen"}}
BAND = {"5m": 0.0005, "15m": 0.0008, "30m": 0.001, "60m": 0.0015, "1d": 0.005}
NICHT_BEWERTBAR_TAGE = 7
KLASSEN = ["erfolgreich", "teilweise erfolgreich", "neutral", "fehlerhaft", "nicht bewertbar"]
BOERSE = {"^NDX": "Nasdaq (USA)", "^GDAXI": "Xetra (Deutschland)"}


# ---------------------------------------------------------------------------------------------------- Versionen
def _datei_hash(*namen):
    h = hashlib.sha256()
    basis = os.path.dirname(os.path.abspath(__file__))
    for n in namen:
        try:
            with open(os.path.join(basis, n), "rb") as f:
                h.update(f.read())
        except OSError:
            h.update(n.encode())
    return h.hexdigest()[:12]


def versionen(einst, modell_stand):
    """Algorithmus-, Modell-, Konfigurations- und Regelversion fuer jedes Signal."""
    konf = {k: (einst or {}).get(k) for k in ("evidenz_gate", "evidenz_min", "kosten_tag", "kosten_intraday",
                                               "indizes", "gewichte_einfrieren")}
    return {"algorithmus": _datei_hash("ti_trigger.py", "ti_technik.py"), "modell": modell_stand,
            "konfiguration": hashlib.sha256(json.dumps(konf, sort_keys=True).encode()).hexdigest()[:12],
            "regeln": REGELN_VERSION}


def regime(tages_kerzen, vix_kerzen=None):
    """Marktregime zum Signalzeitpunkt (nur bekannte Daten): Trend gegen SMA 200, VIX-Niveau."""
    aus = {"trend": None, "vix": None, "vix_klasse": None}
    if tages_kerzen and len(tages_kerzen) >= 200:
        c = [x[4] for x in tages_kerzen[-200:]]
        sma = sum(c) / 200
        aus["trend"] = "über SMA 200" if c[-1] > sma else "unter SMA 200"
        aus["abstand_sma200"] = round(c[-1] / sma - 1, 4)
    if vix_kerzen:
        v = float(vix_kerzen[-1][4])
        aus["vix"] = round(v, 2)
        aus["vix_klasse"] = "niedrig" if v < 15 else "normal" if v < 25 else "erhöht" if v < 35 else "extrem"
    return aus


# ---------------------------------------------------------------------------------------------------- Registrieren
def signal_id(sym, eb, kerze, richtung):
    return f"T-{sym}-{eb}-{kerze}-{richtung}"


def signal_daten(sym, name, eb, e, richtung, ev, status, grund, einst, vers, reg, jetzt, kosten):
    """Ausgangsdaten eines Triggers (vor Kenntnis der Kursentwicklung)."""
    import ti_trigger as TR
    gr = [[a, round(float(b), 4)] for a, b in (e.get(f"{richtung}_aktiv") or []) if b > 0]
    ge = [[a, round(float(b), 4)] for a, b in (e.get("short_aktiv" if richtung == "long" else "long_aktiv") or [])
          if b > 0]
    return {"index": sym, "name": name, "anlageklasse": "Index", "boerse": BOERSE.get(sym), "ebene": eb,
            "richtung": richtung, "typ": "Trigger", "strategie": "Trigger-Ensemble (gewichtete Signale, Walk-Forward)",
            "methoden": [a for a, _ in gr], "kerze": e.get("zeit"), "erkannt": jetzt.isoformat(timespec="seconds"),
            "kurs": e.get("kurs"), "staerke": round(float(e.get("L" if richtung == "long" else "S") or 0), 4),
            "schwelle": (e.get("schwelle") or [None, None])[0 if richtung == "long" else 1],
            "wahrscheinlichkeit": None, "wahrscheinlichkeit_hinweis": "nicht kalibriert",
            "gruende": gr[:8], "gegen": ge[:5], "evidenz": {k: ev.get(k) for k in ("stufe", "n", "mittel", "unten",
                                                                                   "quote", "kosten")},
            "filter": {"evidenz_gate": bool(einst.get("evidenz_gate", True)), "evidenz_min": einst.get("evidenz_min")},
            "status": status, "status_grund": grund, "kosten": kosten, "regime": reg, "versionen": vers,
            "gueltig_kerzen": TR.HORIZONT[eb], "pruefpunkte": PRUEFPUNKTE[eb],
            "daten": {"quelle": "Yahoo Finance (Tageskerzen)" if eb == "1d" else "Yahoo Finance (Intraday)",
                      "nur_abgeschlossene_kerzen": True}}


def registrieren(log, eintraege):
    """eintraege: [(signal_id, daten)] -> neue Log-Eintraege [(art, id, daten)] ohne bereits bekannte IDs."""
    bekannt = {e.get("signal_id") for e in (log or {}).get("eintraege") or [] if e.get("art") == "signal"}
    aus, neu = [], set()
    for sid, d in eintraege:
        if sid in bekannt or sid in neu:
            continue
        neu.add(sid)
        aus.append(("signal", sid, d))
    return aus


# ---------------------------------------------------------------------------------------------------- Bewerten
def klasse(eb, netto, mfe):
    if netto is None:
        return "nicht bewertbar"
    b = BAND[eb]
    if netto >= b:
        return "erfolgreich"
    if netto <= -b:
        return "fehlerhaft"
    if mfe is not None and mfe >= 2 * b:
        return "teilweise erfolgreich"
    return "neutral"


def messen(kerzen, i, richtung, k):
    """Ergebnis k Kerzen nach Signalkerze i: Einstieg = Eroeffnung i+1, Schluss i+k; MFE/MAE ueber i+1..i+k.
    -> (brutto, mfe, mae, kurs) oder None, wenn die Kerzen noch fehlen."""
    if i + k >= len(kerzen) or i + 1 >= len(kerzen):
        return None
    e = float(kerzen[i + 1][1])
    c = float(kerzen[i + k][4])
    hi = max(float(x[2]) for x in kerzen[i + 1:i + k + 1])
    lo = min(float(x[3]) for x in kerzen[i + 1:i + k + 1])
    if e <= 0:
        return None
    if richtung == "long":
        return c / e - 1, hi / e - 1, lo / e - 1, c
    return e / c - 1, e / lo - 1, e / hi - 1, c


def stand(log):
    """-> {signal_id: {"signal": daten, "pruefungen": {punkt: daten}, "ende": daten|None}}"""
    aus = {}
    for e in (log or {}).get("eintraege") or []:
        if e.get("art") == "signal":
            aus[e["signal_id"]] = {"signal": e["daten"], "pruefungen": {}, "ende": None, "zeit": e.get("zeit")}
        elif e.get("art") == "pruefung" and e.get("signal_id") in aus:
            d = e["daten"]
            aus[e["signal_id"]]["pruefungen"][int(d["punkt"])] = d
            if d.get("ende"):
                aus[e["signal_id"]]["ende"] = d
        elif e.get("art") == "nicht_bewertbar" and e.get("signal_id") in aus:
            aus[e["signal_id"]]["ende"] = dict(e["daten"], klasse="nicht bewertbar", ende=True)
    return aus


def nachkontrolle(log, kerzen, jetzt):
    """Offene Signale an ihren Pruefpunkten bewerten. kerzen: {(index, ebene): [[iso,o,h,l,c,v], ...]}.
    -> neue Log-Eintraege [(art, id, daten)]"""
    neu = []
    for sid, s in stand(log).items():
        if s["ende"]:
            continue
        d = s["signal"]
        eb, r = d["ebene"], d["richtung"]
        k = kerzen.get((d["index"], eb)) or []
        zeiten = [x[0] for x in k]
        i = zeiten.index(d["kerze"]) if d.get("kerze") in zeiten else None
        if i is None:
            try:
                alt = (jetzt - datetime.datetime.fromisoformat(d["erkannt"])).days
            except (KeyError, ValueError):
                alt = 0
            if alt >= NICHT_BEWERTBAR_TAGE and k:
                neu.append(("nicht_bewertbar", sid, {"zeit": jetzt.isoformat(timespec="seconds"),
                                                     "grund": "Signalkerze nicht mehr in den Kursdaten"}))
            continue
        kost = float(d.get("kosten") or 0)
        punkte = d.get("pruefpunkte") or PRUEFPUNKTE[eb]
        for p in punkte:
            if p in s["pruefungen"]:
                continue
            m = messen(k, i, r, p)
            if m is None:
                break
            brutto, mfe, mae, kurs = m
            netto = brutto - kost
            ende = p == punkte[-1]
            dd = {"punkt": p, "text": PUNKT_TEXT[eb].get(p, f"{p} Kerzen"), "kerze": k[i + p][0], "kurs": kurs,
                  "brutto": round(brutto, 6), "netto": round(netto, 6), "mfe": round(mfe, 6), "mae": round(mae, 6),
                  "zeit": jetzt.isoformat(timespec="seconds"), "ende": ende}
            if ende:
                dd["klasse"] = klasse(eb, netto, mfe)
                dd["regeln"] = REGELN_VERSION
            neu.append(("pruefung", sid, dd))
    return neu


def zeilen(log):
    """Flache Tabelle fuer Anzeige/Export (neueste zuerst)."""
    aus = []
    for sid, s in stand(log).items():
        d = s["signal"]
        z = {"id": sid, "kerze": d.get("kerze"), "index": d["index"], "ebene": d["ebene"], "richtung": d["richtung"],
             "status": d.get("status"), "evidenz": (d.get("evidenz") or {}).get("stufe"), "kurs": d.get("kurs"),
             "gruende": ", ".join(a for a, _ in d.get("gruende") or []), "regime": (d.get("regime") or {}).get("trend"),
             "vix": (d.get("regime") or {}).get("vix")}
        for p, pd_ in sorted(s["pruefungen"].items()):
            z[f"nach {pd_.get('text')}"] = pd_.get("netto")
        e = s["ende"] or {}
        z["klasse"] = e.get("klasse") or "offen"
        z["mfe"], z["mae"] = e.get("mfe"), e.get("mae")
        aus.append(z)
    aus.sort(key=lambda x: str(x["kerze"]), reverse=True)
    return aus


def zusammenfassen(faelle):
    """faelle: Liste mit ebene, richtung, klasse, netto -> {(ebene, richtung): Kennzahlen}"""
    aus = {}
    for f in faelle:
        key = (f["ebene"], f["richtung"])
        z = aus.setdefault(key, {"n": 0, **{k: 0 for k in KLASSEN}, "summe": 0.0, "bewertet": 0})
        z["n"] += 1
        z[f["klasse"]] = z.get(f["klasse"], 0) + 1
        if f.get("netto") is not None:
            z["summe"] += f["netto"]
            z["bewertet"] += 1
    for z in aus.values():
        z["mittel"] = z["summe"] / z["bewertet"] if z["bewertet"] else None
        z["quote"] = z["erfolgreich"] / z["bewertet"] if z["bewertet"] else None
    return aus


# ---------------------------------------------------------------------------------------------------- Rueckwirkend
def aus_backtest(sym, eb, bt, kosten=0.0):
    """Walk-Forward-Trigger eines Backtests (ti_trigger.backtest) nach Regeln v1 bewerten -> Liste."""
    ind = bt["ind"]
    k = [[ind["datum"][j], ind["o"][j], ind["h"][j], ind["l"][j], ind["c"][j]] for j in range(ind["n"])]
    pos = {d: j for j, d in enumerate(ind["datum"])}
    aus = []
    for t in bt["trigger"]:
        i = pos.get(t["zeit"])
        if i is None:
            continue
        r = t["richtung"]
        f = {"index": sym, "ebene": eb, "richtung": r, "kerze": t["zeit"], "kurs": round(float(t["kurs"]), 2),
             "gruende": [a for a, _ in t["gruende"]][:4], "staerke": round(float(t["L" if r == "long" else "S"]), 4)}
        letzte = None
        for p in PRUEFPUNKTE[eb]:
            m = messen(k, i, r, p)
            if m is None:
                break
            f[f"p{p}"] = round(m[0] - kosten, 5)
            letzte = (p, m)
        if letzte and letzte[0] == PRUEFPUNKTE[eb][-1]:
            _, (brutto, mfe, mae, _) = letzte
            f["netto"] = round(brutto - kosten, 5)
            f["mfe"], f["mae"] = round(mfe, 5), round(mae, 5)
            f["klasse"] = klasse(eb, f["netto"], mfe)
        else:
            f["netto"], f["klasse"] = None, "offen"
        aus.append(f)
    return aus


def rekonstruktion_laden(pfad=REKON_PFAD):
    try:
        with gzip.open(pfad, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main(argv=None):
    """python ti_asio.py --state <State-Repo> --cache <HistData-Ordner>: alle Walk-Forward-Trigger seit 1990 (Tag)
    bzw. 2011 (intraday) nach Regeln v1 bewerten -> ti_modelle/asio_rekonstruktion.json.gz"""
    import argparse

    import requests

    import antizyklisch as AZ
    import ti_daten as TD
    import ti_intraday as I
    import ti_trigger as TR
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--aus", default=REKON_PFAD)
    a = ap.parse_args(argv)
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    se = requests.Session()
    with open(os.path.join(a.state, "state", "markt", "sentiment.json"), encoding="utf-8") as f:
        fv, _ = AZ.fg_verlauf(json.load(f))
    fv = [(d, v) for d, v in fv if d >= (AZ.belastbar_ab(fv) or d)]
    vix = TD.kerzen_abrufen("^VIX", requests.get, jetzt).get("kerzen")
    faelle = []
    for sym in I.INDIZES:
        minuten = I.histdata_laden(se, sym, jetzt, a.cache)
        tag = TD.kerzen_abrufen(sym, requests.get, jetzt).get("kerzen")
        kz = TR.kerzen_je_ebene(sym, minuten, tag, requests.get, jetzt)
        erg, _ = TR.alles(sym, kz, vix, fv, lambda s, e, n: print(s, e, n, flush=True))
        for eb, bt in erg.items():
            faelle += aus_backtest(sym, eb, bt, 0.0)
    out = {"version": REGELN_VERSION, "erstellt": jetzt.isoformat(timespec="seconds"), "kosten": 0.0,
           "hinweis": "rekonstruiert: Walk-Forward-Trigger (nur damals bekannte Daten), simuliert, ohne Kosten",
           "faelle": faelle}
    with gzip.open(a.aus, "wt", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    z = zusammenfassen([f for f in faelle if f["klasse"] != "offen"])
    for (eb, r), v in sorted(z.items()):
        print(eb, r, v["n"], {k: v[k] for k in KLASSEN}, v["mittel"])
    return out


if __name__ == "__main__":
    main()
