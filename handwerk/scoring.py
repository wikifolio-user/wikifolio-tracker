"""Scoring mit Kriteriennoten, Bereichen, Bandbreite, Teilscores, Datenqualitaet und Klassifizierung
(Etappe 3c, docs/handwerk/06_scoring.md 6.2-6.7; Gewichtsfaktoren und Schwellen je Cluster aus 04 · 4.2/4.3).

Reihenfolge (6.1): Red Flags -> Datenlage -> Score -> Klassifizierung (gedeckelt). Der Entscheidungsstatus (6.8)
folgt mit Stufe 7 (Etappe 5); die Entscheidung treffen immer berechtigte Personen.

Noten:
- Automatische Noten sind Vorschlaege aus deterministischen Formeln mit Eingangswerten. Fehlt eine Eingabe, bleibt
  das Kriterium "unbekannt" (nie 0). Kriterien ohne umgesetzte Ableitung nennen den Grund.
- Eine Eintragung des Pruefers (Note mit Grundlage und Begruendung, "unbekannt" oder "n. a.") geht der
  automatischen Note vor; Original und Uebersteuerung stehen im Audit.
- "n. a." braucht eine Begruendung; fuer Gewicht >= 2 und REC/LIQ/INH zusaetzlich die Freigabe einer zweiten
  Person. Bis dahin zaehlt das Kriterium als unbekannt.
- PRE-01/02/05 brauchen Betraege aus dem Bewertungsteil; dort wird nur die Note (ohne Betrag) in den
  Pruefteil geschrieben (bewertung_status["pre_noten"]).

Alle Schwellen sind Vorgaben ohne Branchenquelle (kriterien.csv, Spalte quelle_schwellen).
"""
import statistics

from handwerk import audit
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import werte as W

SKALA = {0: "kritisch / nicht erfüllt", 1: "sehr schwach", 2: "unterdurchschnittlich", 3: "ausreichend", 4: "gut",
         5: "sehr gut"}
STATUS = {"bewertet": "bewertet", "unbekannt": "unbekannt", "na": "n. a."}
SICHERHEIT = ("hoch", "mittel", "gering")
GRUNDLAGEN = tuple(h for h in W.HERKUNFT if h not in ("verdacht", "nicht_pruefbar"))
ABDECKUNG_MIN = 60.0        # % (6.3)
DATENQUALITAET_MIN = 60.0   # (6.6)
KERNBEREICHE = ("ERT", "LIQ", "INH", "REC")
VIER_AUGEN_BEREICHE = ("REC", "LIQ", "INH")
KLASSEN = ((90, "Hervorragend geeignet"), (80, "Sehr gut geeignet"), (70, "Gut geeignet"),
           (60, "Aufnahme unter Auflagen prüfen"), (50, "Nur bei besonderem strategischem Nutzen prüfen"),
           (40, "Erhebliche Risiken"), (0, "Nicht geeignet"))
GRENZEN = (90, 80, 70, 60, 50, 40)
KLASSE_AUFLAGEN = "Aufnahme unter Auflagen prüfen"

# 04 · 4.2: Gewichtsfaktoren je Cluster (Vorgaben ohne Branchenquelle); KOO uebernimmt den PRE-Faktor
_F = {"ERT": (1.0,) * 8, "LIQ": (1.2, 1.0, 1.0, 0.9, 1.0, 0.9, 1.0, 1.0), "INH": (1.0, 1.0, 1.0, 1.0, 1.0, 0.9, 1.0, 1.0),
      "MIT": (1.0, 1.1, 1.1, 1.1, 1.0, 1.2, 1.0, 1.2), "FUE": (1.1, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
      "KUN": (0.9, 1.0, 1.0, 1.2, 1.1, 1.2, 1.0, 0.8), "AUF": (1.4, 1.1, 1.0, 0.7, 1.0, 0.7, 0.6, 0.4),
      "PRZ": (1.0,) * 8, "ANL": (1.2, 0.8, 1.0, 0.9, 1.4, 0.8, 1.3, 1.3), "REC": (1.2, 1.0, 1.0, 1.2, 1.0, 1.0, 1.0, 1.1),
      "MAR": (1.0,) * 8, "KUL": (1.0,) * 8, "STR": (1.0,) * 8, "PRE": (1.0,) * 8}
_CL = ("BH", "AB", "TGA", "WS", "WF", "DL", "KFZ", "LM")
CLUSTER_FAKTOR = {b: dict(zip(_CL, v)) for b, v in _F.items()}
CLUSTER_FAKTOR["KOO"] = CLUSTER_FAKTOR["PRE"]
# 04 · 4.3: Schwellen fuer Note 5 (None = n. a. im Cluster)
SCHWELLE_WIEDERKEHREND = dict(zip(_CL, (20, 25, 40, 60, 25, 70, 40, None)))
SCHWELLE_REICHWEITE = dict(zip(_CL, (6, 4, 4, 2, 3, 2, None, None)))
SCHWELLE_FAHRZEUGALTER = dict(zip(_CL, (8, 8, 8, 8, 8, 7, 8, 8)))

# 6.4 Teilscores ueber Kriterien-Teilmengen
TEILSCORES = {
    "Unternehmensqualität": {"bereiche": ("MIT", "FUE", "PRZ", "ANL", "KUL", "KUN")},
    "Wirtschaftlichkeit": {"bereiche": ("ERT", "LIQ", "AUF")},
    "Personalqualität": {"kriterien": ("MIT-*", "FUE-01", "FUE-03")},
    "Integrationsfähigkeit": {"kriterien": ("KUL-01", "KUL-04", "KUL-05", "PRZ-03", "PRZ-05", "STR-05", "FUE-06")},
    "Strategischer Fit": {"kriterien": ("STR-01", "STR-02", "STR-04", "STR-06", "MAR-*")},
    "Synergiepotenzial": {"kriterien": ("STR-03",)},
    "Kaufpreisattraktivität": {"bereiche": ("PRE",)},
}

# Kriterien, deren automatische Ableitung (noch) keine Datengrundlage hat - Klartext statt Platzhalter-Note
OFFEN_GRUND = {
    "ERT-04": "nur mit Vergleichsdaten des Clusters mit Quelle (Verbundprofil) – nicht hinterlegt",
    "KUN-03": "vertraglich gesicherter Umsatz wird nicht getrennt vom wiederkehrenden Umsatz erfasst",
    "KUN-04": "Forderungsausfälle sind nicht erfasst",
    "KUN-05": "Segmentmix liegt nur für die Top-10-Kunden vor",
    "KUN-06": "Kundenhaltequote (KUN-11) wird mit den Szenarien ausgewertet (Etappe 4)",
    "AUF-02": "Deckungsbeitrag des Auftragsbestands ist nicht erfasst",
    "AUF-05": "Auftragsbestand in Stunden ist nicht erfasst",
    "ANL-04": "Prüfpflichten werden im Anlagenverzeichnis nicht erfasst",
    "PRE-03": "IRR braucht die Szenarien (Etappe 4)",
    "PRE-04": "Amortisationsdauer braucht die Szenarien (Etappe 4)",
}
PRE_AUS_BEWERTUNGSTEIL = ("PRE-01", "PRE-02", "PRE-05")
QUELLE_PFLICHT = ("MAR-01", "MAR-05")          # Marktdaten nur mit Quelle (Etappe 4b)


class ScoringFehler(ValueError):
    pass


# ---------------------------------------------------------------- Katalog

def katalog():
    return {k["id"]: k for k in K.kriterien()}


def _g(k):
    return float(str(k["gewicht_im_bereich"]).replace(",", "."))


def bereiche_katalog():
    """{bereich: {name, gewicht}} in Katalogreihenfolge."""
    aus = {}
    for k in K.kriterien():
        aus.setdefault(k["bereich"], {"name": k["bereich_name"], "gewicht": float(k["bereichsgewicht"])})
    aus.setdefault("KOO", {"name": "Kooperation", "gewicht": 5.0})
    aus["KOO"]["gewicht"] = 5.0               # 6.3: KOO ersetzt PRE mit Gewicht 5
    return aus


def kooperation(a):
    """6.3: Kooperation ohne Kapital -> PRE entfaellt, KOO zaehlt."""
    if a["kopf"].get("aufnahmeform") == "kooperation":
        return True
    wo = a["antworten"].get("MOD-01")
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    return isinstance(w, list) and w == ["Kooperation ohne Kapital"]


def cluster_mix(a):
    """Umsatzanteile je Cluster (Summe 1). Ohne Anteile: Cluster des Hauptgewerks."""
    anteile = {}
    for c, v in (a["kopf"].get("cluster_anteile") or {}).items():
        x = W.parse_zahl(v)
        if c in _CL and x and x > 0:
            anteile[c] = x
    if not anteile:
        g = K.gewerk_nach_id().get(a["kopf"].get("gewerk_haupt"))
        if g and g["cluster"] in _CL:
            anteile[g["cluster"]] = 1.0
    s = sum(anteile.values())
    return {c: v / s for c, v in anteile.items()} if s else {}


def hauptcluster(a):
    g = K.gewerk_nach_id().get(a["kopf"].get("gewerk_haupt"))
    return g["cluster"] if g else None


def bereichsgewichte(a):
    """Basisgewicht x anteilig gemischter Clusterfaktor (04 · 4.2), ohne PRE bzw. KOO je nach Modell."""
    mix = cluster_mix(a)
    koo = kooperation(a)
    aus = {}
    for b, d in bereiche_katalog().items():
        if (b == "PRE" and koo) or (b == "KOO" and not koo):
            continue
        f = sum(anteil * CLUSTER_FAKTOR[b][c] for c, anteil in mix.items()) if mix else 1.0
        aus[b] = d["gewicht"] * f
    return aus


# ---------------------------------------------------------------- Ableitungen (Vorschlaege)

def _treppe_gross(x, stufen):
    """stufen: ((grenze, note), ...) - erste Grenze, die x UEBERSCHREITET, bestimmt die Note; sonst 5."""
    for g, n in stufen:
        if x > g:
            return n
    return 5


def _treppe_klein(x, stufen):
    """erste Grenze, die x UNTERSCHREITET, bestimmt die Note; sonst 5."""
    for g, n in stufen:
        if x < g:
            return n
    return 5


def _verhaeltnis_note(r):
    """Anteil ÷ Cluster-Schwelle: < 0,2 -> 0 ... ≥ 1 -> 5 (in 0,2-Schritten)."""
    return _treppe_klein(r, ((0.2, 0), (0.4, 1), (0.6, 2), (0.8, 3), (1.0, 4)))


class _Ctx:
    """Sammelt Herkunft der Eingaben (fuer die Datenqualitaet) und Zwischenwerte je Akte."""

    def __init__(self, a, profil):
        self.a, self.profil = a, profil
        self.js = F.jahre(a)
        self.j = self.js[-1] if self.js else None
        self._wf = {}

    def wf(self, j):
        from handwerk import normalisierung as N
        if j not in self._wf:
            self._wf[j] = N.wasserfall(self.a, j)
        return self._wf[j]

    def e(self, stufe, j=None):
        j = self.j if j is None else j
        return None if j is None else self.wf(j)["stufen"][stufe]

    def roh(self, feld, j=None):
        j = self.j if j is None else j
        return None if j is None else F.roh(self.a, j, feld)

    def h_jahr(self, *felder, jahre=None):
        hs = []
        for j in (jahre or ([self.j] if self.j else [])):
            for f in felder:
                wo = F.jahr_wo(self.a, j, f)
                if wo:
                    hs.append(wo.get("herkunft"))
        return hs

    def h_nor(self):
        from handwerk import normalisierung as N
        return [b.get("herkunft") for b in N.liste(self.a)]

    def h_frage(self, *fids):
        return [self.a["antworten"][f]["herkunft"] for f in fids if self.a["antworten"].get(f)]

    def zahl(self, fid):
        return W.zahl(self.a["antworten"].get(fid))


def _ok(note, formel, eingang, herkunft):
    hs = [h for h in herkunft if h] or ["berechnet"]
    return {"note": note, "formel": formel, "eingang": eingang, "grund": "", "herkunft": hs}


def _fehlt(grund):
    return {"note": None, "formel": "", "eingang": "", "grund": grund, "herkunft": []}


def _pz(x, nk=1):
    return f"{x:.{nk}f}".replace(".", ",")


def _ert01(c):
    m = []
    for j in c.js[-3:]:
        e4, u = c.e("E4", j), c.roh("umsatz", j)
        if e4 is not None and u:
            m.append(e4 / u * 100)
    if not m:
        return _fehlt("E4 und Umsatz fehlen")
    x = sum(m) / len(m)
    n = 0 if x <= 0 else _treppe_klein(x, ((2, 1), (4, 2), (6, 3), (9, 4)))
    return _ok(n, "Ø (E4 ÷ Umsatz) der letzten bis zu 3 Jahre", f"{_pz(x)} % ({len(m)} J.)",
               c.h_jahr("umsatz", "ebit", jahre=c.js[-3:]) + c.h_nor())


def _ert02(c):
    xs = [c.e("E2", j) for j in c.js[-5:]]
    xs = [x for x in xs if x is not None]
    if len(xs) < 3:
        return _fehlt("E2 aus mindestens 3 Jahren nötig")
    mu = sum(xs) / len(xs)
    if mu <= 0:
        return _ok(0, "Variationskoeffizient E2 (Mittel ≤ 0)", f"Ø E2 {_pz(mu, 0)} €",
                   c.h_jahr("ebit", jahre=c.js[-5:]) + c.h_nor())
    vk = statistics.pstdev(xs) / mu
    n = _treppe_gross(vk, ((0.6, 0), (0.45, 1), (0.3, 2), (0.2, 3), (0.1, 4)))
    return _ok(n, "Standardabweichung ÷ Mittel von E2", f"VK {_pz(vk, 2)} ({len(xs)} J.)",
               c.h_jahr("ebit", jahre=c.js[-5:]) + c.h_nor())


def _ert03(c):
    js = [j for j in c.js if c.roh("umsatz", j)]
    if len(js) < 3:
        return _fehlt("Umsatz aus mindestens 3 Jahren nötig")
    j1 = max(js[0], js[-1] - 3)
    j1 = min((j for j in js if j >= j1), default=js[0])
    n_j = js[-1] - j1
    cagr = ((c.roh("umsatz", js[-1]) / c.roh("umsatz", j1)) ** (1 / n_j) - 1) * 100
    n = _treppe_klein(cagr, ((-10, 0), (-3, 1), (0, 2), (3, 3), (8, 4)))
    return _ok(n, f"CAGR Umsatz {j1}–{js[-1]}", f"{_pz(cagr)} % p. a.", c.h_jahr("umsatz", jahre=[j1, js[-1]]))


def _cluster_schwelle(c, tabelle, name):
    cl = hauptcluster(c.a)
    if cl is None:
        return None, "Hauptgewerk nicht gesetzt"
    s = tabelle.get(cl)
    return (s, "") if s else (None, f"{name} ist im Cluster {cl} n. a.")


def _ert05(c):
    from handwerk import kennzahlen as KZ
    if c.j is None:
        return _fehlt("kein Abschluss")
    w = KZ.berechnen(c.a, c.j)["wiederkehrend"]["wert"]
    s, g = _cluster_schwelle(c, SCHWELLE_WIEDERKEHREND, "Schwelle wiederkehrender Umsatz")
    if w is None or s is None:
        return _fehlt(g or "wiederkehrender Umsatz fehlt")
    return _ok(_verhaeltnis_note(w / s), "Anteil wiederkehrend ÷ Cluster-Schwelle (04 · 4.3)",
               f"{_pz(w)} % ÷ {s} %", c.h_jahr("umsatz", "wiederkehrender_umsatz"))


EINMAL_ARTEN = ("NOR-08", "NOR-09", "NOR-10", "NOR-11", "NOR-12", "NOR-13", "NOR-14")


def _ert06(c):
    from handwerk import normalisierung as N
    e1 = c.e("E1")
    if not e1:
        return _fehlt("E1 fehlt oder ist 0")
    s = sum(abs(b["betrag"]) for b in N.liste(c.a) if b["art"] in EINMAL_ARTEN and b["jahr"] == c.j)
    x = s / abs(e1) * 100
    n = _treppe_gross(x, ((50, 0), (35, 1), (25, 2), (15, 3), (5, 4)))
    return _ok(n, f"Σ |Einmaleffekte NOR-08…14 {c.j}| ÷ |E1|", f"{_pz(x)} %", c.h_jahr("ebit") + c.h_nor())


def _ert07(c):
    e3, e4 = c.e("E3"), c.e("E4")
    if e3 is None or e4 is None or e3 <= 0:
        return _fehlt("E3 (positiv) und E4 nötig")
    r = e4 / e3
    n = _treppe_klein(r, ((0.4, 0), (0.6, 1), (0.75, 2), (0.85, 3), (0.95, 4)))
    return _ok(n, f"E4 ÷ E3 ({c.j})", _pz(r, 2), c.h_jahr("ebit") + c.h_nor())


def _ert08(c):
    from handwerk import kennzahlen as KZ
    xs = [KZ.berechnen(c.a, j)["cash_conversion"]["wert"] for j in c.js[-3:]]
    xs = [x / 100 for x in xs if x is not None]
    if not xs:
        return _fehlt("operativer Cashflow und EBITDA fehlen")
    x = sum(xs) / len(xs)
    n = _treppe_klein(x, ((0.3, 0), (0.5, 1), (0.65, 2), (0.8, 3), (0.9, 4)))
    return _ok(n, "Ø operativer Cashflow ÷ EBITDA", f"{_pz(x, 2)} ({len(xs)} J.)",
               c.h_jahr("operativer_cashflow", "ebit", jahre=c.js[-3:]))


def _ebitda_e3(c):
    e3, afa = c.e("E3"), c.roh("abschreibungen")
    return None if e3 is None or afa is None else e3 + afa


def _liq01(c):
    from handwerk import kennzahlen as KZ
    sd = KZ.schuldendienst(c.a)
    eb = _ebitda_e3(c)
    if not sd or sd["nfv"] is None or eb is None:
        return _fehlt("Nettofinanzverschuldung oder EBITDA (E3 + Abschreibungen) fehlt")
    if eb <= 0:
        return _ok(0, "Nettoverschuldung ÷ EBITDA (E3), EBITDA ≤ 0", "", c.h_jahr("bankverbindlichkeiten", "ebit"))
    x = sd["nfv"] / eb
    n = _treppe_gross(x, ((5, 0), (4, 1), (3, 2), (2, 3), (1, 4)))
    return _ok(n, "Nettofinanzverschuldung ÷ (E3 + AfA); ohne Pensionen und Leasing", _pz(x, 2) + "×",
               c.h_jahr("bankverbindlichkeiten", "liquide_mittel", "ebit", "abschreibungen") + c.h_nor())


def _liq02(c):
    ek, bs = c.roh("eigenkapital"), c.roh("bilanzsumme")
    if ek is None or not bs:
        return _fehlt("Eigenkapital oder Bilanzsumme fehlt")
    gd = (F.finanzierung(c.a)["gesellschafterdarlehen"] or {}).get("mit_rangruecktritt") or 0.0
    x = (ek + gd) / bs * 100
    n = _treppe_klein(x, ((0, 0), (10, 1), (20, 2), (30, 3), (40, 4)))
    return _ok(n, "(Eigenkapital + Gesellschafterdarlehen mit Rangrücktritt) ÷ Bilanzsumme", f"{_pz(x)} %",
               c.h_jahr("eigenkapital", "bilanzsumme"))


def _liq03(c):
    lm, fo, vk = c.roh("liquide_mittel"), c.roh("forderungen_lul"), c.roh("verbindlichkeiten_kurzfristig")
    if None in (lm, fo) or not vk:
        return _fehlt("liquide Mittel, Forderungen LuL oder kurzfristige Verbindlichkeiten fehlen")
    x = (lm + fo) / vk
    n = _treppe_klein(x, ((0.7, 0), (0.9, 1), (1.0, 2), (1.2, 3), (1.5, 4)))
    return _ok(n, "(liquide Mittel + Forderungen LuL) ÷ kurzfristige Verbindlichkeiten", _pz(x, 2),
               c.h_jahr("liquide_mittel", "forderungen_lul", "verbindlichkeiten_kurzfristig"))


def _liq04(c):
    from handwerk import kennzahlen as KZ
    sd = KZ.schuldendienst(c.a)
    eb = _ebitda_e3(c)
    if not sd or sd["kapitaldienst"] is None or eb is None:
        return _fehlt("Kapitaldienst (FIN-05/06) oder EBITDA (E3 + AfA) fehlt")
    if sd["kapitaldienst"] == 0:
        return _ok(5, "kein Kapitaldienst", "0 €", c.h_frage("FIN-05"))
    x = eb / sd["kapitaldienst"]
    n = _treppe_klein(x, ((1.0, 0), (1.1, 1), (1.2, 2), (1.4, 3), (1.8, 4)))
    return _ok(n, "(E3 + AfA) ÷ Kapitaldienst", _pz(x, 2), c.h_jahr("ebit", "abschreibungen") + c.h_frage("FIN-05"))


def _liq05(c):
    from handwerk import kennzahlen as KZ
    x = KZ.berechnen(c.a, c.j)["dso"]["wert"] if c.j else None
    if x is None:
        return _fehlt("Forderungen oder Umsatz fehlen")
    n = _treppe_gross(x, ((120, 0), (90, 1), (70, 2), (50, 3), (35, 4)))
    return _ok(n, f"DSO {c.j}", f"{_pz(x, 0)} Tage", c.h_jahr("forderungen_lul", "umsatz"))


def _liq07(c):
    bw = F.bwa_auswertung(c.a)
    u, e = c.roh("umsatz"), c.roh("ebit")
    if not bw["tief"] or None in (u, e) or u - e <= 0:
        return _fehlt("Kontostände (BWA) oder Monatskosten ((Umsatz − EBIT) ÷ 12) fehlen")
    m, k = bw["tief"]
    x = k / ((u - e) / 12)
    n = _treppe_klein(x, ((0, 0), (0.25, 1), (0.5, 2), (1, 3), (2, 4)))
    return _ok(n, "tiefster Kontostand der letzten 12 BWA-Monate ÷ Monatskosten", f"{_pz(x, 2)} ({m})",
               ["dokument"] + c.h_jahr("umsatz", "ebit"))


def _inh01(c):
    from handwerk import organisation as O
    ix = O.index(c.a, c.profil)
    if ix["wert"] is None:
        return _fehlt("Inhaberabhängigkeitsindex nicht berechenbar")
    x = ix["wert"]
    n = 5 if x <= 20 else 4 if x <= 35 else 3 if x <= 50 else 2 if x <= 65 else 1 if x <= 80 else 0
    return _ok(n, "Inhaberabhängigkeitsindex (05 · 5.8), invers", _pz(x, 0) + (" (vorläufig)" if ix["vorlaeufig"] else ""),
               c.h_frage(*[f"INH-A{i:02d}" for i in range(1, 18)], "INH-13", "INH-14"))


def _inh02(c):
    x = c.zahl("INH-13")
    if x is None:
        return _fehlt("INH-13 fehlt")
    n = _treppe_gross(x, ((60, 0), (40, 1), (25, 2), (15, 3), (5, 4)))
    return _ok(n, "INH-13 inhabergebundener Kundenumsatz", f"{_pz(x)} %", c.h_frage("INH-13"))


def _inh06(c):
    from handwerk import organisation as O
    au = O.ausfall(c.a, c.profil)
    d = next((x for x in au.get("dauern", []) if x["dauer"] == "3 Monate"), None)
    if d is None or not any(O.aufgabe(c.a, f["id"]) for f in O.aufgaben_fragen()):
        return _fehlt("Aufgabenmatrix fehlt")
    x = len(d["ohne_vertretung"])
    n = 5 if x == 0 else _treppe_gross(x, ((8, 0), (6, 1), (4, 2), (2, 3), (0, 4)))
    return _ok(n, "Aufgaben ohne Vertretung bei 3 Monaten Ausfall", str(x),
               c.h_frage(*[f"INH-A{i:02d}" for i in range(1, 18)]))


FACHKRAFT = ("geselle", "meister", "techniker", "ingenieur", "facharbeiter")


def _mit01(c):
    from handwerk import geschaeft as G
    z = G._liste(c.a, "PER-01") or []
    prod = [x for x in z if str(F._spalte(x, "produktiv") or "").strip().lower() in ("ja", "j", "x", "1")
            and "azubi" not in str(F._spalte(x, "Qualifikation") or "").lower()]
    if not prod:
        return _fehlt("Mitarbeiterliste PER-01 mit produktiven Mitarbeitern fehlt")
    fk = [x for x in prod if any(q in str(F._spalte(x, "Qualifikation") or "").lower() for q in FACHKRAFT)]
    x = len(fk) / len(prod) * 100
    n = _treppe_klein(x, ((40, 0), (55, 1), (65, 2), (75, 3), (85, 4)))
    return _ok(n, "Gesellen, Meister, Techniker ÷ produktive Köpfe (ohne Azubis)", f"{_pz(x, 0)} % ({len(fk)}/{len(prod)})",
               c.h_frage("PER-01"))


def _mit03(c):
    from handwerk import kennzahlen as KZ
    xs = [KZ.berechnen(c.a, j)["fluktuation"]["wert"] for j in c.js[-3:]]
    xs = [x for x in xs if x is not None]
    if not xs:
        return _fehlt("Personalabgänge und Ø Belegschaft fehlen")
    x = sum(xs) / len(xs)
    n = _treppe_gross(x, ((25, 0), (18, 1), (13, 2), (9, 3), (5, 4)))
    return _ok(n, "Ø Fluktuation", f"{_pz(x)} % ({len(xs)} J.)", c.h_jahr("abgaenge", "belegschaft_durchschnitt",
                                                                          jahre=c.js[-3:]))


def _fue02(c):
    x = c.zahl("FUE-04")
    if x is None:
        return _fehlt("Vertretungsnote FUE-04 fehlt (Führungsrollen)")
    return _ok(int(round(x)), "beste Vertretungsnote FUE-04", _pz(x, 0), c.h_frage("FUE-04"))


def _fue04(c):
    from handwerk import organisation as O
    fu = O.fuehrung(c.a)
    if not fu["rollen"] and not fu["bedarf"]:
        return _fehlt("Führungsebene nicht erfasst")
    e3 = c.e("E3")
    if not e3 or e3 <= 0:
        return _fehlt("E3 (positiv) fehlt")
    lfd = sum(O.bedarf_kosten(b, c.profil)["laufend"] for b in fu["bedarf"])
    x = lfd / e3 * 100
    n = _treppe_gross(x, ((60, 0), (40, 1), (25, 2), (15, 3), (5, 4)))
    return _ok(n, "laufende Kosten zusätzlicher Führung ÷ E3", f"{_pz(x)} %", ["berechnet"] + c.h_jahr("ebit"))


def _kun(c, key, stufen, name):
    from handwerk import geschaeft as G
    ku = G.kunden(c.a)
    if not ku["vorhanden"] or ku.get(key) is None:
        return _fehlt(ku.get("grund") or "Kundenumsätze unvollständig")
    x = ku[key]
    return _ok(stufen(x), f"{name} ÷ Umsatz {ku['jahr']}", f"{_pz(x)} %", c.h_frage("KUN-04") + c.h_jahr("umsatz"))


def _kun01(c):
    return _kun(c, "top1", lambda x: 0 if x > 35 else 1 if x > 25 else 2 if x > 15 else 3 if x > 10 else 4 if x > 5 else 5,
                "größter Kunde")


def _kun02(c):
    return _kun(c, "top5", lambda x: _treppe_gross(x, ((70, 0), (55, 1), (40, 2), (30, 3), (20, 4))), "Top-5-Kunden")


def _auf01(c):
    from handwerk import geschaeft as G
    au = G.auftragsbestand(c.a)
    s, g = _cluster_schwelle(c, SCHWELLE_REICHWEITE, "Schwelle Auftragsreichweite")
    if not au["vorhanden"] or au.get("reichweite_monate") is None or s is None:
        return _fehlt(g or au.get("grund") or "Auftragsreichweite nicht berechenbar")
    x = au["reichweite_monate"]
    return _ok(_verhaeltnis_note(x / s), "Reichweite (verbindlich gewichtet) ÷ Cluster-Schwelle", f"{_pz(x)} ÷ {s} Monate",
               c.h_frage("AUF-01") + c.h_jahr("umsatz"))


def _auf03(c):
    from handwerk import geschaeft as G
    pr = G.projekte(c.a)
    e3 = c.e("E3")
    if not pr["vorhanden"]:
        return _fehlt(pr.get("grund") or "Projektliste fehlt")
    if not e3 or e3 <= 0:
        return _fehlt("E3 (positiv) fehlt")
    v = -sum(p["ergebnis"] for p in pr["projekte"] if p.get("verlust") and p.get("ergebnis") is not None)
    x = v / e3 * 100
    n = 5 if v == 0 else _treppe_gross(x, ((50, 0), (30, 1), (15, 2), (5, 3), (0, 4)))
    return _ok(n, "Σ erwartete Projektverluste ÷ E3", f"{_pz(x)} %", c.h_frage("PRJ-01") + c.h_jahr("ebit"))


def _anl01(c):
    from handwerk import anlagen as AN
    from handwerk import kennzahlen as KZ
    eb = _ebitda_e3(c)
    if not AN.liste(c.a):
        return _fehlt("Anlagenverzeichnis fehlt")
    if not eb or eb <= 0:
        return _fehlt("EBITDA (E3 + AfA, positiv) fehlt")
    inv = AN.investitionsstau(c.a, KZ.stichtag(c.a))
    x = inv["horizonte"][36] / eb
    n = _treppe_gross(x, ((2.0, 0), (1.2, 1), (0.7, 2), (0.35, 3), (0.1, 4)))
    return _ok(n, "Investitionsstau 36 Monate ÷ EBITDA (E3)", _pz(x, 2) + "×", ["dokument"] + c.h_jahr("ebit"))


def _anl03(c):
    from handwerk import kennzahlen as KZ
    x = KZ.berechnen(c.a, c.j)["fahrzeugalter"]["wert"] if c.j else None
    s, g = _cluster_schwelle(c, SCHWELLE_FAHRZEUGALTER, "Schwelle Fahrzeugalter")
    if x is None or s is None:
        return _fehlt(g or "Fahrzeugalter fehlt")
    n = _treppe_gross(x / s, ((1.5, 0), (1.25, 1), (1.0, 2), (0.8, 3), (0.6, 4)))
    return _ok(n, "Ø Fahrzeugalter ÷ Cluster-Schwelle", f"{_pz(x)} ÷ {s} Jahre", ["dokument"])


def _rec02(c):
    from handwerk import geschaeft as G
    gw = G.gewaehrleistung(c.a)
    e3 = c.e("E3")
    if not gw["vorhanden"]:
        return _fehlt(gw.get("grund") or "Gewährleistungskataster fehlt")
    if not e3 or e3 <= 0:
        return _fehlt("E3 (positiv) fehlt")
    x = gw["summe"]["wahrscheinlich"] / e3 * 100
    n = _treppe_gross(x, ((100, 0), (50, 1), (25, 2), (10, 3), (3, 4)))
    return _ok(n, "Gewährleistung wahrscheinlich ÷ E3", f"{_pz(x)} %", c.h_frage("GEW-02") + c.h_jahr("ebit"))


def _vq(kid):
    def f(c):
        vq = c.a.get("vorqualifizierung") or {}
        n = (vq.get("noten") or {}).get(kid)
        if n is None:
            return _fehlt("Vorqualifizierung (Stufe 2) ohne Note")
        return _ok(n, "aus der Vorqualifizierung (Zielprofil)", "", c.h_frage("VQ-02") or ["dokument"])
    return f


def _pre(kid):
    def f(c):
        bs = c.a.get("bewertung_status") or {}
        n = (bs.get("pre_noten") or {}).get(kid)
        if n is None:
            return _fehlt("im Bewertungsteil 🔒 nicht berechenbar (Kaufpreisvorstellung, Grenzpreis bzw. "
                          "Finanzierungsparameter fehlen)")
        return _ok(n, "aus dem Bewertungsteil (nur Note, Beträge bleiben verschlüsselt)", "", ["berechnet"])
    return f



# ---------------------------------------------------------------- Etappe 4a: Personal, Kultur, Pruefpunkte
# Zwischenstufen gleichmaessig zwischen den Ankern 0 / 3 / 5 (Vorgabe ohne Quelle)

def _mit02(c):
    from handwerk import personal as PE
    r = PE.ruhestand(c.a)
    if not r["vorhanden"]:
        return _fehlt(r["grund"])
    stufen = ((35, 0), (26.5, 1), (18, 2), (12, 3), (6, 4))
    if r["anteil_per13"] is not None:
        return _ok(_treppe_gross(r["anteil_per13"], stufen), "Ruhestandsabgänge 5 J. (PER-13) ÷ Köpfe",
                   f"{_pz(r['anteil_per13'])} % ({r['per13']:g}/{r['koepfe']})", c.h_frage("PER-13", "PER-01"))
    lo, hi = _treppe_gross(r["anteil_max"], stufen), _treppe_gross(r["anteil_min"], stufen)
    if lo != hi:
        return _fehlt(f"Spanne {_pz(r['anteil_min'])}–{_pz(r['anteil_max'])} % aus Altersbändern ergibt Note {lo}–{hi}; "
                      "erwartete Abgänge als Annahme in PER-13 eintragen")
    return _ok(lo, "Anteil Altersband 60+ (bis 55–59 und ohne Band) an den Köpfen",
               f"{_pz(r['anteil_min'])}–{_pz(r['anteil_max'])} %", ["annahme"])


def _mit05(c):
    from handwerk import personal as PE
    sp = PE.schluesselpersonen(c.a, c.profil)
    if not sp["anzahl"]:
        return _fehlt("keine Schlüsselpersonen erfasst (PER-11 oder Führungsrollen)")
    h, m, u = sp["je_risiko"]["hoch"], sp["je_risiko"]["mittel"], sp["je_risiko"]["unbekannt"]
    if h >= 2:
        n = 0
    elif u:
        return _fehlt(f"{u} Schlüsselperson(en) ohne Abwanderungsrisiko")
    else:
        n = 3 if h == 1 else 4 if m else 5
    return _ok(n, "Schlüsselpersonen mit hohem Abwanderungsrisiko (≥ 2 → 0, 1 → 3, nur mittel → 4, keine → 5)",
               f"hoch {h}, mittel {m}, gering {sp['je_risiko']['gering']}", c.h_frage("PER-11") or ["einschaetzung_pruefer"])


def _mit06(c):
    x = c.zahl("PER-04")
    if x is None:
        return _fehlt("Krankenquote PER-04 nicht erfasst")
    return _ok(_treppe_gross(x, ((10, 0), (8.25, 1), (6.5, 2), (5, 3), (3.5, 4))), "Krankenquote (aggregiert)",
               f"{_pz(x)} %", c.h_frage("PER-04"))


def _mit07(c):
    from handwerk import personal as PE
    u = PE.ueberstunden(c.a)
    if not u["vorhanden"]:
        return _fehlt(u["grund"])
    x = u["stunden_je_ma"]
    return _ok(_treppe_gross(x, ((160, 0), (120, 1), (80, 2), (40, 3), (20, 4))), "Überstunden je Mitarbeiter (PER-05 ÷ Köpfe)",
               f"{_pz(x, 0)} h", c.h_frage("PER-05", "PER-01"))


def _rec_pp(kid):
    def f(c):
        from handwerk import pruefpunkte as PP
        n, eingang, grund, herk = PP.kriterium_note(c.a, kid)
        if n is None:
            return _fehlt(grund)
        return _ok(n, "aus dem Status der Prüfpunkte (kritisch → 0, auffällig → 3, unauffällig → 5)", eingang, herk)
    return f


def _kul(kid):
    def f(c):
        from handwerk import personal as PE
        n, eingang, grund, herk = PE.kultur_kriterium(c.a, kid)
        if n is None:
            return _fehlt(grund)
        return _ok(n, "Ø der Kulturmerkmale (je Merkmal nach Datenqualität der Quellen gewichtet)", eingang, herk)
    return f


# ---------------------------------------------------------------- Etappe 4b: Markt, Zukunft, Synergien, Strategic Fit

def _mar03(c):
    x = c.zahl("MAR-04")
    if x is None:
        return _fehlt("Förderanteil MAR-04 (% Umsatz) nicht erfasst")
    return _ok(_treppe_gross(x, ((50, 0), (35, 1), (20, 2), (10, 3), (3, 4))), "Förderanteil am Umsatz",
               f"{_pz(x)} %", c.h_frage("MAR-04"))


def _mar04(c):
    from handwerk import strategie as SG
    z = SG.zukunft(c.a)
    if z["treiber"] < SG.ZUK_MIN_TREIBER:
        return _fehlt(f"Zukunftsmatrix ZUK-01: {z['treiber']} von {len(SG.TREIBER)} Treibern eingeschätzt "
                      f"(mind. {SG.ZUK_MIN_TREIBER})")
    n = max(0, min(5, int(2.5 + 1.25 * z["mittel"] + 0.5)))
    return _ok(n, "Ø Wirkung aller Treiber und Horizonte (−2 → 0, 0 → 3, +2 → 5)",
               f"Ø {z['mittel']:+.2f} ({z['treiber']} Treiber)".replace(".", ","), c.h_frage("ZUK-01"))


def _str03(c):
    from handwerk import strategie as SG
    sy = SG.synergien(c.a)
    if not sy["vorhanden"]:
        return _fehlt("Synergieregister SYN-01/SYN-02 leer")
    e4 = c.e("E4")
    if not e4 or e4 <= 0:
        return _fehlt("E4 (positiv) fehlt")
    x = sy["netto"] / e4 * 100
    n = 0 if x < 0 else 1 if x == 0 else _treppe_klein(x, ((5, 2), (10, 3), (20, 4)))
    return _ok(n, "Netto-Synergien je Jahr (ohne Ideen) ÷ E4", f"{_pz(x)} %", c.h_frage("SYN-01", "SYN-02")
               + c.h_jahr("ebit"))


def _str05(c):
    from handwerk import strategie as SG
    i = SG.integration(c.a, c.profil)
    if i["verhaeltnis"] is None:
        return _fehlt(i["grund"])
    r = i["verhaeltnis"]
    return _ok(_treppe_gross(r, ((1.5, 0), (1.2, 1), (1.0, 2), (0.7, 3), (0.4, 4))),
               "benötigte ÷ freie Integrationskapazität", f"{i['bedarf']:g} ÷ {i['frei']:g} Personentage",
               c.h_frage(i["quelle"]) or ["einschaetzung_pruefer"])


def _str06(c):
    from handwerk import strategie as SG
    b = SG.beitrag(c.a)
    if b["n"] < SG.BEITRAG_MIN:
        return _fehlt(f"Strategischer Beitrag SYN-05: {b['n']} von {len(SG.BEITRAG)} Dimensionen bewertet "
                      f"(mind. {SG.BEITRAG_MIN})")
    return _ok(int(b["mittel"] + 0.5), "Ø Noten des strategischen Beitrags", f"Ø {_pz(b['mittel'], 2)} ({b['n']} Dim.)",
               c.h_frage("SYN-05"))

def _prz01(c):
    from handwerk import prozesse as PZ
    r = PZ.raster(c.a)
    if not r["ausreichend"]:
        return _fehlt(f"Prozessraster PRZ-01: {r['bewertet']} von {r['zutreffend']} zutreffenden Prozessen bewertet "
                      f"(mind. die Hälfte)")
    return _ok(int(r["mittel"] + 0.5), "Ø aller Noten des Prozessrasters (n. a. ausgenommen)",
               f"Ø {_pz(r['mittel'], 2)} ({r['bewertet']} Prozesse)", c.h_frage("PRZ-01"))


def _prz02(c):
    from handwerk import prozesse as PZ
    if not PZ.kopfmonopole_bekannt(c.a):
        return _fehlt("Kopfmonopole: PRZ-02 nicht erfasst und Prozessraster nicht ausreichend bewertet")
    n = len(PZ.kopfmonopole(c.a))
    return _ok(_treppe_gross(n, ((8, 0), (5, 1), (3, 2), (1, 3), (0, 4))), "Prozesse nur im Kopf einer Person",
               f"{n} Prozesse", c.h_frage("PRZ-01", "PRZ-02") or ["beobachtung_pruefer"])


def _prz03(c):
    from handwerk import prozesse as PZ
    r = PZ.it_reifegrad(c.a)
    if not r["erfasst"]:
        return _fehlt("IT-Checkliste nicht ausgefüllt")
    lo, hi = int(r["min"] / 20 + 0.5), int(r["max"] / 20 + 0.5)
    if lo != hi:
        return _fehlt(f"IT-Reifegrad zwischen {r['min']:.0f} und {r['max']:.0f} – {len(r['offen'])} "
                      f"{'Punkt' if len(r['offen']) == 1 else 'Punkte'} unbekannt "
                      f"(Note {lo}–{hi})")
    return _ok(lo, "IT-Reifegrad ÷ 20 (Anteil erfüllter Punkte der IT-Checkliste)",
               f"{r['min']:.0f} von 100" + (f" (Spanne bis {r['max']:.0f})" if r["offen"] else ""),
               ["einschaetzung_pruefer"])


AUTO = {"ERT-01": _ert01, "ERT-02": _ert02, "ERT-03": _ert03, "ERT-05": _ert05, "ERT-06": _ert06, "ERT-07": _ert07,
        "ERT-08": _ert08, "LIQ-01": _liq01, "LIQ-02": _liq02, "LIQ-03": _liq03, "LIQ-04": _liq04, "LIQ-05": _liq05,
        "LIQ-07": _liq07, "INH-01": _inh01, "INH-02": _inh02, "INH-06": _inh06, "MIT-01": _mit01, "MIT-03": _mit03,
        "FUE-02": _fue02, "FUE-04": _fue04, "KUN-01": _kun01, "KUN-02": _kun02, "AUF-01": _auf01, "AUF-03": _auf03,
        "ANL-01": _anl01, "ANL-03": _anl03, "REC-02": _rec02, "STR-01": _vq("STR-01"), "STR-02": _vq("STR-02"),
        **{k: _pre(k) for k in PRE_AUS_BEWERTUNGSTEIL},
        "MIT-02": _mit02, "MIT-05": _mit05, "MIT-06": _mit06, "MIT-07": _mit07,
        **{k: _rec_pp(k) for k in ("REC-01", "REC-03", "REC-04", "REC-05", "REC-07", "REC-08")},
        **{k: _kul(k) for k in ("KUL-01", "KUL-02", "KUL-03", "KUL-05")},
        "MAR-03": _mar03, "MAR-04": _mar04, "STR-03": _str03, "STR-05": _str05, "STR-06": _str06,
        "PRZ-01": _prz01, "PRZ-02": _prz02, "PRZ-03": _prz03}


# ---------------------------------------------------------------- Pre-Noten aus dem Bewertungsteil

def pre_noten(preis, grenzpreis, ek_wert, dscr_bear):
    """PRE-01/02/05 (nur Noten). Fehlende Groessen -> None."""
    def q(p, b):
        if p is None or not b or b <= 0:
            return None
        return _treppe_gross(p / b, ((1.4, 0), (1.2, 1), (1.1, 2), (1.0, 3), (0.8, 4)))
    d = None if dscr_bear is None else _treppe_klein(dscr_bear, ((1.0, 0), (1.1, 1), (1.2, 2), (1.3, 3), (1.5, 4)))
    return {"PRE-01": q(preis, grenzpreis), "PRE-02": q(preis, ek_wert), "PRE-05": d}


# ---------------------------------------------------------------- Eintraege des Pruefers

def eintraege(a):
    return a.setdefault("kriterien", {})


def vier_augen_na(k):
    return _g(k) >= 2 or k["bereich"] in VIER_AUGEN_BEREICHE


def note_setzen(a, kid, *, status, note=None, grundlage="", nachweis="", begruendung="", sicherheit="mittel",
                nutzer, rolle=""):
    """Eintragung des Pruefers. status: bewertet | unbekannt | na. Begruendung ist immer Pflicht."""
    kat = katalog()
    if kid not in kat:
        raise ScoringFehler(f"Unbekanntes Kriterium {kid}.")
    if status not in STATUS:
        raise ScoringFehler("Status: bewertet, unbekannt oder n. a.")
    if not str(begruendung or "").strip():
        raise ScoringFehler(f"{kid}: Begründung ist Pflicht.")
    if sicherheit not in SICHERHEIT:
        raise ScoringFehler("Bewertungssicherheit: hoch, mittel oder gering.")
    if status == "bewertet":
        if note is None or note not in range(6):
            raise ScoringFehler(f"{kid}: Note 0–5 angeben.")
        if grundlage not in GRUNDLAGEN:
            raise ScoringFehler(f"{kid}: Grundlage (Herkunft des Nachweises) wählen.")
        if kid in QUELLE_PFLICHT and not str(nachweis or "").strip():
            raise ScoringFehler(f"{kid}: Quelle ist Pflicht (Feld Nachweis, z. B. Statistisches Landesamt, Stand …).")
    else:
        note = None
    alt = eintraege(a).get(kid)
    auto = AUTO[kid](_Ctx(a, None))["note"] if kid in AUTO else None
    neu = {"status": status, "note": note, "grundlage": grundlage if status == "bewertet" else "",
           "nachweis": str(nachweis or "").strip(), "begruendung": str(begruendung).strip(), "sicherheit": sicherheit,
           "von": nutzer, "am": W.jetzt(), "na_freigabe": None}
    if alt and {k: alt.get(k) for k in ("status", "note", "grundlage", "nachweis", "begruendung", "sicherheit")} == \
            {k: neu[k] for k in ("status", "note", "grundlage", "nachweis", "begruendung", "sicherheit")}:
        return False
    eintraege(a)[kid] = neu
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"kriterium/{kid}", aktion="bewertet",
                    alt={"status": alt["status"], "note": alt["note"]} if alt else None,
                    neu={"status": status, "note": note, "automatische_note": auto}, begruendung=neu["begruendung"])
    return True


def na_freigeben(a, kid, *, nutzer, rolle=""):
    e = eintraege(a).get(kid)
    if not e or e["status"] != "na":
        raise ScoringFehler(f"{kid} ist nicht als n. a. eingetragen.")
    if e.get("na_freigabe"):
        return False
    if e["von"] == nutzer:
        raise ScoringFehler("Vier-Augen-Prinzip: n. a. muss eine andere Person freigeben.")
    e["na_freigabe"] = {"von": nutzer, "am": W.jetzt()}
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"kriterium/{kid}", aktion="n. a. freigegeben")
    return True


def eintrag_loeschen(a, kid, *, nutzer, rolle="", begruendung=""):
    """Zurueck zur automatischen Note bzw. zu unbekannt."""
    alt = eintraege(a).pop(kid, None)
    if alt is None:
        return False
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"kriterium/{kid}", aktion="Eintrag entfernt",
                    alt={"status": alt["status"], "note": alt["note"]}, begruendung=begruendung)
    return True


# ---------------------------------------------------------------- Auswertung je Kriterium

def kriterien(a, profil=None):
    """{kid: {id, bereich, kriterium, gewicht, note, status, quelle, auto, eintrag, q, grund, vier_augen}}.
    status: bewertet | unbekannt | na | na_offen (n. a. wartet auf zweite Person -> zaehlt als unbekannt)."""
    c = _Ctx(a, profil)
    ein = a.get("kriterien") or {}
    aus = {}
    for kid, k in katalog().items():
        if kid in AUTO:
            auto = AUTO[kid](c)
        elif kid in OFFEN_GRUND:
            auto = _fehlt("Ableitung nicht möglich: " + OFFEN_GRUND[kid])
        else:
            auto = None                                     # manuelles Kriterium
        e = ein.get(kid)
        r = {"id": kid, "bereich": k["bereich"], "kriterium": k["kriterium"], "gewicht": _g(k), "auto": auto,
             "eintrag": e, "vier_augen": vier_augen_na(k), "anker": (k["anker_0"], k["anker_3"], k["anker_5"])}
        if e:
            if e["status"] == "na":
                ok = e.get("na_freigabe") or not r["vier_augen"]
                r.update(status="na" if ok else "na_offen", note=None, quelle="manuell", q=0.0,
                         grund="" if ok else "n. a. wartet auf Freigabe durch eine zweite Person")
            elif e["status"] == "unbekannt":
                r.update(status="unbekannt", note=None, quelle="manuell", q=0.0, grund=e["begruendung"])
            else:
                ueber = auto is not None and auto["note"] is not None and auto["note"] != e["note"]
                r.update(status="bewertet", note=e["note"], quelle="übersteuert" if ueber else "manuell",
                         q=W.QUALITAET.get(e["grundlage"], 0.0), grund="")
        elif auto and auto["note"] is not None:
            r.update(status="bewertet", note=auto["note"], quelle="automatisch",
                     q=min(W.QUALITAET.get(h, 0.4) for h in auto["herkunft"]), grund="")
        else:
            r.update(status="unbekannt", note=None, quelle="automatisch" if auto else "manuell", q=0.0,
                     grund=auto["grund"] if auto else "noch nicht bewertet (manuelles Kriterium)")
        aus[kid] = r
    return aus


# ---------------------------------------------------------------- Score

def _teilmenge(muster, kr):
    ids = []
    for m in muster:
        ids += [k for k in kr if (k.startswith(m[:-1]) if m.endswith("*") else k == m)]
    return ids


def _note_ueber(ids, kr, ersatz=None):
    """(punkte 0-100 | None, abdeckung %) ueber Kriterien; ersatz = Note fuer unbekannte (Bandbreite)."""
    num = den = bek = alle = 0.0
    for kid in ids:
        r = kr[kid]
        if r["status"] == "na":
            continue
        w = r["gewicht"]
        alle += w
        n = r["note"] if r["status"] == "bewertet" else ersatz
        if r["status"] == "bewertet":
            bek += w
        if n is not None:
            num += w * n
            den += w
    abdeckung = bek / alle * 100 if alle else 0.0
    return (num / den / 5 * 100 if den else None), abdeckung


def bereiche(a, kr, ersatz=None):
    """{b: {name, gewicht, punkte, abdeckung, bewertbar, n_bewertet, n_unbekannt, n_na}}."""
    gew = bereichsgewichte(a)
    kat_b = bereiche_katalog()
    aus = {}
    for b, g in gew.items():
        ids = [k for k, r in kr.items() if r["bereich"] == b]
        p, ab = _note_ueber(ids, kr, ersatz)
        bewertbar = p is not None and (ersatz is not None or ab >= ABDECKUNG_MIN)
        aus[b] = {"name": kat_b[b]["name"], "gewicht": g, "punkte": p, "abdeckung": ab, "bewertbar": bewertbar,
                  "n_bewertet": sum(kr[k]["status"] == "bewertet" for k in ids),
                  "n_unbekannt": sum(kr[k]["status"] in ("unbekannt", "na_offen") for k in ids),
                  "n_na": sum(kr[k]["status"] == "na" for k in ids)}
    return aus


def _gesamt(bs):
    xs = [(d["gewicht"], d["punkte"]) for d in bs.values() if d["bewertbar"]]
    g = sum(w for w, _ in xs)
    return sum(w * p for w, p in xs) / g if g else None


def datenqualitaet(a, kr):
    """6.6: 100 × Σ w q ÷ Σ w ueber relevante Kriterien; w = Anteil des Kriteriums am Score."""
    gew = bereichsgewichte(a)
    num = den = 0.0
    for b, g in gew.items():
        ids = [k for k, r in kr.items() if r["bereich"] == b and r["status"] != "na"]
        s = sum(kr[k]["gewicht"] for k in ids)
        for k in ids:
            w = g * kr[k]["gewicht"] / s
            num += w * kr[k]["q"]
            den += w
    return num / den * 100 if den else 0.0


def klasse(punkte):
    if punkte is None:
        return None
    return next(t for g, t in KLASSEN if punkte >= g)


def _rang(t):
    return [x for _, x in KLASSEN].index(t)


def grenzen_zwischen(lo, hi):
    return sum(1 for g in GRENZEN if lo < g <= hi)


def bewerten(a, profil=None):
    """Gesamtergebnis in der Reihenfolge 6.1."""
    from handwerk import organisation as O
    from handwerk import redflags as RF
    kr = kriterien(a, profil)
    noten = {k: r["note"] for k, r in kr.items()}
    rf = RF.lage(a, noten, profil)
    bs = bereiche(a, kr)
    score = _gesamt(bs)
    lo, hi = _gesamt(bereiche(a, kr, 0)), _gesamt(bereiche(a, kr, 5))
    dq = datenqualitaet(a, kr)
    gruende = []
    if dq < DATENQUALITAET_MIN:
        gruende.append(f"Datenqualität {dq:.0f} < {DATENQUALITAET_MIN:.0f}")
    for b in KERNBEREICHE:
        if b in bs and not bs[b]["bewertbar"]:
            gruende.append(f"Bereich {b} ({bs[b]['name']}) nicht bewertbar (Abdeckung {bs[b]['abdeckung']:.0f} %)")
    if rf["r07_offen"]:
        gruende.append("R-07 fehlende Finanzunterlagen")
    if lo is not None and hi is not None and grenzen_zwischen(lo, hi) > 2:
        gruende.append(f"Bandbreite {lo:.0f}–{hi:.0f} überschreitet {grenzen_zwischen(lo, hi)} Klassengrenzen")
    if rf["k1_verdacht"]:
        gruende.append("Klasse-1-Red-Flag im Status Verdacht: " + ", ".join(rf["k1_verdacht"]))
    roh = klasse(score)
    endg, deckel = roh, []
    if rf["k1_bestaetigt"]:
        endg = "Nicht geeignet"
        deckel.append("bestätigte Klasse 1: " + ", ".join(rf["k1_bestaetigt"]))
    elif rf["k2_offen"] and endg is not None and _rang(endg) < _rang(KLASSE_AUFLAGEN):
        endg = KLASSE_AUFLAGEN
        deckel.append("offene Klasse 2: " + ", ".join(rf["k2_offen"]))
    elif rf["k2_offen"]:
        deckel.append("offene Klasse 2: " + ", ".join(rf["k2_offen"]))
    teil = {}
    for name, d in TEILSCORES.items():
        if "bereiche" in d:
            sub = {b: v for b, v in bs.items() if b in d["bereiche"] or (b == "KOO" and "PRE" in d["bereiche"])}
            teil[name] = {"punkte": _gesamt(sub), "grund": "" if _gesamt(sub) is not None else "Bereiche nicht bewertbar"}
        else:
            p, ab = _note_ueber(_teilmenge(d["kriterien"], kr), kr)
            ok = p is not None and ab >= ABDECKUNG_MIN
            teil[name] = {"punkte": p if ok else None, "grund": "" if ok else f"Abdeckung {ab:.0f} % < {ABDECKUNG_MIN:.0f} %"}
    ix = O.index(a, profil)
    teil["Inhaberabhängigkeitsindex"] = {"punkte": ix["wert"], "grund": "" if ix["wert"] is not None else
                                         "nicht berechenbar", "hinweis": "hoch = abhängig (nicht invertiert)"}
    from handwerk import risiken as RI
    ri = RI.auswertung(a)
    teil["Risikoscore"] = {"punkte": ri["score"], "grund": ri["grund"],
                           "hinweis": "100 − Σ offene Erwartungswerte ÷ E4; nicht im Gesamtscore"}
    teil["Datenqualität"] = {"punkte": dq, "grund": ""}
    return {"kriterien": kr, "bereiche": bs, "score": score, "bandbreite": (lo, hi), "datenqualitaet": dq,
            "nicht_abschliessend": gruende, "klasse_roh": roh, "klasse": endg, "deckel": deckel, "teilscores": teil,
            "redflags": rf, "kooperation": kooperation(a), "cluster": cluster_mix(a),
            "existenzbedrohend": ri["existenzbedrohend"]}
