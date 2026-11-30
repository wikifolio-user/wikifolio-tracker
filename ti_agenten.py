"""Trading Intelligence - die acht Agenten als getrennte Module und ein Scan-Durchlauf (ohne Streamlit).

  1 Market Scanner        welche Werte haben am letzten abgeschlossenen Tag ein Setup?
  2 Technical Analyst     Setups, Marktphase, Indikatoren, Marken (ti_technik)
  3 Historical Intelligence  vergleichbare Lagen und ihre tatsaechliche Entwicklung (ti_historie)
  4 Macro & News Analyst  Schlagzeilen zum Wert (RSS des Dashboards), US-Marktstimmung (CNN Fear & Greed, VIX);
                          Quartalszahlen-Termine und Wirtschaftskalender sind NICHT angebunden (keine frei
                          zugaengliche verlaessliche Quelle) - das steht als offener Risikofaktor im Ergebnis
  5 Risk Manager          Verlust bis Stop, CRV, Volatilitaet, Kursluecken, Short-Risiken; Vetorecht
  6 Independent Auditor   sucht Gruende, warum das Signal falsch sein koennte (Daten, Berechnung, Widersprueche,
                          Validierung, Look-Ahead, unbegruendete Quoten, fehlende Risiken, Kursziele)
  7 Chief Trading Intelligence  fuehrt zusammen, beachtet Vetos, entscheidet Stufe und ob eine E-Mail faellig waere
  8 System Supervisor     protokolliert jeden Agenten (Status, Dauer, Fehler) und die Datenquellen
Es werden keine Orders ausgefuehrt. E-Mails versendet erst Etappe 3; hier steht nur, ob eine faellig waere.
"""
import datetime
import math
import re
import time

import numpy as np

import ti_backtest as B
import ti_daten as TD
import ti_historie as H
import ti_kalibrierung as KAL
import ti_kombi as KOMBI
import ti_score as S
import ti_signale as SIG
import ti_technik as T

AGENTEN = [("scanner", "Market Scanner"), ("technik", "Technical Analyst"), ("historie", "Historical Intelligence"),
           ("makro", "Macro & News Analyst"), ("risiko", "Risk Manager"), ("auditor", "Independent Auditor"),
           ("chief", "Chief Trading Intelligence"), ("supervisor", "System Supervisor")]
EINSTELLUNGEN = {"score": 85, "crv": 3.0, "bestaetigungen": 2, "fruehwarnung_score": 75, "beobachtung_score": 60,
                 "max_risiko_pct": {"aktie": 0.12, "etf": 0.10, "index": 0.08, "krypto": 0.20, "rohstoff": 0.12,
                                    "devisen": 0.04},
                 "min_crv_veto": 1.5, "scan_minuten": 15,
                 # Universum: "indizes" = nur ausgewaehlte Indizes bekommen Signale (alle vier werden fuer Vergleiche
                 # und relative Staerke geladen), "alle" = Dashboard-Werte, Indizes und Standardliste
                 "universum": "indizes", "indizes": ["^NDX", "^GDAXI"], "mail_fruehwarnung": True, "mail_einstieg": True,
                 "mail_invalidierung": True, "mail_ausstieg": True,
                 # Evidenz-Gate: Einstiegs-/Fruehwarn-Mails nur bei Evidenzstufe A (historisch geprueft)
                 "evidenz_gate": True,
                 # Mails ab dieser Evidenzstufe (A = gesichert, B = im Durchschnitt im Plus, nicht gesichert);
                 # Handelskosten je Trade fuer die Bewertung (0 = keine Kosten)
                 "evidenz_min": "C", "kosten_tag": 0.0, "kosten_intraday": 0.0}
STUFEN = {"kein": "Kein relevantes Signal", "beobachtung": "Beobachtung (Watchlist)", "fruehwarnung": "Frühwarnung",
          "einstieg": "Einstiegsalarm"}


def _f(x, n=4):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if math.isfinite(x) else None


# ---------------------------------------------------------------------------------------------------- 1 Scanner
def scanner(vorbereitet):
    """-> [(w, i, {"long": [...], "short": [...]})] fuer den letzten abgeschlossenen Tag jedes Werts."""
    aus = []
    for w in vorbereitet:
        i = w["ind"]["n"] - 1
        aus.append((w, i, {r: T.aktiv(w["s"], i, r) for r in ("long", "short")}))
    return aus


# ---------------------------------------------------------------------------------------------------- 2 Technik
def marktphase(ind, i):
    c, s50, s200 = ind["c"][i], ind["sma50"][i], ind["sma200"][i]
    if np.isnan(s200) or i < 20:
        return "unbekannt"
    steigt = s200 > ind["sma200"][i - 20]
    if c > s200 and s50 > s200:
        return "Aufwärtstrend" if steigt else "Aufwärtstrend (Linie flach)"
    if c < s200 and s50 < s200:
        return "Abwärtstrend" if not steigt else "Abwärtstrend (Linie noch steigend)"
    if c > s200 >= s50:
        return "Erholung"
    return "Korrektur"


def technik(w, i):
    ind = w["ind"]
    return {"marktphase": marktphase(ind, i), "kurs": _f(ind["c"][i]), "datum": ind["datum"][i],
            "rsi": _f(ind["rsi"][i], 1), "sma50": _f(ind["sma50"][i]), "sma200": _f(ind["sma200"][i]),
            "atr": _f(ind["atr"][i]), "abstand_sma200": _f(ind["c"][i] / ind["sma200"][i] - 1),
            "support": _f(ind["support"][i]), "widerstand": _f(ind["widerstand"][i]),
            "z_r20": _f(ind["z_r20"][i], 2), "hat_volumen": bool(ind["hat_volumen"])}


# ---------------------------------------------------------------------------------------------------- 4 Makro
def _woerter(name, symbol):
    teile = [t for t in re.split(r"[^A-Za-zÄÖÜäöüß0-9]+", str(name or "")) if len(t) >= 4]
    stop = {"INC", "CORP", "HOLDING", "GROUP", "UCITS", "ETF", "ACC", "DIST", "MSCI", "WORLD", "ISHARES", "VANECK",
            "SPDR", "INVESCO", "AMUNDI", "XTRACKERS", "SHARES", "FUND", "NAMEN", "AKTIE", "INH", "Aktien"}
    w = {t for t in teile if t.upper() not in stop}
    if symbol and not symbol.startswith("^") and "=" not in symbol:
        w.add(symbol.split(".")[0].split("-")[0])
    return w


def makro(w, nachrichten, stimmung):
    """Schlagzeilen, die den Wert nennen, und US-Marktstimmung. -> dict"""
    woerter = _woerter(w["u"].get("name"), w["u"].get("symbol"))
    treffer = []
    for n in nachrichten or []:
        titel = str(n.get("titel") or "")
        if any(re.search(rf"\b{re.escape(x)}\b", titel, re.IGNORECASE) for x in woerter):
            treffer.append({"titel": titel, "quelle": n.get("quelle"), "zeit": n.get("zeit"), "link": n.get("link")})
    hinweise = ["Quartalszahlen-Termine nicht angebunden (keine frei zugängliche verlässliche Quelle)",
                "Wirtschaftskalender (Zinsentscheide, Konjunkturdaten) nicht angebunden"]
    return {"meldungen": treffer[:5], "stimmung": stimmung or {}, "offene_risiken": hinweise}


def stimmung_aus(ohlc_markt, sentiment):
    """US-Marktstimmung aus vorhandenen Dashboard-Daten (CNN Fear & Greed, VIX-Perzentil) -> dict oder {}."""
    aus = {}
    try:
        import antizyklisch as AZ
        fv, _ = AZ.fg_verlauf(sentiment)
        if fv:
            aus["fear_greed"], aus["fear_greed_datum"] = fv[-1][1], fv[-1][0].isoformat()
        vr = AZ.vix_reihe(AZ.kerzen(ohlc_markt, AZ.VIX, "NYSE"))
        if vr:
            aus["vix"], aus["vix_perzentil"] = vr[-1]["schluss"], vr[-1]["perzentil"]
            aus["vix_richtung"] = AZ.richtung(vr[-1]["aend5"])
    except Exception:
        return aus
    return aus


# ---------------------------------------------------------------------------------------------------- 5 Risiko
def risiko(w, i, richtung, mk, hist, einst):
    ind, klasse = w["ind"], w["u"]["klasse"]
    gruende, faktoren = [], []
    if not mk:
        return {"veto": True, "gruende": ["keine sinnvollen Marken (Stop/Ziele) bestimmbar"], "faktoren": []}
    grenze = einst["max_risiko_pct"].get(klasse, 0.12)
    if mk["risiko_pct"] > grenze:
        gruende.append(f"Verlust bis Stop {mk['risiko_pct'] * 100:.1f} % > {grenze * 100:.0f} %")
    if mk["crv_haupt"] < einst["min_crv_veto"]:
        gruende.append(f"Chance-Risiko {mk['crv_haupt']:.1f} < {einst['min_crv_veto']:.1f}")
    if not w["p"].get("ok", True):
        gruende.append("Daten nicht aktuell oder fehlerhaft")
    liq_ok, umsatz = TD.liquiditaet(w["e"]["kerzen"], klasse)
    if not liq_ok:
        gruende.append("zu geringe Liquidität")
    # Kursluecken: 95-%-Quantil der Eroeffnungsluecken des letzten Jahres im Verhaeltnis zum Risiko
    o, c = ind["o"], ind["c"]
    lu = np.abs(o[max(1, i - 250):i + 1] / c[max(0, i - 251):i] - 1)
    gap95 = float(np.percentile(lu, 95)) if len(lu) > 20 else None
    if gap95 and gap95 > 0.5 * mk["risiko_pct"]:
        faktoren.append(f"Kurslücken bis {gap95 * 100:.1f} % (95 %) – Stop kann deutlich überspringen werden")
    vola = float(np.nanstd(np.diff(np.log(c[max(0, i - 60):i + 1])))) * math.sqrt(252) if i > 60 else None
    if richtung == "short":
        r20 = ind["r20"][i]
        if not np.isnan(r20) and r20 > 0.25:
            faktoren.append(f"Short-Squeeze-Risiko: +{r20 * 100:.0f} % in 20 Tagen")
        faktoren.append("Short: theoretisch unbegrenzter Verlust; Leihgebühren und Finanzierungskosten nicht bekannt "
                        "(keine Datenquelle angebunden)")
        if klasse == "aktie" and not np.isnan(r20) and r20 > 0.4:
            gruende.append("extremes Squeeze-Risiko (Anstieg > 40 % in 20 Tagen)")
    st = (hist or {}).get(20)
    if st and st.get("verlust_p10") is not None:
        faktoren.append(f"Historisch ungünstigste 10 %: Zwischenverlust {st['verlust_p10'] * 100:.1f} % in 20 Tagen")
    return {"veto": bool(gruende), "gruende": gruende, "faktoren": faktoren, "verlust_pct": _f(mk["risiko_pct"]),
            "crv": _f(mk["crv_haupt"], 2), "gap95": _f(gap95), "vola_jahr": _f(vola), "liquide": liq_ok,
            "umsatz": _f(umsatz, 0)}


# ---------------------------------------------------------------------------------------------------- 6 Auditor
def auditor(w, i, richtung, bew, mk, hist, modell, jetzt):
    ind = w["ind"]
    einw, krit = [], []
    p = w["p"]
    if not p.get("ok", True):
        krit.append("Datenqualität: " + "; ".join(p.get("gruende") or ["nicht geprüft"]))
    letzte = datetime.date.fromisoformat(ind["datum"][i])
    if letzte > jetzt.date():
        krit.append("Kerze liegt in der Zukunft – Datenfehler")
    werte = [ind["c"][i], ind["atr"][i], ind["sma200"][i], ind["rsi"][i]]
    if any(x is None or not math.isfinite(float(x)) for x in werte):
        krit.append("Indikator nicht berechenbar (fehlende Historie)")
    if mk:
        lang = richtung == "long"
        if (lang and not mk["stop"] < mk["einstieg"]) or (not lang and not mk["stop"] > mk["einstieg"]):
            krit.append("Stop liegt auf der falschen Seite des Einstiegs")
        z = mk["ziele"]
        if any((lang and x <= mk["einstieg"]) or (not lang and x >= mk["einstieg"]) for x in z):
            krit.append("Kursziel auf der falschen Seite des Einstiegs")
        if any((lang and b <= a) or (not lang and b >= a) for a, b in zip(z, z[1:])):
            krit.append("Kursziele nicht geordnet")
        if "historische Spanne" in mk.get("ziel_quelle", []):
            einw.append("Ein Teil der Kursziele stammt aus der historischen Spanne, nicht aus Chartmarken")
    st = (hist or {}).get(20)
    if not st or st.get("quote") is None:
        einw.append("Keine ausreichende historische Vergleichsbasis – keine Trefferquote angeben")
    elif st["ki"][0] is not None and st["ki"][0] <= st["basis_quote"]:
        einw.append(f"Historische Trefferquote ({st['quote'] * 100:.0f} %) nicht sicher über der Basis "
                    f"({st['basis_quote'] * 100:.0f} %) – Unterschied kann Zufall sein")
    if bew.get("widerspruch"):
        einw.append("Long und Short gleichzeitig ausgeprägt – widersprüchliche Lage")
    teil = (modell or {}).get(richtung)
    validiert = bool(((modell or {}).get("validiert") or {}).get(richtung))
    if not validiert:
        krit.append(f"Score-Modell für {richtung} im Testzeitraum nicht validiert – kein Einstiegsalarm")
    if teil and teil.get("korrelation_lern") is not None and not validiert:
        einw.append("Mögliche Überoptimierung: Modell trennt im Lernzeitraum, nicht aber im Testzeitraum")
    if bew.get("bestaetigungen", 0) < 2:
        einw.append("Weniger als zwei unabhängige bestätigte Signale")
    only_frueh = all(st_ == 1 for _, st_ in bew.get("setups", []))
    if only_frueh and bew.get("setups"):
        einw.append("Nur frühe (unbestätigte) Setups – erhöhte Fehlsignalgefahr")
    return {"ok": not krit, "kritisch": krit, "einwaende": einw,
            "pruefungen": ["Datenaktualität", "abgeschlossene Kerzen", "Indikatoren", "Stop/Ziele", "Widersprüche",
                           "historische Basis", "Modellvalidierung", "Bestätigungen"]}


# ---------------------------------------------------------------------------------------------------- 7 Chief
def chief(bew, ris, aud, einst, liquide, daten_ok, kombis=None, evidenz=None):
    ent = _chief(bew, ris, aud, einst, liquide, daten_ok, kombis)
    ev = evidenz or S.evidenz(bew.get("setups"), kombis, bew.get("hist_validiert"))
    mindest = einst.get("evidenz_min", "A")
    if ent.get("email") and einst.get("evidenz_gate", True) and \
            "ABC".index(ev["stufe"]) > "ABC".index(mindest if mindest in ("A", "B", "C") else "A"):
        ent = dict(ent, email=False, grund=(ent.get("grund") or "") + f" · keine Mail: {ev['text']} "
                                                                     f"(Mails ab Evidenzstufe {mindest})")
    return ent


def _chief(bew, ris, aud, einst, liquide, daten_ok, kombis=None):
    """-> {"stufe", "email": bool, "grund"}. kombis: heute feuernde, im Testzeitraum validierte Kombi-Signale
    (ti_kombi) - sie sind historisch geprueft und loesen einen Einstiegsalarm aus, sofern kein Veto und Daten ok."""
    sc = bew["score"]
    if kombis and daten_ok and liquide:
        if ris["veto"]:
            return {"stufe": "beobachtung", "email": False,
                    "grund": "Kombi-Signal, aber Veto Risk Manager: " + "; ".join(ris["gruende"])}
        andere = [k for k in aud["kritisch"] or [] if "nicht validiert" not in k]
        if not andere:
            return {"stufe": "einstieg", "email": bool(einst.get("mail_einstieg")), "kombi": True,
                    "grund": "historisch geprüftes Kombi-Signal: " + "; ".join(k["text"] for k in kombis[:3])}
    alarm_ok, fehlt = S.alarm_pruefen(dict(bew), liquide, daten_ok,
                                      dict(S.ALARM, score=einst["score"], crv=einst["crv"],
                                           bestaetigungen=einst["bestaetigungen"],
                                           hist_validiert=einst.get("hist_validiert", True)))
    if not bew.get("setups") or sc < einst["beobachtung_score"]:
        return {"stufe": "kein", "email": False, "grund": "Score unter der Beobachtungsschwelle"}
    if ris["veto"]:
        return {"stufe": "beobachtung", "email": False, "grund": "Veto Risk Manager: " + "; ".join(ris["gruende"])}
    if alarm_ok and aud["ok"]:
        return {"stufe": "einstieg", "email": bool(einst.get("mail_einstieg")), "grund": "alle Kriterien erfüllt"}
    if sc >= einst["fruehwarnung_score"]:
        grund = "; ".join((aud["kritisch"] or []) + fehlt) or "Einstiegskriterien noch nicht erfüllt"
        # E-Mail nur fuer aussergewoehnliche Setups: alle Mindestanforderungen erfuellt und keine kritischen Einwaende
        # ausser der (noch) fehlenden Modellvalidierung - die Mail sagt das ausdruecklich
        uebrig = [k for k in aud["kritisch"] or [] if "nicht validiert" not in k]
        return {"stufe": "fruehwarnung", "email": bool(einst.get("mail_fruehwarnung")) and alarm_ok and not uebrig,
                "grund": grund}
    return {"stufe": "beobachtung", "email": False, "grund": "; ".join(fehlt) or "unter der Frühwarnschwelle"}


# ---------------------------------------------------------------------------------------------------- 8 Supervisor
class Supervisor:
    def __init__(self):
        self.agenten = {k: {"name": n, "status": "nicht gelaufen", "dauer": 0.0, "fehler": [], "aufrufe": 0}
                        for k, n in AGENTEN}
        self.start = time.time()

    def ausfuehren(self, agent, fn, *a, **k):
        t0 = time.time()
        z = self.agenten[agent]
        z["aufrufe"] += 1
        try:
            erg = fn(*a, **k)
            if z["status"] != "Fehler":
                z["status"] = "ok"
            return erg
        except Exception as ex:                       # ein Fehler stoppt nicht den ganzen Lauf
            z["status"] = "Fehler"
            if len(z["fehler"]) < 5:
                z["fehler"].append(f"{type(ex).__name__}: {str(ex)[:160]}")
            return None
        finally:
            z["dauer"] += time.time() - t0

    def bericht(self, quellen):
        self.agenten["supervisor"].update(status="ok", dauer=time.time() - self.start)
        kritisch = [f"{z['name']}: Fehler" for z in self.agenten.values() if z["status"] == "Fehler"]
        if quellen.get("abruf_fehler", 0) > quellen.get("werte", 0) * 0.3:
            kritisch.append("Mehr als 30 % der Kursabrufe fehlgeschlagen")
        return {"agenten": self.agenten, "quellen": quellen, "kritisch": kritisch,
                "zustand": "gestört" if kritisch else "ok"}


# ---------------------------------------------------------------------------------------------------- Lauf
def lauf(werte, jetzt, modell, db_alt=None, nachrichten=None, stimmung=None, einst=None):
    """Ein Scan ueber alle Werte. werte: [{"u","e","p"}] (ti_daten.werte_laden).
    -> (scan, neue_db, status). neue_db: Signal-Datenbank mit angehaengten Eintraegen (oder db_alt)."""
    einst = dict(EINSTELLUNGEN, **(einst or {}))
    sup = Supervisor()
    vb, pools = sup.ausfuehren("scanner", B.vorbereiten, werte) or ([], {})
    kandidaten = sup.ausfuehren("scanner", scanner, vb) or []
    if einst.get("universum", "indizes") == "indizes":
        erlaubt = set(einst.get("indizes") or [])
        kandidaten = [k for k in kandidaten if k[0]["u"]["symbol"] in erlaubt]
    ergebnisse = []
    for w, i, lst in kandidaten:
        ind = w["ind"]
        kosten = S.kosten(w["u"]["klasse"])
        tech = sup.ausfuehren("technik", technik, w, i) or {}
        hist_roh = sup.ausfuehren("historie", pools[w["gruppe"]].abfragen, w["f"][i], ind["datum"][i]) or {}
        mak = sup.ausfuehren("makro", makro, w, nachrichten, stimmung) or {}
        leit_ueber = None
        if w["leit_c"] is not None and w["leit_sma"] is not None and not np.isnan(w["leit_sma"][i]):
            leit_ueber = bool(w["leit_c"][i] > w["leit_sma"][i])
        daten_ok = bool(w["p"].get("ok", True))
        res = {}
        for r in ("long", "short"):
            hist = sup.ausfuehren("historie", H.statistik, hist_roh, r, kosten) or {}
            mk = sup.ausfuehren("technik", T.marken, ind, i, r, B._hist_ziele(hist, r))
            x = S.score_merkmale(r, lst[r], hist, mk, ind, i, leit_ueber) if lst[r] else None
            teil = (modell or {}).get(r)
            sc = KAL.score(teil, x) if (x and teil) else 0
            best, fam = T.bestaetigungen(lst[r])
            st20 = hist.get(20) or {}
            bew = {"score": sc if daten_ok else min(sc, 59), "klasse": S.klasse(sc), "setups": lst[r],
                   "bestaetigungen": best, "familien": fam, "crv": float(mk["crv_haupt"]) if mk else 0.0,
                   "hist_validiert": S.hist_validiert(st20), "gruende": []}
            res[r] = {"bew": bew, "mk": mk, "hist": hist}
        if lst["long"] and lst["short"]:
            S.widerspruch(res["long"]["bew"], res["short"]["bew"])
        liq, _ = TD.liquiditaet(w["e"]["kerzen"], w["u"]["klasse"])
        eintrag = {"id": w["u"]["id"], "symbol": w["u"]["symbol"], "name": w["u"]["name"], "klasse": w["u"]["klasse"],
                   "isin": w["u"].get("isin"), "quelle": w["u"].get("quelle"), "technik": tech, "makro": mak,
                   "daten": {"ok": daten_ok, "gruende": w["p"].get("gruende") or [], "letzte_kerze": ind["datum"][i]},
                   "liquide": liq, "setups_alle": setups_uebersicht(w["s"], ind, i)}
        for r in ("long", "short"):
            bew, mk, hist = res[r]["bew"], res[r]["mk"], res[r]["hist"]
            ris = sup.ausfuehren("risiko", risiko, w, i, r, mk, hist, einst) or {"veto": True, "gruende": ["Fehler"]}
            aud = sup.ausfuehren("auditor", auditor, w, i, r, bew, mk, hist, modell, jetzt) or {
                "ok": False, "kritisch": ["Auditor-Fehler"], "einwaende": []}
            kt = [k for k in (sup.ausfuehren("historie", KOMBI.treffer, ind, w["s"], i) or []) if k["richtung"] == r]
            ev = S.evidenz(bew["setups"], kt, bew["hist_validiert"])
            ch = sup.ausfuehren("chief", chief, bew, ris, aud, einst, liq, daten_ok, kt, ev) or {"stufe": "kein",
                                                                                                 "email": False}
            eintrag[r] = {"score": bew["score"], "klasse": S.klasse(bew["score"]), "setups": bew["setups"],
                          "setup_texte": [T.TEXT[s_] for s_, _ in bew["setups"]],
                          "bestaetigungen": bew["bestaetigungen"], "widerspruch": bool(bew.get("widerspruch")),
                          "marken": _marken_json(mk), "historie": _hist_json(hist), "risiko": ris, "audit": aud,
                          "entscheidung": ch, "hist_validiert": bew["hist_validiert"], "evidenz": ev,
                          "kombis": [{"text": k["text"], "teile": k["teile"], "lern": k["lern"], "test": k["test"],
                                      "je_wert": (k.get("je_wert") or {}).get(w["u"]["symbol"])} for k in kt]}
        ergebnisse.append(eintrag)
    db_neu, ereignisse = sup.ausfuehren("chief", signale_fortschreiben, db_alt, ergebnisse, werte, jetzt) or (db_alt, [])
    quellen = {"werte": len(werte), "analysiert": len(vb), "abruf_fehler": sum(1 for x in werte if x["e"].get("fehler")),
               "veraltet": sum(1 for x in werte if not x["p"].get("ok")),
               "kerzen_bis": max((x["technik"].get("datum") or "" for x in ergebnisse), default=None)}
    status = sup.bericht(quellen)
    scan = {"zeit": jetzt.isoformat(timespec="seconds"), "werte": ergebnisse, "ereignisse": ereignisse,
            "modell": {"version": (modell or {}).get("version"), "validiert": (modell or {}).get("validiert")},
            "einstellungen": einst}
    return scan, db_neu, status


def setups_uebersicht(s, ind, i):
    """Je Setup: Stufe heute und letztes Auftreten (Datum, Stufe) bis Tag i -> dict (fuer die Ansicht je Index)."""
    aus = {}
    for sid in T.LONG + T.SHORT:
        arr = s[sid][:i + 1]
        tage = np.nonzero(arr)[0]
        j = int(tage[-1]) if len(tage) else None
        aus[sid] = {"heute": int(arr[i]), "zuletzt": ind["datum"][j] if j is not None else None,
                    "zuletzt_stufe": int(arr[j]) if j is not None else 0}
    return aus


def _marken_json(mk):
    if not mk:
        return None
    return {"zone": [_f(mk["zone"][0]), _f(mk["zone"][1])], "trigger": _f(mk["trigger"]), "einstieg": _f(mk["einstieg"]),
            "stop": _f(mk["stop"]), "ziele": [_f(z) for z in mk["ziele"]], "ziel_quelle": mk["ziel_quelle"],
            "crv": [_f(x, 2) for x in mk["crv"]], "crv_haupt": _f(mk["crv_haupt"], 2),
            "risiko_pct": _f(mk["risiko_pct"]), "atr_pct": _f(mk["atr_pct"])}


def _hist_json(hist):
    aus = {}
    for hz, st in (hist or {}).items():
        if not st:
            aus[str(hz)] = None
            continue
        aus[str(hz)] = {"n": st["n"], "n_eff": st["n_eff"], "quote": _f(st["quote"]),
                        "ki": [_f(st["ki"][0]), _f(st["ki"][1])], "basis_quote": _f(st["basis_quote"]),
                        "median": _f(st["median"]), "quantile": {str(k): _f(v) for k, v in st["quantile"].items()},
                        "verlust_median": _f(st["verlust_median"]), "verlust_p10": _f(st["verlust_p10"]),
                        "werte": st["werte"]}
    return aus


def signale_fortschreiben(db_alt, ergebnisse, werte, jetzt):
    """Neue Signale (Frühwarnung/Einstieg) anhaengen, offene Signale nachverfolgen, Invalidierung/Ausstieg
    erkennen. Doppelte werden verhindert: je Wert und Richtung hoechstens ein offenes Signal; erneute Eintraege nur
    bei wesentlicher Aenderung. -> (db_neu, ereignisse)"""
    db = db_alt if isinstance(db_alt, dict) else SIG.leer()
    st = SIG.stand(db)
    kerzen = {x["u"]["symbol"]: x["e"].get("kerzen") or [] for x in werte}
    neue, ereignisse = [], []
    je_symbol = {e["symbol"]: e for e in ergebnisse}
    # 1. offene Signale nachverfolgen
    for sid, s in SIG.offen(st).items():
        sym = s["signal"]["symbol"]
        k = kerzen.get(sym)
        # Wert wird nicht mehr ueberwacht (Universum geaendert): Signal mit Vermerk schliessen. Nur wenn der Scan
        # Ergebnisse hat (ein gestoerter Lauf darf nichts schliessen) und der Wert nicht bloss wegen eines
        # Abruffehlers fehlt.
        if ergebnisse and sym not in je_symbol and (sym not in kerzen or k):
            v = dict(s.get("verlauf") or {}, status="invalidiert", grund="Wert wird nicht mehr überwacht")
            neue.append(("verlauf", sid, v))
            continue
        if not k:
            continue
        v = SIG.verfolgen(s, k)
        e = je_symbol.get(sym)
        gegen = "short" if s["signal"]["richtung"] == "long" else "long"
        # Gegensignal nur von einem SPAETEREN Tag (Long und Short am selben Tag duerfen nebeneinander bestehen)
        if (v["status"] in SIG.OFFEN and e and e[gegen]["entscheidung"]["stufe"] in ("fruehwarnung", "einstieg")
                and (e.get("technik") or {}).get("datum", "") > s["signal"]["datum"]):
            v["status"] = "ausstieg" if v["status"] != "wartet" else "invalidiert"
            v["grund"] = f"Gegensignal {gegen} (Score {e[gegen]['score']})"
        elif v["status"] == "wartet" and e and e[s["signal"]["richtung"]]["entscheidung"]["stufe"] == "kein":
            v["status"], v["grund"] = "invalidiert", "Setup nicht mehr vorhanden"
        if SIG.verlauf_geaendert(s.get("verlauf"), v):
            neue.append(("verlauf", sid, v))
            if v["status"] in ("invalidiert", "verfallen", "gestoppt"):
                ereignisse.append({"art": "invalidierung", "signal_id": sid, "symbol": sym, "status": v["status"]})
            elif v["status"] in ("ausstieg", "ziel3", "abgelaufen") or v.get("ziele_erreicht", 0) > \
                    ((s.get("verlauf") or {}).get("ziele_erreicht") or 0):
                ereignisse.append({"art": "ausstieg", "signal_id": sid, "symbol": sym, "status": v["status"],
                                   "ziele": v.get("ziele_erreicht")})
    st = SIG.stand(SIG.anhaengen(db, neue)) if neue else st
    # 2. neue Signale / wesentliche Aenderungen
    for e in ergebnisse:
        for r in ("long", "short"):
            x = e[r]
            stufe = x["entscheidung"]["stufe"]
            if stufe not in ("fruehwarnung", "einstieg") or not x["marken"]:
                continue
            daten = {"symbol": e["symbol"], "name": e["name"], "klasse": e["klasse"], "richtung": r,
                     "datum": e["technik"]["datum"], "kurs": e["technik"]["kurs"], "marktphase": e["technik"]["marktphase"],
                     "stufe": stufe, "score": x["score"], "klasse_score": x["klasse"], "setups": x["setups"],
                     "marken": x["marken"], "historie": x["historie"], "risiko": x["risiko"], "audit": x["audit"],
                     "entscheidung": x["entscheidung"], "technik": e["technik"], "makro": e["makro"],
                     "email_faellig": x["entscheidung"]["email"]}
            offen_r = SIG.offen(st, e["symbol"], r)
            if offen_r:
                sid, s = next(iter(offen_r.items()))
                alt = (s["aktualisierungen"][-1] if s["aktualisierungen"] else
                       {"klasse": s["signal"].get("klasse_score"), "marken": s["signal"]["marken"]})
                neu = {"klasse": x["klasse"], "marken": x["marken"]}
                if SIG.wesentlich_geaendert(alt, neu, e["technik"].get("atr")) and s["status"] == "wartet":
                    neue.append(("aktualisierung", sid, dict(neu, score=x["score"], stufe=stufe)))
                    ereignisse.append({"art": stufe, "signal_id": sid, "symbol": e["symbol"], "aktualisierung": True})
                continue
            sid = SIG.signal_id(e["symbol"], r, e["technik"]["datum"])
            if sid in st:
                continue
            neue.append(("signal", sid, daten))
            ereignisse.append({"art": stufe, "signal_id": sid, "symbol": e["symbol"], "richtung": r,
                               "score": x["score"], "email_faellig": x["entscheidung"]["email"]})
    if not neue:
        return db, ereignisse
    zeit = jetzt.isoformat(timespec="seconds")
    return SIG.anhaengen(db, [n for n in neue], zeit), ereignisse
