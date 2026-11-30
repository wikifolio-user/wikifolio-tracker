"""Trading Intelligence - BUY/SHORT-Trigger je Index auf 5/15/30/60 Minuten und Tagesebene (ohne Streamlit).

Idee: Jedes Signal (alle Setups aus ti_technik: Umkehr-, Struktur-, Bollinger-, Kerzen-, RSI/MACD/EMA-Signale; auf der
Tagesebene zusaetzlich VIX und CNN Fear & Greed) bekommt ein Gewicht aus seiner EIGENEN Vergangenheit auf genau
dieser Ebene und diesem Index:
    Gewicht = (Durchschnittsergebnis nach H Kerzen - Durchschnitt aller Kerzen) / Streuung  x  n / (n + DAEMPFUNG)
H je Ebene (HORIZONT). Ein Fall je Signal hoechstens alle H Kerzen (keine Ueberlappung). Wenige Faelle werden stark
gedaempft. Signale mit schlechter Bilanz bekommen ein negatives Gewicht (sprechen gegen ihre Richtung).
Trigger je Kerze: L = Summe der Gewichte der aktiven Long-Signale, S = dasselbe fuer Short.
    BUY     L >= Schwelle_L und S <  Schwelle_S
    SHORT   S >= Schwelle_S und L <  Schwelle_L
    UNEINHEITLICH  beide ueber der Schwelle
    ABWARTEN       sonst
Schwelle = QUANTIL-Perzentil von L bzw. S der letzten FENSTER Kerzen vor dem Stichtag (nur Kerzen mit Signal).

Walk-Forward (kein Blick in die Zukunft): Gewichte und Schwellen werden zu jedem Monatsanfang NUR aus Kerzen berechnet,
deren Ergebnis zu diesem Zeitpunkt bereits feststand, und gelten dann fuer diesen Monat. Der Backtest ist damit
durchgehend "out of sample"; zusaetzlich wird ab TEILUNG getrennt ausgewiesen.
Gesamt-Trigger (Konfluenz): auf der 5-Minuten-Zeitachse der jeweils letzte abgeschlossene Zustand aller Ebenen;
BUY bei mind. KONFLUENZ Ebenen BUY und keiner SHORT (umgekehrt fuer SHORT).
Waechter: Trefferquote der letzten WAECHTER_N Trigger je Ebene gegen die Basis - darunter "unzuverlaessig".
Es werden keine Orders ausgefuehrt.
"""
import datetime
import math

import numpy as np

import ti_technik as T

EBENEN = ["5m", "15m", "30m", "60m", "1d"]
MINUTEN = {"5m": 5, "15m": 15, "30m": 30, "60m": 60, "1d": None}
HORIZONT = {"5m": 12, "15m": 8, "30m": 8, "60m": 7, "1d": 20}
HORIZONT_TEXT = {"5m": "1 Stunde", "15m": "2 Stunden", "30m": "4 Stunden", "60m": "ca. 1 Handelstag",
                 "1d": "20 Handelstage"}
DAEMPFUNG = 30
QUANTIL = 0.97
FENSTER = 20000
MIN_SCHWELLE = 0.05
MIN_FAELLE = 5
WARMUP_KERZEN = {"5m": 20000, "15m": 7000, "30m": 3500, "60m": 1800, "1d": 1500}
TEILUNG = "2019-01-01"
KONFLUENZ = 3
WAECHTER_N = 30
ZUSTAENDE = {1: "BUY", -1: "SHORT", 2: "UNEINHEITLICH", 0: "ABWARTEN"}


# ---------------------------------------------------------------------------------------------------- Varianten
CHAMPION = {"quantil": 0.97, "daempfung": 30, "ohne": []}
AUSSCHLUSS = set()                     # Indikatorfamilien, die eine Variante weglaesst (ASIO Champion/Challenger)


def familie(name):
    return "fear_greed" if str(name).startswith("FG_") else T.FAMILIE.get(name, "sonstige")


class parameter:
    """Kontext fuer eine Modellvariante: with parameter({"quantil": 0.95, "daempfung": 10, "ohne": ["momentum"]}):
    Die Werte gelten nur innerhalb des Blocks (danach wieder Champion-Standard)."""

    def __init__(self, p):
        self.p = dict(CHAMPION, **(p or {}))

    def __enter__(self):
        global QUANTIL, DAEMPFUNG, AUSSCHLUSS
        self.alt = (QUANTIL, DAEMPFUNG, AUSSCHLUSS)
        QUANTIL, DAEMPFUNG, AUSSCHLUSS = float(self.p["quantil"]), float(self.p["daempfung"]), set(self.p["ohne"])
        return self

    def __exit__(self, *a):
        global QUANTIL, DAEMPFUNG, AUSSCHLUSS
        QUANTIL, DAEMPFUNG, AUSSCHLUSS = self.alt
        return False


# ---------------------------------------------------------------------------------------------------- Signale
def signal_matrix(ind, s, fg=None):
    """-> (namen_long, M_long, namen_short, M_short): bool-Matrizen Kerzen x Signale (aktiv ab frueher Stufe).
    Familien in AUSSCHLUSS fehlen (Variante ohne diese Indikatoren)."""
    nl = [x for x in T.LONG if familie(x) not in AUSSCHLUSS]
    ns = [x for x in T.SHORT if familie(x) not in AUSSCHLUSS]
    ml = np.stack([s[x] >= 1 for x in nl], axis=1)
    ms = np.stack([s[x] >= 1 for x in ns], axis=1)
    if fg is not None and "fear_greed" not in AUSSCHLUSS:  # CNN Fear & Greed (nur Tagesebene, ab 2021)
        with np.errstate(invalid="ignore"):
            ml = np.column_stack([ml, np.nan_to_num(fg, nan=50) < 25])
            ms = np.column_stack([ms, np.nan_to_num(fg, nan=50) > 75])
        nl, ns = nl + ["FG_extreme_angst"], ns + ["FG_extreme_gier"]
    return nl, ml, ns, ms


def ergebnis(ind, h):
    """Rendite von der Eroeffnung der naechsten Kerze bis zum Schluss h Kerzen spaeter (NaN am Ende)."""
    o, c = ind["o"], ind["c"]
    n = ind["n"]
    y = np.full(n, np.nan)
    if n > h:
        y[:n - h] = c[h:] / o[1:n - h + 1] - 1
    return y


def _ausduennen(idx, h):
    aus, frei = [], -1
    for i in idx:
        if i >= frei:
            aus.append(i)
            frei = i + h
    return np.array(aus, int)


class Statistik:
    """Kumulierte Kennzahlen, um Gewichte zu jedem Stichtag schnell (nur aus Vergangenheit) zu berechnen."""

    def __init__(self, y, M, h):
        self.h = h
        ok = ~np.isnan(y)
        yv = np.where(ok, y, 0.0)
        self.cn, self.cs, self.cq = np.cumsum(ok), np.cumsum(yv), np.cumsum(yv * yv)
        self.sig = []
        for j in range(M.shape[1]):
            idx = _ausduennen(np.nonzero(M[:, j] & ok)[0], h)
            v = y[idx]
            self.sig.append((idx, np.cumsum(v)))

    def gewichte(self, b):
        """Gewichte aus allen Kerzen i mit i + h < b (Ergebnis stand am Stichtag b fest)."""
        j = b - self.h - 1
        w = np.zeros(len(self.sig))
        if j < 1 or self.cn[j] < 100:
            return w
        n0 = self.cn[j]
        m0 = self.cs[j] / n0
        sd = math.sqrt(max(self.cq[j] / n0 - m0 * m0, 1e-12))
        for k, (idx, cs) in enumerate(self.sig):
            n = int(np.searchsorted(idx, b - self.h, side="left"))
            if n < MIN_FAELLE:
                continue
            m = cs[n - 1] / n
            w[k] = max(-1.0, min(1.0, (m - m0) / sd * n / (n + DAEMPFUNG)))
        return w


def _schwelle(punkte):
    p = punkte[punkte > 0]
    if len(p) < 50:
        return np.inf
    return max(MIN_SCHWELLE, float(np.quantile(p, QUANTIL)))


def zustand(L, S, tl, ts):
    if L >= tl and S >= ts:
        return 2
    if L >= tl:
        return 1
    if S >= ts:
        return -1
    return 0


def _monatsanfaenge(datum, ab):
    aus, letzt = [], None
    for i, d in enumerate(datum):
        m = d[:7]
        if m != letzt:
            if i >= ab:
                aus.append(i)
            letzt = m
    return aus


# ---------------------------------------------------------------------------------------------------- Backtest
def backtest(kerzen, ebene, vix=None, fg=None):
    """Walk-Forward-Backtest einer Ebene -> dict mit Zustaenden je Kerze, Triggern (Zeit, Richtung, Gruende,
    Ergebnis) und Kennzahlen. vix: VIX-Tageskerzen (nur Tagesebene), fg: CNN-Werte je Kerze (nur Tagesebene)."""
    h = HORIZONT[ebene]
    ind = T.indikatoren(kerzen)
    if vix:
        T.vix_ausrichten(ind, vix)
    s = T.setups(ind)
    nl, ml, ns, ms = signal_matrix(ind, s, fg)
    y = ergebnis(ind, h)
    st_l, st_s = Statistik(y, ml, h), Statistik(-y, ms, h)
    n = ind["n"]
    starts = _monatsanfaenge(ind["datum"], min(WARMUP_KERZEN[ebene], n // 3))
    zust = np.zeros(n, int)
    L, S = np.zeros(n), np.zeros(n)
    gewichte = []
    for a, b in zip(starts, starts[1:] + [n]):
        wl, ws = st_l.gewichte(a), st_s.gewichte(a)
        v = max(0, a - FENSTER)
        tl = _schwelle(ml[v:a] @ wl)
        ts = _schwelle(ms[v:a] @ ws)
        L[a:b], S[a:b] = ml[a:b] @ wl, ms[a:b] @ ws
        for i in range(a, b):
            zust[i] = zustand(L[i], S[i], tl, ts)
        gewichte.append({"ab": ind["datum"][a], "long": wl, "short": ws, "schwelle": (tl, ts)})
    beginn = starts[0] if starts else n
    trigger = []
    for i in range(max(1, beginn), n):
        if zust[i] in (1, -1) and zust[i] != zust[i - 1]:
            r = "long" if zust[i] == 1 else "short"
            g = gewichte[_monat_index(starts, i)]
            M, w, namen = (ml, g["long"], nl) if r == "long" else (ms, g["short"], ns)
            aktiv = [(namen[k], float(w[k])) for k in np.nonzero(M[i])[0]]
            aktiv.sort(key=lambda x: -x[1])
            erg = y[i] * (1 if r == "long" else -1) if not np.isnan(y[i]) else None
            hh = ind["h"][i + 1:i + h + 1] if i + 1 < n else []
            ll = ind["l"][i + 1:i + h + 1] if i + 1 < n else []
            e = ind["o"][i + 1] if i + 1 < n else None
            mfe = mae = None
            if e and len(hh):
                mfe = (hh.max() / e - 1) if r == "long" else (e / ll.min() - 1)
                mae = (ll.min() / e - 1) if r == "long" else (e / hh.max() - 1)
            trigger.append({"zeit": ind["datum"][i], "richtung": r, "L": float(L[i]), "S": float(S[i]),
                            "gruende": aktiv[:4], "gegen": [(nm, float(wv)) for nm, wv in
                                                            _gegen(i, r, ml, ms, g, nl, ns)][:3],
                            "ergebnis": erg, "mfe": mfe, "mae": mae, "kurs": float(ind["c"][i])})
    return {"ebene": ebene, "ind": ind, "zustand": zust, "L": L, "S": S, "trigger": trigger, "y": y,
            "beginn": ind["datum"][beginn] if beginn < n else None, "gewichte": gewichte,
            "namen": (nl, ns), "M": (ml, ms), "kennzahlen": kennzahlen(trigger, y, ind["datum"], beginn)}


def _monat_index(starts, i):
    import bisect
    return max(0, bisect.bisect_right(starts, i) - 1)


def _gegen(i, r, ml, ms, g, nl, ns):
    M, w, namen = (ms, g["short"], ns) if r == "long" else (ml, g["long"], nl)
    aus = [(namen[k], w[k]) for k in np.nonzero(M[i])[0] if w[k] > 0]
    return sorted(aus, key=lambda x: -x[1])


def _kz(tr, basis):
    e = [t["ergebnis"] for t in tr if t["ergebnis"] is not None]
    n = len(e)
    if not n:
        return {"n": 0, "quote": None, "mittel": None, "median": None, "basis_quote": basis[0], "basis_mittel": basis[1]}
    e = np.array(e)
    return {"n": n, "quote": float((e > 0).mean()), "mittel": float(e.mean()), "median": float(np.median(e)),
            "basis_quote": basis[0], "basis_mittel": basis[1],
            "t": float((e.mean() - basis[1]) / (e.std(ddof=1) / math.sqrt(n))) if n > 2 and e.std() > 0 else None}


def kennzahlen(trigger, y, datum, beginn):
    """Trefferquote und Durchschnitt der Trigger gegen die Basis (alle Kerzen derselben Zeit, gleiche Richtung)."""
    aus = {}
    d = np.array(datum)
    for teil, f in (("alle", lambda x: True), ("ab_teilung", lambda x: x >= TEILUNG)):
        maske = np.array([f(x) for x in datum]) & (np.arange(len(datum)) >= beginn) & ~np.isnan(y)
        for r, sg in (("long", 1), ("short", -1)):
            yy = sg * y[maske]
            basis = (float((yy > 0).mean()) if len(yy) else None, float(yy.mean()) if len(yy) else None)
            aus[f"{r}_{teil}"] = _kz([t for t in trigger if t["richtung"] == r and f(t["zeit"])], basis)
    del d
    return aus


KOSTEN_EBENE = {"1d": 0.001}                          # je Trade hin und zurueck (Index-CFD/ETF), intraday 0,05 %
EVIDENZ_MIN_N = 20


def evidenz(trigger, ebene, richtung, kosten=None):
    """Evidenz-Gate (Audit P0-1): Ergebnis je Trigger NACH Kosten, nur nicht ueberlappende Trigger (Tag: mind.
    28 Kalendertage Abstand, intraday: Horizont), untere Grenze des einseitigen 90-%-Konfidenzintervalls.
    A = n >= 20 und Untergrenze > 0, B = Durchschnitt > 0, C = sonst. -> dict"""
    import datetime as _dt
    import math
    k = KOSTEN_EBENE.get(ebene, 0.0005) if kosten is None else float(kosten)
    abstand = _dt.timedelta(days=28) if ebene == "1d" else _dt.timedelta(minutes=HORIZONT[ebene] * int(ebene[:-1]))
    werte, letzt = [], None
    for x in trigger or []:
        if x.get("richtung") != richtung or x.get("ergebnis") is None:
            continue
        try:
            t = _dt.datetime.fromisoformat(str(x["zeit"])[:16])
        except ValueError:
            continue
        if letzt is not None and t - letzt < abstand:
            continue
        letzt = t
        werte.append(float(x["ergebnis"]) - k)
    n = len(werte)
    if n < 2:
        return {"stufe": "C", "n": n, "mittel": None, "unten": None, "kosten": k,
                "text": "Evidenz C – zu wenige Trigger"}
    m = sum(werte) / n
    quote = sum(1 for w in werte if w > 0) / n
    sd = math.sqrt(sum((w - m) ** 2 for w in werte) / (n - 1))
    unten = m - 1.645 * sd / math.sqrt(n)
    stufe = "A" if n >= EVIDENZ_MIN_N and unten > 0 else "B" if m > 0 else "C"
    text = {"A": "Evidenz A – früher belegt im Plus", "B": "Evidenz B – früher im Schnitt im Plus, nicht gesichert",
            "C": "Evidenz C – früher im Schnitt NICHT im Plus"}[stufe] + (" (nach Kosten)" if k > 0 else "")
    return {"stufe": stufe, "n": n, "mittel": m, "unten": unten, "kosten": k, "text": text, "quote": quote}


HALTEDAUER = {"5m": "ca. 1 Stunde", "15m": "ca. 2 Stunden", "30m": "ca. 4 Stunden", "60m": "ca. 1 Handelstag",
              "1d": "ca. 20 Handelstage"}
EBENE_NAME = {"5m": "5 Minuten", "15m": "15 Minuten", "30m": "30 Minuten", "60m": "60 Minuten", "1d": "Tag"}
STUFEN_REIHE = "ABC"


def stufe_erlaubt(stufe, mindest):
    """True, wenn stufe mindestens so gut ist wie mindest (A besser als B besser als C)."""
    return STUFEN_REIHE.index(stufe) <= STUFEN_REIHE.index(mindest if mindest in STUFEN_REIHE else "A")


def kosten_aus(einst, ebene):
    """Handelskosten je Trade aus den Einstellungen (None = Standardannahme)."""
    k = (einst or {}).get("kosten_tag" if ebene == "1d" else "kosten_intraday")
    return None if k is None else float(k)


def waechter(trigger, kz):
    """Trefferquote der letzten WAECHTER_N Trigger je Richtung gegen die Basisquote -> dict."""
    aus = {}
    for r in ("long", "short"):
        tr = [t for t in trigger if t["richtung"] == r and t["ergebnis"] is not None][-WAECHTER_N:]
        basis = (kz.get(f"{r}_alle") or {}).get("basis_quote")
        if len(tr) < 10 or basis is None:
            aus[r] = {"status": "zu wenige Trigger", "n": len(tr), "quote": None, "basis": basis}
            continue
        q = sum(1 for t in tr if t["ergebnis"] > 0) / len(tr)
        mittel = sum(t["ergebnis"] for t in tr) / len(tr)
        ok = q >= basis and mittel > 0
        aus[r] = {"status": "zuverlässig" if ok else "unzuverlässig", "n": len(tr), "quote": q, "mittel": float(mittel),
                  "basis": basis}
    return aus


# ---------------------------------------------------------------------------------------------------- Konfluenz
def _ende(datum_iso, ebene):
    """Ende einer Kerze als vergleichbarer Text (Tageskerzen: Tagesende)."""
    if ebene == "1d":
        return datum_iso[:10] + "T23:59"
    t = datetime.datetime.fromisoformat(datum_iso) + datetime.timedelta(minutes=MINUTEN[ebene])
    return t.strftime("%Y-%m-%dT%H:%M")


def konfluenz(ergebnisse, basis_ebene="5m"):
    """Gesamt-Trigger auf der 5-Minuten-Zeitachse aus den Zustaenden aller Ebenen (je zuletzt abgeschlossene Kerze).
    Tageszustand: der des VORTAGS (die Tageskerze von heute ist waehrend des Handels nicht abgeschlossen).
    -> dict mit Triggern, Kennzahlen (Ergebnis nach 1 Stunde und bis Schluss des naechsten Handelstags)."""
    import bisect
    b = ergebnisse[basis_ebene]
    ind = b["ind"]
    zeiten = [_ende(d, basis_ebene) for d in ind["datum"]]
    spalten = {}
    for eb, e in ergebnisse.items():
        enden = [_ende(d, eb) for d in e["ind"]["datum"]]
        if eb == "1d":
            enden = [d[:10] + "T00:00" for d in e["ind"]["datum"]]          # gilt erst ab dem Folgetag
            enden = [(datetime.date.fromisoformat(x[:10]) + datetime.timedelta(days=1)).isoformat() + "T00:00"
                     for x in enden]
        idx = [bisect.bisect_right(enden, z) - 1 for z in zeiten]
        spalten[eb] = np.array([e["zustand"][j] if j >= 0 else 0 for j in idx])
    buy = sum((v == 1).astype(int) for v in spalten.values())
    sho = sum((v == -1).astype(int) for v in spalten.values())
    ges = np.where((buy >= KONFLUENZ) & (sho == 0), 1, np.where((sho >= KONFLUENZ) & (buy == 0), -1, 0))
    o, c = ind["o"], ind["c"]
    n = ind["n"]
    tage = [d[:10] for d in ind["datum"]]
    trigger = []
    for i in range(1, n - 1):
        if ges[i] in (1, -1) and ges[i] != ges[i - 1]:
            sg = 1 if ges[i] == 1 else -1
            e = o[i + 1]
            h1 = c[min(n - 1, i + 12)] / e - 1 if i + 12 < n else None
            # bis Schluss des naechsten Handelstags (nur wenn dieser Tag vollstaendig vorliegt)
            naechster = next((t for t in tage[i:i + 400] if t > tage[i]), None)
            d1 = None
            if naechster and naechster < tage[-1]:
                j = max(k for k in range(i, min(n, i + 400)) if tage[k] == naechster)
                d1 = c[j] / e - 1
            trigger.append({"zeit": ind["datum"][i], "richtung": "long" if sg == 1 else "short",
                            "ebenen": {eb: ZUSTAENDE[int(v[i])] for eb, v in spalten.items()},
                            "ergebnis_1h": sg * h1 if h1 is not None else None,
                            "ergebnis_1d": sg * d1 if d1 is not None else None, "kurs": float(c[i])})
    kz = {}
    for r in ("long", "short"):
        for k in ("ergebnis_1h", "ergebnis_1d"):
            e = [t[k] for t in trigger if t["richtung"] == r and t[k] is not None]
            kz[f"{r}_{k}"] = {"n": len(e), "quote": (sum(1 for x in e if x > 0) / len(e)) if e else None,
                              "mittel": (sum(e) / len(e)) if e else None}
    return {"trigger": trigger, "kennzahlen": kz, "aktuell": {eb: ZUSTAENDE[int(v[-1])] for eb, v in spalten.items()},
            "gesamt": ZUSTAENDE[int(ges[-1])] if n else "ABWARTEN", "ab": ind["datum"][0] if n else None}


# ---------------------------------------------------------------------------------------------------- Ausgabe
def zusammenfassung(e, letzte=200):
    """JSON-faehige Zusammenfassung einer Ebene (fuer Speicher und Anzeige)."""
    ind = e["ind"]
    i = ind["n"] - 1
    g = e["gewichte"][-1] if e["gewichte"] else None
    nl, ns = e["namen"]
    ml, ms = e["M"]
    akt_l = [(nl[k], float(g["long"][k])) for k in np.nonzero(ml[i])[0]] if g else []
    akt_s = [(ns[k], float(g["short"][k])) for k in np.nonzero(ms[i])[0]] if g else []
    seit = i
    while seit > 0 and e["zustand"][seit - 1] == e["zustand"][i]:
        seit -= 1
    return {"ebene": e["ebene"], "zustand": ZUSTAENDE[int(e["zustand"][i])], "seit": ind["datum"][seit],
            "zeit": ind["datum"][i], "kurs": float(ind["c"][i]), "L": float(e["L"][i]), "S": float(e["S"][i]),
            "schwelle": [_zahl(g["schwelle"][0]), _zahl(g["schwelle"][1])] if g else None,
            "long_aktiv": sorted(akt_l, key=lambda x: -x[1]), "short_aktiv": sorted(akt_s, key=lambda x: -x[1]),
            "kennzahlen": e["kennzahlen"], "waechter": waechter(e["trigger"], e["kennzahlen"]),
            "beginn": e["beginn"], "kerzen_ab": ind["datum"][0], "horizont": HORIZONT_TEXT[e["ebene"]],
            "trigger": [_t_json(t) for t in e["trigger"][-letzte:]], "anzahl_trigger": len(e["trigger"]),
            "gewichte_stand": g["ab"] if g else None,
            "gewichte": ({"long": dict(zip(nl, map(float, g["long"]))), "short": dict(zip(ns, map(float, g["short"])))}
                         if g else None)}


def _zahl(x):
    return None if x is None or not math.isfinite(x) else round(float(x), 4)


def _t_json(t):
    return {"zeit": t["zeit"], "richtung": t["richtung"], "L": round(t["L"], 3), "S": round(t["S"], 3),
            "gruende": [(a, round(b, 3)) for a, b in t["gruende"]], "gegen": [(a, round(b, 3)) for a, b in t["gegen"]],
            "ergebnis": _zahl(t["ergebnis"]), "mfe": _zahl(t["mfe"]), "mae": _zahl(t["mae"]), "kurs": t["kurs"]}


# ---------------------------------------------------------------------------------------------------- Modell / Live
def modell(ergebnisse_je_index, konf_je_index, stand):
    """Backtest-Ergebnisse -> JSON-faehiges Modell (aktuelle Gewichte/Schwellen je Index und Ebene + Pruefergebnis)."""
    aus = {"stand": stand, "erstellt": datetime.date.today().isoformat(), "regeln": {
        "horizont": HORIZONT, "daempfung": DAEMPFUNG, "quantil": QUANTIL, "konfluenz": KONFLUENZ, "teilung": TEILUNG,
        "waechter_n": WAECHTER_N, "ohne": sorted(AUSSCHLUSS)}, "indizes": {}}
    for sym, erg in ergebnisse_je_index.items():
        aus["indizes"][sym] = {"ebenen": {eb: zusammenfassung(e) for eb, e in erg.items()},
                               "konfluenz": _konf_json(konf_je_index.get(sym))}
    return aus


def _konf_json(k):
    if not k:
        return None
    return {"kennzahlen": k["kennzahlen"], "aktuell": k["aktuell"], "gesamt": k["gesamt"], "ab": k["ab"],
            "trigger": [dict(t, ergebnis_1h=_zahl(t["ergebnis_1h"]), ergebnis_1d=_zahl(t["ergebnis_1d"]))
                        for t in k["trigger"][-200:]], "anzahl_trigger": len(k["trigger"])}


def live(kerzen, ebene, eb_modell, vix=None, fg=None):
    """Aktueller Zustand einer Ebene mit den gespeicherten Gewichten/Schwellen (kein Neuschaetzen) -> dict."""
    if not eb_modell or not eb_modell.get("gewichte") or len(kerzen) < 260:
        return {"ebene": ebene, "zustand": "ABWARTEN", "fehler": "keine Daten oder kein Modell"}
    ind = T.indikatoren(kerzen)
    if vix:
        T.vix_ausrichten(ind, vix)
    s = T.setups(ind)
    nl, ml, ns, ms = signal_matrix(ind, s, fg)
    wl = np.array([eb_modell["gewichte"]["long"].get(x, 0.0) for x in nl])
    ws = np.array([eb_modell["gewichte"]["short"].get(x, 0.0) for x in ns])
    tl, ts = (x if x is not None else np.inf for x in eb_modell["schwelle"])
    L, S = ml @ wl, ms @ ws
    z = np.array([zustand(a, b, tl, ts) for a, b in zip(L, S)])
    i = ind["n"] - 1
    seit = i
    while seit > 0 and z[seit - 1] == z[i]:
        seit -= 1
    return {"ebene": ebene, "zustand": ZUSTAENDE[int(z[i])], "seit": ind["datum"][seit], "zeit": ind["datum"][i],
            "kurs": float(ind["c"][i]), "L": float(L[i]), "S": float(S[i]), "schwelle": [_zahl(tl), _zahl(ts)],
            "long_aktiv": sorted([(nl[k], float(wl[k])) for k in np.nonzero(ml[i])[0]], key=lambda x: -x[1]),
            "short_aktiv": sorted([(ns[k], float(ws[k])) for k in np.nonzero(ms[i])[0]], key=lambda x: -x[1]),
            "zustaende": [(ind["datum"][j], ZUSTAENDE[int(z[j])]) for j in range(max(0, i - 300), i + 1)]}


def gesamt(live_je_ebene):
    """Gesamt-Trigger aus den aktuellen Zustaenden der Ebenen."""
    z = [v.get("zustand") for v in live_je_ebene.values()]
    b, s = z.count("BUY"), z.count("SHORT")
    if b >= KONFLUENZ and s == 0:
        return "BUY", b
    if s >= KONFLUENZ and b == 0:
        return "SHORT", s
    return ("UNEINHEITLICH" if b and s else "ABWARTEN"), max(b, s)


def paket_modell():
    """Mitgeliefertes Trigger-Modell (ti_modelle/trigger_modell.json), falls im Speicher noch keins liegt."""
    import json
    import os
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle", "trigger_modell.json"),
                  encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def fg_reihe(datum, fg_verlauf):
    """CNN-Fear-&-Greed-Werte auf die Tageskerzen ausrichten (NaN vor Beginn der belastbaren Reihe)."""
    werte = {d.isoformat() if hasattr(d, "isoformat") else str(d)[:10]: v for d, v in fg_verlauf or []}
    return np.array([werte.get(d[:10], np.nan) for d in datum], float)


def kerzen_je_ebene(symbol, minuten_hist, tages_kerzen, get, jetzt):
    """Kerzen fuer alle Ebenen: HistData-Minuten (Historie) + Yahoo (juengste Tage); Tag: Yahoo-Tageskerzen."""
    import ti_intraday as I
    aus = {}
    for eb in ("5m", "15m", "30m", "60m"):
        hist = I.zusammenfassen(minuten_hist, symbol, MINUTEN[eb], jetzt) if minuten_hist else []
        aus[eb] = I.verbinden(hist, I.yahoo_intraday(symbol, eb, get, jetzt) if get else [])
    aus["1d"] = tages_kerzen
    return aus


def alles(symbol, kerzen, vix=None, fg_verlauf=None, fortschritt=None):
    """Backtest aller Ebenen + Konfluenz fuer einen Index -> (ergebnisse, konfluenz)."""
    erg = {}
    for eb in EBENEN:
        k = kerzen.get(eb) or []
        if len(k) < 2 * WARMUP_KERZEN[eb] // 3:
            continue
        if fortschritt:
            fortschritt(symbol, eb, len(k))
        fg = fg_reihe([x[0] for x in k], fg_verlauf) if eb == "1d" and fg_verlauf else None
        erg[eb] = backtest(k, eb, vix=vix if eb == "1d" else None, fg=fg)
    konf = konfluenz(erg) if "5m" in erg else None
    return erg, konf


def markdown(m):
    def p(x):
        return "–" if x is None else f"{x * 100:+.2f} %"

    def q(x):
        return "–" if x is None else f"{round(x * 100)} %"
    z = ["# Trading Intelligence – BUY/SHORT-Trigger (5/15/30/60 Minuten, Tag)\n",
         f"Erstellt am {m['erstellt']}. Walk-Forward: Gewichte und Schwellen monatlich nur aus der Vergangenheit; jeder "
         f"Trigger ist damit „out of sample“. Ab {TEILUNG} zusätzlich getrennt. Intraday-Historie: HistData.com "
         "(Minutendaten, CFD/Indikation, ab 11/2010) + Yahoo für die jüngsten Tage; Tag: Yahoo (Index) ab 1990. "
         "Ergebnis je Trigger: Rendite ab der nächsten Kerze bis zum Schluss nach dem Horizont, ohne Kosten.\n"]
    for sym, d in m["indizes"].items():
        z.append(f"## {sym}\n")
        z.append("| Ebene | Horizont | Daten ab | Trigger | Long: n / Treffer / Ø (Basis) | Short: n / Treffer / Ø (Basis) "
                 "| ab 2019 Long | ab 2019 Short | Wächter L/S |\n|---|---|---|---|---|---|---|---|---|")
        for eb, e in d["ebenen"].items():
            k = e["kennzahlen"]

            def zelle(x):
                return f"{x['n']} / {q(x['quote'])} / {p(x['mittel'])} ({q(x['basis_quote'])}, {p(x['basis_mittel'])})"
            w = e["waechter"]
            z.append(f"| {eb} | {e['horizont']} | {e['kerzen_ab'][:10]} | {e['anzahl_trigger']} | {zelle(k['long_alle'])} | "
                     f"{zelle(k['short_alle'])} | {zelle(k['long_ab_teilung'])} | {zelle(k['short_ab_teilung'])} | "
                     f"{w['long']['status']} / {w['short']['status']} |")
        kf = d.get("konfluenz")
        if kf:
            kk = kf["kennzahlen"]
            z.append(f"\n**Gesamt-Trigger (mind. {KONFLUENZ} Ebenen gleichgerichtet, ab {kf['ab'][:10]}):** "
                     f"{kf['anzahl_trigger']} Trigger · Long nach 1 Std.: {kk['long_ergebnis_1h']['n']} / "
                     f"{q(kk['long_ergebnis_1h']['quote'])} / {p(kk['long_ergebnis_1h']['mittel'])}; bis Schluss "
                     f"nächster Tag: {q(kk['long_ergebnis_1d']['quote'])} / {p(kk['long_ergebnis_1d']['mittel'])} · "
                     f"Short nach 1 Std.: {kk['short_ergebnis_1h']['n']} / {q(kk['short_ergebnis_1h']['quote'])} / "
                     f"{p(kk['short_ergebnis_1h']['mittel'])}; nächster Tag: {q(kk['short_ergebnis_1d']['quote'])} / "
                     f"{p(kk['short_ergebnis_1d']['mittel'])}\n")
    z.append("Trefferquote = Anteil der Trigger mit positivem Ergebnis in Signalrichtung; Basis = jede Kerze derselben "
             "Zeit in derselben Richtung. Keine Anlageberatung.")
    return "\n".join(z) + "\n"


def main(argv=None):
    """python ti_trigger.py --state <State-Repo> --cache <HistData-Ordner> -> ti_modelle/trigger_modell.json + Bericht"""
    import argparse
    import json
    import os

    import requests

    import antizyklisch as AZ
    import ti_daten as TD
    import ti_intraday as I
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--aus", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle",
                                                  "trigger_modell.json"))
    a = ap.parse_args(argv)
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    se = requests.Session()
    with open(os.path.join(a.state, "state", "markt", "sentiment.json"), encoding="utf-8") as f:
        fv, _ = AZ.fg_verlauf(json.load(f))
    fv = [(d, v) for d, v in fv if d >= (AZ.belastbar_ab(fv) or d)]
    vix = TD.kerzen_abrufen("^VIX", requests.get, jetzt).get("kerzen")
    erg, konf = {}, {}
    for sym in I.INDIZES:
        minuten = I.histdata_laden(se, sym, jetzt, a.cache)
        tag = TD.kerzen_abrufen(sym, requests.get, jetzt).get("kerzen")
        k = kerzen_je_ebene(sym, minuten, tag, requests.get, jetzt)
        erg[sym], konf[sym] = alles(sym, k, vix, fv, lambda s, e, n: print(s, e, n, flush=True))
    m = modell(erg, konf, jetzt.isoformat(timespec="seconds"))
    with open(a.aus, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, default=float)
    print(markdown(m))
    return m


if __name__ == "__main__":
    main()
