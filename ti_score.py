"""Trading Intelligence - Long/Short Opportunity Score (0-100) und Alarm-Mindestanforderungen.

Der Score ist eine BEWERTUNG der Setup-Qualitaet, keine Erfolgswahrscheinlichkeit. Gewichte und Schwellen sind
vorab festgelegt (GEWICHTE, ALARM) und werden im Backtest (ti_backtest.py) auf einem zeitlich spaeteren Testzeitraum
geprueft - nicht auf den Testdaten optimiert. Erst wenn diese Pruefung besteht, gilt die Gewichtung als validiert.

Bausteine (Summe hoechstens 100):
  Setups     bis 35  je unabhaengiger Familie: bestaetigt 12, frueh 6
  Historie   bis 35  Vergleichsfaelle (Pattern Matching, 20 Tage): Trefferquote ueber der Basisquote derselben
                     Vergleichsgruppe (bis 20) und Medianrendite ueber dem Basis-Median (bis 15); erst ab
                     MIN_FAELLE effektiven Faellen, darunter 0 ("historisch nicht validiert")
  Kontext    bis 15  Marktumfeld (Leitindex ueber/unter SMA 200 passend zur Richtung), Trend bzw. Ueberdehnung
                     passend zum Setup-Typ, Volumenbestaetigung
  Risiko     bis 15  Chance-Risiko-Verhaeltnis (zu Kursziel 2), Liquiditaet, Datenqualitaet
Abzuege: widerspruechliche Lage (Long und Short gleichzeitig >= 60) -15 fuer beide; veraltete/fehlerhafte Daten ->
hoechstens 59 (kein Signal).
"""
import ti_historie as H
import ti_technik as T

GEWICHTE = {"setup_bestaetigt": 12, "setup_frueh": 6, "setup_max": 35, "hist_quote": 20, "hist_median": 15,
            "kontext_markt": 5, "kontext_typ": 5, "kontext_volumen": 5, "crv3": 10, "crv2": 5, "liquide": 3,
            "daten": 2, "widerspruch": 15, "hist_quote_voll_pp": 15}
ALARM = {"score": 85, "crv": 3.0, "bestaetigungen": 2, "liquide": True, "daten_ok": True, "hist_validiert": True}
KLASSEN = [(95, "Außergewöhnliches Setup"), (90, "Sehr interessantes Setup"), (85, "Starkes Setup"),
           (75, "Interessante Beobachtung"), (60, "Unbestätigtes Setup"), (0, "Kein relevantes Signal")]
TREND_TYPEN = {"L_ruecksetzer", "L_ausbruch", "L_struktur", "L_kaufdruck", "S_erholung", "S_bruch", "S_struktur"}
HORIZONT_SCORE = 20
# Aktives Score-Modell (ti_modelle/<version>.json). Aenderung nur per Pull Request: versioniert, freigegeben,
# rueckgaengig machbar. Ist eine Richtung im Modell nicht validiert, gibt es fuer sie keine Einstiegsalarme.
AKTIVES_MODELL = "v2"


def klasse(score):
    return next(t for g, t in KLASSEN if score >= g)


def hist_validiert(st):
    """Historische Validierung: genug effektive Faelle und untere Grenze des 95-%-Intervalls ueber der Basisquote."""
    return bool(st and st.get("quote") is not None and st["ki"][0] is not None and st["ki"][0] > st["basis_quote"])


def bewerten(richtung, setups_liste, hist, mk, ind, i, leit_ueber_sma200=None, daten_ok=True, liquide=True):
    """-> {"score", "klasse", "teile": {...}, "gruende": [...], "bestaetigungen", "hist_validiert"}"""
    g = GEWICHTE
    teile, gruende = {}, []
    # Setups
    fam = {}
    for x, stufe in setups_liste:
        fam[T.FAMILIE[x]] = max(fam.get(T.FAMILIE[x], 0), stufe)
    teile["setups"] = min(g["setup_max"], sum(g["setup_bestaetigt"] if v == 2 else g["setup_frueh"] for v in fam.values()))
    best, alle = T.bestaetigungen(setups_liste)
    # Historie
    st = (hist or {}).get(HORIZONT_SCORE)
    hp = 0.0
    if st and st.get("quote") is not None:
        edge_pp = (st["quote"] - st["basis_quote"]) * 100
        hp += g["hist_quote"] * min(1.0, max(0.0, edge_pp / g["hist_quote_voll_pp"]))
        streu = max(1e-6, (st["quantile"][75] - st["quantile"][25]))
        hp += g["hist_median"] * min(1.0, max(0.0, (st["median"] - st["basis_median"]) / (0.5 * streu)))
    else:
        gruende.append("historisch nicht validiert (zu wenige vergleichbare Fälle)")
    teile["historie"] = round(hp, 1)
    # Kontext
    k = 0
    if leit_ueber_sma200 is not None and (leit_ueber_sma200 == (richtung == "long")):
        k += g["kontext_markt"]
    typen = {x for x, _ in setups_liste}
    c, s200, r = ind["c"][i], ind["sma200"][i], ind["rsi"][i]
    if typen & TREND_TYPEN:
        if (richtung == "long" and c > s200) or (richtung == "short" and c < s200):
            k += g["kontext_typ"]
    elif (richtung == "long" and r < 35) or (richtung == "short" and r > 65):
        k += g["kontext_typ"]
    if ind["hat_volumen"] and ind["vol50"][i] > 0 and ind["v"][i] >= 1.5 * ind["vol50"][i]:
        k += g["kontext_volumen"]
    teile["kontext"] = k
    # Risiko
    rk = 0
    crv = mk["crv_haupt"] if mk else 0
    rk += g["crv3"] if crv >= 3 else g["crv2"] if crv >= 2 else 0
    rk += g["liquide"] if liquide else 0
    rk += g["daten"] if daten_ok else 0
    teile["risiko"] = rk
    score = teile["setups"] + teile["historie"] + teile["kontext"] + teile["risiko"]
    if not setups_liste:
        score = min(score, 0)
    if not daten_ok:
        score = min(score, 59)
        gruende.append("Daten veraltet oder fehlerhaft – kein Signal")
    score = int(round(max(0, min(100, score))))
    return {"score": score, "klasse": klasse(score), "teile": teile, "gruende": gruende, "bestaetigungen": best,
            "familien": alle, "hist_validiert": hist_validiert(st), "crv": crv}


def widerspruch(long_b, short_b):
    """Beide Richtungen >= 60: als widerspruechlich kennzeichnen und beide abwerten."""
    if long_b["score"] >= 60 and short_b["score"] >= 60:
        for b in (long_b, short_b):
            b["score"] = max(0, b["score"] - GEWICHTE["widerspruch"])
            b["klasse"] = klasse(b["score"])
            b["gruende"].append("widersprüchliche Marktlage (Long und Short gleichzeitig ausgeprägt)")
            b["widerspruch"] = True
    return long_b, short_b


def alarm_pruefen(b, liquide=True, daten_ok=True, a=None):
    """Mindestanforderungen (ohne Risk-Manager-Veto und Auditor - die folgen in Etappe 2) -> (ok, fehlend)."""
    a = a or ALARM
    fehlt = []
    if b["score"] < a["score"]:
        fehlt.append(f"Score {b['score']} < {a['score']}")
    if b["crv"] < a["crv"]:
        fehlt.append(f"CRV {b['crv']:.1f} < {a['crv']:.0f}")
    if b["bestaetigungen"] < a["bestaetigungen"]:
        fehlt.append(f"{b['bestaetigungen']} unabhängige Bestätigungen < {a['bestaetigungen']}")
    if a["liquide"] and not liquide:
        fehlt.append("zu geringe Liquidität")
    if a["daten_ok"] and not daten_ok:
        fehlt.append("Daten nicht aktuell/zuverlässig")
    if a["hist_validiert"] and not b["hist_validiert"]:
        fehlt.append("historisch nicht validiert")
    return not fehlt, fehlt


# ---------------------------------------------------------------------------------------------------- Evidenz
# Evidenzstufe statt Score als Hauptaussage (Audit P0-2):
#   A = historisch geprueft: validiertes Kombi-Signal (Lern- und Testzeitraum getrennt bestanden)
#   B = Hinweis: ein bestaetigtes Setup war im Lern- UND Testzeitraum im Plus (mind. 30 Trades) oder die historisch
#       vergleichbaren Lagen sind statistisch auffaellig - aber nicht streng validiert
#   C = unbelegt
# E-Mails fuer Einstieg/Fruehwarnung nur bei Stufe A (Evidenz-Gate, Audit P0-1; abschaltbar: einst["evidenz_gate"]).
EVIDENZ_TEXT = {"A": "Evidenz A – historisch geprüft", "B": "Evidenz B – Hinweis, nicht validiert",
                "C": "Evidenz C – unbelegt"}
_SETUP_STAT = {}


def setup_statistik_laden():
    if "d" not in _SETUP_STAT:
        import json
        import os
        pfad = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle", "setup_statistik.json")
        try:
            with open(pfad, encoding="utf-8") as f:
                _SETUP_STAT["d"] = json.load(f).get("setups") or {}
        except (OSError, ValueError):
            _SETUP_STAT["d"] = {}
    return _SETUP_STAT["d"]


def evidenz(setups_liste, kombis=None, hist_validiert=False, stat=None):
    """-> {"stufe": "A"|"B"|"C", "text", "gruende": [...]}"""
    if kombis:
        return {"stufe": "A", "text": EVIDENZ_TEXT["A"],
                "gruende": ["validiertes Kombi-Signal: " + "; ".join(k["text"] for k in kombis[:2])]}
    stat = setup_statistik_laden() if stat is None else stat
    gruende = []
    for sid, stufe in setups_liste or []:
        if stufe != 2:
            continue
        a = (stat.get(sid) or {}).get("alle") or {}
        lern, test = a.get("bestaetigt_lern") or {}, a.get("bestaetigt_test") or {}
        if (test.get("trades") or 0) >= 30 and (test.get("mittel_r") or 0) > 0 and (lern.get("mittel_r") or 0) > 0:
            gruende.append(f"{sid}: Test ab 2019 {test['trades']} Trades, Ø {test['mittel_r']:+.2f} R")
    if hist_validiert:
        gruende.append("vergleichbare historische Lagen statistisch auffällig")
    stufe = "B" if gruende else "C"
    return {"stufe": stufe, "text": EVIDENZ_TEXT[stufe], "gruende": gruende}


def kosten(klasse_wert):
    return H.KOSTEN.get(klasse_wert, 0.002)


# ---------------------------------------------------------------------------------------------------- Score v2
def score_merkmale(richtung, setups_liste, hist, mk, ind, i, leit_ueber_sma200=None):
    """Zahlenmerkmale eines Signalfalls fuer das kalibrierte Modell (ti_kalibrierung) - nur Daten bis Tag i."""
    ids = T.LONG if richtung == "long" else T.SHORT
    x = {}
    stufe = dict(setups_liste)
    for sid in ids:
        x[sid] = {2: 1.0, 1: 0.5}.get(stufe.get(sid, 0), 0.0)
    best, fam = T.bestaetigungen(setups_liste)
    x["bestaetigungen"], x["familien"] = float(best), float(fam)
    st = (hist or {}).get(HORIZONT_SCORE)
    if st and st.get("quote") is not None:
        streu = max(1e-6, st["quantile"][75] - st["quantile"][25])
        x["hist_edge"] = st["quote"] - st["basis_quote"]
        x["hist_median"] = (st["median"] - st["basis_median"]) / streu
        x["hist_fehlt"] = 0.0
    else:
        x["hist_edge"], x["hist_median"], x["hist_fehlt"] = 0.0, 0.0, 1.0
    x["markt_passend"] = 0.5 if leit_ueber_sma200 is None else float(leit_ueber_sma200 == (richtung == "long"))
    c, s200, r = ind["c"][i], ind["sma200"][i], ind["rsi"][i]
    x["trend_passend"] = float((c > s200) == (richtung == "long"))
    x["rsi"] = (r - 50) / 50 * (1 if richtung == "long" else -1)
    x["volumen"] = float(bool(ind["hat_volumen"] and ind["vol50"][i] > 0 and ind["v"][i] >= 1.5 * ind["vol50"][i]))
    x["crv"] = min(5.0, float(mk["crv_haupt"])) if mk else 0.0
    x["risiko_atr"] = min(5.0, float(mk["risiko_pct"] / mk["atr_pct"])) if mk else 0.0
    return x
