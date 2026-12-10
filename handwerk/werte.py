"""Wert-Objekt mit Herkunft und Status (docs/handwerk/02_datenmodell.md, 2.2).

Jede erfasste Angabe ist ein dict mit dem eigentlichen Wert und seiner Herkunft. "unbekannt" und
"nicht_anwendbar" sind ausdruecklich getrennt und brauchen eine Begruendung. Fehlt ein Wert, wird nie
mit 0 gerechnet.
"""
import datetime

HERKUNFT = {
    "dokument": "📄 Dokument",
    "aussage_inhaber": "🗣 Inhaberaussage",
    "aussage_mitarbeiter": "👥 Mitarbeiteraussage",
    "aussage_dritter": "💬 Aussage Dritter",
    "beobachtung_pruefer": "👁 Prüferbeobachtung",
    "einschaetzung_pruefer": "✍ Prüfereinschätzung",
    "berechnet": "∑ berechnet",
    "annahme": "≈ Annahme",
    "prognose": "↗ Prognose",
    "verdacht": "⚠ Verdacht",
    "nicht_pruefbar": "✖ nicht prüfbar",
}
STATUS = ("erfasst", "unbekannt", "nicht_anwendbar")
SICHERHEIT = ("hoch", "mittel", "gering")

# Qualitaetsfaktor je Herkunft fuer die Datenqualitaet (06_scoring.md, 6.6)
QUALITAET = {"dokument": 1.0, "berechnet": 1.0, "beobachtung_pruefer": 0.7, "einschaetzung_pruefer": 0.7,
             "aussage_inhaber": 0.4, "aussage_mitarbeiter": 0.4, "aussage_dritter": 0.4, "annahme": 0.4,
             "prognose": 0.4, "verdacht": 0.0, "nicht_pruefbar": 0.0}


class WertFehler(ValueError):
    pass


def jetzt():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def wert(w=None, *, status="erfasst", herkunft="aussage_inhaber", beleg="", sicherheit="mittel",
         begruendung="", von="", am=None):
    """Baut ein gueltiges Wert-Objekt. Wirft WertFehler bei unzulaessigen Angaben."""
    if status not in STATUS:
        raise WertFehler(f"Unbekannter Status: {status}")
    if herkunft not in HERKUNFT:
        raise WertFehler(f"Unbekannte Herkunft: {herkunft}")
    if sicherheit not in SICHERHEIT:
        raise WertFehler(f"Unbekannte Sicherheit: {sicherheit}")
    if status == "erfasst":
        if leer(w):
            raise WertFehler("Ein erfasster Wert darf nicht leer sein – sonst „unbekannt“ wählen.")
    else:
        if not str(begruendung or "").strip():
            raise WertFehler("„unbekannt“ und „n. a.“ brauchen eine Begründung.")
        w = None
    return {"wert": w, "status": status, "herkunft": herkunft, "beleg": str(beleg or ""),
            "sicherheit": sicherheit, "begruendung": str(begruendung or ""), "erfasst_von": von,
            "erfasst_am": am or jetzt(), "fachlich_bestaetigt_von": ""}


def leer(w):
    if w is None:
        return True
    if isinstance(w, str):
        return not w.strip()
    if isinstance(w, (list, tuple, dict)):
        return len(w) == 0
    return False


def ist_erledigt(wo):
    """Zaehlt fuer Pflichtfelder: erfasst ODER begruendet unbekannt/n. a."""
    if not isinstance(wo, dict):
        return False
    if wo.get("status") == "erfasst":
        return not leer(wo.get("wert"))
    return wo.get("status") in ("unbekannt", "nicht_anwendbar") and bool(str(wo.get("begruendung", "")).strip())


def zahl(wo):
    """Zahlenwert eines Wert-Objekts oder None (unbekannt/n. a./kein Zahlenwert). Nie 0 als Ersatz."""
    if not isinstance(wo, dict) or wo.get("status") != "erfasst":
        return None
    return parse_zahl(wo.get("wert"))


def parse_zahl(v):
    """Deutsche und englische Zahlformate: '1.234.567,89', '1234567.89', '12 %', '€ 3.000'."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("€", "").replace("%", "").replace(" ", "").replace(" ", "")
    if not s:
        return None
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()-+")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if s.count(",") == 1 and len(s.split(",")[1]) != 3 else s.replace(",", "")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3 and len(s.split(".")[0]) <= 3
                              and s.split(".")[0] not in ("0", "")):
        s = s.replace(".", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def anzeige(wo, leer_text="—"):
    """Kurztext fuer die Oberflaeche. Unbekannt wird nie als 0 gezeigt."""
    if not isinstance(wo, dict):
        return leer_text
    if wo.get("status") == "unbekannt":
        return "unbekannt"
    if wo.get("status") == "nicht_anwendbar":
        return "n. a."
    w = wo.get("wert")
    if isinstance(w, bool):
        return "ja" if w else "nein"
    if isinstance(w, dict) and "ausfuehrend" in w:                     # Aufgabe der Inhabermatrix
        return (f"{w['ausfuehrend']}; Vertretung: {w.get('vertretung') or 'keine'}"
                + (f" (bis {w['vertretung_bis']})" if w.get("vertretung_bis") else "")
                + f"; dokumentiert: {w.get('dokumentiert', '?')}")
    if isinstance(w, list):
        if w and isinstance(w[0], dict):
            return f"{len(w)} Zeile(n)"
        return ", ".join(str(x) for x in w)
    return str(w)
