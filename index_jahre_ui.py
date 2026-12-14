"""Streamlit-Seite "📅 Indizes & Jahre": die grossen Indizes kompakt auf einen Blick - Stand, heute, seit
Jahresbeginn, 1 Jahr, Abstand zum Hoch - plus Jahresuebersicht (Kalenderjahre als Farbtabelle), Monate eines
Jahres und der Verlauf des laufenden Jahres. Rechenkern: index_jahre.py. Fuer alle. Keine Anlageberatung.

h (von app.py): ohlc() -> state/markt/ohlc.json (Tageskerzen der Cash-Indizes ab 2015), indizes() ->
state/kurse/indizes.json (aktuelle Staende), historie(instrument_id) -> [(ts_ms, kurs)] (MSCI World-ETF; wirft,
solange der Kursdienst laedt)."""
import datetime
import html

import plotly.graph_objects as go
import streamlit as st

import index_jahre as J

P = "ij_"
# (Anzeigename, Yahoo-Symbol fuer ohlc/indizes oder None, Instrument-ID fuer historie oder None, Farbe)
INDIZES = (
    ("DAX", "^GDAXI", None, "#FACC15"),
    ("S&P 500", "^GSPC", None, "#60A5FA"),
    ("Nasdaq 100", "^NDX", None, "#A78BFA"),
    ("Dow Jones", "^DJI", None, "#F472B6"),
    ("MSCI World", None, "44039", "#4ADE80"),
)
NUR_HEUTE = (("^MDAXI", "MDAX"), ("^STOXX50E", "Euro Stoxx 50"), ("^N225", "Nikkei 225"),
             ("GC=F", "Gold"), ("BTC-EUR", "Bitcoin"))

CSS = """<style>
.ij-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(175px, 1fr)); gap:8px; margin:4px 0 10px; }
@media (max-width: 760px) { .ij-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ij-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-top:3px solid var(--ij-f);
    border-radius:12px; padding:8px 11px; min-width:0; }
.ij-karte .n { font-weight:800; font-size:.95rem; display:flex; justify-content:space-between; gap:6px; }
.ij-karte .n span { font-weight:600; font-size:.8rem; }
.ij-karte .k { color:#C9CDD2; font-size:.78rem; margin:1px 0 6px; }
.ij-karte .g { display:grid; grid-template-columns:1fr 1fr; gap:2px 8px; font-size:.78rem; }
.ij-karte .g b { font-weight:700; } .ij-karte .g i { color:#A9ACB0; font-style:normal; }
.ij-chips { display:flex; flex-wrap:wrap; gap:6px; margin:0 0 10px; }
.ij-chip { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:20px;
    padding:3px 10px; font-size:.78rem; white-space:nowrap; }
.ij-tab { overflow-x:auto; margin:4px 0 8px; }
.ij-tab table { border-collapse:separate; border-spacing:3px; width:100%; font-size:.8rem; }
.ij-tab th { color:#A9ACB0; font-weight:600; padding:3px 6px; text-align:center; white-space:nowrap; }
.ij-tab th.l, .ij-tab td.l { text-align:left; font-weight:700; }
.ij-tab td { text-align:center; padding:5px 6px; border-radius:6px; white-space:nowrap; font-weight:600; }
.ij-tab td.t { font-style:italic; opacity:.85; }
.ij-tab tr.s td { background:rgba(127,127,127,.12); font-weight:600; }
</style>"""


def _e(x):
    return html.escape(str(x))


def _de(x, n=1, vz=True, e=" %"):
    if x is None:
        return "–"
    s = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + e


def _farbe(w):
    return "#94A3B8" if w is None else ("#4ADE80" if w >= 0 else "#F87171")


def _zelle(w, skala=25.0):
    """Hintergrund nach Staerke: gruen/rot, bis 'skala' % volle Deckkraft."""
    if w is None:
        return "background:rgba(127,127,127,.06);color:#94A3B8"
    a = min(1.0, abs(w) / skala) * 0.75 + 0.12
    rgb = "34,197,94" if w >= 0 else "239,68,68"
    return f"background:rgba({rgb},{a:.2f});color:{'#fff' if a > 0.45 else 'inherit'}"


@st.cache_data(ttl=900, show_spinner=False)
def _historie_reihe(_historie, iid):
    return J.reihe(_historie(iid))


def daten(h):
    """-> {name: reihe} (nur Indizes mit Daten) und Hinweise."""
    try:
        ohlc = (h["ohlc"]() or {}).get("indizes") or {}
    except Exception:
        ohlc = {}
    try:
        live = (h["indizes"]() or {}).get("werte") or {}
    except Exception:
        live = {}
    reihen, fehlt = {}, []
    for name, sym, iid, _f in INDIZES:
        r = []
        if sym:
            r = J.aus_kerzen((ohlc.get(sym) or {}).get("kerzen"))
            w = live.get(sym) or {}
            r = J.mit_live(r, w.get("k"), w.get("t"))
        elif iid and h.get("historie"):
            try:
                r = _historie_reihe(h["historie"], iid)
            except Exception:
                r = []
        (reihen.__setitem__(name, r) if r else fehlt.append(name))
    return reihen, fehlt, live


def _karten(reihen):
    teile = []
    for name, _s, _i, farbe in INDIZES:
        r = reihen.get(name)
        if not r:
            continue
        k = J.kennzahlen(r, datetime.date.today())
        n = 0 if k["kurs"] >= 1000 else 2
        teile.append(
            f'<div class="ij-karte" style="--ij-f:{farbe}"><div class="n">{_e(name)}'
            f'<span style="color:{_farbe(k["tag"])}">{_de(k["tag"], 2)}</span></div>'
            f'<div class="k">{_de(k["kurs"], n, False, "")} · {k["stand"]:%d.%m.%Y}'
            f'{" · veraltet" if k["veraltet"] else ""}</div><div class="g">'
            f'<i>Seit 1.1.</i><b style="color:{_farbe(k["ytd"])}">{_de(k["ytd"])}</b>'
            f'<i>1 Jahr</i><b style="color:{_farbe(k["j1"])}">{_de(k["j1"])}</b>'
            f'<i>3 J. p. a.</i><b style="color:{_farbe(k["j3_pa"])}">{_de(k["j3_pa"])}</b>'
            f'<i>vom Hoch</i><b style="color:{_farbe(k["vom_hoch"] if k["vom_hoch"] < -0.05 else 0)}">'
            f'{_de(k["vom_hoch"])}</b></div></div>')
    st.markdown('<div class="ij-raster">' + "".join(teile) + "</div>", unsafe_allow_html=True)


def _chips(live):
    teile = []
    for sym, name in NUR_HEUTE:
        w = live.get(sym) or {}
        if w.get("k") and w.get("p"):
            p = (w["k"] / w["p"] - 1) * 100
            teile.append(f'<span class="ij-chip">{_e(name)} <b style="color:{_farbe(p)}">{_de(p, 2)}</b></span>')
    if teile:
        st.markdown('<div class="ij-chips"><span class="ij-chip" style="border:none;color:#A9ACB0">Heute:</span>'
                    + "".join(teile) + "</div>", unsafe_allow_html=True)


def _jahre(reihen):
    namen = [n for n, *_ in INDIZES if reihen.get(n)]
    jr = {n: J.jahresrenditen(reihen[n]) for n in namen}
    jahre = sorted({j for n in namen for j in jr[n]}, reverse=True)
    kopf = "".join(f"<th>{_e(n)}</th>" for n in namen)
    zeilen = []
    for j in jahre:
        zellen = []
        for n in namen:
            w, voll = jr[n].get(j, (None, False))
            zellen.append(f'<td class="{"" if voll else "t"}" style="{_zelle(w)}">{_de(w, 1)}</td>')
        zeilen.append(f'<tr><td class="l">{j}</td>{"".join(zellen)}</tr>')
    ks = {n: J.kennzahlen(reihen[n]) for n in namen}

    def zeile(titel, f):
        return f'<tr class="s"><td class="l">{titel}</td>' + "".join(f"<td>{f(ks[n])}</td>" for n in namen) + "</tr>"
    zeilen.append(zeile("Ø p. a.", lambda k: _de(k["pa"])))
    zeilen.append(zeile("Bestes Jahr", lambda k: f'{k["bestes"][0]}: {_de(k["bestes"][1], 0)}' if k["bestes"] else "–"))
    zeilen.append(zeile("Schlechtestes", lambda k: f'{k["schlechtestes"][0]}: {_de(k["schlechtestes"][1], 0)}'
                        if k["schlechtestes"] else "–"))
    zeilen.append(zeile("Jahre im Plus", lambda k: f'{k["positiv"]} von {k["jahre"]}'))
    st.markdown(f'<div class="ij-tab"><table><tr><th class="l">Jahr</th>{kopf}</tr>{"".join(zeilen)}</table></div>',
                unsafe_allow_html=True)
    st.caption("Kalenderjahr: Schlusskurs Jahresende zu Schlusskurs Vorjahresende. Kursiv = Teiljahr (laufendes Jahr "
               "bzw. erstes Jahr ab Datenbeginn). Indizes in Punkten (Kursindizes, ohne Dividenden, DAX ist ein "
               "Performanceindex); MSCI World über einen ETF in Euro.")


def _monate(reihen):
    namen = [n for n, *_ in INDIZES if reihen.get(n)]
    jahre = sorted({d.year for n in namen for d, _ in reihen[n]}, reverse=True)
    jahr = st.selectbox("Jahr", jahre, key=P + "jahr")
    kopf = "".join(f"<th>{m}</th>" for m in J.MONATE)
    zeilen = []
    for n in namen:
        mr = J.monatsrenditen(reihen[n], jahr)
        jw = J.jahresrenditen(reihen[n]).get(jahr, (None, False))[0]
        zeilen.append(f'<tr><td class="l">{_e(n)}</td>' + "".join(
            f'<td style="{_zelle(w, 8.0)}">{_de(w, 1, True, "")}</td>' for w in mr)
            + f'<td style="{_zelle(jw)}">{_de(jw, 1)}</td></tr>')
    st.markdown(f'<div class="ij-tab"><table><tr><th class="l">{jahr}</th>{kopf}<th>Jahr</th></tr>'
                f'{"".join(zeilen)}</table></div>', unsafe_allow_html=True)
    st.caption("Monatsrendite in %: Monatsende zu Vormonatsende.")


def _verlauf(reihen):
    jahr = datetime.date.today().year
    fig = go.Figure()
    for name, _s, _i, farbe in INDIZES:
        kurve = J.ytd_kurve(reihen.get(name) or [], jahr)
        if kurve:
            fig.add_scatter(x=[d for d, _ in kurve], y=[w for _, w in kurve], name=name, mode="lines",
                            line=dict(color=farbe, width=2))
    if not fig.data:
        st.info(f"Für {jahr} liegen noch keine Kurse vor.")
        return
    fig.add_hline(y=0, line=dict(color="rgba(255,255,255,.3)", width=1))
    fig.update_layout(title=f"Seit Jahresbeginn {jahr} (%)", height=340, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=-0.15), hovermode="x unified",
                      yaxis=dict(ticksuffix=" %"))
    st.plotly_chart(fig, width="stretch", key=P + "ytd")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    reihen, fehlt, live = daten(h)
    if not reihen:
        st.info("Noch keine Indexdaten – der Kurs-Agent legt sie mit seinem nächsten Lauf ab.")
        return
    _karten(reihen)
    _chips(live)
    if fehlt:
        st.caption("Noch ohne Daten: " + ", ".join(fehlt))
    t1, t2, t3 = st.tabs(["📅 Jahresübersicht", "🗓️ Monate", "📈 Laufendes Jahr"])
    with t1:
        _jahre(reihen)
    with t2:
        _monate(reihen)
    with t3:
        _verlauf(reihen)
    st.caption("Quelle: echte Tagesschlusskurse (Kurs-Agent, Yahoo Finance) bzw. Kursdienst. Keine Anlageberatung.")
