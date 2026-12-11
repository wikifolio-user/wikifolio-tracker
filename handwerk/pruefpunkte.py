"""Pruefpunkte Recht/Handwerksrecht (RE-01 ... RE-20) und Steuern (ST-01 ... ST-07) mit Status und fachlicher
Freigabe (Etappe 4a, docs/handwerk/03_fragenkatalog.md Antworttyp `pruefpunkt`, 07 Stufe 4).

Ein Pruefpunkt ist eine Antwort (Wert-Objekt) mit dem Wert {status, befund, von, am, freigabe}. Jede Aenderung von
Status oder Befund hebt eine erteilte Fachfreigabe auf. Die Fachfreigabe erteilt fuer RE-* die Rolle Rechtsberatung,
fuer ST-* die Rolle Steuerberater - im Vier-Augen-Prinzip eine andere Person als die, die den Status gesetzt hat.
Die Anwendung beurteilt keine Rechtsfragen; sie haelt nur fest, was Fachleute festgestellt haben.
"""
from handwerk import audit
from handwerk import kataloge as K
from handwerk import werte as W

STATUS = {"unauffaellig": "unauffällig", "offen": "offen", "auffaellig": "auffällig", "kritisch": "kritisch",
          "na": "n. a."}
FREIGABE_ROLLE = {"RE": "recht", "ST": "steuer"}
# Note fuer REC-Kriterien aus den Pruefpunkten (Anker 0 / 3 / 5 der Kriterien, 06)
NOTE_AUS_STATUS = {"kritisch": 0, "auffaellig": 3, "unauffaellig": 5}


class PruefpunktFehler(ValueError):
    pass


def fragen():
    return [f for f in K.fragen() if f["antworttyp"] == "pruefpunkt"]


def _frage(pid):
    f = K.fragen_nach_id().get(pid)
    if not f or f["antworttyp"] != "pruefpunkt":
        raise PruefpunktFehler(f"{pid} ist kein Prüfpunkt.")
    return f


def freigabe_rolle(pid):
    return FREIGABE_ROLLE[pid.split("-")[0]]


def lesen(a, pid):
    """{status|None, befund, von, am, freigabe, herkunft, beleg, roh}. status None = nicht klassifiziert
    (z. B. Freitext aus dem Inhaber-Fragebogen)."""
    wo = a["antworten"].get(pid)
    if not wo or wo.get("status") != "erfasst":
        return None
    w = wo.get("wert")
    if isinstance(w, dict) and w.get("status") in STATUS:
        return {**w, "herkunft": wo.get("herkunft"), "beleg": wo.get("beleg") or "", "roh": None}
    return {"status": None, "befund": "", "von": "", "am": "", "freigabe": None, "herkunft": wo.get("herkunft"),
            "beleg": wo.get("beleg") or "", "roh": str(w)}


def setzen(a, pid, *, status, befund, herkunft="dokument", beleg="", nutzer, rolle=""):
    """Status und Befund setzen. Befund ist Pflicht ausser bei „unauffaellig“. Gibt True bei Aenderung."""
    from handwerk import prozess as P
    _frage(pid)
    if status not in STATUS:
        raise PruefpunktFehler("Status: unauffällig, offen, auffällig, kritisch oder n. a.")
    befund = str(befund or "").strip()
    if status != "unauffaellig" and not befund:
        raise PruefpunktFehler(f"{pid}: Befund bzw. Begründung ist Pflicht (außer bei „unauffällig“).")
    if herkunft not in W.HERKUNFT:
        raise PruefpunktFehler(f"{pid}: unbekannte Herkunft.")
    alt = lesen(a, pid)
    if alt and alt["status"] == status and alt["befund"] == befund and alt["herkunft"] == herkunft \
            and alt["beleg"] == str(beleg or ""):
        return False
    wert = {"status": status, "befund": befund, "von": nutzer, "am": W.jetzt(), "freigabe": None}
    return P.antwort_setzen(a, pid, W.wert(wert, herkunft=herkunft, beleg=beleg, von=nutzer), nutzer=nutzer, rolle=rolle)


def freigeben(a, pid, *, nutzer, rollen, vier_augen=True, rolle=""):
    """Fachliche Freigabe. rollen: Rollen des Nutzers laut Verbundprofil."""
    _frage(pid)
    x = lesen(a, pid)
    if not x or x["status"] is None:
        raise PruefpunktFehler(f"{pid}: erst Status und Befund setzen.")
    if x["status"] == "offen":
        raise PruefpunktFehler(f"{pid}: ein offener Prüfpunkt kann nicht fachlich freigegeben werden.")
    if x["freigabe"]:
        return False
    r = freigabe_rolle(pid)
    if r not in rollen:
        from handwerk import prozess as P
        raise PruefpunktFehler(f"Fachfreigabe für {pid} nur durch die Rolle {P.ROLLEN[r]}.")
    if vier_augen and nutzer == x["von"]:
        raise PruefpunktFehler("Vier-Augen-Prinzip: Fachfreigabe durch eine andere Person als die bewertende.")
    wo = a["antworten"][pid]
    wo["wert"] = {**wo["wert"], "freigabe": {"von": nutzer, "rolle": r, "am": W.jetzt()}}
    wo["fachlich_bestaetigt_von"] = nutzer
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle or r, objekt=f"pruefpunkt/{pid}", aktion="fachlich freigegeben",
                    neu={"status": x["status"]})
    return True


# ---------------------------------------------------------------- Auswertung

def uebersicht(a):
    """[{id, frage, kriterium, pflicht_stufe, status, befund, freigabe, roh}] in Katalogreihenfolge."""
    aus = []
    for f in fragen():
        x = lesen(a, f["id"]) or {}
        aus.append({"id": f["id"], "frage": f["frage"], "kriterium": f["kriterium"] or "", "modul": f["modul"],
                    "pflicht_stufe": f["pflicht_stufe"], "status": x.get("status"), "befund": x.get("befund") or "",
                    "freigabe": x.get("freigabe"), "roh": x.get("roh"), "erfasst": bool(x)})
    return aus


def status(a, pid):
    x = lesen(a, pid)
    return x["status"] if x else None


def offene_kriterien(a, stufe=4):
    """Freigabe Stufe 4: Pflicht-Pruefpunkte (S4) klassifiziert, nicht offen und fachlich freigegeben; jeder weitere
    klassifizierte Pruefpunkt ohne spaetere Pflichtstufe fachlich freigegeben."""
    offen = []
    for p in uebersicht(a):
        if p["pflicht_stufe"] not in (None, stufe):
            continue
        if not p["erfasst"]:
            continue                                   # fehlende Pflichtantworten meldet die Pflichtfragen-Pruefung
        if p["status"] is None:
            offen.append(f"Prüfpunkt {p['id']} ist nicht klassifiziert (Bereich Recht & Steuern).")
        elif p["status"] == "offen":
            if p["pflicht_stufe"] == stufe:
                offen.append(f"Prüfpunkt {p['id']} ist offen (Bereich Recht & Steuern).")
        elif not p["freigabe"]:
            offen.append(f"Prüfpunkt {p['id']} ohne fachliche Freigabe (Bereich Recht & Steuern).")
    return offen


def kriterium_note(a, kid):
    """Vorschlag fuer ein REC-Kriterium aus den zugeordneten Pruefpunkten: (note|None, eingang, grund, herkuenfte).
    kritisch -> 0; sonst auffaellig -> 3; alle unauffaellig/n. a. -> 5. Ein fehlender Pflicht-Pruefpunkt (S4), ein
    offener oder nicht klassifizierter Pruefpunkt -> unbekannt."""
    pps = [p for p in uebersicht(a) if p["kriterium"] == kid]
    if not pps:
        return None, "", "keine Prüfpunkte zugeordnet", []
    relevant = [p for p in pps if p["erfasst"] or p["pflicht_stufe"] == 4]
    stati = {p["id"]: p["status"] for p in relevant}
    herk = [(lesen(a, p["id"]) or {}).get("herkunft") for p in relevant if p["erfasst"]]
    eingang = ", ".join(f"{k} {STATUS.get(v, 'nicht klassifiziert') if v else 'fehlt'}" for k, v in stati.items())
    if any(v == "kritisch" for v in stati.values()):
        return 0, eingang, "", herk
    luecke = [k for k, p in zip(stati, relevant) if not p["erfasst"] or stati[k] in (None, "offen")]
    if luecke:
        return None, eingang, "Prüfpunkte offen bzw. nicht klassifiziert: " + ", ".join(luecke), herk
    bewertet = [v for v in stati.values() if v != "na"]
    if not bewertet:
        return None, eingang, "alle zugeordneten Prüfpunkte n. a.", herk
    return (3 if "auffaellig" in bewertet else 5), eingang, "", herk


def kritisch(a, *pids):
    """(treffer: [pid kritisch], alle_klassifiziert: bool)."""
    st = {p: status(a, p) for p in pids}
    return [p for p, s in st.items() if s == "kritisch"], all(s not in (None, "offen") for s in st.values())
