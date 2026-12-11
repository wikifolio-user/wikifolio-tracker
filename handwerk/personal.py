"""Personal und Kultur (Etappe 4a, FA-19/FA-20, docs/handwerk/06_scoring.md).

Personal: Struktur der anonymisierten Mitarbeiterliste PER-01 (keine Namen), Ruhestandsabgaenge in 5 Jahren als
Spanne aus dem Altersband (nur Annahme; das Altersband wird ausschliesslich dafuer genutzt, keine Bewertung nach
geschuetzten Merkmalen), Schluesselpersonen (PER-11 und Fuehrungsrollen) mit Verlustsimulation und erwarteter
Haltequote. Die Haltewahrscheinlichkeit je Abwanderungsrisiko ist eine Vorgabe ohne Quelle im Verbundprofil.

Kultur: 19 Merkmale (Fragen KUL-01 ... KUL-19) mit bis zu vier getrennten Noten je Quelle - Fakt/Dokument,
Inhaberaussage, Mitarbeiteraussage (nur aggregiert), Pruefereinschaetzung. Verdichtung je Merkmal als nach
Datenqualitaet gewichtetes Mittel; Pruefereinschaetzungen gehen mit geringerem Gewicht ein als Fakten.
"""
import copy

from handwerk import audit
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import werte as W

RISIKO = ("gering", "mittel", "hoch", "unbekannt")
# Vorgaben ohne Quelle, im Verbundprofil (zielprofil) aenderbar
ANNAHMEN = {"haltequote_pct": {"gering": 95.0, "mittel": 75.0, "hoch": 40.0}}

RUHESTAND_SICHER = ("60+",)          # Altersband -> in 5 Jahren sicher im Ruhestandsalter
RUHESTAND_MOEGLICH = ("55–59",)      # in 5 Jahren moeglicherweise

QUELLEN = {"fakt": ("Fakt/Dokument", "dokument"), "inhaber": ("Inhaberaussage", "aussage_inhaber"),
           "mitarbeiter": ("Mitarbeiteraussage", "aussage_mitarbeiter"),
           "pruefer": ("Prüfereinschätzung", "einschaetzung_pruefer")}
HERKUNFT_QUELLE = {"dokument": "fakt", "berechnet": "fakt", "aussage_inhaber": "inhaber",
                   "aussage_mitarbeiter": "mitarbeiter", "aussage_dritter": "mitarbeiter",
                   "beobachtung_pruefer": "pruefer", "einschaetzung_pruefer": "pruefer"}
# Kriterien KUL-01/02/03/05 aus den 19 Merkmalen; KUL-04 (Erwartungen des Inhabers) bleibt manuell (Interview)
KULTUR_KRITERIEN = {
    "KUL-01": ("KUL-12", "KUL-13", "KUL-14"),
    "KUL-02": ("KUL-01", "KUL-02", "KUL-03", "KUL-04", "KUL-05", "KUL-06"),
    "KUL-03": ("KUL-07", "KUL-08", "KUL-09", "KUL-10", "KUL-11", "KUL-15"),
    "KUL-05": ("KUL-16", "KUL-17", "KUL-18", "KUL-19"),
}
KULTUR_MIN_ANTEIL = 0.5              # Vorschlag nur, wenn mind. die Haelfte der Merkmale eine Note hat


class PersonalFehler(ValueError):
    pass


def annahmen(profil=None):
    zp = (profil or {}).get("zielprofil") or {}
    a = copy.deepcopy(ANNAHMEN)
    a["haltequote_pct"].update({k: float(v) for k, v in (zp.get("haltequote_pct") or {}).items()
                                if k in a["haltequote_pct"] and v is not None})
    return a


def _liste(a, fid):
    wo = a["antworten"].get(fid)
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    return w if isinstance(w, list) else []


def _ja(x):
    return str(x or "").strip().lower() in ("ja", "j", "x", "1", "true")


def _risiko(text):
    t = str(text or "").strip().lower()
    for r in ("hoch", "mittel", "gering"):
        if t.startswith(r):
            return r
    return "unbekannt"


# ---------------------------------------------------------------- Personal

def struktur(a):
    """Koepfe, FTE, produktiv, Qualifikationen, Altersbaender (nur Anzahl)."""
    z = _liste(a, "PER-01")
    if not z:
        return {"vorhanden": False, "grund": "Mitarbeiterliste PER-01 nicht erfasst"}
    fte = [W.parse_zahl(F._spalte(x, "Vollzeitanteil")) for x in z]
    quali, band = {}, {}
    for x in z:
        q = str(F._spalte(x, "Qualifikation") or "ohne Angabe").strip() or "ohne Angabe"
        b = str(F._spalte(x, "Altersband") or "ohne Angabe").strip() or "ohne Angabe"
        quali[q] = quali.get(q, 0) + 1
        band[b] = band.get(b, 0) + 1
    return {"vorhanden": True, "koepfe": len(z), "fte": sum(f for f in fte if f is not None),
            "fte_fehlt": sum(f is None for f in fte),
            "produktiv": sum(_ja(F._spalte(x, "produktiv")) for x in z), "qualifikation": quali, "altersband": band}


def ruhestand(a):
    """Ruhestandsabgaenge in 5 Jahren: PER-13 (Annahme des Pruefers) oder Spanne aus den Altersbaendern."""
    s = struktur(a)
    if not s["vorhanden"]:
        return {"vorhanden": False, "grund": s["grund"]}
    n = s["koepfe"]
    per13 = W.zahl(a["antworten"].get("PER-13"))
    sicher = sum(v for b, v in s["altersband"].items() if b in RUHESTAND_SICHER)
    moeglich = sum(v for b, v in s["altersband"].items() if b in RUHESTAND_MOEGLICH)
    ohne = s["altersband"].get("ohne Angabe", 0)
    return {"vorhanden": True, "koepfe": n, "sicher": sicher, "moeglich": moeglich, "ohne_altersband": ohne,
            "anteil_min": sicher / n * 100, "anteil_max": (sicher + moeglich + ohne) / n * 100,
            "per13": per13, "anteil_per13": None if per13 is None else per13 / n * 100}


def schluesselpersonen(a, profil=None):
    """PER-11 und Fuehrungsrollen (vereinigt ueber die Kennung). Ersetzbarkeit in Monaten aus PER-11."""
    from handwerk import organisation as O
    an = annahmen(profil)["haltequote_pct"]
    pers = {}
    for x in _liste(a, "PER-11"):
        k = str(F._spalte(x, "Kennung") or "").strip().upper()
        if not k:
            continue
        pers[k] = {"kennung": k, "grund": str(F._spalte(x, "Grund") or "").strip(),
                   "ersetzbar_monate": W.parse_zahl(F._spalte(x, "Ersetzbarkeit in Monaten")),
                   "risiko": _risiko(F._spalte(x, "Abwanderungsrisiko mit Begründung")), "bindung": "",
                   "quelle": "PER-11"}
    for r in O.fuehrung(a)["rollen"]:
        k = r["kennung"].strip().upper()
        p = pers.setdefault(k, {"kennung": k, "grund": r["rolle"], "ersetzbar_monate": None, "risiko": "unbekannt",
                                "bindung": "", "quelle": "Führungsrolle"})
        if p["risiko"] == "unbekannt":
            p["risiko"] = r["abwanderung"]
        p["bindung"] = r.get("bindung") or p["bindung"]
        if p["quelle"] == "PER-11":
            p["quelle"] = "PER-11, Führungsrolle"
    liste = sorted(pers.values(), key=lambda p: p["kennung"])
    for p in liste:
        p["halte_pct"] = an.get(p["risiko"])
    bekannt = [p for p in liste if p["halte_pct"] is not None]
    je = {r: sum(p["risiko"] == r for p in liste) for r in RISIKO}
    ersetz = [p["ersetzbar_monate"] for p in liste if p["ersetzbar_monate"] is not None]
    return {"personen": liste, "anzahl": len(liste), "je_risiko": je,
            "erwartet_bleiben": sum(p["halte_pct"] for p in bekannt) / 100 if bekannt else None,
            "haltequote_pct": (sum(p["halte_pct"] for p in bekannt) / len(bekannt)) if bekannt else None,
            "ohne_risiko": je["unbekannt"], "annahmen": an,
            "verlust": {"max_monate": max(ersetz) if ersetz else None, "summe_monate": sum(ersetz) if ersetz else None,
                        "ohne_angabe": sum(p["ersetzbar_monate"] is None for p in liste),
                        "erwartete_luecke_monate": sum(p["ersetzbar_monate"] * (1 - p["halte_pct"] / 100)
                                                       for p in liste if p["ersetzbar_monate"] is not None
                                                       and p["halte_pct"] is not None) if ersetz else None}}


def ueberstunden(a):
    """Ueberstunden und Resturlaub je Mitarbeiter (PER-05 Summen ÷ Koepfe PER-01)."""
    z = _liste(a, "PER-05")
    s = struktur(a)
    if not z or not s["vorhanden"]:
        return {"vorhanden": False, "grund": "PER-05 (Überstunden/Resturlaub) oder PER-01 fehlt"}
    h = [W.parse_zahl(F._spalte(x, "Stunden")) for x in z]
    d = [W.parse_zahl(F._spalte(x, "Tage")) for x in z]
    h = [x for x in h if x is not None]
    d = [x for x in d if x is not None]
    return {"vorhanden": bool(h), "grund": "" if h else "PER-05 ohne Stundenangabe", "koepfe": s["koepfe"],
            "stunden_je_ma": sum(h) / s["koepfe"] if h else None, "tage_je_ma": sum(d) / s["koepfe"] if d else None}


# ---------------------------------------------------------------- Kultur

def merkmale():
    return [f for f in K.fragen() if f["id"].startswith("KUL-") and f["antworttyp"] == "note05"]


def kultur_tabelle(a):
    """{merkmal: {quelle: note|None, ..., "note": verdichtet|None, "quellen": [...]}}. Eine Antwort im Fragenformular
    (a["antworten"]) fuellt die Quelle ihrer Herkunft, wenn dort im Kultur-Abgleich nichts steht."""
    ka = a.get("kultur_aussagen") or {}
    aus = {}
    for f in merkmale():
        m = f["id"]
        z = {q: (ka.get(m) or {}).get(q) for q in QUELLEN}
        wo = a["antworten"].get(m)
        if wo and wo.get("status") == "erfasst" and isinstance(wo.get("wert"), int):
            q = HERKUNFT_QUELLE.get(wo.get("herkunft"))
            if q and z[q] is None:
                z[q] = wo["wert"]
        gew = [(W.QUALITAET[QUELLEN[q][1]], n, q) for q, n in z.items() if n is not None]
        g = sum(w for w, _, _ in gew)
        z["note"] = sum(w * n for w, n, _ in gew) / g if g else None
        z["quellen"] = [q for _, _, q in gew]
        aus[m] = z
    return aus


def kultur_kriterium(a, kid):
    """(note|None, eingang, grund, herkuenfte) fuer KUL-01/02/03/05."""
    tab = kultur_tabelle(a)
    ms = KULTUR_KRITERIEN[kid]
    mit = [m for m in ms if tab[m]["note"] is not None]
    if len(mit) < KULTUR_MIN_ANTEIL * len(ms):
        return None, "", f"nur {len(mit)} von {len(ms)} Merkmalen ({', '.join(ms)}) mit Note", []
    x = sum(tab[m]["note"] for m in mit) / len(mit)
    herk = sorted({QUELLEN[q][1] for m in mit for q in tab[m]["quellen"]})
    return int(x + 0.5), f"Ø {x:.2f} aus {len(mit)}/{len(ms)} Merkmalen", "", herk


def kultur_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {KUL-xx: {fakt|inhaber|mitarbeiter|pruefer: 0-5|None}}. Mitarbeiter nur aggregiert (eine Note je
    Merkmal, keine Namen - Datenminimierung 09). Quellen, die nicht in der Zeile stehen, bleiben unveraendert.
    Rueckgabe: Anzahl geaenderter Merkmale."""
    from handwerk import prozess as P
    ids = {f["id"] for f in merkmale()}
    alt = a.setdefault("kultur_aussagen", {})
    neu = copy.deepcopy(alt)
    for k, z in zeilen.items():
        if k not in ids:
            raise PersonalFehler(f"Unbekanntes Kulturmerkmal {k}.")
        v = dict(neu.get(k) or {})
        for q in QUELLEN:
            if q not in z:
                continue
            x = z[q]
            if x is None or (isinstance(x, float) and x != x) or str(x).strip() in ("", "—", "None"):
                v[q] = None
                continue
            n = W.parse_zahl(x)
            if n is None or n not in range(6):
                raise PersonalFehler(f"{k}: Note 0–5.")
            v[q] = int(n)
        v = {q: v.get(q) for q in QUELLEN}
        if any(x is not None for x in v.values()):
            neu[k] = v
        else:
            neu.pop(k, None)
    n = sum(alt.get(k) != neu.get(k) for k in set(alt) | set(neu))
    if n:
        a["kultur_aussagen"] = neu
        audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="kultur_aussagen", aktion="geändert",
                        neu={"merkmale": len(neu)})
        P._beruehrt(a, 5, nutzer, rolle, "Kultur-Abgleich")
    return n
