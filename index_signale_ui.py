"""Streamlit-Seite "📶 Index-Signale": Signal-Matrix (EMA/SMA 50/100/200 in 15 Min bis Monat), Zielsystem mit
Widerstaenden/Unterstuetzungen, Chart mit beschrifteten Kursmarken (Linien, Gaps, Fibonacci, Hochs/Tiefs, Pivots,
eigene Marken) und eigene Marken/Fibonacci je Benutzer. Rechenkern: index_signale.py. Keine Anlageberatung.

h = {"get": requests.get, "lesen": gh_read, "aktualisiere": gh_aktualisiere, "pfad": eigene Datei, "speichern": bool}
"""
import concurrent.futures
import datetime
import html

import streamlit as st

import index_indikatoren as IND
import index_signale as S
import ui_stil as UI

P = "is_"
SYMBOLE = list(S.INDIZES)
NAME = {sym: v[1] for sym, v in S.INDIZES.items()}
FARBE = {"sb": "#16A34A", "b": "#4ADE80", "n": "#94A3B8", "s": "#F87171", "ss": "#DC2626", "x": "#4B5563"}
TEXT_FARBE = {"sb": "#ffffff", "b": "#0B1F12", "n": "#0F172A", "s": "#2A0B0B", "ss": "#ffffff", "x": "#E5E7EB"}
ARTEN_MARKEN = {"linie": "EMA/SMA-Linien", "gap": "Offene Gaps", "fib": "Fibonacci", "hochtief": "Hochs/Tiefs/JSK",
                "pivot": "Pivot-Punkte", "muster": "Muster (Doppeltop/-boden)", "eigene": "Eigene Marken"}
MARKEN_FARBE = {"linie": "#F5B942", "gap": "#60A5FA", "fib": "#A78BFA", "hochtief": "#E5E7EB", "pivot": "#94A3B8",
                "muster": "#FB923C", "eigene": "#F472B6"}
LINIEN_FARBE = {("EMA", 50): "#5EEAD4", ("EMA", 100): "#60A5FA", ("EMA", 200): "#A78BFA",
                ("SMA", 50): "#FDE68A", ("SMA", 100): "#F59E0B", ("SMA", 200): "#EF4444"}
FIB_ZONEN = ["rgba(74,222,128,.10)", "rgba(74,222,128,.06)", "rgba(96,165,250,.08)", "rgba(251,191,146,.08)",
             "rgba(248,113,113,.08)", "rgba(167,139,250,.08)"]

CSS = """<style>
.is-tab { width:100%; border-collapse:separate; border-spacing:4px; font-variant-numeric:tabular-nums; }
.is-tab th { color:#A9ACB0; font-size:.75rem; font-weight:600; text-align:center; padding:2px 4px; white-space:nowrap; }
.is-tab td { vertical-align:top; padding:0; }
.is-tab td:first-child, .is-tab th:first-child { position:sticky; left:0; z-index:2; background:#07090f; }
.is-tabwrap { overflow-x:auto; margin:4px 0 10px; }
.is-zelle { border-radius:10px; padding:6px 7px; min-width:118px; font-size:.7rem; line-height:1.35; }
.is-zelle .s { font-weight:800; font-size:.78rem; display:flex; justify-content:space-between; gap:6px; }
.is-zelle .z { opacity:.95; white-space:nowrap; }
.is-name { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:10px;
    padding:6px 9px; min-width:128px; }
.is-name b { color:#fff; font-size:.88rem; } .is-name div { color:#C9CED6; font-size:.74rem; }
.is-badge { display:inline-block; border-radius:8px; padding:1px 8px; font-weight:800; font-size:.74rem; }
.is-kopf { display:grid; grid-template-columns:minmax(220px, 1fr) 2fr; gap:10px; margin:6px 0 10px; }
@media (max-width: 760px) { .is-kopf { grid-template-columns:1fr; } }
.is-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.09); border-radius:14px;
    padding:10px 14px; min-width:0; }
.is-karte .t { color:#A9ACB0; font-size:.78rem; } .is-karte .w { color:#fff; font-size:1.6rem; font-weight:800; }
.is-karte .d { color:#C9CDD2; font-size:.85rem; line-height:1.5; overflow-wrap:anywhere; }
.is-leiter { display:flex; flex-direction:column; gap:3px; margin:6px 0 10px; }
.is-stufe { display:grid; grid-template-columns:22px 1fr auto auto; gap:8px; align-items:center; border-radius:9px;
    padding:5px 10px; font-size:.84rem; font-variant-numeric:tabular-nums; }
.is-stufe.oben { background:rgba(248,113,113,.10); border-left:3px solid #F87171; }
.is-stufe.unten { background:rgba(74,222,128,.10); border-left:3px solid #4ADE80; }
.is-stufe.kurs { background:rgba(124,156,255,.22); border-left:3px solid #7C9CFF; font-weight:800; }
.is-stufe .n { color:#E8ECF6; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.is-stufe .w { color:#fff; font-weight:700; text-align:right; } .is-stufe .p { color:#A9ACB0; text-align:right; min-width:64px; }
.is-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(250px, 1fr)); gap:8px; margin:6px 0 12px; }
.is-tf { background:rgba(255,255,255,.03); border:1px solid rgba(255,255,255,.08); border-radius:14px; padding:9px 12px; }
.is-tf .k { display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; }
.is-tf .k b { color:#fff; }
.is-tf ul { margin:4px 0 6px 16px; padding:0; color:#C9CDD2; font-size:.8rem; line-height:1.45; }
.is-mini { width:100%; font-size:.75rem; border-collapse:collapse; font-variant-numeric:tabular-nums; }
.is-mini td { padding:2px 4px; color:#E8ECF6; border-top:1px solid rgba(255,255,255,.06); white-space:nowrap; }
.is-mini td.r { text-align:right; }
.is-auf { color:#4ADE80; } .is-ab { color:#F87171; } .is-grau { color:#A9ACB0; }
.is-hinweis { color:#A9ACB0; font-size:.78rem; }
</style>"""


def _e(x):
    return html.escape(str(x))


# ---------------------------------------------------------------------------------------------------- Daten
@st.cache_data(ttl=900, show_spinner=False)
def _roh_cache(symbol, _stempel):
    import requests
    return S.abrufen(symbol, requests.get)


def _alle_laden(h):
    """Rohdaten aller Indizes (parallel, 15 Min zwischengespeichert). -> {symbol: index_analyse}"""
    s = st.session_state
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    stempel = s.get(P + "stempel", 0)
    get = h.get("get")

    def eins(sym):
        try:
            roh = S.abrufen(sym, get) if h.get("direkt") else _roh_cache(sym, stempel)
        except Exception as ex:          # nie die ganze Seite abbrechen
            roh = {"fehler": [type(ex).__name__]}
        return sym, S.index_analyse(roh, sym, jetzt)

    if h.get("direkt"):
        return dict(eins(sym) for sym in SYMBOLE)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        return dict(ex.map(eins, SYMBOLE))


def _eigene(h):
    s = st.session_state
    if s.get(P + "daten") is None or s.get(P + "daten_pfad") != h.get("pfad"):
        roh = h["lesen"](h["pfad"], None) if h.get("speichern") and h.get("lesen") else None
        s[P + "daten"] = S.normalisieren(roh)
        s[P + "daten_pfad"] = h.get("pfad")
    return s[P + "daten"]


def _schreiben(h, aendern, text):
    s = st.session_state
    if h.get("speichern") and h.get("aktualisiere"):
        ok, neu = h["aktualisiere"](h["pfad"], lambda d: aendern(S.normalisieren(d)), S.leer(),
                                    f"index-signale: {text} [skip ci]")
        if ok and neu is not None:
            s[P + "daten"] = S.normalisieren(neu)
        return ok
    s[P + "daten"] = S.normalisieren(aendern(S.normalisieren(s.get(P + "daten"))))
    return True


# ---------------------------------------------------------------------------------------------------- Bausteine
def _arten():
    wahl = st.session_state.get(P + "art") or "EMA & SMA"
    return ("EMA", "SMA") if wahl == "EMA & SMA" else (wahl,)


def _gefiltert(a, arten, ind=None):
    """Analyse auf die gewaehlten Linienarten beschraenken, mit Indikatoren je nach Quelle kombiniert.
    -> (wertung, stufe_text, kuerzel, ziele)"""
    if not a:
        return None, "Keine Daten", "x", {"oben": [], "unten": []}
    stimmen = [w for t, w in a["stimmen"] if any(art in t for art in arten)]
    wl = sum(stimmen) / len(stimmen) if stimmen else None
    wert = S.kombi(wl, (ind or {}).get("wertung"), st.session_state.get(P + "quelle") or "beides")
    t, k = S.stufe(wert)
    linien = {key: l for key, l in a["linien"].items() if key[0] in arten}
    return wert, t, k, S.linien_ziele(linien, a["kurs"], 2)


IND_KURZ = {"macd": "MACD", "rsi": "RSI", "wt": "WT", "sqz": "SQZ", "dmi": "DMI"}


def _ind_zeile(ind):
    if not ind or not ind.get("stimmen"):
        return ""
    teile = []
    for key, (v, _) in ind["stimmen"].items():
        pfeil = "▲" if v > 0 else ("▼" if v < 0 else "•")
        zusatz = f" {ind['werte']['rsi']:.0f}" if key == "rsi" else ""
        teile.append(f"{IND_KURZ[key]}{zusatz}{pfeil}")
    warn = " ⚠" if ind.get("hinweise") else ""
    return f'<div class="z">{" ".join(teile)}{warn}</div>'


def _zelle(a, arten, ind=None):
    wert, t, k, z = _gefiltert(a, arten, ind)
    if wert is None:
        grund = "keine Kerzen" if not a else "zu wenig Historie"
        return (f'<div class="is-zelle" style="background:{FARBE["x"]};color:{TEXT_FARBE["x"]}">'
                f'<div class="s">–</div><div class="z">{grund}</div></div>')
    zeilen = []
    for name, w, p in z["oben"][:1]:
        zeilen.append(f'<div class="z">▲ {_e(name)} {S.de(w, 0)} ({S.pct(p, 1)})</div>')
    if not z["oben"]:
        zeilen.append('<div class="z">▲ über allen Linien</div>')
    for name, w, p in z["unten"][:1]:
        zeilen.append(f'<div class="z">▼ {_e(name)} {S.de(w, 0)} ({S.pct(p, 1)})</div>')
    if not z["unten"]:
        zeilen.append('<div class="z">▼ unter allen Linien</div>')
    kreuz = [f"{'GC' if kx['art'] == 'golden' else 'DC'} {art}" for art, kx in a["kreuz"].items()
             if kx["frisch"] and art in arten]
    if kreuz:
        zeilen.append(f'<div class="z">✦ frisch: {", ".join(kreuz)}</div>')
    if (st.session_state.get(P + "quelle") or "beides") != "linien":
        zeilen.append(_ind_zeile(ind))
    return (f'<div class="is-zelle" style="background:{FARBE[k]};color:{TEXT_FARBE[k]}">'
            f'<div class="s"><span>{_e(t)}</span><span>{f"{wert:+.2f}".replace(".", ",")}</span></div>'
            f'{"".join(zeilen)}</div>')


def _gesamt_gefiltert(ia, arten):
    s = g = 0.0
    for tf, a in ia["analysen"].items():
        w = _gefiltert(a, arten, (ia.get("indikatoren") or {}).get(tf))[0]
        if w is not None:
            s += S.GEWICHT[tf] * w
            g += S.GEWICHT[tf]
    w = s / g if g else None
    t, k = S.stufe(w)
    return w, t, k


def _badge(t, k, w=None):
    zusatz = f" {w:+.2f}".replace(".", ",") if w is not None else ""
    return f'<span class="is-badge" style="background:{FARBE[k]};color:{TEXT_FARBE[k]}">{_e(t)}{zusatz}</span>'


def _matrix(alle):
    arten = _arten()
    kopf = "".join(f"<th>{_e(n)}</th>" for n in S.ZEITRAHMEN.values())
    zeilen = []
    for sym in SYMBOLE:
        ia = alle[sym]
        w, t, k = _gesamt_gefiltert(ia, arten)
        zeit = ia["kurs_zeit"].strftime("%d.%m. %H:%M") if ia.get("kurs_zeit") else ""
        name = (f'<div class="is-name"><b>{_e(NAME[sym])}</b><div>{S.de(ia["kurs"])} · {_e(zeit)}</div>'
                f'<div style="margin-top:3px">{_badge(t, k, w)}</div></div>')
        ind = ia.get("indikatoren") or {}
        zellen = "".join(f"<td>{_zelle(ia['analysen'].get(tf), arten, ind.get(tf))}</td>" for tf in S.ZEITRAHMEN)
        zeilen.append(f"<tr><td>{name}</td>{zellen}</tr>")
    st.markdown(f'<div class="is-tabwrap"><table class="is-tab"><tr><th>Index</th>{kopf}</tr>{"".join(zeilen)}'
                f'</table></div>', unsafe_allow_html=True)
    st.caption("▲ nächstes Linienziel über dem Kurs · ▼ nächste Linien-Unterstützung darunter · GC/DC = frisches "
               f"Golden/Death Cross 50/200 (≤ {S.KREUZ_FRISCH} Kerzen) · Indikatoren ▲ bullisch / ▼ bärisch / • neutral "
               "(MACD, RSI, WT = WaveTrend, SQZ = Squeeze Momentum, DMI), ⚠ = überkauft/überverkauft oder Squeeze. "
               "Wertung nur aus abgeschlossenen Kerzen.")


def _leiter(liste, kurs, n=5):
    ob, un = S.naechste(liste, n)
    zeilen = []
    for i, m in reversed(list(enumerate(ob, 1))):
        zeilen.append(f'<div class="is-stufe oben"><span>R{i}</span><span class="n">{_e(m["name"])}</span>'
                      f'<span class="w">{S.de(m["wert"])}</span><span class="p">{S.pct(m["abstand_pct"])}</span></div>')
    zeilen.append(f'<div class="is-stufe kurs"><span>●</span><span class="n">Aktueller Kurs</span>'
                  f'<span class="w">{S.de(kurs)}</span><span class="p"></span></div>')
    for i, m in enumerate(un, 1):
        zeilen.append(f'<div class="is-stufe unten"><span>S{i}</span><span class="n">{_e(m["name"])}</span>'
                      f'<span class="w">{S.de(m["wert"])}</span><span class="p">{S.pct(m["abstand_pct"])}</span></div>')
    st.markdown(f'<div class="is-leiter">{"".join(zeilen)}</div>', unsafe_allow_html=True)


def _tf_karten(ia, arten):
    karten = []
    for tf, name in S.ZEITRAHMEN.items():
        a = ia["analysen"].get(tf)
        ind = (ia.get("indikatoren") or {}).get(tf) or {}
        wert, t, k, _ = _gefiltert(a, arten, ind)
        if not a:
            karten.append(f'<div class="is-tf"><div class="k"><b>{_e(name)}</b>{_badge(t, k)}</div>'
                          f'<div class="is-hinweis">Keine Kerzen geladen.</div></div>')
            continue
        linien = {key: l for key, l in a["linien"].items() if key[0] in arten}
        teil = dict(a, linien=linien, kreuz={x: v for x, v in a["kreuz"].items() if x in arten},
                    ordnung={x: v for x, v in a["ordnung"].items() if x in arten},
                    ziele=S.linien_ziele(linien, a["kurs"]))
        saetze = "".join(f"<li>{_e(x)}</li>" for x in S.saetze(teil))
        saetze += "".join(f"<li>{'▲' if v > 0 else ('▼' if v < 0 else '•')} {_e(txt)}</li>"
                          for v, txt in (ind.get("stimmen") or {}).values())
        saetze += "".join(f"<li>⚠ {_e(x)}</li>" for x in ind.get("hinweise") or [])
        zeilen = []
        for art in arten:
            for p in S.PERIODEN:
                l = a["linien"].get((art, p)) or {}
                if l.get("wert") is None:
                    zeilen.append(f'<tr><td>{art} {p}</td><td class="r is-grau" colspan="3">'
                                  f'{_e(l.get("grund", "–"))}</td></tr>')
                    continue
                kl = "is-auf" if l["ueber"] else "is-ab"
                st_ = l.get("steigung_pct")
                pfeil = "–" if st_ is None else ("↗" if st_ > 0.05 else ("↘" if st_ < -0.05 else "→"))
                warn = "" if l.get("eingeschwungen") else " ⓘ"
                zeilen.append(f'<tr><td>{art} {p}{warn}</td><td class="r">{S.de(l["wert"])}</td>'
                              f'<td class="r {kl}">{S.pct(l["abstand_pct"])}</td><td class="r">{pfeil}</td></tr>')
        stand = a["zeit"].replace("T", " ") if a.get("zeit") else ""
        karten.append(f'<div class="is-tf"><div class="k"><b>{_e(name)}</b>{_badge(t, k, wert)}</div>'
                      f'<div class="is-hinweis">{a["kerzen"]} Kerzen · letzte abgeschlossene: {_e(stand)}</div>'
                      f'<ul>{saetze}</ul><table class="is-mini">{"".join(zeilen)}</table></div>')
    st.markdown(f'<div class="is-raster">{"".join(karten)}</div>', unsafe_allow_html=True)
    st.caption("Abstand = aktueller Kurs zur Linie. Pfeil = Steigung der Linie über 10 Kerzen. ⓘ = EMA noch nicht "
               "eingeschwungen (weniger als 3 × Periode Kerzen).")


def _kurz(text, n):
    return text if len(text) <= n else text[:n - 1].rstrip(" ·") + "…"


TRENDLINIEN = ["EMA 20", "EMA 50", "SMA 20", "SMA 50", "keine"]
FELDER = {"macd": "MACD", "sqz": "Squeeze Momentum", "wt": "WaveTrend", "dmi": "DMI (+DI/−DI)", "adx": "ADX",
          "rsi": "RSI"}


def _chart(ia, liste, arten, fibs_eigen=()):
    import numpy as np
    from plotly.subplots import make_subplots
    s = st.session_state
    s.setdefault(P + "chart_tf", "1d")
    s.setdefault(P + "chart_n", 150)
    s.setdefault(P + "trend", "EMA 20")
    s.setdefault(P + "felder", ["macd", "sqz", "wt", "dmi", "adx"])
    s.setdefault(P + "sma20", True)
    alle_tf = dict(S.ZEITRAHMEN, **IND.CHART_EXTRA)
    with st.container(horizontal=True, key=P + "chart_reihe"):
        tf = st.selectbox("Zeitrahmen", list(alle_tf), format_func=alle_tf.get, key=P + "chart_tf")
        n = st.select_slider("Kerzen", [60, 100, 150, 250, 400], key=P + "chart_n")
        trend = st.selectbox("Trendlinie (grün steigt / rot fällt)", TRENDLINIEN, key=P + "trend")
    with st.container(horizontal=True, key=P + "chart_reihe2"):
        felder = st.multiselect("Indikator-Felder", list(FELDER), format_func=FELDER.get, key=P + "felder")
        sma20 = st.toggle("SMA 20", key=P + "sma20")
    kerzen = IND.chart_kerzen(ia, tf, S.buendeln)
    if not kerzen:
        st.info("Für diesen Zeitrahmen liegen keine Kerzen vor.")
        return
    o_, h_, l_, c = IND._arr(kerzen)
    r = IND.reihen(kerzen)
    sicht = kerzen[-n:]
    x = [k[0].replace("T", " ") for k in sicht]
    zeilen = 1 + len(felder)
    hoehen = [0.52] + [0.48 / len(felder)] * len(felder) if felder else [1.0]
    fig = make_subplots(rows=zeilen, cols=1, shared_xaxes=True, vertical_spacing=0.025, row_heights=hoehen)
    fig.add_candlestick(x=x, open=[k[1] for k in sicht], high=[k[2] for k in sicht], low=[k[3] for k in sicht],
                        close=[k[4] for k in sicht], name=NAME[ia["symbol"]], increasing_line_color="#34D399",
                        decreasing_line_color="#F87171", showlegend=False, row=1, col=1)
    for art in arten:
        for p in S.PERIODEN:
            lin = (S.T.ema(c, p) if art == "EMA" else S.T.sma(c, p))[-n:]
            if np.isfinite(lin).any():
                fig.add_scatter(x=x, y=lin, mode="lines", name=f"{art} {p}", row=1, col=1,
                                line=dict(color=LINIEN_FARBE[(art, p)], width=1.4 if p == 200 else 1.1,
                                          dash="dot" if art == "SMA" else "solid"))
    if sma20:
        fig.add_scatter(x=x, y=r["sma20"][-n:], mode="lines", name="SMA 20", row=1, col=1,
                        line=dict(color="#E5E7EB", width=1, dash="dot"))
    if trend != "keine":
        art, laenge = trend.split()
        lin, richtung = IND.trendlinie(c, art, int(laenge))
        lin, richtung = lin[-n:], richtung[-n:]
        for vz, farbe, name in ((1, "#22C55E", f"{trend} steigt"), (-1, "#EF4444", f"{trend} fällt")):
            y = [v if (d == vz or (i + 1 < len(richtung) and richtung[i + 1] == vz)) else None
                 for i, (v, d) in enumerate(zip(lin, richtung))]
            fig.add_scatter(x=x, y=y, mode="lines", name=name, connectgaps=False, row=1, col=1,
                            line=dict(color=farbe, width=2.6))
    lo = min(k[3] for k in sicht)
    hi = max(k[2] for k in sicht)
    rand = (hi - lo) * 0.08
    unten, oben = lo - rand, hi + rand
    kurs = ia["kurs"]
    sichtbar = [m for m in liste if unten <= m["wert"] <= oben]
    sichtbar.sort(key=lambda m: abs(m["wert"] - kurs) if kurs else 0)
    sichtbar = sichtbar[:16 if not UI.ist_smartphone() else 9]
    zonen_von = s.get(P + "zonen") or "auto"
    if zonen_von == "auto":
        zonen = [m for m in liste if m["art"] == "fib" and "(auto)" in m["name"] and "Ziel" not in m["name"]]
    else:
        f = next((f for f in fibs_eigen if f["id"] == zonen_von), None)
        zonen = [dict(name=z["name"], wert=z["wert"]) for z in
                 S.fib_stufen(f["tief"], f["hoch"], f.get("richtung", "auf"), f["name"], ziele=False)] if f else []
    zonen = sorted(zonen, key=lambda m: -m["wert"])
    for i in range(len(zonen) - 1):
        fig.add_hrect(y0=zonen[i + 1]["wert"], y1=zonen[i]["wert"], fillcolor=FIB_ZONEN[i % len(FIB_ZONEN)],
                      line_width=0, layer="below", row=1, col=1)
    abstand = (oben - unten) * (0.045 if UI.ist_smartphone() else 0.028)   # Mindestabstand der Beschriftungen
    letzte_y = None
    max_text = 24 if UI.ist_smartphone() else 44
    for m in sorted(sichtbar, key=lambda m: -m["wert"]):
        farbe = MARKEN_FARBE[m["art"]]
        fig.add_hline(y=m["wert"], line=dict(color=farbe, width=1, dash="dash" if m["art"] == "pivot" else "solid"),
                      opacity=0.55, row=1, col=1)
        y = m["wert"] if letzte_y is None else min(m["wert"], letzte_y - abstand)
        if y < m["wert"] - abstand:           # Beschriftung waere zu weit von ihrer Linie entfernt -> nur Linie
            continue
        letzte_y = y
        fig.add_annotation(x=1, xref="paper", y=y, yref="y", xanchor="right", yanchor="middle",
                           text=f"{_e(_kurz(m['name'], max_text))}  <b>{S.de(m['wert'])}</b>", showarrow=False,
                           font=dict(size=10, color=farbe), bgcolor="rgba(7,9,15,.78)")
    if kurs:
        fig.add_hline(y=kurs, line=dict(color="#7C9CFF", dash="dot", width=1.5), row=1, col=1)
        ath = f" · {S.pct(ia['ath_pct'])} zum Allzeithoch" if ia.get("ath_pct") is not None else ""
        fig.add_annotation(x=0, xref="paper", y=kurs, yref="y", xanchor="left", yanchor="bottom",
                           text=f"Kurs {S.de(kurs)}{ath}", showarrow=False, font=dict(size=11, color="#7C9CFF"),
                           bgcolor="rgba(14,17,23,.7)")
    for zeile, feld in enumerate(felder, 2):
        _feld(fig, feld, r, x, n, zeile)
    fig.update_layout(height=560 + 150 * len(felder), margin=dict(l=10, r=10, t=10, b=30),
                      xaxis_rangeslider_visible=False, legend=dict(orientation="h", y=-0.04, x=0),
                      yaxis=dict(range=[unten, oben], side="right"))
    fig.update_xaxes(type="category", nticks=8, showgrid=False)
    for zeile in range(2, zeilen + 1):
        fig.update_yaxes(side="right", row=zeile, col=1)
    st.plotly_chart(UI.chart_stil(fig, schrumpfen=False), width="stretch", key=P + "chart")
    st.caption("Indikatoren mit Standardeinstellungen: MACD 12/26/9 · Squeeze Momentum 20/2,0/1,5 (Kreuze auf der "
               "Nulllinie: grau = Squeeze aktiv) · WaveTrend 10/21 (Zonen ±53/±60) · DMI/ADX 14 · RSI 14. "
               "Die Einstellungen der Videos sind nicht bekannt.")


def _feld(fig, feld, r, x, n, zeile):
    import numpy as np
    sl = slice(-n, None)

    def linie(y, name, farbe, dash="solid", breite=1.3):
        fig.add_scatter(x=x, y=y[sl], mode="lines", name=name, line=dict(color=farbe, width=breite, dash=dash),
                        showlegend=False, row=zeile, col=1)

    def balken(y, farben, name):
        fig.add_bar(x=x, y=y[sl], marker_color=farben, name=name, showlegend=False, row=zeile, col=1)

    if feld == "macd":
        h = r["hist"][sl]
        vor = np.roll(r["hist"], 1)[sl]
        farben = ["#26A69A" if v >= 0 and v >= w else "#B2DFDB" if v >= 0 else "#FF5252" if v < w else "#FFCDD2"
                  for v, w in zip(h, vor)]
        balken(r["hist"], farben, "MACD-Histogramm")
        linie(r["macd"], "MACD", "#2962FF")
        linie(r["signal"], "Signal", "#FF6D00")
    elif feld == "sqz":
        m = r["sqz"][sl]
        vor = np.roll(r["sqz"], 1)[sl]
        farben = ["#00E676" if v >= 0 and v > w else "#1B8E3E" if v >= 0 else "#FF1744" if v < w else "#8B1A1A"
                  for v, w in zip(m, vor)]
        balken(r["sqz"], farben, "Squeeze Momentum")
        an = r["sqz_an"][sl]
        fig.add_scatter(x=x, y=[0] * len(x), mode="markers", marker=dict(symbol="cross-thin", size=6, line=dict(
            width=1.5, color=["#9CA3AF" if a == 1 else "#3B82F6" for a in an])), showlegend=False, name="Squeeze",
            row=zeile, col=1)
    elif feld == "wt":
        for g, farbe in ((60, "#EF4444"), (53, "#EF4444"), (-53, "#22C55E"), (-60, "#22C55E")):
            fig.add_hline(y=g, line=dict(color=farbe, width=1, dash="solid" if abs(g) == 60 else "dot"),
                          opacity=0.6, row=zeile, col=1)
        fig.add_scatter(x=x, y=(r["wt1"] - r["wt2"])[sl], fill="tozeroy", mode="none", name="WT-Differenz",
                        fillcolor="rgba(250,204,21,.35)", showlegend=False, row=zeile, col=1)
        linie(r["wt1"], "WaveTrend 1", "#22C55E")
        linie(r["wt2"], "WaveTrend 2", "#EF4444", dash="dot")
    elif feld == "dmi":
        linie(r["pdi"], "+DI", "#22C55E")
        linie(r["mdi"], "−DI", "#EF4444")
    elif feld == "adx":
        a = r["adx"][sl]
        balken(r["adx"], ["#22C55E" if v >= IND.ADX_TREND else "#6B7280" for v in np.nan_to_num(a)], "ADX")
    elif feld == "rsi":
        for g in (70, 30):
            fig.add_hline(y=g, line=dict(color="#9CA3AF", width=1, dash="dot"), row=zeile, col=1)
        linie(r["rsi"], "RSI", "#A78BFA")
    fig.add_annotation(x=0, xref="paper", y=1, yref=f"y{zeile} domain", xanchor="left", yanchor="top",
                       text=FELDER[feld], showarrow=False, font=dict(size=10, color="#A9ACB0"))


def _tabelle(liste, kurs):
    zeilen = []
    eingefuegt = False
    for m in liste:
        if not eingefuegt and kurs and m["wert"] <= kurs:
            zeilen.append(f'<tr style="background:rgba(124,156,255,.18)"><td><b>● Aktueller Kurs</b></td>'
                          f'<td class="r"><b>{S.de(kurs)}</b></td><td></td><td></td></tr>')
            eingefuegt = True
        kl = "is-ab" if m["seite"] == "oben" else "is-auf"
        zeilen.append(f'<tr><td>{_e(m["name"])}</td><td class="r">{S.de(m["wert"])}</td>'
                      f'<td class="r {kl}">{S.pct(m["abstand_pct"])}</td>'
                      f'<td style="color:{MARKEN_FARBE[m["art"]]}">{_e(ARTEN_MARKEN[m["art"]])}</td></tr>')
    if not eingefuegt and kurs:
        zeilen.append(f'<tr style="background:rgba(124,156,255,.18)"><td><b>● Aktueller Kurs</b></td>'
                      f'<td class="r"><b>{S.de(kurs)}</b></td><td></td><td></td></tr>')
    st.markdown(f'<div class="is-tabwrap" style="max-height:520px;overflow-y:auto"><table class="is-mini">'
                f'<tr><td><b>Marke</b></td><td class="r"><b>Kurs</b></td><td class="r"><b>Abstand</b></td>'
                f'<td><b>Art</b></td></tr>{"".join(zeilen)}</table></div>', unsafe_allow_html=True)


def _verwalten(h, sym, daten):
    s = st.session_state
    st.markdown("##### ✏️ Eigene Marken")
    with st.form(P + "f_marke", clear_on_submit=True, border=False):
        with st.container(horizontal=True):
            name = st.text_input("Name", placeholder="z. B. Ziel H1 DBW, Doppeltop", key=P + "m_name")
            kurs = st.text_input("Kurs", placeholder="z. B. 31.400", key=P + "m_kurs")
        if st.form_submit_button("➕ Marke hinzufügen"):
            fehler = []

            def aendern(d):
                neu, f = S.marke_hinzufuegen(d, sym, name, kurs)
                fehler.append(f)
                return None if f else neu
            ok = _schreiben(h, aendern, "marke")
            if fehler and fehler[-1]:
                st.warning(fehler[-1])
            elif ok:
                st.success("Marke gespeichert.")
            else:
                st.error("Speichern fehlgeschlagen.")
    for m in daten["marken"].get(sym, []):
        with st.container(horizontal=True, key=P + "zm_" + m["id"]):
            st.markdown(f"**{_e(m['name'])}** · {S.de(m['kurs'])}")
            if st.button("🗑️", key=P + "mdel_" + m["id"], help="Marke entfernen"):
                _schreiben(h, lambda d, i=m["id"]: S.entfernen(d, "marken", sym, i), "marke entfernt")
                st.rerun()

    st.markdown("##### 📐 Eigenes Fibonacci-Retracement")
    st.caption("Tief und Hoch der Bewegung eintragen. „Aufwärts“ = vom Tief zum Hoch (Korrekturziele nach unten), "
               "„Abwärts“ = vom Hoch zum Tief (Erholungsziele nach oben).")
    with st.form(P + "f_fib", clear_on_submit=True, border=False):
        with st.container(horizontal=True):
            fname = st.text_input("Name", placeholder="z. B. H1, Konsolidierung", key=P + "f_name")
            tief = st.text_input("Tief", placeholder="z. B. 22.841", key=P + "f_tief")
            hoch = st.text_input("Hoch", placeholder="z. B. 30.762", key=P + "f_hoch")
            richtung = st.selectbox("Bewegung", ["auf", "ab"], key=P + "f_richtung",
                                    format_func={"auf": "Aufwärts (Tief → Hoch)", "ab": "Abwärts (Hoch → Tief)"}.get)
        if st.form_submit_button("➕ Fibonacci hinzufügen"):
            fehler = []

            def aendern(d):
                neu, f = S.fib_hinzufuegen(d, sym, fname, tief, hoch, richtung)
                fehler.append(f)
                return None if f else neu
            ok = _schreiben(h, aendern, "fibonacci")
            if fehler and fehler[-1]:
                st.warning(fehler[-1])
            elif ok:
                st.success("Fibonacci gespeichert.")
            else:
                st.error("Speichern fehlgeschlagen.")
    for f in daten["fibs"].get(sym, []):
        with st.container(horizontal=True, key=P + "zf_" + f["id"]):
            st.markdown(f"**{_e(f['name'])}** · Tief {S.de(f['tief'])} → Hoch {S.de(f['hoch'])} "
                        f"({'aufwärts' if f.get('richtung') == 'auf' else 'abwärts'})")
            if st.button("🗑️", key=P + "fdel_" + f["id"], help="Fibonacci entfernen"):
                _schreiben(h, lambda d, i=f["id"]: S.entfernen(d, "fibs", sym, i), "fibonacci entfernt")
                st.rerun()
    if not h.get("speichern"):
        st.caption("Hinweis: Ohne Speicher gelten eigene Marken nur in dieser Sitzung.")


# ---------------------------------------------------------------------------------------------------- Seite
def seite(h=None):
    h = h or {}
    s = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("## 📶 Index-Signale")
    st.caption("EMA und SMA 50/100/200 in sieben Zeitrahmen, Ziele und Kursmarken für DAX, MDAX, Euro Stoxx 50, "
               "S&P 500, Nasdaq 100, Dow Jones und Nikkei 225. Daten: Yahoo Finance (Cash-Index, teils verzögert). "
               "Keine Anlageberatung.")
    with st.container(horizontal=True, key=P + "kopf"):
        st.pills("Linien", ["EMA & SMA", "EMA", "SMA"], key=P + "art", default="EMA & SMA")
        st.pills("Wertung aus", list(S.QUELLEN), format_func=S.QUELLEN.get, key=P + "quelle", default="beides")
        if st.button("🔄 Neu laden", key=P + "neu", help="Kurse frisch abrufen (sonst 15 Min zwischengespeichert)"):
            s[P + "stempel"] = s.get(P + "stempel", 0) + 1
    with st.spinner("Lade Kerzen für 7 Indizes …"):
        alle = _alle_laden(h)
    fehler = [f"{NAME[sym]}: {', '.join(ia['fehler'])}" for sym, ia in alle.items() if ia["fehler"]]
    if fehler:
        st.warning("Nicht alle Daten geladen – " + " · ".join(fehler))
    arten = _arten()

    st.markdown("### 🚦 Signal-Matrix")
    _matrix(alle)

    st.markdown("### 🎯 Zielsystem je Index")
    sym = st.pills("Index", SYMBOLE, format_func=NAME.get, key=P + "index", default=SYMBOLE[0]) or SYMBOLE[0]
    ia = alle[sym]
    daten = _eigene(h)
    s.setdefault(P + "marken_arten", ["linie", "gap", "fib", "hochtief", "muster", "eigene"])
    s.setdefault(P + "linien_tf", ["4h", "1d", "1wk"])
    s.setdefault(P + "fib_fenster", 120)
    with st.expander("⚙️ Welche Marken anzeigen?"):
        st.multiselect("Arten", list(ARTEN_MARKEN), format_func=ARTEN_MARKEN.get, key=P + "marken_arten")
        st.multiselect("Linien aus diesen Zeitrahmen", list(S.ZEITRAHMEN), format_func=S.ZEITRAHMEN.get,
                       key=P + "linien_tf")
        st.select_slider("Fibonacci-Automatik: Bewegung der letzten … Handelstage", [20, 60, 120, 250, 500],
                         key=P + "fib_fenster")
    liste = S.marken(ia, set(s[P + "marken_arten"]), daten["marken"].get(sym, []), daten["fibs"].get(sym, []),
                     s[P + "fib_fenster"], [tf for tf in S.ZEITRAHMEN if tf in s[P + "linien_tf"]])
    liste = S.buendeln_gleiche([m for m in liste if m["art"] != "linie" or m["name"].split()[0] in arten])
    w, t, k = _gesamt_gefiltert(ia, arten)
    zeit = ia["kurs_zeit"].strftime("%d.%m.%Y %H:%M") if ia.get("kurs_zeit") else "–"
    auto = S.fib_auto(ia["kerzen"].get("1d") or [], s[P + "fib_fenster"])
    fib_text = (f"Fibonacci automatisch: {'Tief' if auto['richtung'] == 'auf' else 'Hoch'} "
                f"{S.de(auto['tief'] if auto['richtung'] == 'auf' else auto['hoch'])} → "
                f"{'Hoch' if auto['richtung'] == 'auf' else 'Tief'} "
                f"{S.de(auto['hoch'] if auto['richtung'] == 'auf' else auto['tief'])} "
                f"({_e(auto['tief_datum'] if auto['richtung'] == 'auf' else auto['hoch_datum'])} bis "
                f"{_e(auto['hoch_datum'] if auto['richtung'] == 'auf' else auto['tief_datum'])})") if auto else ""
    ath_text = (f'<div class="is-hinweis" style="margin-top:6px">{S.pct(ia["ath_pct"])} zum Allzeithoch '
                f'{S.de(ia["ath"])}</div>' if ia.get("ath_pct") is not None else "")
    st.markdown(f'<div class="is-kopf"><div class="is-karte"><div class="t">{_e(NAME[sym])} · Stand {_e(zeit)}</div>'
                f'<div class="w">{S.de(ia["kurs"])}</div><div>{_badge(t, k, w)}</div>{ath_text}</div>'
                f'<div class="is-karte"><div class="d">{_e(S.zusammenfassung(ia, liste))}</div>'
                f'<div class="is-hinweis" style="margin-top:4px">{fib_text}</div></div></div>',
                unsafe_allow_html=True)
    links, rechts = st.columns([2, 3])
    with links:
        st.markdown("##### Widerstände (R) und Unterstützungen (S)")
        _leiter(liste, ia["kurs"])
    with rechts:
        st.markdown("##### Alle Marken")
        _tabelle(liste, ia["kurs"])

    st.markdown("### 📈 Chart mit Marken")
    eigen = daten["fibs"].get(sym, [])
    optionen = ["auto"] + [f["id"] for f in eigen]
    if s.get(P + "zonen") not in optionen:
        s[P + "zonen"] = "auto"
    namen = {"auto": "Fibonacci automatisch", **{f["id"]: f"{f['name']} ({S.de(f['tief'], 0)} → {S.de(f['hoch'], 0)})"
                                                   for f in eigen}}
    st.selectbox("Farbige Zonen im Chart (Konsolidierung/Fibonacci)", optionen, format_func=namen.get,
                 key=P + "zonen")
    _chart(ia, liste, arten, eigen)

    st.markdown("### 🧭 Zeitrahmen im Detail")
    _tf_karten(ia, arten)

    with st.expander(f"✏️ Eigene Marken und Fibonacci für {NAME[sym]}"):
        _verwalten(h, sym, daten)

    with st.expander("ℹ️ So wird gerechnet"):
        st.markdown(f"""
- **Linien:** EMA (exponentiell, α = 2/(n+1)) und SMA (einfacher Durchschnitt) über 50, 100 und 200 Kerzen –
  nur aus **abgeschlossenen** Kerzen. Der aktuelle Kurs dient nur für Abstände und Ziele.
- **Zeitrahmen:** 15 Min (60 Tage) und 1 Std (730 Tage) direkt von Yahoo; 30 Min aus 15 Min, 4 Std aus 1 Std
  (Bündel ab Handelsbeginn); Woche und Monat aus Tageskerzen. Die laufende Woche/der laufende Monat zählt nicht.
- **Wertung je Zeitrahmen (−1 … +1):** je Linie +1 (Schluss darüber) oder −1 (darunter); je Linienart
  Reihenfolge 50 > 100 > 200 (+1) bzw. 50 < 100 < 200 (−1); je Linienart 50 über/unter 200 (+1/−1).
  Mittelwert. ≥ 0,5 stark bullisch · ≥ 0,1 bullisch · > −0,1 neutral · > −0,5 bärisch · sonst stark bärisch.
- **Gesamt:** gewichteter Mittelwert ({', '.join(f'{S.ZEITRAHMEN[tf]} ×{g}' for tf, g in S.GEWICHT.items())}).
- **Ziele:** nächste Linie über (▲) bzw. unter (▼) dem aktuellen Kurs; im Zielsystem zusätzlich offene
  High-Low-Gaps (Tageskerzen seit 2015), Allzeithoch, Jahresschlusskurs (JSK), Vortag/Vorwoche/Vormonat,
  52-Wochen-Hoch/-Tief, Pivot-Punkte (klassisch, Vortag), Fibonacci (automatisch: höchstes Hoch und tiefstes
  Tief der gewählten Handelstage; Stufen 23,6/38,2/50/61,8/76,4 % und Ziele 127,2/161,8 %) und eigene Marken.
- **Indikatoren (je eine Stimme):** MACD 12/26/9 über/unter Signallinie · RSI 14 über/unter 50 ·
  WaveTrend 10/21 Linie 1 über/unter Linie 2 (überkauft ab +53, überverkauft ab −53) · Squeeze Momentum
  20 positiv/negativ (Squeeze aktiv = Bollinger-Bänder innerhalb der Keltner-Kanäle) · DMI 14 +DI über/unter
  −DI, nur bei ADX ≥ {IND.ADX_TREND} (sonst neutral). Indikator-Wertung = Mittelwert; „Linien + Indikatoren“ =
  Mittelwert aus Linien- und Indikator-Wertung.
- **Muster (Tageskerzen, letzte 250 Tage):** Doppeltop/3x Top bzw. Doppelboden = mindestens zwei bestätigte
  Wendepunkte (±5 Tage) innerhalb von 1 %, höchstens 40 Handelstage auseinander, mit mindestens 3 %
  Rücksetzer dazwischen. „(Ex)“ = später per
  Schlusskurs überwunden bzw. unterschritten; sonst zusätzlich die Nackenlinie als Marke.
- **Zusätzliche Chart-Zeitrahmen:** 2 und 3 Std aus 1-Std-Kerzen, 4 Tage und 2 Wochen aus Tages-/Wochenkerzen.
  8 Std gibt es nicht: Bei Cash-Indizes (Handel ≤ 8,5 Std) wäre das nur die Tageskerze.
- Golden/Death Cross gilt bis {S.KREUZ_FRISCH} Kerzen als „frisch“. Kurze Zeitrahmen erzeugen viele
  Fehlsignale – die höheren Zeitrahmen zählen deshalb mehr.
- **Keine Anlageberatung.** Signale sind reine Rechenergebnisse aus Kursdaten.
""")
