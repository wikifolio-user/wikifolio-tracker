"""Externe Analysen (projekt30.de, YouTube) - neue Videos per RSS, eingetragene MOB-Marken, Mail bei Erreichen und
Trefferbilanz der Marken (ASIO-Regeln "extern v1").

Datenquelle Videos: oeffentlicher YouTube-RSS-Feed des Kanals (Titel, Datum, Link, Beschreibung) - keine Untertitel,
kein Scraping. Die MOB-Marken stehen nur im Video; sie werden vom Nutzer in der App eingetragen.

Marken-Log state/ti/extern_marken.json: append-only mit Hash-Kette (ti_signale): "marke" (eingetragen),
"deaktiviert", "erreicht" (Kurs hat die Marke beruehrt), "bewertung" (Endergebnis). Nichts wird ueberschrieben.

Regeln extern v1 (vor jeder Auswertung festgelegt):
  erreicht      eine abgeschlossene 15-Minuten-Kerze nach dem Eintragen beruehrt die Marke (Tief <= Marke <= Hoch)
  erwartete Reaktion: Unterstuetzung/Long-Marke -> Anstieg, Widerstand/Short-Marke -> Ruecklauf, Ziel -> nur erreicht
  gehalten      nach dem Erreichen laeuft der Kurs mind. 0,5 % in die erwartete Richtung, bevor er 0,5 % gegen sie
                ueber/unter die Marke laeuft (innerhalb von 3 Handelstagen = 3 x 34 bzw. 3 x 26 Kerzen)
  gebrochen     zuerst 0,5 % gegen die erwartete Richtung
  neutral       keins von beiden innerhalb von 3 Handelstagen
  nicht erreicht  bis zum Ablauf der Gueltigkeit nicht beruehrt
  Ziel-Marken:  "Ziel erreicht" bzw. "nicht erreicht"
"""
import datetime
import html as H
import re

import ti_signale as SIG

PFAD = "state/ti/extern_marken.json"
QUELLEN = {"projekt30": {"name": "projekt30.de", "kanal": "UCxZNUKtuax1QL-1C70JnALA",
                         "url": "https://www.youtube.com/@projektde"}}
ARTEN = {"unterstuetzung": ("Unterstützung", "long"), "long": ("Long-Marke", "long"),
         "widerstand": ("Widerstand", "short"), "short": ("Short-Marke", "short"), "ziel": ("Ziel", None)}
REGELN_VERSION = "extern v1"
BEWEGUNG = 0.005
KERZEN_JE_TAG = {"^GDAXI": 34, "^NDX": 26}             # 15-min-Kerzen je Handelstag (8,5 bzw. 6,5 Std.)
TAGE = 3


def _de(x, n=2):
    return "–" if x is None else f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------------------------------------------- Videos
def videos(get, quelle="projekt30", n=8):
    """Neueste Videos aus dem RSS-Feed -> [{"id", "titel", "datum", "link", "bild", "zahlen"}] (Fehler -> [])."""
    q = QUELLEN[quelle]
    try:
        r = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={q['kanal']}", timeout=20)
        x = r.text if getattr(r, "status_code", 200) == 200 else ""
    except Exception:
        return []
    aus = []
    for e in re.findall(r"<entry>(.*?)</entry>", x, re.S)[:n]:
        vid = re.search(r"<yt:videoId>(.*?)</yt:videoId>", e)
        titel = re.search(r"<title>(.*?)</title>", e, re.S)
        datum = re.search(r"<published>(.*?)</published>", e)
        if not vid or not titel:
            continue
        t = H.unescape(titel.group(1)).strip()
        aus.append({"id": vid.group(1), "titel": t, "datum": (datum.group(1) if datum else "")[:10],
                    "link": f"https://www.youtube.com/watch?v={vid.group(1)}",
                    "bild": f"https://i.ytimg.com/vi/{vid.group(1)}/mqdefault.jpg", "zahlen": zahlen(t)})
    return aus


def zahlen(text):
    """Kursmarken aus einem Text (z. B. '27.000', '23850') -> [27000.0, ...] (nur 1.000-60.000)."""
    aus = []
    for m in re.findall(r"(?<![\d.,])(\d{1,2}\.\d{3}|\d{4,5})(?:[.,]\d+)?(?![\d])", text or ""):
        try:
            v = float(m.replace(".", ""))
        except ValueError:
            continue
        if 1000 <= v <= 60000 and not 1990 <= v <= 2100:          # Jahreszahlen ausschliessen
            aus.append(v)
    return aus


# ---------------------------------------------------------------------------------------------------- Marken
def marke_daten(index, wert, art, gueltig_bis, video=None, notiz="", quelle="projekt30", jetzt=None):
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    name, richtung = ARTEN[art]
    return {"index": index, "wert": float(wert), "art": art, "art_text": name, "erwartung": richtung,
            "gueltig_bis": str(gueltig_bis)[:10], "quelle": quelle, "video": video, "notiz": (notiz or "")[:300],
            "erstellt": jetzt.isoformat(timespec="seconds"), "regeln": REGELN_VERSION}


def neue_id(log, d):
    n = sum(1 for e in (log or {}).get("eintraege") or [] if e.get("art") == "marke")
    return f"M{n + 1:04d}-{d['index'].lstrip('^')}-{int(d['wert'])}"


def stand(log):
    """-> {id: {"marke", "aktiv", "erreicht", "bewertung"}}"""
    aus = {}
    for e in (log or {}).get("eintraege") or []:
        k = e.get("signal_id")
        if e.get("art") == "marke":
            aus[k] = {"marke": e["daten"], "aktiv": True, "erreicht": None, "bewertung": None}
        elif k in aus:
            if e["art"] == "deaktiviert":
                aus[k]["aktiv"] = False
            elif e["art"] == "erreicht":
                aus[k]["erreicht"] = e["daten"]
            elif e["art"] == "bewertung":
                aus[k]["bewertung"] = e["daten"]
    return aus


def aktiv(log, jetzt, index=None):
    """Aktive, noch gueltige Marken (optional je Index)."""
    heute = jetzt.date().isoformat()
    return {k: v for k, v in stand(log).items() if v["aktiv"] and not v["bewertung"]
            and v["marke"]["gueltig_bis"] >= heute and (index is None or v["marke"]["index"] == index)}


def _nach(kerzen, ab_iso):
    """Kerzen nach dem Eintragen (Kerzenzeit ist Boersenzeit; Vergleich ueber das Datum/Uhrzeit-Praefix)."""
    return [k for k in kerzen if k[0][:16] > ab_iso[:16]]


def pruefen(log, kerzen15, jetzt):
    """Marken gegen abgeschlossene 15-Minuten-Kerzen pruefen. kerzen15: {index: [[iso,o,h,l,c,...], ...]}
    -> neue Log-Eintraege [(art, id, daten)] ("erreicht", "bewertung")."""
    from zoneinfo import ZoneInfo

    import ti_intraday as I
    neu = []
    heute = jetzt.date().isoformat()
    for k, s in stand(log).items():
        m = s["marke"]
        if not s["aktiv"] or s["bewertung"]:
            continue
        kz = kerzen15.get(m["index"]) or []
        tz = ZoneInfo(I.INDIZES.get(m["index"], {}).get("tz", "Europe/Berlin"))
        ab = datetime.datetime.fromisoformat(m["erstellt"]).astimezone(tz).strftime("%Y-%m-%dT%H:%M")
        nach = _nach(kz, ab)
        w = m["wert"]
        if not s["erreicht"]:
            i = next((j for j, x in enumerate(nach) if float(x[3]) <= w <= float(x[2])), None)
            if i is None:
                if m["gueltig_bis"] < heute:
                    neu.append(("bewertung", k, {"zeit": jetzt.isoformat(timespec="seconds"),
                                                 "ergebnis": "nicht erreicht", "regeln": REGELN_VERSION}))
                continue
            er = {"zeit": jetzt.isoformat(timespec="seconds"), "kerze": nach[i][0], "kurs": float(nach[i][4])}
            neu.append(("erreicht", k, er))
            s = dict(s, erreicht=er)
        if m["erwartung"] is None:                                   # Ziel: Erreichen ist das Ergebnis
            neu.append(("bewertung", k, {"zeit": jetzt.isoformat(timespec="seconds"), "ergebnis": "Ziel erreicht",
                                         "regeln": REGELN_VERSION}))
            continue
        start = next((j for j, x in enumerate(nach) if x[0] == s["erreicht"]["kerze"]), None)
        if start is None:
            continue
        fenster = nach[start:start + TAGE * KERZEN_JE_TAG.get(m["index"], 30)]
        ergebnis = None
        for x in fenster:
            hoch, tief = float(x[2]), float(x[3])
            if m["erwartung"] == "long":
                gut, schlecht = hoch >= w * (1 + BEWEGUNG), tief <= w * (1 - BEWEGUNG)
            else:
                gut, schlecht = tief <= w * (1 - BEWEGUNG), hoch >= w * (1 + BEWEGUNG)
            if gut and schlecht:
                ergebnis = "neutral"                                  # beides in einer Kerze: nicht entscheidbar
                break
            if gut or schlecht:
                ergebnis = "gehalten" if gut else "gebrochen"
                break
        if ergebnis is None and len(fenster) >= TAGE * KERZEN_JE_TAG.get(m["index"], 30):
            ergebnis = "neutral"
        if ergebnis:
            neu.append(("bewertung", k, {"zeit": jetzt.isoformat(timespec="seconds"), "ergebnis": ergebnis,
                                         "regeln": REGELN_VERSION}))
    return neu


def bilanz(log):
    """Trefferbilanz je Art: {art_text: {"n", Ergebnisse..., "quote"}} (quote = gehalten / (gehalten + gebrochen))."""
    aus = {}
    for s in stand(log).values():
        b = s["bewertung"]
        if not b:
            continue
        z = aus.setdefault(s["marke"]["art_text"], {"n": 0})
        z["n"] += 1
        z[b["ergebnis"]] = z.get(b["ergebnis"], 0) + 1
    for z in aus.values():
        g, b = z.get("gehalten", 0), z.get("gebrochen", 0)
        z["quote"] = g / (g + b) if g + b else None
    return aus


def nahe(log, index, kurs, jetzt, abstand=0.005):
    """Aktive Marken innerhalb von 0,5 % um den Kurs -> Liste (fuer Hinweise in Trigger-Mails)."""
    if not kurs:
        return []
    return [v["marke"] for v in aktiv(log, jetzt, index).values() if abs(v["marke"]["wert"] / kurs - 1) <= abstand]


def mail_erreicht(eintraege, log, trigger_stand, name_fn):
    """Mail fuer neu erreichte Marken -> (betreff, text) oder None."""
    st_ = stand(log)
    er = [(k, d) for a, k, d in eintraege if a == "erreicht" and k in st_]
    if not er:
        return None
    zeilen = []
    for k, d in er:
        m = st_[k]["marke"]
        idx = (trigger_stand or {}).get(m["index"]) or {}
        eb = " · ".join(f"{e}: {(idx.get('ebenen') or {}).get(e, {}).get('zustand', '–')}"
                        for e in ("5m", "15m", "30m", "60m", "1d"))
        zeilen.append(f"{name_fn(m['index'])}: {m['art_text']} {_de(m['wert'], 0)} erreicht (Kurs {_de(d['kurs'])}, "
                      f"Kerze {d['kerze'].replace('T', ' ')})"
                      + (f" – erwartet: {'Anstieg' if m['erwartung'] == 'long' else 'Rücklauf'}" if m["erwartung"]
                         else "")
                      + f"\n  Quelle: {QUELLEN.get(m['quelle'], {}).get('name', m['quelle'])}"
                      + (f" – {m['video']}" if m.get("video") else "")
                      + (f" · Notiz: {m['notiz']}" if m.get("notiz") else "")
                      + f"\n  Unsere Trigger jetzt: {eb}")
    b = bilanz(log)
    bil = "; ".join(f"{a}: {z.get('gehalten', 0)} gehalten / {z.get('gebrochen', 0)} gebrochen"
                    for a, z in b.items() if a != "Ziel") or "noch keine abgeschlossenen Marken"
    n = len(er)
    betreff = "[MOB-Marke erreicht] " + "; ".join(
        f"{name_fn(st_[k]['marke']['index'])} {_de(st_[k]['marke']['wert'], 0)}" for k, _ in er[:3])
    text = ("Eingetragene Marke(n) erreicht:\n\n- " + "\n- ".join(zeilen) + f"\n\nBisherige Bilanz der Marken "
            f"({REGELN_VERSION}): {bil}.\nOb die Marke hält, bewertet ASIO in den nächsten 3 Handelstagen "
            "(±0,5 %).\n\nKeine Anlageberatung. Es werden keine Orders ausgeführt.")
    return betreff + ("" if n <= 3 else f" (+{n - 3})"), text
