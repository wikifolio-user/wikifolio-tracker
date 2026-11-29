"""Trading Intelligence - Kombi-Signale: Kombinationen, die in der Vergangenheit erfolgreich WAREN und es im spaeteren
Testzeitraum geblieben sind (ohne Streamlit).

Bausteine je Tag (nur Daten bis zu diesem Tag):
  Ereignisse  jedes Setup aus ti_technik (Umkehr-, Struktur-, Bollinger-, RSI/MACD/EMA-Signale), einmal ab frueher
              Stufe ("X") und einmal nur bestaetigt ("X+").
  Zustaende   Marktlage: Trend (EMA 50/200), Lage zur EMA 200, RSI-Zone, MACD-Vorzeichen, Volatilitaet, VIX-Niveau
              (nur Indizes), starke Ueberdehnung.
Kombinationen: Ereignis allein, Ereignis + 1 Zustand, Ereignis + 2 Zustaende, zwei Ereignisse derselben Richtung aus
verschiedenen Familien innerhalb von 3 Tagen.

Bewertung (Regeln VOR der Auswertung festgelegt - REGELN):
  Ergebnis je Fall = Rendite nach 20 Handelstagen (Einstieg zur naechsten Eroeffnung, nach Kosten; Short gespiegelt).
  Je Wert hoechstens ein Fall alle 20 Tage (keine ueberlappenden Faelle).
  Lernzeitraum (vor TEILUNG): mind. 40 Faelle, Vorsprung gegenueber "Einstieg an jedem Tag" mit t-Wert >= 3
  (streng, weil sehr viele Kombinationen geprueft werden), Trefferquote ueber der Basis, Durchschnitt > 0 (absolut
  im Plus - "weniger schlecht als die Basis" reicht nicht).
  Testzeitraum (ab TEILUNG): mind. 15 Faelle, Vorsprung > 0 mit t-Wert >= 1,65, Durchschnitt > 0. Nur dann gilt die Kombination als
  validiert und wird zum automatischen Handelssignal ("Kombi-Signal").
Der Bericht nennt, wie viele Kombinationen geprueft wurden - bei so vielen Tests besteht auch Zufall manchmal; deshalb
die strenge Lernschwelle und die getrennte Pruefung.
"""
import datetime
import itertools
import json
import math
import os

import numpy as np

import ti_historie as H
import ti_technik as T

REGELN = {"horizont": 20, "abstand": 20, "lern_min": 40, "lern_t": 3.0, "test_min": 15, "test_t": 1.65,
          "paar_tage": 3, "max_kombis": 40}
PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle", "kombis.json")


def zustaende(ind):
    """Marktzustaende je Tag -> {name: bool-Array}."""
    c, e50, e200, r = ind["c"], ind["ema50"], ind["ema200"], ind["rsi"]
    with np.errstate(invalid="ignore", divide="ignore"):
        atrp = T.pz_rang(ind["atr"] / c, 250)
        z = {"Trend auf (EMA 50 > EMA 200)": e50 > e200, "Trend ab (EMA 50 < EMA 200)": e50 < e200,
             "über EMA 200": c > e200, "unter EMA 200": c < e200,
             "RSI < 35": r < 35, "RSI > 65": r > 65,
             "MACD > 0": ind["macd"] > 0, "MACD < 0": ind["macd"] < 0,
             "Volatilität hoch (Jahres-Top-20 %)": atrp > 0.8,
             "mehr als 10 % unter EMA 200": c / e200 - 1 < -0.10, "mehr als 10 % über EMA 200": c / e200 - 1 > 0.10}
        if "vix_pz" in ind:
            z["VIX hoch (Jahres-Top-20 %)"] = ind["vix_pz"] > 0.8
            z["VIX tief (Jahres-Tief-20 %)"] = ind["vix_pz"] < 0.2
    return {k: np.nan_to_num(v.astype(float), nan=0).astype(bool) for k, v in z.items()}


def ereignisse(s):
    aus = {}
    for sid in T.LONG + T.SHORT:
        aus[sid] = s[sid] >= 1
        aus[sid + "+"] = s[sid] == 2
    return aus


def richtung(teile):
    return "long" if teile[0].startswith("L_") else "short"


def kandidaten(zust_namen):
    """Alle zu pruefenden Kombinationen -> Liste von Tupeln (Ereignis, ...Zustaende oder zweites Ereignis "&X")."""
    ev = [sid + suf for sid in T.LONG + T.SHORT for suf in ("", "+")]
    aus = [(e,) for e in ev]
    for e in ev:
        aus += [(e, z) for z in zust_namen]
        aus += [(e, a, b) for a, b in itertools.combinations(zust_namen, 2)]
    for d in ("L_", "S_"):
        ids = [x for x in T.LONG + T.SHORT if x.startswith(d)]
        for a, b in itertools.combinations(ids, 2):
            if T.FAMILIE[a] != T.FAMILIE[b]:
                aus.append((a, "&" + b))
    return aus


def _feuert(teil, ev, zu, i0=None):
    """Bool-Array: Kombination feuert. ev/zu: Arrays je Name; "&X" = Ereignis X innerhalb der letzten paar Tage."""
    m = ev[teil[0]].copy()
    for t in teil[1:]:
        if t.startswith("&"):
            x = ev[t[1:]]
            fenster = x.copy()
            for k in range(1, REGELN["paar_tage"] + 1):
                fenster[k:] |= x[:-k]
            m &= fenster
        else:
            m &= zu.get(t, np.zeros_like(m))
    return m


def text(teil):
    """Lesbare Beschreibung einer Kombination."""
    teile = []
    for t in teil:
        if t.startswith("&"):
            teile.append(f"{T.NAMEN.get(t[1:], t[1:])} (in den letzten {REGELN['paar_tage']} Tagen)")
        elif t.rstrip("+") in T.NAMEN:
            teile.append(T.NAMEN[t.rstrip("+")] + (" (bestätigt)" if t.endswith("+") else ""))
        else:
            teile.append(t)
    return " + ".join(teile)


class Daten:
    """Alle Werte aneinandergehaengt (Arrays je Ereignis/Zustand, 20-Tage-Ergebnis, Datum, Wert)."""

    def __init__(self, vorbereitet):
        hz = REGELN["horizont"]
        self.werte = [w["u"]["symbol"] for w in vorbereitet]
        teile_ev, teile_zu, ret_l, datum, wert, klasse = [], [], [], [], [], []
        zu_namen = set()
        for w in vorbereitet:
            zu_namen |= set(zustaende(w["ind"]))
        self.zu_namen = sorted(zu_namen)
        for nr, w in enumerate(vorbereitet):
            ind = w["ind"]
            ev = ereignisse(w["s"])
            zu = zustaende(ind)
            teile_ev.append(ev)
            teile_zu.append({k: zu.get(k, np.zeros(ind["n"], bool)) for k in self.zu_namen})
            ret = w["erg"][hz][0]
            k = H.KOSTEN.get(w["u"]["klasse"], 0.002)
            ret_l.append(np.where(np.isnan(ret), np.nan, ret))
            datum += ind["datum"]
            wert.append(np.full(ind["n"], nr))
            klasse.append(k)
        self.ev = {e: np.concatenate([t[e] for t in teile_ev]) for e in teile_ev[0]}
        self.zu = {z: np.concatenate([t[z] for t in teile_zu]) for z in self.zu_namen}
        self.ret = np.concatenate(ret_l)
        self.kosten = np.concatenate([np.full(len(r), k) for r, k in zip(ret_l, klasse)])
        self.datum = np.array(datum)
        self.wert = np.concatenate(wert)
        # Ereignis-Paare: die ersten Tage eines Werts nicht verwenden (das Fenster reichte sonst in den Vorgaenger)
        start = np.r_[True, self.wert[1:] != self.wert[:-1]]
        nah = start.copy()
        for k_ in range(1, REGELN["paar_tage"] + 1):
            nah[k_:] |= start[:-k_]
        self.start_nah = nah

    def ergebnis(self, r):
        sgn = 1 if r == "long" else -1
        return sgn * self.ret - self.kosten


def _ausduennen(idx, wert, abstand):
    aus, letzt, lw = [], -10 ** 9, -1
    for i in idx:
        if wert[i] != lw or i - letzt >= abstand:
            aus.append(i)
            letzt, lw = i, wert[i]
    return np.array(aus, int)


def _kennzahlen(x, basis_mittel, basis_quote):
    n = len(x)
    if n < 2:
        return {"n": n, "mittel": float(x.mean()) if n else None, "quote": float((x > 0).mean()) if n else None,
                "vorsprung": None, "t": None}
    sd = float(x.std(ddof=1)) or 1e-9
    v = float(x.mean()) - basis_mittel
    return {"n": n, "mittel": float(x.mean()), "median": float(np.median(x)), "quote": float((x > 0).mean()),
            "basis_quote": basis_quote, "vorsprung": v, "t": v / (sd / math.sqrt(n))}


def auswerten(vorbereitet, teilung, fortschritt=None):
    """Alle Kombinationen pruefen -> Ergebnis-dict (auch fuer kombis.json)."""
    d = Daten(vorbereitet)
    lern_m = d.datum < teilung
    gueltig = ~np.isnan(d.ret)
    basis = {}
    for r in ("long", "short"):
        e = d.ergebnis(r)
        for t, m in (("lern", lern_m), ("test", ~lern_m)):
            x = e[m & gueltig]
            basis[(r, t)] = (float(x.mean()), float((x > 0).mean()), len(x))
    kand = kandidaten(d.zu_namen)
    gefunden, lern_ok = [], 0
    for nr, teil in enumerate(kand):
        if fortschritt and nr % 2000 == 0:
            fortschritt(nr, len(kand))
        m = _feuert(teil, d.ev, d.zu)
        m &= gueltig
        if any(t.startswith("&") for t in teil):
            m &= ~d.start_nah
        idx = np.nonzero(m)[0]
        if len(idx) < REGELN["lern_min"]:
            continue
        r = richtung(teil)
        e = d.ergebnis(r)
        idx = _ausduennen(idx, d.wert, REGELN["abstand"])
        li, ti = idx[lern_m[idx]], idx[~lern_m[idx]]
        bm, bq, _ = basis[(r, "lern")]
        lk = _kennzahlen(e[li], bm, bq)
        if (lk["n"] < REGELN["lern_min"] or (lk["t"] or 0) < REGELN["lern_t"] or lk["quote"] <= bq
                or lk["mittel"] <= 0):
            continue
        lern_ok += 1
        bm2, bq2, _ = basis[(r, "test")]
        tk = _kennzahlen(e[ti], bm2, bq2)
        ok = (tk["n"] >= REGELN["test_min"] and (tk["vorsprung"] or 0) > 0 and (tk["t"] or 0) >= REGELN["test_t"]
              and (tk["mittel"] or 0) > 0)
        gefunden.append({"teile": list(teil), "text": text(teil), "richtung": r, "lern": lk, "test": tk,
                         "validiert": bool(ok),
                         "je_wert": _je_wert(d, idx, e, ~lern_m)})
    validiert = sorted([g for g in gefunden if g["validiert"]], key=lambda g: -g["test"]["t"])
    # Ueberschneidungen ausduennen: gleiche Ereignisbasis nur einmal mit der staerksten Variante
    auswahl, basis_ereignis = [], {}
    for g in validiert:
        schl = (g["teile"][0].rstrip("+"), g["richtung"])
        if basis_ereignis.get(schl, 0) >= 3:
            continue
        basis_ereignis[schl] = basis_ereignis.get(schl, 0) + 1
        auswahl.append(g)
    return {"version": "k1", "erstellt": datetime.date.today().isoformat(), "teilung": teilung, "regeln": REGELN,
            "werte": d.werte, "geprueft": len(kand), "lern_bestanden": lern_ok,
            "test_bestanden": len(validiert), "basis": {f"{r}_{t}": v for (r, t), v in basis.items()},
            "kombis": auswahl[:REGELN["max_kombis"]],
            "nur_lern": sorted([g for g in gefunden if not g["validiert"]], key=lambda g: -g["lern"]["t"])[:20]}


def _je_wert(d, idx, e, test_maske):
    aus = {}
    for nr, sym in enumerate(d.werte):
        if not sym.startswith("^"):
            continue
        j = idx[(d.wert[idx] == nr)]
        jt = j[test_maske[j]]
        x, xt = e[j], e[jt]
        aus[sym] = {"n": len(x), "mittel": float(x.mean()) if len(x) else None,
                    "quote": float((x > 0).mean()) if len(x) else None, "n_test": len(xt),
                    "mittel_test": float(xt.mean()) if len(xt) else None,
                    "quote_test": float((xt > 0).mean()) if len(xt) else None}
    return aus


def speichern(erg, pfad=PFAD):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(erg, f, ensure_ascii=False, indent=1)


_GELADEN = {}


def laden(pfad=PFAD):
    if pfad not in _GELADEN:
        try:
            with open(pfad, encoding="utf-8") as f:
                _GELADEN[pfad] = json.load(f)
        except (OSError, ValueError):
            _GELADEN[pfad] = {}
    return _GELADEN[pfad]


def treffer(ind, s, i, kombis=None):
    """Validierte Kombi-Signale, die am Tag i feuern -> Liste der Kombi-Eintraege."""
    kombis = (kombis or laden()).get("kombis") or []
    if not kombis:
        return []
    ev, zu = ereignisse(s), zustaende(ind)
    aus = []
    for k in kombis:
        try:
            if _feuert(tuple(k["teile"]), ev, zu)[i]:
                aus.append(k)
        except KeyError:
            continue
    return aus


def verlauf(ind, s, kombis=None, ab=None):
    """Tagesliste der Signale (alle Setups und validierte Kombis) mit spaeterer Entwicklung -> Liste von dicts."""
    kombis = (kombis or laden()).get("kombis") or []
    ev, zu = ereignisse(s), zustaende(ind)
    k_arr = [(k, _feuert(tuple(k["teile"]), ev, zu)) for k in kombis]
    c, o = ind["c"], ind["o"]
    n = ind["n"]
    aus = []
    for i in range(n):
        d = ind["datum"][i]
        if ab and d < ab:
            continue
        lang = [(sid, int(s[sid][i])) for sid in T.LONG if s[sid][i]]
        kurz = [(sid, int(s[sid][i])) for sid in T.SHORT if s[sid][i]]
        ks = [k for k, arr in k_arr if arr[i]]
        if not (lang or kurz or ks):
            continue
        fw = {}
        for hz in (5, 20, 60):
            fw[hz] = float(c[i + hz] / o[i + 1] - 1) if i + hz < n else None
        aus.append({"datum": d, "kurs": float(c[i]), "long": lang, "short": kurz, "kombis": ks, "fw": fw})
    return aus


def markdown(erg):
    """Abschnitt fuer docs/trading_intelligence_backtest.md."""
    def p(x):
        return "–" if x is None else f"{x * 100:+.1f} %"
    z = ["# Trading Intelligence – Kombi-Signale (Vergangenheitsprüfung)\n",
         f"Erstellt am {erg['erstellt']}. Geprüft: {erg['geprueft']} Kombinationen (Signal allein, Signal + 1–2 "
         f"Marktzustände, zwei Signale innerhalb von {REGELN['paar_tage']} Tagen) über {len(erg['werte'])} Werte. "
         f"Lernzeitraum bis {erg['teilung']}, Test ab {erg['teilung']}. Ergebnis je Fall: Rendite nach "
         f"{REGELN['horizont']} Handelstagen nach Kosten, je Wert höchstens ein Fall alle {REGELN['abstand']} Tage.\n",
         f"- Lernzeitraum bestanden (mind. {REGELN['lern_min']} Fälle, t ≥ {REGELN['lern_t']}, im Plus): "
         f"**{erg['lern_bestanden']}**",
         f"- Zusätzlich im Testzeitraum bestätigt (mind. {REGELN['test_min']} Fälle, t ≥ {REGELN['test_t']}, im Plus): "
         f"**{erg['test_bestanden']}** → automatische Kombi-Signale\n",
         "| Richtung | Kombination | Lern: Fälle | Lern: Ø | Test: Fälle | Test: Ø | Test: positiv | Basis | NDX | DAX |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for g in erg["kombis"] + erg["nur_lern"]:
        jw = g.get("je_wert") or {}
        z.append(f"| {g['richtung']}{'' if g['validiert'] else ' (nur Lern)'} | {g['text']} | {g['lern']['n']} | "
                 f"{p(g['lern']['mittel'])} | {g['test']['n']} | {p(g['test']['mittel'])} | "
                 f"{'–' if g['test']['quote'] is None else str(round(g['test']['quote'] * 100)) + ' %'} | "
                 f"{round(g['test'].get('basis_quote', 0) * 100)} % | "
                 f"{(jw.get('^NDX') or {}).get('n', 0)} / {p((jw.get('^NDX') or {}).get('mittel'))} | "
                 f"{(jw.get('^GDAXI') or {}).get('n', 0)} / {p((jw.get('^GDAXI') or {}).get('mittel'))} |")
    z.append("\nBei so vielen geprüften Kombinationen besteht auch Zufall manchmal den Lernzeitraum – deshalb die "
             "strenge Schwelle und die getrennte Prüfung. Keine Anlageberatung.")
    return "\n".join(z) + "\n"


def main(argv=None):
    """Vergangenheitspruefung von der Kommandozeile: python ti_kombi.py --state <State-Repo-Ordner>
    Schreibt ti_modelle/kombis.json (aktiv nach Merge per Pull Request = Freigabe)."""
    import argparse

    import requests

    import ti_backtest as B
    import ti_daten as TD
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    a = ap.parse_args(argv)
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    uni, _ = TD.universum(TD.isins_aus_ordner(a.state), requests.get)
    vb, _ = B.vorbereiten(TD.werte_laden(uni, requests.get, jetzt))
    erg = auswerten(vb, B.TEILUNG)
    speichern(erg)
    print(markdown(erg))
    return erg


if __name__ == "__main__":
    main()
