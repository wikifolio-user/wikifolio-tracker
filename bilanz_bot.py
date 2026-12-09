"""Frage-Bot zur Bilanzauswertung und Firmenbewertung - komplett lokal (ohne KI, ohne Netzwerk, ohne Streamlit).

Der Bot versteht Stichwoerter und feste Themen (Kennzahlen, Bilanzpositionen, Bewertungsverfahren, Staerken/Risiken,
Pruefhinweise, Entwicklung) und antwortet aus den bereits berechneten Zahlen der Sitzung. Er erfindet nichts: was
nicht berechnet wurde, wird als "nicht vorhanden" gemeldet. Keine Kaufempfehlung, keine Beratung.

kontext = {"jahre", "wj", "kennz", "tr", "bew", "kom", "hinweise", "firma"} (siehe bilanz_ui.seite)
"""
from __future__ import annotations

import difflib
import re

import bilanz_import as I
import firmenwert as F

# --------------------------------------------------------------------------------------------- Erklaerungen
# Schluessel -> (Was ist das?, Formel, Faustregel)
ERKLAERUNG = {
    "eigenkapitalquote_pct": ("Anteil des Eigenkapitals an der Bilanzsumme – zeigt, wie viel Puffer für Verluste da "
                              "ist und wie unabhängig die Firma von Banken ist.",
                              "Eigenkapital ÷ Bilanzsumme × 100",
                              "unter 10 % kritisch, 10–20 % eher niedrig, ab 20 % solide, ab 30 % stark"),
    "verschuldungsgrad_pct": ("Verhältnis von Fremdkapital zu Eigenkapital.",
                              "(Bilanzsumme − Eigenkapital) ÷ Eigenkapital × 100",
                              "unter 200 % gut, über 400 % hoch verschuldet"),
    "liquiditaet_1_grades_pct": ("Wie viel der kurzfristigen Schulden sofort mit Bargeld/Bank bezahlt werden kann.",
                                 "Liquide Mittel ÷ kurzfristige Verbindlichkeiten × 100",
                                 "10–30 % üblich; sehr hohe Werte heißen oft ungenutztes Geld"),
    "liquiditaet_2_grades_pct": ("Deckung der kurzfristigen Schulden durch liquide Mittel und Forderungen "
                                 "(Quick Ratio).",
                                 "(Liquide Mittel + Forderungen) ÷ kurzfristige Verbindlichkeiten × 100",
                                 "mindestens 100 %; darunter droht ein Engpass"),
    "liquiditaet_3_grades_pct": ("Deckung der kurzfristigen Schulden durch das gesamte Umlaufvermögen "
                                 "(Current Ratio).",
                                 "Umlaufvermögen ÷ kurzfristige Verbindlichkeiten × 100",
                                 "150–200 % gelten als gesund"),
    "working_capital": ("Umlaufvermögen, das nach Abzug der kurzfristigen Schulden übrig bleibt.",
                        "Umlaufvermögen − kurzfristige Verbindlichkeiten",
                        "positiv = kurzfristig solide finanziert; negativ = Warnsignal"),
    "anlagendeckungsgrad_1_pct": ("Wie weit das Anlagevermögen mit Eigenkapital finanziert ist.",
                                  "Eigenkapital ÷ Anlagevermögen × 100",
                                  "ab 100 % sehr solide; 50–100 % üblich"),
    "anlagendeckungsgrad_2_pct": ("Wie weit das Anlagevermögen langfristig (Eigenkapital + langfristige Schulden) "
                                  "finanziert ist (goldene Bilanzregel).",
                                  "(Eigenkapital + langfristige Verbindlichkeiten) ÷ Anlagevermögen × 100",
                                  "mindestens 100 %"),
    "ebit_marge_pct": ("Operativer Gewinn je Euro Umsatz – vor Zinsen und Steuern.",
                       "EBIT ÷ Umsatz × 100",
                       "stark branchenabhängig; bei kleinen Firmen sind 5–10 % ordentlich, über 10 % gut"),
    "ebitda_marge_pct": ("Operativer Gewinn vor Abschreibungen je Euro Umsatz – Näherung für den operativen "
                         "Cashflow.",
                         "EBITDA ÷ Umsatz × 100",
                         "liegt immer über der EBIT-Marge; branchenabhängig"),
    "umsatzrendite_pct": ("Jahresüberschuss je Euro Umsatz (nach Zinsen und Steuern).",
                          "Jahresüberschuss ÷ Umsatz × 100",
                          "3–5 % üblich, über 8 % gut"),
    "eigenkapitalrendite_pct": ("Verzinsung des eingesetzten Eigenkapitals.",
                                "Jahresüberschuss ÷ Eigenkapital × 100",
                                "sollte deutlich über einer sicheren Anlage liegen, ab ca. 10 % gut"),
    "gesamtkapitalrendite_pct": ("Gewinn bezogen auf das gesamte eingesetzte Kapital.",
                                 "Jahresüberschuss ÷ Bilanzsumme × 100",
                                 "über 5 % gut"),
    "personalquote_pct": ("Anteil der Personalkosten am Umsatz.",
                          "Personalaufwand ÷ Umsatz × 100",
                          "stark branchenabhängig (Handel niedrig, Dienstleistung hoch)"),
    "nettofinanzschulden": ("Bankschulden minus vorhandenes Geld – wird beim Kaufpreis vom Unternehmenswert "
                            "abgezogen.",
                            "Bankverbindlichkeiten − liquide Mittel",
                            "negativ = mehr Geld als Bankschulden (Nettokasse)"),
    "entschuldungsdauer_j": ("Wie viele Jahre die Firma bräuchte, um die Nettofinanzschulden aus dem operativen "
                             "Ergebnis zurückzuzahlen.",
                             "Nettofinanzschulden ÷ EBITDA",
                             "unter 2,5 Jahre gut, über 4 Jahre kritisch"),
    "zinsdeckung_x": ("Wie oft das operative Ergebnis die Zinsen deckt.",
                      "EBIT ÷ Zinsaufwand",
                      "unter 3-fach kritisch"),
    # Positionen
    "bilanzsumme": ("Summe aller Vermögenswerte (= Summe aller Mittelherkunft).", "Aktiva = Passiva", ""),
    "anlagevermoegen": ("Langfristig genutztes Vermögen: Gebäude, Maschinen, Fahrzeuge, IT, Beteiligungen.", "", ""),
    "umlaufvermoegen": ("Kurzfristiges Vermögen: Vorräte, Forderungen, Bank und Kasse.", "", ""),
    "vorraete": ("Material, unfertige und fertige Erzeugnisse, Waren auf Lager.", "", ""),
    "forderungen": ("Noch nicht bezahlte Rechnungen an Kunden und sonstige Ansprüche.", "", ""),
    "liquide_mittel": ("Bargeld und Bankguthaben.", "", ""),
    "eigenkapital": ("Kapital der Eigentümer inkl. Rücklagen und Gewinnvortrag.", "", ""),
    "rueckstellungen": ("Ungewisse Verpflichtungen, z. B. Steuern, Pensionen, Garantien.", "", ""),
    "verbindlichkeiten": ("Alle Schulden der Firma (kurz- und langfristig).", "", ""),
    "verbindlichkeiten_kurzfristig": ("Schulden mit Laufzeit bis 1 Jahr (Lieferanten, Kontokorrent, Steuern).",
                                      "", ""),
    "verbindlichkeiten_langfristig": ("Schulden mit Laufzeit über 1 Jahr (meist Darlehen).", "", ""),
    "bankverbindlichkeiten": ("Kredite und Darlehen bei Banken.", "", ""),
    "umsatz": ("Erlöse aus dem Verkauf von Waren und Leistungen.", "", ""),
    "ebit": ("Operatives Ergebnis vor Zinsen und Steuern (Earnings Before Interest and Taxes).",
             "Jahresüberschuss + Steuern + Zinsaufwand (vereinfacht)", ""),
    "ebitda": ("Operatives Ergebnis vor Zinsen, Steuern und Abschreibungen.", "EBIT + Abschreibungen", ""),
    "abschreibungen": ("Wertverlust des Anlagevermögens, der als Aufwand gebucht wird.", "", ""),
    "jahresueberschuss": ("Gewinn nach Zinsen und Steuern (bei Verlust: Jahresfehlbetrag).", "", ""),
    "zinsaufwand": ("Zinsen für Kredite und Darlehen.", "", ""),
    "steuern": ("Steuern vom Einkommen und Ertrag (Körperschaft-, Gewerbesteuer).", "", ""),
    "personalaufwand": ("Löhne, Gehälter und Sozialabgaben.", "", ""),
}

# Schluessel -> Suchbegriffe (normalisiert: klein, ae/oe/ue/ss, nur Buchstaben/Ziffern)
SYNONYME = {
    "eigenkapitalquote_pct": ["eigenkapitalquote", "ek quote", "ekq", "eigenkapital quote", "equity ratio"],
    "verschuldungsgrad_pct": ["verschuldungsgrad", "verschuldung", "fremdkapitalquote", "gearing", "leverage"],
    "liquiditaet_1_grades_pct": ["liquiditaet 1", "liquiditaet ersten grades", "erste grades", "cash ratio"],
    "liquiditaet_2_grades_pct": ["liquiditaet 2", "liquiditaet zweiten grades", "zweiten grades", "quick ratio",
                                 "liquiditaet"],
    "liquiditaet_3_grades_pct": ["liquiditaet 3", "liquiditaet dritten grades", "dritten grades", "current ratio"],
    "working_capital": ["working capital", "nettoumlaufvermoegen"],
    "anlagendeckungsgrad_1_pct": ["anlagendeckung 1", "anlagendeckung i", "anlagendeckungsgrad 1",
                                  "anlagendeckungsgrad i", "anlagendeckung"],
    "anlagendeckungsgrad_2_pct": ["anlagendeckung 2", "anlagendeckung ii", "anlagendeckungsgrad 2",
                                  "anlagendeckungsgrad ii", "goldene bilanzregel"],
    "ebit_marge_pct": ["ebit marge", "ebitmarge", "operative marge", "marge"],
    "ebitda_marge_pct": ["ebitda marge", "ebitdamarge"],
    "umsatzrendite_pct": ["umsatzrendite", "nettomarge", "netto marge"],
    "eigenkapitalrendite_pct": ["eigenkapitalrendite", "ek rendite", "roe"],
    "gesamtkapitalrendite_pct": ["gesamtkapitalrendite", "gk rendite", "roa", "kapitalrendite"],
    "personalquote_pct": ["personalquote", "personalkostenquote"],
    "nettofinanzschulden": ["nettofinanzschulden", "netto finanzschulden", "nettoverschuldung", "net debt",
                            "nettokasse", "finanzschulden"],
    "entschuldungsdauer_j": ["entschuldungsdauer", "schuldentilgungsdauer", "tilgungsdauer"],
    "zinsdeckung_x": ["zinsdeckung", "zinsdeckungsgrad", "interest coverage"],
    "bilanzsumme": ["bilanzsumme", "bilanz summe"],
    "anlagevermoegen": ["anlagevermoegen", "sachanlagen"],
    "umlaufvermoegen": ["umlaufvermoegen"],
    "vorraete": ["vorraete", "vorrat", "lager", "lagerbestand"],
    "forderungen": ["forderungen", "debitoren", "aussenstaende"],
    "liquide_mittel": ["liquide mittel", "kasse", "bankguthaben", "bargeld", "cash", "kassenbestand"],
    "eigenkapital": ["eigenkapital", "ek"],
    "rueckstellungen": ["rueckstellungen", "rueckstellung"],
    "verbindlichkeiten": ["verbindlichkeiten", "schulden", "fremdkapital"],
    "verbindlichkeiten_kurzfristig": ["kurzfristige verbindlichkeiten", "kurzfristige schulden",
                                      "verbindlichkeiten kurzfristig"],
    "verbindlichkeiten_langfristig": ["langfristige verbindlichkeiten", "langfristige schulden",
                                      "verbindlichkeiten langfristig"],
    "bankverbindlichkeiten": ["bankverbindlichkeiten", "bankschulden", "bankkredite", "kredite", "darlehen",
                              "kreditinstitute"],
    "umsatz": ["umsatz", "umsatzerloese", "erloese", "umsaetze", "revenue"],
    "ebit": ["ebit", "betriebsergebnis", "operatives ergebnis"],
    "ebitda": ["ebitda"],
    "abschreibungen": ["abschreibungen", "abschreibung", "afa"],
    "jahresueberschuss": ["jahresueberschuss", "gewinn", "jahresergebnis", "nettogewinn", "jahresfehlbetrag",
                          "verlust", "ergebnis"],
    "zinsaufwand": ["zinsaufwand", "zinsen", "zinskosten"],
    "steuern": ["steuern", "ertragsteuern", "steuer"],
    "personalaufwand": ["personalaufwand", "personalkosten", "loehne", "gehaelter"],
    # Themen
    "_wert": ["unternehmenswert", "firmenwert", "wert der firma", "was ist die firma wert", "wertspanne",
              "bewertung", "wie viel wert", "wieviel wert", "was wert", "eigenkapitalwert", "equity value"],
    "_multiplikator": ["multiplikator", "multiple", "ebit multiple", "multiples"],
    "_ertragswert": ["ertragswert", "ertragswertverfahren"],
    "_steuerlich": ["steuerlich", "steuerlicher wert", "13 75", "bewg", "vereinfachtes ertragswertverfahren"],
    "_substanzwert": ["substanzwert", "substanz", "stille reserven"],
    "_kapzins": ["kapitalisierungszins", "kapzins", "zinssatz", "renditeerwartung"],
    "_bereinigung": ["bereinigung", "bereinigt", "bereinigen", "normalisierung", "inhabergehalt"],
    "_kaufpreis": ["kaufpreis", "preis", "zu teuer", "guenstig", "teuer", "angebot"],
    "_kaufen": ["soll ich kaufen", "kaufen", "lohnt", "empfehlung", "empfiehlst", "zuschlagen", "investieren",
                "deal"],
    "_staerken": ["staerken", "staerke", "vorteile", "chancen", "was ist gut", "was laeuft gut"],
    "_risiken": ["risiken", "risiko", "schwaechen", "schwaeche", "probleme", "kritisch", "warnsignale",
                 "red flags", "gefahren", "sorgen", "was ist schlecht"],
    "_hinweise": ["pruefhinweise", "hinweise", "auffaelligkeiten", "fehler", "datenqualitaet", "plausibel",
                  "unstimmigkeiten"],
    "_jahre": ["welche jahre", "welche geschaeftsjahre", "zeitraum", "wie viele geschaeftsjahre"],
    "_entwicklung": ["entwicklung", "wachstum", "trend", "cagr", "verlauf", "gewachsen", "veraenderung"],
    "_zusammenfassung": ["zusammenfassung", "ueberblick", "fazit", "kurz", "summary", "gesamtbild",
                         "wie steht die firma", "wie gesund", "board"],
    "_checkliste": ["checkliste", "qualitativ", "qualitative", "zuschlag", "abschlag", "kundenkonzentration",
                    "inhaberabhaengigkeit"],
    "_hilfe": ["hilfe", "was kannst du", "was weisst du", "beispiele", "help", "fragen"],
    "_hallo": ["hallo", "hi", "moin", "servus", "guten tag", "danke", "dankeschoen"],
}

ERKLAER_WOERTER = ("was ist", "was sind", "was bedeutet", "was heisst", "erklaer", "definition", "formel",
                   "wie berechnet", "wie wird", "bedeutung")

# Kennzahl -> Stichwort, unter dem sie in firmenwert.kommentar() eingeordnet wird
KOM_BEZUG = {
    "eigenkapitalquote_pct": "Eigenkapital", "liquiditaet_2_grades_pct": "Liquidität 2", "entschuldungsdauer_j":
    "Entschuldungsdauer", "zinsdeckung_x": "Zinsdeckung", "ebit_marge_pct": "EBIT-Marge", "umsatz": "Umsatzwachstum",
    "jahresueberschuss": "Jahresfehlbetrag", "eigenkapital": "Eigenkapital", "_kaufpreis": "Kaufpreis",
}

ICON = {"gut": "🟢", "neutral": "🟡", "kritisch": "🔴"}

BEISPIELE = [
    "Wie steht die Firma insgesamt da?",
    "Was ist die Firma wert?",
    "Welche Risiken gibt es?",
    "Wie hoch ist die Eigenkapitalquote?",
    "Wie hat sich der Umsatz entwickelt?",
    "Was bedeutet Entschuldungsdauer?",
    "Ist der Kaufpreis angemessen?",
    "Gibt es Auffälligkeiten in den Daten?",
]

HINWEIS = "Entscheidungshilfe aus deinen Zahlen – keine Steuer-, Rechts- oder Anlageberatung."


# --------------------------------------------------------------------------------------------- Hilfen
def normalisieren(text: str) -> str:
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("-", " "), (",", " ")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " " + re.sub(r"\s+", " ", t).strip() + " "


def themen(frage: str) -> list[str]:
    """Erkannte Themen in Reihenfolge ihres Auftretens; laengere Begriffe gewinnen (EBIT-Marge vor EBIT)."""
    t = normalisieren(frage)
    treffer = []
    for key, woerter in SYNONYME.items():
        for w in woerter:
            for m in re.finditer(re.escape(" " + w + " "), t):
                treffer.append((len(w), m.start(), m.start() + len(w) + 1, key))
    treffer.sort(key=lambda x: (-x[0], x[1]))
    belegt, gewaehlt = [], []
    for _, a, b, key in treffer:
        if any(a < y and x < b for x, y in belegt):
            continue
        belegt.append((a, b))
        gewaehlt.append((a, key))
    keys = []
    for _, k in sorted(gewaehlt):
        if k not in keys:
            keys.append(k)
    if not keys:                       # Tippfehler: einzelne Woerter unscharf vergleichen
        einzel = {w: k for k, ws in SYNONYME.items() for w in ws if " " not in w and len(w) >= 7}
        for wort in t.split():
            if len(wort) >= 7:
                nah = difflib.get_close_matches(wort, list(einzel), n=1, cutoff=0.86)
                if nah and einzel[nah[0]] not in keys:
                    keys.append(einzel[nah[0]])
    # allgemeine Themen nur, wenn nichts Konkreteres erkannt wurde
    if len(keys) > 1:
        keys = [k for k in keys if k not in ("_hallo", "_hilfe")] or keys
    return keys


def _fmt(x, einheit: str) -> str:
    if x is None:
        return "–"
    if einheit == "€":
        return f"{F._fmt(x)} €"
    if einheit == "x":
        return f"{F._fmt(x, 1)}-fach"
    if einheit == "J.":
        return f"{F._fmt(x, 1)} Jahre"
    return f"{F._fmt(x, 1)} %"


def _delta(alt, neu, einheit: str) -> str:
    if alt is None or neu is None:
        return ""
    d = neu - alt
    vz = "+" if d >= 0 else "−"
    if einheit == "%":
        return f"{vz}{F._fmt(abs(d), 1)} Prozentpunkte"
    if einheit == "€":
        rel = f", {vz}{F._fmt(abs(d) / abs(alt) * 100, 1)} %" if alt else ""
        return f"{vz}{F._fmt(abs(d))} €{rel}"
    return f"{vz}{F._fmt(abs(d), 1)}"


def _jahre_in(frage: str, jahre: list[int]) -> list[int]:
    gefragt = [int(x) for x in re.findall(r"\b(?:19|20)\d\d\b", frage or "")]
    return [j for j in gefragt if j in jahre]


def _reihe(key: str, k: dict) -> tuple[dict, str, str]:
    """-> ({jahr: wert}, Anzeigename, Einheit)"""
    if key in F.KENNZAHLEN:
        name, einheit, _ = F.KENNZAHLEN[key]
        return k["kennz"].get(key, {}), name, einheit
    return ({j: w[key] for j, w in k["wj"].items() if w.get(key) is not None}, I.NAMEN.get(key, key), "€")


def _erklaerung(key: str) -> str:
    was, formel, regel = ERKLAERUNG.get(key, ("", "", ""))
    teile = []
    if was:
        teile.append(f"*Was ist das?* {was}")
    if formel:
        teile.append(f"*Formel:* {formel}")
    if regel:
        teile.append(f"*Faustregel:* {regel}")
    return "\n\n".join(teile)


def _einordnung(key: str, k: dict) -> list[str]:
    wort = KOM_BEZUG.get(key)
    if not wort:
        return []
    return [f"{ICON[s]} {t}" for s, t in k.get("kom", []) if wort.lower() in t.lower()]


# --------------------------------------------------------------------------------------------- Antworten
def _antwort_zahl(key: str, frage: str, k: dict, nur_erklaeren: bool) -> str:
    reihe, name, einheit = _reihe(key, k)
    jahre = k["jahre"]
    erkl = _erklaerung(key)
    if not reihe:
        return (f"**{name}** liegt für diese Firma nicht vor (Position fehlt in den Daten oder ist nicht "
                f"berechenbar).\n\n{erkl}").strip()
    if nur_erklaeren:
        letzt = max(reihe)
        return f"**{name}**\n\n{erkl}\n\nBei dieser Firma {letzt}: **{_fmt(reihe[letzt], einheit)}**."
    gefragt = _jahre_in(frage, jahre)
    zeilen = []
    if gefragt:
        for j in gefragt:
            zeilen.append(f"**{name} {j}: {_fmt(reihe.get(j), einheit)}**")
        if len(gefragt) == 2:
            d = _delta(reihe.get(gefragt[0]), reihe.get(gefragt[1]), einheit)
            if d:
                zeilen.append(f"Veränderung {gefragt[0]} → {gefragt[1]}: {d}")
    else:
        vorhanden = [j for j in jahre if j in reihe]
        letzt = vorhanden[-1]
        z = f"**{name} {letzt}: {_fmt(reihe[letzt], einheit)}**"
        if len(vorhanden) > 1:
            vor = vorhanden[-2]
            z += f" (Vorjahr {vor}: {_fmt(reihe[vor], einheit)}; {_delta(reihe[vor], reihe[letzt], einheit)})"
        zeilen.append(z)
        if len(vorhanden) > 2:
            zeilen.append("Verlauf: " + " → ".join(f"{j}: {_fmt(reihe[j], einheit)}" for j in vorhanden))
    zeilen += _einordnung(key, k)
    if erkl:
        zeilen.append(erkl)
    return "\n\n".join(zeilen)


def _wert(k: dict) -> str:
    bew = k.get("bew") or {}
    if "fehler" in bew or "spanne" not in bew:
        z = ["Für eine Wertspanne fehlen positive Ergebnisse (EBIT bzw. Jahresüberschuss)."]
        if "substanzwert" in bew:
            z.append(f"Substanzwert (Eigenkapital + stille Reserven): **{_fmt(bew['substanzwert'], '€')}**")
        return "\n\n".join(z + [f"ℹ️ {h}" for h in bew.get("hinweise", [])])
    lo, hi = bew["spanne"]
    kopf = f"**Wertspanne für das Eigenkapital: {_fmt(lo, '€')} – {_fmt(hi, '€')}**"
    punkte = []
    if "multiplikator" in bew:
        a, b = bew["multiplikator"]["ek_quali"]
        punkte.append(f"- Multiplikator auf bereinigtes EBIT: {_fmt(a, '€')} – {_fmt(b, '€')}")
    if "ertragswert" in bew:
        punkte.append(f"- Ertragswert bei {F._fmt(bew['ertragswert']['kapzins_pct'], 1)} % Zins: "
                      f"{_fmt(bew['ertragswert']['quali'], '€')}")
    if "substanzwert" in bew:
        punkte.append(f"- Substanzwert (Untergrenze-Indikator): {_fmt(bew['substanzwert'], '€')}")
    punkte.append(f"- abzüglich Nettofinanzschulden {_fmt(bew['nettofinanzschulden'], '€')}; Checkliste "
                  f"{'+' if bew['quali_faktor'] >= 0 else '−'}{F._fmt(abs(bew['quali_faktor']) * 100, 1)} %")
    z = [kopf, "So kommt sie zustande (Einstellungen im Tab *Unternehmenswert*):\n" + "\n".join(punkte)]
    if bew.get("kaufpreis_lage"):
        z.append(f"Der geforderte Kaufpreis {_fmt(bew['kaufpreis'], '€')} liegt **{bew['kaufpreis_lage']}**.")
    z.append("Das ist eine Spanne aus vereinfachten Verfahren, keine Bewertung nach IDW S1.")
    return "\n\n".join(z)


def _multiplikator(k: dict) -> str:
    bew = k.get("bew") or {}
    z = ["**EBIT-Multiplikator:** Der Unternehmenswert wird als Vielfaches des nachhaltigen (bereinigten) EBIT "
         "geschätzt. Davon werden die Nettofinanzschulden abgezogen – übrig bleibt der Wert des Eigenkapitals."]
    m = bew.get("multiplikator")
    if m and bew.get("ebit_basis"):
        f1, f2 = m["ev"][0] / bew["ebit_basis"], m["ev"][1] / bew["ebit_basis"]
        z.append(f"Bei dieser Firma: bereinigtes EBIT {_fmt(bew['ebit_basis'], '€')} (Ø {bew['ebit_jahre']} Jahre) × "
                 f"{F._fmt(f1, 1)} bis {F._fmt(f2, 1)} = Unternehmenswert {_fmt(m['ev'][0], '€')} – "
                 f"{_fmt(m['ev'][1], '€')}; nach Nettofinanzschulden und Checkliste "
                 f"**{_fmt(m['ek_quali'][0], '€')} – {_fmt(m['ek_quali'][1], '€')}**.")
    else:
        z.append("Für diese Firma nicht berechenbar (bereinigtes EBIT fehlt oder ist ≤ 0).")
    z.append("*Faustregel:* kleine und mittlere Firmen oft 4- bis 8-faches EBIT, abhängig von Branche, Größe und "
             "Risiko.")
    return "\n\n".join(z)


def _ertragswert(k: dict) -> str:
    bew = k.get("bew") or {}
    z = ["**Ertragswert:** nachhaltiger (bereinigter) Jahresüberschuss geteilt durch die Rendite, die du als Käufer "
         "verlangst (Kapitalisierungszins). Formel: Jahresüberschuss ÷ Zins."]
    e = bew.get("ertragswert")
    if e:
        z.append(f"Bei dieser Firma: {_fmt(bew['jue_basis'], '€')} ÷ {F._fmt(e['kapzins_pct'], 1)} % = "
                 f"{_fmt(e['wert'], '€')}, nach Checkliste **{_fmt(e['quali'], '€')}**.")
    else:
        z.append("Für diese Firma nicht berechenbar (bereinigter Jahresüberschuss ≤ 0).")
    return "\n\n".join(z)


def _steuerlich(k: dict) -> str:
    e = (k.get("bew") or {}).get("ertragswert")
    z = ["**Steuerlicher Wert:** vereinfachtes Ertragswertverfahren nach § 203 BewG – Jahresertrag × Faktor 13,75. "
         "Wird z. B. bei Erbschaft und Schenkung genutzt und liegt für kleine Firmen meist deutlich über "
         "Marktpreisen. In der App nur als Vergleich."]
    if e:
        z.append(f"Bei dieser Firma: **{_fmt(e['steuerlich'], '€')}**.")
    return "\n\n".join(z)


def _substanzwert(k: dict) -> str:
    bew = k.get("bew") or {}
    z = ["**Substanzwert:** Eigenkapital laut Bilanz plus stille Reserven (z. B. Grundstück über Buchwert). Er zeigt, "
         "was an Vermögen da ist, und dient als Untergrenze-Indikator – Ertragskraft bleibt unberücksichtigt."]
    if "substanzwert" in bew:
        z.append(f"Bei dieser Firma: **{_fmt(bew['substanzwert'], '€')}**.")
    return "\n\n".join(z)


def _kapzins(k: dict) -> str:
    e = (k.get("bew") or {}).get("ertragswert")
    z = ["**Kapitalisierungszins:** die jährliche Rendite, die du als Käufer auf den Kaufpreis erwartest. Je höher "
         "das Risiko, desto höher der Zins – und desto niedriger der Ertragswert. Für kleine Firmen oft 10–20 %."]
    if e:
        z.append(f"Aktuell eingestellt: **{F._fmt(e['kapzins_pct'], 1)} %** (änderbar im Tab *Unternehmenswert*).")
    return "\n\n".join(z)


def _bereinigung(k: dict) -> str:
    return ("**Bereinigung:** Das EBIT wird um Effekte korrigiert, die nach dem Kauf wegfallen oder neu entstehen – "
            "z. B. + zu hohes Inhabergehalt, + einmalige Kosten, − fehlendes marktübliches Geschäftsführergehalt, "
            "− künftige Miete für ein bisher eigenes Gebäude. Einstellbar im Tab *Unternehmenswert*; für den "
            "Ertragswert wird die Bereinigung pauschal nach 30 % Steuern angesetzt.")


def _kaufpreis(k: dict) -> str:
    bew = k.get("bew") or {}
    if not bew.get("kaufpreis"):
        return ("Es ist noch kein Kaufpreis eingetragen. Trage ihn im Tab *Unternehmenswert* unter „Geforderter "
                "Kaufpreis“ ein – dann vergleiche ich ihn mit der Wertspanne.")
    z = [f"**Geforderter Kaufpreis: {_fmt(bew['kaufpreis'], '€')}**"]
    if bew.get("kaufpreis_lage"):
        lo, hi = bew["spanne"]
        z.append(f"Er liegt **{bew['kaufpreis_lage']}** ({_fmt(lo, '€')} – {_fmt(hi, '€')}).")
    if bew.get("kaufpreis_multiple") is not None:
        z.append(f"Inklusive übernommener Nettofinanzschulden entspricht das dem "
                 f"**{F._fmt(bew['kaufpreis_multiple'], 1)}-fachen** bereinigten EBIT.")
    return "\n\n".join(z)


def _liste(k: dict, stufen: tuple, titel: str, leer: str) -> str:
    eintraege = [f"- {ICON[s]} {t}" for s, t in k.get("kom", []) if s in stufen]
    return f"**{titel}**\n\n" + ("\n".join(eintraege) if eintraege else leer)


def _risiken(k: dict) -> str:
    text = _liste(k, ("kritisch",), "Risiken nach den Faustregeln", "Keine roten Punkte bei den Kennzahlen.")
    beob = [f"- {ICON[s]} {t}" for s, t in k.get("kom", []) if s == "neutral"]
    if beob:
        text += "\n\n**Beobachten**\n\n" + "\n".join(beob)
    text += ("\n\nNicht aus der Bilanz ablesbar und im Kauf-Check wichtig: Kundenkonzentration, "
             "Inhaberabhängigkeit, Investitionsstau, Rechts- und Haftungsrisiken (siehe Checkliste).")
    return text


def _hinweise(k: dict) -> str:
    h = k.get("hinweise") or []
    if not h:
        return "Keine Auffälligkeiten in den Daten gefunden."
    mehr = f"\n\n… und {len(h) - 10} weitere (siehe „Prüfhinweise“ oben)." if len(h) > 10 else ""
    return f"**{len(h)} Prüfhinweis(e):**\n\n" + "\n".join(f"- {x}" for x in h[:10]) + mehr


def _jahre(k: dict) -> str:
    jahre = k["jahre"]
    return (f"Ausgewertet sind **{len(jahre)} Geschäftsjahr(e): {', '.join(map(str, jahre))}**. Für die Bewertung "
            f"zählt der Durchschnitt der letzten bis zu 3 Jahre.")


def _entwicklung(k: dict) -> str:
    tr, jahre = k.get("tr") or {}, k["jahre"]
    if len(jahre) < 2:
        return "Für die Entwicklung braucht es mindestens zwei Geschäftsjahre."
    z = [f"**Entwicklung {jahre[0]}–{jahre[-1]}**"]
    if tr.get("umsatz_cagr_pct") is not None:
        a, b = tr["umsatz_spanne"]
        z.append(f"- Umsatz: {F._fmt(tr['umsatz_cagr_pct'], 1)} % pro Jahr ({a}–{b})")
    for key in ("ebit", "jahresueberschuss"):
        reihe, name, _ = _reihe(key, k)
        v = [j for j in jahre if j in reihe]
        if len(v) >= 2:
            z.append(f"- {name}: {_fmt(reihe[v[0]], '€')} → {_fmt(reihe[v[-1]], '€')}")
    for key in ("ebit_marge_pct", "eigenkapitalquote_pct", "liquiditaet_2_grades_pct"):
        t = tr.get(key)
        if t:
            z.append(f"- {F.KENNZAHLEN[key][0]}: {F._fmt(t['erst'], 1)} % → {F._fmt(t['letzt'], 1)} % "
                     f"({_delta(t['erst'], t['letzt'], '%')})")
    return z[0] + "\n\n" + "\n".join(z[1:])


def _zusammenfassung(k: dict) -> str:
    jahre, wj, kom = k["jahre"], k["wj"], k.get("kom") or []
    j = jahre[-1]
    w = wj[j]
    n = {s: sum(1 for x, _ in kom if x == s) for s in ICON}
    if n["kritisch"] >= 3 or (w.get("eigenkapital") or 0) < 0:
        urteil = "🔴 **Gesamtbild: kritisch** – mehrere Warnsignale."
    elif n["kritisch"]:
        urteil = "🟡 **Gesamtbild: gemischt** – solide Teile, aber einzelne Warnsignale."
    else:
        urteil = "🟢 **Gesamtbild: solide** – keine roten Punkte bei den Kennzahlen."
    z = [f"**{k.get('firma') or 'Die Firma'} – Stand {j}**", urteil]
    eckdaten = []
    for key in ("umsatz", "ebit", "jahresueberschuss"):
        if w.get(key) is not None:
            eckdaten.append(f"{I.NAMEN[key]} {_fmt(w[key], '€')}")
    for key in ("ebit_marge_pct", "eigenkapitalquote_pct"):
        v = k["kennz"].get(key, {}).get(j)
        if v is not None:
            eckdaten.append(f"{F.KENNZAHLEN[key][0]} {_fmt(v, '%')}")
    if eckdaten:
        z.append(" · ".join(eckdaten))
    bew = k.get("bew") or {}
    if "spanne" in bew:
        z.append(f"Wertspanne Eigenkapital: {_fmt(bew['spanne'][0], '€')} – {_fmt(bew['spanne'][1], '€')}"
                 + (f"; Kaufpreis {bew['kaufpreis_lage']}" if bew.get("kaufpreis_lage") else ""))
    z.append(f"Ampeln: 🟢 {n['gut']} · 🟡 {n['neutral']} · 🔴 {n['kritisch']} – frag z. B. nach „Risiken“ oder "
             "„Stärken“ für Details.")
    return "\n\n".join(z)


def _kaufen(k: dict) -> str:
    return ("Eine Kaufempfehlung gebe ich nicht – die Entscheidung hängt auch an Dingen, die nicht in der Bilanz "
            "stehen (Kunden, Personal, Markt, Verträge). Was die Zahlen sagen:\n\n" + _zusammenfassung(k)
            + ("\n\n" + _kaufpreis(k) if (k.get("bew") or {}).get("kaufpreis") else "")
            + "\n\nVor einem Kauf: Due Diligence mit Steuerberater bzw. Wirtschaftsprüfer.")


def _checkliste(k: dict) -> str:
    q = (k.get("bew") or {}).get("quali_faktor")
    z = ["**Checkliste (qualitative Faktoren):** Kundenkonzentration, Inhaberabhängigkeit, Schlüsselpersonal, Markt, "
         "wiederkehrende Umsätze, Lieferanten, Investitionsstau, Rechtsrisiken, Prozesse, Standort.",
         "Gewichte (eigene Vereinfachung): gut +2 %, neutral 0, kritisch −5 %, unbekannt −1 %; insgesamt −30 % bis "
         "+15 %. Der Faktor wirkt auf Multiplikator- und Ertragswert."]
    if q is not None:
        z.append(f"Aktuell: **{'+' if q >= 0 else '−'}{F._fmt(abs(q) * 100, 1)} %**.")
    return "\n\n".join(z)


def _hilfe(k: dict) -> str:
    return ("Ich beantworte Fragen zu den hochgeladenen Zahlen – lokal, ohne KI. Zum Beispiel:\n\n"
            + "\n".join(f"- {b}" for b in BEISPIELE)
            + "\n\nIch kenne alle Kennzahlen (Eigenkapitalquote, Liquidität, EBIT-Marge, Entschuldungsdauer …), "
              "Bilanzpositionen (Umsatz, EBIT, Eigenkapital …) und die Bewertungsverfahren. Ein Jahr in der Frage "
              "(„Umsatz 2023“) oder zwei Jahre („EBIT 2022 und 2024“) werden berücksichtigt.")


THEMA = {"_wert": _wert, "_multiplikator": _multiplikator, "_ertragswert": _ertragswert, "_steuerlich": _steuerlich,
         "_substanzwert": _substanzwert, "_kapzins": _kapzins, "_bereinigung": _bereinigung, "_kaufpreis": _kaufpreis,
         "_kaufen": _kaufen, "_risiken": _risiken, "_hinweise": _hinweise, "_jahre": _jahre,
         "_entwicklung": _entwicklung, "_zusammenfassung": _zusammenfassung, "_checkliste": _checkliste,
         "_hilfe": _hilfe,
         "_staerken": lambda k: _liste(k, ("gut",), "Stärken nach den Faustregeln", "Keine grünen Punkte."),
         "_hallo": lambda k: "Hallo! Frag mich etwas zu den Zahlen, z. B. „Was ist die Firma wert?“ – oder "
                             "„Hilfe“ für Beispiele."}


def antwort(frage: str, kontext: dict) -> str:
    """Beantwortet eine Frage aus den berechneten Zahlen. Gibt Markdown zurueck."""
    if not (frage or "").strip():
        return _hilfe(kontext)
    if not kontext.get("jahre"):
        return "Es sind noch keine Zahlen ausgewertet. Bitte zuerst Dateien hochladen und die Zuordnung übernehmen."
    keys = themen(frage)
    # "Kaufpreis" in einer Kauf-Frage beantwortet _kaufen bereits mit
    if "_kaufen" in keys and "_kaufpreis" in keys:
        keys.remove("_kaufpreis")
    if not keys:
        nah = difflib.get_close_matches(normalisieren(frage).strip(), [b.lower() for b in BEISPIELE], n=2,
                                        cutoff=0.4)
        vorschlag = ("\n\nMeintest du: " + " oder ".join(f"„{n[:1].upper() + n[1:]}“" for n in nah)) if nah else ""
        return ("Dazu finde ich nichts in meinen Themen. Frag nach einer Kennzahl, einer Bilanzposition, dem "
                "Unternehmenswert, Risiken oder Prüfhinweisen – oder tippe „Hilfe“." + vorschlag)
    erklaeren = any(w in normalisieren(frage) for w in ERKLAER_WOERTER)
    teile = []
    for key in keys[:3]:
        if key in THEMA:
            teile.append(THEMA[key](kontext))
        else:
            teile.append(_antwort_zahl(key, frage, kontext, erklaeren))
    if len(keys) > 3:
        teile.append("_(Bitte höchstens drei Themen pro Frage – die übrigen gern einzeln fragen.)_")
    return "\n\n---\n\n".join(teile)
