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
VIDEO_PFAD = "state/ti/extern_videos.json"          # Kanal-Agent: bereits gemeldete Videos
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


# ---------------------------------------------------------------------------------------------------- Kanal-Agent
def ist_analyse(titel):
    """Wochen-/Marktanalyse zu DAX/USA (nicht z. B. Einzelaktien-Videos)."""
    t = (titel or "").lower()
    return "analyse" in t and ("dax" in t or "usa" in t or "nasdaq" in t)


def kanal_pruefen(get, gesehen, jetzt, quelle="projekt30"):
    """Kanal-Agent: neue Videos seit dem letzten Lauf -> (neue Videos, aktualisierter Zustand).
    Erster Lauf: alle vorhandenen Videos gelten als bekannt (keine Mail-Flut)."""
    v = videos(get, quelle, n=15)
    zust = dict(gesehen or {})
    bekannt = set(zust.get("ids") or [])
    neu = [] if not zust.get("ids") and not zust.get("init") else [x for x in v if x["id"] not in bekannt]
    if v:
        zust["ids"] = sorted(bekannt | {x["id"] for x in v})[-200:]
        zust["init"] = True
    zust["letzte_pruefung"] = jetzt.isoformat(timespec="seconds")
    zust["abruf_ok"] = bool(v)
    return neu, zust


def ablauf_durch_neues_video(log, video, jetzt, quelle="projekt30"):
    """Neues Analysevideo ersetzt den alten Ausblick: noch nicht erreichte Marken frueherer Videos derselben Quelle
    laufen ab (Eintrag "deaktiviert" mit Grund). Bereits erreichte Marken werden weiter bewertet."""
    aus = []
    for k, s in stand(log).items():
        m = s["marke"]
        if (s["aktiv"] and not s["erreicht"] and not s["bewertung"] and m.get("quelle") == quelle
                and m["erstellt"][:10] < video["datum"]):
            aus.append(("deaktiviert", k, {"zeit": jetzt.isoformat(timespec="seconds"),
                                           "grund": f"neues Analysevideo vom {video['datum']}"}))
    return aus


def schnell_link(app_url, video):
    """Direktlink in die App: Formular mit Video und Zahlen aus dem Titel vorausgefuellt."""
    from urllib.parse import urlencode
    p = {"ansicht": "trading", "extern_video": video["id"]}
    if video.get("zahlen"):
        p["extern_marken"] = ",".join(str(int(z)) for z in video["zahlen"][:6])
    return f"{app_url}/?{urlencode(p)}"


def mail_neues_video(neu, app_url, abgelaufen=0):
    """Mail fuer neue Analysevideos -> (betreff, text) oder None"""
    an = [v for v in neu if ist_analyse(v["titel"])]
    if not an:
        return None
    zeilen = []
    for v in an:
        zeilen.append(f"{v['titel']} ({v['datum']})\n  Video: {v['link']}\n  Marken eintragen: {schnell_link(app_url, v)}"
                      + (f"\n  Zahlen im Titel (Vorschlag): {', '.join(_de(z, 0) for z in v['zahlen'])}"
                         if v["zahlen"] else ""))
    text = ("Neue Analyse von projekt30.de:\n\n- " + "\n- ".join(zeilen)
            + "\n\nDie MOB-Marken stehen im Video. Über den Link öffnet sich das Eintragsformular in der App mit "
              "Video (und ggf. Zahlen aus dem Titel) vorausgefüllt. Sobald der Kurs eine eingetragene Marke erreicht, "
              "kommt eine Mail; ASIO bewertet danach, ob sie hält."
            + (f"\n\n{abgelaufen} noch nicht erreichte Marke(n) des vorherigen Videos sind abgelaufen." if abgelaufen
               else "") + "\n\nKeine Anlageberatung. Es werden keine Orders ausgeführt.")
    return f"[projekt30] Neue Analyse: {an[0]['titel'][:90]}", text


def bilanz_je_video(log):
    """Trefferbilanz je Video (Titel) -> {video: {ergebnis: anzahl, "n"}}"""
    aus = {}
    for s in stand(log).values():
        if not s["bewertung"]:
            continue
        z = aus.setdefault(s["marke"].get("video") or "ohne Video", {"n": 0})
        z["n"] += 1
        z[s["bewertung"]["ergebnis"]] = z.get(s["bewertung"]["ergebnis"], 0) + 1
    return aus


# ---------------------------------------------------------------------------------------------------- MOB-Bezug
PASSEND = {"long": {"unterstuetzung", "long"}, "short": {"widerstand", "short"}}
MOB_ABSTAND = 0.005                                   # 0,5 % um den Kurs
MOB_ERREICHT_STD = 2                                  # oder Marke in den letzten 2 Stunden erreicht


def mob_bezug(log, index, richtung, kurs, jetzt):
    """Bezug eines BUY/SHORT-Triggers zu aktiven MOB-Marken -> dict oder None:
    {"bezug": "bestätigt"|"gegen", "id", "wert", "art_text", "abstand", "grund"}.
    bestaetigt: Marke passt zur Richtung (BUY an Unterstuetzung/Long-Marke, SHORT an Widerstand/Short-Marke) und
    liegt hoechstens 0,5 % vom Kurs entfernt oder wurde in den letzten 2 Stunden erreicht.
    gegen: entgegengesetzte Marke in derselben Naehe (z. B. BUY direkt unter einem Widerstand)."""
    if not kurs:
        return None
    gegen_arten = PASSEND["short" if richtung == "long" else "long"]
    kand = []
    for k, v in aktiv(log, jetzt, index).items():
        m = v["marke"]
        if m["art"] == "ziel":
            continue
        abstand = m["wert"] / kurs - 1
        nah = abs(abstand) <= MOB_ABSTAND
        er = v.get("erreicht")
        if er and not nah:
            try:
                t = datetime.datetime.fromisoformat(er["zeit"])
                nah = (jetzt - t).total_seconds() <= MOB_ERREICHT_STD * 3600
            except (KeyError, ValueError):
                pass
        if not nah:
            continue
        art = "bestätigt" if m["art"] in PASSEND[richtung] else "gegen" if m["art"] in gegen_arten else None
        if art:
            kand.append((0 if art == "bestätigt" else 1, abs(abstand), k, m, abstand, art, bool(er)))
    if not kand:
        return None
    _, _, k, m, abstand, art, er = min(kand)
    grund = (f"{m['art_text']} {_de(m['wert'], 0)} (" + f"{abstand * 100:+.2f} %".replace(".", ",") + ")"
             + (" – kürzlich erreicht" if er else "") + f" · Quelle {QUELLEN.get(m['quelle'], {}).get('name', '')}")
    return {"bezug": art, "id": k, "wert": m["wert"], "art_text": m["art_text"], "abstand": round(abstand, 5),
            "grund": grund}
