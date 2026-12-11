"""Beteiligungs- und Kooperationsmodelle (Etappe 5a, FA-38, docs/handwerk/05_berechnungsmodell.md 5.13).

14 Modelle (wie MOD-01) x 14 Pruefmerkmale (Vorschlag, im Verbundprofil aenderbar). Der Pruefer vergibt je Modell
und Merkmal eine Note 0-5 mit Begruendung. Eignungsempfehlung = gleich gewichteter Durchschnitt der Noten, erst
wenn alle Merkmale benotet sind; harte Regel: ein vom Verkaeufer nicht akzeptiertes Modell (MOD-01 erfasst, Modell
nicht ausgewaehlt) wird nicht empfohlen. Die Empfehlung ersetzt keine Entscheidung: Die Aufnahmeentscheidung
treffen autorisierte Personen. Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import audit
from handwerk import werte as W

MODELLE = ("Vollständige Übernahme", "Mehrheitsbeteiligung", "Minderheitsbeteiligung", "Schrittweise Übernahme",
           "Kapitalerhöhung", "Verkäuferdarlehen", "Earn-out", "Erfolgsabhängige Kaufpreiszahlung", "Rückbeteiligung",
           "Managementbeteiligung", "Gewinnbeteiligung", "Strategische Partnerschaft",
           "Gemeinsame Servicegesellschaft", "Kooperation ohne Kapital")
MERKMALE = ("Kapitalbedarf", "Kontrolle und Stimmrechte", "Risikoübernahme", "Haftung und Altlasten",
            "Inhaberbindung", "Mitarbeiterbindung", "Integrationsfähigkeit", "Synergiefähigkeit", "Finanzierbarkeit",
            "Steuerliche Wirkung", "Umsetzungsaufwand", "Zeit bis zur Kontrolle", "Ausstiegsmöglichkeit",
            "Akzeptanz des Verkäufers")
# Schwellen der Empfehlung auf der Notenskala 0-5: Vorgabe ohne Quelle, gleichmaessig gestuft.
GEEIGNET_AB = 3.5
BEDINGT_AB = 2.5
NOTE_HILFE = "0 = sehr ungünstig für den Verbund … 5 = sehr günstig (bei Kosten/Risiken: 5 = gering)"


class BeteiligungFehler(ValueError):
    pass


def merkmale(profil=None):
    eigene = [str(k).strip() for k in ((profil or {}).get("zielprofil") or {}).get("beteiligung_merkmale") or []
              if str(k).strip()]
    return tuple(eigene) or MERKMALE


def daten(a):
    return a.setdefault("beteiligung", {})


def akzeptiert(a):
    """Liste der vom Verkaeufer akzeptierten Modelle (MOD-01) oder None, wenn nicht erfasst."""
    wo = a["antworten"].get("MOD-01")
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    return list(w) if isinstance(w, list) else None


def _note(x):
    if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "None", "nan"):
        return None
    z = W.parse_zahl(x)
    if z is None or not 0 <= z <= 5 or z != int(z):
        raise BeteiligungFehler(f"„{x}“: Note ganzzahlig 0–5.")
    return int(z)


def bewertung_setzen(a, modell, noten, begruendung, *, nutzer, rolle="", profil=None):
    """noten: {merkmal: 0-5|None}. Begruendung Pflicht, sobald eine Note steht; ohne Noten wird das Modell geleert."""
    if modell not in MODELLE:
        raise BeteiligungFehler(f"Unbekanntes Modell {modell}.")
    erlaubt = set(merkmale(profil))
    neu = {}
    for k, v in noten.items():
        if k not in erlaubt:
            raise BeteiligungFehler(f"Unbekanntes Prüfmerkmal {k}.")
        n = _note(v)
        if n is not None:
            neu[k] = n
    begruendung = str(begruendung or "").strip()
    if neu and not begruendung:
        raise BeteiligungFehler(f"{modell}: Begründung ist Pflicht.")
    d = daten(a)
    alt = d.get(modell)
    if not neu and alt is None:
        return False
    if (alt or {}).get("noten") == neu and (alt or {}).get("begruendung", "") == (begruendung if neu else ""):
        return False
    if neu:
        d[modell] = {"noten": neu, "begruendung": begruendung, "von": nutzer, "am": W.jetzt()}
    else:
        d.pop(modell, None)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"beteiligungsmodell/{modell}",
                    aktion="bewertet" if neu else "geleert", alt=(alt or {}).get("noten"), neu=neu or None,
                    begruendung=begruendung)
    from handwerk import prozess as P
    P._beruehrt(a, 6, nutzer, rolle, "Beteiligungsmodelle")
    return True


def eignung(a, profil=None):
    """Je Modell: akzeptiert, Durchschnitt, Anzahl Noten, Empfehlung, Grund. Plus Rangfolge der empfohlenen."""
    mm = merkmale(profil)
    akz = akzeptiert(a)
    zeilen = []
    for m in MODELLE:
        e = daten(a).get(m) or {}
        noten = {k: v for k, v in (e.get("noten") or {}).items() if k in mm}
        schnitt = sum(noten.values()) / len(noten) if noten else None
        ok = None if akz is None else m in akz
        if ok is False:
            emp, grund = "nicht empfohlen", "vom Verkäufer nicht akzeptiert (MOD-01)"
        elif not noten:
            emp, grund = "nicht bewertet", ""
        elif len(noten) < len(mm):
            emp, grund = "unvollständig", f"{len(mm) - len(noten)} Merkmal(e) ohne Note"
        else:
            emp = ("geeignet" if schnitt >= GEEIGNET_AB else "bedingt geeignet" if schnitt >= BEDINGT_AB
                   else "ungeeignet")
            grund = "" if akz is not None else "Akzeptanz des Verkäufers (MOD-01) nicht erfasst"
        zeilen.append({"modell": m, "akzeptiert": ok, "noten": noten, "anzahl": len(noten), "schnitt": schnitt,
                       "empfehlung": emp, "grund": grund, "begruendung": e.get("begruendung", "")})
    rang = sorted([z for z in zeilen if z["empfehlung"] in ("geeignet", "bedingt geeignet")],
                  key=lambda z: (-z["schnitt"], MODELLE.index(z["modell"])))
    return {"zeilen": zeilen, "rang": [z["modell"] for z in rang], "merkmale": mm, "akzeptiert": akz}
