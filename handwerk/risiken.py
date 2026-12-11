"""Risikoregister (FA-43) und Massnahmenplan mit Sperre (FA-48) - Etappe 4c-1, docs/handwerk/06_scoring.md 6.5/6.8,
07_aufnahmeprozess.md 7.5, 02_datenmodell.md (risiko, massnahme).

Risikoregister:
- 18 Kategorien (Vorgabe dieser Umsetzung, die Aufgabe nennt nur die Zahl; im Verbundprofil aenderbar).
- Erwartungswert je Risiko = Wahrscheinlichkeit × Schaden bei Eintritt. Risiken, die schon im Wert
  beruecksichtigt sind (Ergebnis, Bruecke, Kapitalbedarf), zaehlen im Risikoscore nicht noch einmal.
- Risikoscore = 100 − 100 × Σ offene Erwartungswerte ÷ E4 (nachhaltiges Ergebnis des letzten Jahres), begrenzt auf
  0 … 100 (Normierung ist eine Vorgabe ohne Quelle). Er wird nicht mit dem Gesamtscore verrechnet.
- Existenzbedrohend: maximal plausibler Schaden ≥ Eigenkapital des letzten Abschlusses oder vom Pruefer markiert.
  Existenzbedrohende Einzelrisiken werden immer gesondert gezeigt, nie in einer Summe versteckt.

Massnahmenplan:
- Vorschlaege aus Red Flags Klasse 2 (zwingend, vor Aufnahme), 3 (vertragliche Absicherung), 4 (Investition) und
  aus Risiken mit Gegenmassnahme; erst die Uebernahme legt eine Massnahme an.
- Ablauf offen -> erfuellt (mit Nachweis) -> freigegeben (durch eine zweite Person, Rolle bm oder gf).
- Sperre: Solange eine zwingende Massnahme vor Aufnahme nicht freigegeben ist oder eine Red Flag Klasse 2 offen ist,
  kann eine Aufnahmeempfehlung nicht endgueltig gesetzt werden (Entscheidung in Etappe 5).
Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import audit
from handwerk import werte as W

KATEGORIEN = ("Inhaber", "Führung", "Personal", "Kunden", "Aufträge/Projekte", "Gewährleistung", "Lieferanten",
              "Markt", "Finanzen/Liquidität", "Steuern", "Recht/Haftung", "Zulassungen",
              "Arbeitssicherheit/Umwelt", "Anlagen/Fahrzeuge", "Immobilien", "IT/Daten", "Integration/Kultur",
              "Reputation")
ERKENNBARKEIT = ("gut", "mittel", "schlecht")
RESTRISIKO = ("gering", "mittel", "hoch")
IN_WERT = {"nein": "nicht im Wert", "ergebnis": "im Ergebnis (E1–E6)", "bruecke": "in der Brücke",
           "kapitalbedarf": "im Kapitalbedarf"}
PRIORITAET = ("zwingend", "hoch", "mittel", "niedrig")
FREIGABE = {"offen": "offen", "erfuellt": "erfüllt (Nachweis liegt vor)", "freigegeben": "freigegeben"}
FREIGABE_ROLLEN = {"bm", "gf"}


class RisikoFehler(ValueError):
    pass


def kategorien(profil=None):
    eigene = [k for k in ((profil or {}).get("zielprofil") or {}).get("risiko_kategorien") or [] if str(k).strip()]
    return tuple(eigene) or KATEGORIEN


def risiken(a):
    return a.setdefault("risiken", [])


def massnahmen(a):
    return a.setdefault("massnahmen", [])


def _id(liste, praefix):
    n = max([int(x["id"].split("-")[1]) for x in liste] or [0]) + 1
    return f"{praefix}-{n:03d}"


def _finde(liste, rid, was):
    for x in liste:
        if x["id"] == rid:
            return x
    raise RisikoFehler(f"{was} {rid} nicht gefunden.")


def _zahl(x, was, *, lo=None, hi=None, pflicht=False):
    if x is None or str(x).strip() in ("", "None", "nan"):
        if pflicht:
            raise RisikoFehler(f"{was} fehlt.")
        return None
    n = W.parse_zahl(x)
    if n is None or (lo is not None and n < lo) or (hi is not None and n > hi):
        raise RisikoFehler(f"{was}: Zahl" + (f" {lo} … {hi}" if hi is not None else f" ≥ {lo}" if lo is not None else "")
                           + ".")
    return n


# ---------------------------------------------------------------- Risikoregister

FELDER_RISIKO = ("kategorie", "beschreibung", "ursache", "quelle", "wahrscheinlichkeit", "schaden_erwartet",
                 "schaden_max", "zeitraum", "erkennbarkeit", "gegenmassnahme", "kosten_gegenmassnahme",
                 "verantwortlich", "restrisiko", "in_wert", "red_flag", "existenzbedrohend")


def _risiko_pruefen(a, r, profil):
    r = {k: r.get(k) for k in FELDER_RISIKO}
    for k in ("beschreibung", "ursache", "quelle", "zeitraum", "gegenmassnahme", "verantwortlich", "red_flag"):
        r[k] = str(r[k] or "").strip()
    if r["kategorie"] not in kategorien(profil):
        raise RisikoFehler("Kategorie aus der Liste wählen.")
    if not r["beschreibung"]:
        raise RisikoFehler("Beschreibung ist Pflicht.")
    if not r["quelle"]:
        raise RisikoFehler("Quelle ist Pflicht (Dokument, Beobachtung, Aussage …).")
    r["wahrscheinlichkeit"] = _zahl(r["wahrscheinlichkeit"], "Wahrscheinlichkeit %", lo=0, hi=100, pflicht=True)
    r["schaden_erwartet"] = _zahl(r["schaden_erwartet"], "Schaden bei Eintritt €", lo=0, pflicht=True)
    r["schaden_max"] = _zahl(r["schaden_max"], "Maximal plausibler Schaden €", lo=0)
    if r["schaden_max"] is not None and r["schaden_max"] < r["schaden_erwartet"]:
        raise RisikoFehler("Maximal plausibler Schaden muss ≥ Schaden bei Eintritt sein.")
    r["kosten_gegenmassnahme"] = _zahl(r["kosten_gegenmassnahme"], "Kosten Gegenmaßnahme €", lo=0)
    for k, erlaubt in (("erkennbarkeit", ERKENNBARKEIT), ("restrisiko", RESTRISIKO)):
        if r[k] in ("", None):
            r[k] = None
        elif r[k] not in erlaubt:
            raise RisikoFehler(f"{k}: {', '.join(erlaubt)}.")
    r["in_wert"] = r["in_wert"] or "nein"
    if r["in_wert"] not in IN_WERT:
        raise RisikoFehler("Im Wert berücksichtigt: nein, Ergebnis, Brücke oder Kapitalbedarf.")
    if r["red_flag"]:
        from handwerk import redflags as RF
        if r["red_flag"] not in {x["id"] for x in RF.register(a)}:
            raise RisikoFehler(f"Red Flag {r['red_flag']} ist nicht im Register.")
    r["existenzbedrohend"] = bool(r["existenzbedrohend"])
    return r


def risiko_anlegen(a, r, *, nutzer, rolle="", profil=None):
    r = _risiko_pruefen(a, r, profil)
    r.update(id=_id(risiken(a), "RI"), von=nutzer, am=W.jetzt())
    risiken(a).append(r)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"risiko/{r['id']}", aktion="angelegt",
                    neu={k: r[k] for k in ("kategorie", "wahrscheinlichkeit", "schaden_erwartet", "schaden_max")})
    _beruehrt(a, nutzer, rolle)
    return r


def risiko_aendern(a, rid, r, *, nutzer, rolle="", profil=None):
    e = _finde(risiken(a), rid, "Risiko")
    neu = _risiko_pruefen(a, r, profil)
    alt = {k: e.get(k) for k in FELDER_RISIKO}
    if alt == neu:
        return False
    e.update(neu)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"risiko/{rid}", aktion="geändert",
                    alt={k: alt[k] for k in alt if alt[k] != neu[k]}, neu={k: neu[k] for k in neu if alt[k] != neu[k]})
    _beruehrt(a, nutzer, rolle)
    return True


def risiko_loeschen(a, rid, *, begruendung, nutzer, rolle=""):
    e = _finde(risiken(a), rid, "Risiko")
    if not str(begruendung or "").strip():
        raise RisikoFehler("Begründung ist Pflicht.")
    if any(m.get("risiko") == rid for m in massnahmen(a)):
        raise RisikoFehler(f"{rid} ist mit einer Maßnahme verknüpft – erst die Maßnahme lösen.")
    risiken(a).remove(e)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"risiko/{rid}", aktion="gelöscht",
                    begruendung=begruendung.strip())
    return True


def _beruehrt(a, nutzer, rolle):
    from handwerk import prozess as P
    P._beruehrt(a, 4, nutzer, rolle, "Risikoregister")


def _eigenkapital(a):
    from handwerk import finanzen as F
    js = F.jahre(a)
    return F.roh(a, js[-1], "eigenkapital") if js else None


def _e4(a):
    from handwerk import finanzen as F
    from handwerk import normalisierung as N
    js = F.jahre(a)
    return N.wasserfall(a, js[-1])["stufen"]["E4"] if js else None


def auswertung(a):
    """Erwartungswerte, existenzbedrohende Risiken, Risikoscore."""
    ek = _eigenkapital(a)
    zeilen = []
    for r in risiken(a):
        ew = r["wahrscheinlichkeit"] / 100 * r["schaden_erwartet"]
        gruende = []
        if r.get("existenzbedrohend"):
            gruende.append("vom Prüfer markiert")
        if ek is not None and ek > 0 and r.get("schaden_max") is not None and r["schaden_max"] >= ek:
            gruende.append("max. Schaden ≥ Eigenkapital")
        zeilen.append(dict(r, erwartungswert=ew, existenz=gruende, zaehlt=r["in_wert"] == "nein"))
    offen = sum(z["erwartungswert"] for z in zeilen if z["zaehlt"])
    e4 = _e4(a)
    if not zeilen:
        score, grund = None, "Risikoregister leer"
    elif e4 is None or e4 <= 0:
        score, grund = None, "E4 (positiv) fehlt für die Normierung"
    else:
        score, grund = max(0.0, min(100.0, 100 - 100 * offen / e4)), ""
    return {"zeilen": zeilen, "erwartungswert_offen": offen,
            "erwartungswert_im_wert": sum(z["erwartungswert"] for z in zeilen if not z["zaehlt"]),
            "max_summe": sum(z["schaden_max"] or z["schaden_erwartet"] for z in zeilen),
            "existenzbedrohend": [z["id"] for z in zeilen if z["existenz"]], "eigenkapital": ek, "e4": e4,
            "score": score, "grund": grund,
            "je_kategorie": {k: sum(z["erwartungswert"] for z in zeilen if z["kategorie"] == k)
                             for k in dict.fromkeys(z["kategorie"] for z in zeilen)}}


# ---------------------------------------------------------------- Massnahmenplan

FELDER_MASSNAHME = ("titel", "prioritaet", "verantwortlich", "frist", "kosten", "abhaengig_von", "wirkung",
                    "nachweis_erforderlich", "vor_aufnahme", "red_flag", "risiko")


def _massnahme_pruefen(a, m, eigene_id=None):
    m = {k: m.get(k) for k in FELDER_MASSNAHME}
    for k in ("titel", "verantwortlich", "frist", "wirkung", "nachweis_erforderlich", "red_flag", "risiko"):
        m[k] = str(m[k] or "").strip()
    if not m["titel"]:
        raise RisikoFehler("Titel ist Pflicht.")
    if m["prioritaet"] not in PRIORITAET:
        raise RisikoFehler("Priorität: zwingend, hoch, mittel oder niedrig.")
    if not m["verantwortlich"]:
        raise RisikoFehler("Verantwortlich ist Pflicht (Rolle oder Kennung).")
    if m["frist"]:
        import datetime
        try:
            datetime.date.fromisoformat(m["frist"])
        except ValueError:
            raise RisikoFehler("Frist als Datum JJJJ-MM-TT.") from None
    m["kosten"] = _zahl(m["kosten"], "Kosten €", lo=0)
    ab = m["abhaengig_von"] or []
    ab = [x.strip() for x in (ab.split(",") if isinstance(ab, str) else ab) if str(x).strip()]
    ids = {x["id"] for x in massnahmen(a)}
    for x in ab:
        if x not in ids or x == eigene_id:
            raise RisikoFehler(f"Abhängigkeit {x}: unbekannte Maßnahme.")
    m["abhaengig_von"] = ab
    m["vor_aufnahme"] = bool(m["vor_aufnahme"]) or m["prioritaet"] == "zwingend"
    if m["red_flag"]:
        from handwerk import redflags as RF
        if m["red_flag"] not in {x["id"] for x in RF.register(a)}:
            raise RisikoFehler(f"Red Flag {m['red_flag']} ist nicht im Register.")
    if m["risiko"] and m["risiko"] not in {x["id"] for x in risiken(a)}:
        raise RisikoFehler(f"Risiko {m['risiko']} ist nicht im Register.")
    return m


def massnahme_anlegen(a, m, *, nutzer, rolle=""):
    m = _massnahme_pruefen(a, m)
    if m["red_flag"] and any(x.get("red_flag") == m["red_flag"] for x in massnahmen(a)):
        raise RisikoFehler(f"Für {m['red_flag']} gibt es schon eine Maßnahme.")
    m.update(id=_id(massnahmen(a), "MN"), freigabe="offen", nachweis="", erfuellt=None, freigegeben=None,
             von=nutzer, am=W.jetzt())
    massnahmen(a).append(m)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"massnahme/{m['id']}", aktion="angelegt",
                    neu={k: m[k] for k in ("titel", "prioritaet", "vor_aufnahme", "red_flag", "risiko")})
    return m


def massnahme_aendern(a, mid, m, *, nutzer, rolle=""):
    e = _finde(massnahmen(a), mid, "Maßnahme")
    neu = _massnahme_pruefen(a, m, mid)
    alt = {k: e.get(k) for k in FELDER_MASSNAHME}
    if alt == neu:
        return False
    e.update(neu)
    if e["freigabe"] != "offen":                   # inhaltliche Aenderung hebt Erfuellung und Freigabe auf
        e.update(freigabe="offen", erfuellt=None, freigegeben=None)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"massnahme/{mid}", aktion="geändert",
                    alt={k: alt[k] for k in alt if alt[k] != neu[k]}, neu={k: neu[k] for k in neu if alt[k] != neu[k]})
    return True


def erfuellt_setzen(a, mid, *, nachweis, nutzer, rolle=""):
    e = _finde(massnahmen(a), mid, "Maßnahme")
    if not str(nachweis or "").strip():
        raise RisikoFehler("Nachweis ist Pflicht (Dokument, Datum, wer).")
    offen = [x for x in e["abhaengig_von"] if _finde(massnahmen(a), x, "Maßnahme")["freigabe"] == "offen"]
    if offen:
        raise RisikoFehler("Erst die Abhängigkeiten erfüllen: " + ", ".join(offen) + ".")
    e.update(freigabe="erfuellt", nachweis=nachweis.strip(), erfuellt={"von": nutzer, "am": W.jetzt()},
             freigegeben=None)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"massnahme/{mid}", aktion="erfüllt",
                    begruendung=e["nachweis"])
    return True


def freigeben(a, mid, *, nutzer, rollen, rolle="", vier_augen=True):
    e = _finde(massnahmen(a), mid, "Maßnahme")
    if e["freigabe"] != "erfuellt":
        raise RisikoFehler("Nur erfüllte Maßnahmen (mit Nachweis) können freigegeben werden.")
    if not set(rollen) & FREIGABE_ROLLEN:
        raise RisikoFehler("Freigabe nur durch Beteiligungsmanager oder Geschäftsführung Gruppe.")
    if vier_augen and e["erfuellt"]["von"] == nutzer:
        raise RisikoFehler("Vier-Augen-Prinzip: Freigabe durch eine andere Person als die, die erfüllt gemeldet hat.")
    e.update(freigabe="freigegeben", freigegeben={"von": nutzer, "am": W.jetzt()})
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"massnahme/{mid}", aktion="freigegeben")
    if e["red_flag"]:                              # Klasse-2-Massnahme gilt damit auch in der Red Flag als erledigt
        from handwerk import redflags as RF
        rf = next(x for x in RF.register(a) if x["id"] == e["red_flag"])
        if not rf.get("erledigt"):
            if not rf["massnahme"]:
                rf["massnahme"] = e["titel"]
            RF.erledigt_setzen(a, rf["id"], nachweis=f"{e['nachweis']} (Maßnahme {mid}, freigegeben von {nutzer})",
                               nutzer=nutzer, rolle=rolle)
    return True


def vorschlaege(a):
    """Noch nicht uebernommene Massnahmen aus Red Flags (Klasse 2-4, offen) und Risiken mit Gegenmassnahme."""
    from handwerk import redflags as RF
    schon_rf = {m["red_flag"] for m in massnahmen(a) if m["red_flag"]}
    schon_ri = {m["risiko"] for m in massnahmen(a) if m["risiko"]}
    aus = []
    for x in RF.register(a):
        if x["klasse"] not in (2, 3, 4) or not RF.offen(x) or x["id"] in schon_rf:
            continue
        art = {2: "Vor Aufnahme klären", 3: "Vertragliche Absicherung (Garantie, Freistellung, Einbehalt)",
               4: "Investition (fließt in den Kapitalbedarf)"}[x["klasse"]]
        aus.append({"titel": f"{art}: {x['titel']}" if not x["massnahme"] else x["massnahme"],
                    "prioritaet": "zwingend" if x["klasse"] == 2 else "hoch", "vor_aufnahme": x["klasse"] == 2,
                    "red_flag": x["id"], "risiko": "", "grund": f"Red Flag {x['id']} Klasse {x['klasse']}"})
    for r in risiken(a):
        if r["gegenmassnahme"] and r["id"] not in schon_ri:
            aus.append({"titel": r["gegenmassnahme"], "prioritaet": "mittel", "vor_aufnahme": False, "red_flag":
                        r.get("red_flag") or "", "risiko": r["id"], "kosten": r.get("kosten_gegenmassnahme"),
                        "grund": f"Risiko {r['id']} ({r['kategorie']})"})
    return aus


def sperre(a):
    """Gruende, warum eine Aufnahmeempfehlung nicht endgueltig gesetzt werden darf (leer = keine Sperre)."""
    from handwerk import redflags as RF
    g = [f"Zwingende Maßnahme {m['id']} „{m['titel']}“ ist {FREIGABE[m['freigabe']]}, nicht freigegeben."
         for m in massnahmen(a) if m["vor_aufnahme"] and m["freigabe"] != "freigegeben"]
    g += [f"Red Flag {x['id']} (Klasse 2) „{x['titel']}“ ist offen." for x in RF.register(a)
          if x["klasse"] == 2 and RF.offen(x)]
    return g
