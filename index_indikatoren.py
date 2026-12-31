"""Index-Signale, Etappe 2 - Indikatoren und Chartmuster (ohne Streamlit).

Indikatoren (Standardeinstellungen der bekannten TradingView-Fassungen):
  MACD 12/26/9 · RSI 14 · WaveTrend 10/21 (LazyBear: Linie 1, Linie 2 = SMA 4, Zonen +-53/+-60)
  Squeeze Momentum 20 / BB 2,0 / KC 1,5 (LazyBear: Momentum = lineare Regression, Squeeze = BB innerhalb KC)
  DMI/ADX 14 (Wilder) · SMA 20 · Trendlinie (gleitender Durchschnitt, gruen bei steigender, rot bei fallender Linie)
Je Indikator eine Stimme (+1 / -1 / 0); Indikator-Wertung = Mittelwert (-1 .. +1).

Muster (Tageskerzen): Doppeltop, 3x Top, Doppelboden aus bestaetigten Wendepunkten. Ein Muster, dessen Marke
spaeter per Schlusskurs ueberwunden (Top) bzw. unterschritten (Boden) wurde, heisst "(Ex) ...".
Zusaetzliche Chart-Zeitrahmen: 2 Std, 3 Std (aus 1 Std), 4 Tage, 2 Wochen (aus Tageskerzen).
Keine Anlageberatung.
"""
import datetime

import numpy as np

import ti_technik as T

WT_ZONEN = (53, 60)
RSI_ZONEN = (30, 70)
ADX_TREND = 20
CHART_EXTRA = {"2h": "2 Std", "3h": "3 Std", "4d": "4 Tage", "2wk": "2 Wochen"}
INDIKATOREN = {"macd": "MACD", "rsi": "RSI", "wt": "WaveTrend", "sqz": "Squeeze", "dmi": "DMI"}


def _arr(kerzen):
    a = np.array([k[1:5] for k in kerzen], float).reshape(-1, 4)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


def _rma(x, n):
    """Wilders gleitender Durchschnitt (wie TradingView ta.rma), NaN-tolerant am Anfang."""
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    ok = np.where(np.isfinite(x))[0]
    if len(ok) < n:
        return aus
    s = ok[0]
    aus[s + n - 1] = x[s:s + n].mean()
    for i in range(s + n, len(x)):
        aus[i] = (aus[i - 1] * (n - 1) + x[i]) / n
    return aus


def _ema_nan(x, n):
    """EMA ueber eine Reihe mit fuehrenden NaN."""
    x = np.asarray(x, float)
    aus = np.full(len(x), np.nan)
    ok = np.where(np.isfinite(x))[0]
    if len(ok) >= n:
        aus[ok[0]:] = T.ema(x[ok[0]:], n)
    return aus


def macd(c, a=12, b=26, s=9):
    m = T.ema(c, a) - T.ema(c, b)
    sig = _ema_nan(m, s)
    return m, sig, m - sig


def wavetrend(h, lo, c, n1=10, n2=21):
    ap = (h + lo + c) / 3
    esa = T.ema(ap, n1)
    d = _ema_nan(np.abs(ap - esa), n1)
    with np.errstate(divide="ignore", invalid="ignore"):
        ci = (ap - esa) / (0.015 * d)
    wt1 = _ema_nan(ci, n2)
    wt2 = np.full(len(wt1), np.nan)
    for i in range(3, len(wt1)):
        wt2[i] = wt1[i - 3:i + 1].mean()
    return wt1, wt2


def _linreg_letzter(y):
    """Wert der Regressionsgeraden am letzten Punkt (TradingView ta.linreg(.., n, 0))."""
    n = len(y)
    x = np.arange(n, dtype=float)
    b, a = np.polyfit(x, y, 1)
    return a + b * (n - 1)


def squeeze(h, lo, c, n=20, bb=2.0, kc=1.5):
    """-> (momentum, squeeze_an: True/False/NaN)."""
    mom = np.full(len(c), np.nan)
    an = np.full(len(c), np.nan)
    if len(c) < 2 * n:
        return mom, an
    basis = T.sma(c, n)
    sd = np.array([c[max(0, i - n + 1):i + 1].std() if i >= n - 1 else np.nan for i in range(len(c))])
    tr = np.maximum(h - lo, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(lo - np.roll(c, 1))))
    tr[0] = h[0] - lo[0]
    rng = T.sma(tr, n)
    hh, ll = T.roll_max(h, n), T.roll_min(lo, n)
    delta = c - ((hh + ll) / 2 + basis) / 2
    for i in range(2 * n - 2, len(c)):
        fenster = delta[i - n + 1:i + 1]
        if np.isfinite(fenster).all():
            mom[i] = _linreg_letzter(fenster)
        if np.isfinite(sd[i]) and np.isfinite(rng[i]):
            an[i] = float(basis[i] - bb * sd[i] > basis[i] - kc * rng[i] and basis[i] + bb * sd[i] < basis[i] + kc * rng[i])
    return mom, an


def dmi(h, lo, c, n=14):
    """-> (+DI, -DI, ADX) nach Wilder."""
    auf = np.diff(h, prepend=np.nan)
    ab = -np.diff(lo, prepend=np.nan)
    plus = np.where((auf > ab) & (auf > 0), auf, 0.0)
    minus = np.where((ab > auf) & (ab > 0), ab, 0.0)
    plus[0] = minus[0] = np.nan
    tr = np.maximum(h - lo, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(lo - np.roll(c, 1))))
    tr[0] = np.nan
    atr = _rma(tr, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * _rma(plus, n) / atr
        mdi = 100 * _rma(minus, n) / atr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    return pdi, mdi, _rma(dx, n)


def trendlinie(c, art="EMA", n=20):
    """Gleitender Durchschnitt und Richtung je Kerze (+1 steigend, -1 fallend)."""
    r = T.ema(c, n) if art == "EMA" else T.sma(c, n)
    richtung = np.sign(np.diff(r, prepend=np.nan))
    return r, richtung


def reihen(kerzen):
    """Alle Indikator-Reihen eines Zeitrahmens (fuer Chart-Felder)."""
    o, h, lo, c = _arr(kerzen)
    m, s, hist = macd(c)
    wt1, wt2 = wavetrend(h, lo, c)
    mom, an = squeeze(h, lo, c)
    pdi, mdi, adx = dmi(h, lo, c)
    return {"macd": m, "signal": s, "hist": hist, "rsi": T.rsi(c), "wt1": wt1, "wt2": wt2, "sqz": mom,
            "sqz_an": an, "pdi": pdi, "mdi": mdi, "adx": adx, "sma20": T.sma(c, 20)}


def _w(x, i=-1):
    try:
        v = float(x[i])
    except (IndexError, TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None


def auswerten(kerzen):
    """Indikator-Signale am Schluss der letzten abgeschlossenen Kerze.
    -> {"werte": {...}, "stimmen": {key: (+1/-1/0, text)}, "wertung", "hinweise": [..]}"""
    aus = {"werte": {}, "stimmen": {}, "wertung": None, "hinweise": []}
    if len(kerzen) < 60:
        return aus
    r = reihen(kerzen)
    w = {k: _w(v) for k, v in r.items()}
    v = {k: _w(r[k], -2) for k in ("hist", "sqz", "wt1", "wt2", "macd", "signal")}
    aus["werte"] = w
    st = aus["stimmen"]
    if None not in (w["macd"], w["signal"]):
        oben = w["macd"] > w["signal"]
        kreuz = v["macd"] is not None and v["signal"] is not None and (v["macd"] > v["signal"]) != oben
        st["macd"] = (1 if oben else -1, f"MACD {'über' if oben else 'unter'} Signal"
                      + (" (frisch gekreuzt)" if kreuz else "")
                      + (", Histogramm steigt" if v["hist"] is not None and w["hist"] > v["hist"] else
                         ", Histogramm fällt"))
    if w["rsi"] is not None:
        x = w["rsi"]
        st["rsi"] = (1 if x > 50 else (-1 if x < 50 else 0), f"RSI {x:.0f}".replace(".", ","))
        if x >= RSI_ZONEN[1]:
            aus["hinweise"].append(f"RSI überkauft ({x:.0f})")
        elif x <= RSI_ZONEN[0]:
            aus["hinweise"].append(f"RSI überverkauft ({x:.0f})")
    if None not in (w["wt1"], w["wt2"]):
        oben = w["wt1"] > w["wt2"]
        kreuz = v["wt1"] is not None and v["wt2"] is not None and (v["wt1"] > v["wt2"]) != oben
        st["wt"] = (1 if oben else -1, f"WaveTrend {w['wt1']:.0f} {'über' if oben else 'unter'} Signal"
                    + (" (frisch gekreuzt)" if kreuz else ""))
        if w["wt1"] >= WT_ZONEN[0]:
            aus["hinweise"].append(f"WaveTrend überkauft ({w['wt1']:.0f})")
        elif w["wt1"] <= -WT_ZONEN[0]:
            aus["hinweise"].append(f"WaveTrend überverkauft ({w['wt1']:.0f})")
    if w["sqz"] is not None:
        steigt = v["sqz"] is not None and w["sqz"] > v["sqz"]
        st["sqz"] = (1 if w["sqz"] > 0 else -1, f"Squeeze-Momentum {'positiv' if w['sqz'] > 0 else 'negativ'}, "
                     f"{'steigend' if steigt else 'fallend'}")
        if w["sqz_an"] == 1.0:
            aus["hinweise"].append("Squeeze aktiv (Bollinger in Keltner) – Ausbruch steht bevor")
    if None not in (w["pdi"], w["mdi"], w["adx"]):
        oben = w["pdi"] > w["mdi"]
        stark = w["adx"] >= ADX_TREND
        st["dmi"] = ((1 if oben else -1) if stark else 0,
                     f"+DI {'über' if oben else 'unter'} −DI, ADX {w['adx']:.0f} ({'Trend' if stark else 'kein Trend'})")
    if st:
        aus["wertung"] = sum(x[0] for x in st.values()) / len(st)
    return aus


# ---------------------------------------------------------------------------------------------------- Zeitrahmen
def tage_buendeln(tageskerzen, n):
    """Je n Handelstage eine Kerze (gezaehlt vom ersten Tag); nur vollstaendige Buendel."""
    aus = []
    voll = len(tageskerzen) - len(tageskerzen) % n
    for i in range(0, voll, n):
        t = tageskerzen[i:i + n]
        aus.append([t[0][0], t[0][1], max(k[2] for k in t), min(k[3] for k in t), t[-1][4]])
    return aus


def wochen_buendeln(wochenkerzen, n=2):
    return tage_buendeln(wochenkerzen, n)


def chart_kerzen(ia, tf, buendeln):
    """Kerzen fuer den Chart, auch fuer die zusaetzlichen Zeitrahmen. buendeln = index_signale.buendeln."""
    k = ia["kerzen"]
    if tf in k:
        return k[tf]
    if tf in ("2h", "3h"):
        return buendeln(k.get("1h") or [], 120 if tf == "2h" else 180, ia["symbol"])
    if tf == "4d":
        return tage_buendeln(k.get("1d") or [], 4)
    if tf == "2wk":
        return wochen_buendeln(k.get("1wk") or [], 2)
    return []


# ---------------------------------------------------------------------------------------------------- Muster
def wendepunkte(h, lo, k=5):
    """Bestaetigte Hochs/Tiefs: hoechster/tiefster Wert in +-k Kerzen. -> (hochs [i], tiefs [i])."""
    hochs, tiefs = [], []
    for i in range(k, len(h) - k):
        if h[i] == max(h[i - k:i + k + 1]):
            hochs.append(i)
        if lo[i] == min(lo[i - k:i + k + 1]):
            tiefs.append(i)
    return hochs, tiefs


def _monat(iso):
    return ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.",
            "Dez."][int(iso[5:7]) - 1]


def muster(tageskerzen, fenster=250, toleranz_pct=1.0, min_abstand=8, min_tiefe_pct=3.0, k=5, max_abstand=40):
    """Doppeltop / 3x Top / Doppelboden der letzten `fenster` Tage.
    -> [{"name", "wert", "art": "top"/"boden", "anzahl", "ex", "datum", "nacken"}]"""
    t = tageskerzen[-fenster:]
    if len(t) < 3 * k:
        return []
    _, h, lo, c = _arr(t)
    hochs, tiefs = wendepunkte(h, lo, k)
    aus = []
    for art, punkte, reihe in (("top", hochs, h), ("boden", tiefs, lo)):
        benutzt = set()
        for a in range(len(punkte)):
            if punkte[a] in benutzt:
                continue
            gruppe = [punkte[a]]
            for b in range(a + 1, len(punkte)):
                j = punkte[b]
                if j in benutzt or j - gruppe[-1] < min_abstand:
                    continue
                if j - gruppe[-1] > max_abstand:          # zu weit auseinander: kein gemeinsames Muster
                    break
                if abs(reihe[j] / reihe[gruppe[0]] - 1) * 100 > toleranz_pct:
                    continue
                zwischen = lo[gruppe[-1]:j + 1].min() if art == "top" else h[gruppe[-1]:j + 1].max()
                tiefe = (1 - zwischen / reihe[gruppe[0]]) * 100 if art == "top" else (zwischen / reihe[gruppe[0]] - 1) * 100
                if tiefe < min_tiefe_pct:
                    continue
                # zwischen den Punkten darf der Kurs das Muster nicht deutlich ueberschritten haben
                spanne = h[gruppe[-1]:j + 1].max() if art == "top" else lo[gruppe[-1]:j + 1].min()
                if (art == "top" and spanne > max(reihe[g] for g in gruppe) * (1 + toleranz_pct / 100)) or \
                        (art == "boden" and spanne < min(reihe[g] for g in gruppe) * (1 - toleranz_pct / 100)):
                    break
                gruppe.append(j)
            if len(gruppe) < 2:
                continue
            benutzt.update(gruppe)
            wert = max(reihe[g] for g in gruppe) if art == "top" else min(reihe[g] for g in gruppe)
            danach = c[gruppe[-1] + 1:]
            ex = bool(len(danach)) and (danach.max() > wert if art == "top" else danach.min() < wert)
            nacken = (lo[gruppe[0]:gruppe[-1] + 1].min() if art == "top" else h[gruppe[0]:gruppe[-1] + 1].max())
            if art == "top":
                name = "3x Top" if len(gruppe) >= 3 else "Doppeltop"
            else:
                name = "3x Boden" if len(gruppe) >= 3 else "Doppelboden"
            d = t[gruppe[-1]][0][:10]
            aus.append({"name": f"{'(Ex) ' if ex else ''}{name} {_monat(d)} {d[:4]}", "wert": float(wert),
                        "art": art, "anzahl": len(gruppe), "ex": ex, "datum": d, "nacken": float(nacken),
                        "punkte": [t[g][0][:10] for g in gruppe]})
    aus.sort(key=lambda m: m["datum"])
    return aus


def ath_abstand(tageskerzen, kurs):
    """-> (allzeithoch, datum, abstand_pct) oder (None, None, None)."""
    if not tageskerzen or not kurs:
        return None, None, None
    k = max(tageskerzen, key=lambda x: x[2])
    ath = max(k[2], kurs)
    return ath, k[0][:10] if k[2] >= kurs else datetime.date.today().isoformat(), (kurs / ath - 1) * 100
