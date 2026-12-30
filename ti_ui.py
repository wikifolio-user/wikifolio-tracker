"""Trading Intelligence (Menuepunkt, nur Admin) - Oberflaeche. Logik: ti_agenten, ti_signale, ti_daten, ti_score.

Dateien im State-Repo (gemeinsam, nicht je Benutzer):
  state/ti/scan.json           letzter Scan (alle Werte, Scores, Marken, Agenten-Ergebnisse)
  state/ti/signale.json        Signal-Datenbank (nur anhaengen, Pruefsummenkette - ti_signale)
  state/ti/status.json         Systemzustand (System Supervisor)
  state/ti/einstellungen.json  Benachrichtigungsschwellen
  state/ti/symbole.json        Zuordnung ISIN -> Yahoo-Symbol (spart Suchen)
Es werden keine Orders ausgefuehrt. E-Mails folgen in Etappe 3.
h = {"lesen", "aktualisiere", "speichern", "get", "isins": () -> {isin: {...}}, "ohlc", "sentiment", "news"}"""
import datetime
import html

import streamlit as st

import ti_agenten as A
import ti_daten as TD
import ti_kalibrierung as KAL
import ti_score as S
import ti_signale as SIG
import ti_technik as T
import ui_stil as UI

P = "ti_"
PFADE = {"scan": "state/ti/scan.json", "signale": SIG.PFAD, "status": "state/ti/status.json",
         "einst": "state/ti/einstellungen.json", "symbole": "state/ti/symbole.json", "mails": "state/ti/mails.json",
         "trigger": "state/ti/trigger.json", "trigger_modell": "state/ti/trigger_modell.json",
         "asio": "state/ti/asio_log.json", "asio_lz": "state/ti/asio_status.json",
         "asio_lz_log": "state/ti/asio_aenderungen.json", "asio_reg": "state/ti/asio_register.json",
         "asio_opt": "state/ti/asio_optimierung.json", "extern": "state/ti/extern_marken.json",
         "extern_kanal": "state/ti/extern_videos.json", "bewertung": "state/ti/bewertung.json"}
ZEITRAUM = {"6 Monate": 126, "1 Jahr": 252, "3 Jahre": 756, "5 Jahre": 1260, "Max": 0}
BEREICHE = ["Signalübersicht", "ASIO-Agent", "Signal-Qualität", "Trigger", "Marktbewertung", "Übersicht", "Super-Chancen", "Indizes", "Historie", "Scanner", "Long", "Short", "Watchlist", "Signale", "Performance", "Agenten", "E-Mails",
            "Einstellungen"]
STUFE_ICON = {"einstieg": "🟢", "fruehwarnung": "🟡", "beobachtung": "👁", "kein": "–"}

CSS = """<style>
.ti-banner { border-radius:14px; padding:10px 14px; margin:4px 0 10px; border:1px solid rgba(248,113,113,.5);
    background:rgba(248,113,113,.07); color:#F3D0D0; font-size:.9rem; }
.ti-banner.ok { border-color:rgba(74,222,128,.5); background:rgba(74,222,128,.06); color:#CFEFD9; }
.ti-raster { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; margin:6px 0 10px; }
@media (max-width: 760px) { .ti-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ti-kachel { background:rgba(255,255,255,.04); border-radius:14px; padding:10px 12px; min-width:0; }
.ti-flex { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .ti-flex { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ti-flex .ti-kachel { border:1px solid rgba(255,255,255,.08); }
.ti-kachel .k { font-weight:700; font-size:.95rem; color:#fff; }
.ti-kachel .z { font-size:1.05rem; font-weight:700; margin:2px 0 4px; }
.ti-kachel .d { color:#A9ACB0; font-size:.78rem; line-height:1.35; overflow-wrap:anywhere; }
[class*="st-key-ti_zwei"] [data-testid="stHorizontalBlock"] { flex-wrap:wrap !important; }
[class*="st-key-ti_zwei"] [data-testid="stColumn"] { flex:1 1 300px !important; min-width:280px !important; }
.ti-kachel.buy { border-color:rgba(74,222,128,.55); } .ti-kachel.short { border-color:rgba(248,113,113,.55); }
.ti-kachel .t { color:#A9ACB0; font-size:.76rem; } .ti-kachel .w { color:#fff; font-size:1.2rem; font-weight:700; }
.ti-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px;
    padding:10px 14px; margin-bottom:8px; }
.ti-karte .k { font-weight:700; color:#E8ECF6; } .ti-karte .z { color:#C9CED8; font-size:.86rem; line-height:1.5; }
.ti-klein { color:#A9ACB0; font-size:.76rem; }
</style>"""


def _e(x):
    return html.escape(str(x if x is not None else ""))


def _de(x, n=2):
    if x is None:
        return "–"
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x, n=1):
    return "–" if x is None else f"{x * 100:+.{n}f} %".replace(".", ",")


def _q(x):
    return "–" if x is None else f"{round(x * 100)} %"


def _zeit(iso):
    try:
        z = datetime.datetime.fromisoformat(str(iso))
        from zoneinfo import ZoneInfo
        return z.astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return "–"


def _lesen(h, k, default):
    try:
        d, ok = h["lesen"](PFADE[k], default)
    except Exception:
        return default, False
    return (d if d is not None else default), ok


# ---------------------------------------------------------------------------------------------------- Scan
def scan_starten(h, jetzt=None):
    """Ein vollstaendiger Scan aus der App heraus (Etappe 3: Hintergrunddienst). -> (ok, text)"""
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    symbole, _ = _lesen(h, "symbole", {})
    einst, _ = _lesen(h, "einst", {})
    db_alt, ok_db = _lesen(h, "signale", SIG.leer())
    if not ok_db:
        return False, "Signal-Datenbank nicht lesbar – Scan abgebrochen (nichts geschrieben)"
    uni, cache = TD.universum_nach_einstellung(dict(A.EINSTELLUNGEN, **(einst or {})), h["isins"], h["get"],
                                               cache=symbole)
    werte = TD.werte_laden(uni, h["get"], jetzt)                 # ganze verfuegbare Historie (ab ti_daten.START)
    modell = KAL.laden(S.AKTIVES_MODELL)
    news = []
    try:
        news = (h["news"]() or {}).get("eintraege") or []
    except Exception:
        news = []
    stimmung = A.stimmung_aus(h["ohlc"](), h["sentiment"]())
    scan, db_neu, status = A.lauf(werte, jetzt, modell, db_alt, news, stimmung, einst)
    scan["universum"] = {"gesamt": len(uni), "nicht_analysierbar": [
        {"name": u["name"], "grund": u["grund"]} for u in uni if u["grund"]]}
    status["zeit"] = scan["zeit"]
    alt_status, _ = _lesen(h, "status", {})
    if (alt_status or {}).get("email"):                  # E-Mail-Zustand kennt nur der Hintergrunddienst
        status["email"] = alt_status["email"]
    if not h.get("speichern"):
        return False, "Kein Datenspeicher – Scan nur angezeigt, nicht gespeichert"

    def db_aendern(alt):
        alt = alt if isinstance(alt, dict) else SIG.leer()
        if alt == db_alt:
            return db_neu
        neu, _ = A.signale_fortschreiben(alt, scan["werte"], werte, jetzt)    # zwischenzeitlich geaendert
        return neu
    try:
        ok1, _ = h["aktualisiere"](PFADE["signale"], db_aendern, SIG.leer(), "ti: Signale [skip ci]")
    except SIG.KettenFehler as ex:
        status["kritisch"].append(str(ex))
        ok1 = False
    ok2, _ = h["aktualisiere"](PFADE["scan"], lambda _: scan, {}, "ti: Scan [skip ci]")
    ok3, _ = h["aktualisiere"](PFADE["status"], lambda _: status, {}, "ti: Status [skip ci]")
    h["aktualisiere"](PFADE["symbole"], lambda alt: dict(alt or {}, **cache), {}, "ti: Symbole [skip ci]")
    ok = ok1 and ok2 and ok3
    return ok, (f"Scan fertig: {len(scan['werte'])} Werte analysiert, {len(scan['ereignisse'])} Ereignisse."
                if ok else "Scan berechnet, aber nicht vollständig gespeichert")


# ---------------------------------------------------------------------------------------------------- Chart
def _chart(h, symbol, x, richtung):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    ss = st.session_state
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cache = ss.setdefault(P + "kerzen", {})
    if symbol not in cache:
        with st.spinner(f"Lade Kerzen {symbol} (ganze Historie) …"):
            cache[symbol] = TD.kerzen_abrufen(symbol, h["get"], jetzt)
    e = cache[symbol]
    k = e.get("kerzen") or []
    if len(k) < 60:
        st.warning(f"Für {symbol} liegen keine ausreichenden Kerzen vor ({e.get('fehler') or 'zu kurz'}).")
        return
    ind = T.indikatoren(k)
    if ss.get(P + "zeitraum") not in ZEITRAUM:
        ss[P + "zeitraum"] = "1 Jahr"
    zr = st.segmented_control("Zeitraum", list(ZEITRAUM), key=P + "zeitraum", label_visibility="collapsed") or "1 Jahr"
    n = ind["n"] if not ZEITRAUM[zr] else min(ZEITRAUM[zr], ind["n"])
    d = ind["datum"][-n:]
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.62, 0.18, 0.2])
    fig.add_candlestick(x=d, open=ind["o"][-n:], high=ind["h"][-n:], low=ind["l"][-n:], close=ind["c"][-n:],
                        name=symbol, row=1, col=1, increasing_line_color="#4ADE80", decreasing_line_color="#F87171")
    for key, farbe, name in (("sma50", "#7C9CFF", "SMA 50"), ("sma200", "#EAB308", "SMA 200")):
        fig.add_scatter(x=d, y=ind[key][-n:], name=name, line=dict(color=farbe, width=1.3), row=1, col=1)
    mk = (x or {}).get("marken")
    if mk:
        fig.add_hrect(y0=mk["zone"][0], y1=mk["zone"][1], fillcolor="#7C9CFF", opacity=0.15, line_width=0, row=1, col=1)
        fig.add_hline(y=mk["stop"], line=dict(color="#F87171", dash="dash"), annotation_text="Stop", row=1, col=1)
        for j, z in enumerate(mk["ziele"]):
            fig.add_hline(y=z, line=dict(color="#4ADE80", dash="dot"), annotation_text=f"Ziel {j + 1}", row=1, col=1)
        fig.add_hline(y=mk["trigger"], line=dict(color="#C084FC", width=1), annotation_text="Trigger", row=1, col=1)
    sup, wid = ind["support"][-1], ind["widerstand"][-1]
    for y, t in ((sup, "Unterstützung 60 T."), (wid, "Widerstand 60 T.")):
        if y == y:
            fig.add_hline(y=float(y), line=dict(color="rgba(255,255,255,.35)", width=1), annotation_text=t, row=1, col=1)
    fig.add_bar(x=d, y=ind["v"][-n:], name="Volumen", marker_color="rgba(124,156,255,.45)", row=2, col=1)
    fig.add_scatter(x=d, y=ind["rsi"][-n:], name="RSI 14", line=dict(color="#F97316", width=1.2), row=3, col=1)
    try:                                                     # eingetragene MOB-Marken (projekt30)
        import ti_extern as EXT
        elog, _ = _lesen(h, "extern", {})
        for v in EXT.aktiv(elog, datetime.datetime.now(datetime.timezone.utc), symbol).values():
            m_ = v["marke"]
            fig.add_hline(y=m_["wert"], line=dict(color="#F59E0B", dash="dashdot", width=1),
                          annotation_text=f"MOB {m_['art_text']} {_de(m_['wert'], 0)}", row=1, col=1)
    except Exception:
        pass
    fig.add_hline(y=70, line=dict(color="rgba(255,255,255,.25)", dash="dot"), row=3, col=1)
    fig.add_hline(y=30, line=dict(color="rgba(255,255,255,.25)", dash="dot"), row=3, col=1)
    fig.update_layout(height=640, margin=dict(l=10, r=10, t=10, b=20), xaxis_rangeslider_visible=False,
                      showlegend=False, hovermode="x unified")
    fig.update_yaxes(title_text="Kurs", row=1, col=1)
    fig.update_yaxes(title_text="Vol.", row=2, col=1)
    fig.update_yaxes(title_text="RSI", range=[0, 100], row=3, col=1)
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "chart",
                    config={"displayModeBar": False})
    st.caption(f"Tageskerzen Yahoo Finance {k[0][0]} bis {k[-1][0]} (nur abgeschlossene Handelstage; die ganze "
               f"Historie fließt in die Analyse ein). Eingezeichnet: Einstiegs"
               f"zone, Trigger, Stop, Kursziele ({richtung}), Unterstützung/Widerstand der letzten 60 Tage, SMA 50/200, "
               f"Volumen, RSI.")


def _detail(eintrag, r):
    x = eintrag[r]
    mk = x.get("marken") or {}
    ent = x.get("entscheidung") or {}
    h20 = (x.get("historie") or {}).get("20") or {}
    tech = eintrag.get("technik") or {}
    z = [f"<b>{_e(eintrag['name'])}</b> ({_e(eintrag['symbol'])}) · <b>{r.upper()}</b> · Kurs {_de(tech.get('kurs'))} "
         f"({_e(tech.get('datum'))}) · Marktphase: {_e(tech.get('marktphase'))}",
         f"<b>{_e((x.get('evidenz') or {}).get('text') or 'Evidenz –')}</b>"
         + (" – " + _e("; ".join((x.get("evidenz") or {}).get("gruende") or [])) if (x.get("evidenz") or {}).get("gruende") else "")
         + f" · Opportunity Score {x['score']} – {_e(_klasse_text(x, r))} (Bewertung, keine Wahrscheinlichkeit) · "
         f"Entscheidung: {STUFE_ICON.get(ent.get('stufe'), '')} {_e(A.STUFEN.get(ent.get('stufe'), ''))} – "
         f"{_e(ent.get('grund'))}"]
    if mk:
        z.append(f"Einstiegsspanne {_de(mk['zone'][0])}–{_de(mk['zone'][1])} · Trigger {_de(mk['trigger'])} · "
                 f"Stop {_de(mk['stop'])} ({_pct(-mk['risiko_pct'] if r == 'long' else mk['risiko_pct'])}) · Ziele "
                 + " / ".join(_de(v) for v in mk["ziele"]) + f" · CRV {_de(mk['crv_haupt'], 1)} : 1 (Ziel 2)")
    z.append("Bestätigungen: " + ("; ".join(_e(t) for t in x.get("setup_texte") or []) or "keine"))
    if h20:
        z.append(f"Historisch vergleichbare Lagen (20 Handelstage): {h20.get('n')} Fälle, davon {h20.get('n_eff')} "
                 f"ohne Überlappung, aus {h20.get('werte')} Werten · Trefferquote "
                 + (f"{_q(h20.get('quote'))} (95-%-KI {_q(h20['ki'][0])}–{_q(h20['ki'][1])}) gegenüber Basis "
                    f"{_q(h20.get('basis_quote'))}" if h20.get("quote") is not None else "– (zu wenige Fälle)")
                 + f" · Median {_pct(h20.get('median'))} · Zwischenverlust Median {_pct(h20.get('verlust_median'))}")
    ris = x.get("risiko") or {}
    if ris.get("gruende"):
        z.append("⛔ Veto Risk Manager: " + "; ".join(_e(g) for g in ris["gruende"]))
    if ris.get("faktoren"):
        z.append("Risikofaktoren: " + "; ".join(_e(g) for g in ris["faktoren"]))
    aud = x.get("audit") or {}
    if aud.get("kritisch") or aud.get("einwaende"):
        z.append("Auditor – Gegenargumente: " + "; ".join(_e(g) for g in (aud.get("kritisch") or []) +
                                                          (aud.get("einwaende") or [])))
    mel = (eintrag.get("makro") or {}).get("meldungen") or []
    if mel:
        z.append("Meldungen: " + "; ".join(_e(m["titel"]) for m in mel[:3]))
    st.markdown('<div class="ti-karte"><div class="z">' + "<br>".join(z) + "</div></div>", unsafe_allow_html=True)


def _klasse_text(x, r):
    """Score-Klasse; solange das Modell fuer die Richtung nicht validiert ist, ausdruecklich so gekennzeichnet."""
    val = ((KAL.laden(S.AKTIVES_MODELL) or {}).get("validiert") or {}).get(r)
    return x["klasse"] + ("" if val else " (Score nicht validiert)")


def _waehlen(symbol, richtung):
    st.session_state[P + "wahl"] = (symbol, richtung)


# ---------------------------------------------------------------------------------------------------- Bereiche
def _tabelle(zeilen, key):
    import pandas as pd
    if not zeilen:
        st.caption("Keine Einträge.")
        return None
    df = pd.DataFrame(zeilen)
    ev = st.dataframe(df.drop(columns=["_sym", "_r"]), hide_index=True, width="stretch", key=key,
                      on_select="rerun", selection_mode="single-row")
    try:
        rows = ev.selection.rows
    except AttributeError:
        rows = []
    if rows:
        z = zeilen[rows[0]]
        if st.session_state.get(P + "wahl") != (z["_sym"], z["_r"]):
            st.session_state[P + "wahl"] = (z["_sym"], z["_r"])
            st.rerun()
    st.caption("Zeile anklicken → analysierter Chart oben.")
    return df


def _zeile(e, r):
    x = e[r]
    mk = x.get("marken") or {}
    return {"Wert": e["name"], "Symbol": e["symbol"], "Richtung": r.upper(),
            "Evidenz": (x.get("evidenz") or {}).get("stufe", "–"), "Score": x["score"],
            "Klasse": _klasse_text(x, r), "Stufe": f"{STUFE_ICON.get(x['entscheidung']['stufe'], '')} "
                                            f"{A.STUFEN.get(x['entscheidung']['stufe'], '')}",
            "Setups": ", ".join(f"{s}{'' if st_ == 2 else ' (früh)'}" for s, st_ in x["setups"]) or "–",
            "CRV": _de(mk.get("crv_haupt"), 1) if mk else "–", "Marktphase": (e.get("technik") or {}).get("marktphase"),
            "Daten": "ok" if e["daten"]["ok"] else "⚠ " + "; ".join(e["daten"]["gruende"])[:60], "_sym": e["symbol"],
            "_r": r}


def _bereich_scanner(scan):
    zeilen = []
    for e in scan.get("werte") or []:
        r = "long" if e["long"]["score"] >= e["short"]["score"] else "short"
        zeilen.append(_zeile(e, r))
    zeilen.sort(key=lambda z: -z["Score"])
    st.markdown(f"**Live Market Scanner / Ranking** · {len(zeilen)} Werte (jeweils die stärkere Richtung)")
    _tabelle(zeilen, P + "tab_scan")
    ua = (scan.get("universum") or {}).get("nicht_analysierbar") or []
    if ua:
        with st.expander(f"Nicht analysierbar ({len(ua)})"):
            st.caption("; ".join(f"{u['name']} – {u['grund']}" for u in ua))


def _bereich_richtung(scan, r):
    werte = sorted([e for e in scan.get("werte") or [] if e[r]["setups"]], key=lambda e: -e[r]["score"])
    st.markdown(f"**Beste aktuelle {r.capitalize()}-Setups**")
    if not werte:
        st.caption("Keine Setups.")
    for e in werte[:8]:
        _detail(e, r)
        st.button("Chart öffnen", key=P + f"ch_{r}_{e['symbol']}_btn", type="tertiary", on_click=_waehlen,
                  args=(e["symbol"], r))


def _bereich_watchlist(scan):
    zeilen = [_zeile(e, r) for e in scan.get("werte") or [] for r in ("long", "short")
              if e[r]["entscheidung"]["stufe"] in ("beobachtung", "fruehwarnung")]
    zeilen.sort(key=lambda z: -z["Score"])
    st.markdown("**Watchlist für bevorstehende Einstiege** (Beobachtung und Frühwarnung)")
    _tabelle(zeilen, P + "tab_watch")


def _bereich_signale(db):
    stand = SIG.stand(db)
    ok, nr = SIG.kette_pruefen(db)
    st.caption(("✅ Prüfsummenkette intakt" if ok else f"⛔ Signal-Datenbank ab Eintrag {nr} verändert") +
               f" · {len((db or {}).get('eintraege') or [])} Einträge (nur anhängen)")
    for titel, filt in (("Aktive Handelssignale (Paper-Trading)", lambda s: s["status"] in SIG.OFFEN),
                        ("Ungültig gewordene und abgeschlossene Signale", lambda s: s["status"] in SIG.ENDE)):
        zeilen = []
        for sid, s in sorted(stand.items(), key=lambda kv: kv[1]["zeit"], reverse=True):
            if not filt(s):
                continue
            sig, v = s["signal"], s.get("verlauf") or {}
            zeilen.append({"Signal vom": _zeit(s["zeit"]), "Wert": sig["name"], "Symbol": sig["symbol"],
                           "Richtung": sig["richtung"].upper(), "Stufe": A.STUFEN.get(sig["stufe"], sig["stufe"]),
                           "Score": sig["score"], "Status": SIG.STATUS_TEXT.get(s["status"], s["status"]),
                           "Ergebnis": (f"{v['ergebnis_r']:+.2f} R" if v.get("ergebnis_r") is not None else "–"),
                           "MFE / MAE": (f"{_pct(v.get('mfe'))} / {_pct(v.get('mae'))}" if v.get("mfe") is not None
                                         else "–"), "_sym": sig["symbol"], "_r": sig["richtung"]})
        st.markdown(f"**{titel}**")
        _tabelle(zeilen, P + f"tab_sig_{titel[:6]}")


def _bereich_performance(db, modell):
    aus = SIG.auswertung(SIG.stand(db))
    st.markdown("**Tatsächliche Signalperformance (Paper-Trading)**")
    if not aus["gesamt"]:
        st.caption("Noch keine ausgelösten Signale mit Ergebnis.")
    else:
        import pandas as pd
        for g, titel in (("gesamt", "Richtung"), ("setup", "Strategie (Setup)"), ("marktphase", "Marktphase")):
            zeilen = [{titel: k, "Signale": v["n"], "abgeschlossen": v["abgeschlossen"], "Trefferquote": _q(v["quote"]),
                       "Ø R": f"{v['mittel_r']:+.2f}" if v["mittel_r"] is not None else "–"}
                      for k, v in sorted(aus[g].items(), key=lambda kv: -kv[1]["n"])]
            st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + f"perf_{g}")
        st.caption("Trefferquoten aus wenigen Signalen sind nicht aussagekräftig.")
    st.markdown("**Historischer Backtest (Out-of-Sample ab 2019)**")
    for t in (modell or {}).get("validierung_text") or ["Kein Modell geladen"]:
        st.caption("• " + t)
    st.caption("Vollständiger Bericht: docs/trading_intelligence_backtest.md im Repository.")


def _bereich_agenten(status):
    import pandas as pd
    if not status:
        st.caption("Noch kein Scan gelaufen.")
        return
    st.markdown(f"**Systemzustand: {'✅ ok' if status.get('zustand') == 'ok' else '⛔ gestört'}** · letzter Scan "
                f"{_zeit(status.get('zeit'))}")
    for k in status.get("kritisch") or []:
        st.error(k)
    zeilen = [{"Agent": z["name"], "Status": z["status"], "Aufrufe": z["aufrufe"], "Dauer s": round(z["dauer"], 1),
               "Fehler": "; ".join(z["fehler"]) or "–"} for z in (status.get("agenten") or {}).values()]
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + "agenten")
    q = status.get("quellen") or {}
    st.caption(f"Datenquellen: {q.get('werte', 0)} Werte abgerufen, {q.get('analysiert', 0)} analysiert, "
               f"{q.get('abruf_fehler', 0)} Abrufe fehlgeschlagen, {q.get('veraltet', 0)} mit veralteten/"
               f"unvollständigen Daten · letzte Kerze {q.get('kerzen_bis') or '–'} · E-Mail-Versand: "
               f"{status.get('email') or 'unbekannt – nur der Hintergrunddienst (GitHub) kann Mails senden'}")


def _bereich_emails(scan, mails, status):
    import pandas as pd
    st.caption(f"E-Mail-Versand: {(status or {}).get('email') or 'Status unbekannt (noch kein Hintergrundlauf)'} · "
               "versendet vom Hintergrunddienst (Workflow „Trading Intelligence“, alle 15 Minuten)")
    eintraege = list(reversed((mails or {}).get("eintraege") or []))
    if eintraege:
        st.dataframe(pd.DataFrame([{"Zeit": _zeit(e.get("zeit")), "Art": e.get("art"), "Betreff": e.get("betreff"),
                                    "Ergebnis": "✅ gesendet" if e.get("ok") else f"⛔ {e.get('fehler')}"}
                                   for e in eintraege[:200]]), hide_index=True, width="stretch", key=P + "mails")
    else:
        st.caption("Noch keine E-Mails versendet.")
    ev = [e for e in (scan or {}).get("ereignisse") or []]
    if ev:
        st.markdown("**Ereignisse des letzten Scans**")
    for e in ev:
        st.caption(f"{e['art']}: {e['symbol']} {e.get('richtung', '')} · "
                   f"{'E-Mail fällig' if e.get('email_faellig') else 'keine E-Mail (Kriterien für außergewöhnliche Setups nicht erfüllt)'}")


def _pct_kurz(x):
    return "–" if x is None else f"{x * 100:+.2f} %".replace(".", ",")


def _bereich_einstellungen(h, einst):
    e = dict(A.EINSTELLUNGEN, **(einst or {}))
    with st.form(P + "einst_form"):
        sp = st.columns(3)
        score = sp[0].number_input("Mindest-Score Einstiegsalarm", 0, 100, int(e["score"]), key=P + "e_score")
        crv = sp[1].number_input("Mindest-CRV", 1.0, 10.0, float(e["crv"]), step=0.5, key=P + "e_crv")
        best = sp[2].number_input("Unabhängige Bestätigungen", 1, 5, int(e["bestaetigungen"]), key=P + "e_best")
        sp = st.columns(3)
        fw = sp[0].number_input("Score Frühwarnung", 0, 100, int(e["fruehwarnung_score"]), key=P + "e_fw")
        beo = sp[1].number_input("Score Beobachtung", 0, 100, int(e["beobachtung_score"]), key=P + "e_beo")
        sp[2].caption(f"Scan-Intervall: alle {int(e['scan_minuten'])} Minuten (Hintergrunddienst, Wochenende alle 3 Std.)")
        uni_namen = {"indizes": "Nur Indizes", "alle": "Alle Dashboard-Werte + Krypto/Rohstoffe/Devisen"}
        uni = st.radio("Überwachte Werte", list(uni_namen), format_func=uni_namen.get, horizontal=True,
                       index=list(uni_namen).index(e.get("universum", "indizes")), key=P + "e_uni")
        idx_namen = dict(TD.INDIZES)
        indizes = st.multiselect("Indizes mit Signalen", list(idx_namen), default=[x for x in e.get("indizes") or []
                                                                                  if x in idx_namen],
                                 format_func=idx_namen.get, key=P + "e_idx",
                                 help="Gilt bei „Nur Indizes“. Alle vier Indizes werden trotzdem geladen (Vergleiche, "
                                      "relative Stärke).")
        sp = st.columns(4)
        m = {k: sp[j].toggle(t, value=bool(e[k]), key=P + f"e_{k}") for j, (k, t) in enumerate(
            (("mail_fruehwarnung", "Frühwarnung"), ("mail_einstieg", "Einstiegsalarm"),
             ("mail_invalidierung", "Invalidierung"), ("mail_ausstieg", "Ausstieg")))}
        gate = st.toggle("Evidenz-Gate: Mails nur bei Evidenzstufe A", value=bool(e.get("evidenz_gate", True)),
                         key=P + "e_gate",
                         help="Ein (empfohlen): Einstiegs-, Frühwarn- und Trigger-Mails nur, wenn das Signal "
                              "historisch geprüft bzw. nach Kosten belegt im Plus ist. Aus: bisherige Regeln.")
        sp = st.columns(3)
        stufen = {"A": "A – nur gesichert", "B": "B – früher im Schnitt im Plus", "C": "C – alle Signale"}
        ev_min = sp[0].selectbox("Mails ab Evidenzstufe", list(stufen), format_func=stufen.get,
                                 index=list(stufen).index(e.get("evidenz_min") if e.get("evidenz_min") in stufen else "C"),
                                 key=P + "e_evmin",
                                 help="A = früher gesichert im Plus (wenige Mails). B = im Durchschnitt im Plus, nicht "
                                      "gesichert. C = alle Trigger aller Ebenen, auch solche, die sich früher nicht "
                                      "gelohnt haben (in der Mail rot gekennzeichnet).")
        k_int = sp[1].number_input("Kosten je Trade intraday (%)", 0.0, 1.0, float(e.get("kosten_intraday") or 0) * 100,
                                   step=0.01, format="%.2f", key=P + "e_kint",
                                   help="Spread + Gebühren + Slippage, hin und zurück. 0 = keine Kosten.")
        k_tag = sp[2].number_input("Kosten je Trade Tag (%)", 0.0, 2.0, float(e.get("kosten_tag") or 0) * 100,
                                   step=0.01, format="%.2f", key=P + "e_ktag")
        frieren = st.toggle("Trigger-Gewichte einfrieren (keine monatliche Neuberechnung)",
                            value=bool(e.get("gewichte_einfrieren")), key=P + "e_frieren",
                            help="Aus: Gewichte und Schwellen werden zu Monatsbeginn automatisch nur aus der "
                                 "Vergangenheit neu berechnet und protokolliert. Ein: der letzte Stand bleibt.")
        if st.form_submit_button("Speichern", type="primary"):
            neu = {"score": int(score), "crv": float(crv), "bestaetigungen": int(best), "fruehwarnung_score": int(fw),
                   "beobachtung_score": int(beo), "universum": uni, "indizes": list(indizes),
                   "gewichte_einfrieren": bool(frieren), "evidenz_gate": bool(gate), "evidenz_min": ev_min,
                   "kosten_intraday": float(k_int) / 100, "kosten_tag": float(k_tag) / 100, **m}
            ok, _ = h["aktualisiere"](PFADE["einst"], lambda alt: dict(alt or {}, **neu), {}, "ti: Einstellungen [skip ci]")
            (st.success if ok else st.error)("Gespeichert – gilt ab dem nächsten Scan." if ok else "Speichern fehlgeschlagen")
    st.caption("Mit Evidenz-Gate kommen Mails unabhängig von diesen Schwellen nur für Signale der Evidenzstufe A "
               "(historisch geprüft). Die Schwellen steuern, was im Dashboard als Frühwarnung/Einstieg erscheint.")


KURZ = T.NAMEN


def _statistik():
    import json
    import os
    try:
        with open(os.path.join(KAL.ORDNER, "setup_statistik.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


TRIG_ICON = {"BUY": "🟢 BUY", "SHORT": "🔴 SHORT", "UNEINHEITLICH": "🟡 uneinheitlich", "ABWARTEN": "⚪ abwarten"}


def _sig_name(x):
    return {"FG_extreme_angst": "Fear & Greed extreme Angst", "FG_extreme_gier": "Fear & Greed extreme Gier"}.get(
        x, T.NAMEN.get(x, x))


def _trigger_live(h, tm, auswahl):
    """Live-Zustaende jetzt aus Yahoo berechnen (gleiche Gewichte/Schwellen wie der Hintergrunddienst)."""
    import antizyklisch as AZ
    import ti_intraday as I
    import ti_trigger as TR
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    vix = TD.kerzen_abrufen(TD.VIX, h["get"], jetzt).get("kerzen")
    fv, _ = AZ.fg_verlauf(h["sentiment"]())
    aus = {"zeit": jetzt.isoformat(timespec="seconds"), "modell_stand": tm.get("stand"), "indizes": {}}
    for sym in auswahl:
        mi = (tm.get("indizes") or {}).get(sym) or {}
        tag = TD.kerzen_abrufen(sym, h["get"], jetzt).get("kerzen") or []
        ebenen = {}
        for eb in TR.EBENEN:
            if eb == "1d":
                fg = TR.fg_reihe([x[0] for x in tag], fv) if fv else None
                ebenen[eb] = TR.live(tag, eb, (mi.get("ebenen") or {}).get(eb), vix, fg)
            else:
                ebenen[eb] = TR.live(I.yahoo_intraday(sym, eb, h["get"], jetzt), eb, (mi.get("ebenen") or {}).get(eb))
            ebenen[eb].pop("zustaende", None)
        g, anz = TR.gesamt(ebenen)
        aus["indizes"][sym] = {"name": I.INDIZES[sym]["name"], "ebenen": ebenen, "gesamt": g, "gesamt_anzahl": anz}
    return aus


def _bereich_trigger(h, einst):
    """BUY/SHORT-Trigger je Index auf 5/15/30/60 Minuten und Tag - live, mit Begruendung und Backtest."""
    import pandas as pd
    import ti_intraday as I
    import ti_trigger as TR
    ss = st.session_state
    tm, _ = _lesen(h, "trigger_modell", None)
    tm = tm or TR.paket_modell() or {}
    live, _ = _lesen(h, "trigger", {})
    auswahl = [s_ for s_ in (dict(A.EINSTELLUNGEN, **(einst or {})).get("indizes") or []) if s_ in I.INDIZES] or \
        list(I.INDIZES)
    sp = st.columns([3, 1], vertical_alignment="center")
    sp[0].caption(f"Stand Hintergrunddienst: {_zeit((live or {}).get('zeit'))} · Gewichte/Schwellen vom "
                  f"{_zeit(tm.get('stand'))} (monatlich Walk-Forward neu, nur aus der Vergangenheit)")
    if sp[1].button("Jetzt berechnen", icon=":material/bolt:", key=P + "trig_jetzt_btn", width="stretch"):
        with st.spinner("Lade Kurse aller Ebenen …"):
            ss[P + "trig_live"] = _trigger_live(h, tm, auswahl)
    if ss.get(P + "trig_live"):
        live = ss[P + "trig_live"]
        st.caption(f"Eben berechnet: {_zeit(live['zeit'])}")
    if not tm.get("indizes"):
        st.info("Noch kein Trigger-Modell vorhanden.")
        return
    for sym in auswahl:
        mi = tm["indizes"].get(sym) or {}
        li = ((live or {}).get("indizes") or {}).get(sym) or {}
        g = li.get("gesamt", "–")
        st.markdown(f"#### {_e(I.INDIZES[sym]['name'])} · Gesamt: {TRIG_ICON.get(g, g)}"
                    + (f" ({li.get('gesamt_anzahl')}/5 Ebenen)" if li else ""))
        zeilen = []
        for eb in TR.EBENEN:
            e = (li.get("ebenen") or {}).get(eb) or {}
            m = (mi.get("ebenen") or {}).get(eb) or {}
            z = e.get("zustand", "–")
            r = "short" if z == "SHORT" else "long"
            kz = (m.get("kennzahlen") or {})
            w = m.get("waechter") or {}
            ein = dict(A.EINSTELLUNGEN, **(einst or {}))
            evl = {rr: TR.evidenz(m.get("trigger"), eb, rr, TR.kosten_aus(ein, eb)) for rr in ("long", "short")}
            akt = e.get(f"{r}_aktiv") or []
            gegen = e.get("short_aktiv" if r == "long" else "long_aktiv") or []
            zeilen.append({
                "Ebene": eb, "Trigger": TRIG_ICON.get(z, z), "seit": e.get("seit", "–"),
                "Long-Stärke / Schwelle": f"{e.get('L', 0):.2f} / {(e.get('schwelle') or [None])[0] or '–'}",
                "Short-Stärke / Schwelle": f"{e.get('S', 0):.2f} / {(e.get('schwelle') or [None, None])[1] or '–'}",
                "tragende Signale": ", ".join(f"{_sig_name(a)} ({b:+.2f})" for a, b in akt[:4] if b > 0) or "–",
                "dagegen": ", ".join(_sig_name(a) for a, b in gegen[:3] if b > 0) or "–",
                "Backtest Long: Trigger / positiv (Basis) / Ø": _kz_text(kz.get("long_alle")),
                "Backtest Short": _kz_text(kz.get("short_alle")),
                "Evidenz L/S": f"{evl['long']['stufe']} / {evl['short']['stufe']}",
                "Ø je Trigger L/S": f"{_pct_kurz(evl['long'].get('mittel'))} / {_pct_kurz(evl['short'].get('mittel'))}",
                "Wächter L/S": f"{(w.get('long') or {}).get('status', '–')} / {(w.get('short') or {}).get('status', '–')}",
                "Horizont": m.get("horizont", "–"), "Daten ab": (m.get("kerzen_ab") or "–")[:10]})
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + f"trig_{sym}")
        kf = mi.get("konfluenz") or {}
        if kf:
            kk = kf.get("kennzahlen") or {}
            st.caption(f"Gesamt-Trigger (mind. {TR.KONFLUENZ} Ebenen gleichgerichtet) im Backtest ab "
                       f"{(kf.get('ab') or '')[:10]}: {kf.get('anzahl_trigger', 0)} Trigger · BUY bis Schluss "
                       f"nächster Tag {_kz_text(kk.get('long_ergebnis_1d'), basis=False)} · SHORT "
                       f"{_kz_text(kk.get('short_ergebnis_1d'), basis=False)}")
        with st.expander(f"Trigger-Historie {I.INDIZES[sym]['name']} – wann und wodurch ausgelöst"):
            eb = st.segmented_control("Ebene", TR.EBENEN + ["Gesamt"], key=P + f"trig_eb_{sym}", default="1d") or "1d"
            if eb == "Gesamt":
                tr = list(reversed(kf.get("trigger") or []))
                df = pd.DataFrame([{"Zeit": t["zeit"], "Richtung": TRIG_ICON["BUY" if t["richtung"] == "long" else "SHORT"],
                                    "Ebenen": " · ".join(f"{k}: {v}" for k, v in t["ebenen"].items()),
                                    "nach 1 Std.": _pct(t.get("ergebnis_1h")), "bis Schluss nächster Tag":
                                    _pct(t.get("ergebnis_1d"))} for t in tr])
            else:
                m = (mi.get("ebenen") or {}).get(eb) or {}
                tr = list(reversed(m.get("trigger") or []))
                df = pd.DataFrame([{"Zeit": t["zeit"], "Richtung": TRIG_ICON["BUY" if t["richtung"] == "long" else "SHORT"],
                                    "Kurs": _de(t["kurs"]),
                                    "ausgelöst durch": ", ".join(f"{_sig_name(a)} ({b:+.2f})" for a, b in t["gruende"]),
                                    "dagegen": ", ".join(_sig_name(a) for a, _ in t.get("gegen") or []) or "–",
                                    f"Ergebnis ({m.get('horizont', '')})": _pct(t.get("ergebnis")),
                                    "bester Zwischenstand": _pct(t.get("mfe")), "schlechtester": _pct(t.get("mae"))}
                                   for t in tr])
            if len(df):
                st.dataframe(df, hide_index=True, width="stretch", key=P + f"trig_hist_{sym}_{eb}", height=380)
            else:
                st.caption("Keine Trigger auf dieser Ebene im Backtest.")
    verlauf = list(reversed((live or {}).get("verlauf") or []))[:50]
    if verlauf:
        with st.expander("Wechsel der letzten Läufe (live)"):
            st.dataframe(pd.DataFrame([{"Zeit": _zeit(v["zeit"]), "Index": v["index"], "Ebene": v["ebene"],
                                        "von": v["von"], "zu": v["zu"]} for v in verlauf]),
                         hide_index=True, width="stretch", key=P + "trig_verlauf")
    st.caption("Trigger = gewichtete Summe aller aktiven Signale; Gewichte aus der eigenen Vergangenheit je Index und "
               "Ebene (Walk-Forward). Trefferquote = Anteil der Trigger mit positivem Ergebnis in Signalrichtung, "
               "Basis = jede Kerze. Intraday-Historie HistData (CFD/Indikation) + Yahoo. Keine Anlageberatung, keine "
               "Orders.")


UEB_ZEITRAUM = {"1 Woche": 7, "1 Monat": 31, "3 Monate": 92, "1 Jahr": 366, "Alles": 0}
EV_FARBE = {"A": "#15803d", "B": "#ca8a04", "C": "#b91c1c"}


@st.cache_data(show_spinner=False)
def _rekonstruktion():
    import ti_asio as ASIO
    d = ASIO.rekonstruktion_laden() or {}
    return {"erstellt": d.get("erstellt"), "hinweis": d.get("hinweis"), "faelle": d.get("faelle") or []}


def _klassen_index(sym, log):
    """(ebene, kerze, richtung) -> Klasse nach Regeln v1 (Rekonstruktion + Live-Log)."""
    import ti_asio as ASIO
    aus = {(f["ebene"], str(f["kerze"])[:16], f["richtung"]): f["klasse"] for f in _rekonstruktion()["faelle"]
           if f["index"] == sym}
    for s in ASIO.stand(log).values():
        d = s["signal"]
        if d["index"] == sym:
            aus[(d["ebene"], str(d.get("kerze"))[:16], d["richtung"])] = (s["ende"] or {}).get("klasse") or "offen"
    return aus


KLASSE_ICON = {"erfolgreich": "✅ erfolgreich", "teilweise erfolgreich": "◐ teilweise", "neutral": "➖ neutral",
               "fehlerhaft": "❌ fehlerhaft", "nicht bewertbar": "❔ nicht bewertbar", "offen": "⏳ offen"}


def _kurzzeit(x):
    """'2026-11-24T10:55' -> '24.11. 10:55', '2026-03-10' -> '10.03.2026' (kurz fuer Kacheln)."""
    s = str(x or "")
    if len(s) >= 16 and s[10] == "T":
        return f"{s[8:10]}.{s[5:7]}. {s[11:16]}"
    if len(s) >= 10 and s[4] == "-":
        return f"{s[8:10]}.{s[5:7]}.{s[:4]}"
    return s or "–"


def _raster(kacheln):
    """[(titel, wert, hinweis)] -> HTML-Raster (Handy: 2 je Zeile, breit: nebeneinander)."""
    return ("<div class='ti-flex'>" + "".join(
        f"<div class='ti-kachel'><div class='d'>{_e(t)}</div><div class='z'>{_e(w)}</div>"
        + (f"<div class='d'>{_e(h_)}</div>" if h_ else "") + "</div>" for t, w, h_ in kacheln) + "</div>")


def signal_liste(sym, mi, live, ein):
    """Alle Trigger eines Index ueber alle Ebenen: Backtest (Walk-Forward, mit Ergebnis) + live erkannte Wechsel
    seit Start des Hintergrunddienstes. -> Liste von dicts, neueste zuerst."""
    import ti_intraday as I
    import ti_trigger as TR
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(I.INDIZES[sym]["tz"])
    aus, gesehen = [], set()
    ev = {eb: {r: TR.evidenz(((mi.get("ebenen") or {}).get(eb) or {}).get("trigger"), eb, r, TR.kosten_aus(ein, eb))
               for r in ("long", "short")} for eb in TR.EBENEN}
    for eb in TR.EBENEN:
        m = (mi.get("ebenen") or {}).get(eb) or {}
        for t in m.get("trigger") or []:
            zeit = str(t["zeit"])[:16]
            gesehen.add((eb, zeit, t["richtung"]))
            aus.append({"zeit": zeit, "ebene": eb, "richtung": t["richtung"], "kurs": t.get("kurs"),
                        "gruende": t.get("gruende") or [], "gegen": t.get("gegen") or [],
                        "ergebnis": t.get("ergebnis"), "mfe": t.get("mfe"), "mae": t.get("mae"),
                        "evidenz": ev[eb][t["richtung"]]["stufe"], "quelle": "Backtest"})
    for v in (live or {}).get("verlauf") or []:
        if v.get("index") != sym or v.get("ebene") not in TR.EBENEN or v.get("zu") not in ("BUY", "SHORT"):
            continue
        r = "long" if v["zu"] == "BUY" else "short"
        zeit = v.get("kerze")
        if not zeit:
            try:
                zeit = datetime.datetime.fromisoformat(v["zeit"]).astimezone(tz).strftime("%Y-%m-%dT%H:%M")
            except (KeyError, ValueError):
                continue
        zeit = str(zeit)[:16] if v["ebene"] != "1d" else str(zeit)[:10]
        if (v["ebene"], zeit, r) in gesehen:
            continue
        aus.append({"zeit": zeit, "ebene": v["ebene"], "richtung": r, "kurs": v.get("kurs"),
                    "gruende": v.get("gruende") or [], "gegen": v.get("gegen") or [], "ergebnis": None, "mfe": None,
                    "mae": None, "evidenz": ev[v["ebene"]][r]["stufe"], "quelle": "live", "mob": v.get("mob")})
    aus.sort(key=lambda x: x["zeit"], reverse=True)
    return aus, ev


def _bereich_signaluebersicht(h, einst):
    """Alle Signale aller Ebenen auf einen Blick: Stand jetzt je Ebene, Zeitstrahl (was wann wodurch ausgeloest
    wurde) und Liste mit spaeterem Ergebnis."""
    import pandas as pd
    import plotly.graph_objects as go
    import ti_intraday as I
    import ti_trigger as TR
    ss = st.session_state
    ein = dict(A.EINSTELLUNGEN, **(einst or {}))
    tm, _ = _lesen(h, "trigger_modell", None)
    tm = tm or TR.paket_modell() or {}
    live, _ = _lesen(h, "trigger", {})
    if ss.get(P + "trig_live"):
        live = dict(live or {}, indizes=ss[P + "trig_live"]["indizes"], zeit=ss[P + "trig_live"]["zeit"])
    auswahl = [s_ for s_ in (ein.get("indizes") or []) if s_ in I.INDIZES] or list(I.INDIZES)
    sym = st.segmented_control("Index", auswahl, format_func=lambda s_: I.INDIZES[s_]["name"],
                               key=P + "ueb_sym", default=auswahl[0]) or auswahl[0]
    kopf = st.columns([3, 2], vertical_alignment="center")
    kopf[0].caption(f"Stand: {_zeit((live or {}).get('zeit'))} · alle 15 Minuten")
    if kopf[1].button("Jetzt berechnen", icon=":material/bolt:", key=P + "ueb_jetzt", width="stretch"):
        with st.spinner("Lade Kurse aller Ebenen …"):
            ss[P + "trig_live"] = _trigger_live(h, tm, auswahl)
        st.rerun()
    mi = (tm.get("indizes") or {}).get(sym) or {}
    li = ((live or {}).get("indizes") or {}).get(sym) or {}
    liste, ev = signal_liste(sym, mi, live, ein)

    # 1) Jetzt: je Ebene eine Kachel
    st.markdown(f"#### Jetzt · {_e(I.INDIZES[sym]['name'])} · Gesamt: {TRIG_ICON.get(li.get('gesamt'), '–')}")
    kacheln = []
    for eb in TR.EBENEN:
        e = (li.get("ebenen") or {}).get(eb) or {}
        z = e.get("zustand", "–")
        r = "short" if z == "SHORT" else "long"
        akt = [_sig_name(a) for a, b in (e.get(f"{r}_aktiv") or [])[:3] if b > 0]
        letzt = next((x for x in liste if x["ebene"] == eb), None)
        d = [f"seit {_kurzzeit(e.get('seit'))}", f"Evidenz L/S: <b>{ev[eb]['long']['stufe']} / "
                                                  f"{ev[eb]['short']['stufe']}</b>"]
        if akt and z in ("BUY", "SHORT"):
            d.append("aktiv: " + _e(", ".join(akt)))
        d.append(f"letzter Trigger: {_kurzzeit(letzt['zeit'])} {'▲' if letzt['richtung'] == 'long' else '▼'}"
                 if letzt else "noch kein Trigger")
        kacheln.append(f"<div class='ti-kachel {'buy' if z == 'BUY' else 'short' if z == 'SHORT' else ''}'>"
                       f"<div class='k'>{_e(TR.EBENE_NAME[eb])}</div><div class='z'>{_e(TRIG_ICON.get(z, z))}</div>"
                       f"<div class='d'>{'<br>'.join(d)}</div></div>")
    st.markdown(f"<div class='ti-flex'>{''.join(kacheln)}</div>", unsafe_allow_html=True)

    # 2) Filter
    zr = st.segmented_control("Zeitraum", list(UEB_ZEITRAUM), key=P + "ueb_zr", default="1 Monat") or "1 Monat"
    ebs = st.multiselect("Ebenen", TR.EBENEN, default=TR.EBENEN, format_func=TR.EBENE_NAME.get, key=P + "ueb_eb")
    f = st.columns(2)
    ri = f[0].selectbox("Richtung", ["beide", "long", "short"], key=P + "ueb_ri")
    mind = f[1].selectbox("Evidenz ab", ["C", "B", "A"], key=P + "ueb_ev")
    tage = UEB_ZEITRAUM[zr]
    if tage:
        grenze = (datetime.datetime.now() - datetime.timedelta(days=tage)).strftime("%Y-%m-%d")
        liste = [x for x in liste if x["zeit"] >= grenze]
    liste = [x for x in liste if x["ebene"] in ebs and (ri == "beide" or x["richtung"] == ri)
             and TR.stufe_erlaubt(x["evidenz"], mind)]
    if not liste:
        st.info("Keine Trigger mit diesen Filtern im Zeitraum. Hinweis: Die Intraday-Historie stammt aus dem "
                "Backtest-Modell (Stand " + _zeit(tm.get("stand")) + ") und den live erkannten Wechseln seit Start "
                "des Hintergrunddienstes.")
        _asio_bereich(sym, _lesen(h, "asio", {})[0], live)     # ASIO und externe Marken auch ohne Trigger zeigen
        _extern_bereich(h, sym, li)
        return

    # 3) Zeitstrahl: Ebenen untereinander, Long ▲ gruen / Short ▼ rot, Farbe des Rands = Evidenz
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[liste[-1]["zeit"].replace("T", " ")] * len(TR.EBENEN),   # alle Ebenen als Zeilen
                             y=[TR.EBENE_NAME[e] for e in TR.EBENEN], mode="markers", marker={"opacity": 0},
                             showlegend=False, hoverinfo="skip"))
    for r, sym_m, farbe in (("long", "triangle-up", "#16a34a"), ("short", "triangle-down", "#dc2626")):
        pkt = [x for x in liste if x["richtung"] == r]
        if not pkt:
            continue
        fig.add_trace(go.Scatter(
            x=[x["zeit"].replace("T", " ") for x in pkt], y=[TR.EBENE_NAME[x["ebene"]] for x in pkt], mode="markers",
            name="Long ▲" if r == "long" else "Short ▼",
            marker={"symbol": sym_m, "size": 13, "color": farbe,
                    "line": {"width": 2, "color": [EV_FARBE[x["evidenz"]] for x in pkt]}},
            customdata=[[_de(x["kurs"]), ", ".join(_sig_name(a) for a, _ in x["gruende"][:4]) or "–",
                         _pct(x["ergebnis"], 2) if x["ergebnis"] is not None else "offen", x["evidenz"], x["quelle"]]
                        for x in pkt],
            hovertemplate="%{x} · %{y}<br>Kurs %{customdata[0]}<br>durch: %{customdata[1]}<br>Ergebnis danach: "
                          "%{customdata[2]}<br>Evidenz %{customdata[3]} · %{customdata[4]}<extra></extra>"))
    fig.update_layout(height=320, margin={"l": 10, "r": 10, "t": 30, "b": 10},
                      yaxis={"categoryorder": "array", "categoryarray": [TR.EBENE_NAME[e] for e in reversed(TR.EBENEN)]},
                      legend={"orientation": "h", "y": 1.18, "x": 1, "xanchor": "right"},
                      title={"text": "Was wurde wann ausgelöst?", "font": {"size": 14}, "x": 0, "y": 0.98})
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "ueb_chart", config={"displayModeBar": False})
    st.caption("Rand der Markierung = Evidenz der Ebene in dieser Richtung: grün A (gesichert), gelb B (früher im "
               "Schnitt im Plus), rot C (früher im Schnitt im Minus). Maus/Finger auf einen Punkt: Details.")

    # 4) Liste
    asio_log, _ = _lesen(h, "asio", {})
    kl = _klassen_index(sym, asio_log)
    hz = {eb: TR.HALTEDAUER[eb].replace("ca. ", "") for eb in TR.EBENEN}
    df = pd.DataFrame([{"Zeit": x["zeit"].replace("T", " "), "Ebene": TR.EBENE_NAME[x["ebene"]],
                        "Richtung": TRIG_ICON["BUY" if x["richtung"] == "long" else "SHORT"], "Kurs": _de(x["kurs"]),
                        "ausgelöst durch": ", ".join(f"{_sig_name(a)} ({b:+.2f})" for a, b in x["gruende"]) or "–",
                        "dagegen": ", ".join(_sig_name(a) for a, _ in x["gegen"]) or "–",
                        "Ergebnis danach": (f"{_pct(x['ergebnis'], 2)} ({hz[x['ebene']]})"
                                            if x["ergebnis"] is not None else "offen / live"),
                        "bester / schlechtester Zwischenstand": (f"{_pct(x['mfe'], 2)} / {_pct(x['mae'], 2)}"
                                                                 if x["mfe"] is not None else "–"),
                        "Bewertung (Regeln v1)": KLASSE_ICON.get(kl.get((x["ebene"], x["zeit"][:16], x["richtung"])),
                                                                 "–"),
                        "Evidenz": x["evidenz"],
                        "projekt30": ("⭐ bestätigt: " if (x.get("mob") or {}).get("bezug") == "bestätigt" else
                                      "⚠️ gegen: " if x.get("mob") else "") + ((x.get("mob") or {}).get("grund") or "–"),
                        "Quelle": x["quelle"]} for x in liste])
    st.dataframe(df, hide_index=True, width="stretch", key=P + "ueb_liste", height=min(560, 40 + 35 * len(df)))
    n = len([x for x in liste if x["ergebnis"] is not None])
    pos = len([x for x in liste if (x["ergebnis"] or 0) > 0])
    st.caption(f"{len(liste)} Trigger im Zeitraum · davon {n} mit bekanntem Ergebnis, {pos} im Plus. Ergebnis = "
               "Kursveränderung in Signalrichtung bis zum Ende der Haltedauer (ohne Kosten). Backtest = Walk-Forward "
               "nur mit damals bekannten Daten; live = vom Hintergrunddienst erkannt. Keine Anlageberatung.")
    _asio_bereich(sym, asio_log, live)
    _extern_bereich(h, sym, li)


def _extern_videos(h):
    """Neueste projekt30-Videos (RSS), 30 Minuten im Sitzungsspeicher."""
    import ti_extern as EXT
    ss = st.session_state
    z = ss.get(P + "ext_vid")
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    if not z or (jetzt - z[0]).total_seconds() > 1800:
        z = (jetzt, EXT.videos(h["get"]))
        ss[P + "ext_vid"] = z
    return z[1]


def _ext_schreiben(h, eintraege):
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    ok, _ = h["aktualisiere"](PFADE["extern"], lambda l_: SIG.anhaengen(
        l_ if isinstance(l_, dict) and isinstance(l_.get("eintraege"), list) else SIG.leer(), eintraege,
        jetzt.isoformat(timespec="seconds")), SIG.leer(), "ti: externe Marken [skip ci]")
    return ok


def _extern_bereich(h, sym, li):
    """projekt30.de: neueste Analysevideos, MOB-Marken eintragen, Status und Trefferbilanz."""
    import pandas as pd
    import ti_extern as EXT
    import ti_intraday as I
    st.markdown("#### Externe Analysen · projekt30.de (MOB-Marken)")
    vids = _extern_videos(h)
    if vids:
        for v in vids[:3]:
            st.markdown(f"▶️ [{_e(v['titel'])}]({v['link']}) · {_kurzzeit(v['datum'])}"
                        + (f" · im Titel: {', '.join(_de(z, 0) for z in v['zahlen'])}" if v["zahlen"] else ""))
    else:
        st.caption("Videos gerade nicht abrufbar (YouTube-RSS).")
    elog, _ = _lesen(h, "extern", {})
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    kurs = ((li.get("ebenen") or {}).get("15m") or {}).get("kurs") or ((li.get("ebenen") or {}).get("1d") or {}).get("kurs")
    ss = st.session_state
    an = [v for v in vids if EXT.ist_analyse(v["titel"])]
    eingetragen = {s_["marke"].get("video") for s_ in EXT.stand(elog).values()}
    if an and an[0]["titel"] not in eingetragen:
        st.warning(f"Neue Analyse ohne eingetragene Marken: „{an[0]['titel'][:90]}“ – Marken unten eintragen.",
                   icon=":material/edit_note:")
    vor_vid = next((v["titel"] for v in vids if v["id"] == ss.get(P + "ext_vor_video")), None)
    vor_wert = (ss.get(P + "ext_vor_marken") or [None])[0]
    with st.expander("➕ MOB-Marke aus dem Video eintragen", expanded=bool(vor_vid)):
        with st.form(P + "ext_form", clear_on_submit=True):
            sp = st.columns(2)
            wert = sp[0].number_input(f"Marke {I.INDIZES[sym]['name']}", min_value=0.0,
                                      value=float(vor_wert or round(kurs or 0)), step=10.0, key=P + "ext_wert")
            art = sp[1].selectbox("Art", list(EXT.ARTEN), format_func=lambda a: EXT.ARTEN[a][0], key=P + "ext_art")
            sp = st.columns(2)
            bis = sp[0].date_input("gültig bis", value=(jetzt + datetime.timedelta(days=7)).date(), key=P + "ext_bis")
            titel = [""] + [v["titel"] for v in vids]
            video = sp[1].selectbox("aus Video", titel, key=P + "ext_video", format_func=lambda t: t[:60] or "–",
                                    index=titel.index(vor_vid) if vor_vid in titel else (1 if len(titel) > 1 else 0))
            notiz = st.text_input("Notiz (optional)", key=P + "ext_notiz", max_chars=300)
            if st.form_submit_button("Marke speichern", type="primary") and wert > 0:
                d = EXT.marke_daten(sym, wert, art, bis.isoformat(), video or None, notiz, jetzt=jetzt)
                _ext_schreiben(h, [("marke", EXT.neue_id(elog, d), d)])
                ss[P + "ext_vor_marken"] = (ss.get(P + "ext_vor_marken") or [])[1:]     # naechste Zahl vorschlagen
                st.rerun()
    st_ = {k: v for k, v in EXT.stand(elog).items() if v["marke"]["index"] == sym}
    if st_:
        zeilen = []
        for k, v in sorted(st_.items(), key=lambda kv: kv[1]["marke"]["erstellt"], reverse=True):
            m = v["marke"]
            status = ((v["bewertung"] or {}).get("ergebnis") or ("erreicht – Bewertung läuft" if v["erreicht"] else
                      "deaktiviert" if not v["aktiv"] else "abgelaufen" if m["gueltig_bis"] < jetzt.date().isoformat()
                      else "offen"))
            zeilen.append({"Marke": _de(m["wert"], 0), "Art": m["art_text"],
                           "Abstand": _pct(m["wert"] / kurs - 1, 2) if kurs else "–", "Status": status,
                           "erreicht": _kurzzeit((v["erreicht"] or {}).get("kerze")) if v["erreicht"] else "–",
                           "gültig bis": _kurzzeit(m["gueltig_bis"]), "Video": (m.get("video") or "–")[:50],
                           "Notiz": m.get("notiz") or "", "_id": k})
        st.dataframe(pd.DataFrame(zeilen).drop(columns=["_id"]), hide_index=True, width="stretch", key=P + "ext_tab")
        offen = [z["_id"] for z in zeilen if z["Status"] == "offen"]
        if offen:
            sp = st.columns([3, 1], vertical_alignment="bottom")
            weg = sp[0].selectbox("Marke deaktivieren", offen, key=P + "ext_weg",
                                  format_func=lambda k: f"{_de(st_[k]['marke']['wert'], 0)} "
                                                        f"{st_[k]['marke']['art_text']}")
            if sp[1].button("Deaktivieren", key=P + "ext_weg_btn", width="stretch"):
                _ext_schreiben(h, [("deaktiviert", weg, {"zeit": jetzt.isoformat(timespec="seconds")})])
                st.rerun()
    bv = EXT.bilanz_je_video(elog)
    if bv:
        st.caption("Bilanz je Video: " + " · ".join(
            f"{v_[:40]}: {z.get('gehalten', 0)} gehalten / {z.get('gebrochen', 0)} gebrochen" for v_, z in bv.items()))
    kz, _ = _lesen(h, "extern_kanal", {})
    st.caption(f"Kanal-Agent: prüft alle 15 Minuten den projekt30-Kanal, meldet neue Analysen per Mail mit Direktlink "
               f"zum Eintragen und lässt nicht erreichte Marken beim nächsten Wochenvideo ablaufen · bekannte Videos: "
               f"{len((kz or {}).get('ids') or [])}")
    b = EXT.bilanz(elog)
    if b:
        st.caption("Trefferbilanz aller bewerteten Marken (Regeln extern v1, ±0,5 % in 3 Handelstagen): "
                   + " · ".join(f"{a}: {z.get('gehalten', 0)} gehalten, {z.get('gebrochen', 0)} gebrochen, "
                                f"{z.get('neutral', 0)} neutral, {z.get('nicht erreicht', 0)} nicht erreicht"
                                + (f" ({_q(z['quote'])} gehalten)" if z.get("quote") is not None else "")
                                for a, z in b.items()))
    st.caption("Erreicht der Kurs eine aktive Marke (15-Minuten-Kerze), kommt eine Mail mit dem Stand unserer "
               "Trigger. Danach bewertet ASIO, ob die Marke hält. Videos über den öffentlichen RSS-Feed; die Marken "
               "trägst du aus dem Video ein. Keine Anlageberatung.")


def _asio_bereich(sym, log, live):
    """ASIO Etappe 1: Signal-Log mit Nachkontrolle + rueckwirkende Bewertung aller Trigger (Regeln v1)."""
    import pandas as pd
    import ti_asio as ASIO
    import ti_trigger as TR
    st.markdown("#### Signal-Log & Nachkontrolle (ASIO)")
    herz = (live or {}).get("asio") or {}
    ok, nr = SIG.kette_pruefen(log or SIG.leer())
    st.caption(f"Letzter Agentenlauf: {_zeit(herz.get('zeit'))} · neu registriert {herz.get('neu', '–')} · "
               f"Prüfungen {herz.get('pruefungen', '–')} · offene Signale {herz.get('offen', '–')} · Log "
               + ("unverändert (Hash-Kette ok)" if ok else f"⚠️ ab Eintrag {nr} verändert")
               + (f" · ⚠️ {herz['fehler']}" if herz.get("fehler") else "")
               + " · Regeln v1: Ergebnis ab Eröffnung der Folgekerze, erfolgreich ≥ +Band, fehlerhaft ≤ −Band "
                 "(Band 5m 0,05 % · 15m 0,08 % · 30m 0,10 % · 60m 0,15 % · Tag 0,50 %).")
    z = [x for x in ASIO.zeilen(log) if x["index"] == sym]
    if z:
        df = pd.DataFrame([{**{k: v for k, v in x.items() if k not in ("id", "index")},
                            "ebene": TR.EBENE_NAME.get(x["ebene"], x["ebene"]),
                            "klasse": KLASSE_ICON.get(x["klasse"], x["klasse"]),
                            **{k: _pct(v, 2) for k, v in x.items() if k.startswith("nach ") and v is not None},
                            "mfe": _pct(x["mfe"], 2) if x["mfe"] is not None else "–",
                            "mae": _pct(x["mae"], 2) if x["mae"] is not None else "–"} for x in z])
        st.dataframe(df, hide_index=True, width="stretch", key=P + "asio_log", height=min(420, 40 + 35 * len(df)))
        st.download_button("Signal-Log als CSV", df.to_csv(index=False).encode("utf-8"), f"asio_log_{sym}.csv",
                           "text/csv", key=P + "asio_csv", icon=":material/download:")
    else:
        st.caption("Noch keine live registrierten Signale für diesen Index – der Hintergrunddienst protokolliert ab "
                   "jetzt jeden neuen Trigger (ausgegeben oder gefiltert).")
    rk = _rekonstruktion()
    faelle = [f for f in rk["faelle"] if f["index"] == sym and f["klasse"] != "offen"]
    if faelle:
        zf = ASIO.zusammenfassen(faelle)
        zeilen = []
        for eb in TR.EBENEN:
            for r_ in ("long", "short"):
                v = zf.get((eb, r_))
                if not v:
                    continue
                zeilen.append({"Ebene": TR.EBENE_NAME[eb], "Richtung": r_.upper(), "Trigger": v["n"],
                               "✅ erfolgreich": v["erfolgreich"], "◐ teilweise": v["teilweise erfolgreich"],
                               "➖ neutral": v["neutral"], "❌ fehlerhaft": v["fehlerhaft"],
                               "Erfolgsquote": _q(v["quote"]), "Ø Ergebnis": _pct(v["mittel"], 3)})
        st.markdown("**Rückwirkende Prüfung aller früheren Trigger (Regeln v1)**")
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + "asio_rekon")
        st.caption(f"{len(faelle)} rekonstruierte Trigger · {rk.get('hinweis') or ''} · erstellt "
                   f"{_zeit(rk.get('erstellt'))}. Aufeinanderfolgende Trigger derselben Marktbewegung sind nicht "
                   "unabhängig – die Zahlen sind beschreibend, kein Wahrscheinlichkeitsnachweis.")


def _muster_text(g):
    import ti_intraday as I
    import ti_trigger as TR
    t = f"{I.INDIZES.get(g[0], {}).get('name', g[0])} · {TR.EBENE_NAME.get(g[1], g[1])} · {g[2].upper()}"
    return t + (f" · {_sig_name(g[3])}" if len(g) > 3 else "")


def _q_ki(z):
    if z.get("quote") is None:
        return "–"
    lo, hi = z.get("quote_ki") or (None, None)
    return f"{_q(z['quote'])} ({_q(lo)}–{_q(hi)})" if lo is not None else _q(z["quote"])


DRIFT_ICON = {"verschlechtert": "📉 verschlechtert", "verbessert": "📈 verbessert", "stabil": "➖ stabil",
              "zu wenig Daten": "· zu wenig Daten"}
BEW_ICON = {"belegt positiv": "🟢 belegt positiv", "belegt negativ": "🔴 belegt negativ",
            "nicht unterscheidbar von Zufall": "⚪ nicht von Zufall unterscheidbar", "zu wenig Fälle": "· zu wenig Fälle"}


def _gruppen_df(zeilen):
    import pandas as pd
    return pd.DataFrame([{"Muster": _muster_text(z["gruppe"]), "Trigger": z["n"], "unabhängig": z["n_eff"],
                          "Trefferquote (95-%-KI)": _q_ki(z), "Fehlsignale": _q(z.get("fehlquote")),
                          "Ø je Signal": _pct(z.get("mittel"), 3), "Ø Gewinn / Verlust":
                              f"{_pct(z.get('gewinn'), 2)} / {_pct(z.get('verlust'), 2)}",
                          "Profit Factor": _de(z.get("pf"), 2) if z.get("pf") is not None else "–",
                          "längste Verlustserie": z.get("serie"), "größter Rückgang": _pct(z.get("dd"), 2),
                          "Bewertung": BEW_ICON.get(z["bewertung"], z["bewertung"]),
                          "Qualität (2 J. vs. davor)": DRIFT_ICON.get((z.get("drift") or {}).get("status"), "–")}
                         for z in zeilen])


def _lz_aktion(h, fn, k):
    """Freigabe/Ablehnung/Ruecknahme: Zustand aendern und im Aenderungslog (Hash-Kette) festhalten."""
    import ti_asio_lebenszyklus as LZ
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    erg = {}

    def zustand(alt):
        neu, eintr = fn(alt or LZ.leer(), k, jetzt, "Nutzer (App)")
        erg["e"] = eintr
        return neu if eintr else None
    ok, _ = h["aktualisiere"](PFADE["asio_lz"], zustand, LZ.leer(), "ti: ASIO-Lebenszyklus (Nutzer) [skip ci]")
    if ok and erg.get("e"):
        ok, _ = h["aktualisiere"](PFADE["asio_lz_log"], lambda l_: SIG.anhaengen(
            l_ if isinstance(l_, dict) and isinstance(l_.get("eintraege"), list) else SIG.leer(), erg["e"],
            jetzt.isoformat(timespec="seconds")), SIG.leer(), "ti: ASIO-Änderungslog (Nutzer) [skip ci]")
    return ok and bool(erg.get("e"))


def _lebenszyklus(h):
    """ASIO Etappe 3: Status je Muster, Vorschlaege zur Freigabe, Ruecknahme, Aenderungslog."""
    import pandas as pd
    import ti_asio_lebenszyklus as LZ
    state, _ = _lesen(h, "asio_lz", None)
    st.markdown("#### Lebenszyklus der Muster (ASIO)")
    if not state or not state.get("muster"):
        st.caption("Noch keine Bewertung – der Hintergrunddienst legt den Lebenszyklus beim nächsten Lauf an.")
        return
    mu = state["muster"]
    sperr = [k for k, v in mu.items() if v["status"] == "gesperrt"]
    einschr = [k for k, v in mu.items() if v.get("nur_mit_trend")]
    st.caption(f"Stand {_zeit(state.get('stand'))} · Regeln {state.get('version')} · {len(sperr)} gesperrt · "
               f"{len(einschr)} nur mit dem Trend · Sperren und Einschränkungen wirken automatisch, Lockerungen erst "
               "nach deiner Freigabe. Gesperrte Muster werden weiter protokolliert und bewertet.")
    for k, v in (state.get("vorschlaege") or {}).items():
        with st.container(border=True):
            st.markdown(f"🔓 **Freigabe nötig – {_e(_muster_text(LZ._teile(k)))}**: Lockerung auf "
                        f"„{_e(v['status'])}“" + ("" if v["nur_mit_trend"] else ", ohne Trend-Einschränkung")
                        + f"  \n{_e(v.get('grund'))}")
            b = st.columns([1, 1, 4])
            if b[0].button("Freigeben", key=P + f"lz_ok_{k}", type="primary"):
                (st.success if _lz_aktion(h, LZ.freigeben, k) else st.error)("Gespeichert.")
                st.rerun()
            if b[1].button("Ablehnen", key=P + f"lz_nein_{k}"):
                _lz_aktion(h, LZ.ablehnen, k)
                st.rerun()
    reihen = sorted(mu.items(), key=lambda kv: (LZ.STATUS.index(kv[1]["status"]) if kv[1]["status"] in LZ.STATUS
                                                 else 99, kv[0]))
    df = pd.DataFrame([{"Muster": _muster_text(LZ._teile(k)), "Status": LZ.STATUS_ICON.get(v["status"], v["status"]),
                        "Einschränkung": "nur mit dem Trend" if v.get("nur_mit_trend") else "–",
                        "seit": _zeit(v.get("seit")), "Grund": v.get("grund"),
                        "Trend-Befund": v.get("trend_grund") or "–",
                        "unabhängige Fälle": (v.get("kennzahlen") or {}).get("n_eff"),
                        "Mails": "keine (gesperrt)" if v["status"] == "gesperrt" else
                        "nur mit dem Trend" if v.get("nur_mit_trend") else "ja",
                        "Änderung": "automatisch" if v.get("automatisch") else "vom Nutzer"} for k, v in reihen])
    st.dataframe(df, hide_index=True, width="stretch", key=P + "lz_tab", height=min(560, 40 + 35 * len(df)))
    zur = [k for k, v in mu.items() if v["status"] == "gesperrt" or v.get("nur_mit_trend")]
    if zur:
        sp = st.columns([3, 1], vertical_alignment="bottom")
        wahl = sp[0].selectbox("Sperre/Einschränkung zurücknehmen (Rollback)", zur,
                               format_func=lambda k: _muster_text(LZ._teile(k)), key=P + "lz_zur_wahl",
                               help="Das Muster sendet dann wieder Mails. ASIO prüft es erst nach 10 weiteren "
                                    "unabhängigen Fällen erneut.")
        if sp[1].button("Zurücknehmen", key=P + "lz_zur_btn", icon=":material/undo:", width="stretch"):
            (st.success if _lz_aktion(h, LZ.zuruecknehmen, wahl) else st.error)("Zurückgenommen.")
            st.rerun()
    llog, _ = _lesen(h, "asio_lz_log", {})
    ein = list(reversed((llog or {}).get("eintraege") or []))
    if ein:
        ok, nr = SIG.kette_pruefen(llog)
        with st.expander(f"Änderungslog ({len(ein)} Einträge, " + ("unverändert" if ok else f"⚠️ ab {nr} verändert")
                         + ")"):
            st.dataframe(pd.DataFrame([{"Zeit": _zeit(e["daten"].get("zeit") or e.get("zeit")), "Art": e["art"],
                                        "Muster": _muster_text(LZ._teile(e["signal_id"])),
                                        "von → zu": f"{e['daten'].get('von') or '–'} → "
                                                    f"{e['daten'].get('zu') or e['daten'].get('status') or '–'}",
                                        "nur mit Trend": "ja" if e["daten"].get("nur_mit_trend") else "–",
                                        "Grund": e["daten"].get("grund") or e["daten"].get("text") or "",
                                        "durch": e["daten"].get("wer") or ("automatisch" if e["daten"].get("automatisch")
                                                                           else "–")} for e in ein[:300]]),
                         hide_index=True, width="stretch", key=P + "lz_log")


def _cc_aktion(h, fn, vid=None):
    """Champion/Challenger: Uebernahme/Ablehnung/Ruecknahme - Register aendern, Optimierungslog fortschreiben.
    Vor einer Uebernahme wird das bisherige Modell als Wiederherstellungspunkt gesichert."""
    import ti_asio_challenger as CC
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    erg = {}

    def reg_neu(alt):
        neu, eintr = (fn(alt or CC.leeres_register(), vid, jetzt, "Nutzer (App)") if vid is not None
                      else fn(alt or CC.leeres_register(), jetzt, "Nutzer (App)"))
        erg["e"], erg["reg"], erg["alt"] = eintr, neu, alt or CC.leeres_register()
        return neu if eintr else None
    if fn is CC.uebernehmen:                              # Wiederherstellungspunkt: aktuelles Modell sichern
        reg, _ = _lesen(h, "asio_reg", None)
        akt = (reg or CC.leeres_register())["aktiv"]
        tm, _ = _lesen(h, "trigger_modell", None)
        if tm:
            h["aktualisiere"](f"{CC.MODELL_ORDNER}/sicherung_{akt['id']}.json", lambda _: tm, {},
                              f"ti: ASIO-Sicherung {akt['id']} [skip ci]")
    ok, _ = h["aktualisiere"](PFADE["asio_reg"], reg_neu, CC.leeres_register(), "ti: ASIO-Register (Nutzer) [skip ci]")
    if ok and erg.get("e"):
        ok, _ = h["aktualisiere"](PFADE["asio_opt"], lambda l_: SIG.anhaengen(
            l_ if isinstance(l_, dict) and isinstance(l_.get("eintraege"), list) else SIG.leer(), erg["e"],
            jetzt.isoformat(timespec="seconds")), SIG.leer(), "ti: ASIO-Optimierungslog (Nutzer) [skip ci]")
    return ok and bool(erg.get("e"))


def _optimierung(h):
    """ASIO Etappe 4: aktiver Champion, getestete Challenger mit Freigaberegeln, Uebernahme/Ruecknahme, Log."""
    import pandas as pd
    import ti_asio_challenger as CC
    reg, _ = _lesen(h, "asio_reg", None)
    reg = reg or CC.leeres_register()
    st.markdown("#### Optimierung: Champion / Challenger (ASIO)")
    akt = reg["aktiv"]
    st.caption(f"Aktiv: **{_e(akt.get('text') or akt['id'])}**" + (f" seit {_zeit(akt.get('seit'))}" if akt.get("seit")
                                                                    else "")
               + f" · getestet {len(reg.get('getestet') or [])} von {len(CC.raum())} Varianten des Optimierungsraums "
               f"{reg.get('version')} · letzter Lauf {_zeit(reg.get('letzter_lauf'))} (wöchentlich, sonntags) · "
               "Holdout ab 2025, Freigaberegeln 1–10. Übernahme nur durch dich; eine übernommene Variante wird "
               "live überwacht und bei signifikant negativer Leistung automatisch zurückgenommen.")
    if reg.get("historie"):
        if st.button(f"Zurück zu „{reg['historie'][-1].get('text') or reg['historie'][-1]['id']}“ (Rollback)",
                     key=P + "cc_zurueck", icon=":material/undo:"):
            _cc_aktion(h, CC.zurueck)
            st.rerun()
    ka = reg.get("kandidaten") or {}
    for vid, k in ka.items():
        if k["status"] != "freigabefähig":
            continue
        with st.container(border=True):
            kz = k.get("kurz") or {}
            st.markdown(f"🧪 **Freigabefähig: {_e(k['text'])}**  \n{_e(k.get('zweck'))} · Holdout Ø je Signal "
                        f"{_pct(kz.get('holdout_challenger'), 3)} statt {_pct(kz.get('holdout_champion'), 3)} "
                        f"({kz.get('n_challenger')} vs. {kz.get('n_champion')} unabhängige Fälle, p = "
                        f"{(kz.get('p') or 1):.3f}). Alle Freigaberegeln 1–9 erfüllt.")
            b = st.columns([1, 1, 4])
            if b[0].button("Übernehmen", key=P + f"cc_ok_{vid}", type="primary"):
                _cc_aktion(h, CC.uebernehmen, vid)
                st.rerun()
            if b[1].button("Ablehnen", key=P + f"cc_nein_{vid}"):
                _cc_aktion(h, CC.ablehnen, vid)
                st.rerun()
    if ka:
        icon = {"freigabefähig": "🧪 freigabefähig", "verworfen": "✗ verworfen", "übernommen": "✅ übernommen",
                "abgelehnt": "⏹ abgelehnt", "zurückgenommen": "↩ zurückgenommen"}
        st.dataframe(pd.DataFrame([{"Variante": k["text"], "Zweck": k.get("zweck"),
                                    "Status": icon.get(k["status"], k["status"]), "getestet": _zeit(k.get("zeit")),
                                    "Holdout Ø Challenger / Champion":
                                        f"{_pct((k.get('kurz') or {}).get('holdout_challenger'), 3)} / "
                                        f"{_pct((k.get('kurz') or {}).get('holdout_champion'), 3)}",
                                    "Regeln erfüllt": " ".join(("✓" if b_ else "✗" if b_ is False else "·") + str(n)
                                                               for n, _, b_, _ in k.get("regeln") or []),
                                    "Begründung": " · ".join(f"{n} {name}: {t}" for n, name, b_, t in
                                                             k.get("regeln") or [] if b_ is False) or "–"}
                                   for k in ka.values()]), hide_index=True, width="stretch", key=P + "cc_tab")
    else:
        st.caption("Noch kein Challenger getestet – der wöchentliche Lauf (Workflow „Signal Intelligence“) startet "
                   "sonntags oder manuell unter Actions.")
    olog, _ = _lesen(h, "asio_opt", {})
    ein = list(reversed((olog or {}).get("eintraege") or []))
    if ein:
        ok, nr = SIG.kette_pruefen(olog)
        with st.expander(f"Optimierungslog ({len(ein)} Einträge, " + ("unverändert" if ok else f"⚠️ ab {nr} verändert")
                         + ")"):
            st.dataframe(pd.DataFrame([{"Zeit": _zeit(e["daten"].get("zeit") or e.get("zeit")), "Art": e["art"],
                                        "Variante": e["signal_id"], "Ergebnis": e["daten"].get("status")
                                        or e["daten"].get("grund") or e["daten"].get("von") or "",
                                        "durch": e["daten"].get("wer") or "ASIO"} for e in ein[:300]]),
                         hide_index=True, width="stretch", key=P + "cc_log")


AGENT_ICON = {"aktiv": "🟢 aktiv", "gestört": "🔴 gestört", "noch nicht nachgewiesen": "⚪ noch nicht nachgewiesen"}


def _bereich_asio(h):
    """ASIO Etappe 5: Signal-Intelligence-Dashboard - Agentenstatus, Kennzahlen, Warnungen, Optimierung, Selbsttest."""
    import pandas as pd
    import plotly.graph_objects as go
    import ti_asio as ASIO
    import ti_asio_bericht as B
    import ti_asio_lebenszyklus as LZ
    jetzt = datetime.datetime.now(datetime.timezone.utc)

    def lesen(p, d):
        return h["lesen"](p, d)[0]
    rk = _rekonstruktion()
    d = B.inhalt(lesen, jetzt, jetzt - datetime.timedelta(days=30), jetzt, rk)
    n15, nw = B.naechste_laeufe(jetzt)
    herz = ((lesen(B.TRIGGER, {}) or {}).get("asio") or {})
    st.markdown(f"### {AGENT_ICON.get(d['status'], d['status'])}")
    st.caption(f"Letzte Agentenaktivität: {_zeit(herz.get('zeit'))} · neu {herz.get('neu', '–')}, Prüfungen "
               f"{herz.get('pruefungen', '–')}  \nNächster Lauf: {_zeit(n15.isoformat())} · Wochenlauf + Berichte: "
               f"{_zeit(nw.isoformat())}  \n„aktiv“ erscheint nur, wenn ein Lauf nachweislich stattgefunden hat und "
               "alle Selbsttests bestehen.")
    g = d["gesamt"]
    st.markdown(_raster([
        ("Signale live gesamt", str(g["registriert"]), "seit Start der Protokollierung"),
        ("aktiv (offen)", str(g["offen"]), None), ("abgeschlossen", str(g["abgeschlossen"]), None),
        ("✅ erfolgreich", str(g["klassen"]["erfolgreich"]), None),
        ("❌ fehlerhaft", str(g["klassen"]["fehlerhaft"]), None),
        ("❔ nicht bewertbar", str(g["klassen"]["nicht bewertbar"]), None),
        ("Trefferquote live", _q(g["quote"]), None), ("Ø je Signal live", _pct(g["mittel"], 3), None),
        ("Profit Factor live", "–" if g["pf"] is None else _de(g["pf"], 2), None),
        ("Ø Signalstärke", "–" if g["staerke"] is None else _de(g["staerke"], 3), None),
        ("historisch bewertet", f"{d['rekon_n']:,}".replace(",", "."), "rekonstruiert + live")]),
        unsafe_allow_html=True)

    # Warnungen
    warn = []
    for n, ok, t in d["test"]:
        if ok is False:
            warn.append(f"🔴 Selbsttest {n}: {t}")
    for kk in ((d["lz"] or {}).get("vorschlaege") or {}):
        warn.append(f"🔓 Freigabe nötig (Lebenszyklus): {_muster_text(LZ._teile(kk))}")
    for kk in (d["reg"].get("kandidaten") or {}).values():
        if kk["status"] == "freigabefähig":
            warn.append(f"🧪 Challenger freigabefähig: {kk['text']}")
    for z in d["ub"]["drift"]:
        if z["drift"]["status"] == "verschlechtert":
            warn.append(f"📉 Qualität verschlechtert: {_muster_text(z['gruppe'])}")
    with st.container(border=True):
        st.markdown("**Aktuelle Warnmeldungen**")
        for w in warn or ["Keine."]:
            st.caption(w)
    sp = st.container(key=P + "zwei_asio").columns(2)
    with sp[0].container(border=True):
        st.markdown("**Stärkste Signaltechniken** (belegt im Plus)")
        for z in d["ub"]["staerkste"][:5] or []:
            st.caption(f"🟢 {_muster_text(z['gruppe'])}: Ø {_pct(z['mittel'], 3)}, n={z['n_eff']}")
        if not d["ub"]["staerkste"]:
            st.caption("Keine nach Korrektur für Mehrfachtests belegt.")
        st.markdown("**Schwächste / wiederkehrende Fehlsignale**")
        for z in (d["ub"]["schwaechste"] + d["ub"]["fehlsignale"])[:6]:
            st.caption(f"🔴 {_muster_text(z['gruppe'])}: Ø {_pct(z['mittel'], 3)}, {_q(z.get('fehlquote'))} fehlerhaft, "
                       f"n={z['n_eff']}")
    with sp[1].container(border=True):
        mu = (d["lz"] or {}).get("muster") or {}
        st.markdown("**Gesperrte / eingeschränkte Muster**")
        for kk, v in mu.items():
            if v["status"] == "gesperrt" or v.get("nur_mit_trend"):
                st.caption(("⛔ " if v["status"] == "gesperrt" else "↗ nur mit Trend: ") + _muster_text(LZ._teile(kk)))
        if not any(v["status"] == "gesperrt" or v.get("nur_mit_trend") for v in mu.values()):
            st.caption("Keine.")
        reg = d["reg"]
        st.markdown("**Champion / Challenger**")
        st.caption(f"aktiv: {(reg.get('aktiv') or {}).get('text') or 'Standard'} · getestet "
                   f"{len(reg.get('getestet') or [])} · freigabefähig "
                   f"{sum(1 for x in (reg.get('kandidaten') or {}).values() if x['status'] == 'freigabefähig')} · "
                   f"letzter Wochenlauf {_zeit(reg.get('letzter_lauf'))}")
    jv = d["jahre"]
    if jv:
        fig = go.Figure()
        fig.add_bar(x=[j["jahr"] for j in jv], y=[(j["mittel"] or 0) * 100 for j in jv], name="Ø je Signal (%)",
                    marker_color=["#16a34a" if (j["mittel"] or 0) > 0 else "#dc2626" for j in jv])
        fig.add_scatter(x=[j["jahr"] for j in jv], y=[(j["quote"] or 0) * 100 for j in jv], name="Trefferquote (%)",
                        yaxis="y2", mode="lines+markers", line={"color": "#4f46e5"})
        fig.update_layout(height=280, margin={"l": 10, "r": 10, "t": 30, "b": 10},
                          title={"text": "Signalqualität im Zeitverlauf (alle Muster, unabhängige Fälle)",
                                 "font": {"size": 13}}, yaxis={"title": "Ø %"},
                          yaxis2={"title": "Treffer %", "overlaying": "y", "side": "right", "range": [0, 100]},
                          legend={"orientation": "h", "y": -0.25})
        st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "asio_jahre", config={"displayModeBar": False})
    st.markdown("**Selbsttest**")
    st.dataframe(pd.DataFrame([{"Prüfung": n, "Ergebnis": "✓ ok" if ok else "✗ Fehler" if ok is False else "· nicht prüfbar",
                                "Details": t} for n, ok, t in d["test"]]), hide_index=True, width="stretch",
                 key=P + "asio_test")
    b = st.columns(2)
    if b[0].button("Monatsbericht (laufender Monat) als PDF erzeugen", key=P + "asio_pdf_btn",
                   icon=":material/picture_as_pdf:"):
        von = jetzt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        dd = B.inhalt(lesen, jetzt, von, jetzt, rk)
        st.session_state[P + "asio_pdf"] = B.pdf_bericht(dd, f"ASIO-Bericht {von:%m/%Y} (bis heute)")
    if st.session_state.get(P + "asio_pdf"):
        b[1].download_button("PDF herunterladen", st.session_state[P + "asio_pdf"], "ASIO_Bericht.pdf",
                             "application/pdf", key=P + "asio_pdf_dl", icon=":material/download:")
    elif P + "asio_pdf" in st.session_state:
        b[1].caption("PDF-Erzeugung ist in der App nicht verfügbar (matplotlib fehlt) – der Monatsbericht kommt als "
                     "PDF per Mail aus dem Wochenlauf.")
    st.caption("Wochenbericht jeden Sonntag per Mail, Monatsbericht als PDF im ersten Wochenlauf eines Monats. "
               "Alle Zahlen beschreibend und simuliert, ohne Kosten. Keine Anlageberatung, keine Orders. "
               f"ASIO-Log: {ASIO.PFAD}")


def _bereich_qualitaet(h):
    """ASIO Etappe 2: Statistik je Signalmuster, Ursachen, Qualitaetsveraenderung, Kalibrierung."""
    import pandas as pd
    import plotly.graph_objects as go
    import ti_asio_analyse as X
    import ti_intraday as I
    import ti_trigger as TR
    log, _ = _lesen(h, "asio", {})
    alle = X.faelle_sammeln(_rekonstruktion(), log)
    if not alle:
        st.info("Noch keine bewerteten Signale.")
        return
    st.caption("Alle bisherigen Trigger, bewertet nach den festen Regeln v1 (rekonstruiert + live). Statistik nur auf "
               "**unabhängigen** Fällen: Mehrere Trigger derselben Marktbewegung zählen einmal. Signifikanz mit "
               "Korrektur für viele gleichzeitige Tests (Benjamini-Hochberg). Ohne Kosten. Beschreibend – kein "
               "Wahrscheinlichkeitsversprechen.")
    idx = st.segmented_control("Index", ["alle"] + list(I.INDIZES), default="alle", key=P + "q_idx",
                               format_func=lambda s_: "Beide" if s_ == "alle" else I.INDIZES[s_]["name"]) or "alle"
    ebs = st.multiselect("Ebenen", TR.EBENEN, default=TR.EBENEN, format_func=TR.EBENE_NAME.get, key=P + "q_eb")
    f = st.columns(2)
    ri = f[0].selectbox("Richtung", ["beide", "long", "short"], key=P + "q_ri")
    art = f[1].selectbox("Muster nach", list(X.GRUPPIERUNG), format_func=X.GRUPPIERUNG.get, key=P + "q_art")
    faelle = [x for x in alle if (idx == "alle" or x["index"] == idx) and x["ebene"] in ebs
              and (ri == "beide" or x["richtung"] == ri)]
    if not faelle:
        st.info("Keine Fälle mit diesen Filtern.")
        return
    _lebenszyklus(h)
    _optimierung(h)
    zeilen = X.gruppen(faelle, art)
    ub = X.ueberblick(faelle)
    st.markdown(_raster([
        ("Bewertete Trigger", f"{len(faelle):,}".replace(",", "."),
         f"davon live {sum(1 for x in faelle if x.get('quelle') == 'live')}"),
        ("Muster belegt positiv", str(sum(1 for z in zeilen if z["bewertung"] == "belegt positiv")), "in der Tabelle"),
        ("Muster belegt negativ", str(sum(1 for z in zeilen if z["bewertung"] == "belegt negativ")), "in der Tabelle"),
        ("Qualität verschlechtert", str(sum(1 for z in zeilen if (z.get("drift") or {}).get("status") ==
                                            "verschlechtert")), "in der Tabelle")]), unsafe_allow_html=True)

    sp = st.container(key=P + "zwei_q").columns(2)
    with sp[0].container(border=True):
        st.markdown("**Stärkste Muster** (belegt im Plus)")
        if ub["staerkste"]:
            for z in ub["staerkste"][:5]:
                st.caption(f"🟢 {_muster_text(z['gruppe'])}: Ø {_pct(z['mittel'], 3)}, {_q(z['quote'])} Treffer, "
                           f"n={z['n_eff']}")
        else:
            st.caption("Kein Muster ist nach Korrektur für Mehrfachtests belegt im Plus.")
        st.markdown("**Schwächste Muster** (belegt im Minus)")
        if ub["schwaechste"]:
            for z in ub["schwaechste"][:5]:
                st.caption(f"🔴 {_muster_text(z['gruppe'])}: Ø {_pct(z['mittel'], 3)}, n={z['n_eff']}")
        else:
            st.caption("Kein Muster ist nach Korrektur belegt im Minus.")
    with sp[1].container(border=True):
        st.markdown("**Wiederkehrende Fehlsignale** (≥ 50 % fehlerhaft, mind. 30 unabhängige Fälle)")
        for z in ub["fehlsignale"][:5] or []:
            st.caption(f"❌ {_muster_text(z['gruppe'])}: {_q(z['fehlquote'])} fehlerhaft, n={z['n_eff']}")
        if not ub["fehlsignale"]:
            st.caption("Keine.")
        st.markdown("**Qualitätsveränderung** (letzte 2 Jahre vs. davor, p < 0,05)")
        for z in ub["drift"][:6]:
            d = z["drift"]
            st.caption(f"{DRIFT_ICON[d['status']]}: {_muster_text(z['gruppe'])} – Ø {_pct(d['mittel_alt'], 3)} → "
                       f"{_pct(d['mittel_neu'], 3)} ({d['n_alt']} → {d['n_neu']} Fälle)")
        if not ub["drift"]:
            st.caption("Keine signifikante Veränderung.")

    st.markdown(f"#### Muster: {X.GRUPPIERUNG[art]}")
    df = _gruppen_df(zeilen)
    st.dataframe(df, hide_index=True, width="stretch", key=P + "q_tab", height=min(520, 40 + 35 * len(df)))
    st.download_button("Tabelle als CSV", df.to_csv(index=False).encode("utf-8"), "signal_qualitaet.csv", "text/csv",
                       key=P + "q_csv", icon=":material/download:")

    # Detail je Muster
    namen = [_muster_text(z["gruppe"]) for z in zeilen]
    wahl = st.selectbox("Muster im Detail", namen, key=P + "q_wahl")
    z = zeilen[namen.index(wahl)] if wahl in namen else zeilen[0]
    dr = X.staerke_drittel(faelle)
    teil = [x for x in faelle if z["gruppe"] in X.schluessel(x, art, dr)]
    jv = X.jahresverlauf(teil)
    if jv:
        fig = go.Figure()
        fig.add_bar(x=[j["jahr"] for j in jv], y=[(j["mittel"] or 0) * 100 for j in jv], name="Ø je Signal (%)",
                    marker_color=["#16a34a" if (j["mittel"] or 0) > 0 else "#dc2626" for j in jv],
                    customdata=[j["n_eff"] for j in jv], hovertemplate="%{x}: %{y:.3f} % · n=%{customdata}<extra></extra>")
        fig.add_scatter(x=[j["jahr"] for j in jv], y=[(j["quote"] or 0) * 100 for j in jv], name="Trefferquote (%)",
                        yaxis="y2", mode="lines+markers", line={"color": "#4f46e5"})
        fig.update_layout(height=300, margin={"l": 10, "r": 10, "t": 30, "b": 10}, title={"text": "Qualität im Zeitverlauf",
                                                                                       "font": {"size": 14}},
                          yaxis={"title": "Ø %"}, yaxis2={"title": "Treffer %", "overlaying": "y", "side": "right",
                                                          "range": [0, 100]}, legend={"orientation": "h", "y": -0.2})
        st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "q_jahre", config={"displayModeBar": False})
    u = X.ursachen(teil)
    if u:
        st.markdown("**Ursachen von Fehlsignalen** (vor dem Signal bekannte Merkmale)")
        st.dataframe(pd.DataFrame([{"Merkmal": x["text"], "Fälle mit Merkmal": x["n_mit"],
                                    "Fehlerquote mit": _q(x["fehlquote_mit"]), "ohne": _q(x["fehlquote_ohne"]),
                                    "Ø mit / ohne": f"{_pct(x['mittel_mit'], 3)} / {_pct(x['mittel_ohne'], 3)}",
                                    "Einordnung": ("⚠️ systematisch" if x["systematisch"] else x["einordnung"])}
                                   for x in u]), hide_index=True, width="stretch", key=P + "q_urs")
    vm = X.verlaufsmuster(teil)
    if vm:
        st.caption("Wie die Fehlsignale scheiterten: " + " · ".join(f"{x['text']}: {_q(x['anteil'])}" for x in vm)
                   + ". Nachrichten/Termine sind nicht angebunden und können nicht als Ursache erkannt werden.")

    st.markdown("#### Kalibrierung: Bringen stärkere Signale bessere Ergebnisse?")
    kal = X.kalibrierung(faelle)
    st.dataframe(pd.DataFrame([{"Muster": _muster_text(x["gruppe"]),
                                **{f"Ø {s_} (n)": f"{_pct(x[s_].get('mittel'), 3)} ({x[s_].get('n_eff', 0)})"
                                   for s_ in ("schwach", "mittel", "stark")}, "Aussage": x["aussage"]} for x in kal]),
                 hide_index=True, width="stretch", key=P + "q_kal")
    st.caption("Stärke = Summe der gewichteten Signale beim Auslösen, je Muster in Drittel geteilt. Verglichen wird das "
               "stärkste mit dem schwächsten Drittel (Welch-Test, p < 0,05). „kein belegter Unterschied“ heißt: eine "
               "höhere Signalstärke war früher kein verlässlicher Hinweis auf ein besseres Ergebnis.")


def _kz_text(k, basis=True):
    if not k or not k.get("n"):
        return "–"
    t = f"{k['n']} / {_q(k.get('quote'))}"
    if basis and k.get("basis_quote") is not None:
        t += f" ({_q(k['basis_quote'])})"
    return t + f" / {_pct(k.get('mittel'), 2)}"


def _bereich_super(scan, kurz=False):
    """Super-Chancen: heute feuernde, historisch gepruefte Kombi-Signale - und die besten geprueften Kombinationen."""
    import pandas as pd
    import ti_kombi as KOMBI
    kd = KOMBI.laden()
    heute = [(e, r) for e in scan.get("werte") or [] for r in ("long", "short") if (e.get(r) or {}).get("kombis")]
    st.markdown("**🚀 Super-Chancen heute** – Kombinationen, die früher erfolgreich waren und es im Testzeitraum ab "
                f"{kd.get('teilung', '–')} geblieben sind")
    if not heute:
        st.caption("Heute feuert keine historisch geprüfte Kombination.")
    for e, r in heute:
        _detail(e, r)
        for k in e[r]["kombis"]:
            st.caption(f"✔ {k['text']} · Lernzeitraum {k['lern']['n']} Fälle, Ø {_pct(k['lern']['mittel'])} · Test "
                       f"{k['test']['n']} Fälle, Ø {_pct(k['test']['mittel'])}, {_q(k['test']['quote'])} positiv "
                       f"(Basis {_q(k['test']['basis_quote'])}) – Rendite nach 20 Handelstagen")
        st.button("Chart öffnen", key=P + f"sup_{e['symbol']}_{r}_btn", type="tertiary", on_click=_waehlen,
                  args=(e["symbol"], r))
    if kurz:
        return
    ks = kd.get("kombis") or []
    st.markdown(f"**Historisch geprüfte Kombinationen** ({len(ks)} gezeigt · {kd.get('geprueft', 0)} geprüft · "
                f"{kd.get('lern_bestanden', 0)} bestanden den Lernzeitraum · {kd.get('test_bestanden', 0)} auch den Test)")
    if ks:
        st.dataframe(pd.DataFrame([{
            "Richtung": "▲ Long" if k["richtung"] == "long" else "▼ Short", "Kombination": k["text"],
            "Lern: Fälle": k["lern"]["n"], "Lern: Ø 20 T.": _pct(k["lern"]["mittel"]),
            "Test: Fälle": k["test"]["n"], "Test: Ø 20 T.": _pct(k["test"]["mittel"]),
            "Test: positiv": _q(k["test"]["quote"]), "Basis": _q(k["test"]["basis_quote"]),
            "Test: t-Wert": f"{k['test']['t']:.1f}",
            **{f"{n}: Fälle / Ø": (f"{((k.get('je_wert') or {}).get(sym) or {}).get('n', 0)} / "
                                   f"{_pct(((k.get('je_wert') or {}).get(sym) or {}).get('mittel'))}")
               for sym, n in (("^NDX", "NDX"), ("^GDAXI", "DAX"))}} for k in ks]),
            hide_index=True, width="stretch", key=P + "kombis")
    else:
        st.info("Keine Kombination hat Lern- und Testzeitraum bestanden – derzeit gibt es keine automatischen "
                "Kombi-Signale.")
    nur = kd.get("nur_lern") or []
    if nur:
        with st.expander(f"Im Lernzeitraum auffällig, im Test nicht bestätigt ({len(nur)}) – keine Signale"):
            st.dataframe(pd.DataFrame([{
                "Richtung": "▲ Long" if k["richtung"] == "long" else "▼ Short", "Kombination": k["text"],
                "Lern: Fälle": k["lern"]["n"], "Lern: Ø 20 T.": _pct(k["lern"]["mittel"]),
                "Test: Fälle": k["test"]["n"], "Test: Ø 20 T.": _pct(k["test"]["mittel"])} for k in nur]),
                hide_index=True, width="stretch", key=P + "kombis_nur")
    regeln = kd.get("regeln") or {}
    st.caption(f"Regeln (vorab festgelegt): Rendite nach {regeln.get('horizont', 20)} Handelstagen nach Kosten, je Wert "
               f"höchstens ein Fall alle {regeln.get('abstand', 20)} Tage; Lernzeitraum mind. {regeln.get('lern_min')} "
               f"Fälle, t-Wert ≥ {regeln.get('lern_t')} und im Plus; Test mind. {regeln.get('test_min')} Fälle und t-Wert ≥ "
               f"{regeln.get('test_t')} und im Plus. Bei so vielen geprüften Kombinationen kann Einzelnes auch Zufall sein. Keine "
               "Anlageberatung.")


def _bereich_historie(h, scan):
    """Was war taeglich los? Alle Signale und Kombi-Signale der letzten Jahre je Index mit spaeterer Entwicklung."""
    import pandas as pd
    import ti_kombi as KOMBI
    ss = st.session_state
    idx = [e for e in scan.get("werte") or [] if e.get("klasse") == "index"] or [
        {"symbol": s_, "name": n_} for s_, n_ in TD.INDIZES]
    namen = {e["symbol"]: e["name"] for e in idx}
    sp = st.columns(2)
    sym = sp[0].selectbox("Index", list(namen), format_func=namen.get, key=P + "hist_idx")
    jahre = sp[1].segmented_control("Zeitraum", [1, 3, 5, 10], format_func=lambda j: f"{j} J.", key=P + "hist_j",
                                    default=3) or 3
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cache = ss.setdefault(P + "kerzen", {})
    for s_ in (sym, TD.VIX):
        if s_ not in cache:
            with st.spinner(f"Lade {s_} …"):
                cache[s_] = TD.kerzen_abrufen(s_, h["get"], jetzt)
    k = cache[sym].get("kerzen") or []
    if len(k) < 260:
        st.warning("Keine ausreichenden Kerzen.")
        return
    ind = T.indikatoren(k)
    T.vix_ausrichten(ind, cache[TD.VIX].get("kerzen") or [])
    s = T.setups(ind)
    ab = (jetzt.date() - datetime.timedelta(days=365 * jahre)).isoformat()
    tage = KOMBI.verlauf(ind, s, ab=ab)
    nl = sum(1 for t in tage if t["long"])
    ns = sum(1 for t in tage if t["short"])
    beide = sum(1 for t in tage if t["long"] and t["short"])
    nk = sum(1 for t in tage if t["kombis"])
    st.caption(f"{len(tage)} Tage mit Signalen seit {ab}: {nl} mit Long-, {ns} mit Short-Signalen, {beide} mit beiden "
               f"Richtungen zugleich, {nk} mit geprüftem Kombi-Signal. Rendite ab Eröffnung des Folgetags bis zum "
               "Schluss nach 5/20/60 Handelstagen (vor Kosten).")
    nur_k = st.toggle("Nur Tage mit Kombi-Signal", key=P + "hist_nurk")
    zeilen = []
    for t in reversed(tage):
        if nur_k and not t["kombis"]:
            continue
        zeilen.append({"Datum": t["datum"], "Schluss": _de(t["kurs"]),
                       "Long-Signale": ", ".join(T.NAMEN.get(x, x) + ("" if st_ == 2 else " (früh)")
                                                 for x, st_ in t["long"]) or "–",
                       "Short-Signale": ", ".join(T.NAMEN.get(x, x) + ("" if st_ == 2 else " (früh)")
                                                  for x, st_ in t["short"]) or "–",
                       "Kombi-Signal": "; ".join(("▲ " if kk["richtung"] == "long" else "▼ ") + kk["text"]
                                                 for kk in t["kombis"]) or "–",
                       "5 T.": _pct(t["fw"][5]), "20 T.": _pct(t["fw"][20]), "60 T.": _pct(t["fw"][60])})
    if zeilen:
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + "hist_tab", height=420)
    else:
        st.caption("Keine Tage mit diesen Signalen im Zeitraum.")
    kz = {}
    for t in tage:
        for kk in t["kombis"]:
            if t["fw"][20] is None:
                continue
            v = kz.setdefault((kk["richtung"], kk["text"]), [])
            v.append(t["fw"][20] if kk["richtung"] == "long" else -t["fw"][20])
    if kz:
        st.markdown("**Kombi-Signale in diesem Zeitraum (dieser Index)**")
        st.dataframe(pd.DataFrame([{"Richtung": r_, "Kombination": tx, "Tage": len(v),
                                    "Ø 20 T. (in Signalrichtung)": _pct(sum(v) / len(v)),
                                    "positiv": _q(sum(1 for x in v if x > 0) / len(v))}
                                   for (r_, tx), v in sorted(kz.items(), key=lambda kv: -len(kv[1]))]),
                     hide_index=True, width="stretch", key=P + "hist_kombi")
        st.caption("Aufeinanderfolgende Tage desselben Signals überlappen – die Zahlen dienen der Anschauung; die "
                   "statistische Prüfung steht unter „Super-Chancen“.")


def _bereich_indizes(scan):
    """Alle Signal-Ideen je ausgewaehltem Index: heute aktiv?, zuletzt, Backtest bei diesem Index und ueber alle Werte."""
    import pandas as pd
    stat = _statistik()
    sets = stat.get("setups") or {}
    werte = [e for e in scan.get("werte") or [] if e.get("klasse") == "index"]
    if not werte:
        st.caption("Im letzten Scan ist kein Index enthalten.")
        return
    st.caption(f"Backtest: Testzeitraum ab {stat.get('teilung', '–')} (Out-of-Sample), bestätigte Stufe, Trades mit "
               "Stop/Ziel 2/60 Tage nach Kosten. Wenige Trades sind nicht aussagekräftig. Keine Anlageberatung.")
    for e in werte:
        st.markdown(f"#### {_e(e['name'])} · {_de((e.get('technik') or {}).get('kurs'))} "
                    f"({_e((e.get('technik') or {}).get('datum'))}) · {_e((e.get('technik') or {}).get('marktphase'))}")
        zeilen = []
        for sid in T.LONG + T.SHORT:
            info = (e.get("setups_alle") or {}).get(sid) or {}
            x = ((sets.get(sid) or {}).get("je_wert") or {}).get(e["symbol"], {}).get("bestaetigt_test") or {}
            a = ((sets.get(sid) or {}).get("alle") or {}).get("bestaetigt_test") or {}
            heute = {2: "✔ bestätigt", 1: "◐ früh"}.get(info.get("heute"), "–")
            zeilen.append({"Signal": KURZ.get(sid, sid), "Richtung": "▲ Long" if sid.startswith("L_") else "▼ Short",
                           "Heute": heute,
                           "Zuletzt": (f"{info['zuletzt']} ({'bestätigt' if info.get('zuletzt_stufe') == 2 else 'früh'})"
                                       if info.get("zuletzt") else "–"),
                           "Test hier: Trades": x.get("trades", 0), "Trefferquote": _q(x.get("trefferquote")),
                           "Ø R": f"{x['mittel_r']:+.2f}" if x.get("mittel_r") is not None else "–",
                           "Alle Werte: Trades": a.get("trades", 0),
                           "Alle: Ø R": f"{a['mittel_r']:+.2f}" if a.get("mittel_r") is not None else "–",
                           "_heute": info.get("heute") or 0})
        zeilen.sort(key=lambda z: -z["_heute"])
        st.dataframe(pd.DataFrame(zeilen).drop(columns=["_heute"]), hide_index=True, width="stretch",
                     key=P + f"idx_{e['symbol']}")
        aktiv_ = [z for z in zeilen if z["_heute"]]
        st.caption("Heute aktiv: " + (", ".join(f"{z['Signal']} ({z['Richtung'][2:]}, {z['Heute'][2:]})" for z in aktiv_)
                                      or "keine Signale") + " · Erklärungen der Signale unter „Berechnung“ unten.")
        st.button("Chart öffnen", key=P + f"idx_ch_{e['symbol']}_btn", type="tertiary", on_click=_waehlen,
                  args=(e["symbol"], "long" if e["long"]["score"] >= e["short"]["score"] else "short"))
    with st.expander("Berechnung der Signale"):
        for sid in T.LONG + T.SHORT:
            st.caption(f"**{KURZ.get(sid, sid)}** – {T.TEXT[sid]}")


# ---------------------------------------------------------------------------------------------------- Marktbewertung
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _bew_buffett_holen(_get, tag):
    import ti_bewertung as BW
    try:
        return BW.buffett_abrufen(_get, datetime.datetime.now(datetime.timezone.utc)), None
    except Exception as ex:
        return None, f"{type(ex).__name__}: {ex}"[:200]


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _bew_cape_holen(_get, tag):
    import ti_bewertung as BW
    return BW.cape_abrufen(_get, datetime.datetime.now(datetime.timezone.utc))


@st.cache_data(ttl=3600, show_spinner=False)
def _bew_index(_get, tag):
    import ti_bewertung as BW
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    e = TD.kerzen_abrufen(BW.INDEX, _get, jetzt, ab=jetzt.date() - datetime.timedelta(days=500), versuche=1, pause=0)
    return (e or {}).get("kerzen") or []


def _bew_speichern(h, teil, daten):
    if not h.get("speichern"):
        return False
    try:
        ok, _ = h["aktualisiere"](PFADE["bewertung"], lambda alt: dict(alt or {}, **{teil: daten}), {},
                                  "ti: Marktbewertung [skip ci]")
    except Exception:
        return False
    return bool(ok)


def _bew_kachel(titel, k, einheit, n=1):
    if not k:
        return (f'<div class="ti-kachel"><div class="t">{_e(titel)}</div><div class="w">–</div>'
                '<div class="d">keine Daten</div></div>')
    wert = _de(k["wert"], n) + einheit
    stand = (f"geschätzt {_e(k['datum'])} · offiziell {_de(k['offiziell'], n)}{einheit} ({_e(k['offiziell_datum'])})"
             if k["geschaetzt"] else f"Stand {_e(k['datum'])}")
    return (f'<div class="ti-kachel" style="border:1px solid {k["farbe"]}"><div class="t">{_e(titel)}</div>'
            f'<div class="w">{wert}{" ≈" if k["geschaetzt"] else ""}</div>'
            f'<div class="z" style="color:{k["farbe"]}">{_e(k["zone"])}</div>'
            f'<div class="d">{_de(k["perzentil"], 0)}. Perzentil seit {_e(str(k["seit"])[:4])} · Ø {_de(k["mittel"], n)}{einheit}'
            f' · Median {_de(k["median"], n)}{einheit} · Hoch {_de(k["max"], n)}{einheit} ({_e(str(k["max_datum"])[:7])})'
            f'<br>{stand}</div></div>')


def _bew_chart(reihe, k, titel, einheit, key):
    import plotly.graph_objects as go
    if not reihe:
        return
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[d for d, _ in reihe], y=[w for _, w in reihe], mode="lines", name=titel,
                             line=dict(color="#60a5fa", width=1.6),
                             hovertemplate="%{x}: %{y:.1f}" + einheit + "<extra></extra>"))
    fig.add_hline(y=k["mittel"], line=dict(color="#A9ACB0", dash="dot", width=1),
                  annotation_text=f"Ø {k['mittel']:.1f}{einheit}".replace(".", ","), annotation_position="top left")
    if k["geschaetzt"]:
        fig.add_trace(go.Scatter(x=[k["datum"]], y=[k["wert"]], mode="markers", name="geschätzt heute",
                                 marker=dict(color=k["farbe"], size=9, symbol="diamond"),
                                 hovertemplate="geschätzt %{x}: %{y:.1f}" + einheit + "<extra></extra>"))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), showlegend=False,
                      title=dict(text=titel, font=dict(size=13)))
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + key,
                    config={"displayModeBar": False})


def _bereich_bewertung(h):
    """Shiller-KGV (CAPE) und Buffett-Barometer fuer den US-Markt - Langfrist-Kontext, kein Trigger."""
    import ti_bewertung as BW
    ss = st.session_state
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    tag = jetzt.date().isoformat()
    daten, _ = _lesen(h, "bewertung", {})
    daten = dict(daten or {})
    if BW.braucht_abruf(daten.get("buffett"), jetzt, BW.MAX_ALTER_BUFFETT):
        neu, fehler = _bew_buffett_holen(h["get"], tag)
        if neu:
            daten["buffett"] = neu
            if not ss.get(P + "bew_buf_gespeichert") == tag:
                ss[P + "bew_buf_gespeichert"] = tag
                _bew_speichern(h, "buffett", neu)
        elif fehler:
            st.caption(f"⚠️ FRED nicht erreichbar ({_e(fehler)}) – " + ("zeige letzten gespeicherten Stand."
                                                                       if daten.get("buffett") else "keine Daten."))
    cape_fehler = None
    if BW.braucht_abruf(daten.get("cape"), jetzt, BW.MAX_ALTER_CAPE):
        neu, cape_fehler = _bew_cape_holen(h["get"], tag)
        if neu:
            daten["cape"] = neu
            if not ss.get(P + "bew_cape_gespeichert") == tag:
                ss[P + "bew_cape_gespeichert"] = tag
                _bew_speichern(h, "cape", neu)
    try:
        kerzen = _bew_index(h["get"], jetzt.strftime("%Y-%m-%d %H"))
    except Exception:
        kerzen = []
    buf, cape = daten.get("buffett") or {}, daten.get("cape") or {}
    k_buf = BW.kennzahl(buf.get("reihe"), BW.buffett_schaetzen(buf, kerzen))
    k_cape = BW.kennzahl(cape.get("cape"), BW.cape_schaetzen(cape, kerzen))
    st.markdown('<div class="ti-flex">' + _bew_kachel("Shiller-KGV (CAPE) · S&P 500", k_cape, "")
                + _bew_kachel("Buffett-Barometer · US-Aktien / BIP", k_buf, " %", 0) + "</div>",
                unsafe_allow_html=True)
    st.caption("Einordnung nach Perzentil der eigenen Historie: unter 20 historisch günstig · 20–60 durchschnittlich · "
               "60–85 erhöht · 85–95 hoch · ab 95 extrem hoch. ≈ = zwischen zwei Datenständen über den S&P 500 "
               "fortgeschrieben (Gewinne bzw. BIP unverändert angenommen).")
    st.markdown('<div class="ti-banner">ℹ️ Bewertungskennzahlen taugen nicht für das Timing der nächsten Wochen oder '
                'Monate – Märkte können lange teuer bleiben oder noch teurer werden. Aussagekräftig sind sie für die '
                'Renditeerwartung der nächsten ~10 Jahre. Deshalb lösen sie keine Trigger und keine Mails aus. '
                'Keine Anlageberatung.</div>', unsafe_allow_html=True)
    with st.container(key=P + "zwei_bew"):
        sp = st.columns(2)
        with sp[0]:
            if k_cape:
                _bew_chart(cape["cape"], k_cape, "Shiller-KGV (CAPE) seit " + cape["cape"][0][0][:4], "", "bew_cape")
                st.caption(f"Quelle: Robert Shiller, ie_data ({_e(cape.get('quelle'))}, abgerufen "
                           f"{_zeit(cape.get('abruf'))}).")
        with sp[1]:
            if k_buf:
                _bew_chart(buf["reihe"], k_buf, "Buffett-Barometer seit " + buf["reihe"][0][0][:4], " %", "bew_buf")
                st.caption(f"Quelle: {_e(buf.get('quelle'))} (US-Notenbank, Quartalswerte mit ca. 2–3 Monaten "
                           f"Verzug; abgerufen {_zeit(buf.get('abruf'))}).")
    if cape_fehler or not k_cape:
        st.warning("Shiller-Daten konnten nicht automatisch geladen werden"
                   + (f" ({_e(cape_fehler)})" if cape_fehler else "") + ". "
                   + ("Angezeigt wird der zuletzt gespeicherte Stand. " if k_cape else "")
                   + "Du kannst die Datei ie_data.xls von shillerdata.com hier hochladen.")
    with st.expander("Shiller-Datei hochladen (ie_data.xls)", expanded=not k_cape):
        st.caption("Download auf shillerdata.com („U.S. Stock Markets 1871–Present and CAPE Ratio“). Die Datei wird "
                   "nur ausgelesen (Monat, S&P-Kurs, CAPE, reale Gesamtrendite) und als Zahlenreihe gespeichert.")
        f = st.file_uploader("ie_data.xls", type=["xls", "xlsx", "csv"], key=P + "bew_upload",
                             label_visibility="collapsed")
        if f is not None and ss.get(P + "bew_upload_name") != (f.name, f.size):
            try:
                neu = BW.cape_aus_datei(f.getvalue(), f.name)
            except ImportError:
                st.error("Zum Lesen von .xls fehlt das Paket xlrd – bitte als .xlsx speichern und erneut hochladen.")
            except Exception as ex:
                st.error(f"Datei nicht lesbar: {_e(str(ex)[:200])}")
            else:
                neu.update(quelle="hochgeladen: " + f.name[:60], abruf=jetzt.isoformat(timespec="seconds"))
                ss[P + "bew_upload_name"] = (f.name, f.size)
                if _bew_speichern(h, "cape", neu):
                    st.success(f"{len(neu['cape'])} Monatswerte gespeichert (bis {neu['cape'][-1][0]}).")
                    st.rerun()
                else:
                    st.error("Speichern im State-Repo nicht möglich.")
    tab = BW.rendite_nach_cape(cape) if cape else []
    if tab:
        import pandas as pd
        st.markdown("**Was folgte historisch? Reale Gesamtrendite p.a. über 10 Jahre je CAPE-Fünftel**")
        akt = k_cape["wert"] if k_cape else None
        st.dataframe(pd.DataFrame([{
            "CAPE von–bis": f"{_de(z['von'], 1)} – {_de(z['bis'], 1)}",
            "Monate": z["n"], "Ø real p.a.": _pct(z["mittel"]), "schlechteste": _pct(z["min"]),
            "beste": _pct(z["max"]),
            "heute": "◀ heute" if akt is not None and (z["von"] <= akt <= z["bis"] or (z is tab[-1] and akt > z["bis"]))
            else ""} for z in tab]), hide_index=True, width="stretch", key=P + "bew_rendite")
        st.caption("Real = nach Inflation, inkl. reinvestierter Dividenden (Shillers „Real Total Return Price“), "
                   "überlappende 10-Jahres-Zeiträume seit 1881. Die Spanne zeigt, wie unsicher der Zusammenhang im "
                   "Einzelfall ist; kein Versprechen für die Zukunft.")
    with st.expander("Was messen die beiden Kennzahlen?"):
        st.caption("**Shiller-KGV (CAPE):** S&P-500-Kurs geteilt durch den Durchschnitt der inflationsbereinigten "
                   "Gewinne der letzten 10 Jahre – glättet Konjunkturzyklen. **Buffett-Barometer:** Börsenwert der "
                   "US-Unternehmen im Verhältnis zur jährlichen Wirtschaftsleistung (BIP). Beide sind heute auch "
                   "strukturell höher als früher (globale Gewinne der US-Konzerne, niedrigere Zinsen, andere "
                   "Bilanzierung) – deshalb die Einordnung relativ zur Historie statt fester „fairer“ Werte.")


# ---------------------------------------------------------------------------------------------------- Seite
def seite(h):
    ss = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 🛰️ Trading Intelligence")
    st.caption("Analyse, Überwachung und Benachrichtigung – es werden keine Orders ausgeführt. Der Opportunity Score "
               "ist eine Bewertung, keine Erfolgswahrscheinlichkeit. Keine Anlageberatung.")
    modell = KAL.laden(S.AKTIVES_MODELL) or {}
    val = modell.get("validiert") or {}
    scan, _ = _lesen(h, "scan", {})
    db, _ = _lesen(h, "signale", SIG.leer())
    status, _ = _lesen(h, "status", {})
    einst, _ = _lesen(h, "einst", {})
    ein = dict(A.EINSTELLUNGEN, **(einst or {}))
    mind = ein.get("evidenz_min", "B")
    st.markdown('<div class="ti-banner">🛡️ <b>Evidenz-Gate:</b> E-Mails gibt es nur für Signale ab <b>Evidenzstufe '
                f'{_e(mind)}</b> ' + {"A": "(historisch gesichert im Plus)",
                                      "B": "(früher im Durchschnitt im Plus – nicht statistisch gesichert)",
                                      "C": "– also für alle Trigger aller Ebenen; jede Mail nennt die Evidenz (A gesichert, "
                                           "B im Schnitt im Plus, C früher im Minus)"}.get(mind, "")
                + '. Bewertet mit Kosten '
                f'{_pct_kurz(ein.get("kosten_intraday"))} intraday / {_pct_kurz(ein.get("kosten_tag"))} Tag je Trade. '
                f'Score-Modell {_e(modell.get("version"))}: '
                + (("validiert für " + ", ".join(r for r, v in val.items() if v)) if any(val.values())
                   else "nicht validiert – der Score ist nur eine Bewertung")
                + ".</div>" if ein.get("evidenz_gate", True) else
                '<div class="ti-banner">⚠️ Evidenz-Gate ausgeschaltet – Mails nach den bisherigen Regeln.</div>',
                unsafe_allow_html=True)
    sp = st.columns([3, 1], vertical_alignment="center")
    sp[0].caption(f"Letzter Scan: {_zeit(scan.get('zeit')) if scan else 'noch keiner'} · Systemzustand: "
                  f"{'✅ ok' if (status or {}).get('zustand') == 'ok' else '⛔ gestört' if status else '–'}")
    if sp[1].button("Scan jetzt starten", icon=":material/radar:", key=P + "scan_btn", width="stretch"):
        with st.spinner("Scan läuft (Kurse laden, 8 Agenten) – dauert etwa eine Minute …"):
            try:
                ok, text = scan_starten(h)
            except Exception as ex:
                ok, text = False, f"Scan fehlgeschlagen: {type(ex).__name__}"
        (st.success if ok else st.error)(text)
        if ok:
            st.rerun()
    q = getattr(st, "query_params", {})
    if q.get("extern_video") and not ss.get(P + "ext_link"):    # Link aus der Kanal-Agent-Mail: Formular vorbelegen
        ss[P + "ext_link"] = True
        ss[P + "ext_vor_video"] = q.get("extern_video")
        ss[P + "ext_vor_marken"] = [float(x) for x in str(q.get("extern_marken") or "").split(",") if x.strip().isdigit()]
        ss[P + "bereich"] = "Signalübersicht"
    if q.get("symbol") and not ss.get(P + "aus_link"):       # Link aus einer E-Mail: direkt zum Chart
        ss[P + "aus_link"] = True
        ss[P + "wahl"] = (q.get("symbol"), q.get("richtung") if q.get("richtung") in ("long", "short") else "long")
    wahl = ss.get(P + "wahl")
    if wahl and scan:
        e = next((x for x in scan.get("werte") or [] if x["symbol"] == wahl[0]), None)
        with st.container(border=True, key=P + "chartbox"):
            kopf = st.columns([4, 1], vertical_alignment="center")
            kopf[0].markdown(f"**Chart: {_e(e['name'] if e else wahl[0])} · {wahl[1].upper()}**")
            if kopf[1].button("Schließen", key=P + "chart_zu_btn", type="tertiary"):
                ss.pop(P + "wahl", None)
                st.rerun()
            if e:
                _detail(e, wahl[1])
            _chart(h, wahl[0], e[wahl[1]] if e else None, wahl[1])
    if ss.get(P + "bereich") not in BEREICHE:
        ss[P + "bereich"] = "Signalübersicht"
    bereich = st.segmented_control("Bereich", BEREICHE, key=P + "bereich",
                                   label_visibility="collapsed") or "Signalübersicht"
    if bereich == "Trigger":
        _bereich_trigger(h, einst)
        return
    if bereich == "Signalübersicht":
        _bereich_signaluebersicht(h, einst)
        return
    if bereich == "Signal-Qualität":
        _bereich_qualitaet(h)
        return
    if bereich == "ASIO-Agent":
        _bereich_asio(h)
        return
    if bereich == "Marktbewertung":
        _bereich_bewertung(h)
        return
    if not scan and bereich not in ("Einstellungen", "Agenten", "Performance"):
        st.info("Noch kein Scan vorhanden – „Scan jetzt starten“ lädt die Kurse und lässt alle Agenten laufen.")
        return
    if bereich == "Übersicht":
        werte = scan.get("werte") or []
        stufen = [e[r]["entscheidung"]["stufe"] for e in werte for r in ("long", "short")]
        offen_n = len(SIG.offen(SIG.stand(db)))
        kach = [("Analysierte Werte", len(werte)), ("Frühwarnungen", stufen.count("fruehwarnung")),
                ("Einstiegsalarme", stufen.count("einstieg")), ("Aktive Signale", offen_n)]
        st.markdown('<div class="ti-raster">' + "".join(
            f'<div class="ti-kachel"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div></div>' for t, w in kach)
            + "</div>", unsafe_allow_html=True)
        stim = ((werte[0].get("makro") or {}).get("stimmung") if werte else {}) or {}
        if stim:
            st.caption(f"US-Marktstimmung: CNN Fear & Greed {_de(stim.get('fear_greed'), 1)} · VIX "
                       f"{_de(stim.get('vix'))} ({_de(stim.get('vix_perzentil'), 0)}. Perzentil, "
                       f"{stim.get('vix_richtung') or '–'})")
        _bereich_super(scan, kurz=True)
        _bereich_richtung(scan, "long")
    elif bereich == "Super-Chancen":
        _bereich_super(scan)
    elif bereich == "Historie":
        _bereich_historie(h, scan)
    elif bereich == "Indizes":
        _bereich_indizes(scan)
    elif bereich == "Scanner":
        _bereich_scanner(scan)
    elif bereich in ("Long", "Short"):
        _bereich_richtung(scan, bereich.lower())
    elif bereich == "Watchlist":
        _bereich_watchlist(scan)
    elif bereich == "Signale":
        _bereich_signale(db)
    elif bereich == "Performance":
        _bereich_performance(db, modell)
    elif bereich == "Agenten":
        _bereich_agenten(status)
    elif bereich == "E-Mails":
        mails, _ = _lesen(h, "mails", {"eintraege": []})
        _bereich_emails(scan, mails, status)
    elif bereich == "Einstellungen":
        _bereich_einstellungen(h, einst)
