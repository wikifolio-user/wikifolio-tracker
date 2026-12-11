"""Verschluesselte Unternehmensakte (.hwakte) und Verbundprofil (.hwverbund).

Dateiformat (docs/handwerk/02_datenmodell.md, 2.1):
    Byte 0-7   Magic "HWAKTE01" bzw. "HWVERB01"
    Byte 8-23  Salt (16 Byte, zufaellig je Speichern)
    Byte 24-35 Nonce (12 Byte, zufaellig je Speichern)
    Byte 36-   AES-256-GCM(zlib(JSON)), Schluessel = scrypt(Passwort, Salt, n=2^15, r=8, p=1)
               Associated Data = Magic + Schemaversion
Der Bewertungsteil (Grenzpreis, Verhandlung) ist ein zweiter, mit einem eigenen Passwort verschluesselter
Block (Magic "HWBEWT01") im JSON der Akte. Falsches Passwort oder veraenderte Datei -> AkteFehler, nie
halbe Daten. Passwoerter werden nirgends gespeichert.
"""
import base64
import copy
import json
import os
import uuid
import zlib

from handwerk import audit
from handwerk.werte import jetzt

SCHEMA = 1
MAGIC_AKTE = b"HWAKTE01"
MAGIC_VERBUND = b"HWVERB01"
MAGIC_BEWERTUNG = b"HWBEWT01"
MIN_PASSWORT = 12
MAX_DATEI_MB = 50
MAX_UPLOAD_MB = 10
AUFNAHMEFORMEN = {
    "uebernahme_100": "Übernahme 100 %",
    "mehrheit": "Mehrheitsbeteiligung",
    "minderheit": "Minderheitsbeteiligung",
    "stufenweise": "Stufenweise Übernahme",
    "kapitalerhoehung": "Kapitalerhöhung",
    "nachfolge": "Unternehmensnachfolge",
    "kooperation": "Kooperation ohne Kapital",
}


class AkteFehler(Exception):
    pass


def _crypto():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as e:                       # pragma: no cover - Paket steht in requirements.txt
        raise AkteFehler("Das Paket „cryptography“ fehlt – Verschlüsselung nicht möglich.") from e
    return AESGCM, Scrypt, InvalidTag


def passwort_pruefen(pw):
    """Liste von Problemen (leer = in Ordnung)."""
    probleme = []
    if len(pw or "") < MIN_PASSWORT:
        probleme.append(f"mindestens {MIN_PASSWORT} Zeichen")
    arten = sum(bool(any(f(c) for c in (pw or ""))) for f in (str.islower, str.isupper, str.isdigit,
                                                               lambda c: not c.isalnum()))
    if pw and len(pw) < 20 and arten < 3:
        probleme.append("mindestens drei Zeichenarten (klein, groß, Ziffer, Sonderzeichen) oder 20 Zeichen")
    return probleme


def _schluessel(passwort, salt):
    _, Scrypt, _ = _crypto()
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(passwort.encode("utf-8"))


def verschluesseln(daten, passwort, magic):
    if not passwort:
        raise AkteFehler("Kein Passwort angegeben.")
    AESGCM, _, _ = _crypto()
    salt, nonce = os.urandom(16), os.urandom(12)
    roh = zlib.compress(json.dumps(daten, ensure_ascii=False, sort_keys=True).encode("utf-8"), 6)
    aad = magic + str(SCHEMA).encode()
    return magic + salt + nonce + AESGCM(_schluessel(passwort, salt)).encrypt(nonce, roh, aad)


def entschluesseln(blob, passwort, magic):
    AESGCM, _, InvalidTag = _crypto()
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 36 + 16:
        raise AkteFehler("Datei ist zu kurz oder keine Akte.")
    if len(blob) > MAX_DATEI_MB * 1024 * 1024:
        raise AkteFehler(f"Datei ist größer als {MAX_DATEI_MB} MB.")
    if bytes(blob[:8]) != magic:
        raise AkteFehler("Falscher Dateityp (erwartet: %s)." % magic.decode())
    salt, nonce, inhalt = bytes(blob[8:24]), bytes(blob[24:36]), bytes(blob[36:])
    for version in range(SCHEMA, 0, -1):           # aeltere Schemaversionen: AAD enthaelt deren Nummer
        try:
            roh = AESGCM(_schluessel(passwort or "", salt)).decrypt(nonce, inhalt, magic + str(version).encode())
            break
        except InvalidTag:
            continue
    else:
        raise AkteFehler("Passwort falsch oder Datei verändert.")
    try:
        return json.loads(zlib.decompress(roh).decode("utf-8"))
    except (zlib.error, ValueError) as e:
        raise AkteFehler("Akte ist beschädigt.") from e


# ---------------------------------------------------------------- Akte

def neue_akte(name, gewerk, *, aufnahmeform="uebernahme_100", nutzer="", rolle="", demo=False):
    a = {
        "schema_version": SCHEMA,
        "akte_id": str(uuid.uuid4()),
        "demo": bool(demo),
        "erstellt_am": jetzt(),
        "geaendert_am": jetzt(),
        "geaendert_von": nutzer,
        "version": 1,
        "kopf": {"name": name.strip(), "gewerk_haupt": gewerk, "aufnahmeform": aufnahmeform,
                 "cluster_anteile": {}, "bilanzierung": "unbekannt", "bewertungsstichtag": ""},
        "antworten": {},
        "stufen": {str(n): {"status": "offen", "verantwortlich": "", "frist": "", "eingereicht_von": "",
                            "freigabe": None, "ausnahme_ko": ""} for n in range(1, 11)},
        "dokumente": {},
        "dateien": {},
        "rueckfragen": [],
        "vorqualifizierung": None,
        "finanzen": {"jahre": {}, "bwa": {}},
        "bereinigungen": [],
        "fuehrung": {"rollen": [], "bedarf": []},
        "anlagen": [],
        "besichtigung": {"betrieb": {"datum": "", "pruefer": "", "unterschrieben_von": "", "unterschrieben_am": ""},
                         "baustellen": [], "beobachtungen": []},
        "bewertung_blob": None,
        "bewertung_status": None,
        "kriterien": {},
        "redflags": [],
        "kultur_aussagen": {},
        "einkauf": {},
        "it_reife": {},
        "risiken": [],
        "massnahmen": [],
        "beteiligung": {},
        "entscheidung": {},
        "integration": {},
        "audit": [],
    }
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="akte", aktion="angelegt",
                    neu={"name": a["kopf"]["name"], "gewerk": gewerk, "demo": a["demo"]})
    return a


def migrieren(a):
    """Aeltere Akten auf das aktuelle Schema heben (je Version eine Funktion, je Migration ein Test)."""
    v = a.get("schema_version")
    if v is None or v > SCHEMA:
        raise AkteFehler(f"Unbekannte Schemaversion {v} – bitte Anwendung aktualisieren.")
    a.setdefault("finanzen", {"jahre": {}, "bwa": {}})       # Etappe 2 (rein additiv, gleiche Schemaversion)
    a.setdefault("bereinigungen", [])
    a.setdefault("fuehrung", {"rollen": [], "bedarf": []})
    a.setdefault("bewertung_status", None)
    a.setdefault("kriterien", {})                          # Etappe 3c
    a.setdefault("redflags", [])
    a.setdefault("kultur_aussagen", {})
    a.setdefault("anlagen", [])
    a.setdefault("einkauf", {})                            # Etappe 4b: interner Einkaufsvergleich
    a.setdefault("it_reife", {})                           # Prozessreife/IT: Checkliste IT-Reifegrad
    a.setdefault("risiken", [])                            # Etappe 4c: Risikoregister und Massnahmenplan
    a.setdefault("massnahmen", [])
    a.setdefault("beteiligung", {})                        # Etappe 5a: Noten der Beteiligungsmodelle
    a.setdefault("entscheidung", {})                       # Etappe 5b: Entscheidungsstatus Stufe 7/8
    a.setdefault("integration", {})                        # Etappe 5c: Integrationsplan Stufe 9
    a.setdefault("monitoring", {})                         # Etappe 6: Monitoring Stufe 10
    a.setdefault("besichtigung", {"betrieb": {"datum": "", "pruefer": "", "unterschrieben_von": "",
                                              "unterschrieben_am": ""}, "baustellen": [], "beobachtungen": []})
    return a


def akte_speichern(a, passwort, *, nutzer=""):
    probleme = passwort_pruefen(passwort)
    if probleme:
        raise AkteFehler("Passwort zu schwach: " + "; ".join(probleme))
    a = copy.deepcopy(a)
    a["geaendert_am"] = jetzt()
    a["geaendert_von"] = nutzer
    a["version"] = int(a.get("version", 0)) + 1
    blob = verschluesseln(a, passwort, MAGIC_AKTE)
    if len(blob) > MAX_DATEI_MB * 1024 * 1024:
        raise AkteFehler(f"Akte wäre größer als {MAX_DATEI_MB} MB – bitte Dateianhänge entfernen.")
    return blob, a["version"]


def akte_laden(blob, passwort):
    a = migrieren(entschluesseln(blob, passwort, MAGIC_AKTE))
    for k in ("kopf", "antworten", "stufen", "audit"):
        if k not in a:
            raise AkteFehler(f"Akte unvollständig (fehlt: {k}).")
    return a


def audit_ok(a):
    return audit.pruefen(a.get("audit", []))


# ---------------------------------------------------------------- Bewertungsteil (zweites Passwort)

def bewertung_leer():
    return {"kaufpreis_obergrenze_vorlaeufig": None, "obergrenze_begruendung": "",
            "verhandlungsnotizen": "", "aktualisiert_am": ""}


def bewertung_verschluesseln(teil, passwort):
    probleme = passwort_pruefen(passwort)
    if probleme:
        raise AkteFehler("Passwort Bewertungsteil zu schwach: " + "; ".join(probleme))
    return base64.b64encode(verschluesseln(teil, passwort, MAGIC_BEWERTUNG)).decode("ascii")


def bewertung_entschluesseln(text, passwort):
    if not text:
        return bewertung_leer()
    try:
        blob = base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, TypeError) as e:
        raise AkteFehler("Bewertungsteil beschädigt.") from e
    return entschluesseln(blob, passwort, MAGIC_BEWERTUNG)


# ---------------------------------------------------------------- Verbundprofil

def verbundprofil_standard():
    """Vorgaben ohne Branchenquelle (docs/handwerk/04, 06, 07). Alle Werte im Profil aenderbar."""
    return {
        "schema_version": SCHEMA,
        "name": "Standardprofil",
        "standard": True,
        "version": 1,
        "geaendert_am": "",
        "zielprofil": {
            "gewerke_kern": [], "gewerke_ergaenzend": [], "gewerke_ausgeschlossen": [],
            "max_entfernung_km": 100.0,
            "umsatz_min": 1_000_000.0, "umsatz_max": 25_000_000.0,
            "ma_min": 10, "ma_max": 150,
            "ebit_marge_min": 3.0,
            "ek_quote_min": 10.0,
            "nettoverschuldung_max_x_ebitda": 3.5,
            "aufnahmeformen": list(AUFNAHMEFORMEN),
            "invest_max": None,
            "gewichtung_3j": False,
            "ausschlusskriterien": [
                "Laufendes Insolvenzverfahren",
                "Inhaber lehnt jede Übergangsphase ab",
                "Wesentliche Zulassung nicht übertragbar",
            ],
        },
        "vier_augen": True,
        "rollen": {},
        "quelle": "Vorgabe, konfigurierbar, ohne Branchenquelle",
    }


def verbund_speichern(p, passwort):
    probleme = passwort_pruefen(passwort)
    if probleme:
        raise AkteFehler("Passwort zu schwach: " + "; ".join(probleme))
    p = copy.deepcopy(p)
    p["standard"] = False
    p["geaendert_am"] = jetzt()
    p["version"] = int(p.get("version", 0)) + 1
    return verschluesseln(p, passwort, MAGIC_VERBUND)


def verbund_laden(blob, passwort):
    p = entschluesseln(blob, passwort, MAGIC_VERBUND)
    if "zielprofil" not in p:
        raise AkteFehler("Verbundprofil unvollständig.")
    basis = verbundprofil_standard()
    basis["zielprofil"].update(p.get("zielprofil") or {})
    p["zielprofil"] = basis["zielprofil"]
    p.setdefault("rollen", {})
    p.setdefault("vier_augen", True)
    return p
