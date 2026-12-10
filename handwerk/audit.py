"""Audit Trail als SHA-256-Hash-Kette (docs/handwerk/02_datenmodell.md, 09_sicherheit.md 9.5).

Jeder Eintrag enthaelt den Hash des vorigen. Wird ein Eintrag nachtraeglich veraendert oder entfernt,
stimmt die Kette nicht mehr. Das Protokoll wird nur ergaenzt, nie bearbeitet.
"""
import hashlib
import json

from handwerk.werte import jetzt

START = "0" * 64


def _hash(eintrag):
    roh = {k: v for k, v in eintrag.items() if k != "hash"}
    return hashlib.sha256(json.dumps(roh, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def anhaengen(protokoll, *, nutzer, rolle, objekt, aktion, alt=None, neu=None, begruendung=""):
    vorher = protokoll[-1]["hash"] if protokoll else START
    e = {"nr": len(protokoll) + 1, "am": jetzt(), "nutzer": nutzer or "", "rolle": rolle or "",
         "objekt": objekt, "aktion": aktion, "alt": alt, "neu": neu, "begruendung": begruendung or "",
         "vorher": vorher}
    e["hash"] = _hash(e)
    protokoll.append(e)
    return e


def pruefen(protokoll):
    """(ok, Nummer des ersten fehlerhaften Eintrags oder None)."""
    vorher = START
    for i, e in enumerate(protokoll, 1):
        if e.get("nr") != i or e.get("vorher") != vorher or e.get("hash") != _hash(e):
            return False, i
        vorher = e["hash"]
    return True, None
