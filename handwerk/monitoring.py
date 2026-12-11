"""Monitoring nach der Aufnahme (Stufe 10, Etappe 6, FA-54, docs/handwerk/07_aufnahmeprozess.md 7.5).

- 16 Monatskennzahlen (Vorschlag dieser Anwendung, vom Nutzer bestaetigt): Ist und Plan je Monat, manuell erfasst.
  Ohne Plan gibt es keinen Plan-Ist-Alarm, nur den Vorjahresvergleich.
- Fruehwarnregeln M-01 ... M-06 mit Schwellen OHNE Branchenquelle (Vorgaben, im Verbundprofil unter
  zielprofil.monitoring_schwellen aenderbar). Eine Warnung wird mit Begruendung als bearbeitet markiert.
- Nachpruefung der Aufnahmeentscheidung: faellig 12 Monate nach Aufnahme (Freigabe Stufe 8) bzw. nach der letzten
  bestaetigten Nachpruefung und sofort, wenn eine rote Warnung seit 3 Monaten unbearbeitet ist. Ergebnis setzt die
  Geschaeftsfuehrung mit Begruendung, eine zweite Person (GF/BM) bestaetigt (Vier-Augen-Prinzip). Die Nachpruefung
  aendert die Aufnahmeentscheidung nicht selbst.
Kein KI- und kein Netzwerkaufruf.
"""
import datetime
import re

from handwerk import audit
from handwerk import werte as W

# Schluessel: (Bezeichnung, Einheit, Art). Art "fluss" = Monatswert, kumulierbar; "bestand" = Stand zum Monatsende.
KENNZAHLEN = {
    "umsatz": ("Umsatz", "€", "fluss"),
    "material": ("Materialaufwand", "€", "fluss"),
    "personal": ("Personalaufwand", "€", "fluss"),
    "sonstige": ("Sonstige Kosten", "€", "fluss"),
    "ebit": ("Ergebnis (EBIT)", "€", "fluss"),
    "liquide": ("Liquide Mittel", "€", "bestand"),
    "kontokorrent": ("Kontokorrent-Inanspruchnahme", "€", "bestand"),
    "forderungen": ("Forderungen", "€", "bestand"),
    "verbindlichkeiten": ("Verbindlichkeiten L+L", "€", "bestand"),
    "auftragsbestand": ("Auftragsbestand", "€", "bestand"),
    "auftragseingang": ("Auftragseingang", "€", "fluss"),
    "mitarbeitende": ("Mitarbeitende", "Köpfe", "bestand"),
    "abgaenge": ("Abgänge Mitarbeitende", "Anzahl", "fluss"),
    "krankenquote": ("Krankenquote", "%", "bestand"),
    "reklamationen": ("Reklamationen/Gewährleistungsfälle", "Anzahl", "fluss"),
    "synergien": ("Realisierte Synergien", "€", "fluss"),
}
# Vorgaben ohne Quelle (vom Nutzer als Vorschlag bestaetigt), im Verbundprofil aenderbar
SCHWELLEN = {
    "liquiditaet_monate": 1.0,          # M-01: liquide Mittel < x Monatskosten -> rot
    "umsatz_gelb": 15.0,                # M-02: Umsatz kumuliert % unter Plan
    "umsatz_rot": 25.0,
    "ebit_negativ_monate": 3,           # M-03: Ergebnis x Monate in Folge negativ -> rot
    "auftragsbestand_monate": 2.0,      # M-04: Auftragsbestand < x durchschnittliche Monatsumsaetze -> gelb
    "personal_gelb": 15.0,              # M-05: Personalaufwand kumuliert % ueber Plan
    "synergien_gelb": 25.0,             # M-06: Synergien kumuliert % unter Plan
    "nachpruefung_monate": 12,
    "rot_offen_monate": 3,
}
SCHWELLEN_NAMEN = {
    "liquiditaet_monate": "M-01 Liquidität: Monatskosten", "umsatz_gelb": "M-02 Umsatz gelb ab % unter Plan",
    "umsatz_rot": "M-02 Umsatz rot ab % unter Plan", "ebit_negativ_monate": "M-03 Ergebnis negativ: Monate",
    "auftragsbestand_monate": "M-04 Auftragsbestand: Monatsumsätze", "personal_gelb": "M-05 Personal % über Plan",
    "synergien_gelb": "M-06 Synergien % unter Plan", "nachpruefung_monate": "Nachprüfung alle … Monate",
    "rot_offen_monate": "Nachprüfung bei Rot offen seit … Monaten",
}
REGELN = {
    "M-01": "Liquide Mittel unter {liquiditaet_monate:g} Monatskosten",
    "M-02": "Umsatz kumuliert unter Plan (gelb ab {umsatz_gelb:g} %, rot ab {umsatz_rot:g} %)",
    "M-03": "Ergebnis {ebit_negativ_monate:g} Monate in Folge negativ",
    "M-04": "Auftragsbestand unter {auftragsbestand_monate:g} durchschnittlichen Monatsumsätzen",
    "M-05": "Personalaufwand kumuliert mehr als {personal_gelb:g} % über Plan",
    "M-06": "Synergien kumuliert mehr als {synergien_gelb:g} % unter Plan",
}
ERGEBNIS = ("Entscheidung bestätigt", "Maßnahmen erforderlich", "Neubewertung erforderlich")
SETZEN_ROLLEN = {"gf"}
BESTAETIGEN_ROLLEN = {"gf", "bm"}
ERFASSEN_ROLLEN = {"bm", "finanz", "gf"}


class MonitoringFehler(ValueError):
    pass


def _de(x, nach=0):
    return f"{x:,.{nach}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def schwellen(profil=None):
    s = dict(SCHWELLEN)
    for k, v in (((profil or {}).get("zielprofil") or {}).get("monitoring_schwellen") or {}).items():
        if k in s and v is not None:
            s[k] = float(v)
    return s


def regeln(profil=None):
    s = schwellen(profil)
    return {k: t.format(**s) for k, t in REGELN.items()}


def daten(a):
    d = a.setdefault("monitoring", {})
    d.setdefault("monate", {})
    d.setdefault("warnungen", {})
    d.setdefault("nachpruefungen", [])
    return d


def _monat_ok(m):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(m or "")):
        raise MonitoringFehler(f"Monat „{m}“: Format JJJJ-MM.")
    return str(m)


def _zahl(x, key):
    if x is None or (isinstance(x, str) and not x.strip()):
        return None
    try:
        v = float(str(x).replace(",", ".")) if isinstance(x, str) else float(x)
    except (TypeError, ValueError) as e:
        raise MonitoringFehler(f"{KENNZAHLEN[key][0]}: keine Zahl.") from e
    if v != v:                                     # NaN aus leeren Tabellenzellen
        return None
    if v < 0 and key not in ("ebit",):
        raise MonitoringFehler(f"{KENNZAHLEN[key][0]}: darf nicht negativ sein.")
    if key == "krankenquote" and v > 100:
        raise MonitoringFehler("Krankenquote: höchstens 100 %.")
    return v


def monat_setzen(a, monat, ist=None, plan=None, *, nutzer, rolle=""):
    """Ist- und Planwerte eines Monats (nur bekannte Kennzahlen; leer = nicht erfasst). True bei Aenderung."""
    monat = _monat_ok(monat)
    neu = {"ist": {}, "plan": {}}
    for teil, werte in (("ist", ist or {}), ("plan", plan or {})):
        for k, v in werte.items():
            if k not in KENNZAHLEN:
                raise MonitoringFehler(f"Unbekannte Kennzahl {k}.")
            z = _zahl(v, k)
            if z is not None:
                neu[teil][k] = z
    d = daten(a)
    alt = d["monate"].get(monat)
    if alt and alt.get("ist") == neu["ist"] and alt.get("plan") == neu["plan"]:
        return False
    if not alt and not neu["ist"] and not neu["plan"]:
        return False
    if not neu["ist"] and not neu["plan"]:
        d["monate"].pop(monat)
        aktion = "geleert"
    else:
        d["monate"][monat] = dict(neu, von=nutzer, am=W.jetzt())
        aktion = "erfasst" if not alt else "geändert"
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"monitoring/{monat}", aktion=aktion,
                    alt={"ist": alt["ist"], "plan": alt["plan"]} if alt else None, neu=neu)
    _beruehrt(a, nutzer, rolle, voll=False)
    return True


def _beruehrt(a, nutzer, rolle, voll):
    """Monatswerte: nur offen -> in Bearbeitung (laufende Stufe); Nachpruefung: auch Freigabe zuruecksetzen."""
    from handwerk import prozess as P
    if voll or a["stufen"]["10"]["status"] == "offen":
        P._beruehrt(a, 10, nutzer, rolle, "Monitoring")


def monate(a):
    return sorted(daten(a)["monate"])


def _vorjahr(m):
    return f"{int(m[:4]) - 1}{m[4:]}"


def _vormonat(m, n=1):
    j, mo = int(m[:4]), int(m[5:]) - n
    while mo < 1:
        j, mo = j - 1, mo + 12
    return f"{j:04d}-{mo:02d}"


def _w(a, m, teil, k):
    return ((daten(a)["monate"].get(m) or {}).get(teil) or {}).get(k)


def plan_ist(a, monat):
    """Je Kennzahl: Ist, Plan, Abweichung absolut/% (nur mit Plan), Vorjahresmonat und Veraenderung %."""
    zeilen = []
    for k, (name, einheit, art) in KENNZAHLEN.items():
        ist, plan, vj = _w(a, monat, "ist", k), _w(a, monat, "plan", k), _w(a, _vorjahr(monat), "ist", k)
        abw = None if ist is None or plan is None else ist - plan
        zeilen.append({"kennzahl": k, "name": name, "einheit": einheit, "art": art, "ist": ist, "plan": plan,
                       "abweichung": abw,
                       "abweichung_pct": None if abw is None or not plan else abw / abs(plan) * 100,
                       "vorjahr": vj,
                       "vorjahr_pct": None if ist is None or not vj else (ist - vj) / abs(vj) * 100})
    return zeilen


def _kumuliert(a, monat, k):
    """Summe Ist und Plan im Kalenderjahr bis Monat, nur Monate mit beiden Werten; (ist, plan, n)."""
    ist = plan = 0.0
    n = 0
    for m in monate(a):
        if m[:4] == monat[:4] and m <= monat:
            i, p = _w(a, m, "ist", k), _w(a, m, "plan", k)
            if i is not None and p is not None:
                ist, plan, n = ist + i, plan + p, n + 1
    return ist, plan, n


def _pruefen(a, monat, s):
    """Fruehwarnungen eines Monats: [{regel, stufe (gelb/rot), text}] und nicht pruefbare Regeln mit Grund."""
    out, nicht = [], {}
    kosten = [_w(a, monat, "ist", k) for k in ("material", "personal", "sonstige")]
    liq = _w(a, monat, "ist", "liquide")
    if liq is None or None in kosten:
        nicht["M-01"] = "liquide Mittel oder Kosten (Material, Personal, Sonstige) nicht erfasst"
    elif liq < s["liquiditaet_monate"] * sum(kosten):
        out.append(("M-01", "rot", f"liquide Mittel {_de(liq)} € < {_de(s['liquiditaet_monate'], 1)} × Monatskosten "
                                   f"{_de(sum(kosten))} €"))
    for rid, k, richtung, gelb, rot in (("M-02", "umsatz", -1, s["umsatz_gelb"], s["umsatz_rot"]),
                                        ("M-05", "personal", 1, s["personal_gelb"], None),
                                        ("M-06", "synergien", -1, s["synergien_gelb"], None)):
        ist, plan, n = _kumuliert(a, monat, k)
        if not n or not plan:
            nicht[rid] = "kein Plan- und Istwert im Jahr bis zu diesem Monat"
            continue
        pct = (ist - plan) / abs(plan) * 100 * richtung      # positiv = ungünstig
        stufe = "rot" if rot is not None and pct > rot else "gelb" if pct > gelb else ""
        if stufe:
            wort = "unter" if richtung < 0 else "über"
            out.append((rid, stufe, f"{KENNZAHLEN[k][0]} kumuliert {_de(pct, 1)} % {wort} Plan ({n} Monate)"))
    n_neg = int(s["ebit_negativ_monate"])
    reihe = [_w(a, _vormonat(monat, i), "ist", "ebit") for i in range(n_neg)]
    if None in reihe:
        nicht["M-03"] = f"Ergebnis nicht für {n_neg} aufeinanderfolgende Monate erfasst"
    elif all(x < 0 for x in reihe):
        out.append(("M-03", "rot", f"Ergebnis {n_neg} Monate in Folge negativ"))
    ab = _w(a, monat, "ist", "auftragsbestand")
    ums = [x for x in (_w(a, _vormonat(monat, i), "ist", "umsatz") for i in range(3)) if x is not None]
    if ab is None or not ums:
        nicht["M-04"] = "Auftragsbestand oder Umsatz nicht erfasst"
    else:
        schnitt = sum(ums) / len(ums)
        if ab < s["auftragsbestand_monate"] * schnitt:
            out.append(("M-04", "gelb", f"Auftragsbestand {_de(ab)} € < {_de(s['auftragsbestand_monate'], 1)} × "
                                        f"Ø-Monatsumsatz {_de(schnitt)} € ({len(ums)} Monate)"))
    return [{"regel": r, "stufe": st, "text": t} for r, st, t in out], nicht


def warnungen(a, profil=None):
    """Alle Fruehwarnungen ueber alle erfassten Monate, mit Bearbeitungsstand."""
    s = schwellen(profil)
    d = daten(a)
    aus = []
    for m in monate(a):
        if not (d["monate"][m].get("ist")):
            continue
        for w in _pruefen(a, m, s)[0]:
            b = d["warnungen"].get(f"{w['regel']}|{m}")
            aus.append(dict(w, monat=m, schluessel=f"{w['regel']}|{m}", bearbeitet=b))
    return aus


def nicht_pruefbar(a, monat, profil=None):
    return _pruefen(a, _monat_ok(monat), schwellen(profil))[1]


def warnung_bearbeiten(a, schluessel, begruendung, *, nutzer, rolle=""):
    """Warnung mit Begruendung/Massnahme als bearbeitet markieren (die Regel feuert weiter, solange sie zutrifft)."""
    begruendung = str(begruendung or "").strip()
    if not begruendung:
        raise MonitoringFehler("Bearbeiten braucht eine Begründung bzw. Maßnahme.")
    if schluessel not in {w["schluessel"] for w in warnungen(a)}:
        raise MonitoringFehler(f"Keine aktive Warnung {schluessel}.")
    d = daten(a)
    alt = d["warnungen"].get(schluessel)
    if alt and alt["begruendung"] == begruendung:
        return False
    d["warnungen"][schluessel] = {"begruendung": begruendung, "von": nutzer, "am": W.jetzt()}
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"monitoring/warnung/{schluessel}",
                    aktion="bearbeitet", alt=(alt or {}).get("begruendung"), neu=begruendung, begruendung=begruendung)
    return True


# ---------------------------------------------------------------- Nachpruefung

def _monate_zwischen(von, bis):
    return (bis.year - von.year) * 12 + bis.month - von.month - (bis.day < von.day)


def _datum(t):
    try:
        return datetime.date.fromisoformat(str(t)[:10])
    except ValueError:
        return None


def aufnahme_datum(a):
    """Aufnahme = Freigabe Stufe 8 (Vertrag umgesetzt)."""
    s = a["stufen"]["8"]
    return _datum((s.get("freigabe") or {}).get("am", "")) if s["status"] == "freigegeben" else None


def letzte_bestaetigte(a):
    xs = [x for x in daten(a)["nachpruefungen"] if x.get("bestaetigung")]
    return xs[-1] if xs else None


def offene_nachpruefung(a):
    xs = daten(a)["nachpruefungen"]
    return xs[-1] if xs and not xs[-1].get("bestaetigung") else None


def faellig(a, profil=None, heute=None):
    """Gruende, warum eine Nachpruefung faellig ist ([] = nicht faellig)."""
    heute = heute or datetime.date.today()
    s = schwellen(profil)
    gruende = []
    basis_x = letzte_bestaetigte(a)
    basis = _datum(basis_x["bestaetigung"]["am"]) if basis_x else aufnahme_datum(a)
    if basis is None:
        return []
    if _monate_zwischen(basis, heute) >= s["nachpruefung_monate"]:
        gruende.append(f"{s['nachpruefung_monate']:g} Monate seit "
                       + ("der letzten Nachprüfung" if basis_x else "der Aufnahme") + f" ({basis.isoformat()})")
    grenze = _vormonat(f"{heute.year:04d}-{heute.month:02d}", int(s["rot_offen_monate"]))
    alt_rot = [w for w in warnungen(a, profil) if w["stufe"] == "rot" and not w["bearbeitet"] and w["monat"] <= grenze
               and (not basis_x or w["monat"] > basis_x["bestaetigung"]["am"][:7])]
    if alt_rot:
        gruende.append(f"rote Warnung seit mindestens {s['rot_offen_monate']:g} Monaten unbearbeitet: "
                       + ", ".join(w["schluessel"] for w in alt_rot))
    return gruende


def nachpruefung_setzen(a, ergebnis, begruendung, *, nutzer, rollen, anlass="", massnahmen=""):
    if not (set(rollen) & SETZEN_ROLLEN):
        raise MonitoringFehler("Das Ergebnis der Nachprüfung setzt die Geschäftsführung Gruppe.")
    if ergebnis not in ERGEBNIS:
        raise MonitoringFehler(f"Ergebnis: {', '.join(ERGEBNIS)}.")
    begruendung, massnahmen = str(begruendung or "").strip(), str(massnahmen or "").strip()
    if not begruendung:
        raise MonitoringFehler("Die Nachprüfung braucht eine Begründung.")
    if ergebnis == "Maßnahmen erforderlich" and not massnahmen:
        raise MonitoringFehler("„Maßnahmen erforderlich“ braucht die Maßnahmen.")
    d = daten(a)
    neu = {"ergebnis": ergebnis, "begruendung": begruendung, "massnahmen": massnahmen, "anlass": str(anlass or ""),
           "von": nutzer, "rolle": "gf", "am": W.jetzt(), "bestaetigung": None}
    if offene_nachpruefung(a):
        d["nachpruefungen"][-1] = neu
    else:
        d["nachpruefungen"].append(neu)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle="gf", objekt="monitoring/nachpruefung", aktion="gesetzt",
                    neu={"ergebnis": ergebnis, "massnahmen": massnahmen}, begruendung=begruendung)
    _beruehrt(a, nutzer, "gf", voll=True)
    return neu


def nachpruefung_bestaetigen(a, begruendung, *, nutzer, rollen, vier_augen=True):
    x = offene_nachpruefung(a)
    if not x:
        raise MonitoringFehler("Es gibt keine offene Nachprüfung.")
    if not (set(rollen) & BESTAETIGEN_ROLLEN):
        raise MonitoringFehler("Bestätigen dürfen Geschäftsführung Gruppe oder Beteiligungsmanager.")
    if vier_augen and nutzer == x["von"]:
        raise MonitoringFehler("Vier-Augen-Prinzip: Bestätigung durch eine andere Person als die setzende.")
    begruendung = str(begruendung or "").strip()
    if not begruendung:
        raise MonitoringFehler("Die Bestätigung braucht eine Begründung.")
    rolle = ",".join(sorted(set(rollen) & BESTAETIGEN_ROLLEN))
    x["bestaetigung"] = {"von": nutzer, "rolle": rolle, "am": W.jetzt(), "begruendung": begruendung,
                         "vier_augen": bool(vier_augen)}
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="monitoring/nachpruefung", aktion="bestätigt",
                    neu={"ergebnis": x["ergebnis"]}, begruendung=begruendung)
    return x


def offene_kriterien(a, profil=None, heute=None):
    """Freigabe Stufe 10 (Jahresreview): Monatswerte erfasst, rote Warnungen bearbeitet, Nachpruefung bestaetigt."""
    offen = []
    if not any(daten(a)["monate"][m].get("ist") for m in monate(a)):
        offen.append("Noch keine Monatswerte (Ist) erfasst.")
    rot = [w["schluessel"] for w in warnungen(a, profil) if w["stufe"] == "rot" and not w["bearbeitet"]]
    if rot:
        offen.append("Rote Frühwarnungen unbearbeitet: " + ", ".join(rot) + ".")
    if not letzte_bestaetigte(a):
        offen.append("Keine bestätigte Nachprüfung der Aufnahmeentscheidung.")
    elif faellig(a, profil, heute):
        offen.append("Nachprüfung fällig: " + "; ".join(faellig(a, profil, heute)) + ".")
    return offen
