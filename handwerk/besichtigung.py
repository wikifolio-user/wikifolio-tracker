"""Besichtigung des Betriebs und Baustellenboegen mit Fotos (docs/handwerk/02_datenmodell.md "beobachtung",
"foto"; FA-41; Stufe 5 in 07_aufnahmeprozess.md).

Getrennt erfasst: dokumentierter Mangel (mit Foto oder Beleg) gegen subjektiven Eindruck. Fotos werden vor dem
Speichern verkleinert und neu kodiert - dabei fallen EXIF-Daten (z. B. GPS-Position, Geraet) weg. Sie liegen
wie alle Anhaenge nur verschluesselt in der Akte. Personen sollen auf Fotos nicht erkennbar sein (Hinweis in
der Oberflaeche).
"""
import base64
import hashlib
import io

from handwerk import audit
from handwerk import kataloge as K
from handwerk import werte as W

ARTEN = {"dokumentierter_mangel": "Dokumentierter Mangel", "subjektiver_eindruck": "Subjektiver Eindruck",
         "positiv": "Positiver Befund"}
HERKUNFT_JE_ART = {"dokumentierter_mangel": "beobachtung_pruefer", "subjektiver_eindruck": "einschaetzung_pruefer",
                   "positiv": "beobachtung_pruefer"}
PRIORITAETEN = ("hoch", "mittel", "gering")
FOTO_MAX_PIXEL = 1600
FOTO_MAX_MB_ROH = 15
GESAMT_MB = 45
MAX_FOTOS_JE_BEOBACHTUNG = 6


class BesichtigungFehler(ValueError):
    pass


def daten(a):
    b = a.setdefault("besichtigung", {})
    b.setdefault("betrieb", {"datum": "", "pruefer": "", "unterschrieben_von": "", "unterschrieben_am": ""})
    b.setdefault("baustellen", [])
    b.setdefault("beobachtungen", [])
    return b


# ---------------------------------------------------------------- Fotos

def foto_vorbereiten(inhalt):
    """Verkleinert auf max. FOTO_MAX_PIXEL, dreht nach EXIF-Ausrichtung, speichert als JPEG ohne EXIF."""
    if len(inhalt) > FOTO_MAX_MB_ROH * 1024 * 1024:
        raise BesichtigungFehler(f"Foto größer als {FOTO_MAX_MB_ROH} MB.")
    try:
        from PIL import Image, ImageOps
    except ImportError as e:                         # pragma: no cover - Pillow kommt mit Streamlit
        raise BesichtigungFehler("Bildbearbeitung (Pillow) fehlt – Fotos können nicht sicher gespeichert werden.") from e
    try:
        bild = Image.open(io.BytesIO(inhalt))
        bild = ImageOps.exif_transpose(bild)
        bild.thumbnail((FOTO_MAX_PIXEL, FOTO_MAX_PIXEL))
        if bild.mode not in ("RGB", "L"):
            bild = bild.convert("RGB")
        aus = io.BytesIO()
        bild.save(aus, "JPEG", quality=80, optimize=True)        # ohne exif=... -> keine Metadaten
    except Exception as e:                           # kein oder beschaedigtes Bild
        raise BesichtigungFehler(f"Kein lesbares Bild ({type(e).__name__}).") from e
    return aus.getvalue()


def _foto_speichern(a, name, jpg, nutzer):
    """jpg: bereits mit foto_vorbereiten bearbeitet."""
    h = hashlib.sha256(jpg).hexdigest()
    basis = (name or "foto").rsplit(".", 1)[0][:60]
    a["dateien"][h] = {"name": f"{basis}.jpg", "groesse": len(jpg), "am": W.jetzt(), "von": nutzer, "art": "foto",
                       "inhalt_b64": base64.b64encode(jpg).decode("ascii")}
    return h


def foto_inhalt(a, h):
    return base64.b64decode(a["dateien"][h]["inhalt_b64"])


# ---------------------------------------------------------------- Beobachtungen

def beobachtung_anlegen(a, b, fotos=(), *, nutzer, rolle=""):
    """b: ort, bereich, text, art, beleg, kosten_schaetzung, prioritaet, verantwortlich. fotos: [(name, bytes)]."""
    d = daten(a)
    if b.get("art") not in ARTEN:
        raise BesichtigungFehler("Art: dokumentierter Mangel, subjektiver Eindruck oder positiver Befund.")
    if not str(b.get("text") or "").strip():
        raise BesichtigungFehler("Beschreibung fehlt.")
    if b.get("prioritaet", "mittel") not in PRIORITAETEN:
        raise BesichtigungFehler("Priorität: hoch, mittel oder gering.")
    orte = ["Betrieb"] + [f"Baustelle {s['nr']}" for s in d["baustellen"]]
    if b.get("ort") not in orte:
        raise BesichtigungFehler(f"Ort unbekannt (möglich: {', '.join(orte)}).")
    if len(fotos) > MAX_FOTOS_JE_BEOBACHTUNG:
        raise BesichtigungFehler(f"Höchstens {MAX_FOTOS_JE_BEOBACHTUNG} Fotos je Beobachtung.")
    kosten = b.get("kosten_schaetzung")
    if kosten not in (None, "") and W.parse_zahl(kosten) is None:
        raise BesichtigungFehler(f"Kostenschätzung „{kosten}“ ist keine Zahl.")
    kosten = None if kosten in (None, "") else W.parse_zahl(kosten)
    if kosten is not None and kosten < 0:
        raise BesichtigungFehler("Kostenschätzung darf nicht negativ sein.")
    if b["art"] == "dokumentierter_mangel" and not fotos and not str(b.get("beleg") or "").strip():
        raise BesichtigungFehler("Ein dokumentierter Mangel braucht ein Foto oder einen Beleg – sonst als "
                                 "subjektiven Eindruck erfassen.")
    jpgs = [(n, foto_vorbereiten(x)) for n, x in fotos]           # erst alle pruefen, dann speichern
    belegt = sum(x["groesse"] for x in a["dateien"].values())
    if belegt + sum(len(j) for _, j in jpgs) > GESAMT_MB * 1024 * 1024:
        raise BesichtigungFehler(f"Alle Anhänge zusammen dürfen höchstens {GESAMT_MB} MB groß sein.")
    ids = [_foto_speichern(a, n, j, nutzer) for n, j in jpgs]
    nr = max([int(x["id"][2:]) for x in d["beobachtungen"]] + [0]) + 1
    neu = {"id": f"O-{nr:03d}", "ort": b["ort"], "bereich": str(b.get("bereich") or "").strip(),
           "text": b["text"].strip(), "art": b["art"], "herkunft": HERKUNFT_JE_ART[b["art"]],
           "beleg": str(b.get("beleg") or "").strip(), "kosten_schaetzung": kosten,
           "prioritaet": b.get("prioritaet", "mittel"), "verantwortlich": str(b.get("verantwortlich") or "").strip(),
           "foto_ids": ids, "erfasst_von": nutzer, "erfasst_am": W.jetzt()}
    d["beobachtungen"].append(neu)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"beobachtung/{neu['id']}", aktion="angelegt",
                    neu={k: neu[k] for k in ("ort", "art", "text", "kosten_schaetzung", "prioritaet", "foto_ids")})
    _beruehrt(a, nutzer, rolle)
    return neu


def beobachtung_entfernen(a, oid, *, nutzer, rolle="", begruendung=""):
    if not str(begruendung or "").strip():
        raise BesichtigungFehler("Löschen braucht eine Begründung.")
    d = daten(a)
    for i, o in enumerate(d["beobachtungen"]):
        if o["id"] == oid:
            d["beobachtungen"].pop(i)
            noch = {h for x in d["beobachtungen"] for h in x["foto_ids"]}
            for h in o["foto_ids"]:
                if h not in noch:
                    a["dateien"].pop(h, None)
            audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"beobachtung/{oid}", aktion="gelöscht",
                            alt={k: o[k] for k in ("ort", "art", "text")}, begruendung=begruendung)
            _beruehrt(a, nutzer, rolle)
            return True
    return False


def zusammenfassung(a):
    obs = daten(a)["beobachtungen"]
    maengel = [o for o in obs if o["art"] == "dokumentierter_mangel"]
    return {"anzahl": len(obs), "je_art": {k: sum(o["art"] == k for o in obs) for k in ARTEN},
            "maengel_kosten": {p: sum(o["kosten_schaetzung"] or 0 for o in maengel if o["prioritaet"] == p)
                               for p in PRIORITAETEN},
            "maengel_ohne_kosten": sum(o["kosten_schaetzung"] is None for o in maengel),
            "fotos": sum(len(o["foto_ids"]) for o in obs)}


# ---------------------------------------------------------------- Protokoll und Baustellenboegen

def _beruehrt(a, nutzer, rolle):
    from handwerk import prozess as P
    P._beruehrt(a, 5, nutzer, rolle, "Besichtigung")


def unterschreiben(a, ort, name, datum, *, nutzer, rolle=""):
    """Protokoll unterschreiben (Name + Datum). ort = "Betrieb" oder Baustellennummer (int)."""
    if not str(name or "").strip() or not datum:
        raise BesichtigungFehler("Unterschrift braucht Name und Datum.")
    ziel = daten(a)["betrieb"] if ort == "Betrieb" else _baustelle(a, ort)
    alt = {"von": ziel.get("unterschrieben_von"), "am": ziel.get("unterschrieben_am")}
    ziel["unterschrieben_von"], ziel["unterschrieben_am"] = name.strip(), str(datum)[:10]
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"besichtigung/{ort}", aktion="unterschrieben",
                    alt=alt, neu={"von": name.strip(), "am": str(datum)[:10]})
    _beruehrt(a, nutzer, rolle)


def baustellen_fragen(a):
    """BAU-Fragen, die fuer die Cluster des Betriebs gelten (leer = kein Baustellenbogen noetig)."""
    from handwerk import prozess as P
    return [f for f in K.fragen_fuer(stufe=5, cluster=P.cluster_der_akte(a)) if f["id"].startswith("BAU-")]


def baustelle_anlegen(a, *, nutzer, rolle=""):
    d = daten(a)
    nr = max([s["nr"] for s in d["baustellen"]] + [0]) + 1
    d["baustellen"].append({"nr": nr, "antworten": {}, "unterschrieben_von": "", "unterschrieben_am": ""})
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"baustelle/{nr}", aktion="angelegt")
    _beruehrt(a, nutzer, rolle)
    return nr


def _baustelle(a, nr):
    for s in daten(a)["baustellen"]:
        if s["nr"] == nr:
            return s
    raise BesichtigungFehler(f"Baustelle {nr} nicht gefunden.")


def baustelle_antwort_setzen(a, nr, fid, wo, *, nutzer, rolle=""):
    if not fid.startswith("BAU-") or fid not in K.fragen_nach_id():
        raise BesichtigungFehler(f"{fid} ist keine Frage des Baustellenbogens.")
    s = _baustelle(a, nr)
    kern = (lambda x: None if not x else {k: x.get(k) for k in ("wert", "status", "herkunft", "beleg", "begruendung")})
    if kern(s["antworten"].get(fid)) == kern(wo):
        return False
    alt = s["antworten"].get(fid)
    if wo is None:
        s["antworten"].pop(fid, None)
    else:
        s["antworten"][fid] = dict(wo, erfasst_von=nutzer)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"baustelle/{nr}/{fid}", aktion="geändert",
                    alt=kern(alt), neu=kern(wo))
    _beruehrt(a, nutzer, rolle)
    return True


def baustelle_entfernen(a, nr, *, nutzer, rolle="", begruendung=""):
    if not str(begruendung or "").strip():
        raise BesichtigungFehler("Löschen braucht eine Begründung.")
    d = daten(a)
    if any(o["ort"] == f"Baustelle {nr}" for o in d["beobachtungen"]):
        raise BesichtigungFehler("Zu dieser Baustelle gibt es Beobachtungen – erst diese löschen.")
    s = _baustelle(a, nr)
    d["baustellen"].remove(s)
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt=f"baustelle/{nr}", aktion="gelöscht",
                    begruendung=begruendung)
    _beruehrt(a, nutzer, rolle)


def baustelle_offen(a, nr):
    """Offene Pflichtfragen (Stufe 5) eines Baustellenbogens."""
    s = _baustelle(a, nr)
    return [f for f in baustellen_fragen(a) if f["pflicht_stufe"] == 5 and not W.ist_erledigt(s["antworten"].get(f["id"]))]


def offene_kriterien(a):
    """Freigabekriterien Stufe 5 aus Besichtigung (07 · Stufe 5)."""
    d = daten(a)
    offen = []
    if not (d["betrieb"].get("unterschrieben_von") and d["betrieb"].get("unterschrieben_am")):
        offen.append("Besichtigungsprotokoll Betrieb ist nicht unterschrieben (Name und Datum).")
    if baustellen_fragen(a):
        fertig = [s for s in d["baustellen"] if not baustelle_offen(a, s["nr"])
                  and s.get("unterschrieben_von") and s.get("unterschrieben_am")]
        if not fertig:
            offen.append("Für dieses Gewerk ist mindestens ein vollständiger, unterschriebener Baustellenbogen nötig.")
    mangel_ohne = [o["id"] for o in d["beobachtungen"]
                   if o["art"] == "dokumentierter_mangel" and o["prioritaet"] == "hoch" and o["kosten_schaetzung"] is None]
    if mangel_ohne:
        offen.append(f"Mängel mit Priorität hoch ohne Kostenschätzung: {', '.join(mangel_ohne)}.")
    return offen


# ---------------------------------------------------------------- Kulturmerkmale aus Interviews (W-15)

def kultur_merkmale():
    return [f for f in K.fragen() if f["id"].startswith("KUL-") and f["antworttyp"] == "note05"]


def kultur_setzen(a, zeilen, *, nutzer, rolle=""):
    """zeilen: {KUL-xx: {"inhaber": 0-5|None, "mitarbeiter": 0-5|None}}. Mitarbeiter nur aggregiert (eine Note je
    Merkmal, keine Namen - Datenminimierung 09). Rueckgabe: Anzahl Aenderungen."""
    ids = {f["id"] for f in kultur_merkmale()}
    neu = {}
    for k, z in zeilen.items():
        if k not in ids:
            raise BesichtigungFehler(f"Unbekanntes Kulturmerkmal {k}.")
        v = {}
        for wer in ("inhaber", "mitarbeiter"):
            x = z.get(wer)
            if x is None or (isinstance(x, float) and x != x) or str(x).strip() == "":
                v[wer] = None
                continue
            n = W.parse_zahl(x)
            if n is None or n not in range(6):
                raise BesichtigungFehler(f"{k}: Note 0–5.")
            v[wer] = int(n)
        if v["inhaber"] is not None or v["mitarbeiter"] is not None:
            neu[k] = v
    alt = a.setdefault("kultur_aussagen", {})
    n = sum(alt.get(k) != neu.get(k) for k in set(alt) | set(neu))
    if n:
        a["kultur_aussagen"] = neu
        audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="kultur_aussagen", aktion="geändert",
                        neu={"merkmale": len(neu)})
        _beruehrt(a, nutzer, rolle)
    return n
