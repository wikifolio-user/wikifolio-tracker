"""Anlagenverzeichnis, Investitionsstau und Ersatzbedarf (docs/handwerk/02_datenmodell.md "anlage", FA-26).

Ersatzbedarf fuer 12, 24, 36 und 60 Monate (kumuliert) aus Restnutzung bzw. gesetztem Ersatzjahr und
Wiederbeschaffungswert, getrennt von Wachstumsinvestitionen (notwendig = nein). Anlagen ohne Restnutzung oder
Wiederbeschaffungswert werden als unvollstaendig gemeldet und nicht mitgezaehlt - nie mit 0 geschaetzt.
"""
import datetime
import io

from handwerk import audit
from handwerk import finanzen as F
from handwerk import werte as W

KATEGORIEN = ("Fahrzeug", "Anhänger", "Maschine", "Spezialwerkzeug", "Messgerät", "Gerüst", "Hebebühne", "Werkstatt",
              "Lager", "IT", "Sicherheit", "Sonstiges")
EIGENTUM = ("eigen", "leasing", "miete", "inhaber_privat", "unbekannt")
HORIZONTE = (12, 24, 36, 60)
FELDER = ("kategorie", "bezeichnung", "baujahr", "wiederbeschaffungswert", "buchwert", "zustand", "restnutzung_jahre",
          "ersatz_jahr", "reparaturbedarf", "eigentum", "notwendig", "herkunft", "beleg")
IMPORT_SYNONYME = {
    "bezeichnung": ["bezeichnung", "anlage", "gegenstand", "inventar", "beschreibung", "wirtschaftsgut"],
    "kategorie": ["kategorie", "anlagenklasse", "gruppe"],
    "baujahr": ["baujahr", "anschaffungsjahr", "zugangsjahr", "jahr"],
    "buchwert": ["restbuchwert", "buchwert"],
    "wiederbeschaffungswert": ["wiederbeschaffungswert", "wiederbeschaffung", "neupreis"],
    "restnutzung_jahre": ["restnutzung", "restnutzungsdauer"],
    "zustand": ["zustand"],
}


class AnlagenFehler(ValueError):
    pass


def liste(a):
    return a.setdefault("anlagen", [])


def _zahl_oder_none(x, ganz=False):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "nan", "None"):
        return None
    z = W.parse_zahl(x)
    if z is None:
        raise AnlagenFehler(f"„{x}“ ist keine Zahl.")
    return int(z) if ganz else z


def normalisieren(z):
    """Prueft und vereinheitlicht eine Zeile. Wirft AnlagenFehler."""
    if not str(z.get("bezeichnung") or "").strip():
        raise AnlagenFehler("Bezeichnung fehlt.")
    neu = {
        "id": z.get("id") or "",
        "kategorie": z.get("kategorie") if z.get("kategorie") in KATEGORIEN else "Sonstiges",
        "bezeichnung": str(z["bezeichnung"]).strip(),
        "baujahr": _zahl_oder_none(z.get("baujahr"), True),
        "wiederbeschaffungswert": _zahl_oder_none(z.get("wiederbeschaffungswert")),
        "buchwert": _zahl_oder_none(z.get("buchwert")),
        "zustand": _zahl_oder_none(z.get("zustand"), True),
        "restnutzung_jahre": _zahl_oder_none(z.get("restnutzung_jahre")),
        "ersatz_jahr": _zahl_oder_none(z.get("ersatz_jahr"), True),
        "reparaturbedarf": _zahl_oder_none(z.get("reparaturbedarf")),
        "eigentum": z.get("eigentum") if z.get("eigentum") in EIGENTUM else "unbekannt",
        "notwendig": z.get("notwendig") is not False and str(z.get("notwendig")).lower() not in ("nein", "false", "0"),
        "herkunft": z.get("herkunft") if z.get("herkunft") in W.HERKUNFT else "beobachtung_pruefer",
        "beleg": str(z.get("beleg") or "").strip(),
    }
    if neu["zustand"] is not None and not 0 <= neu["zustand"] <= 5:
        raise AnlagenFehler(f"{neu['bezeichnung']}: Zustand 0–5.")
    if neu["baujahr"] is not None and not 1900 <= neu["baujahr"] <= 2100:
        raise AnlagenFehler(f"{neu['bezeichnung']}: Baujahr unplausibel.")
    if neu["ersatz_jahr"] is not None and not 1990 <= neu["ersatz_jahr"] <= 2100:
        raise AnlagenFehler(f"{neu['bezeichnung']}: Ersatzjahr unplausibel.")
    for k in ("wiederbeschaffungswert", "buchwert", "reparaturbedarf", "restnutzung_jahre"):
        if neu[k] is not None and neu[k] < 0:
            raise AnlagenFehler(f"{neu['bezeichnung']}: {k} darf nicht negativ sein.")
    return neu


def setzen(a, zeilen, *, nutzer, rolle=""):
    """Ersetzt das Anlagenverzeichnis durch `zeilen` (Editor-Inhalt). Neue Zeilen bekommen eine ID, jede
    Aenderung landet im Audit. Rueckgabe: Anzahl geaenderter Anlagen."""
    neu = [normalisieren(z) for z in zeilen]
    alt = {x["id"]: x for x in liste(a)}
    nr = max([int(i[2:]) for i in alt if str(i).startswith("A-")] + [0])
    n = 0
    for x in neu:
        if not x["id"] or x["id"] not in alt:
            nr += 1
            x["id"] = f"A-{nr:03d}"
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"anlage/{x['id']}", aktion="angelegt",
                            neu={k: x[k] for k in FELDER})
            n += 1
        elif {k: alt[x["id"]].get(k) for k in FELDER} != {k: x[k] for k in FELDER}:
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"anlage/{x['id']}", aktion="geändert",
                            alt={k: alt[x["id"]].get(k) for k in FELDER}, neu={k: x[k] for k in FELDER})
            n += 1
    for i in set(alt) - {x["id"] for x in neu}:
        audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"anlage/{i}", aktion="gelöscht",
                        alt={k: alt[i].get(k) for k in FELDER})
        n += 1
    if n:
        a["anlagen"] = neu
        from handwerk import prozess as P
        P._beruehrt(a, 4, nutzer, rolle, "Anlagenverzeichnis")
        _anl02(a, nutzer, rolle)
    return n


def _anl02(a, nutzer, rolle):
    """ANL-02 (Pflicht Stufe 5) wird aus dem Anlagenverzeichnis berechnet."""
    from handwerk import prozess as P
    if not liste(a):
        return
    zeilen = [{"Eintrag": f"{x['id']} {x['bezeichnung']} – Zustand {x['zustand'] if x['zustand'] is not None else '?'}"
                          f", Restnutzung {x['restnutzung_jahre'] if x['restnutzung_jahre'] is not None else '?'} J., "
                          f"{x['eigentum']}"} for x in liste(a)]
    P.antwort_setzen(a, "ANL-02", W.wert(zeilen, herkunft="berechnet", sicherheit="mittel",
                                         beleg="aus dem Anlagenverzeichnis (Bereich Anlagen)", von=nutzer),
                     nutzer=nutzer, rolle=rolle)


def monate_bis_ersatz(x, stichtag):
    """Monate vom Stichtag bis zum Ersatz (<= 0 = ueberfaellig) oder None (unbekannt)."""
    if x.get("ersatz_jahr") is not None:
        return (x["ersatz_jahr"] - stichtag.year) * 12 + (12 - stichtag.month)
    if x.get("restnutzung_jahre") is not None:
        return round(x["restnutzung_jahre"] * 12)
    return None


def investitionsstau(a, stichtag=None):
    """Ersatzbedarf kumuliert je Horizont, ueberfaellige Anlagen, Reparaturbedarf, Wachstum, Unvollstaendige."""
    stichtag = stichtag or datetime.date.today()
    erg = {"horizonte": {h: 0.0 for h in HORIZONTE}, "ueberfaellig": [], "ueberfaellig_summe": 0.0,
           "reparatur": 0.0, "wachstum": 0.0, "unvollstaendig": [], "anzahl": len(liste(a)), "stichtag": stichtag}
    for x in liste(a):
        if not x["notwendig"]:
            if x["wiederbeschaffungswert"] is None:
                erg["unvollstaendig"].append(f"{x['id']} {x['bezeichnung']}: Wiederbeschaffungswert fehlt")
            else:
                erg["wachstum"] += x["wiederbeschaffungswert"]
            continue
        erg["reparatur"] += x["reparaturbedarf"] or 0
        m = monate_bis_ersatz(x, stichtag)
        fehlt = [t for t, v in (("Restnutzung oder Ersatzjahr", m), ("Wiederbeschaffungswert", x["wiederbeschaffungswert"]))
                 if v is None]
        if fehlt:
            erg["unvollstaendig"].append(f"{x['id']} {x['bezeichnung']}: " + " und ".join(fehlt) + " fehlt")
            continue
        if m <= 0:
            erg["ueberfaellig"].append(x["id"])
            erg["ueberfaellig_summe"] += x["wiederbeschaffungswert"]
        for h in HORIZONTE:
            if m <= h:
                erg["horizonte"][h] += x["wiederbeschaffungswert"]
    for h in HORIZONTE:                        # Reparaturen gelten als sofort faellig
        erg["horizonte"][h] += erg["reparatur"]
    return erg


def fahrzeuge_uebernehmen(a, *, nutzer, rolle=""):
    """Legt fuer jedes Fahrzeug aus ANL-03, das noch nicht im Verzeichnis steht, eine Anlage an (ohne Werte, die
    die Liste nicht hat). Rueckgabe: Anzahl neuer Anlagen."""
    wo = a["antworten"].get("ANL-03")
    if not wo or wo.get("status") != "erfasst" or not isinstance(wo.get("wert"), list):
        return 0
    vorhanden = {(x["bezeichnung"], x["baujahr"]) for x in liste(a)}
    neu = []
    for i, z in enumerate(wo["wert"], 1):
        bj = W.parse_zahl(F._spalte(z, "Baujahr"))
        bez = f"{F._spalte(z, 'Typ') or 'Fahrzeug'} #{i}"
        if (bez, int(bj) if bj else None) in vorhanden:
            continue
        eig = str(F._spalte(z, "Eigentum") or "").lower()
        neu.append({"kategorie": "Fahrzeug", "bezeichnung": bez, "baujahr": int(bj) if bj else None,
                    "eigentum": "leasing" if "leas" in eig else ("eigen" if "eigen" in eig else "unbekannt"),
                    "notwendig": True, "herkunft": wo.get("herkunft", "dokument"), "beleg": "aus ANL-03"})
    if not neu:
        return 0
    return setzen(a, [dict(x) for x in liste(a)] + neu, nutzer=nutzer, rolle=rolle)


def import_erkennen(dateiname, inhalt):
    """Anlagenverzeichnis aus Excel/CSV: Kopfzeile mit Spaltennamen (Synonyme). Liefert Zeilen fuer `setzen`."""
    import pandas as pd
    name = (dateiname or "").lower()
    try:
        if name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(inhalt), dtype=str)
        elif name.endswith((".csv", ".txt")):
            text = inhalt.decode("utf-8-sig", errors="replace")
            df = pd.read_csv(io.StringIO(text), sep=";" if text.count(";") >= text.count(",") else ",", dtype=str)
        else:
            raise AnlagenFehler("Bitte Excel (.xlsx) oder CSV.")
    except AnlagenFehler:
        raise
    except Exception as e:                                   # Datei kaputt oder kein Tabellenformat
        raise AnlagenFehler(f"Datei nicht lesbar: {type(e).__name__}") from e
    spalten = {}
    for c in df.columns:
        nc = F.norm(c)
        for feld, syn in IMPORT_SYNONYME.items():
            if feld not in spalten and any(nc.startswith(s) for s in syn):
                spalten[feld] = c
                break
    if "bezeichnung" not in spalten:
        raise AnlagenFehler("Keine Spalte „Bezeichnung“ (oder Anlage, Gegenstand, Inventar) gefunden.")
    zeilen = []
    for _, r in df.iterrows():
        z = {feld: (None if pd.isna(r[c]) else r[c]) for feld, c in spalten.items()}
        if not str(z.get("bezeichnung") or "").strip():
            continue
        if z.get("baujahr") and len(str(z["baujahr"])) > 4:                    # Datum -> Jahr
            m = F.monat_parse(z["baujahr"]) or F.datum_parse(z["baujahr"])
            z["baujahr"] = (int(m[:4]) if isinstance(m, str) else m.year) if m else None
        z.update(herkunft="dokument", beleg=dateiname, notwendig=True)
        zeilen.append(z)
    return zeilen, sorted(spalten)
