"""Aufnahmeprozess: Stufen, Pflichtfelder, Freigaben, Rollen und alle Aenderungen an der Akte mit Audit
(docs/handwerk/07_aufnahmeprozess.md, 09_sicherheit.md).

Alle schreibenden Funktionen gehen ueber dieses Modul, damit jede Aenderung im Audit Trail landet.
"""
import base64
import copy

from handwerk import audit
from handwerk import kataloge as K
from handwerk import werte as W

ROLLEN = {
    "gf": "Geschäftsführung Gruppe",
    "bm": "Beteiligungsmanager",
    "pruefer": "Unternehmensprüfer",
    "finanz": "Finanzanalyst",
    "steuer": "Steuerberater",
    "recht": "Rechtsberatung",
    "technik": "Technischer Prüfer",
    "personal": "Personalverantwortlicher",
    "integration": "Integrationsmanager",
    "admin": "Administrator",
}
BEWERTUNGSTEIL_ROLLEN = {"gf", "bm", "finanz"}
STATUS = {"offen": "offen", "in_bearbeitung": "in Bearbeitung", "zur_freigabe": "zur Freigabe",
          "freigegeben": "freigegeben", "zurueckgestellt": "zurückgestellt", "abgebrochen": "abgebrochen"}
# Stufe -> (verantwortliche Rollen, Freigabe-Rollen, Etappe der Umsetzung)
STUFEN_ROLLEN = {
    1: (("bm",), ("bm",), "1"),
    2: (("bm",), ("gf",), "1"),
    3: (("bm",), ("bm",), "1"),
    4: (("pruefer", "finanz", "steuer", "recht", "technik", "personal"), ("pruefer",), "2–4"),
    5: (("pruefer", "technik"), ("pruefer",), "2–3"),
    6: (("finanz",), ("bm", "finanz"), "3"),
    7: (("gf",), ("gf",), "5"),
    8: (("bm",), ("gf",), "5"),
    9: (("integration",), ("gf",), "5"),
    10: (("bm", "finanz"), ("gf",), "6"),
}
UMGESETZT_BIS = 10                  # Etappe 1: Stufen 1-3, 2a: 4, 2b: 5, 3b: 6, 5b: 7 und 8, 5c: 9, 6: 10
DOK_STATUS = ("Nicht angefordert", "Angefordert", "Eingegangen", "Unvollständig", "In Prüfung", "Geprüft",
              "Auffällig", "Veraltet", "Nicht verfügbar", "Nicht erforderlich")
DATEI_TYPEN = {".pdf", ".xlsx", ".xls", ".csv", ".png", ".jpg", ".jpeg", ".txt"}


class ProzessFehler(ValueError):
    pass


# ---------------------------------------------------------------- Rollen

def rollen_von(profil, nutzer):
    """Rollen eines App-Benutzers laut Verbundprofil. Ohne Rollenzuordnung im Profil hat der angemeldete
    Benutzer alle Rollen (Einzelbetrieb) - die Oberflaeche weist darauf hin."""
    zuordnung = (profil or {}).get("rollen") or {}
    if not zuordnung:
        return set(ROLLEN)
    return set(zuordnung.get(nutzer, [])) & set(ROLLEN)


def rollen_konfiguriert(profil):
    return bool((profil or {}).get("rollen"))


# ---------------------------------------------------------------- Cluster und Sichtbarkeit

def cluster_der_akte(a):
    """Cluster des Hauptgewerks plus alle Cluster mit Umsatzanteil > 0 (04_gewerkematrix.md, 4.1)."""
    c = set()
    g = K.gewerk_nach_id().get(a["kopf"].get("gewerk_haupt"))
    if g:
        c.add(g["cluster"])
    for k, v in (a["kopf"].get("cluster_anteile") or {}).items():
        if k in K.CLUSTER and (W.parse_zahl(v) or 0) > 0:
            c.add(k)
    return c


def antwort(a, fid):
    return a["antworten"].get(fid)


# ---------------------------------------------------------------- Pflichtfelder und Freigabekriterien

def offene_pflichtfragen(a, stufe):
    cl = cluster_der_akte(a)
    # BAU-* werden je Baustelle im Baustellenbogen erfasst (handwerk.besichtigung), nicht als Einzelantwort
    return [f for f in K.fragen_fuer(pflicht_stufe=stufe, cluster=cl)
            if not f["id"].startswith("BAU-") and not W.ist_erledigt(antwort(a, f["id"]))]


def _rechtsform(a):
    wo = antwort(a, "STA-04")
    return wo.get("wert") if wo and wo.get("status") == "erfasst" else None


def offene_kriterien(a, stufe):
    """Freigabekriterien je Stufe, die (noch) nicht erfuellt sind - als Klartext."""
    offen = []
    if stufe == 2:
        vq = a.get("vorqualifizierung")
        if not vq:
            offen.append("Vorqualifizierung ist noch nicht berechnet.")
        elif vq.get("ko") and not a["stufen"]["2"].get("ausnahme_ko", "").strip():
            offen.append("Ausschlusskriterium aus dem Zielprofil erfüllt – ohne begründete Ausnahme keine Freigabe.")
    if stufe == 3:
        nda = antwort(a, "NDA-02")
        if not (nda and nda.get("status") == "erfasst"):
            offen.append("Vertraulichkeitsvereinbarung ist nicht als beidseitig unterzeichnet erfasst (NDA-02).")
        zweck = antwort(a, "NDA-05")
        if not (zweck and zweck.get("status") == "erfasst" and zweck.get("wert") is True):
            offen.append("Zweck und Rechtsgrundlage der Datenverarbeitung sind nicht dokumentiert (NDA-05).")
        dok = a.get("dokumente") or {}
        angefordert = [d for d, v in dok.items() if v.get("status") != "Nicht angefordert"]
        if not angefordert:
            offen.append("Es ist noch keine Unterlage angefordert.")
        ohne_frist = [d for d, v in dok.items() if v.get("status") == "Angefordert" and not v.get("frist")]
        if ohne_frist:
            offen.append(f"{len(ohne_frist)} angeforderte Unterlage(n) ohne Frist.")
    if stufe == 4:
        from handwerk import finanzen as F
        from handwerk import regeln as R
        if not any(F.roh(a, j, "umsatz") is not None and F.wert(a, j, "ebit")[0] is not None for j in F.jahre(a)):
            offen.append("Es ist noch kein Geschäftsjahr mit Umsatz und EBIT erfasst (Bereich Finanzen).")
        from handwerk import redflags as RF
        n = len(R.offene_treffer(a, 4))
        if n:
            offen.append(f"{n} Prüfregel-Treffer ohne Rückfrage (Bereich Finanzen → Prüfregeln).")
        offen += RF.offene_kriterien(a)
        from handwerk import pruefpunkte as PP
        offen += PP.offene_kriterien(a, 4)
    if stufe == 5:
        from handwerk import besichtigung as B
        from handwerk import regeln as R
        offen += B.offene_kriterien(a)
        n = len(R.offene_treffer(a, 5))
        if n:
            offen.append(f"{n} Rückfrage-Regel(n) W-01 … W-08 bzw. W-15 ohne Rückfrage (Bereich Besichtigung → "
                         "Interviews).")
    if stufe == 6:
        from handwerk import bewertung as BW
        offen += BW.offene_kriterien(a)
    if stufe in (7, 8):
        from handwerk import entscheidung as EN
        offen += EN.offene_kriterien(a, stufe)
    if stufe == 9:
        from handwerk import integration as IG
        offen += IG.offene_kriterien(a)
    if stufe == 10:
        from handwerk import monitoring as MO
        offen += MO.offene_kriterien(a)
    return offen


def freigabe_moeglich(a, stufe):
    """(einreichen_ok, Liste der Hindernisse)."""
    h = []
    if stufe > UMGESETZT_BIS:
        h.append(f"Stufe {stufe} wird in Etappe {STUFEN_ROLLEN[stufe][2]} umgesetzt.")
        return False, h
    n = len(offene_pflichtfragen(a, stufe))
    if n:
        h.append(f"{n} Pflichtfrage(n) offen (beantworten oder begründet als unbekannt/n. a. markieren).")
    h += offene_kriterien(a, stufe)
    return not h, h


def _stufe(a, n):
    return a["stufen"][str(n)]


def _status_setzen(a, n, neu, *, nutzer, rolle, begruendung=""):
    s = _stufe(a, n)
    alt = s["status"]
    if alt == neu:
        return
    s["status"] = neu
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"stufe/{n}", aktion="status",
                    alt=alt, neu=neu, begruendung=begruendung)


def einreichen(a, n, *, nutzer, rollen):
    ok, h = freigabe_moeglich(a, n)
    if not ok:
        raise ProzessFehler(" ".join(h))
    verantwortlich = set(STUFEN_ROLLEN[n][0]) | set(STUFEN_ROLLEN[n][1])
    if not (rollen & verantwortlich):
        raise ProzessFehler("Ihre Rolle ist für diese Stufe nicht vorgesehen.")
    _status_setzen(a, n, "zur_freigabe", nutzer=nutzer, rolle=",".join(sorted(rollen)))
    _stufe(a, n)["eingereicht_von"] = nutzer


def freigeben(a, n, *, nutzer, rollen, vier_augen=True, begruendung=""):
    s = _stufe(a, n)
    if s["status"] != "zur_freigabe":
        raise ProzessFehler("Die Stufe ist nicht zur Freigabe eingereicht.")
    if n > 1 and _stufe(a, n - 1)["status"] != "freigegeben":
        raise ProzessFehler(f"Erst Stufe {n - 1} freigeben.")
    ok, h = freigabe_moeglich(a, n)
    if not ok:
        raise ProzessFehler(" ".join(h))
    if not (rollen & set(STUFEN_ROLLEN[n][1])):
        raise ProzessFehler("Freigabe nur durch: " + ", ".join(ROLLEN[r] for r in STUFEN_ROLLEN[n][1]) + ".")
    if vier_augen and nutzer == s.get("eingereicht_von"):
        raise ProzessFehler("Vier-Augen-Prinzip: Freigabe durch eine andere Person als die einreichende.")
    s["freigabe"] = {"von": nutzer, "rolle": ",".join(sorted(rollen & set(STUFEN_ROLLEN[n][1]))),
                     "am": W.jetzt(), "begruendung": begruendung, "vier_augen": bool(vier_augen)}
    _status_setzen(a, n, "freigegeben", nutzer=nutzer, rolle=s["freigabe"]["rolle"], begruendung=begruendung)


def zurueckweisen(a, n, *, nutzer, rollen, begruendung):
    if not str(begruendung or "").strip():
        raise ProzessFehler("Eine Zurückweisung braucht eine Begründung.")
    if _stufe(a, n)["status"] not in ("zur_freigabe", "freigegeben"):
        raise ProzessFehler("Nur eingereichte oder freigegebene Stufen können zurückgewiesen werden.")
    if not (rollen & set(STUFEN_ROLLEN[n][1])):
        raise ProzessFehler("Zurückweisen darf nur die Freigaberolle.")
    _stufe(a, n)["freigabe"] = None
    _status_setzen(a, n, "in_bearbeitung", nutzer=nutzer, rolle=",".join(sorted(rollen)), begruendung=begruendung)


def stufe_sonderstatus(a, n, neu, *, nutzer, rollen, begruendung):
    if neu not in ("zurueckgestellt", "abgebrochen", "in_bearbeitung"):
        raise ProzessFehler("Unzulässiger Status.")
    if not str(begruendung or "").strip():
        raise ProzessFehler("Begründung erforderlich.")
    _status_setzen(a, n, neu, nutzer=nutzer, rolle=",".join(sorted(rollen)), begruendung=begruendung)


def aktuelle_stufe(a):
    for n in range(1, 11):
        if _stufe(a, n)["status"] != "freigegeben":
            return n
    return 10


def _beruehrt(a, stufe, nutzer, rolle, grund):
    """Aenderung an Daten einer Stufe: offen -> in Bearbeitung; eingereicht/freigegeben -> zurueck."""
    s = _stufe(a, stufe)
    if s["status"] == "offen":
        _status_setzen(a, stufe, "in_bearbeitung", nutzer=nutzer, rolle=rolle)
    elif s["status"] in ("zur_freigabe", "freigegeben"):
        s["freigabe"] = None
        _status_setzen(a, stufe, "in_bearbeitung", nutzer=nutzer, rolle=rolle,
                       begruendung=f"Pflichtwert nach Einreichung/Freigabe geändert ({grund})")


# ---------------------------------------------------------------- Aenderungen mit Audit

def _vergleichbar(wo):
    if not wo:
        return None
    return {k: wo.get(k) for k in ("wert", "status", "herkunft", "beleg", "sicherheit", "begruendung")}


def antwort_setzen(a, fid, wo, *, nutzer, rolle=""):
    """Setzt eine Antwort (Wert-Objekt). Gibt True zurueck, wenn sich etwas geaendert hat."""
    f = K.fragen_nach_id().get(fid)
    if not f:
        raise ProzessFehler(f"Unbekannte Frage {fid}.")
    alt = a["antworten"].get(fid)
    if _vergleichbar(alt) == _vergleichbar(wo):
        return False
    wo = dict(wo)
    wo["erfasst_von"] = nutzer
    a["antworten"][fid] = wo
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"antwort/{fid}", aktion="geändert",
                    alt=_vergleichbar(alt), neu=_vergleichbar(wo))
    for st in {f["stufe"], f["pflicht_stufe"]} - {None}:
        _beruehrt(a, st, nutzer, rolle, fid)
    return True


def antwort_loeschen(a, fid, *, nutzer, rolle="", begruendung=""):
    alt = a["antworten"].pop(fid, None)
    if alt is None:
        return False
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"antwort/{fid}", aktion="gelöscht",
                    alt=_vergleichbar(alt), begruendung=begruendung)
    f = K.fragen_nach_id()[fid]
    for st in {f["stufe"], f["pflicht_stufe"]} - {None}:
        _beruehrt(a, st, nutzer, rolle, fid)
    return True


def kopf_setzen(a, feld, neu, *, nutzer, rolle=""):
    if feld not in a["kopf"]:
        raise ProzessFehler(f"Unbekanntes Feld {feld}.")
    alt = a["kopf"][feld]
    if alt == neu:
        return False
    a["kopf"][feld] = copy.deepcopy(neu)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"kopf/{feld}", aktion="geändert", alt=alt, neu=neu)
    _beruehrt(a, 1, nutzer, rolle, feld)
    return True


def stufe_feld_setzen(a, n, feld, neu, *, nutzer, rolle=""):
    if feld not in ("verantwortlich", "frist", "ausnahme_ko"):
        raise ProzessFehler("Feld nicht änderbar.")
    s = _stufe(a, n)
    if s.get(feld) == neu:
        return False
    alt = s.get(feld)
    s[feld] = neu
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"stufe/{n}/{feld}", aktion="geändert", alt=alt, neu=neu)
    if feld == "ausnahme_ko":
        _beruehrt(a, n, nutzer, rolle, feld)
    return True


def dokument_setzen(a, did, *, status=None, frist=None, bemerkung=None, nutzer, rolle=""):
    if did not in K.dokument_nach_id():
        raise ProzessFehler(f"Unbekannte Unterlage {did}.")
    if status is not None and status not in DOK_STATUS:
        raise ProzessFehler(f"Unbekannter Status {status}.")
    d = a["dokumente"].setdefault(did, {"status": "Nicht angefordert", "frist": "", "bemerkung": "",
                                        "geaendert_am": "", "dateien": []})
    alt = {k: d.get(k) for k in ("status", "frist", "bemerkung")}
    for k, v in (("status", status), ("frist", frist), ("bemerkung", bemerkung)):
        if v is not None:
            d[k] = v
    neu = {k: d.get(k) for k in ("status", "frist", "bemerkung")}
    if alt == neu:
        return False
    if alt["status"] == "Nicht angefordert" and neu["status"] == "Angefordert":
        d["angefordert_am"] = W.jetzt()[:10]
    d["geaendert_am"] = W.jetzt()
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"dokument/{did}", aktion="geändert", alt=alt, neu=neu)
    _beruehrt(a, 3, nutzer, rolle, did)
    return True


def datei_anhaengen(a, did, name, inhalt, *, nutzer, rolle="", max_mb=10, gesamt_mb=45):
    import os
    endung = os.path.splitext(name or "")[1].lower()
    if endung not in DATEI_TYPEN:
        raise ProzessFehler(f"Dateityp {endung or '(ohne Endung)'} nicht erlaubt.")
    if len(inhalt) > max_mb * 1024 * 1024:
        raise ProzessFehler(f"Datei größer als {max_mb} MB.")
    belegt = sum(x["groesse"] for x in a["dateien"].values())
    if belegt + len(inhalt) > gesamt_mb * 1024 * 1024:
        raise ProzessFehler(f"Alle Anhänge zusammen dürfen höchstens {gesamt_mb} MB groß sein.")
    import hashlib
    h = hashlib.sha256(inhalt).hexdigest()
    a["dateien"][h] = {"name": os.path.basename(name), "groesse": len(inhalt), "am": W.jetzt(),
                       "von": nutzer, "inhalt_b64": base64.b64encode(inhalt).decode("ascii")}
    dokument_setzen(a, did, nutzer=nutzer, rolle=rolle)          # legt Eintrag an, falls noch nicht vorhanden
    d = a["dokumente"][did]
    if h not in d["dateien"]:
        d["dateien"].append(h)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"dokument/{did}", aktion="Datei angehängt",
                    neu={"name": os.path.basename(name), "sha256": h, "groesse": len(inhalt)})
    return h


def datei_entfernen(a, did, h, *, nutzer, rolle=""):
    d = a["dokumente"].get(did) or {}
    if h not in d.get("dateien", []):
        return False
    d["dateien"].remove(h)
    if not any(h in v.get("dateien", []) for v in a["dokumente"].values()):
        info = a["dateien"].pop(h, {})
    else:
        info = a["dateien"].get(h, {})
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"dokument/{did}", aktion="Datei entfernt",
                    alt={"name": info.get("name"), "sha256": h})
    return True


def datei_inhalt(a, h):
    return base64.b64decode(a["dateien"][h]["inhalt_b64"])


def rueckfrage_anlegen(a, text, *, an="inhaber", frage_id="", regel="", nutzer, rolle=""):
    if not str(text or "").strip():
        raise ProzessFehler("Rückfrage ohne Text.")
    if an not in ("inhaber", "intern"):
        raise ProzessFehler("Empfänger: inhaber oder intern.")
    nr = max([r["nr"] for r in a["rueckfragen"]] + [0]) + 1
    r = {"nr": nr, "text": text.strip(), "an": an, "frage_id": frage_id, "regel": regel, "status": "offen", "antwort": "",
         "angelegt_am": W.jetzt(), "angelegt_von": nutzer}
    a["rueckfragen"].append(r)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"rueckfrage/{nr}", aktion="angelegt",
                    neu={"text": r["text"], "an": an, "regel": regel})
    return r


def rueckfrage_beantworten(a, nr, antwort_text, *, nutzer, rolle="", erledigt=True):
    for r in a["rueckfragen"]:
        if r["nr"] == nr:
            alt = {"status": r["status"], "antwort": r["antwort"]}
            r["antwort"] = antwort_text
            r["status"] = "beantwortet" if erledigt else "offen"
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"rueckfrage/{nr}", aktion="beantwortet",
                            alt=alt, neu={"status": r["status"], "antwort": antwort_text})
            return r
    raise ProzessFehler(f"Rückfrage {nr} nicht gefunden.")
