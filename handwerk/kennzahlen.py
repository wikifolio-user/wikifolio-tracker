"""Kennzahlen (docs/handwerk/05_berechnungsmodell.md, 5.2), Working Capital und "profitabel, aber illiquide".

Jede Kennzahl ist eine feste Formel ueber Jahreswerte aus `finanzen`. Fehlt eine Eingabe, ist die Kennzahl
`None` und nennt, was fehlt - nie 0. Eine Bewertung gegen "branchenueblich" gibt es hier nicht: dafuer braucht
es Vergleichsdaten mit Quelle (04 · 4.3), die das Verbundprofil noch nicht enthaelt.
"""
import datetime

from handwerk import finanzen as F
from handwerk import werte as W

GRUPPEN = ("Finanzen", "Produktivität", "Vertrieb & Service", "Working Capital", "Anlagen & Personal")


class _Ctx:
    """Liefert Jahreswerte und merkt sich fehlende Eingaben."""

    def __init__(self, a, jahr, letztes):
        self.a, self.j, self.letztes = a, jahr, letztes
        self.fehlt, self.hinweis = [], []

    def v(self, feld):
        x, h = F.wert(self.a, self.j, feld)
        if x is None:
            x, h = self._ersatz(feld)
        if x is None:
            lab = "Gesamtleistung (Umsatz, Bestandsveränderung)" if feld == "gesamtleistung" else F.FELDER[feld][0]
            if lab not in self.fehlt:
                self.fehlt.append(lab)
        elif h and h not in self.hinweis:
            self.hinweis.append(h)
        return x

    def _ersatz(self, feld):
        """Nur fuer das letzte Jahr: aktuelle Angaben aus dem Fragenkatalog (STA-14, KPI-01, WC-05)."""
        if self.j != self.letztes:
            return None, ""
        quelle = {"koepfe": "STA-14", "produktive_fte": "KPI-01", "erhaltene_anzahlungen": "WC-05"}.get(feld)
        if quelle:
            x = W.zahl(self.a["antworten"].get(quelle))
            if x is not None:
                return x, f"{F.FELDER[feld][0]} aus {quelle} (aktueller Stand)"
        return None, ""

    def teil(self, z, n, faktor=1.0):
        if z is None or n is None:
            return None
        if n == 0:
            self.fehlt.append("Nenner ist 0")
            return None
        return z / n * faktor


def _gl(c):
    """Gesamtleistung = Umsatz + Bestandsveraenderung (+ aktivierte Eigenleistungen, falls ausgewiesen)."""
    u, b = c.v("umsatz"), c.v("bestandsveraenderung")
    if u is None or b is None:
        return None
    ae = F.roh(c.a, c.j, "aktivierte_eigenleistungen")
    return u + b + (ae or 0)          # HGB weist Nullposten nicht aus: fehlende aktivierte Eigenleistungen = keine


def _rohertrag(c):
    u, b, m, f = c.v("umsatz"), c.v("bestandsveraenderung"), c.v("materialaufwand"), c.v("fremdleistungen")
    return None if None in (u, b, m, f) else u + b - m - f


def _summe(c, *felder):
    xs = [c.v(f) for f in felder]
    return None if None in xs else sum(xs)


def _db_std(c):
    u, m, f, l = c.v("umsatz"), c.v("materialaufwand"), c.v("fremdleistungen"), c.v("lohneinzelkosten")
    return c.teil(None if None in (u, m, f, l) else u - m - f - l, c.v("abgerechnete_stunden"))


def _reichweite(c):
    """Auftragsbestand gewichtet ÷ (Umsatz Ø3J ÷ 12). Braucht drei Jahre Umsatz bis zu diesem Jahr."""
    bestand = c.v("auftragsbestand_gewichtet")
    us = [F.roh(c.a, j, "umsatz") for j in (c.j - 2, c.j - 1, c.j)]
    if None in us:
        c.fehlt.append("Umsatz der letzten drei Jahre")
        return None
    return c.teil(bestand, sum(us) / 3 / 12)


def _fahrzeugalter(c):
    """Ø (Geschaeftsjahr − Baujahr) aus der Fahrzeugliste ANL-03 - nur fuer das letzte Jahr."""
    if c.j != c.letztes:
        c.fehlt.append("Fahrzeugliste nur für das aktuelle Jahr")
        return None
    wo = c.a["antworten"].get("ANL-03")
    zeilen = wo.get("wert") if wo and wo.get("status") == "erfasst" and isinstance(wo.get("wert"), list) else None
    if not zeilen:
        c.fehlt.append("Fahrzeugliste (ANL-03)")
        return None
    bj = [W.parse_zahl(F._spalte(z, "Baujahr")) for z in zeilen]
    bj = [int(x) for x in bj if x and 1950 <= x <= c.j]
    if len(bj) < len(zeilen):
        c.fehlt.append(f"Baujahr bei {len(zeilen) - len(bj)} von {len(zeilen)} Fahrzeugen")
        return None
    return sum(c.j - x for x in bj) / len(bj)


# key -> (Bezeichnung, Einheit, Gruppe, Formel, Funktion)
KENNZAHLEN = {
    "ebitda_marge": ("EBITDA-Marge", "%", "Finanzen", "EBITDA ÷ Umsatz",
                     lambda c: c.teil(c.v("ebitda"), c.v("umsatz"), 100)),
    "ebit_marge": ("EBIT-Marge", "%", "Finanzen", "EBIT ÷ Umsatz", lambda c: c.teil(c.v("ebit"), c.v("umsatz"), 100)),
    "ek_quote": ("Eigenkapitalquote", "%", "Finanzen", "Eigenkapital ÷ Bilanzsumme",
                 lambda c: c.teil(c.v("eigenkapital"), c.v("bilanzsumme"), 100)),
    "rohertrag": ("Rohertrag", "€", "Finanzen", "Umsatz ± Bestandsveränderung − Material − Fremdleistungen", _rohertrag),
    "personalquote": ("Personalkostenquote", "%", "Finanzen", "Personalaufwand ÷ Gesamtleistung",
                      lambda c: c.teil(c.v("personalaufwand"), _gl(c), 100)),
    "materialquote": ("Materialquote", "%", "Finanzen", "Materialaufwand ÷ Gesamtleistung",
                      lambda c: c.teil(c.v("materialaufwand"), _gl(c), 100)),
    "fremdleistungsquote": ("Fremdleistungsquote", "%", "Finanzen", "Fremdleistungen ÷ Gesamtleistung",
                            lambda c: c.teil(c.v("fremdleistungen"), _gl(c), 100)),
    "cash_conversion": ("Cash Conversion", "%", "Finanzen", "operativer Cashflow ÷ EBITDA",
                        lambda c: c.teil(c.v("operativer_cashflow"), c.v("ebitda"), 100)),
    "umsatz_je_ma": ("Umsatz je Mitarbeiter", "€", "Produktivität", "Umsatz ÷ Köpfe",
                     lambda c: c.teil(c.v("umsatz"), c.v("koepfe"))),
    "umsatz_je_prod": ("Umsatz je produktivem Mitarbeiter", "€", "Produktivität", "Umsatz ÷ produktive FTE",
                       lambda c: c.teil(c.v("umsatz"), c.v("produktive_fte"))),
    "rohertrag_je_std": ("Rohertrag je produktiver Stunde", "€/h", "Produktivität",
                         "Rohertrag ÷ verrechenbare Stunden", lambda c: c.teil(_rohertrag(c), c.v("verrechenbare_stunden"))),
    "produktivitaetsquote": ("Produktivitätsquote", "%", "Produktivität",
                             "verrechenbare Stunden ÷ Anwesenheitsstunden produktiv",
                             lambda c: c.teil(c.v("verrechenbare_stunden"), c.v("anwesenheitsstunden_produktiv"), 100)),
    "abrechnungsquote": ("Abrechnungsquote", "%", "Produktivität", "abgerechnete ÷ verrechenbare Stunden",
                         lambda c: c.teil(c.v("abgerechnete_stunden"), c.v("verrechenbare_stunden"), 100)),
    "stundensatz_real": ("Realisierter Stundenverrechnungssatz", "€/h", "Produktivität",
                         "Lohnerlöse ÷ abgerechnete Stunden",
                         lambda c: c.teil(c.v("lohnerloese"), c.v("abgerechnete_stunden"))),
    "db_je_std": ("Deckungsbeitrag je Stunde", "€/h", "Produktivität",
                  "(Umsatz − Material − Fremdleistung − Lohneinzelkosten) ÷ abgerechnete Stunden", _db_std),
    "nachtragsquote": ("Nachtragsquote", "%", "Vertrieb & Service", "genehmigte Nachträge ÷ Hauptauftragswert",
                       lambda c: c.teil(c.v("nachtraege_genehmigt"), c.v("hauptauftragswert"), 100)),
    "reklamationsquote": ("Reklamationsquote", "%", "Vertrieb & Service", "Reklamationskosten ÷ Umsatz",
                          lambda c: c.teil(c.v("reklamationskosten"), c.v("umsatz"), 100)),
    "angebotsquote_anzahl": ("Angebots-Erfolgsquote (Anzahl)", "%", "Vertrieb & Service", "Aufträge ÷ Angebote",
                             lambda c: c.teil(c.v("auftraege_anzahl"), c.v("angebote_anzahl"), 100)),
    "angebotsquote_wert": ("Angebots-Erfolgsquote (Wert)", "%", "Vertrieb & Service", "Auftragswert ÷ Angebotswert",
                           lambda c: c.teil(c.v("auftraege_wert"), c.v("angebote_wert"), 100)),
    "auftragsreichweite": ("Auftragsreichweite", "Monate", "Vertrieb & Service",
                           "gewichteter Auftragsbestand ÷ (Umsatz Ø3J ÷ 12)", _reichweite),
    "wiederkehrend": ("Wiederkehrender Umsatz", "%", "Vertrieb & Service",
                      "Umsatz aus Wartungs-, Service-, Rahmen- und Objektverträgen ÷ Umsatz",
                      lambda c: c.teil(c.v("wiederkehrender_umsatz"), c.v("umsatz"), 100)),
    "wartung_kuendigung": ("Wartungsvertrags-Kündigungsquote", "%", "Vertrieb & Service",
                           "Kündigungen ÷ Bestand Jahresanfang",
                           lambda c: c.teil(c.v("wartungsvertraege_kuendigungen"), c.v("wartungsvertraege_bestand"), 100)),
    "dso": ("DSO (Forderungslaufzeit)", "Tage", "Working Capital", "Forderungen aLuL ÷ Umsatz × 365",
            lambda c: c.teil(c.v("forderungen_lul"), c.v("umsatz"), 365)),
    "dpo": ("DPO (Lieferantenziel)", "Tage", "Working Capital",
            "Verbindlichkeiten aLuL ÷ (Material + Fremdleistung) × 365",
            lambda c: c.teil(c.v("verbindlichkeiten_lul"), _summe(c, "materialaufwand", "fremdleistungen"), 365)),
    "dio": ("DIO (Lagerdauer)", "Tage", "Working Capital", "Vorräte ÷ Material × 365",
            lambda c: c.teil(c.v("vorraete"), c.v("materialaufwand"), 365)),
    "kfz_je_fahrzeug": ("Fahrzeugkosten je Fahrzeug", "€", "Anlagen & Personal", "Kfz-Aufwand ÷ Anzahl Fahrzeuge",
                        lambda c: c.teil(c.v("kfz_aufwand"), c.v("fahrzeuge_anzahl"))),
    "fahrzeugalter": ("Ø Fahrzeugalter", "Jahre", "Anlagen & Personal", "Mittel (Geschäftsjahr − Baujahr), ANL-03",
                      _fahrzeugalter),
    "investitionsquote": ("Investitionsquote", "%", "Anlagen & Personal", "Investitionen ÷ Abschreibungen",
                          lambda c: c.teil(c.v("investitionen"), c.v("abschreibungen"), 100)),
    "ausbildungsquote": ("Ausbildungsquote", "%", "Anlagen & Personal", "Azubis ÷ Beschäftigte (Köpfe)",
                         lambda c: c.teil(c.v("azubis"), c.v("koepfe"), 100)),
    "fluktuation": ("Fluktuation", "%", "Anlagen & Personal", "Abgänge ÷ Ø Belegschaft",
                    lambda c: c.teil(c.v("abgaenge"), c.v("belegschaft_durchschnitt"), 100)),
}


def berechnen(a, jahr, letztes=None):
    """{key: {"wert": float|None, "fehlt": [...], "hinweis": [...]}} fuer ein Geschaeftsjahr."""
    letztes = letztes if letztes is not None else (F.jahre(a)[-1] if F.jahre(a) else jahr)
    aus = {}
    for k, (_, _, _, _, fn) in KENNZAHLEN.items():
        c = _Ctx(a, jahr, letztes)
        x = fn(c)
        aus[k] = {"wert": x, "fehlt": [] if x is not None else c.fehlt, "hinweis": c.hinweis if x is not None else []}
    return aus


def mittel_3j(werte, gewichtet=False):
    """Ø der letzten drei Werte (aelteste zuerst). Alle drei muessen vorliegen. Gewichtet 1/2/3 (neuestes = 3)."""
    if len(werte) < 3 or any(x is None for x in werte[-3:]):
        return None
    w = (1, 2, 3) if gewichtet else (1, 1, 1)
    return sum(x * g for x, g in zip(werte[-3:], w)) / sum(w)


def uebersicht(a, profil=None):
    """Alle Kennzahlen fuer alle Jahre plus Vorjahresvergleich und Ø3J des letzten Jahres."""
    js = F.jahre(a)
    gewichtet = bool(((profil or {}).get("zielprofil") or {}).get("gewichtung_3j"))
    tab = {j: berechnen(a, j, js[-1]) for j in js}
    vergleich = {}
    if js:
        last = js[-1]
        for k in KENNZAHLEN:
            x = tab[last][k]["wert"]
            vj = tab[js[-2]][k]["wert"] if len(js) >= 2 else None
            vergleich[k] = {"vorjahr": vj, "delta": (x - vj) if x is not None and vj is not None else None,
                            "d3j": mittel_3j([tab[j][k]["wert"] for j in js[-3:]], gewichtet)}
    return {"jahre": js, "werte": tab, "vergleich": vergleich, "gewichtet": gewichtet}


def liquiditaetswarnung(a):
    """'profitabel, aber illiquide' fuer das letzte Jahr mit EBIT. Ergebnis
    {"status": "ja"|"nein"|"nicht prüfbar", "jahr", "gruende": [...], "fehlt": [...]}.
    Ausloeser (Definition, nicht branchenbezogen): EBIT > 0 und mindestens eines von
    operativer Cashflow < 0 | Liquiditaet 2. Grades < 100 % | negativer Monatsendstand in den letzten 12 BWA-Monaten."""
    js = [j for j in F.jahre(a) if F.wert(a, j, "ebit")[0] is not None]
    if not js:
        return {"status": "nicht prüfbar", "jahr": None, "gruende": [], "fehlt": ["EBIT"]}
    j = js[-1]
    ebit = F.wert(a, j, "ebit")[0]
    gruende, fehlt = [], []
    cf = F.roh(a, j, "operativer_cashflow")
    if cf is None:
        fehlt.append("operativer Cashflow")
    elif cf < 0:
        gruende.append(f"operativer Cashflow {j} negativ")
    liq, ford, kv = F.roh(a, j, "liquide_mittel"), F.roh(a, j, "forderungen_lul"), F.roh(a, j, "verbindlichkeiten_kurzfristig")
    if None in (liq, ford, kv):
        fehlt.append("Liquidität 2. Grades (liquide Mittel, Forderungen aLuL, Verbindlichkeiten bis 1 Jahr)")
    elif kv > 0 and (liq + ford) / kv < 1:
        gruende.append(f"Liquidität 2. Grades {j}: {(liq + ford) / kv * 100:.0f} % (< 100 %)")
    bwa = F.bwa_auswertung(a, 12)
    if not bwa["kontostand"]:
        fehlt.append("BWA-Monatsendstände")
    elif bwa["negativ"]:
        gruende.append(f"negativer Monatsendstand in {len(bwa['negativ'])} der letzten {len(bwa['kontostand'])} Monate")
    if ebit <= 0:
        return {"status": "nein", "jahr": j, "gruende": ["EBIT nicht positiv – Frage stellt sich nicht"], "fehlt": fehlt}
    if gruende:
        return {"status": "ja", "jahr": j, "gruende": gruende, "fehlt": fehlt}
    return {"status": "nein" if not fehlt else "nicht prüfbar", "jahr": j, "gruende": [], "fehlt": fehlt}


def working_capital(a, jahr=None, wachstum=None):
    """Betriebsnotwendiges Working Capital (05 · 5.2, FA-28):
    NWC = Vorräte + Forderungen aLuL + noch nicht abgerechnete Leistungen (WC-04, nur aktuelles Jahr)
          − Verbindlichkeiten aLuL − erhaltene Anzahlungen.
    `wachstum` = geplanter Umsatzzuwachs in €; Mehrbedarf = NWC-Quote × Zuwachs."""
    js = F.jahre(a)
    if not js:
        return None
    j = jahr or js[-1]
    c = _Ctx(a, j, js[-1])
    teile = {"vorraete": c.v("vorraete"), "forderungen_lul": c.v("forderungen_lul"),
             "verbindlichkeiten_lul": c.v("verbindlichkeiten_lul"), "erhaltene_anzahlungen": c.v("erhaltene_anzahlungen")}
    na = W.zahl(a["antworten"].get("WC-04")) if j == js[-1] else None
    nwc = None
    if None not in teile.values():
        nwc = teile["vorraete"] + teile["forderungen_lul"] + (na or 0) - teile["verbindlichkeiten_lul"] \
            - teile["erhaltene_anzahlungen"]
    u = c.v("umsatz")
    quote = nwc / u * 100 if nwc is not None and u else None
    kz = berechnen(a, j, js[-1])
    dso, dio, dpo = (kz[k]["wert"] for k in ("dso", "dio", "dpo"))
    bwa = F.bwa_auswertung(a, 12)
    return {
        "jahr": j, "teile": teile, "nicht_abgerechnet": na, "nwc": nwc, "quote": quote,
        "dso": dso, "dio": dio, "dpo": dpo,
        "ccc": dso + dio - dpo if None not in (dso, dio, dpo) else None,
        "saison_abschlag": bwa["liquiditaets_abschlag"], "tief": bwa["tief"],
        "wachstum": wachstum, "wachstum_bedarf": quote / 100 * wachstum if quote is not None and wachstum else None,
        "fehlt": c.fehlt, "hinweis": c.hinweis + ([] if na is not None or j != js[-1] else
                                                  ["Noch nicht abgerechnete Leistungen (WC-04) nicht erfasst – im NWC nicht enthalten"]),
    }


def stichtag(a):
    s = (a.get("kopf") or {}).get("bewertungsstichtag")
    try:
        return datetime.date.fromisoformat(s) if s else datetime.date.today()
    except ValueError:
        return datetime.date.today()


def schuldendienst(a):
    """Verschuldung und Kapitaldienst des letzten Jahres (Definitionen, keine Branchenwerte):
    Nettofinanzverschuldung = Verbindlichkeiten ggü. Kreditinstituten − liquide Mittel (Abschluss)
    Kapitaldienstdeckung    = EBITDA ÷ (Zins + Tilgung laut FIN-05 + Leasingraten p. a. laut FIN-06)."""
    js = F.jahre(a)
    if not js:
        return None
    j = js[-1]
    c = _Ctx(a, j, j)
    bank, liq, ebitda = c.v("bankverbindlichkeiten"), c.v("liquide_mittel"), c.v("ebitda")
    nfv = bank - liq if None not in (bank, liq) else None
    fz = F.finanzierung(a, stichtag(a))
    kd = None
    if fz["darlehen"] and not fz["darlehen"]["unvollstaendig"]:
        kd = fz["darlehen"]["kapitaldienst_pa"]
        if fz["leasing"] is not None:
            kd += 0 if fz["leasing"]["unvollstaendig"] else fz["leasing"]["rate_pa"]
    fehlt = list(c.fehlt)
    if kd is None:
        fehlt.append("vollständige Darlehensliste FIN-05 (Restschuld, Zins, Tilgung)")
    if fz["leasing"] is None:
        fehlt.append("Leasingliste FIN-06 (ohne sie zählt nur der Darlehensdienst)")
    return {"jahr": j, "nfv": nfv, "nfv_x_ebitda": nfv / ebitda if nfv is not None and ebitda else None,
            "kapitaldienst": kd, "kd_deckung": ebitda / kd if ebitda is not None and kd else None,
            "finanzierung": fz, "fehlt": fehlt}
