"""ASIO Etappe 2 - Statistik je Signalmuster, Ursachenanalyse, Qualitaetsveraenderung, Kalibrierung.

Datengrundlage: rekonstruierte Walk-Forward-Trigger (ti_modelle/asio_rekonstruktion.json.gz) + live registrierte
Signale aus dem ASIO-Log, bewertet nach Regeln v1 (ti_asio). Nur abgeschlossene Faelle (nicht "offen").

Unabhaengigkeit: Aufeinanderfolgende Trigger desselben Index/derselben Ebene/Richtung innerhalb der Haltedauer
gehoeren zur selben Marktbewegung und zaehlen fuer Statistik und Signifikanz nur einmal (erster Trigger je Cluster,
"n_eff"). So verbessern wiederholte Ausgaben die Statistik nicht kuenstlich.

Kennzahlen je Gruppe (auf n_eff): Trefferquote (Klasse "erfolgreich") mit Wilson-95-%-KI, Fehlsignalquote,
Durchschnitt netto mit t-Wert und p-Wert, Durchschnittsgewinn/-verlust, Profit Factor, laengste Verlustserie,
groesster Rueckgang der Summenkurve. Mehrfachtests: Benjamini-Hochberg (FDR 10 %) ueber alle Gruppen einer Auswertung.
Kleine Stichproben (n_eff < 30) werden ausdruecklich gekennzeichnet.

Qualitaetsveraenderung: juengste zwei Jahre gegen die Zeit davor (Welch-t); "verschlechtert"/"verbessert" nur bei
p < 0,05 und je mindestens 15 Faellen, sonst "stabil" oder "zu wenig Daten".

Ursachen (feste Regeln, je fehlerhaftem Fall): gegen den Trend, hohe/sehr niedrige Volatilitaet (VIX), sofortige
Gegenbewegung, Gewinn nicht gehalten, schwaches Signal (unterstes Drittel der Staerke), Handelsbeginn/-ende,
ein einziges tragendes Signal. "Systematisch" nur, wenn die Fehlerquote MIT dem Merkmal signifikant hoeher ist als
OHNE (Zwei-Anteile-z-Test, BH-korrigiert, je mindestens 30 Faelle) - sonst Zufall/normale Schwankung.
Nachrichten/Kalender sind nicht angebunden und koennen nicht als Ursache erkannt werden.
"""
import datetime
import math

import ti_asio as ASIO

MIN_N = 30
DRIFT_JAHRE = 2
DRIFT_MIN = 15
FDR = 0.10
HALTE_MIN = {"5m": 60, "15m": 120, "30m": 240, "60m": 420}        # Haltedauer in Minuten (intraday)
HALTE_TAGE_1D = 28                                                 # 20 Handelstage ~ 28 Kalendertage
URSACHEN = {
    "gegen_trend": "gegen den Trend (Lage zur SMA 200)",
    "vix_hoch": "hohe Volatilität (VIX ≥ 25)",
    "vix_niedrig": "sehr ruhiger Markt (VIX < 13)",
    "sofort_gegen": "sofortige Gegenbewegung (erster Prüfpunkt ≤ −Band)",
    "nicht_gehalten": "Gewinn nicht gehalten (zwischendurch ≥ 2 × Band im Plus)",
    "schwach": "schwaches Signal (unterstes Drittel der Stärke)",
    "eroeffnung": "Handelsbeginn (erste 30 Minuten)",
    "schluss": "Handelsende (letzte Stunde)",
    "einzeln": "nur ein tragendes Signal",
}
# Verlaufsmuster beschreiben, WIE ein Signal scheiterte (erst nach dem Signal bekannt) - keine vorab erkennbare
# Ursache, daher ohne Signifikanztest und nicht als "systematisch" einstufbar.
VERLAUF = {"sofort_gegen", "nicht_gehalten"}


# ---------------------------------------------------------------------------------------------------- Grundlagen
def _zeit(f):
    k = str(f["kerze"])
    return datetime.datetime.fromisoformat(k if "T" in k else k + "T00:00")


def faelle_sammeln(rekon, log=None):
    """Abgeschlossene Faelle aus Rekonstruktion + Live-Log (Live ersetzt denselben Trigger nicht doppelt)."""
    aus, gesehen = [], set()
    for f in (rekon or {}).get("faelle") or []:
        if f.get("klasse") in (None, "offen"):
            continue
        aus.append(dict(f, quelle="rekonstruiert"))
        gesehen.add((f["index"], f["ebene"], str(f["kerze"])[:16], f["richtung"]))
    for s in ASIO.stand(log).values():
        e, d = s["ende"], s["signal"]
        if not e:
            continue
        key = (d["index"], d["ebene"], str(d.get("kerze"))[:16], d["richtung"])
        if key in gesehen:
            continue
        pr = s["pruefungen"]
        reg = d.get("regime") or {}
        aus.append({"index": d["index"], "ebene": d["ebene"], "richtung": d["richtung"], "kerze": d.get("kerze"),
                    "kurs": d.get("kurs"), "gruende": [a for a, _ in d.get("gruende") or []][:4],
                    "staerke": d.get("staerke"), **{f"p{p}": v.get("netto") for p, v in pr.items()},
                    "netto": e.get("netto"), "mfe": e.get("mfe"), "mae": e.get("mae"), "klasse": e.get("klasse"),
                    "trend": reg.get("trend"), "vix": reg.get("vix"), "status": d.get("status"), "quelle": "live",
                    "mob": (d.get("mob") or {}).get("bezug")})
    return aus


def cluster_markieren(faelle):
    """Setzt f["erster"] = True nur fuer den ersten Trigger je Marktbewegung (gleicher Index/Ebene/Richtung
    innerhalb der Haltedauer). Liefert die Liste sortiert nach Zeit."""
    faelle = sorted(faelle, key=lambda f: (f["index"], f["ebene"], f["richtung"], str(f["kerze"])))
    letzt = {}
    for f in faelle:
        key = (f["index"], f["ebene"], f["richtung"])
        t = _zeit(f)
        frei = letzt.get(key)
        f["erster"] = frei is None or t >= frei
        if f["erster"]:
            letzt[key] = t + (datetime.timedelta(days=HALTE_TAGE_1D) if f["ebene"] == "1d"
                              else datetime.timedelta(minutes=HALTE_MIN[f["ebene"]]))
    return sorted(faelle, key=lambda f: str(f["kerze"]))


def _normal_p(z):
    return math.erfc(abs(z) / math.sqrt(2))                   # zweiseitig


def wilson(k, n, z=1.96):
    if not n:
        return None, None
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)


def kennzahlen(faelle):
    """Kennzahlen auf den unabhaengigen Faellen (erster je Cluster)."""
    alle = [f for f in faelle if f.get("netto") is not None]
    eff = [f for f in alle if f.get("erster", True)]
    n = len(eff)
    aus = {"n": len(alle), "n_eff": n, "klein": n < MIN_N}
    if not n:
        return aus
    w = [f["netto"] for f in eff]
    erf = sum(1 for f in eff if f["klasse"] == "erfolgreich")
    fehl = sum(1 for f in eff if f["klasse"] == "fehlerhaft")
    m = sum(w) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in w) / (n - 1)) if n > 1 else 0.0
    t = m / (sd / math.sqrt(n)) if n > 1 and sd > 0 else 0.0
    gew, verl = [x for x in w if x > 0], [x for x in w if x < 0]
    serie = best = 0
    for x in w:
        serie = serie + 1 if x <= 0 else 0
        best = max(best, serie)
    summe = spitze = dd = 0.0
    for x in w:
        summe += x
        spitze = max(spitze, summe)
        dd = min(dd, summe - spitze)
    lo, hi = wilson(erf, n)
    aus.update({"quote": erf / n, "quote_ki": [lo, hi], "fehlquote": fehl / n, "mittel": m, "t": t,
                "p": _normal_p(t) if n > 1 else 1.0, "gewinn": sum(gew) / len(gew) if gew else None,
                "verlust": sum(verl) / len(verl) if verl else None,
                "pf": sum(gew) / -sum(verl) if verl else None, "serie": best, "dd": dd,
                "unten": m - 1.645 * sd / math.sqrt(n) if n > 1 else None})
    return aus


def bh(pwerte, fdr=FDR):
    """Benjamini-Hochberg -> Liste bool (signifikant) in Eingabereihenfolge."""
    idx = sorted(range(len(pwerte)), key=lambda i: pwerte[i])
    m = len(pwerte)
    grenze = -1
    for rang, i in enumerate(idx, 1):
        if pwerte[i] <= fdr * rang / m:
            grenze = rang
    ok = set(idx[:grenze]) if grenze > 0 else set()
    return [i in ok for i in range(m)]


# ---------------------------------------------------------------------------------------------------- Gruppen
GRUPPIERUNG = {
    "grund": "Index · Ebene · Richtung",
    "hauptsignal": "+ stärkstes auslösendes Signal",
    "einzelsignal": "jedes beteiligte Signal",
    "trend": "+ Lage zur SMA 200",
    "vix": "+ Volatilität (VIX)",
    "tageszeit": "+ Tageszeit (intraday)",
    "staerke": "+ Stärke (Drittel)",
    "mob": "+ projekt30-Bezug (MOB-Marke)",
}


def _vix_klasse(v):
    if v is None:
        return "VIX unbekannt"
    return "VIX < 15" if v < 15 else "VIX 15–25" if v < 25 else "VIX ≥ 25"


def _tageszeit(f):
    k = str(f["kerze"])
    if "T" not in k:
        return "Tageskerze"
    h = int(k[11:13])
    return "vormittags" if h < 12 else "mittags" if h < 15 else "nachmittags"


def staerke_drittel(faelle):
    """Grenzen der Staerke-Drittel je (Index, Ebene, Richtung)."""
    werte = {}
    for f in faelle:
        if f.get("staerke") is not None:
            werte.setdefault((f["index"], f["ebene"], f["richtung"]), []).append(f["staerke"])
    aus = {}
    for k, v in werte.items():
        v = sorted(v)
        aus[k] = (v[len(v) // 3], v[2 * len(v) // 3]) if len(v) >= 3 else (None, None)
    return aus


def schluessel(f, art, drittel=None):
    """-> Liste von Gruppenschluesseln (Tupel) eines Falls fuer die Gruppierung art."""
    basis = (f["index"], f["ebene"], f["richtung"])
    if art == "grund":
        return [basis]
    if art == "hauptsignal":
        return [basis + ((f.get("gruende") or ["–"])[0],)]
    if art == "einzelsignal":
        return [basis + (g,) for g in (f.get("gruende") or [])] or [basis + ("–",)]
    if art == "trend":
        return [basis + (f.get("trend") or "Trend unbekannt",)]
    if art == "vix":
        return [basis + (_vix_klasse(f.get("vix")),)]
    if art == "tageszeit":
        return [basis + (_tageszeit(f),)]
    if art == "mob":
        return [basis + ({"bestätigt": "MOB-bestätigt", "gegen": "gegen MOB-Marke"}.get(f.get("mob"), "ohne MOB-Bezug"),)]
    if art == "staerke":
        a, b = (drittel or {}).get(basis, (None, None))
        s = f.get("staerke")
        if s is None or a is None:
            return [basis + ("Stärke unbekannt",)]
        return [basis + ("schwach" if s <= a else "mittel" if s <= b else "stark",)]
    raise ValueError(art)


def gruppen(faelle, art):
    """Kennzahlen je Gruppe + BH-Signifikanz (Durchschnitt != 0) -> Liste dicts, beste zuerst."""
    faelle = cluster_markieren(faelle)
    dr = staerke_drittel(faelle)
    g = {}
    for f in faelle:
        for k in schluessel(f, art, dr):
            g.setdefault(k, []).append(f)
    zeilen = []
    for k, fl in g.items():
        kz = kennzahlen(fl)
        if not kz.get("n_eff"):
            continue
        zeilen.append({"gruppe": k, **kz, "drift": drift(fl)})
    sig = bh([z.get("p", 1.0) if not z["klein"] else 1.0 for z in zeilen])
    for z, s in zip(zeilen, sig):
        z["signifikant"] = s
        z["bewertung"] = ("belegt positiv" if s and z["mittel"] > 0 else "belegt negativ" if s and z["mittel"] < 0
                          else "zu wenig Fälle" if z["klein"] else "nicht unterscheidbar von Zufall")
    zeilen.sort(key=lambda z: -(z.get("unten") if z.get("unten") is not None else -9))
    return zeilen


# ---------------------------------------------------------------------------------------------------- Drift
def drift(faelle, jetzt=None, jahre=DRIFT_JAHRE):
    """Juengste `jahre` Jahre gegen davor (unabhaengige Faelle) -> dict."""
    eff = [f for f in faelle if f.get("erster", True) and f.get("netto") is not None]
    if not eff:
        return {"status": "zu wenig Daten"}
    jetzt = jetzt or max(_zeit(f) for f in eff)
    grenze = jetzt - datetime.timedelta(days=365 * jahre)
    neu = [f["netto"] for f in eff if _zeit(f) >= grenze]
    alt = [f["netto"] for f in eff if _zeit(f) < grenze]
    aus = {"n_neu": len(neu), "n_alt": len(alt), "mittel_neu": sum(neu) / len(neu) if neu else None,
           "mittel_alt": sum(alt) / len(alt) if alt else None}
    if len(neu) < DRIFT_MIN or len(alt) < DRIFT_MIN:
        aus["status"] = "zu wenig Daten"
        return aus

    def var(x):
        m = sum(x) / len(x)
        return sum((v - m) ** 2 for v in x) / (len(x) - 1)
    se = math.sqrt(var(neu) / len(neu) + var(alt) / len(alt))
    t = (aus["mittel_neu"] - aus["mittel_alt"]) / se if se > 0 else 0.0
    p = _normal_p(t)
    aus.update({"t": t, "p": p, "status": ("verbessert" if t > 0 else "verschlechtert") if p < 0.05 else "stabil"})
    return aus


def jahresverlauf(faelle):
    """Je Kalenderjahr: n_eff, Trefferquote, Durchschnitt (unabhaengige Faelle)."""
    faelle = cluster_markieren(faelle)
    j = {}
    for f in faelle:
        if f.get("erster") and f.get("netto") is not None:
            j.setdefault(str(f["kerze"])[:4], []).append(f)
    return [{"jahr": k, **{x: kennzahlen(v).get(x) for x in ("n_eff", "quote", "mittel")}} for k, v in sorted(j.items())]


# ---------------------------------------------------------------------------------------------------- Ursachen
def merkmale(f, drittel=None):
    """Feste Merkmale eines Falls (nur Daten zum Signalzeitpunkt bzw. Verlauf nach Regeln v1)."""
    eb, r = f["ebene"], f["richtung"]
    band = ASIO.BAND[eb]
    m = set()
    if f.get("trend"):
        if (r == "long") == (f["trend"] == "unter SMA 200"):
            m.add("gegen_trend")
    if f.get("vix") is not None:
        if f["vix"] >= 25:
            m.add("vix_hoch")
        elif f["vix"] < 13:
            m.add("vix_niedrig")
    erster = ASIO.PRUEFPUNKTE[eb][0]
    if f.get(f"p{erster}") is not None and f[f"p{erster}"] <= -band:
        m.add("sofort_gegen")
    if f.get("mfe") is not None and f["mfe"] >= 2 * band and (f.get("netto") or 0) <= -band:
        m.add("nicht_gehalten")
    a, _ = (drittel or {}).get((f["index"], eb, r), (None, None))
    if a is not None and f.get("staerke") is not None and f["staerke"] <= a:
        m.add("schwach")
    k = str(f["kerze"])
    if "T" in k:
        import ti_intraday as I
        cfg = I.INDIZES.get(f["index"]) or {}
        hm = int(k[11:13]) * 60 + int(k[14:16])
        auf = cfg.get("auf", (9, 0))
        zu = cfg.get("zu", (17, 30))
        if hm < auf[0] * 60 + auf[1] + 30:
            m.add("eroeffnung")
        if hm >= zu[0] * 60 + zu[1] - 60:
            m.add("schluss")
    if len(f.get("gruende") or []) == 1:
        m.add("einzeln")
    return m


def ursachen(faelle):
    """Je Merkmal: Fehlerquote mit/ohne Merkmal, Anteil an den Fehlsignalen, z-Test, BH -> Liste (systematische
    zuerst). Nur unabhaengige Faelle."""
    faelle = [f for f in cluster_markieren(faelle) if f.get("erster") and f.get("netto") is not None]
    dr = staerke_drittel(faelle)
    mk = [(f, merkmale(f, dr)) for f in faelle]
    fehl_gesamt = sum(1 for f, _ in mk if f["klasse"] == "fehlerhaft")
    zeilen = []
    for key, text in URSACHEN.items():
        if key in VERLAUF:
            continue
        mit = [f for f, m in mk if key in m]
        ohne = [f for f, m in mk if key not in m]
        if not mit:
            continue
        fm = sum(1 for f in mit if f["klasse"] == "fehlerhaft")
        fo = sum(1 for f in ohne if f["klasse"] == "fehlerhaft")
        q_mit = fm / len(mit)
        q_ohne = fo / len(ohne) if ohne else None
        p = 1.0
        if ohne and len(mit) >= MIN_N and len(ohne) >= MIN_N:
            pp = (fm + fo) / (len(mit) + len(ohne))
            se = math.sqrt(pp * (1 - pp) * (1 / len(mit) + 1 / len(ohne)))
            z = (q_mit - q_ohne) / se if se > 0 else 0.0
            p = _normal_p(z) if z > 0 else 1.0                      # nur "mehr Fehler mit Merkmal"
        zeilen.append({"merkmal": key, "text": text, "n_mit": len(mit), "n_ohne": len(ohne),
                       "fehlquote_mit": q_mit, "fehlquote_ohne": q_ohne,
                       "anteil_fehl": fm / fehl_gesamt if fehl_gesamt else None,
                       "mittel_mit": sum(f["netto"] for f in mit) / len(mit),
                       "mittel_ohne": sum(f["netto"] for f in ohne) / len(ohne) if ohne else None, "p": p})
    sig = bh([z["p"] for z in zeilen])
    for z, s in zip(zeilen, sig):
        z["systematisch"] = s
        z["einordnung"] = ("systematisch" if s else "zu wenig Fälle" if z["n_mit"] < MIN_N
                           else "Zufall / normale Schwankung")
    zeilen.sort(key=lambda z: (not z["systematisch"], -(z["fehlquote_mit"] - (z["fehlquote_ohne"] or 0))))
    return zeilen


def verlaufsmuster(faelle):
    """Wie sind die Fehlsignale gescheitert? Anteil je Verlaufsmuster an den fehlerhaften Faellen."""
    fl = [f for f in cluster_markieren(faelle) if f.get("erster") and f.get("klasse") == "fehlerhaft"]
    if not fl:
        return []
    aus = []
    for key in VERLAUF:
        n = sum(1 for f in fl if key in merkmale(f))
        aus.append({"merkmal": key, "text": URSACHEN[key], "n": n, "anteil": n / len(fl)})
    return sorted(aus, key=lambda z: -z["anteil"])


def fall_ursachen(f, drittel=None):
    """Merkmalstexte eines einzelnen Falls (fuer die Signalliste)."""
    return [URSACHEN[k] for k in URSACHEN if k in merkmale(f, drittel)]


# ---------------------------------------------------------------------------------------------------- Kalibrierung
def kalibrierung(faelle):
    """Bringen staerkere Signale bessere Ergebnisse? Je (Index, Ebene, Richtung) und Staerke-Drittel."""
    faelle = cluster_markieren(faelle)
    dr = staerke_drittel(faelle)
    g = {}
    for f in faelle:
        for k in schluessel(f, "staerke", dr):
            g.setdefault(k, []).append(f)
    aus, roh = {}, {}
    for k, fl in g.items():
        aus.setdefault(k[:3], {})[k[3]] = kennzahlen(fl)
        roh.setdefault(k[:3], {})[k[3]] = [f["netto"] for f in fl if f.get("erster") and f.get("netto") is not None]
    zeilen = []
    for basis, d in aus.items():
        s, st = d.get("schwach") or {}, d.get("stark") or {}
        if st.get("n_eff", 0) < MIN_N or s.get("n_eff", 0) < MIN_N:
            aussage, p = "zu wenig Fälle", None
        else:
            a, b = roh[basis].get("stark") or [], roh[basis].get("schwach") or []

            def var(x):
                m = sum(x) / len(x)
                return sum((v - m) ** 2 for v in x) / (len(x) - 1)
            se = math.sqrt(var(a) / len(a) + var(b) / len(b))
            t = (st["mittel"] - s["mittel"]) / se if se > 0 else 0.0
            p = _normal_p(t)
            aussage = ("stärker = besser" if t > 0 else "stärker = schlechter") if p < 0.05 else \
                "kein belegter Unterschied"
        zeilen.append({"gruppe": basis, "schwach": s, "mittel": d.get("mittel") or {}, "stark": st,
                       "aussage": aussage, "p": p})
    return zeilen


# ---------------------------------------------------------------------------------------------------- Ueberblick
def ueberblick(faelle):
    """Staerkste/schwaechste Muster, wiederkehrende Fehlsignale, Qualitaetsveraenderungen."""
    g = gruppen(faelle, "hauptsignal") + gruppen(faelle, "grund")
    gross = [z for z in g if not z["klein"]]
    return {"staerkste": [z for z in gross if z["bewertung"] == "belegt positiv"][:8],
            "schwaechste": sorted([z for z in gross if z["bewertung"] == "belegt negativ"],
                                  key=lambda z: z["mittel"])[:8],
            "fehlsignale": sorted([z for z in gross if z.get("fehlquote", 0) >= 0.5], key=lambda z: -z["fehlquote"])[:8],
            "drift": [z for z in g if (z.get("drift") or {}).get("status") in ("verschlechtert", "verbessert")]}


# ---------------------------------------------------------------------------------------------------- Regime
def regime_ergaenzen(faelle, tages, vix):
    """Rekonstruierte Faelle um Trend (SMA 200) und VIX ergaenzen - nur zum Signalzeitpunkt bekannte Werte:
    Trend vom Vortag (Tagesebene: vom Signaltag selbst, der Schluss ist dann bekannt), VIX immer vom Vortag.
    tages: {index: [[iso,o,h,l,c,v], ...]}, vix: [[iso,...], ...]"""
    import bisect
    t_idx = {}
    for sym, k in tages.items():
        d = [x[0][:10] for x in k]
        c = [float(x[4]) for x in k]
        sma = [None] * len(c)
        s = 0.0
        for i, v in enumerate(c):
            s += v
            if i >= 200:
                s -= c[i - 200]
            if i >= 199:
                sma[i] = s / 200
        t_idx[sym] = (d, c, sma)
    vd = [x[0][:10] for x in vix or []]
    vc = [float(x[4]) for x in vix or []]
    for f in faelle:
        tag = str(f["kerze"])[:10]
        d, c, sma = t_idx.get(f["index"], ([], [], []))
        if f["ebene"] == "1d":
            j = bisect.bisect_right(d, tag) - 1
        else:
            j = bisect.bisect_left(d, tag) - 1
        if 0 <= j < len(d) and sma[j]:
            f["trend"] = "über SMA 200" if c[j] > sma[j] else "unter SMA 200"
        jv = bisect.bisect_left(vd, tag) - 1
        if 0 <= jv < len(vd):
            f["vix"] = round(vc[jv], 2)
    return faelle


def main(argv=None):
    """python ti_asio_analyse.py regime: Rekonstruktion um Trend/VIX ergaenzen (Yahoo-Tageskerzen)."""
    import gzip
    import json

    import requests

    import ti_daten as TD
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    d = ASIO.rekonstruktion_laden()
    tages = {s: TD.kerzen_abrufen(s, requests.get, jetzt).get("kerzen") for s in ("^NDX", "^GDAXI")}
    vix = TD.kerzen_abrufen("^VIX", requests.get, jetzt).get("kerzen")
    regime_ergaenzen(d["faelle"], tages, vix)
    d["regime"] = "Trend (SMA 200) vom Vortag bzw. Signaltag (Tagesebene), VIX vom Vortag"
    with gzip.open(ASIO.REKON_PFAD, "wt", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print(sum(1 for f in d["faelle"] if f.get("trend")), "mit Trend,", sum(1 for f in d["faelle"] if f.get("vix")),
          "mit VIX von", len(d["faelle"]))


if __name__ == "__main__":
    main()
