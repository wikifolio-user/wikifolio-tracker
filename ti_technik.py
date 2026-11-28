"""Trading Intelligence - Technical Analyst (ohne Streamlit): Indikatoren, Marktstruktur und Setup-Erkennung.

Grundsatz gegen Look-Ahead und Repainting: Jeder Wert am Tag i verwendet nur Kerzen bis einschliesslich i (nur
abgeschlossene Tageskerzen, siehe ti_daten). Wendepunkte (Swing-Hochs/-Tiefs) gelten erst als bekannt, wenn
SWING_K Kerzen danach vorliegen - ein Signal am Tag i nutzt nur Wendepunkte, die bis i bestaetigt waren.

Jedes Setup liefert je Tag einen Zustand: 0 = nichts, 1 = frueh (spekulativ, Bestaetigung steht aus),
2 = bestaetigt (zusaetzliche Bestaetigung durch Kurs/Volumen). Die Regeln stehen in SETUPS mit Beschreibung; die
Parameter in P sind vor jeder Auswertung festgelegt (nicht an Ergebnisse angepasst).
"""
import bisect

import numpy as np

P = {
    "swing_k": 3,              # Wendepunkt bestaetigt nach 3 Kerzen
    "atr": 14, "rsi": 14,
    "z_fenster": 500,          # ~2 Jahre: Verteilung der 20-Tage-Rendite bzw. des Abstands zum SMA 200
    "z_extrem": 2.5,           # statistisch aussergewoehnliche Abweichung (Standardabweichungen)
    "vol_hoch": 2.0,           # Volumen >= 2x Durchschnitt der letzten 50 Tage
    "range_lang": 120,         # langfristige Konsolidierung
    "bb_pz": 0.2,              # Bandbreite im untersten 20-%-Bereich des letzten Jahres
    "fehlausbruch_tage": 3,    # Rueckeroberung innerhalb von 3 Tagen
    "support_tage": 60,        # Unterstuetzung/Widerstand = Tief/Hoch der letzten 60 Tage (ohne die letzten 3)
}

LONG = ["L_kapitulation", "L_divergenz", "L_spring", "L_rueckeroberung", "L_struktur", "L_kaufdruck", "L_ausbruch",
        "L_bollinger", "L_bollinger_w", "L_umkehrkerze", "L_doppel", "L_macd", "L_insel", "L_vix",
        "L_rsi", "L_macd_kreuz", "L_ema", "L_golden",
        "L_ruecksetzer", "L_mittelwert"]
SHORT = ["S_bollinger", "S_bollinger_m", "S_ausbruch", "S_umkehrkerze", "S_doppel", "S_macd", "S_klimax", "S_insel",
         "S_vix", "S_rsi", "S_macd_kreuz", "S_ema", "S_death",
         "S_uebertreibung", "S_divergenz", "S_volumenschwaeche", "S_upthrust", "S_ablehnung", "S_bruch",
         "S_struktur", "S_erholung", "S_mittelwert"]
TEXT = {
    "L_kapitulation": "Kapitulation: 20-Tage-Verlust statistisch extrem, Volumenspitze, Schluss in der oberen "
                      "Tageshälfte (Verkaufsdruck lässt nach); bestätigt, wenn der nächste Schluss über dem Hoch liegt",
    "L_divergenz": "Bullische Divergenz: tieferes Swing-Tief im Kurs, höheres Tief im RSI; bestätigt bei Schluss über "
                   "dem letzten Swing-Hoch",
    "L_spring": "Wyckoff Spring: nach Seitwärtsphase kurzer Bruch unter die Range-Unterstützung und Schluss zurück in "
                "der Range; bestätigt mit erhöhtem Volumen oder Folgetag über dem Spring-Hoch",
    "L_rueckeroberung": "Fehlausbruch nach unten: Schluss unter der 60-Tage-Unterstützung und Rückeroberung "
                        "innerhalb von 3 Tagen; bestätigt bei Schluss über dem Hoch des Bruchtags",
    "L_struktur": "Bullischer Strukturwechsel: nach tieferen Hochs Schluss über dem letzten bestätigten Swing-Hoch; "
                  "bestätigt, wenn zusätzlich ein höheres Tief vorliegt",
    "L_kaufdruck": "Ungewöhnlicher Kaufdruck: Volumen ≥ 2× Durchschnitt, Anstieg ≥ 1,5 ATR, Schluss nahe Tageshoch",
    "L_ausbruch": "Ausbruch aus langer Konsolidierung: enge Bandbreite (unterstes Fünftel des Jahres), Schluss über "
                  "dem 120-Tage-Hoch; bestätigt mit Volumen ≥ 1,5× Durchschnitt",
    "L_ruecksetzer": "Rücksetzer im Aufwärtstrend: Kurs und SMA 50 über steigendem SMA 200, Rücksetzer an den SMA 50 "
                     "bzw. RSI < 40; bestätigt bei Schluss über dem Vortageshoch",
    "L_mittelwert": "Statistisch extreme Abweichung unter den langfristigen Mittelwert (Abstand zum SMA 200 ≤ −2,5 "
                    "Standardabweichungen der letzten 2 Jahre); bestätigt bei Schluss über dem Vortageshoch",
    "S_uebertreibung": "Extreme Übertreibung nach oben: 20-Tage-Gewinn statistisch extrem; bestätigt bei Schluss "
                       "unter dem Vortagestief",
    "S_divergenz": "Bärische Divergenz: höheres Swing-Hoch im Kurs, tieferes Hoch im RSI; bestätigt bei Schluss "
                   "unter dem letzten Swing-Tief",
    "S_volumenschwaeche": "Nachlassendes Kaufvolumen: neues 20-Tage-Hoch bei Volumen (20 T.) unter dem Schnitt "
                          "(60 T.) und fallendem OBV; bestätigt bei Schluss unter dem Vortagestief",
    "S_upthrust": "Upthrust / Fehlausbruch nach oben: Hoch über dem 60-Tage-Widerstand, Schluss wieder darunter; "
                  "bestätigt bei Schluss unter dem Tief des Ausbruchstags",
    "S_ablehnung": "Ablehnung am Widerstand: Hoch am 60-Tage-Widerstand (± 0,5 ATR), langer oberer Docht, Schluss im "
                   "unteren Drittel",
    "S_bruch": "Bruch der Unterstützung: Schluss unter dem 60-Tage-Tief; bestätigt mit Volumen ≥ 1,5× Durchschnitt",
    "S_struktur": "Bärischer Strukturwechsel: nach höheren Tiefs Schluss unter dem letzten bestätigten Swing-Tief; "
                  "bestätigt, wenn zusätzlich ein tieferes Hoch vorliegt",
    "S_erholung": "Erholungsrally im Abwärtstrend: Kurs und SMA 50 unter fallendem SMA 200, Erholung an den SMA 50 "
                  "bzw. RSI > 60; bestätigt bei Schluss unter dem Vortagestief",
    "S_mittelwert": "Statistisch extreme Überdehnung über den langfristigen Mittelwert (Abstand zum SMA 200 ≥ +2,5 "
                    "Standardabweichungen der letzten 2 Jahre); bestätigt bei Schluss unter dem Vortagestief",
}
TEXT.update({
    "L_bollinger": "Bollinger-Rückkehr: Schluss unter dem unteren Band (20 T., 2σ), danach Schluss zurück im Band; "
                   "bestätigt bei Schluss über der Mittellinie innerhalb von 5 Tagen",
    "S_bollinger": "Bollinger-Rückkehr: Schluss über dem oberen Band, danach Schluss zurück im Band; bestätigt bei "
                   "Schluss unter der Mittellinie innerhalb von 5 Tagen",
    "L_bollinger_w": "Bollinger W-Boden: erstes Tief unter dem unteren Band, zweites Tief tiefer oder gleich, aber "
                     "innerhalb des Bands; bestätigt bei Schluss über dem Zwischenhoch",
    "S_bollinger_m": "Bollinger M-Top: erstes Hoch über dem oberen Band, zweites Hoch höher oder gleich, aber innerhalb "
                     "des Bands; bestätigt bei Schluss unter dem Zwischentief",
    "S_ausbruch": "Ausbruch nach unten aus langer Konsolidierung: enge Bandbreite, Schluss unter dem 120-Tage-Tief; "
                  "bestätigt mit Volumen ≥ 1,5× Durchschnitt",
    "L_umkehrkerze": "Umkehrkerze am Tief: Hammer oder bullisches Engulfing am 20-Tage-Tief; bestätigt als Key "
                     "Reversal Day (neues 20-Tage-Tief, Schluss über dem Vortageshoch) oder Folgetag über dem Hoch",
    "S_umkehrkerze": "Umkehrkerze am Hoch: Shooting Star oder bärisches Engulfing am 20-Tage-Hoch; bestätigt als Key "
                     "Reversal Day nach unten oder Folgetag unter dem Tief",
    "L_doppel": "Doppelboden: zwei bestätigte Tiefs im Abstand von mind. 10 Tagen und höchstens 1 ATR "
                "Höhenunterschied; bestätigt beim Schluss über dem Zwischenhoch",
    "S_doppel": "Doppeltop: zwei bestätigte Hochs im Abstand von mind. 10 Tagen und höchstens 1 ATR "
                "Höhenunterschied; bestätigt beim Schluss unter dem Zwischentief",
    "L_macd": "MACD-Drehung aus überverkaufter Lage: MACD (12/26) kreuzt seine Signallinie (9) nach oben bei "
              "MACD ≤ −1 ATR; bestätigt, wenn der Schluss zusätzlich über der 20-Tage-Linie liegt",
    "S_macd": "MACD-Drehung aus überkaufter Lage: Kreuz nach unten bei MACD ≥ +1 ATR; bestätigt, wenn der Schluss "
              "zusätzlich unter der 20-Tage-Linie liegt",
    "S_klimax": "Kaufklimax: nach starkem Anstieg Volumen ≥ 3× Durchschnitt, Tagesspanne ≥ 2 ATR, Schluss in der "
                "unteren Tageshälfte; bestätigt bei Folgetag unter dem Tief",
    "L_insel": "Insel-Umkehr nach oben: Kurslücke nach unten, innerhalb von 1–5 Tagen Kurslücke nach oben über die "
               "Insel",
    "S_insel": "Insel-Umkehr nach unten: Kurslücke nach oben, innerhalb von 1–5 Tagen Kurslücke nach unten unter "
               "die Insel",
    "L_vix": "Angst-Wende (nur Indizes): VIX schloss über seinem oberen Bollinger-Band und schließt wieder darunter; "
             "bestätigt, wenn der Index über dem Vortageshoch schließt",
    "S_vix": "Sorglosigkeits-Ende (nur Indizes): VIX war in den letzten 10 Tagen im untersten Zehntel des Jahres und "
             "schließt über seinem oberen Bollinger-Band; bestätigt, wenn der Index unter dem Vortagestief schließt",
})

FAMILIE = {  # unabhaengige Bestaetigungen zaehlen nur je Familie einmal
    "L_kapitulation": "extrem", "L_mittelwert": "extrem", "L_divergenz": "momentum", "L_spring": "fehlausbruch",
    "L_rueckeroberung": "fehlausbruch", "L_struktur": "struktur", "L_kaufdruck": "volumen", "L_ausbruch": "ausbruch",
    "L_ruecksetzer": "trend",
    "S_uebertreibung": "extrem", "S_mittelwert": "extrem", "S_divergenz": "momentum", "S_volumenschwaeche": "volumen",
    "S_upthrust": "fehlausbruch", "S_ablehnung": "widerstand", "S_bruch": "struktur", "S_struktur": "struktur",
    "S_erholung": "trend",
    "L_bollinger": "bollinger", "L_bollinger_w": "bollinger", "S_bollinger": "bollinger", "S_bollinger_m": "bollinger",
    "S_ausbruch": "ausbruch", "L_umkehrkerze": "kerze", "S_umkehrkerze": "kerze", "L_doppel": "muster",
    "S_doppel": "muster", "L_macd": "momentum", "S_macd": "momentum", "S_klimax": "volumen", "L_insel": "luecke",
    "S_insel": "luecke", "L_vix": "sentiment", "S_vix": "sentiment",
}
TEXT.update({
    "L_rsi": "RSI-Wende: RSI (14) steigt von unter 30 wieder über 30; bestätigt, wenn der Schluss über der EMA 20 liegt",
    "S_rsi": "RSI-Wende: RSI (14) fällt von über 70 wieder unter 70; bestätigt, wenn der Schluss unter der EMA 20 liegt",
    "L_macd_kreuz": "MACD-Kreuz nach oben (12/26/9, jede Lage); bestätigt, wenn der Schluss über der EMA 50 liegt",
    "S_macd_kreuz": "MACD-Kreuz nach unten; bestätigt, wenn der Schluss unter der EMA 50 liegt",
    "L_ema": "Schluss kreuzt die EMA 20 nach oben; bestätigt, wenn die EMA 20 über der EMA 50 liegt",
    "S_ema": "Schluss kreuzt die EMA 20 nach unten; bestätigt, wenn die EMA 20 unter der EMA 50 liegt",
    "L_golden": "Golden Cross: EMA 50 kreuzt die EMA 200 nach oben",
    "S_death": "Death Cross: EMA 50 kreuzt die EMA 200 nach unten",
})
FAMILIE.update({"L_rsi": "momentum", "S_rsi": "momentum", "L_macd_kreuz": "momentum", "S_macd_kreuz": "momentum",
                "L_ema": "trend", "S_ema": "trend", "L_golden": "trend", "S_death": "trend"})
NAMEN = {"L_kapitulation": "Kapitulation", "L_divergenz": "Bullische Divergenz", "L_spring": "Wyckoff Spring",
         "L_rueckeroberung": "Fehlausbruch nach unten", "L_struktur": "Strukturwechsel nach oben",
         "L_kaufdruck": "Kaufdruck", "L_ausbruch": "Ausbruch aus Konsolidierung", "L_ruecksetzer": "Rücksetzer im Trend",
         "L_mittelwert": "Extrem unter Mittelwert", "L_bollinger": "Bollinger-Rückkehr unten",
         "L_bollinger_w": "Bollinger W-Boden", "L_umkehrkerze": "Umkehrkerze am Tief", "L_doppel": "Doppelboden",
         "L_macd": "MACD-Drehung aufwärts", "L_insel": "Insel-Umkehr aufwärts", "L_vix": "Angst-Wende (VIX)",
         "S_uebertreibung": "Übertreibung nach oben", "S_divergenz": "Bärische Divergenz",
         "S_volumenschwaeche": "Volumenschwäche", "S_upthrust": "Upthrust", "S_ablehnung": "Ablehnung am Widerstand",
         "S_bruch": "Bruch der Unterstützung", "S_struktur": "Strukturwechsel nach unten",
         "S_erholung": "Erholung im Abwärtstrend", "S_mittelwert": "Extrem über Mittelwert",
         "S_bollinger": "Bollinger-Rückkehr oben", "S_bollinger_m": "Bollinger M-Top", "S_ausbruch": "Ausbruch nach unten",
         "S_umkehrkerze": "Umkehrkerze am Hoch", "S_doppel": "Doppeltop", "S_macd": "MACD-Drehung abwärts",
         "S_klimax": "Kaufklimax", "S_insel": "Insel-Umkehr abwärts", "S_vix": "Sorglosigkeits-Ende (VIX)",
          "L_rsi": "RSI-Wende aufwärts", "S_rsi": "RSI-Wende abwärts", "L_macd_kreuz": "MACD-Kreuz aufwärts",
          "S_macd_kreuz": "MACD-Kreuz abwärts", "L_ema": "Schluss über EMA 20", "S_ema": "Schluss unter EMA 20",
          "L_golden": "Golden Cross (EMA 50/200)", "S_death": "Death Cross (EMA 50/200)"}
INDIKATOR = ["L_rsi", "S_rsi", "L_macd_kreuz", "S_macd_kreuz", "L_ema", "S_ema", "L_golden", "S_death"]
# Gruppen fuer die Anzeige je Index ("Ideen")
NEU_UMKEHR = ["L_bollinger", "S_bollinger", "L_bollinger_w", "S_bollinger_m", "S_ausbruch", "L_umkehrkerze",
              "S_umkehrkerze", "L_doppel", "S_doppel", "L_macd", "S_macd", "S_klimax", "L_insel", "S_insel", "L_vix",
              "S_vix"]


# ---------------------------------------------------------------------------------------------------- Indikatoren
def sma(x, n):
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.insert(x, 0, 0.0))
        aus[n - 1:] = (c[n:] - c[:-n]) / n
    return aus


def ema(x, n):
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    if len(x) < n:
        return aus
    a = 2 / (n + 1)
    aus[n - 1] = x[:n].mean()
    for i in range(n, len(x)):
        aus[i] = a * x[i] + (1 - a) * aus[i - 1]
    return aus


def rsi(c, n=14):
    c = np.asarray(c, float)
    aus = np.full(len(c), np.nan)
    if len(c) <= n:
        return aus
    d = np.diff(c)
    auf, ab = np.clip(d, 0, None), np.clip(-d, 0, None)
    ma, mb = auf[:n].mean(), ab[:n].mean()
    for i in range(n, len(c)):
        if i > n:
            ma = (ma * (n - 1) + auf[i - 1]) / n
            mb = (mb * (n - 1) + ab[i - 1]) / n
        aus[i] = 100.0 if mb == 0 else 100 - 100 / (1 + ma / mb)
    return aus


def atr(h, lo, c, n=14):
    h, lo, c = (np.asarray(v, float) for v in (h, lo, c))
    tr = np.maximum(h - lo, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(lo - np.roll(c, 1))))
    tr[0] = h[0] - lo[0]
    aus = np.full(len(c), np.nan)
    if len(c) < n:
        return aus
    aus[n - 1] = tr[:n].mean()
    for i in range(n, len(c)):
        aus[i] = (aus[i - 1] * (n - 1) + tr[i]) / n
    return aus


def obv(c, v):
    c, v = np.asarray(c, float), np.asarray(v, float)
    s = np.sign(np.diff(c, prepend=c[0]))
    return np.cumsum(s * v)


def roll_max(x, n):
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        aus[i] = x[i - n + 1:i + 1].max()
    return aus


def roll_min(x, n):
    return -roll_max(-np.asarray(x, float), n)


def roll_mean(x, n):
    """Gleitender Mittelwert, der fehlende Werte (NaN) auslaesst (mind. n/2 Werte)."""
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        w = x[i - n + 1:i + 1]
        w = w[~np.isnan(w)]
        if len(w) >= n // 2:
            aus[i] = w.mean()
    return aus


def roll_std(x, n):
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        w = x[i - n + 1:i + 1]
        w = w[~np.isnan(w)]
        if len(w) >= n // 2:
            aus[i] = w.std()
    return aus


def pz_rang(x, n):
    """Perzentil des heutigen Werts in den n Werten davor (nur Vergangenheit) -> 0..1."""
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    for i in range(n, len(x)):
        w = x[i - n:i]
        w = w[~np.isnan(w)]
        if len(w) >= n // 2 and not np.isnan(x[i]):
            aus[i] = (w <= x[i]).mean()
    return aus


def swings(h, lo, k=None):
    """Bestaetigte Wendepunkte. -> (hochs, tiefs): Listen (index_wendepunkt, index_bestaetigt, wert)."""
    k = k or P["swing_k"]
    hochs, tiefs = [], []
    for j in range(k, len(h) - k):
        if h[j] == max(h[j - k:j + k + 1]) and h[j] > max(h[j - k:j]):
            hochs.append((j, j + k, h[j]))
        if lo[j] == min(lo[j - k:j + k + 1]) and lo[j] < min(lo[j - k:j]):
            tiefs.append((j, j + k, lo[j]))
    return hochs, tiefs


def bekannt(punkte, i):
    """Wendepunkte, die am Tag i bereits bestaetigt waren (punkte nach Bestaetigungstag sortiert)."""
    return punkte[:bisect.bisect_right([p[1] for p in punkte], i)] if len(punkte) < 64 else \
        punkte[:_bis(punkte, i)]


def _bis(punkte, i):
    lo_, hi_ = 0, len(punkte)
    while lo_ < hi_:
        m = (lo_ + hi_) // 2
        if punkte[m][1] <= i:
            lo_ = m + 1
        else:
            hi_ = m
    return lo_


def indikatoren(k):
    """Kerzen [[iso,o,h,l,c,v]] -> dict mit numpy-Arrays."""
    o, h, lo, c, v = (np.array([x[j] for x in k], float) for j in range(1, 6))
    ind = {"o": o, "h": h, "l": lo, "c": c, "v": v, "n": len(c), "datum": [x[0] for x in k]}
    ind["sma20"], ind["sma50"], ind["sma200"] = sma(c, 20), sma(c, 50), sma(c, 200)
    ind["ema10"] = ema(c, 10)
    ind["ema20"], ind["ema50"], ind["ema200"] = ema(c, 20), ema(c, 50), ema(c, 200)
    ind["rsi"] = rsi(c, P["rsi"])
    ind["atr"] = atr(h, lo, c, P["atr"])
    ind["vol50"] = sma(v, 50)
    ind["vol20"], ind["vol60"] = sma(v, 20), sma(v, 60)
    ind["obv"] = obv(c, v)
    ind["hat_volumen"] = (v[-250:] > 0).mean() > 0.9 if len(v) else False
    r20 = np.full(len(c), np.nan)
    r20[20:] = c[20:] / c[:-20] - 1
    ind["r20"] = r20
    sd = roll_std(r20, P["z_fenster"])
    ind["z_r20"] = r20 / sd
    abst = np.log(c / ind["sma200"])
    ind["abst200"] = abst
    ind["z_abst200"] = (abst - roll_mean(abst, P["z_fenster"])) / roll_std(abst, P["z_fenster"])
    std20 = roll_std(c, 20)
    ind["bb_oben"], ind["bb_unten"] = ind["sma20"] + 2 * std20, ind["sma20"] - 2 * std20
    bw = 4 * std20 / ind["sma20"]
    ind["macd"] = ema(c, 12) - ema(c, 26)
    sig = np.full(len(c), np.nan)
    ok = ~np.isnan(ind["macd"])
    if ok.sum() >= 9:
        sig[ok] = ema(ind["macd"][ok], 9)
    ind["macd_signal"] = sig
    ind["tief20"], ind["hoch20_h"] = roll_min(lo, 20), roll_max(h, 20)
    ind["bb_pz"] = pz_rang(bw, 250)
    ind["hoch120"], ind["tief120"] = roll_max(h, P["range_lang"]), roll_min(lo, P["range_lang"])
    n_s, lag = P["support_tage"], 3
    sup, wid = np.full(len(c), np.nan), np.full(len(c), np.nan)
    for i in range(n_s + lag, len(c)):
        sup[i] = lo[i - n_s - lag + 1:i - lag + 1].min()
        wid[i] = h[i - n_s - lag + 1:i - lag + 1].max()
    ind["support"], ind["widerstand"] = sup, wid
    ind["hoch20"] = roll_max(h, 20)
    ind["swings"] = swings(h, lo)
    return ind


# ---------------------------------------------------------------------------------------------------- Setups
def _letzte(punkte, i, n=2):
    b = bekannt(punkte, i)
    return b[-n:] if len(b) >= n else None


def setups(ind):
    """-> {setup_id: np.array (0/1/2) je Tag}. Nur Daten bis zum jeweiligen Tag."""
    o, h, lo, c, v, a = ind["o"], ind["h"], ind["l"], ind["c"], ind["v"], ind["atr"]
    n = ind["n"]
    mit_vol = ind["hat_volumen"]
    with np.errstate(divide="ignore", invalid="ignore"):
        vrel = np.where(ind["vol50"] > 0, v / ind["vol50"], np.nan) if mit_vol else np.full(n, np.nan)
    hochs, tiefs = ind["swings"]
    r = ind["rsi"]
    s = {x: np.zeros(n, int) for x in LONG + SHORT}
    ft = P["fehlausbruch_tage"]
    z = P["z_extrem"]

    def pos_j(j):
        rr = h[j] - lo[j]
        return (c[j] - lo[j]) / rr if rr > 0 else 0.5

    for i in range(1, n):
        if np.isnan(a[i]) or np.isnan(ind["sma200"][i]):
            continue
        rng = h[i] - lo[i]
        pos = (c[i] - lo[i]) / rng if rng > 0 else 0.5
        # --- Long
        # Kapitulation: frueh am Tag der Kapitulation, bestaetigt am Folgetag
        kap = lambda j: (not np.isnan(ind["z_r20"][j]) and ind["z_r20"][j] <= -z and pos_j(j) >= 0.5   # noqa: E731
                         and (not mit_vol or (vrel[j] >= P["vol_hoch"])))
        if kap(i):
            s["L_kapitulation"][i] = 1
        if i >= 1 and kap(i - 1) and c[i] > h[i - 1]:
            s["L_kapitulation"][i] = 2
        # Divergenzen (bestaetigte Wendepunkte)
        t2 = _letzte(tiefs, i)
        if t2 and t2[1][1] >= i - 5 and t2[1][2] < t2[0][2] and r[t2[1][0]] > r[t2[0][0]] + 2:
            s["L_divergenz"][i] = 1
            hb = bekannt(hochs, i)
            if hb and c[i] > hb[-1][2] and hb[-1][0] > t2[0][0]:
                s["L_divergenz"][i] = 2
        h2 = _letzte(hochs, i)
        if h2 and h2[1][1] >= i - 5 and h2[1][2] > h2[0][2] and r[h2[1][0]] < r[h2[0][0]] - 2:
            s["S_divergenz"][i] = 1
            tb = bekannt(tiefs, i)
            if tb and c[i] < tb[-1][2] and tb[-1][0] > h2[0][0]:
                s["S_divergenz"][i] = 2
        sup, wid = ind["support"][i], ind["widerstand"][i]
        if not np.isnan(sup):
            breite = (wid - sup) / a[i]
            # Spring: Seitwaertsphase (Range <= 12 ATR), Tief unter Support (< 1 ATR), Schluss zurueck darueber
            if breite <= 12 and lo[i] < sup and lo[i] > sup - a[i] and c[i] > sup:
                s["L_spring"][i] = 2 if (mit_vol and vrel[i] >= 1.5) else 1
            if i >= 1 and s["L_spring"][i - 1] >= 1 and c[i] > h[i - 1]:
                s["L_spring"][i] = 2
            # Rueckeroberung: Schluss unter Support in den letzten 3 Tagen, heute wieder darueber
            unter = [j for j in range(max(0, i - ft), i) if c[j] < ind["support"][j]]
            if unter and c[i] > ind["support"][unter[0]]:
                s["L_rueckeroberung"][i] = 2 if c[i] > h[unter[0]] else 1
            # Upthrust: Hoch ueber Widerstand, Schluss darunter
            if h[i] > wid and c[i] < wid and h[i] < wid + a[i]:
                s["S_upthrust"][i] = 1
            if i >= 1 and s["S_upthrust"][i - 1] >= 1 and c[i] < lo[i - 1]:
                s["S_upthrust"][i] = 2
            # Ablehnung am Widerstand
            body = abs(c[i] - o[i])
            if abs(h[i] - wid) <= 0.5 * a[i] and pos <= 1 / 3 and (h[i] - max(o[i], c[i])) >= 2 * max(body, 1e-9):
                s["S_ablehnung"][i] = 2 if c[i] < o[i] else 1
            # Bruch der Unterstuetzung
            if c[i] < sup and c[i - 1] >= ind["support"][i - 1]:
                s["S_bruch"][i] = 2 if (mit_vol and vrel[i] >= 1.5) else 1
        # Strukturwechsel
        hb, tb = bekannt(hochs, i), bekannt(tiefs, i)
        if len(hb) >= 2 and hb[-1][2] < hb[-2][2] and c[i] > hb[-1][2] and c[i - 1] <= hb[-1][2]:
            s["L_struktur"][i] = 2 if (len(tb) >= 2 and tb[-1][2] > tb[-2][2]) else 1
        if len(tb) >= 2 and tb[-1][2] > tb[-2][2] and c[i] < tb[-1][2] and c[i - 1] >= tb[-1][2]:
            s["S_struktur"][i] = 2 if (len(hb) >= 2 and hb[-1][2] < hb[-2][2]) else 1
        # Kaufdruck
        if mit_vol and vrel[i] >= P["vol_hoch"] and c[i] - c[i - 1] >= 1.5 * a[i] and pos >= 0.75:
            s["L_kaufdruck"][i] = 2
        # Ausbruch aus Konsolidierung
        if (i >= 1 and not np.isnan(ind["bb_pz"][i - 1]) and ind["bb_pz"][i - 1] <= P["bb_pz"]
                and not np.isnan(ind["hoch120"][i - 1]) and c[i] > ind["hoch120"][i - 1]):
            s["L_ausbruch"][i] = 2 if (mit_vol and vrel[i] >= 1.5) else 1
        # Trend-Ruecksetzer
        s50, s200 = ind["sma50"], ind["sma200"]
        if i >= 20 and not np.isnan(s200[i - 20]):
            auf = c[i] > s200[i] and s50[i] > s200[i] and s200[i] > s200[i - 20]
            abw = c[i] < s200[i] and s50[i] < s200[i] and s200[i] < s200[i - 20]
            if auf and (lo[i] <= s50[i] or r[i] < 40):
                s["L_ruecksetzer"][i] = 1
            if auf and (lo[i - 1] <= s50[i - 1] or r[i - 1] < 40) and c[i] > h[i - 1]:
                s["L_ruecksetzer"][i] = 2
            if abw and (h[i] >= s50[i] or r[i] > 60):
                s["S_erholung"][i] = 1
            if abw and (h[i - 1] >= s50[i - 1] or r[i - 1] > 60) and c[i] < lo[i - 1]:
                s["S_erholung"][i] = 2
        # Mittelwert-Abweichung
        za = ind["z_abst200"]
        if not np.isnan(za[i]):
            if za[i] <= -z:
                s["L_mittelwert"][i] = 2 if c[i] > h[i - 1] else 1
            if za[i] >= z:
                s["S_mittelwert"][i] = 2 if c[i] < lo[i - 1] else 1
        # Uebertreibung nach oben
        if not np.isnan(ind["z_r20"][i]) and ind["z_r20"][i] >= z:
            s["S_uebertreibung"][i] = 2 if c[i] < lo[i - 1] else 1
        # Volumenschwaeche trotz Anstieg
        if (mit_vol and i >= 10 and h[i] >= ind["hoch20"][i - 1] and ind["vol20"][i] < 0.85 * ind["vol60"][i]
                and ind["obv"][i] < ind["obv"][i - 10]):
            s["S_volumenschwaeche"][i] = 1
        if i >= 1 and s["S_volumenschwaeche"][i - 1] >= 1 and c[i] < lo[i - 1]:
            s["S_volumenschwaeche"][i] = 2
    _umkehr(ind, s, vrel, mit_vol)
    _indikator_signale(ind, s)
    return s


def _kreuz_auf(x, y, i):
    return not (np.isnan(x[i - 1]) or np.isnan(y[i - 1]) or np.isnan(x[i]) or np.isnan(y[i])) and \
        x[i - 1] <= y[i - 1] and x[i] > y[i]


def _indikator_signale(ind, s):
    """RSI-, MACD- und EMA-Signale (nur Daten bis Tag i)."""
    c, r = ind["c"], ind["rsi"]
    e20, e50, e200 = ind["ema20"], ind["ema50"], ind["ema200"]
    m, ms = ind["macd"], ind["macd_signal"]
    for i in range(1, ind["n"]):
        if not (np.isnan(r[i - 1]) or np.isnan(r[i])):
            if r[i - 1] < 30 <= r[i]:
                s["L_rsi"][i] = 2 if not np.isnan(e20[i]) and c[i] > e20[i] else 1
            if r[i - 1] > 70 >= r[i]:
                s["S_rsi"][i] = 2 if not np.isnan(e20[i]) and c[i] < e20[i] else 1
        if _kreuz_auf(m, ms, i):
            s["L_macd_kreuz"][i] = 2 if not np.isnan(e50[i]) and c[i] > e50[i] else 1
        if _kreuz_auf(ms, m, i):
            s["S_macd_kreuz"][i] = 2 if not np.isnan(e50[i]) and c[i] < e50[i] else 1
        if _kreuz_auf(c, e20, i):
            s["L_ema"][i] = 2 if not np.isnan(e50[i]) and e20[i] > e50[i] else 1
        if _kreuz_auf(e20, c, i):
            s["S_ema"][i] = 2 if not np.isnan(e50[i]) and e20[i] < e50[i] else 1
        if _kreuz_auf(e50, e200, i):
            s["L_golden"][i] = 2
        if _kreuz_auf(e200, e50, i):
            s["S_death"][i] = 2


def vix_ausrichten(ind, vix_kerzen):
    """VIX-Schlusskurse (letzter bekannter bis zum Tag) und ihr Bollinger-Band in ind eintragen (nur Indizes)."""
    if not vix_kerzen:
        return ind
    vd = [x[0] for x in vix_kerzen]
    vc = [x[4] for x in vix_kerzen]
    v, j = np.full(ind["n"], np.nan), -1
    for i, d in enumerate(ind["datum"]):
        while j + 1 < len(vd) and vd[j + 1] <= d:
            j += 1
        if j >= 0:
            v[i] = vc[j]
    ind["vix"] = v
    ind["vix_oben"] = sma(v, 20) + 2 * roll_std(v, 20)
    ind["vix_pz"] = pz_rang(v, 250)
    return ind


def _umkehr(ind, s, vrel, mit_vol):
    """Umkehrsignale (Bollinger, Kerzen, Doppelboden/-top, MACD, Klimax, Insel, VIX). Nur Daten bis Tag i."""
    o, h, lo, c, a = ind["o"], ind["h"], ind["l"], ind["c"], ind["atr"]
    n = ind["n"]
    bo, bu, m20 = ind["bb_oben"], ind["bb_unten"], ind["sma20"]
    macd, msig = ind["macd"], ind["macd_signal"]
    hochs, tiefs = ind["swings"]
    lw_rueck, sw_rueck = -99, -99
    for i in range(2, n):
        if np.isnan(a[i]) or np.isnan(bu[i]) or np.isnan(bu[i - 1]):
            continue
        # Bollinger-Rueckkehr
        if c[i - 1] < bu[i - 1] and c[i] > bu[i]:
            s["L_bollinger"][i], lw_rueck = 1, i
        elif i - lw_rueck <= 5 and c[i] > m20[i] and c[i - 1] <= m20[i - 1]:
            s["L_bollinger"][i], lw_rueck = 2, -99
        if c[i - 1] > bo[i - 1] and c[i] < bo[i]:
            s["S_bollinger"][i], sw_rueck = 1, i
        elif i - sw_rueck <= 5 and c[i] < m20[i] and c[i - 1] >= m20[i - 1]:
            s["S_bollinger"][i], sw_rueck = 2, -99
        # Bollinger W / M (bestaetigte Wendepunkte)
        t2 = _letzte(tiefs, i)
        if t2 and t2[1][1] >= i - 5 and t2[1][0] - t2[0][0] >= 5:
            (j1, _, l1), (j2, _, l2) = t2
            if not np.isnan(bu[j1]) and l1 < bu[j1] and l2 <= l1 * 1.01 and l2 >= bu[j2]:
                mitte = h[j1:j2 + 1].max()
                s["L_bollinger_w"][i] = 2 if c[i] > mitte else 1
        h2 = _letzte(hochs, i)
        if h2 and h2[1][1] >= i - 5 and h2[1][0] - h2[0][0] >= 5:
            (j1, _, x1), (j2, _, x2) = h2
            if not np.isnan(bo[j1]) and x1 > bo[j1] and x2 >= x1 * 0.99 and x2 <= bo[j2]:
                mitte = lo[j1:j2 + 1].min()
                s["S_bollinger_m"][i] = 2 if c[i] < mitte else 1
        # Ausbruch nach unten aus Konsolidierung
        if (not np.isnan(ind["bb_pz"][i - 1]) and ind["bb_pz"][i - 1] <= P["bb_pz"]
                and not np.isnan(ind["tief120"][i - 1]) and c[i] < ind["tief120"][i - 1]):
            s["S_ausbruch"][i] = 2 if (mit_vol and vrel[i] >= 1.5) else 1
        # Umkehrkerzen am 20-Tage-Tief/-Hoch
        body = abs(c[i] - o[i])
        rng = h[i] - lo[i]
        unten_d, oben_d = min(o[i], c[i]) - lo[i], h[i] - max(o[i], c[i])
        am_tief = not np.isnan(ind["tief20"][i]) and lo[i] <= ind["tief20"][i]
        am_hoch = not np.isnan(ind["hoch20_h"][i]) and h[i] >= ind["hoch20_h"][i]
        hammer = rng > 0 and unten_d >= 2 * max(body, 1e-9) and oben_d <= max(body, 0.1 * rng) and \
            (c[i] - lo[i]) / rng >= 2 / 3
        stern = rng > 0 and oben_d >= 2 * max(body, 1e-9) and unten_d <= max(body, 0.1 * rng) and \
            (h[i] - c[i]) / rng >= 2 / 3
        engulf_auf = c[i - 1] < o[i - 1] and c[i] > o[i] and o[i] <= c[i - 1] and c[i] >= o[i - 1]
        engulf_ab = c[i - 1] > o[i - 1] and c[i] < o[i] and o[i] >= c[i - 1] and c[i] <= o[i - 1]
        if am_tief and (hammer or engulf_auf):
            s["L_umkehrkerze"][i] = 1
        if am_tief and c[i] > h[i - 1]:                                   # Key Reversal Day
            s["L_umkehrkerze"][i] = 2
        elif s["L_umkehrkerze"][i - 1] == 1 and c[i] > h[i - 1]:
            s["L_umkehrkerze"][i] = 2
        if am_hoch and (stern or engulf_ab):
            s["S_umkehrkerze"][i] = 1
        if am_hoch and c[i] < lo[i - 1]:
            s["S_umkehrkerze"][i] = 2
        elif s["S_umkehrkerze"][i - 1] == 1 and c[i] < lo[i - 1]:
            s["S_umkehrkerze"][i] = 2
        # Doppelboden / Doppeltop
        if t2 and t2[1][0] - t2[0][0] >= 10 and abs(t2[1][2] - t2[0][2]) <= a[i]:
            mitte = h[t2[0][0]:t2[1][0] + 1].max()
            if t2[1][1] >= i - 5:
                s["L_doppel"][i] = 1
            if c[i] > mitte and c[i - 1] <= mitte and i - t2[1][0] <= 40:
                s["L_doppel"][i] = 2
        if h2 and h2[1][0] - h2[0][0] >= 10 and abs(h2[1][2] - h2[0][2]) <= a[i]:
            mitte = lo[h2[0][0]:h2[1][0] + 1].min()
            if h2[1][1] >= i - 5:
                s["S_doppel"][i] = 1
            if c[i] < mitte and c[i - 1] >= mitte and i - h2[1][0] <= 40:
                s["S_doppel"][i] = 2
        # MACD-Drehung aus Extremlage
        if not (np.isnan(msig[i]) or np.isnan(msig[i - 1])):
            if macd[i - 1] <= msig[i - 1] and macd[i] > msig[i] and macd[i] <= -a[i]:
                s["L_macd"][i] = 2 if c[i] > m20[i] else 1
            if macd[i - 1] >= msig[i - 1] and macd[i] < msig[i] and macd[i] >= a[i]:
                s["S_macd"][i] = 2 if c[i] < m20[i] else 1
        # Kaufklimax
        if (mit_vol and vrel[i] >= 3 and rng >= 2 * a[i] and (c[i] - lo[i]) / max(rng, 1e-9) <= 0.5
                and not np.isnan(ind["z_r20"][i]) and ind["z_r20"][i] >= 1.5):
            s["S_klimax"][i] = 1
        if s["S_klimax"][i - 1] >= 1 and c[i] < lo[i - 1]:
            s["S_klimax"][i] = 2
        # Insel-Umkehr: Luecke am Tag g, Gegenluecke heute (1-5 Tage spaeter)
        # (beide Luecken mindestens 0,5 ATR - kleine Eroeffnungsluecken sind bei Indizes alltaeglich)
        for g in range(max(1, i - 5), i):
            if (lo[g - 1] - h[g] >= 0.5 * a[g] and lo[i] - h[g:i].max() >= 0.5 * a[i]):
                s["L_insel"][i] = 2
            if (lo[g] - h[g - 1] >= 0.5 * a[g] and lo[g:i].min() - h[i] >= 0.5 * a[i]):
                s["S_insel"][i] = 2
        # VIX (nur wenn ausgerichtet - Indizes)
        if "vix" in ind and not np.isnan(ind["vix_oben"][i - 1]) and not np.isnan(ind["vix"][i]):
            v, vo = ind["vix"], ind["vix_oben"]
            if v[i - 1] > vo[i - 1] and v[i] < vo[i]:
                s["L_vix"][i] = 2 if c[i] > h[i - 1] else 1
            tief = ind["vix_pz"][max(0, i - 10):i]
            tief = tief[~np.isnan(tief)]
            if v[i] > vo[i] and v[i - 1] <= vo[i - 1] and len(tief) and tief.min() <= 0.1:
                s["S_vix"][i] = 2 if c[i] < lo[i - 1] else 1


def aktiv(s, i, richtung):
    """Setups am Tag i -> [(id, stufe)] fuer 'long'/'short'."""
    ids = LONG if richtung == "long" else SHORT
    return [(x, int(s[x][i])) for x in ids if s[x][i] > 0]


def bestaetigungen(liste):
    """Unabhaengige Bestaetigungen = Familien mit mindestens einem Setup (bestaetigte zaehlen voll)."""
    fam = {}
    for x, stufe in liste:
        fam[FAMILIE[x]] = max(fam.get(FAMILIE[x], 0), stufe)
    return sum(1 for v in fam.values() if v == 2), len(fam)


# ---------------------------------------------------------------------------------------------------- Marken
def _staffeln(werte, a, abstand=1.0):
    """Marken mit mindestens `abstand` ATR Abstand zueinander (die naechste zuerst)."""
    aus = []
    for x in werte:
        if not aus or abs(x - aus[-1]) >= abstand * a:
            aus.append(float(x))
    return aus


def marken(ind, i, richtung, ziele_hist=None):
    """Einstiegsspanne, Trigger, Stop, Ziele, CRV fuer Tag i (nur Daten bis i).
    ziele_hist: empirische guenstige Auslenkungen (Anteile, z. B. Quantile aus der Historie) fuer fehlende Ziele.
    -> dict oder None."""
    c, h, lo, a = ind["c"][i], ind["h"][i], ind["l"][i], ind["atr"][i]
    if np.isnan(a) or a <= 0:
        return None
    hochs, tiefs = ind["swings"]
    hb = [p[2] for p in bekannt(hochs, i)]
    tb = [p[2] for p in bekannt(tiefs, i)]
    # Kursziele nur aus Wendepunkten der letzten 2 Jahre (aeltere Marken sind kaum noch relevant)
    hb_jung = [p[2] for p in bekannt(hochs, i) if p[0] >= i - 500]
    tb_jung = [p[2] for p in bekannt(tiefs, i) if p[0] >= i - 500]
    if richtung == "long":
        trigger = h
        zone = (c - 0.5 * a, h)
        einstieg = trigger
        unter = [x for x in tb[-6:] if x < c]
        stop = min(max(unter) if unter else c - 2 * a, lo) - 0.25 * a
        stop = max(stop, einstieg - 4 * a)                  # sehr weite Stops begrenzen (sonst CRV verzerrt)
        kand = _staffeln(sorted(x for x in hb_jung + [ind["hoch120"][i]] if x > einstieg + 0.5 * a), a)
        risiko = einstieg - stop
    else:
        trigger = lo
        zone = (lo, c + 0.5 * a)
        einstieg = trigger
        ueber = [x for x in hb[-6:] if x > c]
        stop = max(min(ueber) if ueber else c + 2 * a, h) + 0.25 * a
        stop = min(stop, einstieg + 4 * a)
        kand = _staffeln(sorted((x for x in tb_jung + [ind["tief120"][i]] if x < einstieg - 0.5 * a), reverse=True), a)
        risiko = stop - einstieg
    if risiko <= 0:
        return None
    ziele, quelle = list(kand[:3]), ["Widerstand" if richtung == "long" else "Unterstützung"] * min(3, len(kand))
    for q in (ziele_hist or []):
        if len(ziele) >= 3:
            break
        z = einstieg * (1 + q) if richtung == "long" else einstieg * (1 - q)
        if (richtung == "long" and z > (ziele[-1] if ziele else einstieg)) or \
                (richtung == "short" and z < (ziele[-1] if ziele else einstieg)):
            ziele.append(z)
            quelle.append("historische Spanne")
    if not ziele:
        return None
    crv = [abs(z - einstieg) / risiko for z in ziele]
    return {"richtung": richtung, "zone": zone, "trigger": trigger, "einstieg": einstieg, "stop": stop,
            "ziele": ziele, "ziel_quelle": quelle, "crv": crv, "crv_haupt": crv[min(1, len(crv) - 1)],
            "risiko_pct": risiko / einstieg, "atr_pct": a / c}
