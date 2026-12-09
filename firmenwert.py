"""Firmenbewertung fuer Kaufentscheidungen (ohne Streamlit, ohne KI, ohne Netzwerk).

Eingang: {position: {jahr: wert}} aus bilanz_import.zusammenfuehren (vom Nutzer bestaetigt).
- kennzahlen_je_jahr(): Kennzahlen pro Geschaeftsjahr (Kern aus bilanz._kennzahlen_fuer + Kaufpruefungs-Kennzahlen)
- trends(): Wachstum und Margenverlauf
- bewerten(): Wertspanne aus EBIT-Multiplikator, Ertragswert (frei gewaehlter Kapitalisierungszins und steuerlicher
  Faktor 13,75 nach § 203 BewG als Vergleich) und Substanzwert, qualitative Zu-/Abschlaege, Kaufpreis-Check
- kommentar(): Einordnung nach festen Faustregeln (kein KI-Text)

Alle Annahmen (Multiplikatoren, Zinssatz, Checklisten-Gewichte) sind Eingaben bzw. hier offen dokumentiert;
Ergebnis ist eine Spanne, keine Bewertung nach IDW S1 und keine Beratung.
"""
from __future__ import annotations

import statistics

import bilanz as B
import bilanz_import as I

STEUERLICHER_FAKTOR = 13.75          # § 203 Abs. 1 BewG (vereinfachtes Ertragswertverfahren, ab 2023)
STEUERSATZ_BEREINIGUNG = 0.30        # pauschal fuer die Wirkung von Bereinigungen auf den Gewinn nach Steuern

# Kennzahl -> (Anzeigename, Einheit, hoeher ist besser)
KENNZAHLEN = {
    "eigenkapitalquote_pct": ("Eigenkapitalquote", "%", True),
    "verschuldungsgrad_pct": ("Verschuldungsgrad", "%", False),
    "liquiditaet_1_grades_pct": ("Liquidität 1. Grades", "%", True),
    "liquiditaet_2_grades_pct": ("Liquidität 2. Grades", "%", True),
    "liquiditaet_3_grades_pct": ("Liquidität 3. Grades", "%", True),
    "working_capital": ("Working Capital", "€", True),
    "anlagendeckungsgrad_1_pct": ("Anlagendeckung I", "%", True),
    "anlagendeckungsgrad_2_pct": ("Anlagendeckung II", "%", True),
    "ebit_marge_pct": ("EBIT-Marge", "%", True),
    "ebitda_marge_pct": ("EBITDA-Marge", "%", True),
    "umsatzrendite_pct": ("Umsatzrendite", "%", True),
    "eigenkapitalrendite_pct": ("Eigenkapitalrendite", "%", True),
    "gesamtkapitalrendite_pct": ("Gesamtkapitalrendite", "%", True),
    "personalquote_pct": ("Personalquote", "%", False),
    "nettofinanzschulden": ("Nettofinanzschulden", "€", False),
    "entschuldungsdauer_j": ("Entschuldungsdauer", "J.", False),
    "zinsdeckung_x": ("Zinsdeckung (EBIT/Zinsen)", "x", True),
}

# Qualitative Checkliste: (Schluessel, Frage, Erklaerung). Gewichte: eigene Vereinfachung (keine Norm).
CHECKLISTE = [
    ("kunden", "Kundenkonzentration", "Größter Kunde unter 15 % Umsatz = gut, über 30 % = kritisch"),
    ("inhaber", "Inhaberabhängigkeit", "Läuft das Geschäft ohne den Inhaber (Kunden, Wissen, Vertrieb)?"),
    ("personal", "Schlüsselpersonal / Fachkräfte", "Bleiben die wichtigen Mitarbeiter, ist Nachwuchs da?"),
    ("markt", "Markt und Wettbewerb", "Wachsender Markt, klare Position, wenig Preisdruck?"),
    ("wiederkehrend", "Wiederkehrende Umsätze", "Wartungs-, Abo- oder Rahmenverträge statt Einzelaufträge?"),
    ("lieferanten", "Lieferantenabhängigkeit", "Ausweichmöglichkeiten bei wichtigen Lieferanten?"),
    ("anlagen", "Zustand Anlagen / Investitionsstau", "Maschinen, IT, Gebäude aktuell oder Nachholbedarf?"),
    ("recht", "Rechts-, Haftungs- und Umweltrisiken", "Laufende Streitigkeiten, Altlasten, Garantien?"),
    ("prozesse", "Prozesse und Digitalisierung", "Dokumentierte Abläufe, Zahlen schnell verfügbar?"),
    ("standort", "Standort und Mietvertrag", "Langfristig gesichert und passend?"),
]
STUFEN = {"gut": 0.02, "neutral": 0.0, "kritisch": -0.05, "unbekannt": -0.01}
QUALI_GRENZEN = (-0.30, 0.15)


# ------------------------------------------------------------------------------------------------ Kennzahlen
def _ergaenzen_jahr(w: dict) -> list[str]:
    """Fehlende Summen ableiten (mit Hinweis). w wird veraendert."""
    h = []
    g = w.get
    if g("verbindlichkeiten") is None and (g("verbindlichkeiten_kurzfristig") is not None
                                          or g("verbindlichkeiten_langfristig") is not None):
        w["verbindlichkeiten"] = (g("verbindlichkeiten_kurzfristig") or 0) + (g("verbindlichkeiten_langfristig") or 0)
    if g("verbindlichkeiten_kurzfristig") is None and g("verbindlichkeiten") is not None:
        w["verbindlichkeiten_kurzfristig"] = g("verbindlichkeiten") - (g("verbindlichkeiten_langfristig") or 0)
        h.append("Kurzfristige Verbindlichkeiten nicht getrennt ausgewiesen – alle Verbindlichkeiten ohne "
                 "langfristigen Teil als kurzfristig angesetzt (vorsichtige Liquiditätskennzahlen).")
    if g("bilanzsumme") is None and g("anlagevermoegen") is not None and g("umlaufvermoegen") is not None:
        w["bilanzsumme"] = g("anlagevermoegen") + g("umlaufvermoegen")
        h.append("Bilanzsumme aus Anlage- + Umlaufvermögen gebildet.")
    if g("umlaufvermoegen") is None and g("bilanzsumme") is not None and g("anlagevermoegen") is not None:
        w["umlaufvermoegen"] = g("bilanzsumme") - g("anlagevermoegen")
        h.append("Umlaufvermögen als Bilanzsumme − Anlagevermögen gebildet.")
    if g("ebit") is None and g("jahresueberschuss") is not None and g("steuern") is not None:
        w["ebit"] = g("jahresueberschuss") + g("steuern") + (g("zinsaufwand") or 0)
        h.append("EBIT ≈ Jahresüberschuss + Ertragsteuern + Zinsaufwand (Zinserträge nicht abgezogen).")
    if g("ebitda") is None and g("ebit") is not None and g("abschreibungen") is not None:
        w["ebitda"] = g("ebit") + g("abschreibungen")
    return h


def _div(a, b, faktor=100.0):
    if a is None or b in (None, 0):
        return None
    return round(a / b * faktor, 1 if faktor == 100.0 else 2)


def kennzahlen_jahr(w: dict) -> dict:
    k = B._kennzahlen_fuer(w)
    g = w.get
    nfs = (g("bankverbindlichkeiten") - (g("liquide_mittel") or 0)) if g("bankverbindlichkeiten") is not None else None
    k.update({
        "ebitda_marge_pct": _div(g("ebitda"), g("umsatz")),
        "personalquote_pct": _div(g("personalaufwand"), g("umsatz")),
        "nettofinanzschulden": round(nfs, 2) if nfs is not None else None,
        "entschuldungsdauer_j": (_div(nfs, g("ebitda"), 1.0) if nfs is not None and (g("ebitda") or 0) > 0 else None),
        "zinsdeckung_x": (_div(g("ebit"), g("zinsaufwand"), 1.0) if (g("zinsaufwand") or 0) > 0 else None),
    })
    return k


def kennzahlen_je_jahr(werte: dict[str, dict[int, float]]) -> tuple[list[int], dict, dict, list[str]]:
    """-> (jahre aufsteigend, werte_je_jahr {jahr: {pos: wert}}, kennz {kennzahl: {jahr: wert}}, hinweise)."""
    jahre = sorted({j for d in werte.values() for j in d})
    wj, kennz, hinweise = {}, {}, []
    for j in jahre:
        w = {k: d.get(j) for k, d in werte.items() if d.get(j) is not None}
        for x in _ergaenzen_jahr(w):
            hinweise.append(f"{j}: {x}")
        wj[j] = w
        for name, v in kennzahlen_jahr(w).items():
            if v is not None:
                kennz.setdefault(name, {})[j] = v
    return jahre, wj, kennz, hinweise


def pruefhinweise(jahre, wj) -> list[str]:
    h = []
    letztes = wj.get(jahre[-1], {}) if jahre else {}
    for p in B.PFLICHT:
        if letztes.get(p) is None:
            h.append(f"{jahre[-1] if jahre else ''}: Pflichtposition fehlt: {B.NAMEN.get(p, p)}")
    for j in jahre:
        w = wj[j]
        av, uv, bs = w.get("anlagevermoegen"), w.get("umlaufvermoegen"), w.get("bilanzsumme")
        if None not in (av, uv, bs) and bs and abs(av + uv - bs) / abs(bs) > 0.03:
            h.append(f"{j}: Anlage- + Umlaufvermögen weicht > 3 % von der Bilanzsumme ab "
                     "(Rechnungsabgrenzung oder Erfassungsfehler?)")
        if (w.get("eigenkapital") or 0) < 0:
            h.append(f"{j}: Negatives Eigenkapital (bilanzielle Überschuldung)")
    for a, b in zip(jahre, jahre[1:]):
        for k, v in wj[b].items():
            alt = wj[a].get(k)
            if alt not in (None, 0) and v is not None and abs(v - alt) / abs(alt) > 0.5:
                h.append(f"{b}: Starke Veränderung bei {I.NAMEN.get(k, k)}: "
                         f"{_fmt(alt)} → {_fmt(v)}")
    return h


def _fmt(x, n=0):
    return "–" if x is None else f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------------------------------------ Trends
def _cagr(a, b, jahre):
    if a is None or b is None or a <= 0 or b <= 0 or jahre <= 0:
        return None
    return round(((b / a) ** (1 / jahre) - 1) * 100, 1)


def trends(jahre, wj, kennz) -> dict:
    if len(jahre) < 2:
        return {}
    u = [(j, wj[j].get("umsatz")) for j in jahre if wj[j].get("umsatz") is not None]
    t = {}
    if len(u) >= 2:
        t["umsatz_cagr_pct"] = _cagr(u[0][1], u[-1][1], u[-1][0] - u[0][0])
        t["umsatz_spanne"] = (u[0][0], u[-1][0])
    for name in ("ebit_marge_pct", "eigenkapitalquote_pct", "liquiditaet_2_grades_pct"):
        reihe = [kennz.get(name, {}).get(j) for j in jahre]
        reihe = [x for x in reihe if x is not None]
        if len(reihe) >= 2:
            t[name] = {"erst": reihe[0], "letzt": reihe[-1], "veraenderung": round(reihe[-1] - reihe[0], 1)}
    return t


# ------------------------------------------------------------------------------------------------ Bewertung
def _mittel_letzte(wj, jahre, key, n=3):
    r = [wj[j].get(key) for j in jahre[-n:] if wj[j].get(key) is not None]
    return (statistics.mean(r), len(r)) if r else (None, 0)


def quali_faktor(antworten: dict[str, str]) -> float:
    s = sum(STUFEN.get(antworten.get(k, "unbekannt"), 0.0) for k, _, _ in CHECKLISTE)
    return max(QUALI_GRENZEN[0], min(QUALI_GRENZEN[1], s))


def bewerten(jahre, wj, mult_min=4.0, mult_max=7.0, bereinigung=0.0, kapzins_pct=12.0, stille_reserven=0.0,
             quali: dict | None = None, kaufpreis: float | None = None, n_jahre=3) -> dict:
    """Wertspanne fuer das Eigenkapital (Kaufpreis fuer 100 % der Anteile, schuldenfrei/cashfrei bereinigt)."""
    if not jahre:
        return {"fehler": "Keine Jahre vorhanden."}
    hinweise = []
    ebit, n_ebit = _mittel_letzte(wj, jahre, "ebit", n_jahre)
    jue, n_jue = _mittel_letzte(wj, jahre, "jahresueberschuss", n_jahre)
    letzt = wj[jahre[-1]]
    faktor = 1 + quali_faktor(quali or {})
    erg = {"quali_faktor": round(faktor - 1, 3), "jahre_basis": jahre[-n_jahre:]}

    # Nettofinanzschulden (Abzug vom Unternehmenswert)
    liq = letzt.get("liquide_mittel") or 0.0
    if letzt.get("bankverbindlichkeiten") is not None:
        nfs = letzt["bankverbindlichkeiten"] - liq
    elif letzt.get("verbindlichkeiten_langfristig") is not None:
        nfs = letzt["verbindlichkeiten_langfristig"] - liq
        hinweise.append("Bankverbindlichkeiten nicht ausgewiesen – langfristige Verbindlichkeiten als Finanzschulden "
                        "angesetzt.")
    else:
        nfs = -liq
        hinweise.append("Keine Finanzschulden erkennbar – nur liquide Mittel berücksichtigt. Darlehen bitte ergänzen.")
    erg["nettofinanzschulden"] = nfs

    # 1) Multiplikator auf bereinigtes EBIT
    if ebit is not None:
        basis = ebit + bereinigung
        erg["ebit_basis"] = basis
        erg["ebit_jahre"] = n_ebit
        if basis > 0:
            ev = (basis * mult_min, basis * mult_max)
            erg["multiplikator"] = {"ev": ev, "ek": (ev[0] - nfs, ev[1] - nfs),
                                    "ek_quali": ((ev[0] - nfs) * faktor, (ev[1] - nfs) * faktor)}
        else:
            hinweise.append("Bereinigtes EBIT ≤ 0 – Multiplikatorbewertung nicht aussagekräftig.")
    else:
        hinweise.append("Kein EBIT vorhanden – Multiplikatorbewertung entfällt.")

    # 2) Ertragswert auf bereinigten Jahresueberschuss
    if jue is not None:
        basis_j = jue + bereinigung * (1 - STEUERSATZ_BEREINIGUNG)
        erg["jue_basis"] = basis_j
        if basis_j > 0 and kapzins_pct > 0:
            ew = basis_j / (kapzins_pct / 100)
            erg["ertragswert"] = {"wert": ew, "quali": ew * faktor, "kapzins_pct": kapzins_pct,
                                  "steuerlich": basis_j * STEUERLICHER_FAKTOR}
        else:
            hinweise.append("Bereinigter Jahresüberschuss ≤ 0 – Ertragswert nicht aussagekräftig.")

    # 3) Substanzwert (Untergrenze-Indikator)
    if letzt.get("eigenkapital") is not None:
        erg["substanzwert"] = letzt["eigenkapital"] + stille_reserven

    # Gesamtspanne: Multiplikator (nach Checkliste) und Ertragswert (nach Checkliste) zusammen
    punkte = []
    if "multiplikator" in erg:
        punkte += list(erg["multiplikator"]["ek_quali"])
    if "ertragswert" in erg:
        punkte.append(erg["ertragswert"]["quali"])
    if punkte:
        erg["spanne"] = (min(punkte), max(punkte))
    if kaufpreis:
        erg["kaufpreis"] = kaufpreis
        if erg.get("ebit_basis", 0) > 0:
            erg["kaufpreis_multiple"] = round((kaufpreis + nfs) / erg["ebit_basis"], 2)
        if "spanne" in erg:
            lo, hi = erg["spanne"]
            erg["kaufpreis_lage"] = ("unter der Spanne" if kaufpreis < lo else
                                     "über der Spanne" if kaufpreis > hi else "innerhalb der Spanne")
    erg["hinweise"] = hinweise
    return erg


# ------------------------------------------------------------------------------------------------ Kommentar
def kommentar(jahre, wj, kennz, tr, bew=None) -> list[tuple[str, str]]:
    """Einordnung nach Faustregeln -> [(stufe 'gut'|'neutral'|'kritisch', text)]. Kein KI-Text."""
    if not jahre:
        return []
    j = jahre[-1]
    k = {n: d.get(j) for n, d in kennz.items()}
    out = []

    def add(stufe, text):
        out.append((stufe, text))

    ekq = k.get("eigenkapitalquote_pct")
    if ekq is not None:
        if ekq < 0:
            add("kritisch", f"Eigenkapital negativ ({_fmt(ekq, 1)} %) – bilanzielle Überschuldung.")
        elif ekq < 10:
            add("kritisch", f"Eigenkapitalquote sehr niedrig ({_fmt(ekq, 1)} %).")
        elif ekq < 20:
            add("neutral", f"Eigenkapitalquote eher niedrig ({_fmt(ekq, 1)} %).")
        else:
            add("gut", f"Eigenkapitalquote solide ({_fmt(ekq, 1)} %).")
    l2 = k.get("liquiditaet_2_grades_pct")
    if l2 is not None:
        add("kritisch" if l2 < 100 else "gut",
            f"Liquidität 2. Grades {_fmt(l2, 1)} % – " + ("kurzfristige Schulden nicht durch liquide Mittel und "
                                                         "Forderungen gedeckt." if l2 < 100 else "gedeckt."))
    if (wj[j].get("jahresueberschuss") or 0) < 0:
        add("kritisch", f"Jahresfehlbetrag {j}.")
    ed = k.get("entschuldungsdauer_j")
    if ed is not None:
        add("kritisch" if ed > 4 else "neutral" if ed > 2.5 else "gut",
            f"Entschuldungsdauer {_fmt(ed, 1)} Jahre (Nettofinanzschulden ÷ EBITDA).")
    zd = k.get("zinsdeckung_x")
    if zd is not None:
        add("kritisch" if zd < 3 else "gut", f"Zinsdeckung {_fmt(zd, 1)}-fach.")
    if "umsatz_cagr_pct" in tr and tr["umsatz_cagr_pct"] is not None:
        c = tr["umsatz_cagr_pct"]
        a, b = tr["umsatz_spanne"]
        add("gut" if c > 3 else "kritisch" if c < 0 else "neutral",
            f"Umsatzwachstum {a}–{b}: {_fmt(c, 1)} % pro Jahr.")
    m = tr.get("ebit_marge_pct")
    if m:
        add("kritisch" if m["veraenderung"] < -2 else "gut" if m["veraenderung"] > 1 else "neutral",
            f"EBIT-Marge von {_fmt(m['erst'], 1)} % auf {_fmt(m['letzt'], 1)} %.")
    if bew and bew.get("kaufpreis_lage"):
        add("kritisch" if bew["kaufpreis_lage"] == "über der Spanne" else "gut",
            f"Kaufpreis liegt {bew['kaufpreis_lage']}"
            + (f" (entspricht {_fmt(bew['kaufpreis_multiple'], 1)}-fachem bereinigtem EBIT)."
               if bew.get("kaufpreis_multiple") else "."))
    return out
