"""Integrationsplan (Stufe 9, Etappe 5c, FA-49, docs/handwerk/07_aufnahmeprozess.md 7.5).

Checklisten Tag 1 / 30 Tage / 100 Tage / 12 Monate (Vorschlag dieser Anwendung, im Verbundprofil aenderbar) mit
Verantwortlichem, Frist, Status und Nachweis je Punkt; je Prozess P-01 ... P-25 die Festlegung "zentralisieren" oder
"bewusst eigenstaendig" mit Begruendung. Freigabe Stufe 9: Tag-1-Checkliste vollstaendig erledigt, jeder Punkt mit
Verantwortlichem, jeder Prozess festgelegt. Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import audit
from handwerk import werte as W

PHASEN = ("Tag 1", "30 Tage", "100 Tage", "12 Monate")
PUNKTE = {
    "Tag 1": ("Bankvollmachten und Zeichnungsrechte geregelt", "Zugänge, Passwörter und Schlüssel übergeben",
              "Mitarbeiterinformation durchgeführt", "Schlüsselkunden informiert", "Hauptlieferanten informiert",
              "Versicherungsschutz bestätigt", "Ansprechpartner und Notfallkontakte benannt",
              "Liquiditätsplanung 13 Wochen aufgesetzt"),
    "30 Tage": ("Monatsberichtswesen eingerichtet", "Freigabegrenzen und Zeichnungsregeln vereinbart",
                "Gespräche mit Schlüsselpersonen geführt", "Bindungsvereinbarungen Schlüsselpersonen abgeschlossen",
                "Offene Posten und Forderungen geprüft", "Zwingende Maßnahmen nachverfolgt"),
    "100 Tage": ("Buchhaltung und Lohn auf Verbundstandard", "Einkauf zu Verbundkonditionen",
                 "IT-Grundschutz und Datensicherung geprüft", "Prozessfestlegungen (zentral/eigenständig) umgesetzt",
                 "Arbeitssicherheit und Unterweisungen geprüft", "Synergiemaßnahmen gestartet"),
    "12 Monate": ("Plan-Ist-Review durchgeführt", "Synergien realisiert gegen geplant geprüft",
                  "Führungsnachfolge gesichert", "Kundenbindung (Top-Kunden) überprüft",
                  "Integrationsabschlussbericht erstellt", "Aufnahmeentscheidung nachgeprüft"),
}
STATUS = ("offen", "in Arbeit", "erledigt", "entfällt")
FESTLEGUNG = ("zentralisieren", "bewusst eigenständig")


class IntegrationFehler(ValueError):
    pass


def punkte(profil=None):
    """Checklisten je Phase: Profil (integration_punkte) oder Vorschlag."""
    eigene = ((profil or {}).get("zielprofil") or {}).get("integration_punkte") or {}
    aus = {}
    for ph in PHASEN:
        liste = [str(x).strip() for x in eigene.get(ph) or [] if str(x).strip()]
        aus[ph] = tuple(liste) or PUNKTE[ph]
    return aus


def liste(a, profil=None):
    """Checkliste der Akte (beim ersten Eintrag aus dem Profil uebernommen) oder die des Profils."""
    eigene = daten(a).get("liste")
    return {ph: tuple(eigene.get(ph) or ()) for ph in PHASEN} if eigene else punkte(profil)


def daten(a):
    d = a.setdefault("integration", {})
    d.setdefault("punkte", {})
    d.setdefault("prozesse", {})
    return d


def _schluessel(phase, punkt):
    return f"{phase}|{punkt}"


def punkt_setzen(a, phase, punkt, *, verantwortlich="", frist="", status="offen", nachweis="", nutzer, rolle="",
                 profil=None):
    d = daten(a)
    d.setdefault("liste", {ph: list(x) for ph, x in punkte(profil).items()})   # Akte behaelt ihre Checkliste
    if phase not in PHASEN or punkt not in liste(a, profil)[phase]:
        raise IntegrationFehler(f"Unbekannter Punkt {phase}: {punkt}.")
    if status not in STATUS:
        raise IntegrationFehler(f"Unbekannter Status {status}.")
    verantwortlich, frist, nachweis = (str(x or "").strip() for x in (verantwortlich, frist, nachweis))
    if status == "erledigt" and not nachweis:
        raise IntegrationFehler(f"{punkt}: „erledigt“ braucht einen Nachweis bzw. Vermerk.")
    if status == "entfällt" and not nachweis:
        raise IntegrationFehler(f"{punkt}: „entfällt“ braucht eine Begründung.")
    neu = {"verantwortlich": verantwortlich, "frist": frist, "status": status, "nachweis": nachweis}
    k = _schluessel(phase, punkt)
    alt = daten(a)["punkte"].get(k)
    if alt and {x: alt.get(x) for x in neu} == neu:
        return False
    if not alt and neu == {"verantwortlich": "", "frist": "", "status": "offen", "nachweis": ""}:
        return False
    daten(a)["punkte"][k] = dict(neu, von=nutzer, am=W.jetzt())
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"integration/{phase}/{punkt}", aktion="geändert",
                    alt={x: alt.get(x) for x in neu} if alt else None, neu=neu)
    _beruehrt(a, nutzer, rolle)
    return True


def prozess_setzen(a, pid, festlegung, begruendung, *, nutzer, rolle=""):
    from handwerk import prozesse as PZ
    if pid not in PZ.PROZESSE:
        raise IntegrationFehler(f"Unbekannter Prozess {pid}.")
    festlegung = str(festlegung or "").strip()
    begruendung = str(begruendung or "").strip()
    if not festlegung:
        if pid in daten(a)["prozesse"]:
            alt = daten(a)["prozesse"].pop(pid)
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"integration/prozess/{pid}",
                            aktion="geleert", alt=alt.get("festlegung"))
            _beruehrt(a, nutzer, rolle)
            return True
        return False
    if festlegung not in FESTLEGUNG:
        raise IntegrationFehler(f"{pid}: Festlegung {', '.join(FESTLEGUNG)}.")
    if not begruendung:
        raise IntegrationFehler(f"{pid}: Begründung ist Pflicht.")
    alt = daten(a)["prozesse"].get(pid)
    if alt and alt["festlegung"] == festlegung and alt["begruendung"] == begruendung:
        return False
    daten(a)["prozesse"][pid] = {"festlegung": festlegung, "begruendung": begruendung, "von": nutzer, "am": W.jetzt()}
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"integration/prozess/{pid}", aktion="festgelegt",
                    alt=(alt or {}).get("festlegung"), neu=festlegung, begruendung=begruendung)
    _beruehrt(a, nutzer, rolle)
    return True


def _beruehrt(a, nutzer, rolle):
    from handwerk import prozess as P
    P._beruehrt(a, 9, nutzer, rolle, "Integrationsplan")


def stand(a, profil=None):
    """Je Phase: Punkte mit Eintrag, erledigt (inkl. entfaellt), ohne Verantwortlichen; Prozesse festgelegt."""
    from handwerk import prozesse as PZ
    d = daten(a)
    phasen = {}
    for ph, pl in liste(a, profil).items():
        zeilen = []
        for p in pl:
            e = d["punkte"].get(_schluessel(ph, p)) or {}
            zeilen.append({"phase": ph, "punkt": p, "verantwortlich": e.get("verantwortlich", ""),
                           "frist": e.get("frist", ""), "status": e.get("status", "offen"),
                           "nachweis": e.get("nachweis", "")})
        phasen[ph] = {"zeilen": zeilen, "erledigt": sum(z["status"] in ("erledigt", "entfällt") for z in zeilen),
                      "ohne_verantwortlich": [z["punkt"] for z in zeilen if not z["verantwortlich"]
                                              and z["status"] != "entfällt"]}
    fest = {pid: d["prozesse"].get(pid) for pid in PZ.PROZESSE}
    return {"phasen": phasen, "prozesse": fest,
            "zentral": sum(1 for x in fest.values() if x and x["festlegung"] == "zentralisieren"),
            "offen_prozesse": [pid for pid, x in fest.items() if not x]}


def offene_kriterien(a, profil=None):
    """Freigabe Stufe 9 (07 · 7.2)."""
    s = stand(a, profil)
    offen = []
    t1 = s["phasen"]["Tag 1"]
    if t1["erledigt"] < len(t1["zeilen"]):
        offen.append(f"Tag-1-Checkliste: {len(t1['zeilen']) - t1['erledigt']} Punkt(e) nicht erledigt.")
    ohne = [p for ph in s["phasen"].values() for p in ph["ohne_verantwortlich"]]
    if ohne:
        offen.append(f"{len(ohne)} Integrationspunkt(e) ohne Verantwortlichen.")
    if s["offen_prozesse"]:
        offen.append(f"{len(s['offen_prozesse'])} Prozess(e) ohne Festlegung zentral/eigenständig.")
    return offen
