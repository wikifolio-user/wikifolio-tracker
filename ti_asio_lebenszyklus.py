"""ASIO Etappe 3 - Lebenszyklus der Signalmuster (Index · Ebene · Richtung) und Steuerung der Mails.

Lebenszyklus-Regeln v1 (festgelegt 2026-11-30; Aenderungen nur als neue Version), auf unabhaengigen Faellen
(ti_asio_analyse, Regeln v1, ohne Kosten):
  gesperrt        Durchschnitt je Signal signifikant negativ (t <= -1,96, mind. 30 unabhaengige Faelle)
                  oder Qualitaet verschlechtert UND juengster Durchschnitt < 0
  verschlechtert  Qualitaet der letzten 2 Jahre signifikant schlechter als davor
  auffaellig      mind. 30 unabhaengige Faelle, Durchschnitt <= 0 (nicht signifikant)
  validiert       nach Korrektur fuer Mehrfachtests belegt positiv (Benjamini-Hochberg)
  in Validierung  mind. 30 unabhaengige Faelle, Durchschnitt > 0, noch nicht belegt
  in Beobachtung  10-29 unabhaengige Faelle
  neu             weniger als 10
Zusaetzlich "eingeschraenkt: nur mit dem Trend", wenn "gegen den Trend" ueber alle Muster eine systematische
Fehlerursache ist (ti_asio_analyse.ursachen) UND im Muster selbst die Signale gegen den Trend im Schnitt schlechter
waren als die mit dem Trend und hoechstens 0 brachten (mind. 15 Faelle je Seite).

Wirkung:
  gesperrt        keine Mail mehr; das Muster wird weiter protokolliert und im Schatten bewertet (Erholung sichtbar)
  eingeschraenkt  Mail nur, wenn das Signal mit dem Trend laeuft (Long ueber / Short unter der SMA 200)
  verschlechtert, auffaellig: Mail mit Warnhinweis; uebrige Stati nur Information.

Freigaberegeln (vom Nutzer festgelegt): ABSTUFEN, EINSCHRAENKEN und SPERREN erfolgen automatisch. Alles, was wieder
mehr Mails erlaubt (Entsperren, Einschraenkung aufheben), wird nur VORGESCHLAGEN und erst nach Freigabe wirksam.
Der Nutzer kann eine automatische Sperre/Einschraenkung zuruecknehmen; sie wird dann erst nach mindestens 10 weiteren
unabhaengigen Faellen neu geprueft. Jede Aenderung, jeder Vorschlag, jede Freigabe und Ruecknahme steht im
Aenderungslog (append-only, Hash-Kette) mit Kennzahlen und dem vorherigen Zustand (Wiederherstellungspunkt).
"""
import datetime

import ti_asio_analyse as X
import ti_signale as SIG

PFAD = "state/ti/asio_status.json"
LOG_PFAD = "state/ti/asio_aenderungen.json"
REGELN_VERSION = "v1"
STATUS = ["gesperrt", "verschlechtert", "auffällig", "neu", "in Beobachtung", "in Validierung", "validiert"]
STATUS_ICON = {"gesperrt": "⛔ gesperrt", "verschlechtert": "📉 verschlechtert", "auffällig": "⚠️ auffällig",
               "neu": "🆕 neu", "in Beobachtung": "👁 in Beobachtung", "in Validierung": "🔬 in Validierung",
               "validiert": "✅ validiert"}
TREND_MIN = 15
RUECKNAHME_FAELLE = 10


def schluessel(sym, eb, r):
    return f"{sym}|{eb}|{r}"


def _teile(k):
    return tuple(k.split("|"))


def _snap(z):
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in z.items()
            if k in ("n", "n_eff", "quote", "fehlquote", "mittel", "t", "p", "pf", "serie", "bewertung")} | {
        "drift": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in (z.get("drift") or {}).items()}}


# ---------------------------------------------------------------------------------------------------- Bewerten
def bewerten(faelle):
    """-> {schluessel: {"status", "nur_mit_trend", "grund", "kennzahlen"}} fuer alle Grundmuster."""
    zeilen = X.gruppen(faelle, "grund")
    trend_sys = any(u["merkmal"] == "gegen_trend" and u["systematisch"] for u in X.ursachen(faelle))
    eff = [f for f in X.cluster_markieren(faelle) if f.get("erster") and f.get("netto") is not None]
    aus = {}
    for z in zeilen:
        sym, eb, r = z["gruppe"]
        d = z.get("drift") or {}
        n = z["n_eff"]
        if n >= X.MIN_N and z["mittel"] < 0 and z.get("t", 0) <= -1.96:
            st, gr = "gesperrt", f"Ø {z['mittel'] * 100:+.3f} % je Signal, signifikant negativ (t = {z['t']:.2f})"
        elif d.get("status") == "verschlechtert" and (d.get("mittel_neu") or 0) < 0:
            st, gr = "gesperrt", (f"Qualität verschlechtert: Ø {d['mittel_alt'] * 100:+.3f} % → "
                                  f"{d['mittel_neu'] * 100:+.3f} % (letzte 2 Jahre, p = {d['p']:.3f})")
        elif d.get("status") == "verschlechtert":
            st, gr = "verschlechtert", f"letzte 2 Jahre schlechter als davor (p = {d['p']:.3f})"
        elif n >= X.MIN_N and z["mittel"] <= 0:
            st, gr = "auffällig", f"Ø {z['mittel'] * 100:+.3f} % je Signal bei {n} unabhängigen Fällen"
        elif z["bewertung"] == "belegt positiv":
            st, gr = "validiert", "nach Korrektur für Mehrfachtests belegt im Plus"
        elif n >= X.MIN_N:
            st, gr = "in Validierung", f"Ø {z['mittel'] * 100:+.3f} %, noch nicht belegt (p = {z['p']:.3f})"
        elif n >= 10:
            st, gr = "in Beobachtung", f"{n} unabhängige Fälle"
        else:
            st, gr = "neu", f"{n} unabhängige Fälle"
        nur_trend, trend_gr = False, None
        if trend_sys:
            teil = [f for f in eff if (f["index"], f["ebene"], f["richtung"]) == (sym, eb, r) and f.get("trend")]
            gegen = [f["netto"] for f in teil if (r == "long") == (f["trend"] == "unter SMA 200")]
            mit = [f["netto"] for f in teil if (r == "long") != (f["trend"] == "unter SMA 200")]
            if len(gegen) >= TREND_MIN and len(mit) >= TREND_MIN:
                mg, mm = sum(gegen) / len(gegen), sum(mit) / len(mit)
                if mg <= 0 and mg < mm:
                    nur_trend = True
                    trend_gr = (f"gegen den Trend Ø {mg * 100:+.3f} % ({len(gegen)} Fälle), mit dem Trend "
                                f"Ø {mm * 100:+.3f} % ({len(mit)})")
        aus[schluessel(sym, eb, r)] = {"status": st, "grund": gr, "nur_mit_trend": nur_trend, "trend_grund": trend_gr,
                                       "kennzahlen": _snap(z)}
    return aus


# ---------------------------------------------------------------------------------------------------- Abgleich
def leer():
    return {"version": REGELN_VERSION, "stand": None, "muster": {}, "vorschlaege": {}, "ruecknahmen": {}}


def abgleichen(state, bewertung, jetzt):
    """Neue Bewertung gegen den gespeicherten Zustand -> (neuer_state, log_eintraege [(art, id, daten)]).
    Abstufen/Einschraenken/Sperren automatisch, Lockern nur als Vorschlag."""
    st = dict(leer(), **(state or {}))
    st["muster"], st["vorschlaege"], st["ruecknahmen"] = (dict(st.get("muster") or {}),
                                                          dict(st.get("vorschlaege") or {}),
                                                          dict(st.get("ruecknahmen") or {}))
    zeit = jetzt.isoformat(timespec="seconds")
    log = []
    for k, neu in bewertung.items():
        alt = st["muster"].get(k)
        rn = st["ruecknahmen"].get(k)
        if rn and neu["kennzahlen"].get("n_eff", 0) >= rn.get("bis_n_eff", 0):
            st["ruecknahmen"].pop(k)
            rn = None
        ziel = dict(neu)
        if rn:                                       # Nutzer hat zurueckgenommen: Sperre/Einschraenkung ruht
            if ziel["status"] == "gesperrt":
                ziel["status"], ziel["grund"] = "auffällig", "Sperre vom Nutzer zurückgenommen – " + neu["grund"]
            if ziel["nur_mit_trend"] and rn.get("trend"):
                ziel["nur_mit_trend"] = False
        if alt is None:
            st["muster"][k] = dict(ziel, seit=zeit, automatisch=True)
            log.append(("status", k, {"zeit": zeit, "von": None, "zu": ziel["status"], "nur_mit_trend":
                                      ziel["nur_mit_trend"], "grund": ziel["grund"], "trend_grund": ziel["trend_grund"],
                                      "kennzahlen": ziel["kennzahlen"], "automatisch": True,
                                      "wiederherstellung": None, "regeln": REGELN_VERSION}))
            continue
        lockern = ((alt["status"] == "gesperrt" and ziel["status"] != "gesperrt")
                   or (alt.get("nur_mit_trend") and not ziel["nur_mit_trend"]))
        if lockern:
            vor = {"status": ziel["status"], "nur_mit_trend": ziel["nur_mit_trend"], "grund": ziel["grund"],
                   "kennzahlen": ziel["kennzahlen"]}
            if (st["vorschlaege"].get(k) or {}).get("status") != vor["status"] or \
                    (st["vorschlaege"].get(k) or {}).get("nur_mit_trend") != vor["nur_mit_trend"]:
                st["vorschlaege"][k] = dict(vor, seit=zeit)
                log.append(("vorschlag", k, dict(vor, zeit=zeit, von=alt["status"], regeln=REGELN_VERSION,
                                                 text="Lockerung – wirksam erst nach Freigabe")))
            # bis zur Freigabe bleibt die Sperre/Einschraenkung; nur die Kennzahlen werden aktualisiert
            st["muster"][k] = dict(alt, kennzahlen=ziel["kennzahlen"])
            if alt["status"] != "gesperrt" and ziel["status"] != alt["status"]:
                st["muster"][k].update(status=ziel["status"], grund=ziel["grund"], seit=zeit)
            continue
        st["vorschlaege"].pop(k, None)
        if alt["status"] != ziel["status"] or bool(alt.get("nur_mit_trend")) != ziel["nur_mit_trend"]:
            log.append(("status", k, {"zeit": zeit, "von": alt["status"], "zu": ziel["status"],
                                      "nur_mit_trend": ziel["nur_mit_trend"], "grund": ziel["grund"],
                                      "trend_grund": ziel["trend_grund"], "kennzahlen": ziel["kennzahlen"],
                                      "automatisch": True, "wiederherstellung": alt, "regeln": REGELN_VERSION}))
            st["muster"][k] = dict(ziel, seit=zeit, automatisch=True)
        else:
            st["muster"][k] = dict(alt, kennzahlen=ziel["kennzahlen"], grund=ziel["grund"],
                                   trend_grund=ziel["trend_grund"])
    st["stand"] = zeit
    return st, log


def freigeben(state, k, jetzt, wer="Nutzer"):
    """Vorschlag (Lockerung) freigeben -> (state, log)."""
    st = dict(leer(), **(state or {}))
    v = (st.get("vorschlaege") or {}).get(k)
    if not v:
        return st, []
    alt = (st.get("muster") or {}).get(k)
    zeit = jetzt.isoformat(timespec="seconds")
    st["muster"] = dict(st["muster"])
    st["muster"][k] = {"status": v["status"], "nur_mit_trend": v["nur_mit_trend"], "grund": v["grund"],
                       "kennzahlen": v["kennzahlen"], "seit": zeit, "automatisch": False, "trend_grund": None}
    st["vorschlaege"] = {a: b for a, b in st["vorschlaege"].items() if a != k}
    return st, [("freigabe", k, {"zeit": zeit, "von": (alt or {}).get("status"), "zu": v["status"],
                                 "nur_mit_trend": v["nur_mit_trend"], "wer": wer, "wiederherstellung": alt})]


def ablehnen(state, k, jetzt, wer="Nutzer"):
    st = dict(leer(), **(state or {}))
    v = (st.get("vorschlaege") or {}).get(k)
    if not v:
        return st, []
    st["vorschlaege"] = {a: b for a, b in st["vorschlaege"].items() if a != k}
    return st, [("ablehnung", k, {"zeit": jetzt.isoformat(timespec="seconds"), "vorschlag": v, "wer": wer})]


def zuruecknehmen(state, k, jetzt, wer="Nutzer"):
    """Automatische Sperre/Einschraenkung zuruecknehmen (Rollback). Neue Pruefung erst nach 10 weiteren Faellen."""
    st = dict(leer(), **(state or {}))
    alt = (st.get("muster") or {}).get(k)
    if not alt or (alt["status"] != "gesperrt" and not alt.get("nur_mit_trend")):
        return st, []
    zeit = jetzt.isoformat(timespec="seconds")
    n = (alt.get("kennzahlen") or {}).get("n_eff", 0)
    st["ruecknahmen"] = dict(st.get("ruecknahmen") or {})
    st["ruecknahmen"][k] = {"zeit": zeit, "bis_n_eff": n + RUECKNAHME_FAELLE, "trend": bool(alt.get("nur_mit_trend")),
                            "wer": wer}
    st["muster"] = dict(st["muster"])
    st["muster"][k] = dict(alt, status="auffällig" if alt["status"] == "gesperrt" else alt["status"],
                           nur_mit_trend=False, seit=zeit, automatisch=False,
                           grund="vom Nutzer zurückgenommen – " + (alt.get("grund") or ""))
    st["vorschlaege"] = {a: b for a, b in (st.get("vorschlaege") or {}).items() if a != k}
    return st, [("ruecknahme", k, {"zeit": zeit, "von": alt["status"], "zu": st["muster"][k]["status"],
                                   "bis_n_eff": n + RUECKNAHME_FAELLE, "wer": wer, "wiederherstellung": alt})]


# ---------------------------------------------------------------------------------------------------- Wirkung
def erlaubt(state, sym, eb, r, trend=None):
    """Darf eine Mail fuer diesen Trigger raus? -> (ok, grund, hinweis)"""
    m = ((state or {}).get("muster") or {}).get(schluessel(sym, eb, r))
    if not m:
        return True, None, None
    if m["status"] == "gesperrt":
        return False, f"Muster gesperrt (ASIO): {m.get('grund')}", None
    if m.get("nur_mit_trend"):
        mit = trend is not None and ((r == "long") == (trend == "über SMA 200"))
        if not mit:
            return False, "eingeschränkt (ASIO): nur mit dem Trend – Signal läuft gegen den Trend", None
    hinweis = {"verschlechtert": "⚠️ Qualität verschlechtert", "auffällig": "⚠️ Muster auffällig"}.get(m["status"])
    return True, None, hinweis


def log_anhaengen(log, eintraege, zeit=None):
    return SIG.anhaengen(log, eintraege, zeit) if eintraege else log


def warn_mail(eintraege, name_fn):
    """Kritische Warnungen (Sperre, Einschraenkung, Vorschlag) -> (betreff, text) oder None."""
    krit = [(a, k, d) for a, k, d in eintraege
            if (a == "status" and (d.get("zu") == "gesperrt" or d.get("nur_mit_trend"))) or a == "vorschlag"]
    if not krit:
        return None
    zeilen = []
    for a, k, d in krit:
        n = name_fn(k)
        if a == "vorschlag":
            zeilen.append(f"FREIGABE NÖTIG – {n}: Lockerung auf „{d['status']}“"
                          + ("" if d["nur_mit_trend"] else ", ohne Trend-Einschränkung") + f". {d.get('grund')}")
        elif d.get("zu") == "gesperrt":
            zeilen.append(f"GESPERRT – {n}: {d.get('grund')}. Es gehen keine Mails mehr für dieses Muster raus; "
                          "es wird weiter beobachtet.")
        else:
            zeilen.append(f"EINGESCHRÄNKT – {n}: Mails nur noch mit dem Trend. {d.get('trend_grund')}")
    sperr = sum(1 for a, _, d in krit if a == "status" and d.get("zu") == "gesperrt")
    vor = sum(1 for a, _, _ in krit if a == "vorschlag")
    betreff = "[ASIO] " + ", ".join(x for x in (f"{sperr} Muster gesperrt" if sperr else "",
                                                 f"{len(krit) - sperr - vor} eingeschränkt" if len(krit) - sperr - vor
                                                 else "", f"{vor} Freigabe(n) nötig" if vor else "") if x)
    text = ("ASIO hat die Qualität der Signalmuster neu bewertet (Lebenszyklus-Regeln v1):\n\n- " + "\n- ".join(zeilen)
            + "\n\nSperren und Einschränkungen wirken sofort (automatisch freigegeben). Lockerungen wirken erst nach "
              "deiner Freigabe in der App (Trading Intelligence → Signal-Qualität → Lebenszyklus). Jede Änderung lässt "
              "sich dort zurücknehmen.\n\nKeine Anlageberatung. Es werden keine Orders ausgeführt.")
    return betreff, text
