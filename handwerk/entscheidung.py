"""Aufnahmeentscheidung (Stufe 7) und Vertragsgestaltung/Umsetzung (Stufe 8), Etappe 5b
(docs/handwerk/06_scoring.md 6.8, 07_aufnahmeprozess.md).

Die Anwendung SCHLAEGT einen von neun Status vor und begruendet ihn (erste zutreffende Zeile der Tabelle 6.8). Den
Status setzt eine Person mit Rolle Geschaeftsfuehrung mit schriftlicher Begruendung; endgueltig wird er erst, wenn
eine zweite Person (Geschaeftsfuehrung oder Beteiligungsmanager) bestaetigt (Vier-Augen-Prinzip). Sperre: Eine
Aufnahmeempfehlung kann nicht bestaetigt werden, solange zwingende Massnahmen oder Red Flags Klasse 2 offen sind.
Kein KI- und kein Netzwerkaufruf.
"""
from handwerk import audit
from handwerk import werte as W

STATUS = ("Aufnahme empfohlen", "Aufnahme unter Auflagen empfohlen", "Weitere Prüfung erforderlich",
          "Kaufpreis nachverhandeln", "Alternative Beteiligungsstruktur prüfen", "Strategische Kooperation prüfen",
          "Aufnahme zurückstellen", "Sanierung vor Aufnahme erforderlich", "Aufnahme abgelehnt")
EMPFEHLUNG = ("Aufnahme empfohlen", "Aufnahme unter Auflagen empfohlen")
SETZEN_ROLLEN = {"gf"}
BESTAETIGEN_ROLLEN = {"gf", "bm"}
# Konkretisierung der Zeile "STR hoch, PRE/LIQ schwach" (Vorgabe ohne Quelle): Bereich STR >= 70 Punkte,
# Bereich PRE oder LIQ < 50 Punkte (bzw. nicht bewertbar).
STR_HOCH = 70.0
SCHWACH = 50.0


class EntscheidungFehler(ValueError):
    pass


def daten(a):
    return a.setdefault("entscheidung", {})


def _punkte(bs, b):
    x = bs.get(b) or {}
    return x.get("punkte") if x.get("bewertbar", True) else None


def vorschlag(a, profil=None, kapitalbedarf=None, ergebnis=None):
    """Vorschlag nach 6.8. kapitalbedarf = Spitze aus dem Bewertungsteil (nur wenn entsperrt), sonst None.
    Rueckgabe: status, regel, zeilen (jede Zeile mit trifft True/False/None=nicht pruefbar und Hinweis)."""
    from handwerk import redflags as RF
    from handwerk import scoring as SC
    e = ergebnis or SC.bewerten(a, profil)
    score, bs, rf = e["score"], e["bereiche"], e["redflags"]
    pre01 = (e["kriterien"].get("PRE-01") or {}).get("note")
    budget = ((profil or {}).get("zielprofil") or {}).get("invest_max")
    k2_sanierung = [x["id"] for x in RF.register(a) if x["regel"] in ("R-01", "R-20") and x["klasse"] == 2
                    and x["status"] == "bestaetigt" and RF.offen(x)]
    s_ok = score is not None
    if budget is None:
        kb = (None, "kein Budget (Investition max.) im Zielprofil")
    elif kapitalbedarf is None:
        kb = (None, "Kapitalbedarf nur im entsperrten Bewertungsteil prüfbar")
    else:
        kb = (s_ok and score >= 60 and kapitalbedarf > budget, "Kapitalbedarf über Budget" if kapitalbedarf > budget
              else "Kapitalbedarf im Budget")
    str_p, pre_p, liq_p = _punkte(bs, "STR"), _punkte(bs, "PRE"), _punkte(bs, "LIQ")
    schwach = any(p is None or p < SCHWACH for p in (pre_p, liq_p))
    zeilen = [
        ("bestätigte Klasse 1", bool(rf["k1_bestaetigt"]), ", ".join(rf["k1_bestaetigt"]), "Aufnahme abgelehnt"),
        ("NICHT ABSCHLIESSEND BEWERTBAR", bool(e["nicht_abschliessend"]) or not s_ok,
         "; ".join(e["nicht_abschliessend"]) or ("kein Gesamtscore" if not s_ok else ""),
         "Weitere Prüfung erforderlich"),
        ("R-01/R-20 bestätigt, Klasse 2", bool(k2_sanierung), ", ".join(k2_sanierung),
         "Sanierung vor Aufnahme erforderlich"),
        ("PRE-01 ≤ 1 und Score ≥ 60", None if pre01 is None else (s_ok and pre01 <= 1 and score >= 60),
         "PRE-01 ohne Note (Bewertungsteil)" if pre01 is None else f"PRE-01 = {pre01:g}", "Kaufpreis nachverhandeln"),
        ("Score ≥ 60, Kapitalbedarf > Budget", kb[0], kb[1], "Alternative Beteiligungsstruktur prüfen"),
        ("Score ≥ 50, STR hoch, PRE/LIQ schwach",
         s_ok and score >= 50 and str_p is not None and str_p >= STR_HOCH and schwach,
         f"STR {_t(str_p)}, PRE {_t(pre_p)}, LIQ {_t(liq_p)}", "Strategische Kooperation prüfen"),
        ("Score ≥ 70, keine offene Klasse 2", s_ok and score >= 70 and not rf["k2_offen"],
         ("offene Klasse 2: " + ", ".join(rf["k2_offen"])) if rf["k2_offen"] else "", "Aufnahme empfohlen"),
        ("Score ≥ 60", s_ok and score >= 60, "", "Aufnahme unter Auflagen empfohlen"),
        ("Score ≥ 40", s_ok and score >= 40, "", "Aufnahme zurückstellen"),
        ("sonst", True, "", "Aufnahme abgelehnt"),
    ]
    aus = [{"bedingung": b, "trifft": t, "hinweis": h, "vorschlag": v} for b, t, h, v in zeilen]
    erste = next(z for z in aus if z["trifft"] is True)
    return {"status": erste["vorschlag"], "regel": erste["bedingung"], "zeilen": aus, "score": score,
            "nicht_pruefbar": [z["bedingung"] for z in aus[:aus.index(erste)] if z["trifft"] is None]}


def _t(p):
    return "—" if p is None else f"{p:.0f}"


def setzen(a, status, begruendung, *, auflagen="", vorschlag_status="", nutzer, rollen):
    """Status setzen (Rolle Geschaeftsfuehrung, Begruendung Pflicht). Setzt eine fruehere Bestaetigung zurueck."""
    if status not in STATUS:
        raise EntscheidungFehler(f"Unbekannter Status {status}.")
    if not (set(rollen) & SETZEN_ROLLEN):
        raise EntscheidungFehler("Den Entscheidungsstatus setzt nur die Geschäftsführung Gruppe.")
    begruendung = str(begruendung or "").strip()
    if not begruendung:
        raise EntscheidungFehler("Die Entscheidung braucht eine schriftliche Begründung.")
    auflagen = str(auflagen or "").strip()
    if status == "Aufnahme unter Auflagen empfohlen" and not auflagen:
        raise EntscheidungFehler("„Unter Auflagen“ braucht die Auflagen.")
    d = daten(a)
    alt = {k: d.get(k) for k in ("status", "endgueltig")} if d.get("status") else None
    rolle = ",".join(sorted(set(rollen) & SETZEN_ROLLEN))
    umsetzung = d.get("umsetzung")
    d.clear()
    d.update(status=status, begruendung=begruendung, auflagen=auflagen, vorschlag=vorschlag_status, von=nutzer,
             rolle=rolle, am=W.jetzt(), bestaetigung=None, endgueltig=False)
    if umsetzung:
        d["umsetzung"] = umsetzung
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="entscheidung", aktion="gesetzt", alt=alt,
                    neu={"status": status, "vorschlag": vorschlag_status, "auflagen": auflagen},
                    begruendung=begruendung)
    _beruehrt(a, 7, nutzer, rolle)
    return d


def sperre(a):
    from handwerk import risiken as RI
    d = daten(a)
    return RI.sperre(a) if d.get("status") in EMPFEHLUNG else []


def bestaetigen(a, begruendung, *, nutzer, rollen, vier_augen=True):
    """Zweite Person bestaetigt -> endgueltig. Sperre bei Aufnahmeempfehlung mit offenen Pflichtmassnahmen."""
    d = daten(a)
    if not d.get("status"):
        raise EntscheidungFehler("Es ist noch kein Status gesetzt.")
    if d.get("endgueltig"):
        raise EntscheidungFehler("Die Entscheidung ist bereits endgültig.")
    if not (set(rollen) & BESTAETIGEN_ROLLEN):
        raise EntscheidungFehler("Bestätigen dürfen Geschäftsführung Gruppe oder Beteiligungsmanager.")
    if vier_augen and nutzer == d.get("von"):
        raise EntscheidungFehler("Vier-Augen-Prinzip: Bestätigung durch eine andere Person als die setzende.")
    begruendung = str(begruendung or "").strip()
    if not begruendung:
        raise EntscheidungFehler("Die Bestätigung braucht eine Begründung.")
    g = sperre(a)
    if g:
        raise EntscheidungFehler("Sperre (6.8): " + " ".join(g))
    rolle = ",".join(sorted(set(rollen) & BESTAETIGEN_ROLLEN))
    d["bestaetigung"] = {"von": nutzer, "rolle": rolle, "am": W.jetzt(), "begruendung": begruendung,
                         "vier_augen": bool(vier_augen)}
    d["endgueltig"] = True
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="entscheidung", aktion="bestätigt (endgültig)",
                    neu={"status": d["status"]}, begruendung=begruendung)
    return d


def vertraege_vermerken(a, text, datum, *, nutzer, rolle=""):
    """Stufe 8: Vermerk, dass die Vertraege durch Fachleute freigegeben sind (ausserhalb der Anwendung)."""
    text, datum = str(text or "").strip(), str(datum or "").strip()
    if not text or not datum:
        raise EntscheidungFehler("Vermerk und Datum der fachlichen Vertragsfreigabe sind Pflicht.")
    d = daten(a)
    alt = d.get("umsetzung")
    neu = {"vertraege": text, "datum": datum, "von": nutzer, "am": W.jetzt()}
    d["umsetzung"] = neu
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="entscheidung/vertraege", aktion="vermerkt",
                    alt=alt, neu={"vertraege": text, "datum": datum})
    _beruehrt(a, 8, nutzer, rolle)
    return neu


def _beruehrt(a, stufe, nutzer, rolle):
    from handwerk import prozess as P
    P._beruehrt(a, stufe, nutzer, rolle, "Entscheidung")


def offene_kriterien(a, stufe):
    """Freigabekriterien Stufe 7 und 8 (07 · 7.2)."""
    d = daten(a)
    offen = []
    if stufe == 7:
        if not d.get("status"):
            offen.append("Kein Entscheidungsstatus gesetzt (Bereich Entscheidung).")
        elif not d.get("endgueltig"):
            offen.append("Entscheidung ist nicht durch eine zweite Person bestätigt (nicht endgültig).")
        offen += sperre(a)
    if stufe == 8:
        from handwerk import risiken as RI
        if d.get("status") not in EMPFEHLUNG or not d.get("endgueltig"):
            offen.append("Stufe 8 setzt eine endgültige Aufnahmeempfehlung voraus.")
        offen += RI.sperre(a)
        if not d.get("umsetzung"):
            offen.append("Vermerk über die fachliche Vertragsfreigabe (mit Datum) fehlt.")
    return offen
