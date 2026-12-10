"""Normalisierung: Bereinigungen und Ergebnisstufen E1-E6 (docs/handwerk/05_berechnungsmodell.md, 5.3).

Jede Bereinigung hat genau eine Stufe (E2-E6) und genau ein Ziel (`wirkt_auf`):
    ergebnis       veraendert das Ergebnis (EBIT) ab ihrer Stufe
    bruecke        nur Bruecke Unternehmenswert -> Eigenkapitalwert (einmalig)
    kapitalbedarf  nur einmaliger Kapitalbedarf
`betrag` traegt das Vorzeichen (+ erhoeht das Ergebnis). Ein Posten (`posten`) darf nie in zwei Zielen stehen
(Doppelzaehlung, T-NOR-04/05). Fuehrungskosten in E4 ersetzen den in E3 abgezogenen Unternehmerlohn - es wirkt nur
die Differenz (T-NOR-01).
"""
import copy

from handwerk import audit
from handwerk import finanzen as F
from handwerk import werte as W

STUFEN = ("E2", "E3", "E4", "E5", "E6")
STUFEN_TEXT = {"E1": "ausgewiesen (EBIT laut Abschluss)", "E2": "historisch bereinigt",
               "E3": "nachhaltig eigenständig", "E4": "nach Inhaberausscheiden", "E5": "nach Aufnahme",
               "E6": "nach Integration"}
ZIELE = {"ergebnis": "Ergebnis (EBIT)", "bruecke": "Brücke EV → Eigenkapitalwert", "kapitalbedarf": "Kapitalbedarf (einmalig)"}
ALLE_ZIELE = tuple(ZIELE)

# Art -> (Bezeichnung, Stufe, Richtung "+", "-" oder "±", erlaubte Ziele). Katalog = NOR-01 ... NOR-30 plus
# drei Posten aus 5.3, die keine eigene NOR-Frage haben.
ARTEN = {
    "NOR-01": ("Kalkulatorischer Unternehmerlohn / marktgerechtes GF-Gehalt", "E3", "±", ("ergebnis",)),
    "NOR-02": ("Fehlender kalkulatorischer Unternehmerlohn", "E3", "-", ("ergebnis",)),
    "NOR-03": ("Unentgeltliche Mitarbeit von Angehörigen", "E2", "-", ("ergebnis",)),
    "NOR-04": ("Nicht marktgerechte Gehälter von Angehörigen", "E2", "±", ("ergebnis",)),
    "NOR-05": ("Private Fahrzeugnutzung über den Betrieb", "E2", "+", ("ergebnis",)),
    "NOR-06": ("Privat veranlasste Betriebsausgaben", "E2", "+", ("ergebnis",)),
    "NOR-07": ("Nicht marktgerechte Miete", "E2", "±", ("ergebnis",)),
    "NOR-08": ("Außergewöhnliche Rechtskosten", "E2", "+", ("ergebnis",)),
    "NOR-09": ("Einmalige Beratungsleistungen", "E2", "+", ("ergebnis",)),
    "NOR-10": ("Nicht wiederkehrende Subventionen und Zuschüsse", "E2", "-", ("ergebnis",)),
    "NOR-11": ("Außergewöhnliche Projektgewinne", "E2", "-", ("ergebnis",)),
    "NOR-12": ("Außergewöhnliche Projektverluste", "E2", "+", ("ergebnis",)),
    "NOR-13": ("Sonstige nicht wiederkehrende Aufwendungen und Erträge", "E2", "±", ("ergebnis",)),
    "NOR-14": ("Außergewöhnliche Reparaturkosten", "E2", "+", ("ergebnis",)),
    "NOR-15": ("Unterlassene Instandhaltung / Investitionsstau", "E3", "-", ALLE_ZIELE),
    "NOR-16": ("Nicht ausreichende Rückstellungen", "E3", "-", ALLE_ZIELE),
    "NOR-17": ("Fehlende Gewährleistungsrückstellung", "E3", "-", ALLE_ZIELE),
    "NOR-18": ("Ungewöhnliche Bestandsveränderungen / unfertige Leistungen", "E2", "±", ("ergebnis",)),
    "NOR-19": ("Nicht marktgerechte Verrechnung mit verbundenen Unternehmen", "E2", "±", ("ergebnis",)),
    "NOR-20": ("Fehlende Kosten professioneller Verwaltung", "E3", "-", ("ergebnis",)),
    "NOR-21": ("Künftige Kosten neue Geschäftsführung (Vollkosten)", "E4", "-", ("ergebnis",)),
    "NOR-22": ("Künftige Kosten technische Betriebsleitung", "E4", "-", ("ergebnis",)),
    "NOR-23": ("Künftige Kosten kaufmännische Leitung", "E4", "-", ("ergebnis",)),
    "NOR-24": ("Künftige Mehrkosten IT und Digitalisierung", "E4", "-", ("ergebnis",)),
    "NOR-25": ("Künftige Mehrkosten Controlling, Personalverwaltung", "E4", "-", ("ergebnis",)),
    "NOR-26": ("Künftige Mehrkosten Versicherungen, Compliance, Arbeitsschutz", "E4", "-", ("ergebnis",)),
    "NOR-27": ("Nachhaltiger Reinvestitionsbedarf je Jahr (ersetzt Abschreibungen)", "E3", "R", ("ergebnis",)),
    "NOR-28": ("Verbundkosten (Umlage, Berichtswesen)", "E5", "-", ("ergebnis",)),
    "NOR-29": ("Vertraglich gesicherte Synergien", "E5", "+", ("ergebnis",)),
    "NOR-30": ("Erwartete Synergien × Wahrscheinlichkeit", "E6", "+", ("ergebnis",)),
    "KUN-11": ("DB-Verlust aus Kundenabwanderung (Haltequote × DB-Quote)", "E4", "-", ("ergebnis",)),
    "SYN-NEG": ("Negative Synergien", "E6", "-", ("ergebnis",)),
    "INT-LFD": ("Laufende Integrationskosten", "E6", "-", ("ergebnis",)),
}
UNTERNEHMERLOHN = ("NOR-01", "NOR-02")
FUEHRUNG = ("NOR-21", "NOR-22", "NOR-23")


class NormFehler(ValueError):
    pass


def liste(a):
    return a.setdefault("bereinigungen", [])


def _naechste_id(a):
    n = max([int(b["id"][2:]) for b in liste(a) if str(b.get("id", "")).startswith("B-")] + [0]) + 1
    return f"B-{n:03d}"


def pruefen(b):
    """Einzelpruefung einer Bereinigung; wirft NormFehler."""
    if b.get("art") not in ARTEN:
        raise NormFehler(f"Unbekannte Art {b.get('art')}.")
    lab, _, richtung, ziele = ARTEN[b["art"]]
    if isinstance(b.get("wirkt_auf"), (list, tuple, set)):
        raise NormFehler("Eine Bereinigung hat genau ein Ziel (Ergebnis, Brücke oder Kapitalbedarf).")
    if b.get("wirkt_auf") not in ziele:
        raise NormFehler(f"{lab}: Ziel „{b.get('wirkt_auf')}“ nicht zulässig (erlaubt: "
                         + ", ".join(ZIELE[z] for z in ziele) + ").")
    if isinstance(b.get("stufe"), (list, tuple, set)) or b.get("stufe") not in STUFEN:
        raise NormFehler("Genau eine Stufe E2–E6 angeben.")
    x = W.parse_zahl(b.get("betrag"))
    if x is None or x == 0:
        raise NormFehler("Betrag fehlt oder ist 0.")
    if richtung == "+" and x < 0 or richtung == "-" and x > 0:
        raise NormFehler(f"{lab}: Vorzeichen falsch – diese Bereinigung "
                         + ("erhöht" if richtung == "+" else "senkt") + " das Ergebnis.")
    if richtung == "R" and x < 0:
        raise NormFehler(f"{lab}: den jährlichen Reinvestitionsbedarf als positiven Betrag eintragen.")
    j = b.get("jahr")
    if j != "nachhaltig" and not (isinstance(j, int) and 1990 <= j <= 2100):
        raise NormFehler("Jahr: Geschäftsjahr (JJJJ) oder „nachhaltig“.")
    if not str(b.get("begruendung") or "").strip():
        raise NormFehler("Jede Bereinigung braucht eine Begründung.")
    if b.get("herkunft") not in W.HERKUNFT:
        raise NormFehler("Unbekannte Herkunft.")
    if b.get("herkunft") == "dokument" and not str(b.get("beleg") or "").strip():
        raise NormFehler("Herkunft „Dokument“ braucht einen Beleg.")


def doppelzaehlungen(bereinigungen):
    """Liste von Klartext-Fehlern: derselbe Posten in zwei Zielen (T-NOR-04/05), Unternehmerlohn doppelt."""
    fehler = []
    ziele = {}
    for b in bereinigungen:
        p = str(b.get("posten") or "").strip().lower()
        if p:
            ziele.setdefault(p, set()).add(b.get("wirkt_auf"))
    for p, z in sorted(ziele.items()):
        if len(z) > 1:
            fehler.append(f"Posten „{p}“ steht in mehreren Zielen ({', '.join(sorted(ZIELE.get(x, str(x)) for x in z))}) "
                          "– nur eines ist zulässig.")
    for j in sorted({b.get("jahr") for b in bereinigungen} | {"nachhaltig"}, key=str):
        gilt = (j,) if j == "nachhaltig" else (j, "nachhaltig")
        ul = [b for b in bereinigungen if b["art"] in UNTERNEHMERLOHN and b.get("jahr") in gilt]
        if len(ul) > 1:
            fehler.append(f"Unternehmerlohn für {j} mehrfach erfasst ({', '.join(str(b.get('id', 'neu')) for b in ul)}).")
    return fehler


def anlegen(a, b, *, nutzer, rolle=""):
    """Legt eine Bereinigung an. Prueft Einzelregeln und Doppelzaehlung gegen die bestehenden."""
    b = copy.deepcopy(b)
    b.setdefault("posten", "")
    b.setdefault("beleg", "")
    b["betrag"] = W.parse_zahl(b.get("betrag"))
    if isinstance(b.get("jahr"), str) and b["jahr"].isdigit():
        b["jahr"] = int(b["jahr"])
    pruefen(b)
    f = doppelzaehlungen(liste(a) + [b])
    if f:
        raise NormFehler(" ".join(f))
    b["id"] = _naechste_id(a)
    b["erfasst_von"], b["erfasst_am"] = nutzer, W.jetzt()
    liste(a).append(b)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"bereinigung/{b['id']}", aktion="angelegt",
                    neu={k: b[k] for k in ("art", "jahr", "betrag", "stufe", "wirkt_auf", "posten")},
                    begruendung=b["begruendung"])
    _beruehrt(a, nutzer, rolle, b["art"])
    return b


def _beruehrt(a, nutzer, rolle, art=None):
    from handwerk import prozess as P
    P._beruehrt(a, 4, nutzer, rolle, "Bereinigung")
    if art:
        _frage_abgleichen(a, art, nutzer, rolle)


SYNC_BELEG = "aus Bereinigungen"


def _frage_abgleichen(a, art, nutzer, rolle):
    """Die Katalogfrage gleicher Kennung (NOR-01 ... NOR-30, Stufe 6) zeigt die Summe der nachhaltigen bzw. sonst der
    juengsten Bereinigungen dieser Art (berechnet). Eigene Antworten werden nicht ueberschrieben."""
    from handwerk import kataloge as K
    from handwerk import prozess as P
    if art not in K.fragen_nach_id():
        return
    alt = a["antworten"].get(art)
    eigen = alt and not (alt.get("herkunft") == "berechnet" and str(alt.get("beleg", "")).startswith(SYNC_BELEG))
    if eigen:
        return
    bs = [b for b in liste(a) if b["art"] == art]
    nh = [b for b in bs if b["jahr"] == "nachhaltig"]
    if not nh and bs:
        j = max(b["jahr"] for b in bs)
        nh = [b for b in bs if b["jahr"] == j]
    if not nh:
        if alt:
            P.antwort_loeschen(a, art, nutzer=nutzer, rolle=rolle, begruendung="Bereinigung entfernt")
        return
    w = W.wert(sum(b["betrag"] for b in nh), herkunft="berechnet",
               beleg=f"{SYNC_BELEG} {', '.join(b['id'] for b in nh)}", von=nutzer)
    P.antwort_setzen(a, art, w, nutzer=nutzer, rolle=rolle)


def entfernen(a, bid, *, nutzer, rolle="", begruendung=""):
    if not str(begruendung or "").strip():
        raise NormFehler("Löschen braucht eine Begründung.")
    for i, b in enumerate(liste(a)):
        if b["id"] == bid:
            liste(a).pop(i)
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"bereinigung/{bid}", aktion="gelöscht",
                            alt={k: b.get(k) for k in ("art", "jahr", "betrag", "stufe", "wirkt_auf")},
                            begruendung=begruendung)
            _beruehrt(a, nutzer, rolle, b["art"])
            return True
    return False


def wasserfall(a, jahr):
    """Ueberleitung E1 -> E6 fuer ein Geschaeftsjahr. Bereinigungen mit Jahr == jahr oder "nachhaltig" und Ziel
    "ergebnis". Rueckgabe {"jahr", "stufen": {E1..E6: wert|None}, "positionen": [...], "fehlt": [...],
    "bruecke": [...], "kapitalbedarf": [...], "doppelzaehlung": [...]}."""
    e1, _ = F.wert(a, jahr, "ebit")
    alle = [b for b in liste(a) if b.get("jahr") in (jahr, "nachhaltig")]
    pos, fehlt = [], []
    if e1 is None:
        fehlt.append(f"EBIT {jahr}")
    for b in alle:
        if b["wirkt_auf"] != "ergebnis":
            continue
        wirkung = b["betrag"]
        text = ARTEN[b["art"]][0]
        if b["art"] == "NOR-27":                                # Abschreibung ersetzt durch Reinvestitionsbedarf
            afa = F.roh(a, jahr, "abschreibungen")
            if afa is None:
                fehlt.append(f"Abschreibungen {jahr} (für NOR-27)")
                wirkung = None
            else:
                wirkung = afa - b["betrag"]
                text += f" (Abschreibungen {afa:,.0f} − Bedarf {b['betrag']:,.0f})".replace(",", ".")
        pos.append({"id": b["id"], "stufe": b["stufe"], "art": b["art"], "text": text, "wirkung": wirkung,
                    "begruendung": b["begruendung"], "beleg": b.get("beleg", ""), "herkunft": b["herkunft"]})
    # E4: Fuehrungskosten ersetzen den Unternehmerlohn aus E3 -> den abgezogenen Lohn wieder hinzurechnen
    if any(p["art"] in FUEHRUNG for p in pos):
        ul = sum(p["wirkung"] for p in pos if p["art"] in UNTERNEHMERLOHN and p["wirkung"] is not None and p["wirkung"] < 0)
        if ul:
            pos.append({"id": "—", "stufe": "E4", "art": "UL-ERSATZ",
                        "text": "Unternehmerlohn aus E3 entfällt (durch Führungskosten ersetzt)", "wirkung": -ul,
                        "begruendung": "Doppelzählungsregel 5.3: nur die Differenz wirkt in E4", "beleg": "",
                        "herkunft": "berechnet"})
    stufen = {"E1": e1}
    stand = e1
    for s in STUFEN:
        ws = [p["wirkung"] for p in pos if p["stufe"] == s]
        stand = None if stand is None or any(w is None for w in ws) else stand + sum(ws)
        stufen[s] = stand
    return {"jahr": jahr, "stufen": stufen, "positionen": pos, "fehlt": fehlt,
            "bruecke": [b for b in alle if b["wirkt_auf"] == "bruecke"],
            "kapitalbedarf": [b for b in alle if b["wirkt_auf"] == "kapitalbedarf"],
            "doppelzaehlung": doppelzaehlungen(liste(a))}


def summe_ziel(a, ziel):
    """Summe der einmaligen Positionen (Bruecke bzw. Kapitalbedarf) ueber alle Jahre."""
    return sum(b["betrag"] for b in liste(a) if b["wirkt_auf"] == ziel)
