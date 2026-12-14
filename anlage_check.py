"""Anlage-Check: eine Anlage (wikifolio, ETF, Aktie ...) aus ihrer echten Kursreihe pruefen und nach einer
festen Mehrfach-Methodik mit Ampeln bewerten - reine Rechenlogik ohne Streamlit (Tests: test_anlage_check.py).

Datenquelle: Tagesschlusskurse von ls-tc.de ueber den Kursdienst der App - hier wird nichts geschaetzt oder
erfunden. Was aus der Kursreihe nicht ableitbar ist (Bestaende, Trades, Gebuehren), bewertet der Check nicht.

Ablauf
  1. kennzahlen(reihe)            Rendite, Risiko, Effizienz, Konstanz, Erholung, Trend, Datenbasis
  2. vergleich(reihe, basis)      gemeinsamer Zeitraum: Korrelation, Beta, Verhalten in schwachen Phasen
  3. beimischung(reihe, basis)    Mischung (taeglich auf den Anteil zurueckgesetzt) 0-50 %: Wirkung auf das Paket
  4. bewerten(k, v, b)            Ampel je Kriterium -> je Bereich -> Gesamturteil (Methodik siehe KRITERIEN)
  5. mein_ergebnis(...)           optional: eigener Einstieg (Kaufdatum/-kurs) - Gewinn und Vergleich

Die Grenzen der Ampeln sind offen dokumentierte Faustregeln fuer langfristige Anlagen, keine Anlageberatung und
kein Kauf- oder Verkaufssignal.
"""
import datetime
import math
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
RISIKOFREI = 0.02          # risikofreier Zins p. a. (wie risiko_kennzahlen.RISIKOFREI)
HANDELSTAGE = 252
MIN_PUNKTE = 30            # darunter keine Auswertung
MIN_TAGE_PA = 365          # Renditen p. a. erst ab einem Jahr Historie (kuerzer: hochgerechnet waere irrefuehrend)
MIN_GEMEINSAM = 60         # gemeinsame Handelstage fuer Korrelation/Beimischung
MIN_WOCHEN = 8             # Wochenrenditen fuer die Wochen-Korrelation (sonst Tagesrenditen)
ANKER = 0.08               # langfristiger Renditeanker p. a. (wie analyse.ANKER / Portfolio-Planer)
ANKER_VOLA = 0.20          # Schwankung, wenn keine Tagesdaten vorliegen
GLAUBW_JAHRE = 3.0         # Prognose: Gewicht der eigenen Rendite = Jahre / (Jahre + 3)
PROGNOSE_PFADE = 500       # Simulation des max. Verlusts (fester Startwert -> immer gleiches Ergebnis)
ANTEILE = (0, 10, 20, 30, 40, 50)
BEIMISCHUNG_REFERENZ = 20  # Anteil, an dem die Passung bewertet wird

GRUEN, GELB, ROT, GRAU = "gruen", "gelb", "rot", "grau"
SYMBOL = {GRUEN: "🟢", GELB: "🟡", ROT: "🔴", GRAU: "⚪"}
PUNKTE = {GRUEN: 100, GELB: 50, ROT: 0}
URTEIL = {GRUEN: "Robust", GELB: "Mit Einschränkungen", ROT: "Kritisch", GRAU: "Nicht bewertbar"}


# ------------------------------------------------------------------------------------------ Kursreihe
def reihe_aus_roh(roh):
    """[(ts_ms, kurs), ...] der Kursquelle -> [(datum, kurs)] aufsteigend, ein Kurs je Tag (der letzte),
    nur positive Kurse."""
    je_tag = {}
    for p in roh or []:
        try:
            ts, k = p[0], float(p[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not (k > 0 and math.isfinite(k)):
            continue
        try:
            tag = datetime.datetime.fromtimestamp(float(ts) / 1000, BERLIN).date()
        except (TypeError, ValueError, OverflowError, OSError):
            continue
        je_tag[tag] = k
    return sorted(je_tag.items())


def _ab(reihe, tage):
    grenze = reihe[-1][0] - datetime.timedelta(days=tage)
    return [p for p in reihe if p[0] >= grenze]


def _kurs_am(reihe, tag, toleranz=10):
    """Letzter Kurs am oder vor dem Tag (hoechstens toleranz Tage alt), sonst None."""
    vorher = [p for p in reihe if p[0] <= tag]
    if not vorher or (tag - vorher[-1][0]).days > toleranz:
        return None
    return vorher[-1][1]


def _veraenderung(reihe, tage):
    alt = _kurs_am(reihe, reihe[-1][0] - datetime.timedelta(days=tage))
    return None if alt is None else (reihe[-1][1] / alt - 1) * 100


def _log_renditen(werte):
    return [math.log(werte[i] / werte[i - 1]) for i in range(1, len(werte))]


def _std(r):
    if len(r) < 2:
        return None
    m = sum(r) / len(r)
    return (sum((x - m) ** 2 for x in r) / (len(r) - 1)) ** 0.5


def _vola(werte):
    r = _log_renditen(werte)
    s = _std(r) if len(r) > 20 else None
    return None if s is None else s * math.sqrt(HANDELSTAGE)


def _abwaerts(werte):
    r = _log_renditen(werte)
    if len(r) <= 20:
        return None
    return (sum(min(x, 0.0) ** 2 for x in r) / len(r)) ** 0.5 * math.sqrt(HANDELSTAGE)


def _cagr(reihe):
    tage = (reihe[-1][0] - reihe[0][0]).days
    if tage < MIN_TAGE_PA or reihe[0][1] <= 0:
        return None
    return (reihe[-1][1] / reihe[0][1]) ** (365.25 / tage) - 1


def drawdowns(reihe):
    """-> (max. Rueckgang %, laengste Phase unter einem alten Hoch in Kalendertagen - auch eine noch laufende,
    Tage seit dem letzten Hoch, Abstand zum Hoch %)."""
    hoch, hoch_tag, mdd, laengste = 0.0, reihe[0][0], 0.0, 0
    for d, k in reihe:
        if k >= hoch:
            laengste = max(laengste, (d - hoch_tag).days)
            hoch, hoch_tag = k, d
        else:
            mdd = min(mdd, k / hoch - 1)
    letzt_tag, letzt = reihe[-1]
    laufend = (letzt_tag - hoch_tag).days
    return mdd * 100, max(laengste, laufend), laufend, (letzt / hoch - 1) * 100


def monatsrenditen(reihe):
    """-> [((jahr, monat), rendite %)] aus dem letzten Kurs je Monat (der erste Monat dient als Basis)."""
    ende = {}
    for d, k in reihe:
        ende[(d.year, d.month)] = k
    monate = sorted(ende)
    return [(monate[i], (ende[monate[i]] / ende[monate[i - 1]] - 1) * 100) for i in range(1, len(monate))]


def _rollierend_12m(reihe):
    """Anteil der 12-Monats-Zeitraeume (Monatsenden) mit Plus in % - None unter 6 Zeitraeumen."""
    ende = {}
    for d, k in reihe:
        ende[(d.year, d.month)] = k
    werte = [ende[m] for m in sorted(ende)]
    r = [werte[i] / werte[i - 12] - 1 for i in range(12, len(werte))]
    return None if len(r) < 6 else 100.0 * sum(1 for x in r if x > 0) / len(r)


def _beste3_anteil(monate):
    """Anteil (%) des Gesamtzuwachses (logarithmisch), den die drei besten Monate liefern. > 100 = ohne sie
    laege die Anlage im Minus. None, wenn die Anlage insgesamt nicht gestiegen ist oder < 6 Monate."""
    if len(monate) < 6:
        return None
    logs = [math.log(1 + r / 100) for _, r in monate if r > -100]
    gesamt = sum(logs)
    if gesamt <= 0:
        return None
    return 100.0 * sum(sorted(logs, reverse=True)[:3]) / gesamt


def _q(z, n):
    return None if z is None or not math.isfinite(z) or n is None or n == 0 else z / n


def _r(x, n=2):
    return None if x is None or not math.isfinite(x) else round(x, n)


def kennzahlen(reihe):
    """reihe: [(datum, kurs)] aufsteigend -> Kennzahlen (Prozentwerte in %), {} bei zu kurzer Historie."""
    reihe = [(d, float(k)) for d, k in reihe if k and k > 0]
    if len(reihe) < MIN_PUNKTE:
        return {}
    werte = [k for _, k in reihe]
    j1 = _ab(reihe, 365)
    tage = (reihe[-1][0] - reihe[0][0]).days
    cagr = _cagr(reihe)
    vola = _vola(werte)
    vola1 = _vola([k for _, k in j1])
    abw = _abwaerts(werte)
    mdd, laengste, unter_hoch, dd_akt = drawdowns(reihe)
    monate = monatsrenditen(reihe)
    mr = [r for _, r in monate]
    sma = sum(werte[-200:]) / 200 if len(werte) >= 200 else None
    ueber = None if cagr is None else cagr - RISIKOFREI
    return {
        "start": reihe[0][0], "ende": reihe[-1][0], "kurs": reihe[-1][1], "punkte": len(reihe),
        "jahre": _r(tage / 365.25), "tage": tage,
        "perf_gesamt": _r((werte[-1] / werte[0] - 1) * 100, 1),
        "rendite_pa": _r(None if cagr is None else cagr * 100, 1),
        "perf_1m": _r(_veraenderung(reihe, 30), 1), "perf_3m": _r(_veraenderung(reihe, 91), 1),
        "perf_6m": _r(_veraenderung(reihe, 182), 1), "perf_1j": _r(_veraenderung(reihe, 365), 1),
        "vola": _r(None if vola is None else vola * 100, 1),
        "vola1j": _r(None if vola1 is None else vola1 * 100, 1),
        "maxdd": _r(mdd, 1), "dd_akt": _r(dd_akt, 1),
        "tage_unter_hoch": unter_hoch, "laengste_erholung": laengste,
        "sharpe": _r(_q(ueber, vola)), "sortino": _r(_q(ueber, abw)),
        "abwaerts": _r(None if abw is None else abw * 100, 1),
        "calmar": _r(_q(cagr, abs(mdd) / 100 if mdd else None)),
        "gewinnmonate": _r(100.0 * sum(1 for r in mr if r > 0) / len(mr), 0) if len(mr) >= 6 else None,
        "bester_monat": _r(max(mr), 1) if len(mr) >= 6 else None,
        "schlechtester_monat": _r(min(mr), 1) if len(mr) >= 6 else None,
        "beste3_anteil": _r(_beste3_anteil(monate), 0),
        "roll12_positiv": _r(_rollierend_12m(reihe), 0),
        "sma200": _r((werte[-1] / sma - 1) * 100, 1) if sma else None,
        "monate": monate,
    }


# ------------------------------------------------------------------------------------------ Vergleich
def gemeinsam(a, b):
    """Beide Reihen auf die gemeinsamen Handelstage -> (tage, kurse_a, kurse_b)."""
    db = dict(b)
    tage = [d for d, _ in a if d in db]
    da = dict(a)
    return tage, [da[d] for d in tage], [db[d] for d in tage]


def _korrelation(x, y, min_n=20):
    if len(x) < min_n:
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((p - mx) * (q - my) for p, q in zip(x, y))
    sx = sum((p - mx) ** 2 for p in x) ** 0.5
    sy = sum((q - my) ** 2 for q in y) ** 0.5
    return None if not sx or not sy else sxy / (sx * sy)


def vergleich(reihe, basis, fenster=63):
    """Anlage gegen Vergleichswert im gemeinsamen Zeitraum -> dict oder {} (zu wenig gemeinsame Tage).
    korrelation/beta aus Tagesrenditen; schwach_*: mittlere Tagesrendite beider an den 10 % schwaechsten Tagen
    des Vergleichswerts (faellt die Anlage mit?); rollierend: [(datum, Korrelation ueber fenster Tage)]."""
    tage, ka, kb = gemeinsam(reihe, basis)
    if len(tage) < MIN_GEMEINSAM:
        return {}
    ra, rb = _log_renditen(ka), _log_renditen(kb)
    kor = _korrelation(ra, rb)
    var_b = _std(rb)
    beta = None
    if var_b:
        mb, ma = sum(rb) / len(rb), sum(ra) / len(ra)
        cov = sum((p - ma) * (q - mb) for p, q in zip(ra, rb)) / (len(rb) - 1)
        beta = cov / var_b ** 2
    # Wochenrenditen: robuster bei zeitversetzten Maerkten (z. B. US-Aktien im Depot, Kursfeststellung am
    # Abend) - an einzelnen Tagen laufen die Reihen sonst scheinbar unabhaengig
    woche = {}
    for i, d in enumerate(tage):
        woche[d.isocalendar()[:2]] = i
    idx = [woche[w] for w in sorted(woche)]
    wa = _log_renditen([ka[i] for i in idx])
    wb = _log_renditen([kb[i] for i in idx])
    kor_w = _korrelation(wa, wb, MIN_WOCHEN)
    beta_w = None
    sb = _std(wb) if len(wb) >= MIN_WOCHEN else None
    if sb:
        mb, ma = sum(wb) / len(wb), sum(wa) / len(wa)
        beta_w = sum((p - ma) * (q - mb) for p, q in zip(wa, wb)) / (len(wb) - 1) / sb ** 2
    n = max(1, len(rb) // 10)
    schwach = sorted(range(len(rb)), key=lambda i: rb[i])[:n]
    roll = []
    for i in range(fenster, len(ra) + 1, 5):
        k = _korrelation(ra[i - fenster:i], rb[i - fenster:i])
        if k is not None:
            roll.append((tage[i], round(k, 3)))
    return {
        "von": tage[0], "bis": tage[-1], "tage": len(tage),
        "korrelation": _r(kor_w if kor_w is not None else kor),
        "beta": _r(beta_w if beta_w is not None else beta),
        "korrelation_basis": "Wochen" if kor_w is not None else "Tage", "wochen": len(wa),
        "korrelation_tag": _r(kor), "beta_tag": _r(beta), "korrelation_woche": _r(kor_w), "beta_woche": _r(beta_w),
        "schwach_anlage": _r(100 * (math.exp(sum(ra[i] for i in schwach) / n) - 1), 2),
        "schwach_basis": _r(100 * (math.exp(sum(rb[i] for i in schwach) / n) - 1), 2),
        "normiert": [(d, 100 * x / ka[0], 100 * y / kb[0]) for d, x, y in zip(tage, ka, kb)],
        "rollierend": roll,
    }


# ------------------------------------------------------------------------------------------ grosse Indizes
INDEX_GRUEN, INDEX_GELB = 0.0, -3.0   # Vorsprung in Prozentpunkten (p. a. ab 1 Jahr, sonst gesamt)


def _index_ampel(vorsprung):
    if vorsprung is None:
        return GRAU
    return GRUEN if vorsprung >= INDEX_GRUEN else (GELB if vorsprung >= INDEX_GELB else ROT)


def index_vergleich(reihe, indizes, erst=None):
    """Anlage gegen mehrere grosse Indizes {Name: Kursreihe}. Je Index:
      - gemeinsamer Zeitraum der Boersenkurse: Rendite beider, Vorsprung, max. Verlust beider, Schwankung des
        Index, Korrelation/Beta (Wochenbasis, wie vergleich());
      - seit Erstellung (wenn erst gegeben und der Index so weit zurueckreicht): Rendite des Index ab dem
        Erstellungstag - Vorsprung p. a. ab 1 Jahr, sonst gesamt.
    Bewertet wird der Vorsprung seit Erstellung, sonst der im gemeinsamen Zeitraum.
    -> {"zeilen": [...], "vorsprung": Mittel, "geschlagen": n, "anzahl": n, "start", "anlage": Kurve} oder {}."""
    erst = erst or {}
    zeilen = []
    ende = reihe[-1][0] if reihe else None
    for name, ir in (indizes or {}).items():
        if not reihe or not ir:
            continue
        z = {"name": name}
        tage, ka, kb = gemeinsam(reihe, ir)
        if len(tage) >= MIN_PUNKTE:
            v = vergleich(reihe, ir)
            vi = _vola(kb)
            z.update({"von": tage[0], "bis": tage[-1], "perf_anlage": _r((ka[-1] / ka[0] - 1) * 100, 1),
                      "perf_index": _r((kb[-1] / kb[0] - 1) * 100, 1),
                      "maxdd_anlage": _r(drawdowns(list(zip(tage, ka)))[0], 1),
                      "maxdd_index": _r(drawdowns(list(zip(tage, kb)))[0], 1),
                      "vola_index": _r(None if vi is None else vi * 100, 1),
                      "korrelation": v.get("korrelation"), "beta": v.get("beta")})
            z["vorsprung_zeitraum"] = _r(z["perf_anlage"] - z["perf_index"], 1)
        i0 = _kurs_am(ir, erst["datum"]) if erst.get("datum") else None
        i1 = _kurs_am(ir, ende)
        if i0 and i1:
            perf_i = (i1 / i0 - 1) * 100
            z["perf_index_erst"] = _r(perf_i, 1)
            z["pa_index_erst"] = _r(((i1 / i0) ** (365.25 / erst["tage"]) - 1) * 100, 1) \
                if erst.get("pa") is not None else None
            if z["pa_index_erst"] is not None:
                z["vorsprung"], z["basis"] = _r(erst["pa"] - z["pa_index_erst"], 1), "seit Erstellung p. a."
                z["anlage_erst"], z["index_erst"] = erst["pa"], z["pa_index_erst"]
            else:
                z["vorsprung"], z["basis"] = _r(erst["perf"] - perf_i, 1), "seit Erstellung"
                z["anlage_erst"], z["index_erst"] = erst["perf"], z["perf_index_erst"]
        elif z.get("vorsprung_zeitraum") is not None:
            z["vorsprung"], z["basis"] = z["vorsprung_zeitraum"], "gemeinsamer Zeitraum"
        else:
            continue
        z["ampel"] = _index_ampel(z["vorsprung"])
        zeilen.append(z)
    if not zeilen:
        return {}
    # Kurven fuer den Chart (Start = 100): ab Erstellung, wenn bekannt, sonst ab Beginn der Kursreihe
    start = erst["datum"] if erst.get("datum") and all("perf_index_erst" in z for z in zeilen) else reihe[0][0]
    if start < reihe[0][0]:
        anlage = [(start, 100.0)] + [(d, 100.0 * k / erst["start"]) for d, k in reihe]
    else:
        anlage = [(d, 100.0 * k / reihe[0][1]) for d, k in reihe]
    for z in zeilen:
        ir = indizes[z["name"]]
        i0 = _kurs_am(ir, start)
        z["kurve"] = [(d, 100.0 * k / i0) for d, k in ir if start <= d <= ende] if i0 else []
    vs = [z["vorsprung"] for z in zeilen]
    return {"zeilen": zeilen, "vorsprung": _r(sum(vs) / len(vs), 1), "geschlagen": sum(1 for x in vs if x >= 0),
            "anzahl": len(vs), "start": start, "anlage": anlage}


def _mischreihe(tage, ka, kb, anteil):
    """Paket aus Basis (1-anteil) und Anlage (anteil), taeglich auf die Gewichte zurueckgesetzt."""
    w = anteil / 100.0
    wert, aus = 100.0, [(tage[0], 100.0)]
    for i in range(1, len(tage)):
        r = w * (ka[i] / ka[i - 1] - 1) + (1 - w) * (kb[i] / kb[i - 1] - 1)
        wert *= 1 + r
        aus.append((tage[i], wert))
    return aus


def beimischung(reihe, basis, anteile=ANTEILE):
    """Historische Wirkung einer Beimischung: je Anteil {anteil, rendite_pa (oder perf_gesamt bei < 1 Jahr),
    vola, maxdd, sharpe} - [] bei zu wenig gemeinsamen Tagen. Annahme: taegliche Rueckfuehrung auf den Anteil,
    ohne Kosten und Steuern (Modell)."""
    tage, ka, kb = gemeinsam(reihe, basis)
    if len(tage) < MIN_GEMEINSAM:
        return []
    aus = []
    for a in anteile:
        m = _mischreihe(tage, ka, kb, a)
        werte = [k for _, k in m]
        cagr = _cagr(m)
        vola = _vola(werte)
        mdd = drawdowns(m)[0]
        ueber = None if cagr is None else cagr - RISIKOFREI
        aus.append({"anteil": a, "rendite_pa": _r(None if cagr is None else cagr * 100, 1),
                    "perf_gesamt": _r((werte[-1] / werte[0] - 1) * 100, 1),
                    "vola": _r(None if vola is None else vola * 100, 1), "maxdd": _r(mdd, 1),
                    "sharpe": _r(_q(ueber, vola))})
    return aus


def beimischung_effekt(zeilen, anteil=BEIMISCHUNG_REFERENZ):
    """Veraenderung gegenueber 0 % beim Referenzanteil -> {"maxdd": Prozentpunkte (+ = weniger Verlust),
    "sharpe": Differenz, "vola": Prozentpunkte (+ = mehr Schwankung)} oder {}."""
    null = next((z for z in zeilen if z["anteil"] == 0), None)
    mit = next((z for z in zeilen if z["anteil"] == anteil), None)
    if not null or not mit:
        return {}

    def diff(f):
        return None if mit[f] is None or null[f] is None else round(mit[f] - null[f], 2)
    return {"maxdd": diff("maxdd"), "sharpe": diff("sharpe"), "vola": diff("vola")}


# ------------------------------------------------------------------------------------------ Seit Erstellung
def seit_erstellung(reihe, datum, startindex=100.0):
    """Wertentwicklung seit der Erstellung (wikifolios starten bei Indexstand 100) bis zum letzten Kurs - auch
    wenn die Kursreihe der Boerse erst spaeter beginnt (Erstemission). -> dict oder {}.
    Nur Rendite und Dauer - Schwankung und Verluste davor sind aus einem einzelnen Startwert nicht ableitbar."""
    try:
        startindex = float(startindex)
    except (TypeError, ValueError):
        return {}
    if not reihe or not datum or startindex <= 0 or datum >= reihe[-1][0]:
        return {}
    tage = (reihe[-1][0] - datum).days
    faktor = reihe[-1][1] / startindex
    # 1 Jahr: Liegt der Tag vor 12 Monaten zwischen Erstellung und erstem Boersenkurs, wird der Stand dort
    # geometrisch zwischen Startwert und erstem Kurs geschaetzt (gleichmaessiges Wachstum angenommen).
    vor_1j, perf_1j = reihe[-1][0] - datetime.timedelta(days=365), None
    if datum < vor_1j < reihe[0][0]:
        anteil = (vor_1j - datum).days / (reihe[0][0] - datum).days
        perf_1j = _r((reihe[-1][1] / (startindex * (reihe[0][1] / startindex) ** anteil) - 1) * 100, 1)
    return {"datum": datum, "start": startindex, "tage": tage, "jahre": _r(tage / 365.25),
            "perf": _r((faktor - 1) * 100, 1),
            "pa": _r((faktor ** (365.25 / tage) - 1) * 100, 1) if tage >= MIN_TAGE_PA else None,
            "perf_1j": perf_1j, "vor_reihe": datum < reihe[0][0]}


# ------------------------------------------------------------------------------------------ Prognose
def _phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


Z90 = 1.2815515655446004     # 10-%-/90-%-Quantil der Normalverteilung
Z_MONAT = 1.3829941271006392  # 1/12-Quantil: schlechtester von 12 Monaten im Erwartungswert (Naeherung)


def prognose(k, reihe, erst=None, pfade=PROGNOSE_PFADE):
    """Modell-Prognose fuer kurze Historien - transparent und ohne Zufall im Ergebnis:
      Wachstum (log, p. a.) g = w * eigene Rendite + (1 - w) * Anker 8 %,  w = Jahre / (Jahre + 3)
        (eigene Rendite seit Erstellung, sonst seit Beginn der Kursreihe; je laenger die Historie, desto mehr
        zaehlt sie - kurze Hoehenfluege werden Richtung Marktschnitt gedaempft),
      Schwankung sigma = gemessene Tagesschwankung p. a. (ohne Tagesdaten 20 %),
      Kursverlauf lognormal: Median exp(g t), 10/90-%-Spanne exp(g t -/+ 1,28 sigma sqrt(t)),
      Verlustwahrscheinlichkeit Phi(-g sqrt(t) / sigma), max. Verlust im naechsten Jahr aus 500 simulierten
      Jahrespfaden (fester Startwert). -> dict oder {} (zu wenig Daten)."""
    if not k or not reihe:
        return {}
    sigma = (k.get("vola") or 0) / 100.0
    sigma_quelle = "gemessen"
    if not sigma > 0:
        sigma, sigma_quelle = ANKER_VOLA, "Annahme"
    if erst and erst.get("perf") is not None and (erst.get("tage") or 0) >= 91:
        jahre_info = erst["tage"] / 365.25
        g_eigen = math.log(1 + erst["perf"] / 100.0) / jahre_info
        basis = "seit Erstellung"
    elif (k.get("tage") or 0) >= 60 and k.get("perf_gesamt") is not None:
        jahre_info = k["tage"] / 365.25
        g_eigen = math.log(1 + k["perf_gesamt"] / 100.0) / jahre_info
        basis = "seit Beginn der Kursreihe"
    else:
        return {}
    w = jahre_info / (jahre_info + GLAUBW_JAHRE)
    g = w * g_eigen + (1 - w) * math.log(1 + ANKER)
    mu = g + sigma ** 2 / 2                         # erwartete (arithmetische) Rendite p. a., log-Naeherung

    def spanne(t):
        return {"jahre": t, "median": _r((math.exp(g * t) - 1) * 100, 1),
                "p10": _r((math.exp(g * t - Z90 * sigma * math.sqrt(t)) - 1) * 100, 1),
                "p90": _r((math.exp(g * t + Z90 * sigma * math.sqrt(t)) - 1) * 100, 1),
                "verlust_wkt": _r(100 * _phi(-g * math.sqrt(t) / sigma), 0)}

    import random
    rnd = random.Random(20261213)
    dt, mdds = 1 / HANDELSTAGE, []
    for _ in range(pfade):
        x, hoch, mdd = 0.0, 0.0, 0.0
        for _t in range(HANDELSTAGE):
            x += g * dt + sigma * math.sqrt(dt) * rnd.gauss(0, 1)
            hoch = max(hoch, x)
            mdd = min(mdd, x - hoch)
        mdds.append(math.exp(mdd) - 1)
    mdds.sort()
    mdd_median, mdd_p10 = mdds[len(mdds) // 2] * 100, mdds[len(mdds) // 10] * 100
    sm = sigma / math.sqrt(12)
    kurs = reihe[-1][1]
    pfad = [(m, kurs * math.exp(g * m / 12), kurs * math.exp(g * m / 12 - Z90 * sigma * math.sqrt(m / 12)),
             kurs * math.exp(g * m / 12 + Z90 * sigma * math.sqrt(m / 12))) for m in range(0, 37)]
    rendite = (math.exp(g) - 1) * 100
    return {
        "basis": basis, "jahre_info": _r(jahre_info), "gewicht": _r(w * 100, 0), "eigen_pa": _r((math.exp(g_eigen) - 1) * 100, 1),
        "anker_pa": ANKER * 100, "rendite_pa": _r(rendite, 1), "sigma": _r(sigma * 100, 1), "sigma_quelle": sigma_quelle,
        "horizonte": [spanne(1), spanne(3), spanne(5)], "maxdd_median": _r(mdd_median, 1), "maxdd_p10": _r(mdd_p10, 1),
        "stand": reihe[-1][0], "kurs": kurs, "pfad": pfad,
        # Werte fuer die Kriterien, die die kurze Kursreihe noch nicht liefert
        "kriterien": {
            "rendite_pa": _r(rendite, 1), "perf_1j": _r(rendite, 1),
            "sharpe": _r((mu - RISIKOFREI) / sigma), "sortino": _r((mu - RISIKOFREI) / (sigma / math.sqrt(2))),
            "calmar": _r((rendite / 100) / abs(mdd_median / 100)) if mdd_median else None,
            "gewinnmonate": _r(100 * _phi((g / 12) / sm), 0),
            "schlechtester_monat": _r((math.exp(g / 12 - Z_MONAT * sm) - 1) * 100, 1),
            "roll12_positiv": _r(100 - 100 * _phi(-g / sigma), 0),
            "maxdd": _r(mdd_median, 1),
        },
        "monats": monats_hochrechnung(k.get("monate")),
    }


MONATS_FENSTER = 12   # so viele letzte Monate fliessen in die monatsbasierte Hochrechnung


def monats_hochrechnung(monate, fenster=MONATS_FENSTER):
    """Prognose auf 1 Jahr monatsbasiert: geometrischer Schnitt der letzten (bis zu 12) Monatsrenditen,
    zwoelfmal aufgezinst: (1 + m)^12 - 1. Spanne (10/90 %) aus der Schwankung dieser Monate:
    exp(12 l -/+ 1,28 s sqrt(12)) - 1 mit l, s = Mittel/Streuung der log. Monatsrenditen.
    Ungedaempft - zeigt, wohin das bisherige Tempo in 12 Monaten fuehrt. -> dict oder {} (unter 3 Monaten)."""
    werte = [r for _, r in (monate or [])][-fenster:]
    if len(werte) < 3 or any(r <= -100 for r in werte):
        return {}
    logs = [math.log(1 + r / 100.0) for r in werte]
    n = len(logs)
    l = sum(logs) / n
    s = math.sqrt(sum((x - l) ** 2 for x in logs) / (n - 1)) if n > 1 else 0.0
    return {"monate": n, "monat_mittel": _r((math.exp(l) - 1) * 100, 2),
            "rendite_1j": _r((math.exp(12 * l) - 1) * 100, 1),
            "p10": _r((math.exp(12 * l - Z90 * s * math.sqrt(12)) - 1) * 100, 1),
            "p90": _r((math.exp(12 * l + Z90 * s * math.sqrt(12)) - 1) * 100, 1),
            "gewinnmonate": sum(1 for r in werte if r > 0)}


# ------------------------------------------------------------------------------------------ Methodik
# Bereiche mit Gewicht (Summe 100). Passung zaehlt nur mit Vergleichswert, fehlende Bereiche werden
# herausgerechnet (die uebrigen Gewichte entsprechend hochskaliert).
BEREICHE = (
    ("rendite", "Rendite", 20),
    ("risiko", "Risiko", 20),
    ("effizienz", "Effizienz", 15),
    ("konstanz", "Konstanz", 15),
    ("erholung", "Erholung & Trend", 10),
    ("belastbarkeit", "Belastbarkeit", 10),
    ("passung", "Passung zum Vergleich", 10),
)
BEREICH_TITEL = {k: t for k, t, _ in BEREICHE}

# (Schluessel, Bereich, Titel, Grenze gruen, Grenze gelb, hoeher besser, Einheit, Erklaerung)
# hoeher besser: gruen ab >= gruen, gelb ab >= gelb, sonst rot; sonst umgekehrt (<=).
KRITERIEN = (
    ("rendite_pa", "rendite", "Rendite p. a.", 8.0, 4.0, True, "%",
     "Jährliche Rendite über die ganze Historie (erst ab 1 Jahr). Grün ab 8 % (langfristiger Aktienschnitt), "
     "gelb ab 4 %."),
    ("perf_1j", "rendite", "Rendite 1 Jahr", 8.0, 0.0, True, "%",
     "Veränderung der letzten 12 Monate. Grün ab 8 %, gelb ab 0 %."),
    ("maxdd", "risiko", "Max. Verlust", -20.0, -35.0, True, "%",
     "Größter Rückgang vom Hoch. Grün bis −20 %, gelb bis −35 %, darüber rot."),
    ("vola", "risiko", "Schwankung p. a.", 20.0, 30.0, False, "%",
     "Volatilität der Tagesrenditen. Grün bis 20 % (breiter Aktienmarkt ≈ 15–20 %), gelb bis 30 %."),
    ("sharpe", "effizienz", "Sharpe", 1.0, 0.5, True, "",
     "(Rendite − 2 % risikofrei) ÷ Schwankung. Grün ab 1,0, gelb ab 0,5."),
    ("sortino", "effizienz", "Sortino", 1.5, 0.75, True, "",
     "Wie Sharpe, aber nur Abwärtsschwankung. Grün ab 1,5, gelb ab 0,75."),
    ("calmar", "effizienz", "Calmar", 1.0, 0.4, True, "",
     "Rendite p. a. ÷ max. Verlust. Grün ab 1,0, gelb ab 0,4."),
    ("gewinnmonate", "konstanz", "Gewinnmonate", 60.0, 50.0, True, "%",
     "Anteil der Monate mit Plus. Grün ab 60 %, gelb ab 50 %."),
    ("schlechtester_monat", "konstanz", "Schlechtester Monat", -8.0, -15.0, True, "%",
     "Größter Monatsverlust. Grün bis −8 %, gelb bis −15 %."),
    ("beste3_anteil", "konstanz", "Abhängigkeit von 3 Spitzenmonaten", 50.0, 80.0, False, "%",
     "Wie viel des Gesamtzuwachses die drei besten Monate liefern. Grün bis 50 %, gelb bis 80 % – darüber "
     "hängt das Ergebnis an wenigen Ausreißern."),
    ("roll12_positiv", "konstanz", "12-Monats-Zeiträume im Plus", 80.0, 60.0, True, "%",
     "Anteil aller rollierenden 12-Monats-Zeiträume mit Gewinn. Grün ab 80 %, gelb ab 60 %."),
    ("laengste_erholung", "erholung", "Längste Phase unter Hoch", 180, 365, False, " Tage",
     "Längste Zeit bis ein altes Hoch wieder erreicht wurde (auch laufend). Grün bis 180 Tage, gelb bis 1 Jahr."),
    ("dd_akt", "erholung", "Abstand zum Hoch", -10.0, -20.0, True, "%",
     "Aktueller Abstand zum Höchststand. Grün bis −10 %, gelb bis −20 %."),
    ("sma200", "erholung", "Trend (200-Tage-Linie)", 0.0, -5.0, True, "%",
     "Abstand zur 200-Tage-Linie. Grün darüber, gelb bis −5 %, darunter rot (Abwärtstrend)."),
    ("jahre", "belastbarkeit", "Historie", 3.0, 2.0, True, " J.",
     "Wie viele Jahre Kursdaten. Grün ab 3 Jahren, gelb ab 2 – kürzere Reihen sagen wenig über verschiedene "
     "Marktphasen."),
    ("rendite_plausibel", "belastbarkeit", "Rendite-Nachhaltigkeit", 30.0, 50.0, False, "%",
     "Rendite p. a. (unter 1 Jahr: 12-Monats- bzw. Gesamtrendite). Über 30 % p. a. sind selten dauerhaft "
     "haltbar (gelb), über 50 % rot – oft Hebel, Klumpen oder ein einzelner Boom."),
    ("korrelation", "passung", "Korrelation", 0.5, 0.8, False, "",
     "Gleichlauf der Wochenrenditen mit dem Vergleichswert (ab 8 Wochen, sonst Tagesrenditen). Grün bis 0,5 "
     "(streut gut), gelb bis 0,8."),
    ("effekt_maxdd", "passung", f"Max. Verlust bei {BEIMISCHUNG_REFERENZ} % Beimischung", 0.5, -1.0, True, " Pp.",
     f"Veränderung des max. Verlusts des Pakets bei {BEIMISCHUNG_REFERENZ} % Anteil (+ = weniger Verlust). "
     "Grün ab +0,5 Prozentpunkte, gelb ab −1."),
    ("effekt_sharpe", "passung", f"Sharpe bei {BEIMISCHUNG_REFERENZ} % Beimischung", 0.05, -0.05, True, "",
     f"Veränderung der Sharpe Ratio des Pakets bei {BEIMISCHUNG_REFERENZ} % Anteil. Grün ab +0,05, gelb ab −0,05."),
    ("index_vorsprung", "rendite", "Vorsprung zu großen Indizes", INDEX_GRUEN, INDEX_GELB, True, " Pp.",
     "Mittlerer Vorsprung zu den großen Indizes (MSCI World, S&P 500, Nasdaq-100, DAX) – seit Erstellung (p. a. "
     "ab 1 Jahr), sonst im gemeinsamen Zeitraum. Grün ab 0 Prozentpunkten (schlägt sie), gelb bis −3."),
)
KRITERIUM = {k[0]: k for k in KRITERIEN}
GRENZE_GESAMT = (70, 45)     # Gesamtpunkte: gruen ab 70, gelb ab 45
GRENZE_BEREICH = (70, 40)
MIN_ABDECKUNG = 60           # unter 60 % bewertbarer Kriterien: Urteil nur "vorlaeufig"
KO_BEREICHE = ("risiko", "belastbarkeit")   # rot hier -> Gesamt hoechstens gelb


def ampel(schluessel, wert):
    """Ampel eines Kriteriums nach KRITERIEN; GRAU ohne Wert."""
    if wert is None:
        return GRAU
    _, _, _, gruen, gelb, hoeher, _, _ = KRITERIUM[schluessel]
    if hoeher:
        return GRUEN if wert >= gruen else GELB if wert >= gelb else ROT
    return GRUEN if wert <= gruen else GELB if wert <= gelb else ROT


def _stufe(punkte, grenzen):
    return GRUEN if punkte >= grenzen[0] else GELB if punkte >= grenzen[1] else ROT


IST, ERSTELLUNG, PROGNOSE, HOCHRECHNUNG = "Ist", "seit Erstellung", "Prognose", "Hochrechnung"
PROGNOSE_QUELLEN = (PROGNOSE, HOCHRECHNUNG)


def hochrechnung_1j(k, prog):
    """Realistische Jahres-Hochrechnung bei weniger als 1 Jahr Kursen: die echte Entwicklung bisher plus die
    restliche Zeit bis zu einem Jahr mit der (gedaempften) Prognose-Rendite. Kein lineares Hochziehen der
    letzten Monate (das ergaebe bei +30 % in 3 Monaten +185 %). -> % oder None."""
    tage, perf = (k or {}).get("tage") or 0, (k or {}).get("perf_gesamt")
    if not prog or prog.get("rendite_pa") is None or perf is None or not 60 <= tage < MIN_TAGE_PA:
        return None
    rest = 1 - tage / 365.25
    return _r(((1 + perf / 100) * (1 + prog["rendite_pa"] / 100) ** rest - 1) * 100, 1)


def messwerte(k, v=None, b=None, prog=None, erst=None, ix=None):
    """Werte aller Kriterien aus Kennzahlen k, Vergleich v, Beimischung b, optional Prognose und Stand seit
    Erstellung -> (werte, quelle je Kriterium). Gemessene Werte gehen vor; die Prognose fuellt nur Luecken
    (auch beim max. Verlust: der gemessene zaehlt, die Prognose dafuer steht nur im Prognose-Reiter)."""
    v, b, erst = v or {}, b or [], erst or {}
    m = {s: k.get(s) for s in KRITERIUM}
    quelle = {s: IST for s in KRITERIUM}
    if erst.get("pa") is not None:
        m["rendite_pa"], quelle["rendite_pa"] = erst["pa"], ERSTELLUNG
    if erst.get("jahre") is not None and erst["jahre"] > (k.get("jahre") or 0):
        m["jahre"], quelle["jahre"] = erst["jahre"], ERSTELLUNG
    if m.get("perf_1j") is None and erst.get("perf_1j") is not None:
        m["perf_1j"], quelle["perf_1j"] = erst["perf_1j"], ERSTELLUNG
    if erst.get("pa") is not None and m.get("sharpe") is None:
        # Rendite seit Erstellung, Schwankung aus den vorhandenen Boersenkursen
        ueber = erst["pa"] - RISIKOFREI * 100
        if k.get("vola"):
            m["sharpe"], quelle["sharpe"] = _r(ueber / k["vola"]), ERSTELLUNG
        if k.get("abwaerts") and m.get("sortino") is None:
            m["sortino"], quelle["sortino"] = _r(ueber / k["abwaerts"]), ERSTELLUNG
    hoch = hochrechnung_1j(k, prog)
    if hoch is not None:
        for s in ("rendite_pa", "perf_1j"):
            if m.get(s) is None:
                m[s], quelle[s] = hoch, HOCHRECHNUNG
    plausibel, quelle["rendite_plausibel"] = m["rendite_pa"], quelle["rendite_pa"]
    if plausibel is None:
        plausibel = k.get("perf_1j") if k.get("perf_1j") is not None else k.get("perf_gesamt")
        quelle["rendite_plausibel"] = IST
    eff = beimischung_effekt(b) if b else {}
    m["index_vorsprung"] = (ix or {}).get("vorsprung")
    if any(z.get("basis", "").startswith("seit Erstellung") for z in (ix or {}).get("zeilen") or []):
        quelle["index_vorsprung"] = ERSTELLUNG
    m.update({"rendite_plausibel": plausibel, "korrelation": v.get("korrelation"),
              "effekt_maxdd": eff.get("maxdd"), "effekt_sharpe": eff.get("sharpe")})
    if prog:
        for s, wert in (prog.get("kriterien") or {}).items():
            if wert is None:
                continue
            if m.get(s) is None:
                m[s], quelle[s] = wert, PROGNOSE
    return m, quelle


def bewerten(k, v=None, b=None, prog=None, erst=None, ix=None):
    """Mehrfach-Methodik: Ampel je Kriterium, Punkte je Bereich (gruen 100 / gelb 50 / rot 0, grau zaehlt
    nicht), gewichtetes Gesamturteil mit K.-o.-Regel. -> dict mit kriterien, bereiche, gesamt."""
    if not k:
        return {"kriterien": [], "bereiche": [], "gesamt": {"ampel": GRAU, "punkte": None, "abdeckung": 0,
                                                             "vorlaeufig": True, "hinweise": ["Zu wenig Kursdaten."]}}
    m, quelle = messwerte(k, v, b, prog, erst, ix)
    mit_vergleich = bool(v)
    kriterien = []
    for s, ber, titel, *_rest in KRITERIEN:
        if (ber == "passung" and not mit_vergleich) or (s == "index_vorsprung" and not ix):
            continue
        kriterien.append({"schluessel": s, "bereich": ber, "titel": titel, "wert": m.get(s),
                          "ampel": ampel(s, m.get(s)), "einheit": KRITERIUM[s][6], "erklaerung": KRITERIUM[s][7],
                          "quelle": quelle.get(s, IST)})
    bereiche, summe, gewichte = [], 0.0, 0.0
    for ber, titel, gewicht in BEREICHE:
        teil = [x for x in kriterien if x["bereich"] == ber]
        if not teil:
            continue
        bewertet = [PUNKTE[x["ampel"]] for x in teil if x["ampel"] != GRAU]
        punkte = sum(bewertet) / len(bewertet) if bewertet else None
        stufe = GRAU if punkte is None else _stufe(punkte, GRENZE_BEREICH)
        bereiche.append({"bereich": ber, "titel": titel, "gewicht": gewicht, "punkte": _r(punkte, 0),
                         "ampel": stufe, "bewertet": len(bewertet), "kriterien": len(teil)})
        if punkte is not None:
            summe += gewicht * punkte
            gewichte += gewicht
    gesamt = summe / gewichte if gewichte else None
    abdeckung = round(100.0 * sum(1 for x in kriterien if x["ampel"] != GRAU) / len(kriterien)) if kriterien else 0
    stufe = GRAU if gesamt is None else _stufe(gesamt, GRENZE_GESAMT)
    hinweise = []
    ko = [b_["titel"] for b_ in bereiche if b_["bereich"] in KO_BEREICHE and b_["ampel"] == ROT]
    if ko and stufe == GRUEN:
        stufe = GELB
        hinweise.append(f"Begrenzt auf Gelb: Bereich {', '.join(ko)} ist rot (K.-o.-Regel).")
    n_prog = sum(1 for x in kriterien if x["quelle"] in PROGNOSE_QUELLEN and x["ampel"] != GRAU)
    ist_abdeckung = round(100.0 * sum(1 for x in kriterien if x["ampel"] != GRAU
                                      and x["quelle"] not in PROGNOSE_QUELLEN)
                          / len(kriterien)) if kriterien else 0
    vorlaeufig = abdeckung < MIN_ABDECKUNG
    if vorlaeufig:
        hinweise.append(f"Vorläufig: nur {abdeckung} % der Kriterien bewertbar (zu kurze Historie).")
    if n_prog:
        hinweise.append(f"Prognosegestützt: {n_prog} Kriterien aus der Modell-Prognose (nur {ist_abdeckung} % "
                        "gemessen) – das Urteil ist eine Einschätzung, keine Erfahrung aus der Vergangenheit.")
    if not mit_vergleich:
        hinweise.append("Ohne Vergleichswert – Bereich Passung nicht bewertet.")
    return {"kriterien": kriterien, "bereiche": bereiche,
            "gesamt": {"ampel": stufe, "punkte": _r(gesamt, 0), "abdeckung": abdeckung, "vorlaeufig": vorlaeufig,
                       "urteil": URTEIL[stufe], "hinweise": hinweise, "prognose": n_prog,
                       "ist_abdeckung": ist_abdeckung}}


def staerken_schwaechen(bewertung, n=4):
    """-> (gruene Kriterien, rote Kriterien) - je hoechstens n, in der Reihenfolge der Methodik."""
    kr = bewertung.get("kriterien") or []
    return ([x for x in kr if x["ampel"] == GRUEN][:n], [x for x in kr if x["ampel"] == ROT][:n])


# ------------------------------------------------------------------------------------------ Entnahmeplan
ENTNAHME_PFADE = 1000
ENTNAHME_FELDER = ("aktiv", "kapital", "entnahme", "jahre", "start_jahre", "dynamik_pa", "annahme", "rendite_pa")
ENTNAHME_SICHER = 90          # "sichere" Entnahme: haelt in mind. 90 % der simulierten Verlaeufe


def _zufall_matrix(pfade, monate, saat=20261214):
    """Feste Standard-Normal-Zufallszahlen (gleicher Startwert -> immer dasselbe Ergebnis, und jede Variante der
    Entnahme sieht dieselben Marktverlaeufe)."""
    import random
    rnd = random.Random(saat)
    return [[rnd.gauss(0, 1) for _ in range(monate)] for _ in range(pfade)]


def _entnahme_lauf(z, kapital, entnahme, monate, mu_ms, s_m, start_m, dynamik):
    """Ein Pfad: Monatsrendite lognormal, ab start_m monatlich entnehmen (jaehrlich um dynamik erhoeht).
    -> (Kapital je Jahresende, Monat der Pleite oder None)."""
    wert, jahre, pleite = kapital, [kapital], None
    for m in range(monate):
        wert *= math.exp(mu_ms[m] + s_m * z[m])
        if m >= start_m:
            wert -= entnahme * (1 + dynamik) ** ((m - start_m) // 12)
        if wert < -0.005:                    # Rundungsrest bei exakt aufgebrauchtem Kapital zaehlt nicht
            wert, pleite = 0.0, m + 1
            jahre += [0.0] * (monate // 12 + 1 - len(jahre))
            break
        if (m + 1) % 12 == 0:
            jahre.append(wert)
    return jahre, pleite


ENTNAHME_HALBWERT = 2.0      # Jahre, in denen sich ein Mehrertrag ueber den Anker halbiert


def entnahmeplan(kapital, entnahme, jahre, rendite_pa, vola_pa, start_jahre=0, dynamik_pa=0.0,
                 pfade=ENTNAHME_PFADE, ziel_pa=None, halbwertszeit=ENTNAHME_HALBWERT):
    """Monte-Carlo-Entnahmeplan: Anfangskapital, feste monatliche Entnahme (ab start_jahre, jaehrlich um
    dynamik_pa % steigend), Laufzeit jahre; Rendite und Schwankung p. a. in %. Ohne Steuern und Kosten.
    ziel_pa: langfristige Rendite - der Abstand von rendite_pa dorthin halbiert sich alle halbwertszeit Jahre
    (heisse Phasen halten selten Jahrzehnte); None = rendite_pa ueber die ganze Laufzeit.
    -> {erfolg_wkt, erhalt_wkt, end_median, end_p10, end_p90, pleite_median_jahre, fan: [(jahr, p10, p50, p90)],
        sicher_entnahme, entnahmerate} oder {} bei unsinnigen Angaben."""
    try:
        kapital, entnahme, jahre = float(kapital), float(entnahme), int(jahre)
        rendite_pa, vola_pa = float(rendite_pa), max(0.0, float(vola_pa))
    except (TypeError, ValueError):
        return {}
    if kapital <= 0 or entnahme < 0 or not 1 <= jahre <= 60 or rendite_pa <= -100:
        return {}
    monate, start_m = jahre * 12, max(0, int(round(start_jahre * 12)))
    s = vola_pa / 100.0
    def r_jahr(t):
        if ziel_pa is None:
            return rendite_pa
        return ziel_pa + (rendite_pa - ziel_pa) * 0.5 ** (t / max(0.1, halbwertszeit))
    mu_m = [math.log(1 + r_jahr(m / 12) / 100.0) / 12 for m in range(monate)]   # Median-Wachstum je Monat
    s_m, dyn = s / math.sqrt(12), dynamik_pa / 100.0
    rendite_mittel = (math.exp(sum(mu_m) * 12 / monate) - 1) * 100
    zz = _zufall_matrix(pfade, monate)
    laeufe = [_entnahme_lauf(z, kapital, entnahme, monate, mu_m, s_m, start_m, dyn) for z in zz]
    enden = sorted(l[0][-1] for l in laeufe)
    pleiten = sorted(l[1] for l in laeufe if l[1])

    def q(werte, p):
        return werte[min(len(werte) - 1, int(p * len(werte)))]
    fan = []
    for j in range(jahre + 1):
        werte = sorted(l[0][j] for l in laeufe)
        fan.append((j, q(werte, 0.10), q(werte, 0.50), q(werte, 0.90)))

    # hoechste Entnahme, die in mind. ENTNAHME_SICHER % der Verlaeufe bis zum Ende reicht (weniger Pfade, gleiche Zufallszahlen)
    teil = zz[:300]

    def haelt(w):
        ok = sum(1 for z in teil if _entnahme_lauf(z, kapital, w, monate, mu_m, s_m, start_m, dyn)[1] is None)
        return 100.0 * ok / len(teil) >= ENTNAHME_SICHER
    lo, hi = 0.0, kapital / 12.0
    if haelt(hi):
        sicher = hi
    else:
        for _ in range(18):
            mitte = (lo + hi) / 2
            lo, hi = (mitte, hi) if haelt(mitte) else (lo, mitte)
        sicher = lo
    return {"erfolg_wkt": _r(100.0 * (pfade - len(pleiten)) / pfade, 0),
            "erhalt_wkt": _r(100.0 * sum(1 for e in enden if e >= kapital) / pfade, 0),
            "end_median": _r(q(enden, 0.5), 0), "end_p10": _r(q(enden, 0.1), 0), "end_p90": _r(q(enden, 0.9), 0),
            "pleite_median_jahre": _r(pleiten[len(pleiten) // 2] / 12, 1) if pleiten else None,
            "fan": fan, "sicher_entnahme": _r(sicher, 0), "entnahmerate": _r(entnahme * 12 / kapital * 100, 1),
            "jahre": jahre, "kapital": kapital, "entnahme": entnahme, "rendite_pa": rendite_pa, "vola_pa": vola_pa,
            "ziel_pa": ziel_pa, "rendite_mittel": _r(rendite_mittel, 1),
            "start_jahre": start_jahre, "dynamik_pa": dynamik_pa, "pfade": pfade}


def entnahme_ampel(erfolg_wkt):
    if erfolg_wkt is None:
        return GRAU
    return GRUEN if erfolg_wkt >= 90 else (GELB if erfolg_wkt >= 75 else ROT)


# ------------------------------------------------------------------------------------------ eigener Einstieg
def mein_ergebnis(reihe, kaufdatum, kaufkurs, stueck=None, basis=None):
    """Eigener Einstieg: Gewinn seit Kaufdatum zum letzten Kurs, p. a. ab 1 Jahr, und dieselbe Zeit im
    Vergleichswert. Ampel: Vorsprung zum Vergleich (gruen >= 0 Pp. p. a. bzw. gesamt, gelb >= -3, sonst rot);
    ohne Vergleich nur nach Vorzeichen (gruen Plus, rot Minus). -> dict oder {} (fehlende Angaben)."""
    try:
        kaufkurs = float(kaufkurs)
    except (TypeError, ValueError):
        return {}
    if not reihe or not kaufdatum or kaufkurs <= 0:
        return {}
    letzt_tag, letzt = reihe[-1]
    if kaufdatum > letzt_tag:
        return {}
    tage = (letzt_tag - kaufdatum).days
    perf = (letzt / kaufkurs - 1) * 100
    pa = ((letzt / kaufkurs) ** (365.25 / tage) - 1) * 100 if tage >= MIN_TAGE_PA else None
    aus = {"kaufdatum": kaufdatum, "kaufkurs": kaufkurs, "kurs": letzt, "stand": letzt_tag, "tage": tage,
           "perf": _r(perf, 2), "perf_pa": _r(pa, 2), "gewinn": None, "vergleich_perf": None,
           "vergleich_pa": None, "vorsprung": None}
    try:
        st_ = float(stueck) if stueck not in (None, "") else None
    except (TypeError, ValueError):
        st_ = None
    if st_ and st_ > 0:
        aus["gewinn"] = _r(st_ * (letzt - kaufkurs), 2)
        aus["wert"] = _r(st_ * letzt, 2)
    if basis:
        b0 = _kurs_am(basis, kaufdatum)
        if b0 and basis[-1][1] > 0:
            bp = (basis[-1][1] / b0 - 1) * 100
            aus["vergleich_perf"] = _r(bp, 2)
            if pa is not None:
                bpa = ((basis[-1][1] / b0) ** (365.25 / tage) - 1) * 100
                aus["vergleich_pa"] = _r(bpa, 2)
                aus["vorsprung"] = _r(pa - bpa, 2)
            else:
                aus["vorsprung"] = _r(perf - bp, 2)
    if aus["vorsprung"] is not None:
        aus["ampel"] = GRUEN if aus["vorsprung"] >= 0 else GELB if aus["vorsprung"] >= -3 else ROT
    else:
        aus["ampel"] = GRUEN if perf > 0 else ROT
    return aus


# ------------------------------------------------------------------------------------------ gespeicherte Liste
def leer():
    return {"eintraege": [], "eingaben": {}, "zuletzt": None}


ANLAGE_FELDER = ("instrument_id", "name", "wkn", "isin", "kategorie")


def eingabe_bereinigen(x):
    """Automatisch gemerkte Eingaben einer Anlage (Kauf, Erstellung, Entnahmeplan) -> dict."""
    x = x if isinstance(x, dict) else {}
    return {"kaufdatum": str(x.get("kaufdatum") or "")[:10], "kaufkurs": _zahl(x.get("kaufkurs")),
            "stueck": _zahl(x.get("stueck")), "erstellung": str(x.get("erstellung") or "")[:10],
            "startindex": _zahl(x.get("startindex")),
            "entnahme": {f: x["entnahme"][f] for f in ENTNAHME_FELDER if f in x["entnahme"]}
            if isinstance(x.get("entnahme"), dict) else None}


def _anlage_bereinigen(a):
    if not isinstance(a, dict) or not str(a.get("instrument_id") or "").strip():
        return None
    return {f: str(a.get(f) or "")[:120] for f in ANLAGE_FELDER}


def eingaben_setzen(d, anlage, werte):
    """Eingaben einer Anlage merken und sie als zuletzt geoeffnete Anlage eintragen -> neue Liste."""
    d = bereinigen(d)
    a = _anlage_bereinigen(anlage)
    if a:
        d["eingaben"][a["instrument_id"]] = eingabe_bereinigen(werte)
        d["zuletzt"] = a
    return d


def _zahl(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def bereinigen(d):
    """Gespeicherte Liste pruefen: nur Eintraege mit instrument_id, Felder als Text/Zahl."""
    aus = leer()
    for e in (d or {}).get("eintraege") or [] if isinstance(d, dict) else []:
        if not isinstance(e, dict) or not str(e.get("instrument_id") or "").strip():
            continue
        aus["eintraege"].append({
            "instrument_id": str(e["instrument_id"]).strip(), "name": str(e.get("name") or "")[:120],
            "wkn": str(e.get("wkn") or "")[:20], "isin": str(e.get("isin") or "")[:20],
            "kategorie": str(e.get("kategorie") or "")[:40],
            "kaufdatum": str(e.get("kaufdatum") or "")[:10], "kaufkurs": e.get("kaufkurs"),
            "stueck": e.get("stueck"), "notiz": str(e.get("notiz") or "")[:500],
            "erstellung": str(e.get("erstellung") or "")[:10], "startindex": _zahl(e.get("startindex")),
            "entnahme": {x: e["entnahme"][x] for x in ENTNAHME_FELDER if x in e["entnahme"]}
            if isinstance(e.get("entnahme"), dict) else None,
            "letzte": e.get("letzte") if isinstance(e.get("letzte"), dict) else None,
        })
    if isinstance(d, dict) and isinstance(d.get("eingaben"), dict):
        aus["eingaben"] = {str(k)[:40]: eingabe_bereinigen(v) for k, v in list(d["eingaben"].items())[:300]}
    aus["zuletzt"] = _anlage_bereinigen(d.get("zuletzt")) if isinstance(d, dict) else None
    return aus


def eintrag_setzen(d, eintrag):
    """Eintrag hinzufuegen oder (gleiche instrument_id) ersetzen - gibt die neue Liste zurueck."""
    d = bereinigen(d)
    iid = str(eintrag.get("instrument_id"))
    rest = [e for e in d["eintraege"] if e["instrument_id"] != iid]
    neu = bereinigen({"eintraege": [eintrag]})["eintraege"]
    return dict(d, eintraege=neu + rest)


def eintrag_entfernen(d, instrument_id):
    d = bereinigen(d)
    return dict(d, eintraege=[e for e in d["eintraege"] if e["instrument_id"] != str(instrument_id)])


def kurzfassung(bewertung, k, stand):
    """Was an einem gespeicherten Eintrag als letztes Ergebnis steht."""
    g = bewertung.get("gesamt") or {}
    wert = {x["schluessel"]: x for x in bewertung.get("kriterien") or []}
    r = wert.get("rendite_pa") or {}
    return {"ampel": g.get("ampel"), "punkte": g.get("punkte"), "stand": str(stand),
            "rendite_pa": r.get("wert", k.get("rendite_pa")), "rendite_quelle": r.get("quelle", IST),
            "maxdd": k.get("maxdd"), "jahre": k.get("jahre"),
            "prognose": g.get("prognose") or 0}
