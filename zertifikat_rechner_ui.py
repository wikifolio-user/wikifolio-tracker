"""Streamlit-Seite "🧾 Open-End-Zertifikate": Zertifikatspreis nach Kursveraenderung des Basiswerts und veraendertem
Basispreis (Morgan Stanley, HSBC, Societe Generale, Vontobel, UBS, BNP, DZ Bank ...). Rechenkern: zertifikat_rechner.py.
Fuer alle. Keine Orders, keine Anlageberatung.

h (von app.py): get (requests.get, optional - Produktdaten per WKN/ISIN von onvista laden)."""
import html

import plotly.graph_objects as go
import streamlit as st

import zertifikat_rechner as Z
import ui_stil as UI

P = "zk_"
POS, NEG, GRAU = "#34D399", "#F87171", "#94A3B8"
WAEHRUNGEN = ("EUR", "USD", "CHF", "GBP", "JPY")

CSS = """<style>
.zk-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(165px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .zk-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.zk-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-left:4px solid
    var(--zk-f, #94A3B8); border-radius:12px; padding:8px 12px; min-width:0; }
.zk-karte .t { color:#A9ACB0; font-size:.76rem; } .zk-karte .w { font-size:1.12rem; font-weight:800; }
.zk-karte .d { color:#C9CDD2; font-size:.76rem; overflow-wrap:anywhere; }
.zk-pfeil { display:flex; align-items:center; gap:14px; flex-wrap:wrap; border-radius:16px; padding:12px 16px;
    margin:6px 0 10px; background:rgba(255,255,255,.04); border:2px solid var(--zk-f); }
.zk-pfeil .a, .zk-pfeil .n { font-size:1.5rem; font-weight:800; font-variant-numeric:tabular-nums; }
.zk-pfeil .p { font-size:1.3rem; color:#A9ACB0; } .zk-pfeil .x { font-size:1.05rem; font-weight:800; }
.zk-pfeil .s { color:#A9ACB0; font-size:.78rem; display:block; font-weight:400; }
.zk-tab { overflow-x:auto; } .zk-tab table { border-collapse:separate; border-spacing:3px; width:100%; font-size:.8rem; }
.zk-tab th { color:#A9ACB0; font-weight:600; padding:3px 6px; white-space:nowrap; text-align:center; }
.zk-tab td { text-align:center; padding:5px 6px; border-radius:6px; white-space:nowrap; font-weight:600; }
.zk-tab td.l { text-align:left; font-weight:700; }
</style>"""


def _e(x):
    return html.escape(str(x))


def _z(x, n=2, vz=False, e=""):
    if x is None:
        return "–"
    s = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + e


def _f(x):
    return GRAU if x is None else POS if x >= 0 else NEG


def _karte(t, w, d="", f=GRAU):
    return (f'<div class="zk-karte" style="--zk-f:{f}"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div>'
            f'<div class="d">{_e(d)}</div></div>')


def _spalten(n=2):
    return [st.container() for _ in range(n)] if UI.ist_smartphone() else st.columns(n)


def _zahl(sp, label, key, wert, schritt=0.01, fmt="%.2f", hilfe=None, mini=0.0):
    st.session_state.setdefault(P + key, wert)
    return sp.number_input(label, min_value=mini, step=schritt, format=fmt, key=P + key, help=hilfe)


# ------------------------------------------------------------------------------------------ Produktdaten
def _laden(get):
    """WKN/ISIN -> Felder (onvista ueber produktdaten.py). Fehlendes bleibt wie es ist."""
    import produktdaten as PD
    s = st.session_state
    try:
        d = PD.ko_produkt(s.get(P + "kennung"), get)
    except PD.ProduktFehler as e:
        s[P + "abruf"] = "fehler:" + str(e)
        return
    for f, k in (("basispreis", "basispreis"), ("bezug", "bezug"), ("geld", "geld"), ("brief", "brief")):
        if d.get(f):
            s[P + k] = float(d[f])
    if d.get("ko_schwelle") and d.get("basispreis") and abs(d["ko_schwelle"] - d["basispreis"]) > 1e-9:
        s[P + "typ"], s[P + "ko"] = "mini", float(d["ko_schwelle"])
    elif d.get("basispreis"):
        s[P + "typ"] = "turbo"
    if d.get("richtung"):
        s[P + "richtung"] = d["richtung"].capitalize()
    for name in Z.EMITTENTEN:
        if name.split()[0].lower() in (d.get("emittent") or "").lower():
            s[P + "emittent"] = name
    s[P + "quanto"] = bool(d.get("quanto"))
    s[P + "kennung"] = d.get("wkn") or s.get(P + "kennung")
    s[P + "abruf"] = (f"ok:{d.get('name') or ''} ({d.get('emittent') or '?'}) übernommen – Quelle {PD.QUELLE}. "
                      "Kurs des Basiswerts, Währung und Finanzierungskosten bitte selbst prüfen/eintragen."
                      + (" ⚠️ Laut Quelle bereits ausgeknockt." if d.get("ausgeknockt") else ""))


TEXT_FELDER = {"basispreis": "basispreis", "ko_schwelle": "ko", "bezug": "bezug", "geld": "geld", "brief": "brief",
               "aufschlag_pct": "auf", "referenz_pct": "ref", "kurs": "kurs"}
TEXT_NAMEN = {"basispreis": "Basispreis", "ko_schwelle": "KO-Schwelle", "bezug": "Bezugsverhältnis", "geld": "Geld",
              "brief": "Brief", "aufschlag_pct": "Zinsanpassungssatz", "referenz_pct": "Referenzzins",
              "kurs": "Kurs Basiswert", "richtung": "Long/Short", "typ": "Bauart", "waehrung": "Währung",
              "basiswert": "Basiswert", "emittent": "Emittent", "quanto": "Quanto"}


def _aus_text():
    """Eingefuegten Text der Produktseite auswerten und in die Felder uebernehmen (Callback)."""
    s = st.session_state
    d = Z.aus_text(s.get(P + "text"))
    if not d:
        s[P + "abruf"] = "fehler:Im eingefügten Text wurden keine Produktdaten erkannt."
        return
    for f, k in TEXT_FELDER.items():
        if d.get(f) is not None:
            s[P + k] = float(d[f])
    if d.get("richtung"):
        s[P + "richtung"] = d["richtung"].capitalize()
    for f in ("typ", "waehrung", "basiswert", "emittent", "quanto"):
        if d.get(f) is not None:
            s[P + f] = d[f]
    fehlt = [TEXT_NAMEN[f] for f in ("basispreis", "bezug", "brief", "kurs", "aufschlag_pct") if f not in d]
    s[P + "abruf"] = ("ok:Übernommen: " + ", ".join(TEXT_NAMEN[f] for f in d) + "."
                      + (" Bitte ergänzen: " + ", ".join(fehlt) + "." if fehlt else " Bitte kurz prüfen."))


def _produkt(h):
    s = st.session_state
    with st.expander("📄 Zertifikat", expanded=True):
        c = st.columns([1.2, 1])
        s.setdefault(P + "emittent", "Morgan Stanley")
        em = c[0].selectbox("Emittent", list(Z.EMITTENTEN), key=P + "emittent")
        c[1].text_input("WKN / ISIN (optional)", key=P + "kennung", max_chars=12, placeholder="z. B. MS0ABC")
        if h.get("get"):
            st.button("🔎 Produktdaten per WKN laden", key=P + "laden_btn", on_click=_laden, args=(h["get"],),
                      disabled=not (s.get(P + "kennung") or "").strip(),
                      help="Basispreis, Schwelle, Bezugsverhältnis, Geld/Brief von onvista.de – danach prüfen.")
        with st.popover("📋 Produktseite einfügen", width="stretch"):
            st.caption("Auf der Produktseite (z. B. Morgan Stanley, onvista, Broker-App) alles markieren, kopieren und "
                       "hier einfügen – Basispreis, Schwelle, Bezugsverhältnis, Geld/Brief, Zinsanpassungssatz usw. "
                       "werden automatisch erkannt.")
            st.text_area("Text der Produktseite", key=P + "text", height=180)
            st.button("✅ Werte übernehmen", key=P + "text_btn", on_click=_aus_text,
                      disabled=not (s.get(P + "text") or "").strip())
        m = s.get(P + "abruf") or ""
        if m.startswith("ok:"):
            st.success(m[3:])
        elif m.startswith("fehler:"):
            st.warning(m[7:] + " Tipp: „📋 Produktseite einfügen“ nutzen oder die Felder von Hand ausfüllen.")
        s.setdefault(P + "typ", "turbo")
        typ = st.radio("Bauart", list(Z.TYPEN), key=P + "typ", horizontal=True,
                       format_func=lambda t: f"{Z.EMITTENTEN[em][t]} – {Z.TYPEN[t]['name'].split('(')[1][:-1]}")
        s.setdefault(P + "richtung", "Long")
        richtung = st.segmented_control("Richtung", ["Long", "Short"], key=P + "richtung", width="stretch") or "Long"
        sp = st.columns(2)
        s.setdefault(P + "basiswert", "")
        sp[0].text_input("Basiswert", key=P + "basiswert", placeholder="z. B. DAX, Nvidia, Gold")
        s.setdefault(P + "waehrung", "EUR")
        waehrung = sp[1].selectbox("Währung des Basiswerts", WAEHRUNGEN, key=P + "waehrung")
        quanto, fx = False, None
        if waehrung != "EUR":
            sp = st.columns(2)
            fx = _zahl(sp[0], f"Wechselkurs: {waehrung} je 1 €", "fx", 1.08, 0.0001, "%.4f", mini=0.0001)
            quanto = sp[1].toggle("Quanto (währungsgesichert)", key=P + "quanto")
        sp = _spalten()
        kurs = _zahl(sp[0], "Kurs Basiswert heute", "kurs", 0.0, 1.0, hilfe="Aktueller Stand des Basiswerts.")
        basis = _zahl(sp[1], "Basispreis heute", "basispreis", 0.0, 1.0)
        bezug = _zahl(sp[0], "Bezugsverhältnis", "bezug", 0.01, 0.0001, "%.4f",
                      hilfe="z. B. 0,01 = 100 Zertifikate beziehen sich auf 1 Einheit des Basiswerts.")
        ko, rest = None, 0.0
        if typ == "mini":
            ko = _zahl(sp[1], "Knock-out-Schwelle (Stop-Loss) heute", "ko", 0.0, 1.0)
            rest = _zahl(sp[0], "Restwert bei Knock-out (€, geschätzt)", "rest", 0.0, 0.01)
        brief = _zahl(sp[1], "Briefkurs Zertifikat (€)", "brief", 0.0, 0.01, hilfe="Kaufkurs. Leer = innerer Wert.")
        geld = _zahl(sp[0], "Geldkurs Zertifikat (€)", "geld", 0.0, 0.01, hilfe="Verkaufskurs (für den Spread).")
        st.markdown("**Finanzierungskosten (Basispreis-Anpassung)**")
        sp = st.columns(2)
        ref = _zahl(sp[0], "Referenzzins % p. a.", "ref", 2.0, 0.05, mini=-5.0,
                    hilfe="Z. B. €STR für EUR-Basiswerte, SOFR für USD – laut Produktbedingungen.")
        auf = _zahl(sp[1], "Zinsanpassungssatz des Emittenten % p. a.", "auf", 3.0, 0.1,
                    hilfe="Aufschlag des Emittenten (Long: Zins + Satz, Short: Zins − Satz). Steht in den "
                          "Produktbedingungen bzw. auf der Produktseite – der Wert hier ist nur ein Beispiel.")
    p = {"richtung": richtung.lower(), "kurs": kurs, "basispreis": basis, "bezug": bezug, "ko_schwelle": ko,
         "ko_gleich_basis": typ == "turbo", "restwert": rest, "brief": brief or None, "geld": geld or None,
         "waehrung": waehrung, "quanto": quanto, "fx": fx, "referenz_pct": ref, "aufschlag_pct": auf,
         "emittent": em, "basiswert": s.get(P + "basiswert") or "Basiswert"}
    return p


# ------------------------------------------------------------------------------------------ Szenario
def _szenario(p):
    s = st.session_state
    st.markdown("### 🔮 Szenario")
    s.setdefault(P + "eingabe", "Prozent")
    art = st.segmented_control("Kursveränderung eingeben als", ["Prozent", "Neuer Kurs"], key=P + "eingabe",
                               width="stretch") or "Prozent"
    sp = st.columns(2)
    if art == "Prozent":
        pct = _zahl(sp[0], "Veränderung Basiswert (%)", "pct", 5.0, 0.5, "%.2f", mini=-99.0)
        ziel = p["kurs"] * (1 + pct / 100)
        sp[1].metric("Neuer Kurs Basiswert", _z(ziel))
    else:
        ziel = _zahl(sp[0], "Neuer Kurs Basiswert", "ziel", p["kurs"] or 0.0, 1.0)
        sp[1].metric("Veränderung", _z((ziel / p["kurs"] - 1) * 100 if p["kurs"] else None, 2, True, " %"))
    s.setdefault(P + "basisart", "Aus Haltedauer")
    bart = st.segmented_control("Neuer Basispreis", ["Aus Haltedauer", "Eigener Wert"], key=P + "basisart",
                                width="stretch") or "Aus Haltedauer"
    sp = st.columns(2)
    tage, neue_basis = 0, None
    if bart == "Aus Haltedauer":
        tage = int(_zahl(sp[0], "Haltedauer (Kalendertage)", "tage", 30.0, 1.0, "%.0f"))
        b, _ = Z.basispreis_nach(p, tage) if p["basispreis"] else (None, None)
        sp[1].metric("Basispreis dann", _z(b), _z(b - p["basispreis"], 2, True) if b else None, delta_color="off")
    else:
        neue_basis = _zahl(sp[0], "Neuer Basispreis", "neue_basis", p["basispreis"] or 0.0, 1.0)
        sp[1].metric("Änderung Basispreis", _z(neue_basis - p["basispreis"], 2, True))
    fx_ziel = None
    if p["waehrung"] != "EUR" and not p["quanto"]:
        fx_ziel = _zahl(st, f"Wechselkurs dann ({p['waehrung']} je 1 €)", "fx_ziel", p["fx"] or 1.08, 0.0001, "%.4f",
                        mini=0.0001)
    sp = st.columns(2)
    stueck = int(_zahl(sp[0], "Stückzahl (0 = aus Einsatz)", "stueck", 0.0, 10.0, "%.0f"))
    einsatz = _zahl(sp[1], "Einsatz (€)", "einsatz", 1000.0, 100.0, "%.0f")
    return ziel, tage, neue_basis, fx_ziel, stueck, einsatz


def _ergebnis(p, r):
    h, n = r["heute"], r["neu"]
    f = NEG if n["ausgeknockt"] else _f(r["diff"])
    st.markdown(
        f'<div class="zk-pfeil" style="--zk-f:{f}"><div><span class="s">Zertifikat heute (Kauf)</span>'
        f'<span class="a">{_z(r["kauf"], 3)} €</span></div><div class="p">→</div>'
        f'<div><span class="s">{"AUSGEKNOCKT – " if n["ausgeknockt"] else ""}Zertifikat dann (Verkauf)</span>'
        f'<span class="n">{_z(n["geld"], 3)} €</span></div>'
        f'<div class="x" style="color:{f}">{_z(r["diff"], 3, True, " €")}<span class="s">'
        f'{_z(r["diff_pct"], 1, True, " %")} · Basiswert {_z(r["basiswert_pct"], 2, True, " %")}</span></div></div>',
        unsafe_allow_html=True)
    karten = [
        _karte("Basispreis", f'{_z(p["basispreis"])} → {_z(n["basis"])}', f'Änderung {_z(r["basis_aenderung"], 2, True)}'),
        _karte("Knock-out-Schwelle", f'{_z(h["ko"])} → {_z(n["ko"])}',
               f'Abstand heute {_z(h["ko_abstand_pct"], 1, False, " %")} · dann '
               f'{_z(n["ko_abstand_pct"], 1, False, " %")}', NEG if n["ausgeknockt"] else GRAU),
        _karte("Hebel", f'{_z(h["hebel"], 1)} → {_z(n["hebel"], 1)}', "Kurs × Bezug / Zertifikatspreis"),
        _karte("Haltekosten", f'{_z(r["kosten_tag"], 4)} € / Tag', f'≈ {_z(r["kosten_tag"] * 30, 2)} € je Monat und '
               "Zertifikat" if r["kosten_tag"] >= 0 else "Ertrag (Short: Zins über Satz)"),
    ]
    if r["stueck"]:
        karten.append(_karte(f'{r["stueck"]:,} Stück'.replace(",", "."), _z(r["gv"], 2, True, " €"),
                             f'Einsatz {_z(r["einsatz"], 2)} € → {_z(r["wert"], 2)} €', _f(r["gv"])))
    st.markdown('<div class="zk-raster">' + "".join(karten) + "</div>", unsafe_allow_html=True)
    if not p.get("brief"):
        st.caption("Ohne Briefkurs wird nur mit dem inneren Wert gerechnet (kein Aufgeld, kein Spread).")


def _zelle(pct, ko):
    if ko:
        return "background:rgba(239,68,68,.85);color:#fff"
    if pct is None:
        return ""
    a = min(1.0, abs(pct) / 100) * 0.7 + 0.12
    return (f"background:rgba({'34,197,94' if pct >= 0 else '239,68,68'},{a:.2f});"
            f"color:{'#fff' if a > 0.45 else 'inherit'}")


def _matrix(p):
    m = Z.matrix(p)
    kopf = "".join(f"<th>{'heute' if t == 0 else f'{t} T.'}</th>" for t in m["tage"])
    zeilen = []
    for pr, z in zip(m["prozente"], m["zeilen"]):
        zellen = "".join(f'<td style="{_zelle(pct, ko)}">{"KO" if ko else _z(g, 2)}<br>'
                         f'<small>{"" if ko else _z(pct, 0, True, " %")}</small></td>' for g, pct, ko in z)
        zeilen.append(f'<tr><td class="l">{_z(pr, 0, True, " %")}<br><small>{_z(p["kurs"] * (1 + pr / 100))}'
                      f'</small></td>{zellen}</tr>')
    st.markdown(f'<div class="zk-tab"><table><tr><th>Basiswert</th>{kopf}</tr>{"".join(zeilen)}</table></div>',
                unsafe_allow_html=True)
    st.caption("Zertifikatspreis (Geldkurs, €) und Veränderung zum heutigen Kaufkurs je Kursveränderung des "
               "Basiswerts und Haltedauer – der Basispreis wandert mit den Finanzierungskosten.")


def _chart(p, tage):
    fig = go.Figure()
    for t, name, farbe in ((0, "heute", "#60A5FA"), (tage, f"in {tage} Tagen", "#F59E0B")):
        if t == 0 and name != "heute":
            continue
        k = Z.kurve(p, t)
        fig.add_scatter(x=[a for a, _ in k], y=[b for _, b in k], name=name, mode="lines",
                        line=dict(color=farbe, width=2, dash="dot" if t else None))
    fig.add_vline(x=p["kurs"], line=dict(color="rgba(255,255,255,.35)", width=1))
    fig.update_layout(title="Zertifikatspreis je Kurs des Basiswerts", height=320, margin=dict(l=10, r=10, t=40, b=10),
                      xaxis_title=p["basiswert"], yaxis_title="€", legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(UI.chart_stil(fig), width="stretch", key=P + "chart")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    st.caption("Open-End-Knock-outs (Turbo Open End, Mini Future) von Morgan Stanley, HSBC, Société Générale, Vontobel, "
               "UBS, BNP, DZ Bank u. a.: Was ist das Zertifikat wert, wenn sich der Basiswert und der Basispreis "
               "verändern?")
    p = _produkt(h)
    fehler = Z.pruefen(p)
    if fehler:
        for f in fehler:
            st.info(f)
        k = Z.kurs_aus_zertifikat(p) if p["basispreis"] and p["bezug"] and p.get("brief") else None
        if k and not p["kurs"]:
            st.caption(f"Tipp: Zum Briefkurs passt ein Basiswertkurs von etwa {_z(k)}.")
        return
    ziel, tage, neue_basis, fx_ziel, stueck, einsatz = _szenario(p)
    try:
        r = Z.rechnen(p, ziel, tage, neue_basis, fx_ziel, stueck, einsatz)
    except ValueError as e:
        st.error(str(e))
        return
    _ergebnis(p, r)
    t1, t2 = st.tabs(["🧮 Szenario-Tabelle", "📈 Preis-Kurve"])
    with t1:
        _matrix(p)
    with t2:
        _chart(p, tage or 30)
    st.caption("Modell: innerer Wert + heutiges Aufgeld, Spread bleibt gleich, Basispreis/Schwelle wandern täglich mit "
               "den Finanzierungskosten (Referenzzins ± Satz). Echte Kurse stellt der Emittent; Dividenden-/Roll-"
               "Anpassungen und Kurslücken (Gaps über die Schwelle) sind nicht enthalten. Keine Anlageberatung, "
               "es werden keine Orders ausgeführt.")
