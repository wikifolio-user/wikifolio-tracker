"""Investitionsrechner - reine Rechenlogik ohne Streamlit (Tests: test_investitionsrechner.py).

Bildet ab:
  1. Kauf: Startkapital auf eine oder mehrere Positionen (Anteil in %), zum aktuellen Kurs - wie viele Stueck
     (ganze oder Bruchstuecke), Kaufgebuehren, Rest auf dem Verrechnungskonto.
  2. Angenommene Wertsteigerung je Position in % p. a. (konstant, monatlich: (1 + g) ** (1/12) - 1).
  3. Feste monatliche Entnahme ab einem Startmonat. Gedeckt zuerst aus dem Verrechnungskonto (Rest, Ueberschuss
     aus Verkaeufen), dann durch Verkauf von Stuecken:
       - Bruchstuecke: anteilig aus allen Positionen (die Gewichtung bleibt erhalten),
       - nur ganze Stueck: aus der jeweils wertvollsten Position, aufgerundet; der Ueberschuss bleibt auf dem
         Verrechnungskonto (ohne Zinsen) fuer die naechsten Monate.
  4. Optional Abgeltungsteuer beim Verkauf: steuerpflichtiger Gewinn = (Kurs - Einstand) x Stueck x
     (1 - Teilfreistellung); je Kalenderjahr Sparerpauschbetrag; Verluste in den Verlusttopf. Die Entnahme ist
     netto - verkauft wird so viel, dass nach Steuer die Entnahme bleibt.
  5. Verlauf Monat fuer Monat und je Jahr, Pruefung (Ampel) und Loeser: groesste Entnahme bei Kapitalerhalt bzw.
     fuer einen Ziel-Endwert, noetige Wertsteigerung, noetiges Startkapital.

Modellrechnung mit konstanter Steigerung, ohne Kursschwankungen, ohne Verkaufsgebuehren, ohne Kirchensteuer -
keine Prognose und keine Anlageberatung. Es werden keine Orders ausgefuehrt.
"""
import base64
import datetime
import json
import math

STEUERSATZ = 26.375          # Abgeltungsteuer 25 % + Solidaritaetszuschlag 5,5 % darauf
PAUSCHBETRAG = 1000.0        # Sparerpauschbetrag je Person und Kalenderjahr
TEILFREISTELLUNG = (0, 15, 30)   # Aktien-ETF/-Fonds 30 %, Mischfonds 15 %, sonst 0 %
MAX_JAHRE = 60
MAX_POSITIONEN = 15

STANDARD = {"kapital": 100_000.0, "ganze": True, "gebuehr_fix": 0.0, "gebuehr_pct": 0.0,
            "entnahme": 500.0, "entnahme_start": 1, "jahre": 20, "steuer": False, "steuersatz": STEUERSATZ,
            "pauschbetrag": PAUSCHBETRAG, "ziel": 0.0, "start": "", "positionen": []}

GRUEN, GELB, ROT = "gruen", "gelb", "rot"
SYMBOL = {GRUEN: "🟢", GELB: "🟡", ROT: "🔴"}


# ------------------------------------------------------------------------------------------ Eingaben
def _zahl(x, std=0.0, lo=None, hi=None):
    try:
        x = float(str(x).replace(",", ".")) if isinstance(x, str) else float(x)
    except (TypeError, ValueError):
        return std
    if not math.isfinite(x):
        return std
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def bereinigen(p):
    """Eingaben pruefen und begrenzen -> vollstaendiges Parameter-dict."""
    p = p if isinstance(p, dict) else {}
    q = dict(STANDARD)
    q["kapital"] = _zahl(p.get("kapital"), STANDARD["kapital"], 0, 1e10)
    q["ganze"] = bool(p.get("ganze", STANDARD["ganze"]))
    q["gebuehr_fix"] = _zahl(p.get("gebuehr_fix"), 0.0, 0, 1e6)
    q["gebuehr_pct"] = _zahl(p.get("gebuehr_pct"), 0.0, 0, 10)
    q["entnahme"] = _zahl(p.get("entnahme"), STANDARD["entnahme"], 0, 1e8)
    q["entnahme_start"] = int(_zahl(p.get("entnahme_start"), 1, 1, MAX_JAHRE * 12))
    q["jahre"] = int(_zahl(p.get("jahre"), STANDARD["jahre"], 1, MAX_JAHRE))
    q["steuer"] = bool(p.get("steuer", False))
    q["steuersatz"] = _zahl(p.get("steuersatz"), STEUERSATZ, 0, 60)
    q["pauschbetrag"] = _zahl(p.get("pauschbetrag"), PAUSCHBETRAG, 0, 1e6)
    q["ziel"] = _zahl(p.get("ziel"), 0.0, 0, 1e12)
    start = str(p.get("start") or "")[:10]
    try:
        datetime.date.fromisoformat(start)
    except ValueError:
        start = ""
    q["start"] = start
    pos = []
    for x in (p.get("positionen") or [])[:MAX_POSITIONEN]:
        if not isinstance(x, dict):
            continue
        tf = int(_zahl(x.get("teilfreistellung"), 0, 0, 30))
        pos.append({"name": str(x.get("name") or "")[:120], "wkn": str(x.get("wkn") or "")[:20],
                    "isin": str(x.get("isin") or "")[:20], "instrument_id": str(x.get("instrument_id") or "")[:20],
                    "kurs": _zahl(x.get("kurs"), 0.0, 0, 1e9), "anteil": _zahl(x.get("anteil"), 0.0, 0, 100),
                    "steigerung": _zahl(x.get("steigerung"), 0.0, -50, 100),
                    "teilfreistellung": tf if tf in TEILFREISTELLUNG else 0})
    q["positionen"] = pos
    return q


def pruefen(p):
    """Fehler, die eine Rechnung verhindern -> Liste von Texten (leer = rechenbar)."""
    f = []
    if p["kapital"] <= 0:
        f.append("Startkapital fehlt.")
    if not p["positionen"]:
        f.append("Mindestens eine Position (WKN/ISIN) hinzufügen.")
    for x in p["positionen"]:
        if x["kurs"] <= 0:
            f.append(f"Kein Kurs für {x['name'] or x['wkn'] or 'Position'} – Kurs eintragen.")
    summe = sum(x["anteil"] for x in p["positionen"])
    if p["positionen"] and abs(summe - 100) > 0.01:
        f.append(f"Die Anteile ergeben {summe:.2f} % statt 100 %.".replace(".", ","))
    return f


def startdatum(p, heute=None):
    try:
        return datetime.date.fromisoformat(p.get("start") or "")
    except ValueError:
        return heute or datetime.date.today()


def plus_monate(d, m):
    j, mo = divmod(d.month - 1 + m, 12)
    return datetime.date(d.year + j, mo + 1, 1)


# ------------------------------------------------------------------------------------------ Kauf
def kauf(p):
    """Aufteilung des Startkapitals -> (positionen mit stueck/investiert/gebuehr/einstand, rest)."""
    aus, ausgegeben = [], 0.0
    for x in p["positionen"]:
        budget = p["kapital"] * x["anteil"] / 100.0
        stueck, gebuehr, invest = 0.0, 0.0, 0.0
        if budget > 0 and x["kurs"] > 0:
            netto = (budget - p["gebuehr_fix"]) / (1 + p["gebuehr_pct"] / 100.0)
            stueck = max(0.0, netto / x["kurs"])
            if p["ganze"]:
                stueck = float(math.floor(stueck + 1e-9))
            if stueck > 0:
                invest = stueck * x["kurs"]
                gebuehr = p["gebuehr_fix"] + invest * p["gebuehr_pct"] / 100.0
        kosten = invest + gebuehr
        ausgegeben += kosten
        aus.append(dict(x, stueck=stueck, investiert=invest, gebuehr=gebuehr, kosten=kosten,
                        einstand=(kosten / stueck) if stueck > 0 else 0.0, budget=budget,
                        rest_position=budget - kosten))
    return aus, p["kapital"] - ausgegeben


# ------------------------------------------------------------------------------------------ Simulation
def _brutto_fuer_netto(netto, quote, frei, satz):
    """Verkaufserloes G, der nach Steuer netto ergibt. quote = steuerpflichtiger Gewinn je Euro Verkauf,
    frei = noch freier Betrag (Pauschbetrag + Verlusttopf), satz als Anteil."""
    if quote <= 0 or satz <= 0 or quote * netto <= frei:
        return netto
    return (netto - frei * satz) / (1 - quote * satz)


def simulieren(p, steigerung_plus=0.0, entnahme=None, kapital=None, heute=None):
    """Monatliche Rechnung -> dict mit kauf, rest, monate (Liste), jahre (Liste), summen und Pruefung.
    steigerung_plus/entnahme/kapital ueberschreiben die Eingaben (fuer die Loeser)."""
    p = dict(p)
    if entnahme is not None:
        p["entnahme"] = entnahme
    if kapital is not None:
        p["kapital"] = kapital
    pos, cash = kauf(p)
    n = p["jahre"] * 12
    satz = p["steuersatz"] / 100.0 if p["steuer"] else 0.0
    start = startdatum(p, heute)
    st_ = [x["stueck"] for x in pos]
    kurs = [x["kurs"] for x in pos]
    einstand = [x["einstand"] for x in pos]
    faktor = [(1 + (x["steigerung"] + steigerung_plus) / 100.0) ** (1 / 12.0) if x["steigerung"] + steigerung_plus
              > -100 else 0.0 for x in pos]
    tf = [x["teilfreistellung"] / 100.0 for x in pos]
    frei_jahr, topf, jahr_akt = p["pauschbetrag"], 0.0, None
    monate, leer_monat = [], None
    summe_entnahme = summe_steuer = summe_verkauf = 0.0
    for m in range(1, n + 1):
        datum = plus_monate(start, m)
        if datum.year != jahr_akt:
            jahr_akt, frei_jahr = datum.year, p["pauschbetrag"]
        kurs = [k * f for k, f in zip(kurs, faktor)]
        soll = p["entnahme"] if m >= p["entnahme_start"] else 0.0
        bezahlt = steuer = verkauf = 0.0
        if soll > 0:
            aus_cash = min(cash, soll)
            cash -= aus_cash
            bezahlt = aus_cash
            offen = soll - aus_cash
            werte = [s * k for s, k in zip(st_, kurs)]
            if offen > 0.005 and sum(werte) > 1e-9:          # Reste unter einem halben Cent sind gedeckt
                if p["ganze"]:
                    while offen > 0.005 and any(s >= 1 for s in st_):
                        i = max((j for j in range(len(st_)) if st_[j] >= 1), key=lambda j: st_[j] * kurs[j])
                        quote = max(0.0, (kurs[i] - einstand[i]) / kurs[i] * (1 - tf[i])) if kurs[i] > 0 else 0.0
                        g = _brutto_fuer_netto(offen, quote, frei_jahr + topf, satz)
                        stk = min(st_[i], float(max(1, math.ceil(g / kurs[i] - 1e-9))))
                        erloes = stk * kurs[i]
                        gewinn = stk * (kurs[i] - einstand[i]) * (1 - tf[i])
                        stz, frei_jahr, topf = _versteuern(gewinn, frei_jahr, topf, satz)
                        st_[i] -= stk
                        verkauf += erloes
                        steuer += stz
                        netto = erloes - stz
                        nimm = min(netto, offen)
                        bezahlt += nimm
                        offen -= nimm
                        cash += netto - nimm
                    if offen > 0.005 and any(s > 0 for s in st_):      # nur noch Bruchstuecke uebrig
                        offen, bezahlt, verkauf, steuer, frei_jahr, topf = _anteilig(
                            offen, bezahlt, verkauf, steuer, st_, kurs, einstand, tf, frei_jahr, topf, satz)
                else:
                    offen, bezahlt, verkauf, steuer, frei_jahr, topf = _anteilig(
                        offen, bezahlt, verkauf, steuer, st_, kurs, einstand, tf, frei_jahr, topf, satz)
            if offen > 0.005 and leer_monat is None:
                leer_monat = m
        summe_entnahme += bezahlt
        summe_steuer += steuer
        summe_verkauf += verkauf
        depot = sum(s * k for s, k in zip(st_, kurs))
        monate.append({"monat": m, "datum": datum, "kurse": list(kurs), "stueck": list(st_), "depot": depot,
                       "cash": cash, "gesamt": depot + cash, "entnahme": bezahlt, "soll": soll, "steuer": steuer,
                       "verkauf": verkauf})
    return _auswerten(p, pos, monate, leer_monat, summe_entnahme, summe_steuer, summe_verkauf)


def _versteuern(gewinn, frei, topf, satz):
    """Gewinn (kann negativ sein) gegen Pauschbetrag und Verlusttopf -> (steuer, frei, topf)."""
    if gewinn < 0:
        return 0.0, frei, topf - gewinn
    rest = gewinn
    weg = min(rest, topf)
    topf -= weg
    rest -= weg
    weg = min(rest, frei)
    frei -= weg
    rest -= weg
    return rest * satz, frei, topf


def _anteilig(offen, bezahlt, verkauf, steuer, st_, kurs, einstand, tf, frei, topf, satz):
    """Bruchstuecke anteilig aus allen Positionen verkaufen, bis offen gedeckt (oder alles verkauft)."""
    werte = [s * k for s, k in zip(st_, kurs)]
    summe = sum(werte)
    if summe <= 1e-9:
        return offen, bezahlt, verkauf, steuer, frei, topf
    quote = sum(w * max(0.0, (k - e) / k * (1 - t)) for w, k, e, t in zip(werte, kurs, einstand, tf) if k > 0) / summe
    g = min(summe, _brutto_fuer_netto(offen, quote, frei + topf, satz))
    anteil = g / summe
    gewinn = 0.0
    for i in range(len(st_)):
        stk = st_[i] * anteil
        gewinn += stk * (kurs[i] - einstand[i]) * (1 - tf[i])
        st_[i] -= stk
    stz, frei, topf = _versteuern(gewinn, frei, topf, satz)
    netto = g - stz
    nimm = min(netto, offen)
    return offen - nimm, bezahlt + nimm, verkauf + g, steuer + stz, frei, topf


def _auswerten(p, pos, monate, leer_monat, summe_entnahme, summe_steuer, summe_verkauf):
    investiert = sum(x["kosten"] for x in pos)
    rest = p["kapital"] - investiert
    ende = monate[-1] if monate else {"gesamt": p["kapital"], "depot": investiert, "cash": rest}
    jahre = []
    for j in range(p["jahre"]):
        teil = monate[j * 12:(j + 1) * 12]
        if not teil:
            break
        anfang = monate[j * 12 - 1]["gesamt"] if j else p["kapital"]
        ent, stz = sum(x["entnahme"] for x in teil), sum(x["steuer"] for x in teil)
        endw = teil[-1]["gesamt"]
        jahre.append({"jahr": j + 1, "kalenderjahr": teil[-1]["datum"].year, "anfang": anfang, "ende": endw,
                      "entnahme": ent, "steuer": stz, "zuwachs": endw - anfang + ent,
                      "stueck": teil[-1]["stueck"], "kurse": teil[-1]["kurse"],
                      "gedeckt": all(x["entnahme"] >= x["soll"] - 1e-6 for x in teil)})
    gewinn = ende["gesamt"] + summe_entnahme - p["kapital"]
    if leer_monat is not None:
        ampel = ROT
    elif ende["gesamt"] >= p["kapital"] - 1e-6:
        ampel = GRUEN
    else:
        ampel = GELB
    erster_rueckgang = next((y["jahr"] for y in jahre if y["ende"] < y["anfang"] - 1e-6), None)
    return {"p": p, "kauf": pos, "rest": rest, "investiert": investiert, "monate": monate, "jahre": jahre,
            "endwert": ende["gesamt"], "summe_entnahme": summe_entnahme, "summe_steuer": summe_steuer,
            "summe_verkauf": summe_verkauf, "gewinn": gewinn, "leer_monat": leer_monat, "ampel": ampel,
            "erster_rueckgang": erster_rueckgang,
            "ziel_erreicht": None if not p["ziel"] else ende["gesamt"] >= p["ziel"] - 1e-6}


def monatszuwachs_start(p):
    """Wertzuwachs des Depots im ersten Monat (ohne Entnahme) - Vergleich mit der Entnahme."""
    pos, _ = kauf(p)
    return sum(x["stueck"] * x["kurs"] * ((1 + x["steigerung"] / 100.0) ** (1 / 12.0) - 1) for x in pos)


# ------------------------------------------------------------------------------------------ Loeser
def _bisektion(f, lo, hi, steigend, iter_=60):
    """Groesster (steigend=False) bzw. kleinster (steigend=True) x in [lo, hi] mit f(x) True. None, wenn
    nirgends erfuellt."""
    if steigend:
        if not f(hi):
            return None
        if f(lo):
            return lo
        for _ in range(iter_):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if f(mid) else (mid, hi)
        return hi
    if not f(lo):
        return None
    if f(hi):
        return hi
    for _ in range(iter_):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) else (lo, mid)
    return lo


def _haelt(p, ziel, **kw):
    r = simulieren(p, **kw)
    return r["leer_monat"] is None and r["endwert"] >= ziel - 0.005


def max_entnahme(p, ziel=None):
    """Groesste feste Monatsentnahme, bei der das Kapital bis zum Ende reicht und am Ende mindestens ziel
    (Standard: Startkapital = Kapitalerhalt) uebrig ist. -> Euro (auf den Cent abgerundet) oder None."""
    ziel = p["kapital"] if ziel is None else ziel
    hi = max(p["kapital"], 1.0)
    x = _bisektion(lambda e: _haelt(p, ziel, entnahme=e), 0.0, hi, steigend=False)
    return None if x is None else math.floor(x * 100) / 100


def noetige_steigerung(p, ziel):
    """Kleinster Zuschlag in Prozentpunkten auf alle angenommenen Steigerungen, mit dem ziel erreicht wird
    (bei der eingegebenen Entnahme) -> (Zuschlag, gewichtete Steigerung p. a.) oder None (ueber +100 Pp.)."""
    x = _bisektion(lambda d: _haelt(p, ziel, steigerung_plus=d), -50.0, 100.0, steigend=True)
    if x is None:
        return None
    gew = sum(z["anteil"] * (z["steigerung"] + x) for z in p["positionen"]) / 100.0
    return round(x, 2), round(gew, 2)


def noetiges_kapital(p, ziel):
    """Kleinstes Startkapital, mit dem die Entnahme gedeckt ist und ziel erreicht wird -> Euro oder None."""
    hi = max(p["kapital"], 1000.0)
    for _ in range(40):
        if _haelt(p, ziel, kapital=hi):
            break
        hi *= 2
    else:
        return None
    x = _bisektion(lambda k: _haelt(p, ziel, kapital=k), 0.0, hi, steigend=True)
    return None if x is None else math.ceil(x)


def gewichtete_steigerung(p):
    return sum(x["anteil"] * x["steigerung"] for x in p["positionen"]) / 100.0 if p["positionen"] else 0.0


# ------------------------------------------------------------------------------------------ Speichern / Link
def leer():
    return {"szenarien": []}


def szenarien_bereinigen(d):
    aus = leer()
    for s in (d.get("szenarien") or []) if isinstance(d, dict) else []:
        if isinstance(s, dict) and str(s.get("name") or "").strip():
            aus["szenarien"].append({"name": str(s["name"]).strip()[:80], "stand": str(s.get("stand") or "")[:19],
                                     "p": bereinigen(s.get("p"))})
    return aus


def szenario_setzen(d, name, p, stand):
    d = szenarien_bereinigen(d)
    name = str(name).strip()[:80]
    rest = [s for s in d["szenarien"] if s["name"] != name]
    return {"szenarien": [{"name": name, "stand": str(stand)[:19], "p": bereinigen(p)}] + rest}


def szenario_entfernen(d, name):
    d = szenarien_bereinigen(d)
    return {"szenarien": [s for s in d["szenarien"] if s["name"] != name]}


_KURZ = {"kapital": "k", "ganze": "g", "gebuehr_fix": "gf", "gebuehr_pct": "gp", "entnahme": "e",
         "entnahme_start": "es", "jahre": "j", "steuer": "s", "steuersatz": "ss", "pauschbetrag": "pb", "ziel": "z",
         "start": "d"}
_POS_KURZ = {"name": "n", "wkn": "w", "isin": "i", "instrument_id": "id", "kurs": "k", "anteil": "a",
             "steigerung": "g", "teilfreistellung": "t"}


def in_link(p):
    """Parameter -> kompakter Text fuer den Permanentlink (?ir=...)."""
    p = bereinigen(p)
    d = {_KURZ[k]: p[k] for k in _KURZ}
    d["p"] = [{_POS_KURZ[k]: x[k] for k in _POS_KURZ} for x in p["positionen"]]
    roh = json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode()
    return base64.urlsafe_b64encode(roh).decode().rstrip("=")


def aus_link(text):
    """Text aus dem Permanentlink -> Parameter (kaputt -> None)."""
    try:
        roh = base64.urlsafe_b64decode(str(text) + "=" * (-len(str(text)) % 4))
        d = json.loads(roh.decode())
    except (ValueError, TypeError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or len(str(text)) > 8000:
        return None
    lang = {v: k for k, v in _KURZ.items()}
    pos_lang = {v: k for k, v in _POS_KURZ.items()}
    p = {lang[k]: v for k, v in d.items() if k in lang}
    p["positionen"] = [{pos_lang[k]: v for k, v in x.items() if k in pos_lang}
                       for x in (d.get("p") or []) if isinstance(x, dict)]
    return bereinigen(p)
