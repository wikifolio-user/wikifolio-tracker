"""Unterlagen: welche sind fuer diesen Betrieb relevant, was ist ueberfaellig, wie steht es um die
Vollstaendigkeit (docs/handwerk/07_aufnahmeprozess.md, 7.4)."""
import datetime

from handwerk import kataloge as K
from handwerk import prozess as P

KAPITALGESELLSCHAFT = {"GmbH", "UG", "AG", "GmbH & Co. KG"}
HANDELSGESELLSCHAFT = KAPITALGESELLSCHAFT | {"OHG", "KG"}
OFFEN = {"Angefordert", "Unvollständig"}
ERLEDIGT = {"Geprüft", "Nicht erforderlich"}


def bilanzierung(a):
    """'bilanz' / 'euer' / 'unbekannt' - ausdruecklich gesetzt oder aus der Rechtsform abgeleitet."""
    b = a["kopf"].get("bilanzierung") or "unbekannt"
    if b != "unbekannt":
        return b
    rf = P._rechtsform(a)
    if rf in HANDELSGESELLSCHAFT:
        return "bilanz"
    return "unbekannt"


def relevant(a, dok):
    """Ist eine Unterlage fuer diese Akte relevant? Unbekannte Angaben -> relevant (vorsichtig)."""
    r = dok["relevanz"].strip()
    rf = P._rechtsform(a)
    if r == "alle":
        return True
    if r == "bilanzierend":
        return bilanzierung(a) != "euer"
    if r == "nicht bilanzierend":
        return bilanzierung(a) != "bilanz"
    if r == "Gesellschaften":
        return rf != "Einzelunternehmen"
    if r == "GmbH,UG":
        return rf is None or rf in {"GmbH", "UG", "GmbH & Co. KG"}
    if r == "eingetragene Unternehmen":
        return rf != "GbR"
    if r == "bei Eigentum":
        return True                                    # bis zur Klaerung relevant, sonst "Nicht erforderlich"
    codes = {c.strip() for c in r.split(",")}
    if codes <= set(K.CLUSTER):
        cl = P.cluster_der_akte(a)
        return not cl or bool(cl & codes)
    return True


def liste(a):
    """Relevante Unterlagen mit aktuellem Stand (Status, Frist, ueberfaellig)."""
    heute = datetime.date.today().isoformat()
    aus = []
    for d in K.dokumente():
        if not relevant(a, d):
            continue
        st = (a.get("dokumente") or {}).get(d["id"], {})
        status = st.get("status", "Nicht angefordert")
        frist = st.get("frist", "")
        aus.append({**d, "status": status, "frist": frist, "bemerkung": st.get("bemerkung", ""),
                    "dateien": list(st.get("dateien", [])),
                    "ueberfaellig": bool(frist) and status in OFFEN and frist < heute})
    return aus


def zusammenfassung(a, bis_stufe=None):
    z = liste(a)
    if bis_stufe is not None:
        z = [d for d in z if d["anfordern_ab_stufe"] <= bis_stufe]
    zaehl = {s: 0 for s in P.DOK_STATUS}
    for d in z:
        zaehl[d["status"]] += 1
    return {"gesamt": len(z), "status": zaehl, "ueberfaellig": sum(d["ueberfaellig"] for d in z),
            "erledigt": sum(d["status"] in ERLEDIGT for d in z)}


def anfordern(a, ids, frist, *, nutzer, rolle=""):
    """Mehrere Unterlagen auf einmal anfordern (nur solche, die noch nicht angefordert sind)."""
    n = 0
    for did in ids:
        cur = (a["dokumente"].get(did) or {}).get("status", "Nicht angefordert")
        if cur == "Nicht angefordert":
            P.dokument_setzen(a, did, status="Angefordert", frist=frist, nutzer=nutzer, rolle=rolle)
            n += 1
    return n
