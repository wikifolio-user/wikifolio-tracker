"""Lieferanten, Markt und Zukunft, Synergieregister, Strategic Fit (Etappe 4b, FA-25, FA-31 ... FA-35, FA-39, FA-40;
docs/handwerk/05_berechnungsmodell.md 5.11, 06_scoring.md).

- Lieferanten (LIE-01/03/04): Konzentration, Bindungen, Uebertragbarkeit. Der Einkaufsvergleich mit Verbund-
  Konditionen ist intern (a["einkauf"]) und geht nie in den Inhaber-Fragebogen. Netto-Einkaufsvorteil = Volumen ×
  Konditionsvorteil − Umstellungskosten; gebundene Lieferanten (Exklusiv, Mindestabnahme, Herstellerbindung) zaehlen
  nicht mit.
- Zukunft (ZUK-01): 15 Treiber × 4 Horizonte, Wirkung −2 ... +2 (Pruefereinschaetzung); Saldo je Horizont.
- Synergieregister (SYN-01 positiv, SYN-02 negativ): Wirkung je Jahr = Einsparung + Zusatzgewinn (Zusatzumsatz nur
  zur Information). Negative Synergien zaehlen mit 100 %, ausser eine Begruendung fuer eine andere
  Wahrscheinlichkeit ist erfasst. Hypothetische Synergien sind nie im heutigen Wert enthalten: Nur vertraglich
  gesicherte gehen in E5 (NOR-29), gepruefte/geplante gewichtet in E6 (NOR-30); Ideen nirgends.
- Strategischer Beitrag (SYN-05): 10 Dimensionen, Note 0-5.
Alle Schwellen sind Vorgaben ohne Branchenquelle.
"""
from handwerk import audit
from handwerk import finanzen as F
from handwerk import werte as W

BINDUNG_ARTEN = ("Exklusiv", "Mindestabnahme", "Herstellerbindung", "Einkaufsgemeinschaft")
BLOCKIERT = ("exklusiv", "mindestabnahme", "herstellerbindung")       # Lieferant kann nicht gewechselt werden
TREIBER = ("Fachkräfte", "Demografie", "Digitalisierung", "KI", "Automatisierung", "Energiewende", "E-Mobilität",
           "Sanierung", "Bauwirtschaft", "Recht", "Materialpreise", "Lohnkosten", "Wettbewerb", "Technologie",
           "Kundenbedürfnisse")
HORIZONTE = ("1", "3", "5", "10")
ZUK_MIN_TREIBER = 8                     # Vorschlag MAR-04 erst ab 8 von 15 Treibern mit Einschaetzung
BEITRAG = ("Gewerkeergänzung", "Region", "Kompetenzen", "Kundengruppen", "Großprojekte", "Auslastung", "Fachkräfte",
           "Ausbildung", "wiederkehrende Umsätze", "Diversifikation")
BEITRAG_MIN = 5                         # Vorschlag STR-06 erst ab 5 von 10 Dimensionen
STATUS_SYN = ("Idee", "geprüft", "geplant", "vertraglich gesichert", "realisiert")
STATUS_E5 = ("vertraglich gesichert",)
STATUS_E6 = ("geprüft", "geplant")
NEG_ARTEN = ("Bürokratie", "Verwaltungskosten", "Konflikte", "Kannibalisierung", "Abwanderung", "Kulturverlust",
             "Führungsaufwand", "IT-Umstellung", "Verlust von Konditionen")
SYNC_BELEG = "aus Einkaufsvergleich"


class StrategieFehler(ValueError):
    pass


def _liste(a, fid):
    wo = a["antworten"].get(fid)
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    return w if isinstance(w, list) else []


def _s(x, spalte):
    return str(F._spalte(x, spalte) or "").strip()


def _z(x, spalte):
    return W.parse_zahl(F._spalte(x, spalte))


# ---------------------------------------------------------------- Lieferanten

def lieferanten(a):
    """[{kennung, kategorie, volumen, anteil, bindungen[], blockiert, uebertragbar}] + Konzentration."""
    z = _liste(a, "LIE-01")
    if not z:
        return {"vorhanden": False, "grund": "Hauptlieferanten LIE-01 nicht erfasst", "liste": []}
    bind, uebertr = {}, {}
    for x in _liste(a, "LIE-03"):
        k = _s(x, "Lieferant-Kennung").upper()
        if k:
            bind.setdefault(k, []).append(_s(x, "Art") or "ohne Art")
    for x in _liste(a, "LIE-04"):
        k = _s(x, "Lieferant-Kennung").upper()
        if k:
            t = _s(x, "Konditionen übertragbar").lower()
            uebertr[k] = "ja" if t.startswith("j") else "nein" if t.startswith("n") else "unbekannt"
    liste = []
    for x in z:
        k = _s(x, "Kennung").upper()
        bs = bind.get(k, [])
        liste.append({"kennung": k, "kategorie": _s(x, "Kategorie"), "volumen": _z(x, "Volumen €/Jahr"),
                      "anteil": _z(x, "Anteil %"), "bindungen": bs,
                      "blockiert": any(b.lower().startswith(BLOCKIERT) for b in bs),
                      "uebertragbar": uebertr.get(k, "unbekannt")})
    vol = [l["volumen"] for l in liste]
    if all(v is not None for v in vol) and sum(vol) > 0:
        anteile = sorted((v / sum(vol) * 100 for v in vol), reverse=True)
        basis = "Volumen"
    elif all(l["anteil"] is not None for l in liste):
        anteile = sorted((l["anteil"] for l in liste), reverse=True)
        basis = "Anteil %"
    else:
        anteile, basis = [], ""
    return {"vorhanden": True, "liste": liste, "basis": basis,
            "top1": anteile[0] if anteile else None, "top3": sum(anteile[:3]) if anteile else None,
            "grund": "" if anteile else "Volumen bzw. Anteil nicht bei allen Lieferanten erfasst",
            "nicht_uebertragbar": [l["kennung"] for l in liste if l["uebertragbar"] == "nein"]}


def einkauf(a):
    return a.setdefault("einkauf", {})


def einkauf_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {Lieferant-Kennung: {"vorteil_pct", "umstellung", "quelle"}} (interner Vergleich mit Verbund-
    Konditionen). Leere Zeilen entfernen den Eintrag. Rueckgabe: Anzahl Aenderungen."""
    neu = {}
    for k, z in zeilen.items():
        k = str(k).strip().upper()
        v, u, q = W.parse_zahl(z.get("vorteil_pct")), W.parse_zahl(z.get("umstellung")), str(z.get("quelle") or "").strip()
        if v is None and u is None and not q:
            continue
        if v is None or not -100 < v <= 100:
            raise StrategieFehler(f"{k}: Konditionsvorteil in % (−100 … 100) angeben.")
        if u is not None and u < 0:
            raise StrategieFehler(f"{k}: Umstellungskosten ≥ 0.")
        if not q:
            raise StrategieFehler(f"{k}: Quelle der Verbund-Kondition ist Pflicht (Rahmenvertrag, Angebot …).")
        neu[k] = {"vorteil_pct": v, "umstellung": u or 0.0, "quelle": q}
    alt = einkauf(a)
    n = sum(alt.get(k) != neu.get(k) for k in set(alt) | set(neu))
    if n:
        a["einkauf"] = neu
        audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="einkauf", aktion="geändert",
                        neu={"lieferanten": len(neu)})
    return n


def einkaufsvorteil(a):
    """Netto-Einkaufsvorteil je Jahr und einmalige Umstellungskosten; gebundene Lieferanten ausgeschlossen."""
    li = {l["kennung"]: l for l in lieferanten(a)["liste"]}
    zeilen, aus = [], []
    for k, e in sorted(einkauf(a).items()):
        l = li.get(k)
        if l is None:
            aus.append((k, "nicht in LIE-01"))
        elif l["blockiert"]:
            aus.append((k, "gebunden: " + ", ".join(l["bindungen"])))
        elif l["volumen"] is None:
            aus.append((k, "Volumen fehlt"))
        else:
            zeilen.append({"kennung": k, "volumen": l["volumen"], "vorteil_pct": e["vorteil_pct"],
                           "brutto": l["volumen"] * e["vorteil_pct"] / 100, "umstellung": e["umstellung"],
                           "quelle": e["quelle"]})
    return {"zeilen": zeilen, "ausgeschlossen": aus, "brutto_jahr": sum(z["brutto"] for z in zeilen),
            "umstellung": sum(z["umstellung"] for z in zeilen)}


# ---------------------------------------------------------------- Zukunft (ZUK-01) und Beitrag (SYN-05)

def _matrix(a, fid):
    wo = a["antworten"].get(fid)
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    return w if isinstance(w, dict) else {}


def zukunft(a):
    m = _matrix(a, "ZUK-01")
    saldo = {}
    for h in HORIZONTE:
        xs = [m[t][h] for t in TREIBER if isinstance(m.get(t), dict) and m[t].get(h) is not None]
        saldo[h] = {"summe": sum(xs), "n": len(xs), "mittel": sum(xs) / len(xs) if xs else None}
    alle = [v for t in TREIBER if isinstance(m.get(t), dict) for v in m[t].values() if v is not None]
    treiber = sum(1 for t in TREIBER if isinstance(m.get(t), dict) and any(v is not None for v in m[t].values()))
    inv = [(_s(x, "Thema"), _z(x, "Betrag €"), _s(x, "Zeitpunkt")) for x in _liste(a, "ZUK-02")]
    return {"matrix": m, "saldo": saldo, "treiber": treiber, "mittel": sum(alle) / len(alle) if alle else None,
            "investitionen": inv, "investitionen_summe": sum(b for _, b, _ in inv if b is not None),
            "investitionen_ohne_betrag": sum(b is None for _, b, _ in inv)}


def _matrix_setzen(a, fid, neu, *, nutzer, rolle):
    from handwerk import prozess as P
    alt = _matrix(a, fid)
    if alt == neu:
        return False
    if not neu:
        return P.antwort_loeschen(a, fid, nutzer=nutzer, rolle=rolle, begruendung="Matrix geleert")
    return P.antwort_setzen(a, fid, W.wert(neu, herkunft="einschaetzung_pruefer", von=nutzer), nutzer=nutzer, rolle=rolle)


def _wert_in(x, lo, hi, was):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "—", "None"):
        return None
    n = W.parse_zahl(x)
    if n is None or n != int(n) or not lo <= n <= hi:
        raise StrategieFehler(f"{was}: ganze Zahl {lo} … {hi}.")
    return int(n)


def zukunft_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {Treiber: {"1": −2…2|None, "3": …, "5": …, "10": …}}."""
    neu = {}
    for t, z in zeilen.items():
        if t not in TREIBER:
            raise StrategieFehler(f"Unbekannter Treiber {t}.")
        v = {h: _wert_in(z.get(h), -2, 2, f"{t} {h} J.") for h in HORIZONTE}
        if any(x is not None for x in v.values()):
            neu[t] = v
    return _matrix_setzen(a, "ZUK-01", neu, nutzer=nutzer, rolle=rolle)


def beitrag(a):
    m = _matrix(a, "SYN-05")
    xs = [m[d] for d in BEITRAG if m.get(d) is not None]
    return {"noten": m, "n": len(xs), "mittel": sum(xs) / len(xs) if xs else None}


def beitrag_setzen(a, noten, *, nutzer, rolle=""):
    neu = {}
    for d, x in noten.items():
        if d not in BEITRAG:
            raise StrategieFehler(f"Unbekannte Dimension {d}.")
        n = _wert_in(x, 0, 5, d)
        if n is not None:
            neu[d] = n
    return _matrix_setzen(a, "SYN-05", neu, nutzer=nutzer, rolle=rolle)


# ---------------------------------------------------------------- Synergieregister

def _p(x):
    p = _z(x, "Wahrscheinlichkeit %")
    return None if p is None or not 0 <= p <= 100 else p / 100


def synergien(a):
    """Auswertung SYN-01/SYN-02 nach 5.11. Fehlende Wahrscheinlichkeit -> Zeile nicht gewichtet (Hinweis)."""
    pos, neg, hinweise = [], [], []
    for i, x in enumerate(_liste(a, "SYN-01"), 1):
        status = next((s for s in STATUS_SYN if s.lower() == _s(x, "Status").lower()), None)
        wirkung = (_z(x, "Einsparung €/Jahr") or 0.0) + (_z(x, "Zusatzgewinn €/Jahr") or 0.0)
        p = _p(x)
        z = {"nr": i, "bereich": _s(x, "Bereich"), "beschreibung": _s(x, "Beschreibung"), "status": status,
             "wirkung": wirkung, "p": p, "gewichtet": None if p is None else wirkung * p,
             "umsetzung": _z(x, "Umsetzungskosten €") or 0.0, "umsatz": _z(x, "Zusatzumsatz €/Jahr")}
        if status is None:
            hinweise.append(f"Synergie {i}: Status fehlt bzw. unbekannt ({', '.join(STATUS_SYN)}).")
        if p is None:
            hinweise.append(f"Synergie {i}: Wahrscheinlichkeit 0–100 % fehlt – nicht gewichtet.")
        pos.append(z)
    for i, x in enumerate(_liste(a, "SYN-02"), 1):
        p = _p(x)
        begr = _s(x, "Begründung")
        if p is None or (p < 1 and not begr):
            if p is not None:
                hinweise.append(f"Negative Synergie {i}: Wahrscheinlichkeit unter 100 % ohne Begründung – mit 100 %.")
            p = 1.0
        k = _z(x, "Kosten €/Jahr")
        if k is None:
            hinweise.append(f"Negative Synergie {i}: Kosten je Jahr fehlen.")
        neg.append({"nr": i, "art": _s(x, "Art"), "beschreibung": _s(x, "Beschreibung"), "kosten": k or 0.0, "p": p,
                    "gewichtet": abs(k or 0.0) * p})
    je_status = {s: sum(z["gewichtet"] or 0 for z in pos if z["status"] == s) for s in STATUS_SYN}
    negativ = sum(z["gewichtet"] for z in neg)
    e5 = sum(z["wirkung"] for z in pos if z["status"] in STATUS_E5)
    e6 = sum(z["gewichtet"] or 0 for z in pos if z["status"] in STATUS_E6)
    return {"positiv": pos, "negativ": neg, "je_status": je_status, "negativ_summe": negativ,
            "umsetzung_summe": sum(z["umsetzung"] for z in pos if z["status"] != "Idee"),
            "e5": e5, "e6": e6, "netto": e5 + e6 + sum(z["wirkung"] for z in pos if z["status"] == "realisiert") - negativ,
            "synergiewert": sum(z["gewichtet"] or 0 for z in pos) - sum(z["umsetzung"] for z in pos),
            "hinweise": hinweise, "vorhanden": bool(pos or neg)}


def synergie_aus_einkauf(a, *, nutzer, rolle=""):
    """Haengt den Netto-Einkaufsvorteil als Synergie (Status Idee, ohne Wahrscheinlichkeit) an SYN-01 an."""
    from handwerk import prozess as P
    ek = einkaufsvorteil(a)
    if not ek["zeilen"]:
        raise StrategieFehler("Kein Einkaufsvorteil berechenbar (Einkaufsvergleich leer oder alle gebunden).")
    zeilen = [dict(x) for x in _liste(a, "SYN-01")]
    if any(_s(x, "Verantwortlich") == SYNC_BELEG for x in zeilen):
        raise StrategieFehler("Einkaufsvorteil ist bereits im Synergieregister – dort ändern oder löschen.")
    zeilen.append({"Bereich": "Einkauf", "Beschreibung": "Verbund-Konditionen: " + ", ".join(
        f"{z['kennung']} {z['vorteil_pct']:g} %" for z in ek["zeilen"]),
        "Einsparung €/Jahr": f"{ek['brutto_jahr']:.0f}", "Umsetzungskosten €": f"{ek['umstellung']:.0f}",
        "Status": "Idee", "Verantwortlich": SYNC_BELEG})
    alt = a["antworten"].get("SYN-01") or {}
    return P.antwort_setzen(a, "SYN-01", W.wert(zeilen, herkunft="prognose", beleg=alt.get("beleg") or "", von=nutzer),
                            nutzer=nutzer, rolle=rolle)


def als_bereinigung(a, *, nutzer, rolle=""):
    """Legt nachhaltige Bereinigungen NOR-29 (E5, vertraglich gesichert), NOR-30 (E6, geprueft/geplant gewichtet)
    und SYN-NEG (E6) an. Wirft StrategieFehler, wenn schon uebernommen. Rueckgabe: angelegte IDs."""
    from handwerk import normalisierung as N
    sy = synergien(a)
    vorhanden = {b["art"] for b in N.liste(a) if str(b.get("posten") or "").startswith("Synergieregister")}
    plan = [("NOR-29", "E5", sy["e5"], "prognose", "vertraglich gesicherte Synergien"),
            ("NOR-30", "E6", sy["e6"], "prognose", "geprüfte/geplante Synergien × Wahrscheinlichkeit"),
            ("SYN-NEG", "E6", -sy["negativ_summe"], "prognose", "negative Synergien")]
    plan = [x for x in plan if x[2]]
    if not plan:
        raise StrategieFehler("Keine übernehmbaren Synergien (Ideen zählen nicht; Status und Wahrscheinlichkeit prüfen).")
    doppelt = [x[0] for x in plan if x[0] in vorhanden]
    if doppelt:
        raise StrategieFehler(f"Bereits übernommen: {', '.join(doppelt)} – erst unter Bereinigung löschen.")
    ids = []
    for art, stufe, betrag, herk, text in plan:
        b = N.anlegen(a, {"art": art, "jahr": "nachhaltig", "betrag": round(betrag, 2), "stufe": stufe,
                          "wirkt_auf": "ergebnis", "posten": f"Synergieregister: {text}", "herkunft": herk,
                          "beleg": "SYN-01/SYN-02", "begruendung": f"Summe {text} laut Synergieregister"},
                      nutzer=nutzer, rolle=rolle)
        ids.append(b["id"])
    return ids


# ---------------------------------------------------------------- Integrationskapazitaet

def integration(a, profil=None):
    """Benoetigte Personentage (SYN-04, sonst Σ IT-07 Migrationsaufwand) gegen freie Kapazitaet des Verbunds
    (Verbundprofil, keine Vorgabe)."""
    bedarf = W.zahl(a["antworten"].get("SYN-04"))
    quelle = "SYN-04"
    if bedarf is None:
        it = [W.parse_zahl(F._spalte(x, "Migrationsaufwand Personentage")) for x in _liste(a, "IT-07")]
        it = [x for x in it if x is not None]
        bedarf, quelle = (sum(it), "IT-07") if it else (None, "")
    frei = ((profil or {}).get("zielprofil") or {}).get("integration_frei_pt")
    return {"bedarf": bedarf, "quelle": quelle, "frei": frei,
            "verhaeltnis": bedarf / frei if bedarf is not None and frei else None,
            "grund": "" if bedarf is not None and frei else
            ("Integrationsbedarf (SYN-04 bzw. IT-07) fehlt" if bedarf is None else
             "freie Integrationskapazität des Verbunds ist im Verbundprofil nicht hinterlegt")}
