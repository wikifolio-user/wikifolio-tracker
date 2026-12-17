"""Streamlit-Seite "📒 Trading-Journal": Trades erfassen (Formular, Tabelle, CSV/Excel-Import), Dashboard mit allen
Kennzahlen, interaktiver Trading-Kalender (Monat/Woche/Tag/Jahr), Einstellungen. Rechenkern: trading_journal.py.
Keine Beispieldaten, keine Orders. Nur Admin.

h (von app.py): lesen(pfad, default), aktualisiere(pfad, aendern, default, message) -> (ok, neu), pfad (JSON der
Trades), bildpfad(trade_id, art) -> Pfad je Screenshot, speichern (bool: dauerhafter Speicher verfuegbar)."""
import base64
import datetime
import html
import io
import zoneinfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import trading_journal as J
import ui_stil as UI

P = "tj_"
BERLIN = zoneinfo.ZoneInfo(J.ZEITZONE)
SEITEN = ("Dashboard", "Trade hinzufügen", "Trading-Kalender", "Analysen", "Trading-Score", "Strategien & Setups",
          "Journal", "Reports", "Trade-Übersicht", "Einstellungen")
SYMBOL = {"Dashboard": "📊", "Trade hinzufügen": "➕", "Trading-Kalender": "📅", "Analysen": "📈",
          "Trading-Score": "🏅", "Strategien & Setups": "🎯", "Journal": "📓", "Reports": "📑",
          "Trade-Übersicht": "📋", "Einstellungen": "⚙️"}
ZEITRAEUME = ("Alle", "Dieses Jahr", "Dieser Monat", "Diese Woche", "Letzte 30 Tage", "Letzte 90 Tage", "Eigener")
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")
WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
GRUEN, ROT, GRAU, VIOLETT = "#16A34A", "#DC2626", "#64748B", "#5B21B6"
TAGFARBE = {"gewinn": ("#DCFCE7", "#22C55E", "#14532D"), "verlust": ("#FEE2E2", "#EF4444", "#7F1D1D"),
            "neutral": ("#F1F5F9", "#94A3B8", "#334155"), "leer": ("#FFFFFF", "#E2E8F0", "#94A3B8")}
MAX_BILD = 1600

CSS = """<style>
.st-key-tj_nav { background:linear-gradient(135deg,#1E1B4B 0%,#2E1065 60%,#4C1D95 100%); border-radius:16px;
    padding:10px 12px 6px; margin-bottom:10px; box-shadow:0 6px 18px rgba(30,27,75,.35); }
.st-key-tj_nav [data-testid="stMarkdownContainer"] p { color:#EDE9FE; }
.st-key-tj_nav button { background:rgba(255,255,255,.08) !important; color:#EDE9FE !important;
    border:1px solid rgba(255,255,255,.16) !important; }
.st-key-tj_nav button[aria-checked="true"] { background:#FFFFFF !important; color:#4C1D95 !important;
    font-weight:700; }
.st-key-tj_nav button[aria-checked="true"] p, .st-key-tj_nav button[aria-checked="true"] span {
    color:#4C1D95 !important; font-weight:700; }
.tj-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px,1fr)); gap:10px; margin:4px 0 12px; }
.tj-raster.vier { grid-template-columns:repeat(4, minmax(0,1fr)); }
@media (max-width: 760px) { .tj-raster, .tj-raster.vier { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.tj-karte { background:#FFFFFF; color:#0F172A; border:1px solid #E9E5F5; border-radius:14px; padding:10px 14px;
    box-shadow:0 2px 10px rgba(76,29,149,.07); min-width:0; }
.tj-karte .t { color:#64748B; font-size:.75rem; font-weight:600; text-transform:uppercase; letter-spacing:.03em; }
.tj-karte .w { font-size:1.25rem; font-weight:800; font-variant-numeric:tabular-nums; margin-top:2px; }
.tj-karte .d { color:#64748B; font-size:.76rem; overflow-wrap:anywhere; }
.tj-karte.gross .w { font-size:1.5rem; }
.tj-balken { height:6px; border-radius:4px; background:#FEE2E2; overflow:hidden; margin-top:6px; }
.tj-balken > div { height:100%; background:#22C55E; }
.tj-kopf { display:grid; grid-template-columns:repeat(7, minmax(0,1fr)); gap:4px; color:#94A3B8; font-size:.75rem;
    font-weight:700; text-align:center; margin:2px 0; }
.tj-kopf.acht { grid-template-columns:repeat(7, minmax(0,1fr)) 1.15fr; }
.st-key-tj_kal [data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; gap:4px !important; }
.st-key-tj_kal [data-testid="stColumn"] { min-width:0 !important; width:auto !important; flex:1 1 0 !important; }
.st-key-tj_kal [data-testid="stColumn"]:nth-child(8) { flex:1.15 1 0 !important; }
.st-key-tj_kal button { width:100%; min-height:86px; padding:4px 4px !important; border-radius:10px !important;
    align-items:flex-start !important; justify-content:flex-start !important; }
.st-key-tj_kal button p { white-space:pre-line; text-align:left; line-height:1.25; font-size:.78rem; margin:0; }
.st-key-tj_kal .tj-woche { background:#F5F3FF; color:#312E81; border:1px solid #DDD6FE; border-radius:10px;
    padding:6px 8px; min-height:86px; font-size:.75rem; line-height:1.35; }
.st-key-tj_kal .tj-woche b { font-size:.9rem; }
.st-key-tj_jahr button { width:100%; min-height:92px; border-radius:12px !important; }
.st-key-tj_jahr button p { white-space:pre-line; line-height:1.3; }
@media (max-width: 640px) {
  .st-key-tj_kal button { min-height:58px; padding:2px 2px !important; }
  .st-key-tj_kal button p { font-size:.62rem; }
}
.st-key-tj_an_nav [data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; gap:6px !important; }
.st-key-tj_an_nav [data-testid="stColumn"] { min-width:0 !important; width:auto !important; flex:1 1 0 !important; }
.st-key-tj_an_nav [data-testid="stColumn"]:nth-child(2) { flex:3 1 0 !important; }
.tj-an-titel { text-align:center; font-weight:800; font-size:1.1rem; padding-top:6px; white-space:nowrap;
    overflow:hidden; text-overflow:ellipsis; }
@media (max-width: 640px) { .tj-an-titel { font-size:.9rem; padding-top:8px; } }
.tj-leer { background:#FFFFFF; color:#334155; border:1px dashed #C4B5FD; border-radius:14px; padding:18px; }
</style>"""


# ------------------------------------------------------------------------------------------ Format
def _e(x):
    return html.escape(str(x))


def _de(x, n=2, vz=False, e=""):
    if x is None:
        return "–"
    if x == float("inf"):
        return "∞"
    s = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + e


def _eur(x, vz=True):
    return _de(x, 2, vz, " €")


def _kurz(x):
    """Kompakter Betrag fuer Kalenderzellen am Handy: +1,2k / -340."""
    if x is None:
        return ""
    if abs(x) >= 1000:
        return _de(x / 1000, 1, True) + "k"
    return _de(x, 0, True)


def _n(anzahl, einzahl, mehrzahl):
    return f"{anzahl} {einzahl if anzahl == 1 else mehrzahl}"


def _farbe(x):
    return GRAU if not x else GRUEN if x > 0 else ROT


def _karte(t, w, d="", farbe="#0F172A", extra="", klasse=""):
    return (f'<div class="tj-karte {klasse}"><div class="t">{_e(t)}</div><div class="w" style="color:{farbe}">'
            f'{_e(w)}</div><div class="d">{_e(d)}</div>{extra}</div>')


def _raster(karten, klasse=""):
    st.markdown(f'<div class="tj-raster {klasse}">' + "".join(karten) + "</div>", unsafe_allow_html=True)


def _heute():
    return datetime.datetime.now(BERLIN).date()


def _datum_de(iso):
    try:
        d = datetime.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso or "–"
    return f"{WOCHENTAGE[d.weekday()]}, {d.strftime('%d.%m.%Y')}"


# ------------------------------------------------------------------------------------------ Daten
def _daten(h):
    s = st.session_state
    if s.get(P + "daten") is None or s.get(P + "daten_pfad") != h.get("pfad"):
        s[P + "daten"] = J.bereinigen(h["lesen"](h["pfad"], None) if h.get("speichern") else None)
        s[P + "daten_pfad"] = h.get("pfad")
    return s[P + "daten"]


def _schreiben(h, aendern, text):
    """aendern(daten) -> neue Daten oder None. Dauerhaft (GitHub-Speicher) oder nur in dieser Sitzung."""
    s = st.session_state
    if h.get("speichern") and h.get("aktualisiere"):
        ok, neu = h["aktualisiere"](h["pfad"], lambda d: aendern(J.bereinigen(d)), J.leer(),
                                    f"trading-journal: {text} [skip ci]")
        if ok and neu is not None:
            s[P + "daten"] = J.bereinigen(neu)
        return ok
    neu = aendern(J.bereinigen(s.get(P + "daten")))
    if neu is not None:
        s[P + "daten"] = J.bereinigen(neu)
    return neu is not None


def _melden(art, text):
    st.session_state[P + "msg"] = (art, text)


def _bild_speichern(h, tid, art, datei):
    """Screenshot verkleinern (JPEG) und als eigene Datei ablegen. -> True/False"""
    if not datei or not h.get("speichern") or not h.get("bildpfad"):
        return False
    try:
        from PIL import Image
        bild = Image.open(io.BytesIO(datei.getvalue()))
        bild = bild.convert("RGB")
        bild.thumbnail((MAX_BILD, MAX_BILD))
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=72, optimize=True)
    except Exception:
        return False
    inhalt = {"mime": "image/jpeg", "daten": base64.b64encode(puffer.getvalue()).decode(), "name": datei.name[:80]}
    ok, _ = h["aktualisiere"](h["bildpfad"](tid, art), lambda _d: inhalt, {}, f"trading-journal: bild [skip ci]")
    return bool(ok)


def _bild_laden(h, tid, art):
    if not h.get("bildpfad"):
        return None
    d = h["lesen"](h["bildpfad"](tid, art), None)
    try:
        return base64.b64decode(d["daten"]) if isinstance(d, dict) and d.get("daten") else None
    except Exception:
        return None


# ------------------------------------------------------------------------------------------ Filter
def _zeitraum(art, heute):
    if art == "Dieses Jahr":
        return heute.replace(month=1, day=1), heute
    if art == "Dieser Monat":
        return heute.replace(day=1), heute
    if art == "Diese Woche":
        return heute - datetime.timedelta(days=heute.weekday()), heute
    if art == "Letzte 30 Tage":
        return heute - datetime.timedelta(days=29), heute
    if art == "Letzte 90 Tage":
        return heute - datetime.timedelta(days=89), heute
    return None, None


def _filter(daten, mit_zeit=True, beide=False):
    """Gemeinsamer Filter (gilt fuer Dashboard, Kalender, Analysen, Uebersicht) -> gefilterte Trades;
    mit beide=True -> (mit Zeitraum, ohne Zeitraum) fuer den Periodenvergleich."""
    s = st.session_state
    trades = daten["trades"]
    e = daten["einstellungen"]
    with st.expander("🔎 Filter", expanded=False):
        c = st.columns(2)
        s.setdefault(P + "zr", "Alle")
        art = c[0].selectbox("Zeitraum", ZEITRAEUME, key=P + "zr", disabled=not mit_zeit,
                             help=None if mit_zeit else "Im Kalender wählst du den Zeitraum über die Ansicht.")
        von, bis = _zeitraum(art, _heute())
        if art == "Eigener" and mit_zeit:
            s.setdefault(P + "zr_von", _heute().replace(month=1, day=1))
            s.setdefault(P + "zr_bis", _heute())
            von = c[1].date_input("Von", key=P + "zr_von", format="DD.MM.YYYY")
            bis = c[1].date_input("Bis", key=P + "zr_bis", format="DD.MM.YYYY")
        c = st.columns(2)
        instr = c[0].multiselect("Instrument", sorted({t["instrument"] for t in trades if t.get("instrument")}),
                                 key=P + "f_instr")
        setups = c[1].multiselect("Setup", sorted({t.get("setup") or "–" for t in trades}), key=P + "f_setup")
        c = st.columns(3)
        richtung = c[0].selectbox("Richtung", ["Alle", "Long", "Short"], key=P + "f_richtung")
        markt = c[1].multiselect("Markt", list(J.MAERKTE), key=P + "f_markt")
        session = c[2].multiselect("Session", list(J.SESSIONS), key=P + "f_session")
        suche = st.text_input("Suche (Instrument, Setup, Grund, Notizen, Emotionen)", key=P + "f_suche")
    if not mit_zeit:
        von = bis = None
    ohne = J.filtern(trades, None, None, instr or None, setups or None,
                     None if richtung == "Alle" else richtung.lower(), markt or None, session or None, suche,
                     e["tag_nach"])
    aus = J.filtern(ohne, von.isoformat() if von else None, bis.isoformat() if bis else None,
                    tag_nach=e["tag_nach"])
    aktiv = [x for x in ((art if mit_zeit and art != "Alle" else ""), ", ".join(instr), ", ".join(setups),
                         "" if richtung == "Alle" else richtung, ", ".join(markt), ", ".join(session),
                         f"„{suche}“" if suche else "") if x]
    if aktiv:
        st.caption(f"Filter aktiv: {' · '.join(aktiv)} – {len(aus)} von {len(trades)} Trades")
    return (aus, ohne) if beide else aus


# ------------------------------------------------------------------------------------------ Dashboard
def _leer_hinweis():
    st.markdown('<div class="tj-leer"><b>Noch keine Trades gespeichert.</b><br>Trage deinen ersten Trade ein oder '
                'importiere deine Tabelle (CSV/Excel) – alle Kennzahlen, der Kalender und die Charts füllen sich '
                'dann automatisch. Es werden keine Beispieldaten angezeigt.</div>', unsafe_allow_html=True)
    c = st.columns(2)
    c[0].button("➕ Trade hinzufügen", key=P + "leer_neu", on_click=_gehe, args=("Trade hinzufügen",),
                width="stretch", type="primary")
    c[1].button("📥 Tabelle importieren", key=P + "leer_imp", on_click=_gehe, args=("Trade-Übersicht",),
                width="stretch")


def _perioden(daten):
    e = daten["einstellungen"]
    p = J.perioden(daten["trades"], _heute(), e["tag_nach"])
    namen = (("tag", "Heute"), ("woche", "Diese Woche"), ("monat", MONATE[_heute().month - 1]),
             ("jahr", str(_heute().year)))
    karten = []
    for k, titel in namen:
        w = p[k]
        pct = f" · {_de(w['netto'] / e['kapital'] * 100, 2, True, ' %')}" if e["kapital"] else ""
        karten.append(_karte(titel, _eur(w["netto"]), _n(w['anzahl'], "Trade", "Trades") + pct, _farbe(w["netto"]),
                             klasse="gross"))
    _raster(karten, "vier")


def _kennzahlen_karten(k, e, zusatz=()):
    wr = k["winrate"]
    balken = (f'<div class="tj-balken"><div style="width:{wr or 0:.0f}%"></div></div>' if wr is not None else "")
    gg, gv = k["groesster_gewinn"], k["groesster_verlust"]
    dd = k["dd"]
    phase = dd.get("phase")
    phase_text = (f"Phase {_datum_de(phase['beginn'])[4:]} – "
                  f"{_datum_de(phase['ende'])[4:] if phase.get('ende') else 'läuft'} ({phase['tage']} Tage)"
                  if phase else "kein Drawdown")
    karten = [
        _karte("Net P&L (nach Gebühren)", _eur(k["netto"]),
               f"Brutto {_eur(k['brutto'])} · Rendite {_de(k['rendite_pct'], 2, True, ' %')}"
               if e["kapital"] else f"Brutto {_eur(k['brutto'])}", _farbe(k["netto"]), klasse="gross"),
        _karte("Gewinnquote", _de(wr, 1, e=" %"), f"{k['gewinner']} Gewinner · {k['verlierer']} Verlierer"
               + (f" · {k['ausgeglichen']} ±0" if k["ausgeglichen"] else ""), extra=balken),
        _karte("Profit Factor", _de(k["profit_factor"], 2), "Summe Gewinne / Summe Verluste",
               GRUEN if (k["profit_factor"] or 0) >= 1 else ROT if k["profit_factor"] is not None else GRAU),
        _karte("Trades", str(k["anzahl"]), f"an {k['tage']} Handelstagen"),
        _karte("Gesamtgewinn", _eur(k["summe_gewinne"]), f"Ø {_eur(k['avg_gewinn'], False)} je Gewinner", GRUEN),
        _karte("Gesamtverlust", _eur(k["summe_verluste"]), f"Ø {_eur(k['avg_verlust'], False)} je Verlierer", ROT),
        _karte("Ø CRV (geplant)", _de(k["avg_crv"], 2), "Take-Profit-Abstand / Stop-Abstand"),
        _karte("Risk/Reward (realisiert)", _de(k["rr"], 2), f"Ø Gewinn / Ø Verlust · Ø R {_de(k['avg_r'], 2, True)}"),
        _karte("Größter Gewinn", _eur(gg["netto"]) if gg else "–",
               f"{gg['instrument']} · {_datum_de(gg['datum'])}" if gg else "", GRUEN),
        _karte("Größter Verlust", _eur(gv["netto"]) if gv else "–",
               f"{gv['instrument']} · {_datum_de(gv['datum'])}" if gv else "", ROT),
        _karte("Max. Drawdown", _eur(-dd["max_eur"]) if dd["max_eur"] else "0,00 €",
               (f"{_de(-dd['max_pct'], 2, e=' %')} · " if dd.get("max_pct") else "") + phase_text,
               ROT if dd["max_eur"] else GRAU),
        _karte("Kosten & Gebühren", _eur(-k["gebuehren"]) if k["gebuehren"] else "0,00 €",
               f"Ø {_eur(k['gebuehren'] / k['anzahl'], False)} je Trade" if k["anzahl"] else "", ROT if k["gebuehren"]
               else GRAU),
        _karte("Ø Ergebnis je Trade", _eur(k["avg_trade"]), "Erwartungswert (netto)", _farbe(k["avg_trade"])),
        _karte("Regelkonformität", _de(k["regelquote"], 0, e=" %"), "Anteil Trades mit eingehaltenen Regeln",
               GRUEN if (k["regelquote"] or 0) >= 80 else ROT if k["regelquote"] is not None else GRAU),
        *zusatz,
    ]
    _raster(karten)


def _hell(fig, hoehe=300):
    UI.chart_stil(fig)
    fig.update_layout(paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", font=dict(color="#334155"), height=hoehe,
                      margin=dict(l=10, r=10, t=40, b=10), showlegend=False,
                      hoverlabel=dict(bgcolor="#1E1B4B", font=dict(color="#FFFFFF")))
    fig.update_xaxes(gridcolor="#EEF2F7", zerolinecolor="#E2E8F0", tickformat="%d.%m.%y")
    fig.update_yaxes(gridcolor="#EEF2F7", zerolinecolor="#CBD5E1", ticksuffix=" €")
    return fig


def _charts(trades, e, schluessel):
    reihe = J.tagesreihe(trades, e["kapital"], e["tag_nach"])
    if not reihe:
        return
    x = [r[0] for r in reihe]
    sp = st.columns(2) if not UI.ist_smartphone() else [st.container(), st.container()]
    fig = go.Figure(go.Scatter(x=x, y=[r[2] for r in reihe], mode="lines", line=dict(color="#7C3AED", width=2.5),
                               fill="tozeroy", fillcolor="rgba(124,58,237,.12)", name="Kumuliert",
                               hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.2f} €<extra></extra>"))
    fig.update_layout(title="Kapitalkurve (kumulierter Netto-G/V)")
    sp[0].plotly_chart(_hell(fig), width="stretch", key=P + schluessel + "_eq")
    fig = go.Figure(go.Bar(x=x, y=[r[1] for r in reihe], marker_color=[GRUEN if r[1] >= 0 else ROT for r in reihe],
                           hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.2f} €<extra></extra>"))
    fig.update_layout(title="Netto-G/V je Handelstag")
    sp[1].plotly_chart(_hell(fig), width="stretch", key=P + schluessel + "_tag")


def _dashboard(h, daten):
    if not daten["trades"]:
        _leer_hinweis()
        return
    e = daten["einstellungen"]
    _perioden(daten)
    trades = _filter(daten)
    k = J.kennzahlen(trades, e["kapital"], e["tag_nach"])
    _kennzahlen_karten(k, e, [_score_karte(J.trading_score(trades, e, daten["trades"]))])
    st.markdown("#### 📅 Trading-Kalender")
    _kalender(h, daten, trades, nur_monat=True)
    _charts(trades, e, "dash")


# ------------------------------------------------------------------------------------------ Analysen
ARTEN = {"Tag": "tag", "Woche": "woche", "Monat": "monat", "Jahr": "jahr"}
VORPERIODE = {"tag": "Vortag", "woche": "Vorwoche", "monat": "Vormonat", "jahr": "Vorjahr"}


def _periode_name(art, von, bis):
    a, b = datetime.date.fromisoformat(von), datetime.date.fromisoformat(bis)
    if art == "tag":
        return _datum_de(von)
    if art == "woche":
        return f"KW {a.isocalendar()[1]} · {a.strftime('%d.%m.')}–{b.strftime('%d.%m.%Y')}"
    if art == "monat":
        return f"{MONATE[a.month - 1]} {a.year}"
    return str(a.year)


def _periode_kurz(art, von):
    """Kurze Achsenbeschriftung: 14.12.26 / KW 51/26 / Dez 26 / 2026."""
    a = datetime.date.fromisoformat(von)
    if art == "tag":
        return a.strftime("%d.%m.%y")
    if art == "woche":
        j, w, _ = a.isocalendar()
        return f"KW {w}/{j % 100:02d}"
    if art == "monat":
        return f"{MONATE[a.month - 1][:3]} {a.year % 100:02d}"
    return str(a.year)


def _an_schritt(schritte):
    s = st.session_state
    art = ARTEN[s.get(P + "an_art") or "Monat"]
    s[P + "an_bezug"] = J.periode_verschieben(art, s.get(P + "an_bezug") or _heute(), schritte)


def _an_heute():
    st.session_state[P + "an_bezug"] = _heute()


def _vergleich_karte(titel, jetzt, vorher, diff, fmt, besser_hoeher=True, farbe=None, vz=False):
    """Karte mit Wert der Periode, Wert der Vorperiode und farbiger Veraenderung."""
    if diff is None or not diff:
        pfeil, f = "", GRAU
    else:
        gut = (diff > 0) == besser_hoeher
        pfeil, f = ("▲" if diff > 0 else "▼"), (GRUEN if gut else ROT)
    d = f"Vorher {fmt(vorher, vz)}"
    extra = (f'<div class="d" style="color:{f};font-weight:700">{pfeil} {fmt(diff, True)}</div>'
             if diff is not None else '<div class="d">Veränderung –</div>')
    return _karte(titel, fmt(jetzt, vz), d, farbe or "#0F172A", extra=extra)


def _f_eur(x, vz):
    return _eur(x, vz)


def _f_pct(x, vz):
    return _de(x, 1, vz, " %")


def _f_zahl(x, vz):
    return _de(x, 2, vz)


def _f_anzahl(x, vz):
    return _de(x, 0, vz)


def _perioden_analyse(trades_ohne_zeit, e):
    s = st.session_state
    s.setdefault(P + "an_art", "Monat")
    if s.get(P + "an_bezug") is None:
        tage_ = [J.handelstag(t, e["tag_nach"]) for t in trades_ohne_zeit if J.handelstag(t, e["tag_nach"])]
        s[P + "an_bezug"] = datetime.date.fromisoformat(max(tage_)) if tage_ else _heute()
    st.segmented_control("Periode", list(ARTEN), key=P + "an_art", label_visibility="collapsed")
    art = ARTEN[s.get(P + "an_art") or "Monat"]
    v = J.periodenvergleich(trades_ohne_zeit, art, s[P + "an_bezug"], e["kapital"], e["tag_nach"])
    with st.container(key=P + "an_nav"):
        c = st.columns(4)
        c[0].button("◀", key=P + "an_zurueck", on_click=_an_schritt, args=(-1,), width="stretch")
        c[1].markdown(f"<div class='tj-an-titel'>{_e(_periode_name(art, v['von'], v['bis']))}</div>",
                      unsafe_allow_html=True)
        c[2].button("▶", key=P + "an_vor", on_click=_an_schritt, args=(1,), width="stretch")
        c[3].button("📍" if UI.ist_smartphone() else "Heute", key=P + "an_heute", on_click=_an_heute,
                    width="stretch", help="Zur aktuellen Periode")
    j, vo, d = v["jetzt"], v["vorher"], v["diff"]
    st.caption(f"Vergleich mit {VORPERIODE[art]}: {_periode_name(art, v['vvon'], v['vbis'])}")
    if not j["anzahl"] and not vo["anzahl"]:
        st.info("In dieser und der vorherigen Periode gibt es keine Trades (mit den aktuellen Filtern). "
                "Blättere mit ◀ ▶ oder wähle eine andere Periode.")
    else:
        karten = [
            _vergleich_karte("Net P&L", j["netto"], vo["netto"], d["netto"], _f_eur, farbe=_farbe(j["netto"]),
                             vz=True),
            _vergleich_karte("Trades", j["anzahl"], vo["anzahl"], d["anzahl"], _f_anzahl),
            _vergleich_karte("Gewinnquote", j["winrate"], vo["winrate"], d["winrate"], _f_pct),
            _vergleich_karte("Profit Factor", j["profit_factor"], vo["profit_factor"], d["profit_factor"], _f_zahl),
            _vergleich_karte("Ø Ergebnis je Trade", j["avg_trade"], vo["avg_trade"], d["avg_trade"], _f_eur,
                             vz=True),
            _vergleich_karte("Ø R-Multiple", j["avg_r"], vo["avg_r"], d["avg_r"], _f_zahl),
            _vergleich_karte("Max. Drawdown", 0.0 - j["dd"]["max_eur"], 0.0 - vo["dd"]["max_eur"],
                             None if d["max_dd"] is None else -d["max_dd"], _f_eur),
            _vergleich_karte("Gebühren", j["gebuehren"], vo["gebuehren"], d["gebuehren"], _f_eur,
                             besser_hoeher=False),
        ]
        _raster(karten)
        if art != "tag" and j["anzahl"]:
            gg, gv = j["groesster_gewinn"], j["groesster_verlust"]
            hinweise = []
            if gg:
                hinweise.append(f"Bester Trade: {gg['instrument']} {_eur(gg['netto'])} ({_datum_de(gg['datum'])})")
            if gv:
                hinweise.append(f"Schlechtester Trade: {gv['instrument']} {_eur(gv['netto'])} "
                                f"({_datum_de(gv['datum'])})")
            if hinweise:
                st.caption(" · ".join(hinweise))
        if j["anzahl"]:
            _perioden_details(J.filtern(trades_ohne_zeit, v["von"], v["bis"], tag_nach=e["tag_nach"]), art, e)
        _perioden_chart(trades_ohne_zeit, art, v, e)
    _perioden_tabelle(trades_ohne_zeit, art, e)


def _perioden_details(ts, art, e):
    """Zusatzkarten der Periode: Ø je Handelstag, Gewinn-/Verlusttage, bestes/schwächstes Setup, Regeln,
    Sessions."""
    p = J.periode_details(ts, e["kapital"], e["tag_nach"])
    karten = []
    if art != "tag":
        karten.append(_karte("Ø Ergebnis je Handelstag", _eur(p["avg_tag"]),
                             f"{_n(p['handelstage'], 'Handelstag', 'Handelstage')} · {p['gewinntage']} im Plus · "
                             f"{p['verlusttage']} im Minus", _farbe(p["avg_tag"])))
    b, w = p["bestes_setup"], p["schwaechstes_setup"]
    karten.append(_karte("Bestes Setup", b["gruppe"] if b else "–",
                         f"{_eur(b['netto'])} · {_n(b['anzahl'], 'Trade', 'Trades')}" if b else "kein Setup eingetragen",
                         GRUEN if b and b["netto"] > 0 else GRAU))
    if w:
        karten.append(_karte("Schwächstes Setup", w["gruppe"], f"{_eur(w['netto'])} · {_n(w['anzahl'], 'Trade', 'Trades')}",
                             ROT if w["netto"] < 0 else GRAU))
    karten.append(_karte("Regeln eingehalten", _de(p["regelquote"], 0, e=" %"),
                         "Anteil Trades mit Regel-OK" if p["regelquote"] is not None else "Checkliste nicht ausgefüllt",
                         GRUEN if (p["regelquote"] or 0) >= 80 else ROT if p["regelquote"] is not None else GRAU))
    for x in p["sessions"]:
        karten.append(_karte(f"Session {x['gruppe']}", _eur(x["netto"]),
                             f"{_n(x['anzahl'], 'Trade', 'Trades')} · Gewinnquote {_de(x['winrate'], 0, e=' %')}",
                             _farbe(x["netto"])))
    _raster(karten)


def _setup_karten(ts, e):
    p = J.periode_details(ts, e["kapital"], e["tag_nach"])
    b, w = p["bestes_setup"], p["schwaechstes_setup"]
    karten = []
    if b:
        karten.append(_karte("Bestes Setup", b["gruppe"], _eur(b["netto"]), GRUEN if b["netto"] > 0 else GRAU))
    if w:
        karten.append(_karte("Schwächstes Setup", w["gruppe"], _eur(w["netto"]), ROT if w["netto"] < 0 else GRAU))
    return karten


def _perioden_chart(trades, art, v, e):
    """Woche/Monat: G/V je Handelstag, Jahr: je Monat, Tag: je Trade – plus kumulierte Linie."""
    ts = J.filtern(trades, v["von"], v["bis"], tag_nach=e["tag_nach"])
    if not ts:
        return
    if art == "tag":
        ds = [d for d in (J.abgeleitet(t, e["kapital"]) for t in J.sortiert(ts)) if d["netto"] is not None]
        x = [f"{i}. {d.get('zeit') or ''} {d.get('instrument') or ''}".strip() for i, d in enumerate(ds, 1)]
        y = [d["netto"] for d in ds]
        titel = "G/V je Trade"
    elif art == "jahr":
        zeilen = {w["schluessel"]: w["netto"] for w in J.periodenliste(ts, "monat", e["kapital"], e["tag_nach"])}
        jahr = v["von"][:4]
        x = [MONATE[m][:3] for m in range(12)]
        y = [zeilen.get(f"{jahr}-{m + 1:02d}", 0.0) for m in range(12)]
        titel = "G/V je Monat"
    else:
        td = J.tage(ts, e["kapital"], e["tag_nach"])
        x = [_datum_de(t)[:10] for t in sorted(td)]
        y = [td[t]["netto"] for t in sorted(td)]
        titel = "G/V je Handelstag"
    kum, k = [], 0.0
    for w in y:
        k += w
        kum.append(round(k, 2))
    fig = go.Figure()
    fig.add_bar(x=x, y=y, marker_color=[GRUEN if w > 0 else ROT if w < 0 else "#CBD5E1" for w in y], name="G/V",
                hovertemplate="%{x}<br>%{y:,.2f} €<extra></extra>")
    fig.add_scatter(x=x, y=kum, mode="lines+markers", line=dict(color="#7C3AED", width=2), name="Kumuliert",
                    hovertemplate="%{x}<br>kumuliert %{y:,.2f} €<extra></extra>")
    fig.update_layout(title=titel)
    _hell(fig, 320)
    fig.update_xaxes(tickformat="", type="category")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.18, x=0))
    st.plotly_chart(fig, width="stretch", key=P + "an_per_chart")


def _perioden_tabelle(trades, art, e):
    liste = J.periodenliste(trades, art, e["kapital"], e["tag_nach"])
    if not liste:
        return
    namen = {"tag": "Alle Handelstage", "woche": "Alle Wochen", "monat": "Alle Monate", "jahr": "Alle Jahre"}
    st.markdown(f"##### 📋 {namen[art]} im Überblick ({len(liste)})")
    zeilen = []
    for w in liste:
        z = {"Zeitraum": _periode_name(art, w["von"], w["bis"]), "Trades": w["anzahl"],
             "Net P&L": _eur(w["netto"]), "Gewinnquote": _de(w["winrate"], 1, e=" %"),
             "Profit Factor": _de(w["profit_factor"], 2), "Ø Trade": _eur(w["avg_trade"]),
             "Ø R": _de(w["avg_r"], 2, True), "Gebühren": _eur(w["gebuehren"], False)}
        if e["kapital"]:
            z["Rendite"] = _de(w["rendite_pct"], 2, True, " %")
        if art != "tag":
            z["Handelstage"] = w["handelstage"]
            z["Bester Tag"] = f"{_datum_de(w['bester_tag'][0])[4:10]} {_eur(w['bester_tag'][1])}"
            z["Schlechtester Tag"] = (f"{_datum_de(w['schlechtester_tag'][0])[4:10]} "
                                      f"{_eur(w['schlechtester_tag'][1])}")
        zeilen.append(z)
    df = pd.DataFrame(zeilen)

    def faerben(spalte):
        return [f"color:{GRUEN}" if str(x).startswith("+") else f"color:{ROT}" if str(x).startswith("-")
                else "" for x in spalte]
    stil = df.style.apply(faerben, subset=["Net P&L", "Ø Trade"])
    st.dataframe(stil, hide_index=True, width="stretch", height=min(38 + 35 * len(df), 460))


def _aufschluesselung(trades, e):
    s = st.session_state
    s.setdefault(P + "an_nach", "instrument")
    nach = st.selectbox("Auswerten nach", list(J.AUFSCHLUESSELUNG), key=P + "an_nach",
                        format_func=J.AUFSCHLUESSELUNG.get)
    zeilen = J.aufschluesseln(trades, nach, e["kapital"], e["tag_nach"])
    if not zeilen:
        st.info("Keine Trades mit berechenbarem Ergebnis im gewählten Zeitraum/Filter.")
        return
    if len(zeilen) > 1:
        beste = max(zeilen, key=lambda w: w["netto"])
        schw = min(zeilen, key=lambda w: w["netto"])
        hq = [w for w in zeilen if w["anzahl"] >= 3 and w["winrate"] is not None]
        karten = [_karte("Stärkste Gruppe", beste["gruppe"], f"{_eur(beste['netto'])} · {beste['anzahl']} Trades",
                         GRUEN if beste["netto"] > 0 else GRAU),
                  _karte("Schwächste Gruppe", schw["gruppe"], f"{_eur(schw['netto'])} · {schw['anzahl']} Trades",
                         ROT if schw["netto"] < 0 else GRAU)]
        if hq:
            q = max(hq, key=lambda w: w["winrate"])
            karten.append(_karte("Höchste Gewinnquote", q["gruppe"],
                                 f"{_de(q['winrate'], 1, e=' %')} bei {q['anzahl']} Trades (ab 3 Trades)", VIOLETT))
        _raster(karten)
    quer = nach not in ("wochentag", "stunde")
    namen = [w["gruppe"] for w in zeilen]
    werte = [w["netto"] for w in zeilen]
    farben = [GRUEN if w > 0 else ROT if w < 0 else "#CBD5E1" for w in werte]
    hover = [f"{w['gruppe']}<br>{_eur(w['netto'])}<br>{w['anzahl']} Trades · Gewinnquote "
             f"{_de(w['winrate'], 1, e=' %')}<br>PF {_de(w['profit_factor'], 2)}" for w in zeilen]
    if quer:
        fig = go.Figure(go.Bar(y=namen[::-1], x=werte[::-1], orientation="h", marker_color=farben[::-1],
                               hovertext=hover[::-1], hoverinfo="text"))
        hoehe = max(260, 34 * len(zeilen) + 80)
    else:
        fig = go.Figure(go.Bar(x=namen, y=werte, marker_color=farben, hovertext=hover, hoverinfo="text"))
        hoehe = 320
    fig.update_layout(title=f"Net P&L nach {J.AUFSCHLUESSELUNG[nach]}")
    _hell(fig, hoehe)
    if quer:
        fig.update_xaxes(tickformat="", ticksuffix=" €")
        fig.update_yaxes(ticksuffix="", type="category")
    else:
        fig.update_xaxes(tickformat="", type="category")
    st.plotly_chart(fig, width="stretch", key=P + "an_auf_chart")
    df = pd.DataFrame([{J.AUFSCHLUESSELUNG[nach]: w["gruppe"], "Trades": w["anzahl"],
                        "Anteil": _de(w["anteil"], 1, e=" %"), "Net P&L": _eur(w["netto"]),
                        "Gewinnquote": _de(w["winrate"], 1, e=" %"), "Profit Factor": _de(w["profit_factor"], 2),
                        "Ø Trade": _eur(w["avg_trade"]), "Ø R": _de(w["avg_r"], 2, True),
                        "Bester": _eur(w["bester"]), "Schlechtester": _eur(w["schlechtester"]),
                        "Gebühren": _eur(w["gebuehren"], False)} for w in zeilen])
    st.dataframe(df, hide_index=True, width="stretch")
    if nach == "stunde":
        st.caption("Uhrzeit = Einstiegszeit (Europe/Berlin), wie im Trade eingetragen. Trades ohne Uhrzeit stehen "
                   "unter „ohne Angabe“.")
    elif nach == "session":
        st.caption("Session wie eingetragen, sonst aus der Einstiegszeit: ab 09:00 London, ab 14:30 New York, "
                   "ab 22:00 Asia (Europe/Berlin).")


def _entwicklung(trades, e):
    s = st.session_state
    s.setdefault(P + "an_fenster", 20)
    reihe = J.entwicklung(trades, e["kapital"], e["tag_nach"], s[P + "an_fenster"])
    if len(reihe) < 2:
        st.info("Für Verlaufs-Charts braucht es mindestens 2 Trades mit Ergebnis im gewählten Zeitraum/Filter.")
        return
    x = [r["nr"] for r in reihe]
    info = [f"Trade {r['nr']} · {_datum_de(r['tag'])} · {r['instrument'] or ''}" for r in reihe]
    sp = st.columns(2) if not UI.ist_smartphone() else [st.container(), st.container()]

    def achse(fig, suffix=" €"):
        _hell(fig)
        fig.update_xaxes(tickformat="", title_text="Trade Nr.")
        fig.update_yaxes(ticksuffix=suffix)
        return fig

    fig = go.Figure(go.Scatter(x=x, y=[r["kumuliert"] for r in reihe], mode="lines", line=dict(color="#7C3AED",
                               width=2.5), fill="tozeroy", fillcolor="rgba(124,58,237,.12)", customdata=info,
                               hovertemplate="%{customdata}<br>kumuliert %{y:,.2f} €<extra></extra>"))
    fig.update_layout(title="Equity-Kurve (kumulierter Netto-G/V)")
    sp[0].plotly_chart(achse(fig), width="stretch", key=P + "an_eq")
    mit_pct = e["kapital"] and all(r["drawdown_pct"] is not None for r in reihe)
    y = [r["drawdown_pct"] for r in reihe] if mit_pct else [r["drawdown"] for r in reihe]
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", line=dict(color=ROT, width=2), fill="tozeroy",
                               fillcolor="rgba(220,38,38,.15)", customdata=info,
                               hovertemplate="%{customdata}<br>%{y:,.2f}" + (" %" if mit_pct else " €")
                               + "<extra></extra>"))
    fig.update_layout(title="Drawdown (Abstand zum bisherigen Hoch)")
    sp[1].plotly_chart(achse(fig, " %" if mit_pct else " €"), width="stretch", key=P + "an_dd")
    st.select_slider("Gleitendes Fenster (Trades)", options=[10, 20, 30, 50], key=P + "an_fenster",
                     help="Gleitende Gewinnquote und gleitender Profit Factor über die jeweils letzten N Trades.")
    sp = st.columns(2) if not UI.ist_smartphone() else [st.container(), st.container()]
    for spalte, feld, titel, suffix, schl in ((sp[0], "winrate", "Gewinnquote", " %", "wr"),
                                             (sp[1], "profit_factor", "Profit Factor", "", "pf")):
        fig = go.Figure()
        fig.add_scatter(x=x, y=[r[feld] for r in reihe], mode="lines", name="Gesamt (kumuliert)",
                        line=dict(color="#7C3AED", width=2.5), customdata=info,
                        hovertemplate="%{customdata}<br>%{y:,.2f}" + suffix + "<extra>gesamt</extra>")
        gl = "winrate_gleitend" if feld == "winrate" else "pf_gleitend"
        fig.add_scatter(x=x, y=[r[gl] for r in reihe], mode="lines", name=f"Letzte {s[P + 'an_fenster']} Trades",
                        line=dict(color="#F59E0B", width=2, dash="dot"), customdata=info,
                        hovertemplate="%{customdata}<br>%{y:,.2f}" + suffix + "<extra>gleitend</extra>")
        if feld == "profit_factor":
            fig.add_hline(y=1, line=dict(color=GRAU, dash="dash", width=1))
        fig.update_layout(title=f"{titel}-Entwicklung")
        achse(fig, suffix)
        fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.25, x=0))
        spalte.plotly_chart(fig, width="stretch", key=P + "an_" + schl)
    st.caption("Gleitender Profit Factor fehlt, solange im Fenster kein Verlust liegt (dann wäre er unendlich).")
    s.setdefault(P + "an_balken", "Monat")
    st.segmented_control("Net P&L je", ["Woche", "Monat", "Jahr"], key=P + "an_balken")
    b_art = ARTEN[s.get(P + "an_balken") or "Monat"]
    monate = J.periodenliste(trades, b_art, e["kapital"], e["tag_nach"])[::-1]
    if not monate:
        return
    fig = go.Figure(go.Bar(x=[_periode_kurz(b_art, w["von"]) for w in monate],
                           y=[w["netto"] for w in monate],
                           marker_color=[GRUEN if w["netto"] >= 0 else ROT for w in monate],
                           customdata=[[w["anzahl"], _de(w["winrate"], 1, e=" %")] for w in monate],
                           hovertemplate="%{x}<br>%{y:,.2f} €<br>%{customdata[0]} Trades · "
                                         "%{customdata[1]}<extra></extra>"))
    fig.update_layout(title=f"Net P&L je {s.get(P + 'an_balken') or 'Monat'}")
    _hell(fig)
    fig.update_xaxes(tickformat="", type="category")
    st.plotly_chart(fig, width="stretch", key=P + "an_monate")


def _analysen(daten):
    if not daten["trades"]:
        _leer_hinweis()
        return
    e = daten["einstellungen"]
    trades, ohne_zeit = _filter(daten, beide=True)
    t1, t2, t3 = st.tabs(["📆 Perioden-Analyse", "🧩 Performance nach …", "📈 Entwicklung"])
    with t1:
        st.caption("Tag, Woche (Mo–So), Monat oder Jahr – mit Vergleich zur Vorperiode. Es gelten alle Filter "
                   "außer dem Zeitraum; die Periode wählst du hier.")
        _perioden_analyse(ohne_zeit, e)
    with t2:
        st.caption("Nach Instrument, Setup, Session, Wochentag, Uhrzeit, Long/Short, Markt, Emotion oder "
                   "Regelkonformität – im gewählten Zeitraum und Filter.")
        _aufschluesselung(trades, e)
    with t3:
        st.caption("Verlauf Trade für Trade im gewählten Zeitraum und Filter.")
        _entwicklung(trades, e)


# ------------------------------------------------------------------------------------------ Trading-Score
def _score_farbe(x):
    return GRAU if x is None else GRUEN if x >= 65 else "#D97706" if x >= 50 else ROT


def _score_karte(sc):
    return _karte("Trading-Score", f"{sc['score']} / 100" if sc["score"] is not None else "–",
                  f"{sc['note']} · Qualität & Disziplin der Ausführung", _score_farbe(sc["score"]))


def _score_seite(daten):
    if not daten["trades"]:
        _leer_hinweis()
        return
    e = daten["einstellungen"]
    trades = _filter(daten)
    sc = J.trading_score(trades, e, daten["trades"])
    if sc["score"] is None:
        st.info("Im gewählten Zeitraum/Filter gibt es keine Trades mit Ergebnis – kein Score.")
        return
    sp = st.columns([1, 1.4]) if not UI.ist_smartphone() else [st.container(), st.container()]
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=sc["score"], number=dict(suffix=" / 100", font=dict(size=34)),
        title=dict(text=f"Trading-Score · {sc['note']}", font=dict(size=16)),
        gauge=dict(axis=dict(range=[0, 100], tickvals=[0, 50, 65, 80, 100]),
                   bar=dict(color=_score_farbe(sc["score"]), thickness=0.3),
                   steps=[dict(range=[0, 50], color="#FEE2E2"), dict(range=[50, 65], color="#FEF3C7"),
                          dict(range=[65, 80], color="#DCFCE7"), dict(range=[80, 100], color="#BBF7D0")])))
    fig.update_layout(paper_bgcolor="#FFFFFF", font=dict(color="#334155"), height=290,
                      margin=dict(l=25, r=25, t=60, b=10))
    sp[0].plotly_chart(fig, width="stretch", key=P + "sc_gauge")
    fs = sc["faktoren"]
    namen = [x["name"] for x in fs][::-1]
    werte = [x["wert"] if x["wert"] is not None else 0 for x in fs][::-1]
    fig = go.Figure(go.Bar(y=namen, x=werte, orientation="h",
                           marker_color=[_score_farbe(x["wert"]) if x["wert"] is not None else "#E2E8F0"
                                         for x in fs][::-1],
                           text=[f"{x['wert']:.0f}" if x["wert"] is not None else "keine Daten" for x in fs][::-1],
                           textposition="auto", hovertext=[x["basis"] for x in fs][::-1], hoverinfo="text"))
    fig.update_layout(title="Faktoren (je 0–100 Punkte)")
    _hell(fig, 320)
    fig.update_xaxes(range=[0, 100], tickformat="", ticksuffix="")
    fig.update_yaxes(ticksuffix="", type="category", tickmode="array", tickvals=namen, ticktext=namen)
    sp[1].plotly_chart(fig, width="stretch", key=P + "sc_faktoren")
    st.caption(f"Grundlage: {_n(sc['anzahl'], 'Trade', 'Trades')} im gewählten Zeitraum/Filter. Der Score bewertet "
               "vor allem Qualität und Disziplin – Profit Factor und Konstanz sind nur zwei von acht Faktoren.")
    schwach = sorted([x for x in fs if x["wert"] is not None and x["gewicht"] > 0], key=lambda x: x["wert"])[:2]
    if schwach and schwach[0]["wert"] < 80:
        st.markdown("##### 🔧 Größtes Verbesserungspotenzial")
        _raster([_karte(x["name"], f"{x['wert']:.0f} Punkte", x["tipp"], _score_farbe(x["wert"])) for x in schwach])
    gesamt = sum(x["gewicht"] for x in fs if x["wert"] is not None) or 1
    df = pd.DataFrame([{"Faktor": x["name"], "Punkte": "–" if x["wert"] is None else f"{x['wert']:.0f}",
                        "Gewicht": "zählt nicht (keine Daten)" if x["wert"] is None else
                        f"{x['gewicht'] / gesamt * 100:.0f} %", "Grundlage": x["basis"]} for x in fs])
    st.dataframe(df, hide_index=True, width="stretch")
    with st.expander("ℹ️ So wird der Score berechnet"):
        st.markdown(
            "- **Regelkonformität:** Anteil Trades mit eingehaltener Regel-Checkliste.\n"
            "- **Risikomanagement:** Mittel aus Stop gesetzt, Risiko ≤ Limit je Trade (Einstellungen) und "
            "Verlust nicht größer als das geplante Risiko (+10 % Toleranz für Slippage).\n"
            "- **Konstanz:** Anteil Gewinntage – 30 % = 0 Punkte, 70 % = 100 Punkte (ab 3 Handelstagen).\n"
            "- **Profit Factor / CRV:** 0,5 = 0 · 1 = 40 · 2 = 80 · ab 3 = 100 Punkte.\n"
            "- **Disziplin:** Einstiege ohne negative Emotion (Liste in den Einstellungen) und Tage innerhalb der "
            "max. Trade-Anzahl.\n"
            "- **Qualität der Setups:** Trades mit definiertem Setup und Trades in Setups mit positivem "
            "Erwartungswert (Setups ab 5 Trades, über alle Trades).\n"
            "- **Tageslimit:** Anteil Handelstage, an denen der Verlust das Tageslimit nicht überschritten hat.\n\n"
            "Gewichte änderst du in den Einstellungen. Faktoren ohne Daten zählen nicht.")
    st.markdown("#### 📈 Entwicklung des Scores")
    s = st.session_state
    s.setdefault(P + "sc_art", "Woche")
    st.segmented_control("Je", ["Tag", "Woche", "Monat"], key=P + "sc_art", label_visibility="collapsed")
    art = ARTEN[s.get(P + "sc_art") or "Woche"]
    verlauf = J.score_verlauf(trades, e, art, daten["trades"])
    if len(verlauf) < 2:
        st.info("Für einen Verlauf braucht es Trades in mindestens zwei Perioden.")
        return
    x = [_periode_kurz(art, w["von"]) for w in verlauf]
    fig = go.Figure()
    fig.add_scatter(x=x, y=[w["score"] for w in verlauf], mode="lines+markers", name="Score",
                    line=dict(color="#7C3AED", width=2.5),
                    marker=dict(size=9, color=[_score_farbe(w["score"]) for w in verlauf]),
                    customdata=[[w["anzahl"], _eur(w["netto"])] for w in verlauf],
                    hovertemplate="%{x}<br>Score %{y}<br>%{customdata[0]} Trades · %{customdata[1]}<extra></extra>")
    fig.add_hrect(y0=65, y1=100, fillcolor="#22C55E", opacity=0.06, line_width=0)
    fig.add_hrect(y0=0, y1=50, fillcolor="#EF4444", opacity=0.05, line_width=0)
    fig.update_layout(title=f"Trading-Score je {s.get(P + 'sc_art')}")
    _hell(fig, 320)
    fig.update_xaxes(tickformat="", type="category")
    fig.update_yaxes(range=[0, 100], ticksuffix="")
    st.plotly_chart(fig, width="stretch", key=P + "sc_verlauf")
    namen = {k: n for k, n, _g in J.SCORE_FAKTOREN}
    df = pd.DataFrame([{"Zeitraum": xx, "Score": w["score"], "Trades": w["anzahl"], "Net P&L": _eur(w["netto"]),
                        **{namen[k]: ("–" if v is None else f"{v:.0f}") for k, v in w["faktoren"].items()}}
                       for xx, w in zip([_periode_name(art, w["von"], w["bis"]) for w in verlauf], verlauf)][::-1])
    st.dataframe(df, hide_index=True, width="stretch")


# ------------------------------------------------------------------------------------------ Strategien & Setups
def _setup_neu(h):
    s = st.session_state
    name = (s.get(P + "st_neu") or "").strip()
    fehler = {}

    def aendern(d):
        d2, f = J.setup_speichern(d, name)
        fehler["f"] = f
        return None if f else d2
    ok = _schreiben(h, aendern, "setup neu")
    if fehler.get("f"):
        _melden("fehler", fehler["f"])
    else:
        _melden("ok" if ok else "fehler", f"Setup „{name}“ angelegt." if ok else "Speichern hat nicht geklappt.")
        s[P + "st_wahl"] = name
    s[P + "st_neu"] = ""


def _setup_info_speichern(h, name):
    s = st.session_state
    info = {f: s.get(f"{P}st_{f}_{name}", "") for f in J.SETUP_FELDER}
    info["aktiv"] = bool(s.get(f"{P}st_aktiv_{name}", True))
    ok = _schreiben(h, lambda d: J.setup_speichern(d, name, info)[0], "setup info")
    _melden("ok" if ok else "fehler", f"Setup „{name}“ gespeichert." if ok else "Speichern hat nicht geklappt.")


def _setup_entfernen(h, name):
    ok = _schreiben(h, lambda d: J.setup_entfernen(d, name), "setup entfernt")
    st.session_state.pop(P + "st_wahl", None)
    _melden("ok" if ok else "fehler", f"Setup „{name}“ entfernt – die Trades behalten den Namen."
            if ok else "Entfernen hat nicht geklappt.")


def _setups_seite(h, daten):
    s = st.session_state
    e = daten["einstellungen"]
    uebersicht = J.setup_uebersicht(daten)
    c = st.columns([3, 1])
    c[0].text_input("Neues Setup", key=P + "st_neu", placeholder="z. B. Opening Range Breakout",
                    label_visibility="collapsed")
    c[1].button("➕ Setup anlegen", key=P + "st_neu_btn", on_click=_setup_neu, args=(h,), width="stretch")
    if not uebersicht:
        st.markdown('<div class="tj-leer"><b>Noch keine Setups.</b><br>Lege oben deine Strategien/Setups an oder '
                    'trage bei deinen Trades ein Setup ein – hier siehst du dann, welche am besten funktionieren.'
                    '</div>', unsafe_allow_html=True)
        return
    mit = [w for w in uebersicht if w["anzahl"]]
    if mit:
        x = [w["name"] for w in mit]
        fig = go.Figure(go.Bar(x=x, y=[w["netto"] for w in mit],
                               marker_color=[GRUEN if w["netto"] > 0 else ROT if w["netto"] < 0 else "#CBD5E1"
                                             for w in mit],
                               customdata=[[w["anzahl"], _de(w["winrate"], 1, e=" %"), _de(w["profit_factor"], 2),
                                            w["score"] if w["score"] is not None else "–"] for w in mit],
                               hovertemplate="%{x}<br>%{y:,.2f} €<br>%{customdata[0]} Trades · Gewinnquote "
                                             "%{customdata[1]}<br>PF %{customdata[2]} · Score %{customdata[3]}"
                                             "<extra></extra>"))
        fig.update_layout(title="Net P&L je Setup")
        _hell(fig, 300)
        fig.update_xaxes(tickformat="", type="category")
        st.plotly_chart(fig, width="stretch", key=P + "st_chart")
    df = pd.DataFrame([{"Setup": w["name"] + ("" if w["info"]["aktiv"] else " (pausiert)"),
                        "Trades": w["anzahl"], "Net P&L": _eur(w["netto"]) if w["anzahl"] else "–",
                        "Gewinnquote": _de(w["winrate"], 1, e=" %"), "Profit Factor": _de(w["profit_factor"], 2),
                        "Ø Trade": _eur(w["avg_trade"]), "Ø R": _de(w["avg_r"], 2, True),
                        "Score": "–" if w["score"] is None else str(w["score"]),
                        "Letzter Trade": _datum_de(w["letzter"])[4:] if w["letzter"] else "–",
                        "In Liste": "ja" if w["definiert"] else "nein"} for w in uebersicht])
    st.dataframe(df, hide_index=True, width="stretch")
    namen = [w["name"] for w in uebersicht]
    if s.get(P + "st_wahl") not in namen:
        s[P + "st_wahl"] = namen[0]
    st.selectbox("Setup ansehen und beschreiben", namen, key=P + "st_wahl")
    w = next(x for x in uebersicht if x["name"] == s[P + "st_wahl"])
    name = w["name"]
    info = w["info"]
    if w["anzahl"]:
        _raster([_karte("Net P&L", _eur(w["netto"]), _n(w["anzahl"], "Trade", "Trades"), _farbe(w["netto"])),
                 _karte("Gewinnquote", _de(w["winrate"], 1, e=" %"), f"{w['gewinner']} G · {w['verlierer']} V"),
                 _karte("Profit Factor", _de(w["profit_factor"], 2)),
                 _karte("Ø R / Ø Trade", f"{_de(w['avg_r'], 2, True)}", _eur(w["avg_trade"])),
                 _karte("Trading-Score", "–" if w["score"] is None else f"{w['score']} / 100",
                        J.score_note(w["score"]), _score_farbe(w["score"]))])
    with st.container(border=True):
        st.markdown(f"**📝 Beschreibung: {name}**")
        labels = {"beschreibung": "Idee / Beschreibung", "einstieg": "Einstiegskriterien",
                  "ausstieg": "Ausstieg & Trade-Management", "maerkte": "Märkte / Instrumente",
                  "zeitrahmen": "Zeitrahmen / Session"}
        for f in ("beschreibung", "einstieg", "ausstieg"):
            st.text_area(labels[f], value=info[f], key=f"{P}st_{f}_{name}", height=90)
        c = st.columns(2)
        for spalte, f in zip(c, ("maerkte", "zeitrahmen")):
            spalte.text_input(labels[f], value=info[f], key=f"{P}st_{f}_{name}")
        st.toggle("Aktiv (pausierte Setups bleiben in der Statistik)", value=info["aktiv"], key=f"{P}st_aktiv_{name}")
        c = st.columns([2, 1])
        c[0].button("💾 Setup speichern", key=P + "st_speichern", type="primary", width="stretch",
                    on_click=_setup_info_speichern, args=(h, name))
        with c[1].popover("🗑️ Entfernen", width="stretch"):
            st.caption("Entfernt das Setup aus deiner Liste und die Beschreibung. Deine Trades bleiben unverändert.")
            st.button("Ja, entfernen", key=P + "st_entfernen", on_click=_setup_entfernen, args=(h, name))
    ts = [t for t in daten["trades"] if (t.get("setup") or "") == name]
    if len(ts) >= 2:
        reihe = J.entwicklung(ts, e["kapital"], e["tag_nach"])
        fig = go.Figure(go.Scatter(x=[r["nr"] for r in reihe], y=[r["kumuliert"] for r in reihe], mode="lines",
                                   line=dict(color="#7C3AED", width=2.5), fill="tozeroy",
                                   fillcolor="rgba(124,58,237,.12)",
                                   customdata=[_datum_de(r["tag"]) for r in reihe],
                                   hovertemplate="Trade %{x} · %{customdata}<br>%{y:,.2f} €<extra></extra>"))
        fig.update_layout(title=f"Equity-Kurve {name}")
        _hell(fig, 260)
        fig.update_xaxes(tickformat="", title_text="Trade Nr.")
        st.plotly_chart(fig, width="stretch", key=P + "st_eq")
    if ts:
        st.markdown(f"##### Letzte Trades mit {name}")
        for t in J.sortiert(ts)[::-1][:10]:
            _trade_detail(h, daten, t, "setup")


# ------------------------------------------------------------------------------------------ Journal
STIMMUNG = {1: "😣 1", 2: "🙁 2", 3: "😐 3", 4: "🙂 4", 5: "😄 5"}


def _journal_kurz(daten, tag):
    j = (daten.get("journal") or {}).get(tag)
    c = st.columns([3, 1])
    if j:
        with c[0].expander("📓 Journal-Eintrag des Tages", expanded=False):
            _journal_anzeige(j)
    c[1].button("📓 Journal" if not j else "✏️ Journal", key=P + "tag_journal", on_click=_gehe,
                args=("Journal",), kwargs={"jn_tag": datetime.date.fromisoformat(tag)}, width="stretch")


def _journal_anzeige(j):
    kopf = []
    if j.get("stimmung"):
        kopf.append(f"Stimmung {STIMMUNG[j['stimmung']]}")
    if j.get("fokus"):
        kopf.append(f"Fokus {j['fokus']}/5")
    if j.get("tags"):
        kopf.append(" ".join("#" + x for x in j["tags"]))
    if kopf:
        st.caption(" · ".join(kopf))
    for f in J.JOURNAL_FELDER:
        if j.get(f):
            st.markdown(f"**{J.JOURNAL_NAMEN[f]}**")
            st.text(j[f])


def _journal_speichern(h, tag, leeren=False):
    s = st.session_state
    roh = {} if leeren else {f: s.get(f"{P}jn_{f}_{tag}") for f in J.JOURNAL_FELDER + ("stimmung", "fokus", "tags")}
    ok = _schreiben(h, lambda d: J.journal_speichern(d, tag, roh)[0], "journal")
    if leeren:
        for f in J.JOURNAL_FELDER + ("stimmung", "fokus", "tags"):
            s.pop(f"{P}jn_{f}_{tag}", None)
    _melden("ok" if ok else "fehler", ("Journal-Eintrag gelöscht." if leeren else "Journal-Eintrag gespeichert.")
            if ok else "Speichern hat nicht geklappt.")


def _journal_seite(h, daten):
    s = st.session_state
    e = daten["einstellungen"]
    s.setdefault(P + "jn_tag", _heute())
    d = st.date_input("Tag", key=P + "jn_tag", format="DD.MM.YYYY")
    tag = d.isoformat()
    j = (daten.get("journal") or {}).get(tag) or {}
    w = J.tage(daten["trades"], e["kapital"], e["tag_nach"]).get(tag)
    if w:
        _raster([_karte("Tages-G/V (netto)", _eur(w["netto"]), _n(w["anzahl"], "Trade", "Trades"),
                        _farbe(w["netto"])),
                 _karte("Gewinnquote", _de(w["winrate"], 0, e=" %"), f"{w['gewinner']} G · {w['verlierer']} V"),
                 _karte("Regelverstöße", str(w["regel_verstoesse"]), "", ROT if w["regel_verstoesse"] else GRUEN)])
    else:
        st.caption(f"{_datum_de(tag)}: keine Trades – ein Eintrag (z. B. Vorbereitung oder Pause-Tag) geht trotzdem.")
    with st.container(border=True):
        c = st.columns(2)
        c[0].select_slider("Stimmung", options=[None, 1, 2, 3, 4, 5], value=j.get("stimmung"),
                           format_func=lambda x: "–" if x is None else STIMMUNG[x], key=f"{P}jn_stimmung_{tag}")
        c[1].select_slider("Fokus / Konzentration", options=[None, 1, 2, 3, 4, 5], value=j.get("fokus"),
                           format_func=lambda x: "–" if x is None else f"{x}/5", key=f"{P}jn_fokus_{tag}")
        for f in J.JOURNAL_FELDER:
            st.text_area(J.JOURNAL_NAMEN[f], value=j.get(f, ""), key=f"{P}jn_{f}_{tag}", height=90)
        st.text_input("Schlagworte (mit Komma getrennt)", value=", ".join(j.get("tags") or []),
                      key=f"{P}jn_tags_{tag}", placeholder="z. B. geduldig, News-Tag, Overtrading")
        c = st.columns([2, 1])
        c[0].button("💾 Eintrag speichern", key=P + "jn_speichern", type="primary", width="stretch",
                    on_click=_journal_speichern, args=(h, tag))
        if j:
            with c[1].popover("🗑️ Löschen", width="stretch"):
                st.button("Ja, Eintrag löschen", key=P + "jn_loeschen", on_click=_journal_speichern,
                          args=(h, tag, True))
    st.markdown("#### 📚 Alle Einträge")
    suche = st.text_input("Suche im Journal", key=P + "jn_suche", placeholder="Wort oder Schlagwort")
    liste = J.journal_liste(daten, suche)
    if not liste:
        st.caption("Noch keine Einträge." if not suche else "Keine Treffer.")
    td = J.tage(daten["trades"], e["kapital"], e["tag_nach"])
    for t, je in liste[:60]:
        w = td.get(t)
        titel = f"{_datum_de(t)}" + (f" · {_eur(w['netto'])}" if w else " · kein Trade")
        if je.get("stimmung"):
            titel += f" · {STIMMUNG[je['stimmung']]}"
        with st.expander(titel):
            _journal_anzeige(je)
            st.button("✏️ Bearbeiten", key=f"{P}jn_bearb_{t}", on_click=_gehe, args=("Journal",),
                      kwargs={"jn_tag": datetime.date.fromisoformat(t)})


# ------------------------------------------------------------------------------------------ Reports
def _reports_seite(daten):
    if not daten["trades"]:
        _leer_hinweis()
        return
    e = daten["einstellungen"]
    trades = _filter(daten)
    if not trades:
        st.info("Im gewählten Zeitraum/Filter gibt es keine Trades.")
        return
    tage_ = sorted(J.handelstag(t, e["tag_nach"]) for t in trades if J.handelstag(t, e["tag_nach"]))
    st.markdown(f"#### 📑 Report {_datum_de(tage_[0])[4:]} – {_datum_de(tage_[-1])[4:]}")
    st.caption("Zeitraum und Filter oben ändern den Report. Alle Werte netto nach Gebühren.")
    k = J.kennzahlen(trades, e["kapital"], e["tag_nach"])
    sc = J.trading_score(trades, e, daten["trades"])
    _kennzahlen_karten(k, e, [_score_karte(sc)])
    erk = J.erkenntnisse(trades, e)
    sp = st.columns(2) if not UI.ist_smartphone() else [st.container(), st.container()]
    with sp[0].container(border=True):
        st.markdown("**💪 Stärken**")
        for x in erk["staerken"] or ["Noch zu wenig Trades je Gruppe (ab 3) für eine Aussage."]:
            st.markdown(f"- {_e(x)}")
    with sp[1].container(border=True):
        st.markdown("**⚠️ Schwächen**")
        for x in erk["schwaechen"] or ["Keine auffälligen Schwächen gefunden."]:
            st.markdown(f"- {_e(x)}")
    tab = J.statistik_tabellen(trades, e, daten["trades"])
    sp = st.columns(2) if not UI.ist_smartphone() else [st.container(), st.container()]
    for spalte, blatt in ((sp[0], "Setups"), (sp[1], "Instrumente")):
        with spalte:
            st.markdown(f"##### {blatt}")
            df = pd.DataFrame([{z_name: z[z_name] for z_name in list(z)[:1]} |
                               {"Trades": z["Trades"], "Net P&L": _eur(z["Net P&L €"]),
                                "Gewinnquote": _de(z["Gewinnquote %"], 1, e=" %"),
                                "Profit Factor": z["Profit Factor"] if isinstance(z["Profit Factor"], str)
                                else _de(z["Profit Factor"], 2)} for z in tab[blatt]])
            st.dataframe(df, hide_index=True, width="stretch")
    st.markdown("##### ⬇️ Statistiken exportieren")
    stempel = f"{tage_[0].replace('-', '')}_{tage_[-1].replace('-', '')}"
    c = st.columns(2)
    try:
        puffer = io.BytesIO()
        with pd.ExcelWriter(puffer) as xl:
            for blatt, zeilen in tab.items():
                pd.DataFrame(zeilen or [{"Hinweis": "keine Daten"}]).to_excel(xl, sheet_name=blatt[:31], index=False)
        c[0].download_button("📊 Excel (alle Statistiken)", puffer.getvalue(), f"trading_report_{stempel}.xlsx",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             width="stretch", key=P + "rep_xlsx")
    except Exception as ex:                                   # z. B. openpyxl fehlt
        c[0].caption(f"Excel-Export nicht möglich: {ex}")
    blatt = c[1].selectbox("CSV-Tabelle", list(tab), key=P + "rep_blatt", label_visibility="collapsed")
    csv = pd.DataFrame(tab[blatt]).to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    c[1].download_button(f"📄 CSV: {blatt}", csv, f"trading_report_{blatt.lower()}_{stempel}.csv", "text/csv",
                         width="stretch", key=P + "rep_csv")


# ------------------------------------------------------------------------------------------ Kalender
def _gehe(seite, **werte):
    s = st.session_state
    s[P + "seite"] = seite
    for k, v in werte.items():
        s[P + k] = v


def _kal_setzen(ansicht=None, datum=None, tag=None):
    s = st.session_state
    if ansicht:
        s[P + "kal_ansicht"] = ansicht
    if datum:
        s[P + "kal_datum"] = datum
    s[P + "kal_tag"] = tag


def _kal_schritt(richtung, a):
    s = st.session_state
    d = s.get(P + "kal_datum") or _heute()
    if a == "Monat":
        m = d.month - 1 + richtung
        d = datetime.date(d.year + m // 12, m % 12 + 1, 1)
    elif a == "Woche":
        d = d + datetime.timedelta(days=7 * richtung)
    elif a == "Tag":
        d = d + datetime.timedelta(days=richtung)
    else:
        d = datetime.date(d.year + richtung, 1, 1)
    s[P + "kal_datum"] = d
    s[P + "kal_tag"] = d.isoformat() if a == "Tag" else None


def _zell_css(schluessel, farbe):
    bg, rand, text = TAGFARBE[farbe]
    return (f".st-key-{schluessel} button {{ background:{bg} !important; border:1px solid {rand} !important; "
            f"color:{text} !important; }}")


def _zelle_text(tag, w, klein):
    if not w:
        return f"**{tag.day}**"
    if klein:
        return f"**{tag.day}**\n{_kurz(w['netto'])}"
    zeilen = [f"**{tag.day}**", _eur(w["netto"]), f"{w['anzahl']} Trade{'s' if w['anzahl'] != 1 else ''}"
              + (f" · {w['winrate']} %" if w["winrate"] is not None else "")]
    if w.get("avg_crv") is not None:
        zeilen.append(f"CRV {_de(w['avg_crv'], 1)}")
    if w.get("setups"):
        zeilen.append(w["setups"][0][:14])
    return "\n".join(zeilen)


def _tag_knopf(spalte, tag, td, css):
    w = td.get(tag.isoformat())
    sk = f"{P}k_{tag.strftime('%Y%m%d')}"
    css.append(_zell_css(sk, J.farbe_tag(w["netto"] if w else None)))
    if tag == _heute():
        css.append(f".st-key-{sk} button {{ box-shadow:0 0 0 2px #7C3AED inset; }}")
    spalte.button(_zelle_text(tag, w, UI.ist_smartphone()), key=sk, on_click=_kal_setzen,
                  kwargs={"tag": tag.isoformat()}, width="stretch",
                  help=f"{_datum_de(tag.isoformat())}: {_eur(w['netto'])}, {w['anzahl']} Trades" if w else None)


def _woche_html(woche, td):
    tage_ = [d for d in woche if d]
    s = J.summe_zeitraum(td, tage_[0].isoformat(), tage_[-1].isoformat())
    f = _farbe(s["netto"]) if s["anzahl"] else "#94A3B8"
    return (f'<div class="tj-woche">Woche {tage_[0].isocalendar()[1]}<br><b style="color:{f}">'
            f'{_eur(s["netto"]) if s["anzahl"] else "–"}</b><br>{_n(s["anzahl"], "Trade", "Trades")} · '
            f'{_n(s["tage"], "Tag", "Tage")}'
            + (f"<br>{s['winrate']} % Gewinner" if s["winrate"] is not None else "") + "</div>")


def _kalender(h, daten, trades, nur_monat=False):
    s = st.session_state
    e = daten["einstellungen"]
    td = J.tage(trades, e["kapital"], e["tag_nach"])
    s.setdefault(P + "kal_ansicht", "Monat")
    s.setdefault(P + "kal_datum", _heute())
    if nur_monat:
        ansicht = "Monat"
    else:
        ansicht = st.segmented_control("Ansicht", ["Tag", "Woche", "Monat", "Jahr"], key=P + "kal_ansicht",
                                       width="stretch", label_visibility="collapsed") or "Monat"
    d = s[P + "kal_datum"]
    if ansicht == "Monat":
        titel = f"{MONATE[d.month - 1]} {d.year}"
        von, bis = d.replace(day=1), (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - \
            datetime.timedelta(days=1)
    elif ansicht == "Woche":
        von = d - datetime.timedelta(days=d.weekday())
        bis = von + datetime.timedelta(days=6)
        titel = f"KW {von.isocalendar()[1]} · {von.strftime('%d.%m.')} – {bis.strftime('%d.%m.%Y')}"
    elif ansicht == "Tag":
        von = bis = d
        titel = _datum_de(d.isoformat())
    else:
        von, bis = d.replace(month=1, day=1), d.replace(month=12, day=31)
        titel = str(d.year)
    summe = J.summe_zeitraum(td, von.isoformat(), bis.isoformat())
    c = st.columns([1, 4, 1, 1]) if not UI.ist_smartphone() else st.columns([1, 3, 1])
    c[0].button("◀", key=P + "kal_zurueck", on_click=_kal_schritt, args=(-1, ansicht), width="stretch")
    c[1].markdown(f"<div style='text-align:center;font-weight:800;font-size:1.1rem;padding-top:4px'>{_e(titel)} · "
                  f"<span style='color:{_farbe(summe['netto'])}'>{_eur(summe['netto'])}</span> "
                  f"<span style='color:#94A3B8;font-weight:500;font-size:.85rem'>({summe['anzahl']} Trades)</span>"
                  "</div>", unsafe_allow_html=True)
    c[2].button("▶", key=P + "kal_vor", on_click=_kal_schritt, args=(1, ansicht), width="stretch")
    if len(c) > 3:
        c[3].button("Heute", key=P + "kal_heute", on_click=_kal_setzen,
                    kwargs={"datum": _heute(), "tag": _heute().isoformat() if ansicht == "Tag" else None},
                    width="stretch")
    css = []
    if ansicht == "Jahr":
        _jahr(d.year, td, css)
    elif ansicht == "Tag":
        _tag_ansicht(h, daten, trades, d.isoformat(), td)
        return
    else:
        wochen = J.monatsraster(d.year, d.month) if ansicht == "Monat" else \
            [[von + datetime.timedelta(days=i) for i in range(7)]]
        mit_woche = ansicht == "Monat" and not UI.ist_smartphone()
        st.markdown(f'<div class="tj-kopf{" acht" if mit_woche else ""}">'
                    + "".join(f"<div>{w}</div>" for w in WOCHENTAGE) + ("<div>Woche</div>" if mit_woche else "")
                    + "</div>", unsafe_allow_html=True)
        with st.container(key=P + "kal"):
            for woche in wochen:
                sp = st.columns(8 if mit_woche else 7, gap="small")
                for i, tag in enumerate(woche):
                    if tag:
                        _tag_knopf(sp[i], tag, td, css)
                    else:
                        sp[i].markdown("&nbsp;")
                if mit_woche:
                    sp[7].markdown(_woche_html(woche, td), unsafe_allow_html=True)
        if ansicht == "Woche":
            w = J.summe_zeitraum(td, von.isoformat(), bis.isoformat())
            _raster([_karte("Woche netto", _eur(w["netto"]), f"{w['anzahl']} Trades · {w['tage']} Handelstage",
                            _farbe(w["netto"])),
                     _karte("Gewinnquote", _de(w["winrate"], 0, e=" %"), "Gewinner / (Gewinner + Verlierer)")])
    if css:
        st.markdown("<style>" + "\n".join(css) + "</style>", unsafe_allow_html=True)
    tag = s.get(P + "kal_tag")
    if tag and von.isoformat() <= tag <= bis.isoformat():
        _tag_ansicht(h, daten, trades, tag, td, schliessen=True)
    elif not nur_monat and ansicht != "Jahr":
        st.caption("Tipp: Tag antippen, um alle Trades dieses Tages zu sehen.")


def _jahr(jahr, td, css):
    with st.container(key=P + "jahr"):
        for reihe in range(0, 12, 4 if not UI.ist_smartphone() else 3):
            n = 4 if not UI.ist_smartphone() else 3
            sp = st.columns(n)
            for i in range(n):
                m = reihe + i + 1
                if m > 12:
                    continue
                von = datetime.date(jahr, m, 1)
                bis = (von.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
                w = J.summe_zeitraum(td, von.isoformat(), bis.isoformat())
                sk = f"{P}m_{jahr}{m:02d}"
                css.append(_zell_css(sk, J.farbe_tag(w["netto"] if w["anzahl"] else None)))
                text = (f"**{MONATE[m - 1][:3]}**\n{_eur(w['netto']) if w['anzahl'] else '–'}"
                        + (f"\n{w['anzahl']} Trades · {w['winrate']} %" if w["anzahl"] and w["winrate"] is not None
                           else f"\n{w['anzahl']} Trades" if w["anzahl"] else ""))
                sp[i].button(text, key=sk, on_click=_kal_setzen, kwargs={"ansicht": "Monat", "datum": von},
                             width="stretch")


def _tag_ansicht(h, daten, trades, tag, td, schliessen=False):
    e = daten["einstellungen"]
    w = td.get(tag)
    kopf = st.columns([5, 1]) if schliessen else [st.container()]
    kopf[0].markdown(f"##### {_datum_de(tag)}")
    if schliessen:
        kopf[1].button("✕", key=P + "tag_zu", on_click=_kal_setzen, help="Tagesdetails schließen")
    if not w:
        st.markdown('<div class="tj-leer">An diesem Tag wurde nicht gehandelt.</div>', unsafe_allow_html=True)
        st.button("➕ Trade für diesen Tag eintragen", key=P + "tag_neu", on_click=_neuer_trade_am, args=(tag,))
        _journal_kurz(daten, tag)
        return
    ts = [t for t in trades if J.handelstag(t, e["tag_nach"]) == tag]
    k = J.kennzahlen(ts, e["kapital"], e["tag_nach"])
    _raster([_karte("Tages-G/V (netto)", _eur(w["netto"]), f"Gebühren {_eur(-w['gebuehren']) if w['gebuehren'] else '0 €'}",
                    _farbe(w["netto"])),
             _karte("Trades", str(w["anzahl"]), f"{w['gewinner']} Gewinner · {w['verlierer']} Verlierer"),
             _karte("Gewinnquote", _de(w["winrate"], 0, e=" %")),
             _karte("Ø CRV / Ø R", f"{_de(w['avg_crv'], 2)} / {_de(w['avg_r'], 2, True)}"),
             _karte("Profit Factor", _de(k["profit_factor"], 2)),
             _karte("Regelverstöße", str(w["regel_verstoesse"]), "Trades mit verletzten Regeln",
                    ROT if w["regel_verstoesse"] else GRUEN), *_setup_karten(ts, e)])
    for t in J.sortiert(ts):
        _trade_detail(h, daten, t, "tag")
    _journal_kurz(daten, tag)


# ------------------------------------------------------------------------------------------ Trade-Details
def _trade_detail(h, daten, t, ort):
    e = daten["einstellungen"]
    d = J.abgeleitet(t, e["kapital"])
    pfeil = "🟢" if (d["netto"] or 0) > 0 else "🔴" if (d["netto"] or 0) < 0 else "⚪"
    wann = d.get('zeit') or '--:--'
    if ort != "tag":
        wann = f"{_datum_de(d.get('datum'))[4:10]} {wann}"
    titel = (f"{pfeil} {wann} · {d['instrument']} · {d['richtung'].capitalize()} · "
             f"{_eur(d['netto'])}" + (f" · {_de(d['r'], 2, True)} R" if d["r"] is not None else "")
             + (f" · {d['setup']}" if d.get("setup") else ""))
    with st.expander(titel):
        zeilen = [("Datum / Uhrzeit", f"{_datum_de(d['datum'])} {d.get('zeit') or ''}"),
                  ("Geschlossen", f"{_datum_de(d['schluss_datum'])} {d.get('schluss_zeit') or ''}"
                   if d.get("schluss_datum") else (d.get("schluss_zeit") or "–")),
                  ("Markt / Session", f"{d.get('markt') or '–'} / {d['session_eff'] or '–'}"),
                  ("Entry → Exit", f"{_de(d.get('entry'), 4)} → {_de(d.get('exit'), 4)}"),
                  ("Stop-Loss / Take-Profit", f"{_de(d.get('stop'), 4)} / {_de(d.get('ziel'), 4)}"),
                  ("Positionsgröße · Punktwert", f"{_de(d.get('menge'), 4)} · {_de(d.get('punktwert'), 4)}"),
                  ("Risiko", f"{_eur(d['risiko'], False)}" + (f" ({_de(d['risiko_pct'], 2)} %)" if d["risiko_pct"]
                                                              is not None else "")),
                  ("G/V brutto → netto", f"{_eur(d['brutto'])} → {_eur(d['netto'])}"
                   + (f" ({_de(d['pnl_pct'], 2, True)} %)" if d["pnl_pct"] is not None else "")),
                  ("Gebühren", _eur(-d["gebuehren"]) if d["gebuehren"] else "0,00 €"),
                  ("CRV geplant / R realisiert", f"{_de(d['crv'], 2)} / {_de(d['r'], 2, True)}"),
                  ("Setup", d.get("setup") or "–"), ("Trade-Grund", d.get("grund") or "–"),
                  ("Emotion Einstieg / während", f"{d.get('emotion_einstieg') or '–'} / "
                                                 f"{d.get('emotion_waehrend') or '–'}"),
                  ("Regelkonform", "✅ ja" if d.get("regeln_ok") else "❌ nein" if d.get("regeln_ok") is False
                   else "–"),
                  ("Verletzte Regeln", ", ".join(d.get("regeln_verletzt") or []) or "–"),
                  ("Notizen", d.get("notizen") or "–")]
        st.markdown("\n".join(f"- **{a}:** {_e(b)}" for a, b in zeilen))
        if d.get("bild_vor") or d.get("bild_nach"):
            if st.toggle("🖼️ Screenshots anzeigen", key=f"{P}bz_{ort}_{t['id']}"):
                sp = st.columns(2)
                for i, (art, name) in enumerate((("vor", "Vor dem Trade"), ("nach", "Nach dem Trade"))):
                    if d.get("bild_" + art):
                        bild = _bild_laden(h, t["id"], art)
                        if bild:
                            sp[i].image(bild, caption=name)
                        else:
                            sp[i].caption(f"{name}: konnte nicht geladen werden.")
        c = st.columns(2)
        c[0].button("✏️ Bearbeiten / ergänzen", key=f"{P}bearb_{ort}_{t['id']}", on_click=_bearbeiten,
                    args=(t,), width="stretch")
        with c[1].popover("🗑️ Löschen", width="stretch"):
            st.caption("Der Trade wird endgültig gelöscht.")
            st.button("Ja, endgültig löschen", key=f"{P}del_{ort}_{t['id']}", type="primary",
                      on_click=_loeschen, args=(h, [t["id"]], [t]))


def _loeschen(h, ids, trades=()):
    ok = _schreiben(h, lambda d: J.loeschen(d, ids), f"{len(ids)} geloescht")
    if ok and h.get("speichern") and h.get("bildpfad"):
        for t in trades:
            for art in ("vor", "nach"):
                if t.get("bild_" + art):
                    h["aktualisiere"](h["bildpfad"](t["id"], art), lambda _d: {}, {},
                                      "trading-journal: bild geloescht [skip ci]")
    _melden("ok" if ok else "fehler", f"{len(ids)} Trade(s) gelöscht." if ok else
            "Löschen hat nicht geklappt – bitte erneut versuchen.")


# ------------------------------------------------------------------------------------------ Formular
FORM = ("datum", "zeit", "schluss_datum", "schluss_zeit", "instrument", "markt", "richtung", "entry", "stop", "ziel",
        "exit", "menge", "punktwert", "risiko_eur", "pnl_eur", "gebuehren", "session", "setup", "grund",
        "emotion_einstieg", "emotion_waehrend", "notizen")


def _form_leeren():
    s = st.session_state
    for f in FORM:
        s.pop(P + "f_" + f, None)
    for k in list(s.keys()):
        if k.startswith(P + "f_regel_") or k in (P + "f_id", P + "f_regeln_ok", P + "f_bild_vor", P + "f_bild_nach"):
            s.pop(k, None)
    s[P + "f_version"] = s.get(P + "f_version", 0) + 1          # Upload-Felder leeren


def _neuer_trade_am(tag):
    _form_leeren()
    st.session_state[P + "f_datum"] = datetime.date.fromisoformat(tag)
    _gehe("Trade hinzufügen")


def _bearbeiten(t):
    s = st.session_state
    _form_leeren()
    s[P + "f_id"] = t["id"]
    for f in FORM:
        v = t.get(f)
        if f in ("datum", "schluss_datum"):
            v = datetime.date.fromisoformat(v) if v else None
        elif f in ("zeit", "schluss_zeit"):
            v = datetime.time.fromisoformat(v) if v else None
        elif f == "richtung":
            v = (v or "long").capitalize()
        elif f in ("markt", "session", "setup", "emotion_einstieg", "emotion_waehrend"):
            v = v or None
        s[P + "f_" + f] = v
    s[P + "f_regeln_ok"] = {True: "Ja", False: "Nein"}.get(t.get("regeln_ok"), "Offen")
    for r in t.get("regeln_verletzt") or []:
        s[P + "f_regel_" + r] = False
    s[P + "seite"] = "Trade hinzufügen"


def _roh_aus_form(e):
    s = st.session_state
    roh = {f: s.get(P + "f_" + f) for f in FORM}
    for f in ("datum", "schluss_datum"):
        roh[f] = roh[f].isoformat() if roh[f] else ""
    for f in ("zeit", "schluss_zeit"):
        roh[f] = roh[f].strftime("%H:%M") if roh[f] else ""
    roh["session"] = roh["session"] or ""
    if e["regeln"]:
        verletzt = [r for r in e["regeln"] if not s.get(P + "f_regel_" + r, True)]
        roh["regeln_verletzt"] = verletzt
        roh["regeln_ok"] = not verletzt
    else:
        roh["regeln_ok"] = {"Ja": True, "Nein": False}.get(s.get(P + "f_regeln_ok"))
        roh["regeln_verletzt"] = []
    if s.get(P + "f_id"):
        roh["id"] = s[P + "f_id"]
    return roh


def _form_speichern(h, e):
    s = st.session_state
    roh = _roh_aus_form(e)
    vorhanden = next((t for t in s[P + "daten"]["trades"] if t["id"] == roh.get("id")), None)
    v = s.get(P + "f_version", 0)
    bilder = {art: s.get(f"{P}f_bild_{art}_{v}") for art in ("vor", "nach")}
    for art in ("vor", "nach"):
        roh["bild_" + art] = bool(bilder[art]) or bool((vorhanden or {}).get("bild_" + art))
    _, t, fehler, hinweise = J.speichern_trade(s[P + "daten"], roh)
    if fehler:
        _melden("fehler", " ".join(fehler))
        return
    tid = t["id"]
    roh["id"] = tid
    ergebnis = {}

    def aendern(d):
        neu, _t, f, _h = J.speichern_trade(d, roh)
        ergebnis["fehler"] = f
        return None if f else neu
    if not _schreiben(h, aendern, "trade " + ("geaendert" if vorhanden else "neu")) or ergebnis.get("fehler"):
        _melden("fehler", " ".join(ergebnis.get("fehler") or []) or "Speichern hat nicht geklappt – bitte erneut "
                "versuchen.")
        return
    bild_fehler = [art for art, datei in bilder.items() if datei and not _bild_speichern(h, tid, art, datei)]
    d = J.abgeleitet(t, e["kapital"])
    text = (f"Trade {'aktualisiert' if vorhanden else 'gespeichert'}: {t['instrument']} {t['richtung']} · "
            f"netto {_eur(d['netto'])}" + (f" · {_de(d['r'], 2, True)} R" if d["r"] is not None else "")
            + (f" · CRV {_de(d['crv'], 2)}" if d["crv"] is not None else "") + "."
            + (" " + " ".join(hinweise) if hinweise else "")
            + (" ⚠️ Screenshot konnte nicht gespeichert werden." if bild_fehler else ""))
    _melden("ok", text)
    _form_leeren()


def _formular(h, daten):
    s = st.session_state
    e = daten["einstellungen"]
    bearbeiten = s.get(P + "f_id")
    st.markdown(f"#### {'✏️ Trade bearbeiten' if bearbeiten else '➕ Neuer Trade'}")
    if bearbeiten:
        st.button("Abbrechen – neuen Trade eintragen", key=P + "f_abbrechen", on_click=_form_leeren)
    with st.container(border=True):
        st.markdown("**Eröffnung & Instrument**")
        c = st.columns(3)
        s.setdefault(P + "f_datum", _heute())
        c[0].date_input("Datum", key=P + "f_datum", format="DD.MM.YYYY")
        c[1].time_input("Uhrzeit (Berlin)", key=P + "f_zeit", value=None, step=60)
        c[2].text_input("Instrument", key=P + "f_instrument", placeholder="z. B. NQ, DAX, EURUSD, NVDA")
        c = st.columns(3)
        c[0].selectbox("Markt", J.MAERKTE, key=P + "f_markt", index=None, placeholder="wählen")
        s.setdefault(P + "f_richtung", "Long")
        c[1].segmented_control("Richtung", ["Long", "Short"], key=P + "f_richtung", width="stretch")
        c[2].selectbox("Session", J.SESSIONS, key=P + "f_session", index=None,
                       placeholder=f"automatisch: {J.session_aus_zeit(s[P + 'f_zeit'].strftime('%H:%M')) or '–'}"
                       if s.get(P + "f_zeit") else "automatisch nach Uhrzeit")
        st.markdown("**Preise & Größe**")
        c = st.columns(4)
        for i, (f, name) in enumerate((("entry", "Entry"), ("stop", "Stop-Loss"), ("ziel", "Take-Profit"),
                                       ("exit", "Exit"))):
            c[i].number_input(name, key=P + "f_" + f, value=None, min_value=0.0, step=None, format="%.5g")
        c = st.columns(4)
        c[0].number_input("Positionsgröße", key=P + "f_menge", value=None, min_value=0.0, format="%.6g",
                          help="Stück, Kontrakte oder Lots.")
        c[1].number_input("Punktwert (€)", key=P + "f_punktwert", value=None, min_value=0.0, format="%.6g",
                          help="€ je Punkt und Einheit (Aktien: 1, z. B. NQ-Mini 20 $ → in € umrechnen). Leer = 1.")
        c[2].number_input("Risiko € (optional)", key=P + "f_risiko_eur", value=None, min_value=0.0, format="%.2f",
                          help="Leer = |Entry − Stop| × Größe × Punktwert.")
        s.setdefault(P + "f_gebuehren", e["gebuehr_standard"] or None)
        c[3].number_input("Gebühren €", key=P + "f_gebuehren", value=None, min_value=0.0, format="%.2f")
        c = st.columns(3)
        c[0].number_input("G/V brutto € (optional)", key=P + "f_pnl_eur", value=None, format="%.2f",
                          help="Leer = aus Entry, Exit, Größe und Punktwert berechnet. Für Forex/CFDs am besten "
                               "den Betrag aus der Plattform eintragen.")
        c[1].date_input("Schluss-Datum (optional)", key=P + "f_schluss_datum", value=None, format="DD.MM.YYYY")
        c[2].time_input("Schluss-Uhrzeit (optional)", key=P + "f_schluss_zeit", value=None, step=60)
        roh = _roh_aus_form(e)
        vorschau = J.abgeleitet(J.normalisieren(roh), e["kapital"])
        _raster([_karte("Netto-G/V", _eur(vorschau["netto"]),
                        f"{_de(vorschau['pnl_pct'], 2, True, ' %')} vom Kapital" if vorschau["pnl_pct"] is not None
                        else "brutto − Gebühren", _farbe(vorschau["netto"])),
                 _karte("Risiko", _eur(vorschau["risiko"], False),
                        f"{_de(vorschau['risiko_pct'], 2)} % vom Kapital" if vorschau["risiko_pct"] is not None
                        else "Entry − Stop"),
                 _karte("CRV (geplant)", _de(vorschau["crv"], 2), "TP-Abstand / Stop-Abstand"),
                 _karte("R-Multiple", _de(vorschau["r"], 2, True), "Netto / Risiko", _farbe(vorschau["r"]))])
        st.markdown("**Setup, Psychologie & Regeln**")
        c = st.columns(2)
        setups = sorted(set(e["setups"]) | {t["setup"] for t in daten["trades"] if t.get("setup")}
                        | ({s[P + "f_setup"]} if s.get(P + "f_setup") else set()))
        emotionen = list(dict.fromkeys(e["emotionen"] + [s[P + k] for k in ("f_emotion_einstieg", "f_emotion_waehrend")
                                                          if s.get(P + k)]))
        c[0].selectbox("Strategie / Setup", setups, key=P + "f_setup", index=None, accept_new_options=True,
                       placeholder="wählen oder neu eintippen")
        c[1].text_input("Trade-Grund", key=P + "f_grund", placeholder="Warum bin ich eingestiegen?")
        c = st.columns(2)
        c[0].selectbox("Emotion beim Einstieg", emotionen, key=P + "f_emotion_einstieg", index=None,
                       accept_new_options=True, placeholder="wählen")
        c[1].selectbox("Emotion während des Trades", emotionen, key=P + "f_emotion_waehrend", index=None,
                       accept_new_options=True, placeholder="wählen")
        if e["regeln"]:
            st.caption("Regelkonformität – Haken entfernen, wenn eine Regel verletzt wurde:")
            sp = st.columns(2)
            for i, r in enumerate(e["regeln"]):
                s.setdefault(P + "f_regel_" + r, True)
                sp[i % 2].checkbox(r, key=P + "f_regel_" + r)
        else:
            s.setdefault(P + "f_regeln_ok", "Offen")
            st.segmented_control("Regelkonform?", ["Ja", "Nein", "Offen"], key=P + "f_regeln_ok")
        st.text_area("Persönliche Notizen", key=P + "f_notizen", height=90)
        v = s.get(P + "f_version", 0)
        c = st.columns(2)
        vorhanden = next((t for t in daten["trades"] if t["id"] == bearbeiten), {}) if bearbeiten else {}
        for i, (art, name) in enumerate((("vor", "Screenshot vor dem Trade"), ("nach", "Screenshot nach dem Trade"))):
            c[i].file_uploader(name + (" (vorhanden – neu hochladen ersetzt)" if vorhanden.get("bild_" + art)
                                       else ""), type=["png", "jpg", "jpeg", "webp"], key=f"{P}f_bild_{art}_{v}")
        if not h.get("speichern"):
            st.caption("Screenshots werden nur mit dauerhaftem Speicher abgelegt.")
        st.button("💾 Trade speichern", key=P + "f_speichern_btn", type="primary", width="stretch",
                  on_click=_form_speichern, args=(h, e))


# ------------------------------------------------------------------------------------------ Tabelle / Import
SPALTEN = ("datum", "zeit", "instrument", "markt", "richtung", "entry", "stop", "ziel", "exit", "menge", "punktwert",
           "risiko_eur", "pnl_eur", "gebuehren", "session", "setup", "regeln_ok", "notizen")


def _tabelle_df(trades, e):
    zeilen = []
    for t in J.sortiert(trades):
        d = J.abgeleitet(t, e["kapital"])
        z = {f: t.get(f) for f in SPALTEN}
        z["datum"] = datetime.date.fromisoformat(t["datum"]) if t.get("datum") else None
        z["richtung"] = (t.get("richtung") or "").capitalize() or None
        z["markt"] = t.get("markt") or None
        z["session"] = t.get("session") or None
        z.update({"netto": d["netto"], "r": d["r"], "crv": d["crv"], "_id": t["id"]})
        zeilen.append(z)
    spalten = list(SPALTEN) + ["netto", "r", "crv", "_id"]
    return pd.DataFrame(zeilen, columns=spalten)


def _tabelle(h, daten, trades):
    s = st.session_state
    e = daten["einstellungen"]
    st.caption("Direkt in der Tabelle eintragen und ändern: neue Zeile unten mit „+“, Zeile löschen über das "
               "Kästchen links und 🗑️. Netto, R und CRV rechnet die App. Danach „Änderungen speichern“.")
    df = _tabelle_df(trades, e)
    cfg = {"datum": st.column_config.DateColumn("Datum", format="DD.MM.YYYY", required=True),
           "zeit": st.column_config.TextColumn("Zeit", help="HH:MM (Berlin)", max_chars=5),
           "instrument": st.column_config.TextColumn("Instrument", required=True),
           "markt": st.column_config.SelectboxColumn("Markt", options=list(J.MAERKTE)),
           "richtung": st.column_config.SelectboxColumn("Richtung", options=["Long", "Short"], required=True),
           "entry": st.column_config.NumberColumn("Entry", format="%.5g"),
           "stop": st.column_config.NumberColumn("Stop", format="%.5g"),
           "ziel": st.column_config.NumberColumn("TP", format="%.5g"),
           "exit": st.column_config.NumberColumn("Exit", format="%.5g"),
           "menge": st.column_config.NumberColumn("Größe", min_value=0),
           "punktwert": st.column_config.NumberColumn("Punktwert", min_value=0),
           "risiko_eur": st.column_config.NumberColumn("Risiko €", min_value=0, format="%.2f"),
           "pnl_eur": st.column_config.NumberColumn("G/V brutto €", format="%.2f"),
           "gebuehren": st.column_config.NumberColumn("Gebühren €", min_value=0, format="%.2f"),
           "session": st.column_config.SelectboxColumn("Session", options=list(J.SESSIONS)),
           "setup": st.column_config.TextColumn("Setup"),
           "regeln_ok": st.column_config.CheckboxColumn("Regeln ok"),
           "notizen": st.column_config.TextColumn("Notizen"),
           "netto": st.column_config.NumberColumn("Netto €", format="%.2f", disabled=True),
           "r": st.column_config.NumberColumn("R", format="%.2f", disabled=True),
           "crv": st.column_config.NumberColumn("CRV", format="%.2f", disabled=True)}
    s.setdefault(P + "tab_v", 0)
    neu = st.data_editor(df, column_config=cfg, column_order=[c for c in df.columns if c != "_id"],
                         num_rows="dynamic", hide_index=True, width="stretch", key=f"{P}tab_{s[P + 'tab_v']}",
                         height=min(640, 38 + 35 * (len(df) + 2)))
    geaendert, neue, geloescht, fehler = _tabelle_diff(df, neu, daten)
    if geaendert or neue or geloescht:
        st.info(f"Nicht gespeichert: {len(neue)} neu · {len(geaendert)} geändert · {len(geloescht)} gelöscht"
                + (f" · {len(fehler)} Zeile(n) mit Fehlern" if fehler else ""))
        for nr, text in fehler[:8]:
            st.caption(f"⚠️ Zeile {nr}: {text}")
        bestaetigt = True
        if geloescht:
            bestaetigt = st.checkbox(f"{len(geloescht)} Trade(s) wirklich löschen", key=P + "tab_del_ok")
        c = st.columns(2)
        c[0].button("💾 Änderungen speichern", key=P + "tab_speichern_btn", type="primary", width="stretch",
                    disabled=not bestaetigt or not (geaendert or neue or geloescht),
                    on_click=_tabelle_speichern, args=(h, geaendert + neue, geloescht))
        c[1].button("↩️ Verwerfen", key=P + "tab_verwerfen_btn", width="stretch", on_click=_tabelle_neu)


def _wert(x):
    if x is None:
        return None
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return x


def _tabelle_diff(alt, neu, daten):
    """-> (geaenderte Roh-Trades, neue Roh-Trades, geloeschte ids, Fehler [(Zeile, Text)])"""
    nach_id = {t["id"]: t for t in daten["trades"]}
    alt_ids = set(alt["_id"])
    geaendert, neue, fehler, gesehen = [], [], [], set()
    for nr, (_i, z) in enumerate(neu.iterrows(), start=1):
        tid = _wert(z.get("_id"))
        roh = {f: _wert(z.get(f)) for f in SPALTEN}
        if isinstance(roh["datum"], (datetime.date, pd.Timestamp)):
            roh["datum"] = pd.Timestamp(roh["datum"]).date().isoformat()
        if tid and tid in nach_id:
            gesehen.add(tid)
            vorher = {f: _wert(r) for f, r in alt[alt["_id"] == tid].iloc[0].items() if f in SPALTEN}
            if isinstance(vorher.get("datum"), (datetime.date, pd.Timestamp)):
                vorher["datum"] = pd.Timestamp(vorher["datum"]).date().isoformat()
            if all(_gleich(roh[f], vorher.get(f)) for f in SPALTEN):
                continue
            roh = {**nach_id[tid], **roh, "id": tid}
            ziel = geaendert
        else:
            if not any(v not in (None, "") for v in roh.values()):
                continue
            ziel = neue
        t = J.normalisieren(roh)
        f, _ = J.pruefen(t)
        if f:
            fehler.append((nr, " ".join(f)))
            continue
        ziel.append(roh)
    geloescht = sorted(alt_ids - gesehen)
    return geaendert, neue, geloescht, fehler


def _gleich(a, b):
    if a is None or b is None:
        return a is None and b is None
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a) == str(b)


def _tabelle_neu():
    st.session_state[P + "tab_v"] = st.session_state.get(P + "tab_v", 0) + 1
    st.session_state.pop(P + "tab_del_ok", None)


def _tabelle_speichern(h, rohe, geloescht):
    info = {"fehler": []}

    def aendern(d):
        d = J.loeschen(d, geloescht)
        for roh in rohe:
            d2, _t, f, _h = J.speichern_trade(d, roh)
            if f:
                info["fehler"].append(f"{roh.get('instrument') or '?'}: {' '.join(f)}")
            else:
                d = d2
        return d
    ok = _schreiben(h, aendern, f"tabelle {len(rohe)} gespeichert, {len(geloescht)} geloescht")
    gespeichert = len(rohe) - len(info["fehler"])
    _melden("ok" if ok else "fehler",
            (f"Gespeichert: {gespeichert} Trade(s), gelöscht: {len(geloescht)}."
             + (" Nicht gespeichert: " + "; ".join(info["fehler"]) if info["fehler"] else ""))
            if ok else "Speichern hat nicht geklappt – bitte erneut versuchen.")
    _tabelle_neu()


def _vorlage():
    beispiel_leer = {k: "" for k in J.VORLAGE_KOEPFE}
    df = pd.DataFrame([beispiel_leer], columns=J.VORLAGE_KOEPFE).iloc[0:0]
    csv_daten = df.to_csv(index=False, sep=";").encode("utf-8-sig")
    puffer = io.BytesIO()
    df.to_excel(puffer, index=False, sheet_name="Trades")
    return csv_daten, puffer.getvalue()


def _import(h, daten):
    s = st.session_state
    with st.expander("📥 Import aus CSV oder Excel"):
        st.caption("Spalten werden über die Überschriften erkannt (z. B. Datum, Uhrzeit, Instrument, Richtung, Entry, "
                   "Stop-Loss, Take-Profit, Exit, Positionsgröße, Gebühren, G/V, Setup, Notizen – deutsch oder "
                   "englisch). Zahlen auch im deutschen Format (1.234,56). Doppelte Trades werden übersprungen.")
        csv_v, xlsx_v = _vorlage()
        c = st.columns(2)
        c[0].download_button("⬇️ Vorlage (CSV)", csv_v, "trading_journal_vorlage.csv", "text/csv", width="stretch")
        c[1].download_button("⬇️ Vorlage (Excel)", xlsx_v, "trading_journal_vorlage.xlsx", width="stretch",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        s.setdefault(P + "imp_v", 0)
        datei = st.file_uploader("Datei wählen", type=["csv", "txt", "xlsx", "xls"], key=f"{P}imp_{s[P + 'imp_v']}")
        if not datei:
            return
        try:
            koepfe, zeilen = J.tabelle_lesen(datei.getvalue(), datei.name)
            r = J.importieren(daten, koepfe, zeilen)
        except ValueError as ex:
            st.error(str(ex))
            return
        _raster([_karte("Neu", str(len(r["neu"])), "werden übernommen", GRUEN),
                 _karte("Doppelt", str(r["doppelt"]), "schon gespeichert / mehrfach in der Datei"),
                 _karte("Fehlerhaft", str(len(r["fehler"])), "werden übersprungen", ROT if r["fehler"] else GRAU)])
        for x in r["hinweise"]:
            st.caption("ℹ️ " + x)
        if r["fehler"]:
            st.dataframe(pd.DataFrame(r["fehler"][:200], columns=["Zeile", "Problem"]), hide_index=True,
                         width="stretch")
        if r["neu"]:
            st.dataframe(pd.DataFrame(J.export_zeilen(r["neu"], daten["einstellungen"]["kapital"])).head(50),
                         hide_index=True, width="stretch")
            st.button(f"✅ {len(r['neu'])} Trade(s) übernehmen", key=P + "imp_btn", type="primary",
                      on_click=_import_uebernehmen, args=(h, r["neu"]))


def _import_uebernehmen(h, neue):
    zaehler = {}

    def aendern(d):
        frisch = J.ohne_doppelte(d, neue)
        zaehler["n"] = len(frisch)
        return J.uebernehmen(d, frisch) if frisch else None
    ok = _schreiben(h, aendern, f"import {len(neue)}")
    n = zaehler.get("n", 0)
    _melden("ok" if ok or n == 0 else "fehler", f"{n} Trade(s) importiert." if ok else
            "Keine neuen Trades – alle schon vorhanden." if n == 0 else "Import hat nicht geklappt.")
    st.session_state[P + "imp_v"] = st.session_state.get(P + "imp_v", 0) + 1


def _export(daten, trades):
    if not trades:
        return
    df = pd.DataFrame(J.export_zeilen(trades, daten["einstellungen"]["kapital"]))
    puffer = io.BytesIO()
    df.to_excel(puffer, index=False, sheet_name="Trades")
    stempel = _heute().strftime("%Y%m%d")
    c = st.columns(2)
    c[0].download_button("⬇️ Export CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                         f"trading_journal_{stempel}.csv", "text/csv", width="stretch", key=P + "exp_csv")
    c[1].download_button("⬇️ Export Excel", puffer.getvalue(), f"trading_journal_{stempel}.xlsx", width="stretch",
                         mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=P + "exp_xlsx")


def _uebersicht(h, daten):
    trades = _filter(daten)
    _import(h, daten)
    if not daten["trades"]:
        st.caption("Noch keine Trades – trage sie direkt in der Tabelle ein oder importiere deine Datei.")
    t1, t2 = st.tabs(["📝 Tabelle (direkt eintragen)", "🔍 Trades im Detail"])
    with t1:
        _tabelle(h, daten, trades)
        _export(daten, trades)
    with t2:
        if not trades:
            st.caption("Keine Trades im gewählten Filter.")
        for t in list(reversed(J.sortiert(trades)))[:100]:
            _trade_detail(h, daten, t, "liste")
        if len(trades) > 100:
            st.caption(f"Die neuesten 100 von {len(trades)} Trades – Filter nutzen, um ältere zu sehen.")


# ------------------------------------------------------------------------------------------ Einstellungen
def _einstellungen(h, daten):
    s = st.session_state
    e = daten["einstellungen"]
    with st.container(border=True):
        c = st.columns(2)
        kap = c[0].number_input("Kontostand / Kapital (€)", key=P + "e_kapital", value=e["kapital"], min_value=0.0,
                                step=500.0, format="%.2f",
                                help="Grundlage für Rendite %, Risiko % und Drawdown %. 0 = keine Prozentwerte.")
        geb = c[1].number_input("Standard-Gebühr je Trade (€)", key=P + "e_gebuehr", value=e["gebuehr_standard"],
                                min_value=0.0, step=0.5, format="%.2f", help="Wird im Formular vorgeschlagen.")
        c = st.columns(2)
        limit = c[0].number_input("Tageslimit – maximaler Tagesverlust (€)", key=P + "e_limit", value=e["tageslimit"],
                                  min_value=0.0, step=50.0, format="%.2f", help="Für den Trading-Score. 0 = keins.")
        tag = c[1].radio("Trade zählt zum Tag der …", ["Eröffnung", "Schließung"], key=P + "e_tag",
                         index=0 if e["tag_nach"] == "eroeffnung" else 1, horizontal=True,
                         help="Zeitzone Europe/Berlin. Bei Daytrades ist beides derselbe Tag.")
        c = st.columns(2)
        c[0].number_input("Max. Risiko je Trade (% vom Kapital)", key=P + "e_maxrisiko", value=e["max_risiko_pct"],
                          min_value=0.0, max_value=100.0, step=0.25, format="%.2f",
                          help="Für den Trading-Score (Risikomanagement). Braucht das Kapital. 0 = nicht prüfen.")
        c[1].number_input("Max. Trades je Tag", key=P + "e_maxtrades", value=int(e["max_trades_tag"]), min_value=0,
                          step=1, help="Overtrading-Grenze für den Trading-Score (Disziplin). 0 = keine.")
        st.text_area("Trading-Regeln (eine je Zeile) – im Formular als Checkliste", key=P + "e_regeln",
                     value="\n".join(e["regeln"]), height=130)
        c = st.columns(3)
        c[0].text_area("Setups / Strategien (eine je Zeile)", key=P + "e_setups", value="\n".join(e["setups"]),
                       height=150)
        c[1].text_area("Emotionen zur Auswahl (eine je Zeile)", key=P + "e_emotionen",
                       value="\n".join(e["emotionen"]), height=150)
        c[2].text_area("Davon negativ (Score: Disziplin)", key=P + "e_negemo",
                       value="\n".join(e["negative_emotionen"]), height=150)
        with st.expander("🏅 Gewichtung des Trading-Scores"):
            st.caption("Wie stark jeder Faktor in den Score eingeht (0 = gar nicht). Die Gewichte werden auf 100 % "
                       "umgerechnet; Faktoren ohne Daten zählen nicht.")
            c = st.columns(4)
            for i, (k, name, _g) in enumerate(J.SCORE_FAKTOREN):
                c[i % 4].number_input(name, key=P + "e_gw_" + k, value=float(e["score_gewichte"][k]), min_value=0.0,
                                      max_value=100.0, step=5.0, format="%.0f")
        st.button("💾 Einstellungen speichern", key=P + "e_btn", type="primary", width="stretch",
                  on_click=_einstellungen_speichern, args=(h,))
    st.caption(f"Zeitzone: {J.ZEITZONE}. Gespeichert: {len(daten['trades'])} Trades"
               + ("" if h.get("speichern") else " – ⚠️ ohne dauerhaften Speicher (nur diese Sitzung)."))


def _einstellungen_speichern(h):
    s = st.session_state
    neu = {"kapital": s.get(P + "e_kapital") or 0.0, "gebuehr_standard": s.get(P + "e_gebuehr") or 0.0,
           "tageslimit": s.get(P + "e_limit") or 0.0,
           "tag_nach": "schliessung" if s.get(P + "e_tag") == "Schließung" else "eroeffnung",
           "regeln": (s.get(P + "e_regeln") or "").splitlines(), "setups": (s.get(P + "e_setups") or "").splitlines(),
           "emotionen": (s.get(P + "e_emotionen") or "").splitlines(),
           "negative_emotionen": (s.get(P + "e_negemo") or "").splitlines(),
           "max_risiko_pct": s.get(P + "e_maxrisiko") or 0.0, "max_trades_tag": s.get(P + "e_maxtrades") or 0}
    alt = st.session_state.get(P + "daten", {}).get("einstellungen", {}).get("score_gewichte", {})
    neu["score_gewichte"] = {k: s.get(P + "e_gw_" + k, alt.get(k, g)) for k, _n, g in J.SCORE_FAKTOREN}

    def aendern(d):
        d = dict(d)
        d["einstellungen"] = J.einstellungen({"einstellungen": {**d["einstellungen"], **neu}})
        return d
    ok = _schreiben(h, aendern, "einstellungen")
    for k in ("e_kapital", "e_gebuehr", "e_limit", "e_tag", "e_regeln", "e_setups", "e_emotionen", "e_negemo",
              "e_maxrisiko", "e_maxtrades", *("e_gw_" + x for x, _n, _g in J.SCORE_FAKTOREN)):
        st.session_state.pop(P + k, None)
    _melden("ok" if ok else "fehler", "Einstellungen gespeichert." if ok else "Speichern hat nicht geklappt.")


# ------------------------------------------------------------------------------------------ Seite
def _neu_laden():
    st.session_state.pop(P + "daten", None)


def seite(h):
    s = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    daten = _daten(h)
    s.setdefault(P + "seite", "Dashboard")
    with st.container(key=P + "nav"):
        st.markdown("**📒 Trading-Journal**")
        st.pills("Bereich", SEITEN, key=P + "seite", format_func=lambda x: f"{SYMBOL[x]} {x}",
                 label_visibility="collapsed")
    seite_ = s.get(P + "seite") or "Dashboard"
    msg = s.pop(P + "msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1])
    if not h.get("speichern"):
        st.warning("Dauerhafter Speicher ist nicht verbunden – Trades bleiben nur in dieser Sitzung.")
    if seite_ == "Dashboard":
        _dashboard(h, daten)
    elif seite_ == "Trade hinzufügen":
        _formular(h, daten)
    elif seite_ == "Trading-Kalender":
        trades = _filter(daten, mit_zeit=False)
        _kalender(h, daten, trades)
    elif seite_ == "Analysen":
        _analysen(daten)
    elif seite_ == "Trading-Score":
        _score_seite(daten)
    elif seite_ == "Strategien & Setups":
        _setups_seite(h, daten)
    elif seite_ == "Journal":
        _journal_seite(h, daten)
    elif seite_ == "Reports":
        _reports_seite(daten)
    elif seite_ == "Trade-Übersicht":
        _uebersicht(h, daten)
    else:
        _einstellungen(h, daten)
    c = st.columns([4, 1])
    c[0].caption("Alle Werte aus deinen gespeicherten Trades · Netto = nach Gebühren · Handelstag nach "
                 f"{'Eröffnung' if daten['einstellungen']['tag_nach'] == 'eroeffnung' else 'Schließung'} "
                 "(Europe/Berlin) · keine Anlageberatung, keine Orders.")
    c[1].button("🔄 Neu laden", key=P + "neu_laden", on_click=_neu_laden, width="stretch")
