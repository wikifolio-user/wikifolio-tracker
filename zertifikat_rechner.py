"""Open-End-Knock-out-Zertifikate (Morgan Stanley, HSBC, Societe Generale, Vontobel, UBS, BNP, DZ Bank ...):
Zertifikatspreis nach einer Kursveraenderung des Basiswerts und einem veraenderten Basispreis.

Modell (wie es die Emittenten beschreiben):
  innerer Wert  = (Basiswert - Basispreis) x Bezugsverhaeltnis   (Long; Short: Basispreis - Basiswert), in EUR
                  umgerechnet (ausser Quanto / EUR-Basiswert)
  Preis         = innerer Wert + Aufgeld (aus dem heutigen Preis abgeleitet und konstant gehalten; Spread bleibt)
  Basispreis    = wird bei Open-End-Produkten taeglich um die Finanzierungskosten angepasst:
                    Long:  Basispreis x (1 + (Referenzzins + Aufschlag) x Tage/365)
                    Short: Basispreis x (1 + (Referenzzins - Aufschlag) x Tage/365)   (faellt, solange der
                           Aufschlag ueber dem Zins liegt)
                  Die Knock-out-Schwelle wandert im gleichen Verhaeltnis mit (Turbo: Schwelle = Basispreis).
  Knock-out     = Basiswert erreicht die Schwelle -> Turbo: 0 €, Mini Future/Stop-Loss: Restwert.
Keine Orders, keine Anlageberatung. Reiner Rechenkern ohne Streamlit.
"""
import math

LONG, SHORT = "long", "short"
TAGE_STANDARD = (0, 7, 30, 90, 180, 365)
PROZENTE_STANDARD = (-10, -5, -3, -1, 0, 1, 3, 5, 10)

# Produkttypen je Emittent - nur die Bauart, keine Konditionen (Aufschlag/Zins immer aus den Produktbedingungen).
TYPEN = {
    "turbo": {"name": "Turbo Open End (Schwelle = Basispreis)", "ko_gleich_basis": True, "restwert": False},
    "mini": {"name": "Mini Future / Turbo mit Stop-Loss (Schwelle vor dem Basispreis, Restwert)",
             "ko_gleich_basis": False, "restwert": True},
}
EMITTENTEN = {
    "Morgan Stanley": {"turbo": "Turbo Open End", "mini": "Mini Future"},
    "HSBC": {"turbo": "Turbo Open End", "mini": "Mini Future"},
    "Société Générale": {"turbo": "BEST Turbo unlimited", "mini": "Turbo unlimited (Smart)"},
    "Vontobel": {"turbo": "Turbo Open End", "mini": "Mini Future"},
    "UBS": {"turbo": "Turbo Open End", "mini": "Mini Future"},
    "BNP Paribas": {"turbo": "Turbo Unlimited", "mini": "Mini Future"},
    "DZ Bank": {"turbo": "Turbo Open End", "mini": "Smart Turbo"},
    "Andere": {"turbo": "Turbo Open End", "mini": "Mini Future"},
}


def de(x, n=2):
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def satz_pa(richtung, referenz_pct, aufschlag_pct):
    """Jaehrliche Anpassung des Basispreises in % (positiv = Basispreis steigt)."""
    return referenz_pct + aufschlag_pct if richtung == LONG else referenz_pct - aufschlag_pct


def basispreis_nach(p, tage):
    """(Basispreis, KO-Schwelle) nach `tage` Kalendertagen (lineare Tagesanpassung)."""
    f = 1 + satz_pa(p["richtung"], p.get("referenz_pct") or 0.0, p.get("aufschlag_pct") or 0.0) / 100 * max(0, tage) / 365
    b = p["basispreis"] * f
    ko = b if p.get("ko_gleich_basis", True) or not p.get("ko_schwelle") else p["ko_schwelle"] * f
    return b, ko


def _fx(p, fx=None):
    """Basiswertwaehrung -> EUR. fx = Einheiten Basiswertwaehrung je 1 EUR (z. B. EUR/USD 1,08)."""
    if p.get("quanto") or (p.get("waehrung") or "EUR").upper() == "EUR":
        return 1.0
    fx = fx if fx is not None else p.get("fx")
    if not fx or fx <= 0:
        raise ValueError("Für einen Basiswert in Fremdwährung wird der Wechselkurs (je 1 €) benötigt.")
    return 1.0 / fx


def innerer_wert(p, kurs, basis, fx=None):
    diff = kurs - basis if p["richtung"] == LONG else basis - kurs
    return max(0.0, diff) * p["bezug"] * _fx(p, fx)


def ausgeknockt(p, kurs, ko):
    return kurs <= ko if p["richtung"] == LONG else kurs >= ko


def pruefen(p):
    """-> Liste von Fehlern (leer = rechenbar)."""
    f = []
    if p.get("richtung") not in (LONG, SHORT):
        f.append("Long oder Short wählen.")
    for feld, text in (("kurs", "Aktueller Kurs des Basiswerts"), ("basispreis", "Basispreis"),
                       ("bezug", "Bezugsverhältnis")):
        if not (isinstance(p.get(feld), (int, float)) and p[feld] > 0):
            f.append(f"{text} muss größer als 0 sein.")
    if f:
        return f
    if not p.get("ko_gleich_basis", True):
        ko = p.get("ko_schwelle")
        if not (isinstance(ko, (int, float)) and ko > 0):
            f.append("Knock-out-Schwelle fehlt.")
        elif (p["richtung"] == LONG and ko < p["basispreis"]) or (p["richtung"] == SHORT and ko > p["basispreis"]):
            f.append("Die Knock-out-Schwelle liegt bei Long über, bei Short unter dem Basispreis.")
    _b, ko = basispreis_nach(p, 0)
    if not f and ausgeknockt(p, p["kurs"], ko):
        f.append("Der Basiswert liegt schon jenseits der Knock-out-Schwelle – das Zertifikat ist ausgeknockt.")
    try:
        _fx(p)
    except ValueError as e:
        f.append(str(e))
    return f


def aufgeld(p):
    """Aufgeld je Zertifikat (Briefkurs - innerer Wert heute). Ohne Briefkurs 0 (reiner innerer Wert)."""
    if not p.get("brief"):
        return 0.0
    return p["brief"] - innerer_wert(p, p["kurs"], p["basispreis"])


def spread(p):
    return max(0.0, p["brief"] - p["geld"]) if p.get("brief") and p.get("geld") else 0.0


def preis(p, kurs, tage=0, basispreis=None, fx=None):
    """Zertifikatspreis (Brief, Geld) bei Basiswertkurs `kurs` nach `tage` Tagen bzw. mit eigenem neuen Basispreis.
    -> dict {brief, geld, innerer, basis, ko, ausgeknockt, hebel, ko_abstand_pct}."""
    if basispreis:
        basis = basispreis
        faktor = basis / p["basispreis"]
        ko = basis if p.get("ko_gleich_basis", True) or not p.get("ko_schwelle") else p["ko_schwelle"] * faktor
    else:
        basis, ko = basispreis_nach(p, tage)
    if ausgeknockt(p, kurs, ko):
        rest = max(0.0, p.get("restwert") or 0.0) if not p.get("ko_gleich_basis", True) else 0.0
        return {"brief": rest, "geld": rest, "innerer": 0.0, "basis": basis, "ko": ko, "ausgeknockt": True,
                "hebel": None, "ko_abstand_pct": 0.0}
    inner = innerer_wert(p, kurs, basis, fx)
    brief = max(0.0, inner + aufgeld(p))
    geld = max(0.0, brief - spread(p))
    hebel = kurs * p["bezug"] * _fx(p, fx) / brief if brief > 0 else None
    abstand = (kurs - ko) / kurs * 100 if p["richtung"] == LONG else (ko - kurs) / kurs * 100
    return {"brief": brief, "geld": geld, "innerer": inner, "basis": basis, "ko": ko, "ausgeknockt": False,
            "hebel": hebel, "ko_abstand_pct": abstand}


def rechnen(p, ziel_kurs, tage=0, basispreis=None, fx_ziel=None, stueck=None, einsatz=None):
    """Heute -> Szenario. Kauf zum heutigen Briefkurs, Bewertung zum Geldkurs im Szenario.
    -> dict mit heute, neu, Veraenderung je Zertifikat (€, %), Stueck, Gewinn/Verlust gesamt."""
    fehler = pruefen(p)
    if fehler:
        raise ValueError(fehler[0])
    if not (ziel_kurs and ziel_kurs > 0):
        raise ValueError("Der neue Kurs des Basiswerts muss größer als 0 sein.")
    heute = preis(p, p["kurs"])
    neu = preis(p, ziel_kurs, tage, basispreis, fx_ziel)
    kauf = p.get("brief") or heute["brief"]
    if not stueck and einsatz and kauf > 0:
        stueck = int(einsatz / kauf + 1e-9)
    stueck = stueck or 0
    diff = neu["geld"] - kauf
    b1 = basispreis_nach(p, 1)[0]
    kosten_tag = ((b1 - p["basispreis"]) if p["richtung"] == LONG else (p["basispreis"] - b1)) * p["bezug"] * _fx(p)
    return {"heute": heute, "neu": neu, "kauf": kauf, "diff": diff,
            "diff_pct": diff / kauf * 100 if kauf else None,
            "basiswert_pct": (ziel_kurs / p["kurs"] - 1) * 100, "stueck": stueck,
            "einsatz": stueck * kauf, "gv": stueck * diff, "wert": stueck * neu["geld"],
            "basis_aenderung": neu["basis"] - p["basispreis"],
            "kosten_tag": kosten_tag}   # Wertverlust je Zertifikat und Tag durch die Basispreis-Anpassung (negativ = Ertrag)


def matrix(p, prozente=PROZENTE_STANDARD, tage_liste=TAGE_STANDARD):
    """Zertifikatspreis (Geld) und Veraenderung zum heutigen Briefkurs je Basiswert-Veraenderung x Haltedauer.
    -> {"prozente", "tage", "zeilen": [[(geld, pct, ko) je Tage] je Prozent]}"""
    kauf = p.get("brief") or preis(p, p["kurs"])["brief"]
    zeilen = []
    for pr in prozente:
        z = []
        for t in tage_liste:
            r = preis(p, p["kurs"] * (1 + pr / 100), t)
            z.append((r["geld"], (r["geld"] / kauf - 1) * 100 if kauf else None, r["ausgeknockt"]))
        zeilen.append(z)
    return {"prozente": list(prozente), "tage": list(tage_liste), "zeilen": zeilen}


def kurve(p, tage=0, punkte=81, spanne=0.25):
    """[(basiswertkurs, geld)] von -spanne bis +spanne um den aktuellen Kurs."""
    aus = []
    for i in range(punkte):
        k = p["kurs"] * (1 - spanne + 2 * spanne * i / (punkte - 1))
        aus.append((k, preis(p, k, tage)["geld"]))
    return aus


def kurs_aus_zertifikat(p):
    """Basiswertkurs, der zum Briefkurs passt (ohne Aufgeld) - Hilfe, wenn nur der Zertifikatskurs bekannt ist."""
    if not (p.get("brief") and p.get("basispreis") and p.get("bezug")):
        return None
    pkt = p["brief"] / (p["bezug"] * _fx(p))
    k = p["basispreis"] + pkt if p["richtung"] == LONG else p["basispreis"] - pkt
    return k if k > 0 and math.isfinite(k) else None


def basispreis_aus_zertifikat(p):
    """Heutiger Basispreis, der zu Briefkurs, Bezugsverhaeltnis, Kurs und Wechselkurs passt (ohne Aufgeld).
    Long: Kurs - Brief / (Bezug x FX), Short: Kurs + Brief / (Bezug x FX). None, wenn nicht berechenbar."""
    if not (p.get("brief") and p.get("kurs") and p.get("bezug")) or p.get("richtung") not in (LONG, SHORT):
        return None
    try:
        pkt = p["brief"] / (p["bezug"] * _fx(p))
    except (ValueError, ZeroDivisionError):
        return None
    b = p["kurs"] - pkt if p["richtung"] == LONG else p["kurs"] + pkt
    return round(b, 2) if b > 0 and math.isfinite(b) else None


def basispreis_unmoeglich(p):
    """True, wenn der Basispreis schon jenseits des Kurses liegt (Long: darueber, Short: darunter) - typischer
    Eingabefehler: Zielkurs ins Basispreis-Feld getippt."""
    k, b = p.get("kurs"), p.get("basispreis")
    if not (k and b and k > 0 and b > 0):
        return False
    return b >= k if p.get("richtung") == LONG else b <= k if p.get("richtung") == SHORT else False


# ------------------------------------------------------------------------------------------ Produktseite einlesen
import re as _re

_ZAHL = r"([-+]?\d{1,3}(?:[.\s]\d{3})*(?:,\d+)?|[-+]?\d+(?:[.,]\d+)?)"
# Feld -> Beschriftungen (ohne Gross-/Kleinschreibung), danach folgt die Zahl (auch in der naechsten Zeile)
_FELDER = (
    ("ko_schwelle", r"knock[\s-]*out[\s-]*(?:schwelle|barriere|barrier|level)|ko[\s-]*(?:schwelle|barriere)|"
                    r"stop[\s-]*loss[\s-]*(?:schwelle|barriere|level|marke)?|barriere"),
    ("basispreis", r"basispreis|strike|ausübungspreis|finanzierungslevel"),
    ("bezug", r"bezugsverhältnis|bezugsverhaeltnis|bezugsmenge|ratio|multiplikator"),
    ("geld", r"geld(?:kurs)?|bid"),
    ("brief", r"brief(?:kurs)?|ask"),
    ("aufschlag_pct", r"zinsanpassungssatz|finanzierungs(?:spread|aufschlag)|zins(?:anpassung|spread)|"
                      r"finanzierungssatz"),
    ("referenz_pct", r"referenzzins(?:satz)?|referenzsatz"),
    ("kurs", r"kurs\s+(?:des\s+)?basiswert(?:s|es)?|basiswert(?:kurs|preis)|underlying\s+price|"
             r"kurs\s+underlying"),
)


def _zahl_de(t):
    t = t.strip().replace(" ", " ").replace(" ", "")
    if _re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+(?:,\d+)?", t) or ("," in t and "." in t and t.rfind(",") > t.rfind(".")):
        t = t.replace(".", "").replace(",", ".")
    elif "," in t and "." in t:
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def aus_text(text):
    """Kopierten Text einer Produktseite (Emittent, onvista, Broker) -> erkannte Felder (nur was eindeutig dasteht).
    -> dict mit z. B. basispreis, ko_schwelle, bezug, geld, brief, aufschlag_pct, referenz_pct, kurs, richtung, typ,
    waehrung, basiswert."""
    t = str(text or "").replace("\r", "")
    aus = {}
    for feld, label in _FELDER:
        m = _re.search(r"(?im)^[ \t]*(?:" + label + r")\b[^\n\d+-]{0,40}?(?:\n[ \t]*)?" + _ZAHL + r"(?:\s*(%|:\s*\d+))?",
                       t)
        if not m:
            m = _re.search(r"(?i)\b(?:" + label + r")\b[^\n\d+-]{0,40}?" + _ZAHL + r"(?:\s*(%|:\s*\d+))?", t)
        if not m:
            continue
        w = _zahl_de(m.group(1))
        if w is None:
            continue
        if feld == "bezug" and m.group(2) and m.group(2).startswith(":"):     # "100:1" -> 0,01
            nenner = _zahl_de(m.group(2)[1:])
            w = nenner / w if w and nenner else None
        elif feld == "bezug" and w > 1:                                          # "100" Zertifikate je Einheit
            w = 1 / w
        if w is not None:
            aus[feld] = w
    tl = t.lower()
    if _re.search(r"\b(long|call|bull)\b", tl) and not _re.search(r"\b(short|put|bear)\b", tl):
        aus["richtung"] = LONG
    elif _re.search(r"\b(short|put|bear)\b", tl) and not _re.search(r"\b(long|call|bull)\b", tl):
        aus["richtung"] = SHORT
    if _re.search(r"mini[\s-]*future|stop[\s-]*loss|smart[\s-]*turbo", tl):
        aus["typ"] = "mini"
    elif _re.search(r"turbo|knock[\s-]*out|unlimited|open[\s-]*end", tl):
        aus["typ"] = "turbo"
    if aus.get("ko_schwelle") and aus.get("basispreis") and abs(aus["ko_schwelle"] - aus["basispreis"]) > 1e-9:
        aus["typ"] = "mini"
    m = _re.search(r"(?im)^[ \t]*basiswert\b[ \t:]*(?:\n[ \t]*)?([A-Za-zÄÖÜäöü][^\n\d]{1,40})", t)
    if m:
        aus["basiswert"] = m.group(1).strip(" :")
    m = _re.search(r"\b(?:währung|waehrung)\s*(?:des\s+basiswert(?:s|es))?[:\s]*(EUR|USD|CHF|GBP|JPY)\b", t, _re.I)
    if m:
        aus["waehrung"] = m.group(1).upper()
    if _re.search(r"\bquanto\b", tl):
        aus["quanto"] = True
    for e in EMITTENTEN:
        if e != "Andere" and e.split()[0].lower() in tl:
            aus["emittent"] = e
            break
    return aus
