"""Streamlit-Seite "📐 Trading-Analyse": Chart-Analyse (Tag/Woche/Monat), Strategie-Backtest, Positionsgroesse.
Kurse von Yahoo Finance (wie die Trading Intelligence). Rechenkern: trading_analyse.py. Keine Anlageberatung."""
import datetime
import html

import streamlit as st

import trading_analyse as A
import ui_stil as UI

P = "ta_"
CSS = """<style>
.ta-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .ta-raster { grid-template-columns:repeat(1, minmax(0,1fr)); } }
.ta-raster.klein { grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); }
@media (max-width: 760px) { .ta-raster.klein { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ta-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px;
    padding:10px 14px; min-width:0; }
.ta-karte.pos { border-color:rgba(74,222,128,.55); } .ta-karte.neg { border-color:rgba(248,113,113,.55); }
.ta-karte .t { color:#A9ACB0; font-size:.78rem; } .ta-karte .w { font-size:1.15rem; font-weight:700; }
.ta-karte .d { color:#C9CDD2; font-size:.82rem; line-height:1.45; overflow-wrap:anywhere; }
</style>"""
TEILE = ["Chart-Analyse", "Strategie-Backtest", "Positionsgröße"]


def _e(x):
    return html.escape(str(x))


def _de(x, n=2):
    return "–" if x is None else f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x, n=1):
    return "–" if x is None else f"{x * 100:+.{n}f} %".replace(".", ",")


@st.cache_data(ttl=900, show_spinner=False)
def _kerzen_cache(symbol):
    import requests

    import ti_daten as TD
    return TD.kerzen_abrufen(symbol, requests.get, datetime.datetime.now(datetime.timezone.utc))


def _kerzen(h, symbol):
    if h.get("get"):                                   # Tests: eigener Abruf
        import ti_daten as TD
        return TD.kerzen_abrufen(symbol, h["get"], datetime.datetime.now(datetime.timezone.utc))
    return _kerzen_cache(symbol)


def _suchen(h, begriff):
    import requests

    import ti_daten as TD
    try:
        q = TD.yahoo_suchen(begriff, h.get("get") or requests.get)
    except Exception:
        return []
    return [(x.get("symbol"), f"{x.get('shortname') or x.get('longname') or x.get('symbol')} · {x.get('symbol')} · "
                              f"{x.get('exchDisp') or x.get('exchange') or ''} · {x.get('typeDisp') or ''}")
            for x in q if x.get("symbol")]


def _wert_waehlen(h):
    ss = st.session_state
    if ss.get(P + "sym") is None:
        ss[P + "sym"], ss[P + "name"] = "^GDAXI", A.WERTE["^GDAXI"]
    schnell = st.segmented_control("Schnellauswahl", list(A.WERTE), format_func=A.WERTE.get, key=P + "schnell",
                                   default=None)
    if schnell and schnell != ss.get(P + "letzte_schnell"):
        ss[P + "sym"], ss[P + "name"], ss[P + "letzte_schnell"] = schnell, A.WERTE[schnell], schnell
    sp = st.columns([3, 1], vertical_alignment="bottom")
    begriff = sp[0].text_input("Suche (Name, Symbol oder ISIN)", key=P + "suche", max_chars=60,
                               placeholder="z. B. Apple, SAP.DE, US0378331005")
    if sp[1].button("Suchen", key=P + "suche_btn", width="stretch", icon=":material/search:") and begriff.strip():
        ss[P + "treffer"] = _suchen(h, begriff.strip())
    treffer = ss.get(P + "treffer") or []
    if treffer:
        wahl = st.selectbox("Treffer", [t[0] for t in treffer], format_func=dict(treffer).get, key=P + "treffer_wahl")
        if st.button("Übernehmen", key=P + "treffer_ok"):
            ss[P + "sym"], ss[P + "name"] = wahl, dict(treffer)[wahl].split(" · ")[0]
            ss[P + "treffer"] = []
            st.rerun()
    elif P + "treffer" in ss and begriff.strip():
        st.caption("Keine Treffer.")
    return ss[P + "sym"], ss[P + "name"]


def _zonen_text(z):
    return ", ".join(f"{_de(x['mitte'], 0)} ({x['beruehrungen']}×)" for x in z) or "–"


def _karte_zeitrahmen(z, a):
    if not a.get("ok"):
        return f"<div class='ta-karte'><div class='t'>{_e(A.ZEITRAHMEN[z])}</div><div class='d'>{_e(a.get('grund'))}</div></div>"
    kl = "pos" if a["bewertung"] > 0 else "neg" if a["bewertung"] < 0 else ""
    st_ = a["struktur"]
    d = [f"<b>{_e(a['trend'])}</b> – {_e(a['trend_text'])}", _e(a["macd"].get("text") or "MACD: zu wenig Historie"),
         f"Struktur: {_e(st_['text'])}" + (f" · <b>Strukturbruch {_e(st_['bruch'])}</b>" if st_.get("bruch") else ""),
         f"Unterstützungen: {_e(_zonen_text(a['unterstuetzungen']))}",
         f"Widerstände: {_e(_zonen_text(a['widerstaende']))}"]
    return (f"<div class='ta-karte {kl}'><div class='t'>{_e(A.ZEITRAHMEN[z])} · Stand {_e(a['datum'])}</div>"
            f"<div class='w'>{_e(a['bewertung_text'])}</div><div class='d'>{'<br>'.join(d)}</div></div>")


def _chart(kerzen, a_tag, name):
    import numpy as np
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    import ti_technik as T
    k = kerzen[-400:]
    o, h, lo, c = A._arrays(kerzen)
    s50, s200 = T.sma(c, 50)[-len(k):], T.sma(c, 200)[-len(k):]
    m, sig = (x[-len(k):] for x in A.macd(c))
    d = [x[0] for x in k]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.72, 0.28])
    fig.add_candlestick(x=d, open=[x[1] for x in k], high=[x[2] for x in k], low=[x[3] for x in k],
                        close=[x[4] for x in k], name=name, increasing_line_color="#4ADE80",
                        decreasing_line_color="#F87171", row=1, col=1)
    fig.add_scatter(x=d, y=s50, name="SMA 50", line=dict(color="#7C9CFF", width=1.2), row=1, col=1)
    fig.add_scatter(x=d, y=s200, name="SMA 200", line=dict(color="#F5B942", width=1.4), row=1, col=1)
    for z in (a_tag.get("unterstuetzungen") or [])[:2]:
        fig.add_hrect(y0=z["von"], y1=z["bis"] if z["bis"] > z["von"] else z["von"] * 1.001,
                      fillcolor="rgba(74,222,128,.18)", line_width=0, row=1, col=1)
    for z in (a_tag.get("widerstaende") or [])[:2]:
        fig.add_hrect(y0=z["von"], y1=z["bis"] if z["bis"] > z["von"] else z["von"] * 1.001,
                      fillcolor="rgba(248,113,113,.18)", line_width=0, row=1, col=1)
    hist = np.nan_to_num(m - sig)
    fig.add_bar(x=d, y=hist, name="Histogramm", marker_color=["#4ADE80" if v >= 0 else "#F87171" for v in hist],
                row=2, col=1)
    fig.add_scatter(x=d, y=m, name="MACD", line=dict(color="#7C9CFF", width=1), row=2, col=1)
    fig.add_scatter(x=d, y=sig, name="Signal", line=dict(color="#F97316", width=1), row=2, col=1)
    fig.update_layout(height=560, xaxis_rangeslider_visible=False, legend=dict(orientation="h", y=1.06),
                      margin=dict(l=8, r=8, t=30, b=8))
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "chart",
                    config={"displayModeBar": False})
    st.caption("Tageskerzen der letzten ~1,5 Jahre · grüne Flächen = nächste Unterstützungen, rote = Widerstände.")


def _analyse(kerzen, name):
    an = A.alle_zeitrahmen(kerzen)
    text, summe = A.gesamtbild(an)
    farbe = "pos" if summe > 0 else "neg" if summe < 0 else ""
    st.markdown(f"<div class='ta-raster'><div class='ta-karte {farbe}'><div class='t'>Gesamtbild Tag · Woche · Monat"
                f"</div><div class='w'>{_e(text)}</div></div></div>", unsafe_allow_html=True)
    st.markdown("<div class='ta-raster'>" + "".join(_karte_zeitrahmen(z, a) for z, a in an.items()) + "</div>",
                unsafe_allow_html=True)
    if an["T"].get("ok"):
        _chart(kerzen, an["T"], name)
    return an


def _backtest(kerzen):
    import pandas as pd
    import plotly.graph_objects as go
    sp = st.columns(2)
    strat = sp[0].selectbox("Strategie", list(A.STRATEGIEN), format_func=A.STRATEGIEN.get, key=P + "strat")
    jahre = sp[1].selectbox("Zeitraum", [3, 5, 10, 20, 0], format_func=lambda j: "alles" if not j else f"{j} Jahre",
                            index=2, key=P + "jahre")
    sp = st.columns(2)
    kosten = sp[0].number_input("Kosten je Kauf/Verkauf (%)", 0.0, 2.0, 0.1, 0.05, key=P + "kosten")
    stop = sp[1].number_input("Stop-Loss (% unter Einstieg, 0 = ohne)", 0.0, 50.0, 0.0, 1.0, key=P + "stop")
    start = None
    if jahre:
        start = (datetime.date.fromisoformat(kerzen[-1][0][:10]) - datetime.timedelta(days=365 * jahre)).isoformat()
    b = A.backtest(kerzen, strat, kosten / 100, (stop / 100) or None, start)
    if not b.get("ok"):
        st.info(b.get("grund"))
        return
    s, hh = b["strategie"], b["halten"]

    def karte(t, a_, b_, gut_hoeher=True, prozent=True):
        fa = _pct(a_) if prozent else _de(a_, 2)
        fb = _pct(b_) if prozent else _de(b_, 2)
        besser = a_ is not None and b_ is not None and ((a_ > b_) == gut_hoeher)
        return (f"<div class='ta-karte {'pos' if besser else ''}'><div class='t'>{_e(t)}</div><div class='w'>{fa}</div>"
                f"<div class='d'>Kaufen &amp; Halten: {fb}</div></div>")
    st.markdown("<div class='ta-raster klein'>" + karte("Rendite gesamt", s.get("gesamt"), hh.get("gesamt"))
                + karte("Rendite p. a.", s.get("cagr"), hh.get("cagr"))
                + karte("größter Rückgang", s.get("max_dd"), hh.get("max_dd"))
                + karte("Sharpe Ratio", s.get("sharpe"), hh.get("sharpe"), prozent=False)
                + f"<div class='ta-karte'><div class='t'>Trades</div><div class='w'>{s.get('trades')}</div>"
                  f"<div class='d'>Trefferquote {_pct(s.get('trefferquote'), 0).replace('+', '')} · Ø "
                  f"{_pct(s.get('avg_trade'))} · investiert {round(b['investiert_anteil'] * 100)} %</div></div></div>",
                unsafe_allow_html=True)
    fig = go.Figure()
    fig.add_scatter(x=b["datum"], y=[(x - 1) * 100 for x in b["kurve"]], name="Strategie",
                    line=dict(color="#7C9CFF", width=1.6))
    fig.add_scatter(x=b["datum"], y=[(x - 1) * 100 for x in b["kurve_halten"]], name="Kaufen & Halten",
                    line=dict(color="#A9ACB0", width=1.2))
    fig.update_layout(height=320, yaxis_title="Ergebnis %", legend=dict(orientation="h", y=1.1),
                      margin=dict(l=8, r=8, t=30, b=8))
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "bt_chart",
                    config={"displayModeBar": False})
    if b["trades"]:
        df = pd.DataFrame([{"Kauf": t["von"], "Einstieg": _de(t["einstieg"]), "Verkauf": t["bis"],
                            "Ausstieg": _de(t["ausstieg"]), "Grund": t["grund"], "Ergebnis": _pct(t["ergebnis"])}
                           for t in reversed(b["trades"])])
        st.dataframe(df, hide_index=True, width="stretch", key=P + "bt_tab", height=min(420, 40 + 35 * len(df)))
    st.caption(f"Zeitraum {b['von']} bis {b['bis']}. Signal am Tagesschluss, Kauf/Verkauf zur Eröffnung des nächsten "
               "Tages (kein Blick in die Zukunft); Kosten bei jedem Kauf und Verkauf; Stop im Tagesverlauf (bei einer "
               "Kurslücke zur Eröffnung). Nur Long. Vergangene Ergebnisse sind keine Garantie – keine Anlageberatung.")


def _position(an):
    ss = st.session_state
    a = an.get("T") or {}
    kurs = a.get("kurs") or 0.0
    sp = st.columns(2)
    konto = sp[0].number_input("Kontogröße", 0.0, 1e9, 10000.0, 500.0, key=P + "konto")
    risiko = sp[1].number_input("Risiko je Trade (% vom Konto)", 0.1, 10.0, 1.0, 0.1, key=P + "risiko")
    sp = st.columns(2)
    einstieg = sp[0].number_input("Einstieg", 0.0, 1e9, float(round(kurs, 2)), key=P + "einstieg")
    vor = A.stop_vorschlaege(a, einstieg) if einstieg else []
    if vor:
        wahl = st.segmented_control("Stop-Vorschlag aus der Tagesanalyse", [n for n, _ in vor], key=P + "stop_vor",
                                    default=None)
        if wahl and ss.get(P + "stop_vor_alt") != wahl:
            ss[P + "stop_wert"] = dict(vor)[wahl]
            ss[P + "stop_vor_alt"] = wahl
            st.rerun()
    if P + "stop_wert" not in ss:
        ss[P + "stop_wert"] = float(round(einstieg * 0.97, 2))
    stopk = sp[1].number_input("Stop", 0.0, 1e9, key=P + "stop_wert")
    p = A.positionsgroesse(konto, risiko, einstieg, stopk)
    if not p["ok"]:
        st.info(p["grund"])
        return
    st.markdown(
        "<div class='ta-raster klein'>"
        f"<div class='ta-karte pos'><div class='t'>Stückzahl ({_e(p['richtung'].upper())})</div>"
        f"<div class='w'>{p['stueck']}</div><div class='d'>exakt {_de(p['stueck_exakt'], 3)}</div></div>"
        f"<div class='ta-karte'><div class='t'>Positionswert</div><div class='w'>{_de(p['kapital'])}</div>"
        f"<div class='d'>{_pct(p['anteil']).replace('+', '')} des Kontos</div></div>"
        f"<div class='ta-karte'><div class='t'>Risiko bei Stop</div><div class='w'>{_de(p['risiko'])}</div>"
        f"<div class='d'>Abstand {_pct(p['stop_abstand'], 2).replace('+', '')} · {_de(p['risiko_je_stueck'])} je Stück"
        f"</div></div>"
        + "".join(f"<div class='ta-karte'><div class='t'>Ziel {z['r']}R</div><div class='w'>{_de(z['kurs'])}</div>"
                  f"<div class='d'>Gewinn {_de(z['gewinn'])}</div></div>" for z in p["ziele"])
        + "</div>", unsafe_allow_html=True)
    if p.get("hinweis"):
        st.warning(p["hinweis"])
    st.caption("Stückzahl so, dass ein ausgelöster Stop höchstens das gewählte Risiko kostet (ohne Kosten und "
               "Slippage). R = Abstand Einstieg–Stop. Keine Anlageberatung.")


def seite(h=None):
    h = h or {}
    ss = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 📐 Trading-Analyse")
    st.caption("Chart-Analyse über Tag, Woche und Monat, Strategie-Backtest und Positionsgröße für jeden Wert mit "
               "Yahoo-Kursen. Analyse-Werkzeug – keine Anlageberatung, es werden keine Orders ausgeführt.")
    sym, name = _wert_waehlen(h)
    e = _kerzen(h, sym) or {}
    kerzen = e.get("kerzen") or []
    if not kerzen:
        st.warning(f"Für {name} ({sym}) liegen keine Kurse vor ({e.get('fehler') or 'keine Daten'}).")
        return
    st.markdown(f"#### {_e(name)} · {_e(sym)} · {_de(float(kerzen[-1][4]))} ({_e(kerzen[-1][0][:10])})")
    if ss.get(P + "teil") not in TEILE:
        ss[P + "teil"] = TEILE[0]
    teil = st.segmented_control("Bereich", TEILE, key=P + "teil", label_visibility="collapsed") or TEILE[0]
    if teil == "Chart-Analyse":
        _analyse(kerzen, name)
    elif teil == "Strategie-Backtest":
        _backtest(kerzen)
    else:
        _position(A.alle_zeitrahmen(kerzen))
