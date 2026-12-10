"""Finanzdaten der Akte: Jahresabschluesse, BWA-Monatswerte, Finanzierung (docs/handwerk/02_datenmodell.md,
Finanzen; 05_berechnungsmodell.md).

Ablage in a["finanzen"]:
    jahre  {"2024": {feld: Wert-Objekt}}     Abschluss- und Betriebsdaten je Geschaeftsjahr
    bwa    {"2024-01": {"werte": {feld: float}, "herkunft", "beleg", "am", "von"}}
Darlehen, Leasing, Kontokorrent und Gesellschafterdarlehen sind Antworten auf FIN-05 ... FIN-08 (Listen mit
festen Spalten, siehe kataloge.spalten_fuer_liste) - eine Quelle, kein Doppel.

Der Jahresabschluss-Import nutzt den vorhandenen Importer `bilanz_import` unveraendert (lokal, ohne Netzwerk).
Fehlende Werte bleiben fehlend - es wird nie mit 0 gerechnet.
"""
import datetime
import io
import re
import unicodedata

from handwerk import audit
from handwerk import werte as W

# Feld -> (Bezeichnung, Gruppe). Reihenfolge = Anzeige.
FELDER = {
    # GuV
    "umsatz": ("Umsatzerlöse", "GuV"),
    "bestandsveraenderung": ("Bestandsveränderung (fertige/unfertige Leistungen)", "GuV"),
    "aktivierte_eigenleistungen": ("Aktivierte Eigenleistungen", "GuV"),
    "materialaufwand": ("Materialaufwand (Roh-, Hilfs-, Betriebsstoffe, Waren)", "GuV"),
    "fremdleistungen": ("Fremdleistungen / bezogene Leistungen", "GuV"),
    "personalaufwand": ("Personalaufwand", "GuV"),
    "kfz_aufwand": ("Fahrzeugkosten", "GuV"),
    "abschreibungen": ("Abschreibungen", "GuV"),
    "ebitda": ("EBITDA", "GuV"),
    "ebit": ("EBIT (Betriebsergebnis)", "GuV"),
    "zinsaufwand": ("Zinsaufwand", "GuV"),
    "steuern": ("Steuern vom Einkommen und Ertrag", "GuV"),
    "jahresueberschuss": ("Jahresüberschuss / -fehlbetrag", "GuV"),
    # Bilanz
    "bilanzsumme": ("Bilanzsumme", "Bilanz"),
    "anlagevermoegen": ("Anlagevermögen", "Bilanz"),
    "umlaufvermoegen": ("Umlaufvermögen", "Bilanz"),
    "vorraete": ("Vorräte (inkl. unfertige Leistungen)", "Bilanz"),
    "forderungen_lul": ("Forderungen aus Lieferungen und Leistungen", "Bilanz"),
    "forderungen": ("Forderungen und sonstige Vermögensgegenstände (gesamt)", "Bilanz"),
    "liquide_mittel": ("Liquide Mittel", "Bilanz"),
    "eigenkapital": ("Eigenkapital", "Bilanz"),
    "rueckstellungen": ("Rückstellungen", "Bilanz"),
    "verbindlichkeiten": ("Verbindlichkeiten (gesamt)", "Bilanz"),
    "bankverbindlichkeiten": ("Verbindlichkeiten ggü. Kreditinstituten", "Bilanz"),
    "verbindlichkeiten_lul": ("Verbindlichkeiten aus Lieferungen und Leistungen", "Bilanz"),
    "erhaltene_anzahlungen": ("Erhaltene Anzahlungen", "Bilanz"),
    "verbindlichkeiten_kurzfristig": ("Verbindlichkeiten bis 1 Jahr", "Bilanz"),
    "verbindlichkeiten_langfristig": ("Verbindlichkeiten über 1 Jahr", "Bilanz"),
    # Cashflow
    "operativer_cashflow": ("Operativer Cashflow", "Cashflow"),
    "investitionen": ("Investitionen (Zugänge Anlagevermögen)", "Cashflow"),
    # Betriebsdaten je Jahr (Zeiterfassung, Vertrieb, Personal)
    "koepfe": ("Mitarbeiter (Köpfe) im Jahresdurchschnitt", "Betrieb"),
    "produktive_fte": ("Produktive Mitarbeiter (FTE)", "Betrieb"),
    "anwesenheitsstunden_produktiv": ("Anwesenheitsstunden produktiv", "Betrieb"),
    "verrechenbare_stunden": ("Verrechenbare Stunden", "Betrieb"),
    "abgerechnete_stunden": ("Abgerechnete Stunden", "Betrieb"),
    "lohnerloese": ("Lohnerlöse (Erlöse aus Arbeitsstunden)", "Betrieb"),
    "lohneinzelkosten": ("Lohneinzelkosten produktiv", "Betrieb"),
    "nachtraege_genehmigt": ("Genehmigte Nachträge (Wert)", "Betrieb"),
    "hauptauftragswert": ("Hauptauftragswert der Projekte mit Nachträgen", "Betrieb"),
    "reklamationskosten": ("Reklamationskosten", "Betrieb"),
    "angebote_anzahl": ("Angebote (Anzahl)", "Betrieb"),
    "auftraege_anzahl": ("Aufträge (Anzahl)", "Betrieb"),
    "angebote_wert": ("Angebotswert", "Betrieb"),
    "auftraege_wert": ("Auftragswert", "Betrieb"),
    "auftragsbestand_gewichtet": ("Auftragsbestand gewichtet (Jahresende)", "Betrieb"),
    "wiederkehrender_umsatz": ("Umsatz aus Wartungs-, Service-, Rahmen-, Objektverträgen", "Betrieb"),
    "wartungsvertraege_bestand": ("Wartungsverträge Bestand am Jahresanfang", "Betrieb"),
    "wartungsvertraege_kuendigungen": ("Wartungsverträge gekündigt", "Betrieb"),
    "fahrzeuge_anzahl": ("Fahrzeuge (Anzahl)", "Betrieb"),
    "azubis": ("Auszubildende", "Betrieb"),
    "abgaenge": ("Personalabgänge", "Betrieb"),
    "belegschaft_durchschnitt": ("Ø Belegschaft", "Betrieb"),
}
GRUPPEN = ("GuV", "Bilanz", "Cashflow", "Betrieb")
# bilanz_import-Schluessel -> Feld hier (gleichnamig, ausser den Sammelposten)
_IMPORT_FELD = {k: k for k in FELDER}

# Zusaetzliche Zeilen, die bilanz_import nicht kennt (enthaelt-Suche auf normalisiertem Text, laengste zuerst)
SYNONYME = {
    "forderungen_lul": ["forderungen aus lieferungen und leistungen", "forderungen lul", "forderungen a.l.u.l",
                        "forderungen aus lieferung und leistung"],
    "verbindlichkeiten_lul": ["verbindlichkeiten aus lieferungen und leistungen", "verbindlichkeiten lul",
                              "verbindlichkeiten aus lieferung und leistung"],
    "erhaltene_anzahlungen": ["erhaltene anzahlungen auf bestellungen", "erhaltene anzahlungen"],
    "materialaufwand": ["aufwendungen fuer roh-, hilfs- und betriebsstoffe und fuer bezogene waren",
                        "aufwendungen fuer roh-, hilfs- und betriebsstoffe", "materialaufwand", "wareneinsatz",
                        "materialeinsatz", "materialkosten"],
    "fremdleistungen": ["aufwendungen fuer bezogene leistungen", "bezogene leistungen", "fremdleistungen",
                        "subunternehmerleistungen", "nachunternehmerleistungen"],
    "bestandsveraenderung": ["erhoehung oder verminderung des bestands an fertigen und unfertigen erzeugnissen",
                             "bestandsveraenderung", "bestandsveraenderungen", "veraenderung unfertige leistungen"],
    "aktivierte_eigenleistungen": ["andere aktivierte eigenleistungen", "aktivierte eigenleistungen"],
    "kfz_aufwand": ["fahrzeugkosten", "kfz-kosten", "kfz kosten", "kraftfahrzeugkosten"],
    "operativer_cashflow": ["cashflow aus laufender geschaeftstaetigkeit", "operativer cashflow", "operativer cash-flow"],
    "investitionen": ["auszahlungen fuer investitionen in das sachanlagevermoegen", "investitionen",
                      "zugaenge anlagevermoegen"],
}

BWA_FELDER = {
    "umsatz": "Umsatz",
    "materialaufwand": "Material/Wareneinsatz",
    "fremdleistungen": "Fremdleistungen",
    "personalaufwand": "Personalkosten",
    "sonstige_kosten": "Sonstige Kosten",
    "ergebnis": "Vorläufiges Ergebnis",
    "kontostand": "Liquidität Monatsende (Bank + Kasse − KK)",
    "ust_umsatz": "Umsatz laut USt-Voranmeldung",
}
BWA_SYNONYME = {
    "ust_umsatz": ["umsatz laut ust", "ust-va", "umsatzsteuer-voranmeldung", "umsatz ust-va", "ust umsatz"],
    "umsatz": ["umsatzerloese", "umsatz", "erloese", "gesamtleistung", "betriebsleistung"],
    "materialaufwand": ["material", "wareneinsatz", "materialeinsatz", "rohstoffe"],
    "fremdleistungen": ["fremdleistungen", "bezogene leistungen", "subunternehmer"],
    "personalaufwand": ["personalkosten", "personalaufwand", "loehne und gehaelter", "loehne"],
    "sonstige_kosten": ["sonstige kosten", "gesamtkosten sonstige", "sachkosten", "sonstige aufwendungen"],
    "ergebnis": ["vorlaeufiges ergebnis", "betriebsergebnis", "ergebnis", "jahresergebnis"],
    "kontostand": ["kontostand", "liquiditaet", "bankbestand", "liquide mittel", "guthaben"],
}
MONATE = {"jan": 1, "feb": 2, "mar": 3, "maer": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7,
          "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}


class FinanzFehler(ValueError):
    pass


def finanzen(a):
    f = a.setdefault("finanzen", {})
    f.setdefault("jahre", {})
    f.setdefault("bwa", {})
    return f


def norm(text):
    """Vergleichstext: klein, Umlaute ausgeschrieben, Mehrfach-Leerzeichen weg."""
    t = str(text or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"^[\s\d.)(ivx]+[.)]\s*", "", t)                 # Gliederungsnummern "1.", "II.", "a)"
    return re.sub(r"\s+", " ", t).strip(" :")


def _suche(text, tabelle):
    n = norm(text)
    if not n:
        return None
    treffer = [(len(s), k) for k, liste in tabelle.items() for s in liste if s in n]
    return max(treffer)[1] if treffer else None


# ---------------------------------------------------------------- Jahreswerte

def jahre(a):
    return sorted(int(j) for j, v in finanzen(a)["jahre"].items() if v)


def jahr_wo(a, jahr, feld):
    return finanzen(a)["jahre"].get(str(jahr), {}).get(feld)


def roh(a, jahr, feld):
    """Erfasster Zahlenwert oder None."""
    return W.zahl(jahr_wo(a, jahr, feld))


def jahr_wert_setzen(a, jahr, feld, wo, *, nutzer, rolle=""):
    """Setzt einen Jahreswert (Wert-Objekt). True, wenn geaendert. None entfernt den Wert."""
    if feld not in FELDER:
        raise FinanzFehler(f"Unbekanntes Feld {feld}.")
    j = int(jahr)
    if not 1990 <= j <= 2100:
        raise FinanzFehler(f"Unplausibles Geschäftsjahr {jahr}.")
    tab = finanzen(a)["jahre"].setdefault(str(j), {})
    alt = tab.get(feld)
    kern = (lambda x: None if not x else {k: x.get(k) for k in ("wert", "status", "herkunft", "beleg", "begruendung")})
    if kern(alt) == kern(wo):
        return False
    if wo is None:
        tab.pop(feld, None)
    else:
        if wo.get("status") == "erfasst" and W.parse_zahl(wo.get("wert")) is None:
            raise FinanzFehler(f"{FELDER[feld][0]}: keine gültige Zahl.")
        tab[feld] = dict(wo, erfasst_von=nutzer)
    if not tab:
        finanzen(a)["jahre"].pop(str(j), None)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"finanzen/{j}/{feld}",
                    aktion="geändert" if wo else "gelöscht", alt=kern(alt), neu=kern(wo))
    _stufe4_beruehrt(a, nutzer, rolle)
    _fin01_aktualisieren(a, nutzer, rolle)
    return True


def _stufe4_beruehrt(a, nutzer, rolle):
    from handwerk import prozess as P
    P._beruehrt(a, 4, nutzer, rolle, "Finanzdaten")


def _fin01_aktualisieren(a, nutzer, rolle):
    """FIN-01 'Jahresabschluesse importiert (Jahre)' wird aus den erfassten Jahren berechnet."""
    from handwerk import prozess as P
    mit_abschluss = [j for j in jahre(a) if roh(a, j, "umsatz") is not None]
    if not mit_abschluss:
        return
    zeilen = [{"Eintrag": str(j)} for j in mit_abschluss]
    alt = a["antworten"].get("FIN-01")
    if alt and alt.get("status") == "erfasst" and alt.get("wert") == zeilen:
        return
    P.antwort_setzen(a, "FIN-01", W.wert(zeilen, herkunft="berechnet", sicherheit="hoch",
                                         beleg="aus den erfassten Jahresabschlüssen", von=nutzer),
                     nutzer=nutzer, rolle=rolle)


# ---------------------------------------------------------------- Jahresabschluss-Import (bilanz_import)

def zuordnen(text, vorschlag=None):
    """Feld fuer eine Zeile des Abschlusses. Spezifische Handwerks-Posten gehen vor; `vorschlag` ist die
    Zuordnung von bilanz_import (z. B. 'forderungen')."""
    eigen = _suche(text, SYNONYME)
    if eigen:
        return eigen
    return _IMPORT_FELD.get(vorschlag) if vorschlag else None


def import_erkennen(dateiname, inhalt, gj=None):
    """Liest Excel/CSV/Text-PDF/DATEV-SuSa ueber bilanz_import.erkennen. Ergebnis fuer die Vorschau:
    {"perioden": [jahr|None], "zeilen": [{"roh", "feld", "werte": [...]}], "hinweise": [...], "datei"}."""
    import bilanz_import as BI
    erg = BI.erkennen(dateiname, inhalt, gj=gj)
    zeilen = []
    for z in erg.get("zeilen", []):
        werte = [None if v is None else float(v) for v in z.get("werte", [])]
        if not any(v is not None for v in werte):
            continue
        zeilen.append({"roh": str(z.get("roh", "")), "feld": zuordnen(z.get("roh", ""), z.get("key")), "werte": werte})
    return {"datei": dateiname, "format": erg.get("format", ""), "perioden": list(erg.get("perioden", [])),
            "zeilen": zeilen, "hinweise": list(erg.get("hinweise", [])), "faktor": erg.get("faktor", 1)}


def import_uebernehmen(a, vorschau, *, jahre_zuordnung, nutzer, rolle="", beleg=""):
    """Uebernimmt die bestaetigte Vorschau. `jahre_zuordnung` = Geschaeftsjahr je Periodenspalte (None =
    Spalte ignorieren). Doppelt zugeordnete Felder: die erste Zeile gilt, die weiteren werden gemeldet.
    Rueckgabe (anzahl_geaendert, hinweise)."""
    if len(jahre_zuordnung) != len(vorschau["perioden"]):
        raise FinanzFehler("Jahreszuordnung passt nicht zu den Spalten.")
    beleg = beleg or vorschau.get("datei", "")
    n, hinweise, gesehen = 0, [], set()
    for z in vorschau["zeilen"]:
        feld = z.get("feld")
        if not feld:
            continue
        if feld not in FELDER:
            raise FinanzFehler(f"Unbekanntes Feld {feld}.")
        for i, jahr in enumerate(jahre_zuordnung):
            if jahr is None or i >= len(z["werte"]) or z["werte"][i] is None:
                continue
            if (jahr, feld) in gesehen:
                hinweise.append(f"{FELDER[feld][0]} {jahr}: mehrfach zugeordnet – erste Zeile gilt („{z['roh']}“ ignoriert).")
                continue
            gesehen.add((jahr, feld))
            wo = W.wert(float(z["werte"][i]), herkunft="dokument", beleg=beleg, sicherheit="hoch", von=nutzer)
            n += jahr_wert_setzen(a, jahr, feld, wo, nutzer=nutzer, rolle=rolle)
    return n, hinweise


# ---------------------------------------------------------------- abgeleitete Jahreswerte

def wert(a, jahr, feld):
    """(Zahl|None, Herkunftshinweis). Ergaenzt EBITDA/EBIT aus dem jeweils anderen plus Abschreibungen und
    Gesamtleistung. Nie 0 als Ersatz."""
    x = roh(a, jahr, feld)
    if x is not None:
        return x, ""
    if feld == "ebitda":
        e, ab = roh(a, jahr, "ebit"), roh(a, jahr, "abschreibungen")
        if e is not None and ab is not None:
            return e + ab, "berechnet: EBIT + Abschreibungen"
    if feld == "ebit":
        e, ab = roh(a, jahr, "ebitda"), roh(a, jahr, "abschreibungen")
        if e is not None and ab is not None:
            return e - ab, "berechnet: EBITDA − Abschreibungen"
    if feld == "gesamtleistung":
        u, b, ae = roh(a, jahr, "umsatz"), roh(a, jahr, "bestandsveraenderung"), roh(a, jahr, "aktivierte_eigenleistungen")
        if u is not None and b is not None and ae is not None:
            return u + b + ae, "berechnet: Umsatz + Bestandsveränderung + aktivierte Eigenleistungen"
    return None, ""


# ---------------------------------------------------------------- BWA

def monat_parse(x):
    """'2024-01', '01/2024', '01.2024', 'Jan 2024', 'Januar 24', datetime -> '2024-01' (sonst None)."""
    if x is None:
        return None
    if isinstance(x, (datetime.date, datetime.datetime)):
        return f"{x.year:04d}-{x.month:02d}"
    if hasattr(x, "year") and hasattr(x, "month"):                   # pandas.Timestamp
        return f"{int(x.year):04d}-{int(x.month):02d}"
    if isinstance(x, (int, float)):
        return None
    s = re.sub(r"\s+", " ", str(x).strip().lower().replace("ä", "ae").replace("'", ""))
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})(?:[-/.]\d{1,2})?(?: \d{1,2}:\d{2}(?::\d{2})?)?", s)
    if m:
        j, mo = int(m.group(1)), int(m.group(2))
    else:
        m = (re.fullmatch(r"(?:\d{1,2}[./])?(\d{1,2})[./-](\d{4})", s)
             or re.fullmatch(r"(\d{2})/(\d{2})", s))
        if m:
            mo, j = int(m.group(1)), int(m.group(2))
        else:
            m = re.fullmatch(r"([a-z]+)\.? ?(\d{2}|\d{4})", s)
            if not m or m.group(1)[:3] not in MONATE and m.group(1)[:4] not in MONATE:
                return None
            mo = MONATE.get(m.group(1)[:4]) or MONATE[m.group(1)[:3]]
            j = int(m.group(2))
    if j < 100:
        j += 2000
    if not (1 <= mo <= 12 and 1990 <= j <= 2100):
        return None
    return f"{j:04d}-{mo:02d}"


def bwa_feld(text):
    return _suche(text, BWA_SYNONYME)


def bwa_import_erkennen(dateiname, inhalt):
    """Excel/CSV mit Monaten als Spalten (Positionen in der ersten Spalte) oder als Zeilen (Monat in der
    ersten Spalte). Ergebnis {"monate": {"2024-01": {feld: wert}}, "hinweise": [...], "nicht_zugeordnet": [...]}."""
    import pandas as pd
    name = (dateiname or "").lower()
    try:
        if name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(inhalt), header=None)
        elif name.endswith((".csv", ".txt")):
            text = inhalt.decode("utf-8-sig", errors="replace")
            sep = ";" if text.count(";") >= text.count(",") else ","
            df = pd.read_csv(io.StringIO(text), sep=sep, header=None, dtype=str)
        else:
            raise FinanzFehler("BWA bitte als Excel (.xlsx) oder CSV.")
    except FinanzFehler:
        raise
    except Exception as e:                                    # Datei kaputt oder kein Tabellenformat
        raise FinanzFehler(f"Datei nicht lesbar: {type(e).__name__}") from e
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    if df.empty:
        raise FinanzFehler("Die Datei enthält keine Tabelle.")
    monate, hinweise, offen = {}, [], []

    def eintragen(m, feld, v, roh_text):
        x = W.parse_zahl(v)
        if x is None:
            return
        if feld in monate.setdefault(m, {}):
            hinweise.append(f"{m} {BWA_FELDER[feld]}: mehrfach – erste Zeile gilt („{roh_text}“ ignoriert).")
            return
        monate[m][feld] = x

    # a) Monate als Spalten: Kopfzeile mit >= 2 Monatsangaben suchen
    for r in range(min(len(df), 15)):
        spalten = {c: monat_parse(df.iat[r, c]) for c in range(df.shape[1])}
        spalten = {c: m for c, m in spalten.items() if m}
        if len(spalten) >= 2:
            for rr in range(r + 1, len(df)):
                txt = df.iat[rr, 0]
                feld = bwa_feld(txt)
                if not feld:
                    if isinstance(txt, str) and txt.strip():
                        offen.append(txt.strip())
                    continue
                for c, m in spalten.items():
                    eintragen(m, feld, df.iat[rr, c], txt)
            break
    else:
        # b) Monate als Zeilen: Kopfzeile mit >= 2 erkannten Positionen
        for r in range(min(len(df), 15)):
            kopf = {c: bwa_feld(df.iat[r, c]) for c in range(df.shape[1])}
            kopf = {c: f for c, f in kopf.items() if f}
            if len(kopf) >= 2:
                for rr in range(r + 1, len(df)):
                    m = monat_parse(df.iat[rr, 0])
                    if not m:
                        continue
                    for c, feld in kopf.items():
                        eintragen(m, feld, df.iat[rr, c], df.iat[r, c])
                offen += [str(df.iat[r, c]) for c in range(1, df.shape[1]) if c not in kopf and str(df.iat[r, c]) != "nan"]
                break
    if not monate:
        raise FinanzFehler("Keine Monatswerte erkannt. Erwartet: Monate als Spalten (z. B. „01/2024“) oder als "
                           "erste Spalte, Positionen wie Umsatz, Material, Personalkosten, Kontostand.")
    return {"monate": dict(sorted(monate.items())), "hinweise": hinweise, "nicht_zugeordnet": sorted(set(offen))[:30]}


def bwa_setzen(a, monat, werte, *, herkunft="dokument", beleg="", nutzer, rolle=""):
    """Setzt die Werte eines Monats (ersetzt den Monat vollstaendig). Leeres dict entfernt den Monat."""
    m = monat_parse(monat)
    if not m:
        raise FinanzFehler(f"Ungültiger Monat {monat}.")
    if herkunft not in W.HERKUNFT:
        raise FinanzFehler(f"Unbekannte Herkunft {herkunft}.")
    sauber = {}
    for k, v in (werte or {}).items():
        if k not in BWA_FELDER:
            raise FinanzFehler(f"Unbekannte BWA-Position {k}.")
        x = W.parse_zahl(v)
        if x is not None:
            sauber[k] = x
    bwa = finanzen(a)["bwa"]
    alt = bwa.get(m)
    alt_kern = None if not alt else {"werte": alt["werte"], "herkunft": alt["herkunft"], "beleg": alt["beleg"]}
    neu_kern = None if not sauber else {"werte": sauber, "herkunft": herkunft, "beleg": beleg}
    if alt_kern == neu_kern:
        return False
    if sauber:
        bwa[m] = dict(neu_kern, am=W.jetzt(), von=nutzer)
    else:
        bwa.pop(m, None)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"finanzen/bwa/{m}",
                    aktion="geändert" if sauber else "gelöscht", alt=alt_kern, neu=neu_kern)
    _stufe4_beruehrt(a, nutzer, rolle)
    _fin02_aktualisieren(a, nutzer, rolle)
    return True


def _fin02_aktualisieren(a, nutzer, rolle):
    """FIN-02 'Monatliche BWA der letzten 36 Monate importiert' = ja, sobald 36 lueckenlose Monate vorliegen.
    Weniger Monate setzen nichts (die Antwort bleibt beim Pruefer)."""
    from handwerk import prozess as P
    if bwa_lueckenlos(a) < 36:
        return
    alt = a["antworten"].get("FIN-02")
    if alt and alt.get("status") == "erfasst" and alt.get("wert") is True:
        return
    P.antwort_setzen(a, "FIN-02", W.wert(True, herkunft="berechnet", sicherheit="hoch",
                                         beleg="36 lückenlose BWA-Monate erfasst", von=nutzer),
                     nutzer=nutzer, rolle=rolle)


def bwa_monate(a):
    return sorted(finanzen(a)["bwa"])


def _monat_plus(m, n):
    j, mo = int(m[:4]), int(m[5:7]) - 1 + n
    return f"{j + mo // 12:04d}-{mo % 12 + 1:02d}"


def bwa_lueckenlos(a):
    """Anzahl lueckenloser Monate bis zum letzten erfassten Monat."""
    ms = bwa_monate(a)
    if not ms:
        return 0
    n, m = 0, ms[-1]
    vorhanden = set(ms)
    while m in vorhanden:
        n += 1
        m = _monat_plus(m, -1)
    return n


def bwa_wert(a, monat, feld):
    e = finanzen(a)["bwa"].get(monat)
    return None if not e else e["werte"].get(feld)


def bwa_jahressumme(a, jahr, feld):
    """(Summe, Anzahl Monate mit Wert). Summe nur, wenn alle 12 Monate den Wert haben, sonst None."""
    werte = [bwa_wert(a, f"{jahr:04d}-{m:02d}", feld) for m in range(1, 13)]
    da = [x for x in werte if x is not None]
    return (sum(da) if len(da) == 12 else None), len(da)


def bwa_auswertung(a, monate=12):
    """Saisonverlauf und Liquiditaet der letzten `monate` erfassten Monate."""
    ms = bwa_monate(a)[-monate:]
    umsatz = {m: bwa_wert(a, m, "umsatz") for m in ms}
    konto = {m: bwa_wert(a, m, "kontostand") for m in ms if bwa_wert(a, m, "kontostand") is not None}
    erg = {"monate": ms, "lueckenlos": bwa_lueckenlos(a), "umsatz": umsatz, "kontostand": konto,
           "tief": None, "negativ": [], "saison": {}, "liquiditaets_abschlag": None}
    if konto:
        tief = min(konto, key=konto.get)
        erg["tief"] = (tief, konto[tief])
        erg["negativ"] = [m for m, v in konto.items() if v < 0]
        if len(konto) >= 12:
            # Definition: wie weit faellt die Liquiditaet unter ihren Durchschnitt (saisonaler Mehrbedarf)
            erg["liquiditaets_abschlag"] = sum(konto.values()) / len(konto) - konto[tief]
    # Saisonprofil: Anteil je Kalendermonat am Durchschnitt aller Monate (alle erfassten Monate)
    alle = {m: bwa_wert(a, m, "umsatz") for m in bwa_monate(a) if bwa_wert(a, m, "umsatz") is not None}
    if len(alle) >= 12:
        mittel = sum(alle.values()) / len(alle)
        for k in range(1, 13):
            xs = [v for m, v in alle.items() if int(m[5:7]) == k]
            if xs and mittel:
                erg["saison"][k] = sum(xs) / len(xs) / mittel
    return erg


# ---------------------------------------------------------------- Finanzierung (FIN-05 ... FIN-08)

def _liste(a, fid):
    wo = a["antworten"].get(fid)
    if not wo or wo.get("status") != "erfasst" or not isinstance(wo.get("wert"), list):
        return None
    return wo["wert"]


def _spalte(zeile, *namen):
    """Wert der ersten Spalte, deren Name mit einem der Praefixe beginnt (tolerant gegen Einheiten)."""
    for k, v in zeile.items():
        nk = norm(k)
        if any(norm(n) and nk.startswith(norm(n)) for n in namen):
            return v
    return None


def datum_parse(x):
    """'2027-06', '06/2027', '30.06.2027', '2027' -> date (Monatsende bzw. Jahresende) oder None."""
    s = str(x or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}", s):
        return datetime.date(int(s), 12, 31)
    mo = monat_parse(s)
    if mo:
        j, mm = int(mo[:4]), int(mo[5:7])
        nxt = datetime.date(j + (mm == 12), mm % 12 + 1, 1)
        return nxt - datetime.timedelta(days=1)
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def finanzierung(a, stichtag=None):
    """Kennzahlen der Finanzierung aus FIN-05 ... FIN-08. Fehlende Zellen werden gemeldet, nie als 0 gezaehlt
    (die Summe ist dann 'unvollstaendig')."""
    stichtag = stichtag or datetime.date.today()
    erg = {"darlehen": None, "leasing": None, "kontokorrent": None, "gesellschafterdarlehen": None, "hinweise": []}
    d = _liste(a, "FIN-05")
    if d is not None:
        rest = zins = tilg = 0.0
        unvollst, coc, fael = [], 0, {12: 0.0, 24: 0.0, 36: 0.0}
        for i, z in enumerate(d, 1):
            r = W.parse_zahl(_spalte(z, "Restschuld", "Rest"))
            zs = W.parse_zahl(_spalte(z, "Zins"))
            t = W.parse_zahl(_spalte(z, "Tilgung"))
            bis = datum_parse(_spalte(z, "Laufzeit"))
            if r is None or zs is None or t is None:
                unvollst.append(i)
            rest += r or 0
            zins += (r or 0) * (zs or 0) / 100
            tilg += t or 0
            if str(_spalte(z, "Change") or "").strip().lower() in ("ja", "j", "yes", "x"):
                coc += 1
            if bis and r is not None:
                monate = (bis.year - stichtag.year) * 12 + bis.month - stichtag.month
                for h in fael:
                    if monate <= h:
                        fael[h] += r
        erg["darlehen"] = {"anzahl": len(d), "restschuld": rest, "zins_pa": zins, "tilgung_pa": tilg,
                           "kapitaldienst_pa": zins + tilg, "faellig_bis": fael, "change_of_control": coc,
                           "unvollstaendig": unvollst}
        if unvollst:
            erg["hinweise"].append(f"Darlehen Zeile(n) {', '.join(map(str, unvollst))}: Restschuld, Zins oder "
                                   "Tilgung fehlt – Summen sind unvollständig.")
    le = _liste(a, "FIN-06")
    if le is not None:
        rate = restwert = 0.0
        unvollst = []
        for i, z in enumerate(le, 1):
            r = W.parse_zahl(_spalte(z, "Rate"))
            if r is None:
                unvollst.append(i)
            rate += r or 0
            restwert += W.parse_zahl(_spalte(z, "Restwert")) or 0
        erg["leasing"] = {"anzahl": len(le), "rate_monat": rate, "rate_pa": rate * 12, "restwerte": restwert,
                          "unvollstaendig": unvollst}
        if unvollst:
            erg["hinweise"].append(f"Leasing Zeile(n) {', '.join(map(str, unvollst))}: Monatsrate fehlt.")
    kk = _liste(a, "FIN-07")
    if kk is not None:
        linie = sum(W.parse_zahl(_spalte(z, "Linie", "Höhe")) or 0 for z in kk)
        maxi = [W.parse_zahl(_spalte(z, "Max")) for z in kk]
        mittel = [W.parse_zahl(_spalte(z, "Durchschn", "Ausnutzung")) for z in kk]
        erg["kontokorrent"] = {"anzahl": len(kk), "linie": linie,
                               "ausnutzung_max": sum(x for x in maxi if x is not None) if all(x is not None for x in maxi) else None,
                               "ausnutzung_mittel": sum(x for x in mittel if x is not None) if all(x is not None for x in mittel) else None}
    gd = _liste(a, "FIN-08")
    if gd is not None:
        mit = ohne = 0.0
        for z in gd:
            h = W.parse_zahl(_spalte(z, "Höhe", "Betrag")) or 0
            rr = str(_spalte(z, "Rangrücktritt") or "").strip().lower() in ("ja", "j", "yes", "x")
            mit, ohne = (mit + h, ohne) if rr else (mit, ohne + h)
        erg["gesellschafterdarlehen"] = {"anzahl": len(gd), "mit_rangruecktritt": mit, "ohne_rangruecktritt": ohne}
    return erg
