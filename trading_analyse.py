"""Trading-Analyse - Rechenkern (ohne Streamlit): Chart-Analyse je Zeitrahmen, Strategie-Backtest, Positionsgroesse.

Kerzen: [[iso_datum, open, high, low, close, volume], ...] aufsteigend (Tageskerzen, z. B. ti_daten.kerzen_abrufen).

Chart-Analyse (Tag, Woche, Monat): Trend ueber SMA 50/200, MACD (12/26/9), Marktstruktur aus bestaetigten
Wendepunkten (hoehere/tiefere Hochs und Tiefs, Strukturbruch), Unterstuetzungs-/Widerstandszonen (gebuendelte
Wendepunkte) und ein Gesamtbild ueber alle drei Zeitrahmen.

Backtest (nur Long): Das Signal wird am Schluss von Tag t berechnet, gekauft/verkauft wird zur Eroeffnung von Tag
t+1 (kein Blick in die Zukunft). Kosten je Kauf und Verkauf, optionaler Stop-Loss (Ausfuehrung zum Stop bzw. zur
Eroeffnung bei einer Luecke darunter); nach einem Stop wird erst wieder gekauft, wenn das Signal einmal aus war.
Vergleich mit Kaufen und Halten im selben Zeitraum. Keine Anlageberatung.
"""
import math

import numpy as np

import ti_technik as T

WERTE = {"^GDAXI": "DAX 40", "^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "BTC-USD": "Bitcoin", "GC=F": "Gold"}
ZEITRAHMEN = {"T": "Tag", "W": "Woche", "M": "Monat"}
STRATEGIEN = {
    "sma_kreuz": "SMA 50 über SMA 200 (Golden/Death Cross)",
    "kurs_sma": "Kurs über SMA 200",
    "macd": "MACD über Signallinie",
    "kombi": "Kombi: Kurs über SMA 200 und MACD über Signallinie",
}


# ---------------------------------------------------------------------------------------------------- Kerzen
def verdichten(kerzen, art):
    """Tages- zu Wochen- ("W", ISO-Woche) oder Monatskerzen ("M"). Datum = erster Handelstag der Periode."""
    import datetime
    if art == "T":
        return list(kerzen)
    aus, schl = [], None
    for k in kerzen:
        d = datetime.date.fromisoformat(str(k[0])[:10])
        s = d.isocalendar()[:2] if art == "W" else (d.year, d.month)
        o, h, lo, c = (float(x) for x in k[1:5])
        v = float(k[5] or 0) if len(k) > 5 else 0.0
        if s != schl:
            aus.append([str(k[0])[:10], o, h, lo, c, v])
            schl = s
        else:
            a = aus[-1]
            a[2], a[3], a[4], a[5] = max(a[2], h), min(a[3], lo), c, a[5] + v
    return aus


def _arrays(kerzen):
    o, h, lo, c = (np.array([float(k[j]) for k in kerzen]) for j in (1, 2, 3, 4))
    return o, h, lo, c


def macd(c, a=12, b=26, s=9):
    m = T.ema(c, a) - T.ema(c, b)
    sig = np.full(len(c), np.nan)
    ok = ~np.isnan(m)
    if ok.sum() >= s:
        sig[ok] = T.ema(m[ok], s)
    return m, sig


# ---------------------------------------------------------------------------------------------------- Analyse
def zonen(h, lo, c, atr_wert, k=3, max_zonen=3):
    """Unterstuetzungen unter und Widerstaende ueber dem Kurs aus gebuendelten Wendepunkten der letzten 300 Kerzen
    (Zonenbreite hoechstens 1 ATR).
    -> (unterstuetzungen, widerstaende): [{"von", "bis", "mitte", "beruehrungen"}], naechste zuerst."""
    hochs, tiefs = T.swings(h, lo, k)
    ab = len(c) - 300                                     # nur juengere Wendepunkte (ca. 1 Jahr bei Tageskerzen)
    punkte = sorted([p[2] for p in hochs + tiefs if p[0] >= ab])
    breite = max(atr_wert * 0.5, c[-1] * 0.002) if atr_wert == atr_wert else c[-1] * 0.01
    cluster = []
    for p in punkte:                                      # Zone hoechstens 2 x breite (kein Verketten ueber weite Strecken)
        if cluster and p - cluster[-1][0] <= 2 * breite:
            cluster[-1].append(p)
        else:
            cluster.append([p])
    z = [{"von": min(x), "bis": max(x), "mitte": sum(x) / len(x), "beruehrungen": len(x)} for x in cluster]
    kurs = c[-1]
    unten = sorted([x for x in z if x["mitte"] < kurs], key=lambda x: -x["mitte"])[:max_zonen]
    oben = sorted([x for x in z if x["mitte"] > kurs], key=lambda x: x["mitte"])[:max_zonen]
    return unten, oben


def struktur(h, lo, c, k=3):
    """Marktstruktur aus den letzten bestaetigten Wendepunkten -> dict"""
    hochs, tiefs = T.swings(h, lo, k)
    aus = {"hochs": None, "tiefs": None, "text": "zu wenige Wendepunkte", "bruch": None,
           "letztes_hoch": hochs[-1][2] if hochs else None, "letztes_tief": tiefs[-1][2] if tiefs else None}
    if len(hochs) < 2 or len(tiefs) < 2:
        return aus
    hh = hochs[-1][2] > hochs[-2][2]
    hl = tiefs[-1][2] > tiefs[-2][2]
    aus["hochs"], aus["tiefs"] = ("höher" if hh else "tiefer"), ("höher" if hl else "tiefer")
    if hh and hl:
        aus["text"] = "Aufwärtsstruktur (höhere Hochs und höhere Tiefs)"
        if c[-1] < tiefs[-1][2]:
            aus["bruch"] = "abwärts: Schluss unter dem letzten Tief"
    elif not hh and not hl:
        aus["text"] = "Abwärtsstruktur (tiefere Hochs und tiefere Tiefs)"
        if c[-1] > hochs[-1][2]:
            aus["bruch"] = "aufwärts: Schluss über dem letzten Hoch"
    else:
        aus["text"] = "uneinheitlich (" + ("höheres Hoch, tieferes Tief" if hh else "tieferes Hoch, höheres Tief") + ")"
    return aus


def analysieren(kerzen):
    """Analyse eines Zeitrahmens -> dict mit Trend, MACD, Struktur, Zonen, Bewertung (-2..+2)."""
    if len(kerzen) < 35:
        return {"ok": False, "grund": f"zu wenige Kerzen ({len(kerzen)})"}
    o, h, lo, c = _arrays(kerzen)
    s50, s200 = T.sma(c, 50), T.sma(c, 200)
    m, sig = macd(c)
    a = T.atr(h, lo, c, 14)
    kurs = c[-1]
    punkte = 0
    if not np.isnan(s200[-1]):
        ueber200 = kurs > s200[-1]
        gold = s50[-1] > s200[-1]
        punkte += (1 if ueber200 else -1) + (1 if gold else -1)
        trend = ("Aufwärtstrend" if ueber200 and gold else "Abwärtstrend" if not ueber200 and not gold
                 else "Trendwechsel möglich" if ueber200 else "Schwäche im Aufwärtstrend")
        trend_text = (f"Kurs {'über' if ueber200 else 'unter'} SMA 200, SMA 50 {'über' if gold else 'unter'} SMA 200")
    elif not np.isnan(s50[-1]):
        ueber50 = kurs > s50[-1]
        punkte += 1 if ueber50 else -1
        trend = "Aufwärts (kurz)" if ueber50 else "Abwärts (kurz)"
        trend_text = f"Kurs {'über' if ueber50 else 'unter'} SMA 50 (für SMA 200 zu wenig Historie)"
    else:
        trend, trend_text = "unklar", "zu wenig Historie für SMA 50"
    macd_info = {"ok": False}
    if not np.isnan(sig[-1]):
        ueber = m[-1] > sig[-1]
        seit = 0
        while seit + 1 < len(m) and not np.isnan(sig[-2 - seit]) and (m[-2 - seit] > sig[-2 - seit]) == ueber:
            seit += 1
        punkte += 1 if ueber else -1
        macd_info = {"ok": True, "ueber_signal": bool(ueber), "ueber_null": bool(m[-1] > 0), "seit": seit + 1,
                     "macd": float(m[-1]), "signal": float(sig[-1]),
                     "text": f"MACD {'über' if ueber else 'unter'} Signallinie seit {seit + 1} Kerzen, "
                             f"{'über' if m[-1] > 0 else 'unter'} der Nulllinie"}
    st = struktur(h, lo, c)
    if st["hochs"] == "höher" and st["tiefs"] == "höher":
        punkte += 1
    elif st["hochs"] == "tiefer" and st["tiefs"] == "tiefer":
        punkte -= 1
    unten, oben = zonen(h, lo, c, a[-1])
    bewertung = max(-2, min(2, round(punkte / 2)))
    return {"ok": True, "datum": str(kerzen[-1][0])[:10], "kurs": float(kurs), "sma50": _f(s50[-1]),
            "sma200": _f(s200[-1]), "atr": _f(a[-1]), "trend": trend, "trend_text": trend_text, "macd": macd_info,
            "struktur": st, "unterstuetzungen": unten, "widerstaende": oben, "punkte": punkte,
            "bewertung": bewertung, "bewertung_text": BEWERTUNG[bewertung]}


BEWERTUNG = {2: "klar positiv", 1: "eher positiv", 0: "neutral", -1: "eher negativ", -2: "klar negativ"}


def _f(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def alle_zeitrahmen(tageskerzen):
    return {z: analysieren(verdichten(tageskerzen, z)) for z in ZEITRAHMEN}


def gesamtbild(analysen):
    """Zusammenfassung ueber Tag, Woche, Monat -> (text, summe)"""
    ok = {z: a for z, a in analysen.items() if a.get("ok")}
    if not ok:
        return "keine Analyse möglich", 0
    s = sum(a["bewertung"] for a in ok.values())
    pos = [ZEITRAHMEN[z] for z, a in ok.items() if a["bewertung"] > 0]
    neg = [ZEITRAHMEN[z] for z, a in ok.items() if a["bewertung"] < 0]
    if pos and not neg:
        t = "Alle Zeitrahmen positiv – Rückenwind" if len(pos) == len(ok) else f"Positiv auf {', '.join(pos)}"
    elif neg and not pos:
        t = "Alle Zeitrahmen negativ – Gegenwind" if len(neg) == len(ok) else f"Negativ auf {', '.join(neg)}"
    elif pos and neg:
        t = f"Gemischt: positiv auf {', '.join(pos)}, negativ auf {', '.join(neg)}"
    else:
        t = "Neutral auf allen Zeitrahmen"
    return t, s


# ---------------------------------------------------------------------------------------------------- Backtest
def signale(kerzen, strategie):
    """Signal je Tag (True = investiert sein), nur aus Daten bis einschliesslich Tag t."""
    o, h, lo, c = _arrays(kerzen)
    s50, s200 = T.sma(c, 50), T.sma(c, 200)
    m, sig = macd(c)
    with np.errstate(invalid="ignore"):
        if strategie == "sma_kreuz":
            x = s50 > s200
        elif strategie == "kurs_sma":
            x = c > s200
        elif strategie == "macd":
            x = m > sig
        elif strategie == "kombi":
            x = (c > s200) & (m > sig)
        else:
            raise ValueError(strategie)
    return np.where(np.isnan(s200) if strategie != "macd" else np.isnan(sig), False, x)


def backtest(kerzen, strategie, kosten=0.001, stop=None, start=None):
    """-> dict mit Kennzahlen Strategie/Kaufen-und-Halten, Kapitalkurven und Trades. kosten/stop als Anteil (0,001 =
    0,1 %). start: ISO-Datum, ab dem gehandelt wird (Indikatoren nutzen die Historie davor)."""
    o, h, lo, c = _arrays(kerzen)
    d = [str(k[0])[:10] for k in kerzen]
    sig = signale(kerzen, strategie)
    i0 = next((i for i, x in enumerate(d) if start is None or x >= start), len(d))
    if i0 >= len(d) - 2:
        return {"ok": False, "grund": "zu wenige Kerzen im Zeitraum"}
    kapital, investiert = 1.0, False
    einstieg = None
    gesperrt = False                                   # nach Stop: erst nach einem "aus"-Signal wieder kaufen
    trades, kurve = [], []
    for i in range(i0, len(d)):
        # 1) Ausfuehrung zur Eroeffnung von Tag i nach dem Signal vom Schluss des Vortags
        if i > 0:
            soll = bool(sig[i - 1])
            if not soll:
                gesperrt = False
            if soll and not investiert and not gesperrt:
                kapital *= (1 - kosten)
                einstieg = {"datum": d[i], "kurs": o[i], "kapital": kapital}
                investiert = True
            elif not soll and investiert:
                kapital = einstieg["kapital"] * o[i] / einstieg["kurs"] * (1 - kosten)
                trades.append(_trade(einstieg, d[i], o[i], "Signal aus", kapital))
                investiert = False
        # 2) Stop-Loss im Tagesverlauf (auch am Einstiegstag); Luecke darunter -> Ausfuehrung zur Eroeffnung
        if investiert and stop and lo[i] <= einstieg["kurs"] * (1 - stop):
            preis = min(o[i], einstieg["kurs"] * (1 - stop))
            kapital = einstieg["kapital"] * preis / einstieg["kurs"] * (1 - kosten)
            trades.append(_trade(einstieg, d[i], preis, "Stop-Loss", kapital))
            investiert, gesperrt = False, True
        kurve.append(einstieg["kapital"] * c[i] / einstieg["kurs"] if investiert else kapital)
    if investiert:
        trades.append(_trade(einstieg, d[-1], c[-1], "offen (letzter Schluss)",
                             einstieg["kapital"] * c[-1] / einstieg["kurs"]))
    bh = [c[i] / o[i0] * (1 - kosten) for i in range(i0, len(d))]
    return {"ok": True, "von": d[i0], "bis": d[-1], "datum": d[i0:], "strategie": kennzahlen(kurve, trades),
            "halten": kennzahlen(bh, []), "kurve": kurve, "kurve_halten": bh, "trades": trades,
            "investiert_anteil": float(np.mean([bool(sig[i - 1]) for i in range(max(i0, 1), len(d))]))}


def _trade(e, bis, preis, grund, kapital):
    return {"von": e["datum"], "einstieg": float(e["kurs"]), "bis": bis, "ausstieg": float(preis), "grund": grund,
            "ergebnis": float(kapital / e["kapital"] - 1) if e["kapital"] else 0.0}


def kennzahlen(kurve, trades):
    k = np.asarray(kurve, float)
    if len(k) < 2:
        return {}
    r = np.diff(k) / k[:-1]
    jahre = len(k) / 252
    gesamt = k[-1] / 1.0 - 1
    spitze = np.maximum.accumulate(np.concatenate([[1.0], k]))[1:]
    dd = float((k / spitze - 1).min())
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    abgeschl = [t for t in trades if not t["grund"].startswith("offen")]
    return {"gesamt": float(gesamt), "cagr": float((k[-1]) ** (1 / jahre) - 1) if jahre > 0 and k[-1] > 0 else None,
            "max_dd": dd, "sharpe": float(r.mean() / sd * math.sqrt(252)) if sd > 0 else None,
            "trades": len(trades), "trefferquote": (sum(1 for t in abgeschl if t["ergebnis"] > 0) / len(abgeschl))
            if abgeschl else None, "avg_trade": float(np.mean([t["ergebnis"] for t in abgeschl])) if abgeschl else None}


# ---------------------------------------------------------------------------------------------------- Position
def positionsgroesse(konto, risiko_pct, einstieg, stop):
    """Stueckzahl so, dass ein Stop hoechstens risiko_pct des Kontos kostet. Long (stop < einstieg) oder Short
    (stop > einstieg). -> dict"""
    if konto <= 0 or risiko_pct <= 0 or einstieg <= 0 or stop <= 0 or stop == einstieg:
        return {"ok": False, "grund": "Konto, Risiko, Einstieg und Stop müssen > 0 sein, Stop ≠ Einstieg"}
    richtung = "long" if stop < einstieg else "short"
    r = abs(einstieg - stop)
    budget = konto * risiko_pct / 100
    stueck = math.floor(budget / r)
    kapital = stueck * einstieg
    vz = 1 if richtung == "long" else -1
    return {"ok": True, "richtung": richtung, "stueck": stueck, "kapital": kapital, "anteil": kapital / konto,
            "risiko": stueck * r, "risiko_je_stueck": r, "stop_abstand": r / einstieg,
            "ziele": [{"r": n, "kurs": einstieg + vz * n * r, "gewinn": stueck * n * r} for n in (1, 2, 3)],
            "stueck_exakt": budget / r,
            "hinweis": ("Das Risiko je Stück ist größer als das Risikobudget – mit ganzen Stücken nicht handelbar "
                        f"(rechnerisch {budget / r:.3f} Stück, z. B. über CFD/Bruchstücke)" if stueck == 0 else
                        "Positionswert größer als das Konto (Hebel nötig)" if kapital > konto else None)}


def stop_vorschlaege(analyse, einstieg):
    """Stop-Vorschlaege aus der Tagesanalyse (Long): 2 x ATR, naechste Unterstuetzung, letztes Swing-Tief."""
    aus = []
    if not analyse.get("ok"):
        return aus
    if analyse.get("atr"):
        aus.append(("2 × ATR (14)", einstieg - 2 * analyse["atr"]))
    u = [z for z in analyse.get("unterstuetzungen") or [] if z["von"] < einstieg]
    if u:
        aus.append(("unter nächster Unterstützung", u[0]["von"] * 0.998))
    t = (analyse.get("struktur") or {}).get("letztes_tief")
    if t and t < einstieg:
        aus.append(("unter letztem Swing-Tief", t * 0.998))
    return [(n, round(float(v), 2)) for n, v in aus if v > 0]
