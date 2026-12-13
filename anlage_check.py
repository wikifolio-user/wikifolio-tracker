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


def _korrelation(x, y):
    if len(x) < 20:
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
    n = max(1, len(rb) // 10)
    schwach = sorted(range(len(rb)), key=lambda i: rb[i])[:n]
    roll = []
    for i in range(fenster, len(ra) + 1, 5):
        k = _korrelation(ra[i - fenster:i], rb[i - fenster:i])
        if k is not None:
            roll.append((tage[i], round(k, 3)))
    return {
        "von": tage[0], "bis": tage[-1], "tage": len(tage),
        "korrelation": _r(kor), "beta": _r(beta),
        "schwach_anlage": _r(100 * (math.exp(sum(ra[i] for i in schwach) / n) - 1), 2),
        "schwach_basis": _r(100 * (math.exp(sum(rb[i] for i in schwach) / n) - 1), 2),
        "normiert": [(d, 100 * x / ka[0], 100 * y / kb[0]) for d, x, y in zip(tage, ka, kb)],
        "rollierend": roll,
    }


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
     "Gleichlauf der Tagesrenditen mit dem Vergleichswert. Grün bis 0,5 (streut gut), gelb bis 0,8."),
    ("effekt_maxdd", "passung", f"Max. Verlust bei {BEIMISCHUNG_REFERENZ} % Beimischung", 0.5, -1.0, True, " Pp.",
     f"Veränderung des max. Verlusts des Pakets bei {BEIMISCHUNG_REFERENZ} % Anteil (+ = weniger Verlust). "
     "Grün ab +0,5 Prozentpunkte, gelb ab −1."),
    ("effekt_sharpe", "passung", f"Sharpe bei {BEIMISCHUNG_REFERENZ} % Beimischung", 0.05, -0.05, True, "",
     f"Veränderung der Sharpe Ratio des Pakets bei {BEIMISCHUNG_REFERENZ} % Anteil. Grün ab +0,05, gelb ab −0,05."),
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


def messwerte(k, v=None, b=None):
    """Werte aller Kriterien aus Kennzahlen k, Vergleich v und Beimischung b."""
    v, b = v or {}, b or []
    plausibel = k.get("rendite_pa")
    if plausibel is None:
        plausibel = k.get("perf_1j") if k.get("perf_1j") is not None else k.get("perf_gesamt")
    eff = beimischung_effekt(b) if b else {}
    m = {s: k.get(s) for s in KRITERIUM}
    m.update({"rendite_plausibel": plausibel, "korrelation": v.get("korrelation"),
              "effekt_maxdd": eff.get("maxdd"), "effekt_sharpe": eff.get("sharpe")})
    return m


def bewerten(k, v=None, b=None):
    """Mehrfach-Methodik: Ampel je Kriterium, Punkte je Bereich (gruen 100 / gelb 50 / rot 0, grau zaehlt
    nicht), gewichtetes Gesamturteil mit K.-o.-Regel. -> dict mit kriterien, bereiche, gesamt."""
    if not k:
        return {"kriterien": [], "bereiche": [], "gesamt": {"ampel": GRAU, "punkte": None, "abdeckung": 0,
                                                             "vorlaeufig": True, "hinweise": ["Zu wenig Kursdaten."]}}
    m = messwerte(k, v, b)
    mit_vergleich = bool(v)
    kriterien = []
    for s, ber, titel, *_rest in KRITERIEN:
        if ber == "passung" and not mit_vergleich:
            continue
        kriterien.append({"schluessel": s, "bereich": ber, "titel": titel, "wert": m.get(s),
                          "ampel": ampel(s, m.get(s)), "einheit": KRITERIUM[s][6], "erklaerung": KRITERIUM[s][7]})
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
    vorlaeufig = abdeckung < MIN_ABDECKUNG
    if vorlaeufig:
        hinweise.append(f"Vorläufig: nur {abdeckung} % der Kriterien bewertbar (zu kurze Historie).")
    if not mit_vergleich:
        hinweise.append("Ohne Vergleichswert – Bereich Passung nicht bewertet.")
    return {"kriterien": kriterien, "bereiche": bereiche,
            "gesamt": {"ampel": stufe, "punkte": _r(gesamt, 0), "abdeckung": abdeckung, "vorlaeufig": vorlaeufig,
                       "urteil": URTEIL[stufe], "hinweise": hinweise}}


def staerken_schwaechen(bewertung, n=4):
    """-> (gruene Kriterien, rote Kriterien) - je hoechstens n, in der Reihenfolge der Methodik."""
    kr = bewertung.get("kriterien") or []
    return ([x for x in kr if x["ampel"] == GRUEN][:n], [x for x in kr if x["ampel"] == ROT][:n])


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
    return {"eintraege": []}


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
            "letzte": e.get("letzte") if isinstance(e.get("letzte"), dict) else None,
        })
    return aus


def eintrag_setzen(d, eintrag):
    """Eintrag hinzufuegen oder (gleiche instrument_id) ersetzen - gibt die neue Liste zurueck."""
    d = bereinigen(d)
    iid = str(eintrag.get("instrument_id"))
    rest = [e for e in d["eintraege"] if e["instrument_id"] != iid]
    neu = bereinigen({"eintraege": [eintrag]})["eintraege"]
    return {"eintraege": neu + rest}


def eintrag_entfernen(d, instrument_id):
    d = bereinigen(d)
    return {"eintraege": [e for e in d["eintraege"] if e["instrument_id"] != str(instrument_id)]}


def kurzfassung(bewertung, k, stand):
    """Was an einem gespeicherten Eintrag als letztes Ergebnis steht."""
    g = bewertung.get("gesamt") or {}
    return {"ampel": g.get("ampel"), "punkte": g.get("punkte"), "stand": str(stand),
            "rendite_pa": k.get("rendite_pa"), "maxdd": k.get("maxdd"), "jahre": k.get("jahre")}
