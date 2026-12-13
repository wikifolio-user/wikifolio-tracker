"""Streamlit-Seite "💰 Investitionsrechner": Kapital in Werte (WKN/ISIN) investieren, Stueckzahl zum aktuellen
Kurs, angenommene Wertsteigerung, feste monatliche Entnahme durch Verkauf, optional Abgeltungsteuer,
Zinseszins-Verlauf, Pruefung mit Ampel und Ziel-Endwert. Rechenkern: investitionsrechner.py. Nur Admin.

h (von app.py): suche(begriff) -> Treffer, live_kurs(instrument_id) -> Kurs oder None, historie(instrument_id)
-> [(ts_ms, kurs)] (optional, fuer den Hinweis auf die historische Rendite), lesen, aktualisiere, pfad,
speichern, app_url."""
import datetime
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import investitionsrechner as I
import ui_stil as UI

P = "ir_"
FARBE = {I.GRUEN: "#4ADE80", I.GELB: "#FACC15", I.ROT: "#F87171"}
SPALTEN = {"name": "Wert", "wkn": "WKN/ISIN", "kurs": "Kurs (€)", "anteil": "Anteil %",
           "steigerung": "Steigerung % p. a.", "teilfreistellung": "Teilfreistellung %"}
SKALAR = ("kapital", "ganze", "gebuehr_fix", "gebuehr_pct", "entnahme", "entnahme_start", "jahre", "steuer",
          "steuersatz", "pauschbetrag", "ziel")

CSS = """<style>
.ir-ampel { display:flex; gap:16px; align-items:center; border-radius:16px; padding:14px 18px; margin:8px 0 12px;
    background:rgba(255,255,255,.04); border:2px solid var(--ir-f, #94A3B8); }
.ir-ampel .s { font-size:2.3rem; line-height:1; } .ir-ampel .u { font-size:1.15rem; font-weight:800; }
.ir-ampel .d { color:#C9CDD2; font-size:.86rem; line-height:1.45; }
.ir-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .ir-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ir-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:12px;
    padding:8px 12px; min-width:0; }
.ir-karte .t { color:#A9ACB0; font-size:.76rem; } .ir-karte .w { font-size:1.1rem; font-weight:700; }
.ir-karte .d { color:#C9CDD2; font-size:.78rem; overflow-wrap:anywhere; }
</style>"""


def _e(x):
    return html.escape(str(x))


def _de(x, n=2, vz=False):
    if x is None:
        return "–"
    t = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return t.replace(",", "X").replace(".", ",").replace("X", ".")


def _eur(x, n=2, vz=False):
    return _de(x, n, vz) + " €"


def _stk(x, ganze):
    return _de(x, 0) if ganze else _de(x, 4)


def _karte(t, w, d=""):
    return f'<div class="ir-karte"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div><div class="d">{_e(d)}</div></div>'


# ------------------------------------------------------------------------------------------ Zustand
def _init(h):
    """Einmal je Sitzung: Parameter aus Permanentlink, sonst Standard; Felder vorbelegen."""
    s = st.session_state
    if s.get(P + "init"):
        return
    s[P + "init"] = True
    link = None
    try:
        link = st.query_params.get("ir")
    except Exception:  # noqa: BLE001
        link = None
    p = I.aus_link(link) if link else None
    _laden(p or I.bereinigen(s.get(P + "p") or {}))


def _laden(p):
    """Parameter in die Felder und die Positionsliste uebernehmen."""
    s = st.session_state
    p = I.bereinigen(p)
    for k in SKALAR:
        s[P + k] = p[k]
    try:
        s[P + "start"] = datetime.date.fromisoformat(p["start"]) if p["start"] else datetime.date.today()
    except ValueError:
        s[P + "start"] = datetime.date.today()
    s[P + "pos_basis"] = p["positionen"]
    s[P + "pos_ver"] = s.get(P + "pos_ver", 0) + 1
    s[P + "p"] = p


def _positionen_editor():
    s = st.session_state
    basis = s.get(P + "pos_basis") or []
    df = pd.DataFrame([{SPALTEN[k]: (x.get(k) if k != "wkn" else (x.get("wkn") or x.get("isin")))
                        for k in SPALTEN} for x in basis], columns=list(SPALTEN.values()))
    neu = st.data_editor(
        df, key=P + f"editor_{s.get(P + 'pos_ver', 0)}", num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            SPALTEN["name"]: st.column_config.TextColumn(disabled=True),
            SPALTEN["wkn"]: st.column_config.TextColumn(disabled=True),
            SPALTEN["kurs"]: st.column_config.NumberColumn(min_value=0.0, format="%.4f",
                                                           help="Aktueller Kurs aus der Kursquelle – änderbar"),
            SPALTEN["anteil"]: st.column_config.NumberColumn(min_value=0.0, max_value=100.0, format="%.2f"),
            SPALTEN["steigerung"]: st.column_config.NumberColumn(min_value=-50.0, max_value=100.0, format="%.2f",
                                                                 help="Angenommene Wertsteigerung pro Jahr"),
            SPALTEN["teilfreistellung"]: st.column_config.SelectboxColumn(
                options=list(I.TEILFREISTELLUNG), help="Nur für die Steuer: Aktien-ETF/-Fonds 30 %, "
                                                       "Mischfonds 15 %, sonst 0 %")})
    aus = []
    for i, z in neu.iterrows():                        # Index = Zeile in basis (geloeschte fehlen, neue haben
        if not isinstance(i, int) or not 0 <= i < len(basis):   # einen neuen Index) - neue Zeilen nur per Suche
            continue
        alt = basis[i]
        aus.append(dict(alt, kurs=z[SPALTEN["kurs"]], anteil=z[SPALTEN["anteil"]],
                        steigerung=z[SPALTEN["steigerung"]], teilfreistellung=z[SPALTEN["teilfreistellung"]]))
    return aus


def _hinzufuegen(h):
    s = st.session_state
    c1, c2 = st.columns([3, 1])
    q = c1.text_input("Wert hinzufügen (Name, WKN oder ISIN)", key=P + "q", placeholder="z. B. LS9VFS")
    if c2.button("🔎 Suchen", key=P + "suchen", width="stretch") and q.strip():
        s[P + "treffer"] = (h["suche"](q.strip()) or [])[:12]
        if not s[P + "treffer"]:
            st.warning("Nichts gefunden – WKN oder ISIN prüfen.")
    treffer = s.get(P + "treffer") or []
    if not treffer:
        return
    namen = [f"{t['name']} · {t.get('wkn') or t.get('isin') or ''} · {t.get('kategorie') or ''}" for t in treffer]
    i = st.selectbox("Treffer", range(len(treffer)), format_func=lambda i: namen[i], key=P + "treffer_i")
    if st.button("➕ Übernehmen", key=P + "uebernehmen", type="primary"):
        t = treffer[i]
        kurs = None
        try:
            kurs = h["live_kurs"](t["instrument_id"])
        except Exception:  # noqa: BLE001 - Kurs noch nicht geladen
            kurs = None
        basis = list(_aktuelle_positionen())
        if len(basis) >= I.MAX_POSITIONEN:
            st.warning(f"Höchstens {I.MAX_POSITIONEN} Werte.")
            return
        rest = max(0.0, 100.0 - sum(x["anteil"] for x in basis))
        basis.append({"name": t["name"], "wkn": t.get("wkn") or "", "isin": t.get("isin") or "",
                      "instrument_id": str(t["instrument_id"]), "kurs": float(kurs or 0.0), "anteil": rest,
                      "steigerung": 7.0, "teilfreistellung": 30 if "etf" in (t.get("kategorie") or "").lower() else 0})
        s[P + "pos_basis"] = basis
        s[P + "pos_ver"] = s.get(P + "pos_ver", 0) + 1
        s[P + "treffer"] = []
        if not kurs:
            st.info("Für diesen Wert liegt gerade kein Kurs vor – bitte in der Tabelle eintragen oder später "
                    "„Kurse aktualisieren“.")
        st.rerun()


def _aktuelle_positionen():
    return st.session_state.get(P + "pos_aktuell") or st.session_state.get(P + "pos_basis") or []


def _kurse_aktualisieren(h, positionen):
    neu, fehlt = [], []
    for x in positionen:
        k = None
        if x.get("instrument_id"):
            try:
                k = h["live_kurs"](x["instrument_id"])
            except Exception:  # noqa: BLE001
                k = None
        if k:
            neu.append(dict(x, kurs=float(k)))
        else:
            neu.append(x)
            fehlt.append(x["name"])
    st.session_state[P + "pos_basis"] = neu
    st.session_state[P + "pos_ver"] = st.session_state.get(P + "pos_ver", 0) + 1
    return fehlt


def _historisch(h, x):
    """Historische Rendite p. a. als Orientierung (anlage_check) - Text oder None."""
    if not h.get("historie") or not x.get("instrument_id"):
        return None
    cache = st.session_state.setdefault(P + "hist", {})
    if x["instrument_id"] not in cache:
        try:
            import anlage_check as AC
            k = AC.kennzahlen(AC.reihe_aus_roh(h["historie"](x["instrument_id"])))
        except Exception:  # noqa: BLE001 - Kurse (noch) nicht da
            return None
        cache[x["instrument_id"]] = (k.get("rendite_pa"), k.get("jahre"), k.get("perf_1j"))
    pa, jahre, j1 = cache[x["instrument_id"]]
    if pa is not None:
        return f"{x['name']}: historisch {_de(pa, 1, True)} % p. a. über {_de(jahre, 1)} Jahre"
    if j1 is not None:
        return f"{x['name']}: letzte 12 Monate {_de(j1, 1, True)} % (Historie unter 1 Jahr)"
    return None


# ------------------------------------------------------------------------------------------ Eingaben
def _eingaben(h):
    s = st.session_state
    st.markdown("#### 1 · Investition")
    c = st.columns(4)
    c[0].number_input("Startkapital (€)", min_value=0.0, step=1000.0, format="%.2f", key=P + "kapital")
    c[1].date_input("Startdatum", format="DD.MM.YYYY", key=P + "start")
    c[2].number_input("Kaufgebühr fix (€ je Wert)", min_value=0.0, step=1.0, format="%.2f", key=P + "gebuehr_fix")
    c[3].number_input("Kaufgebühr (% vom Kurswert)", min_value=0.0, max_value=10.0, step=0.05, format="%.2f",
                      key=P + "gebuehr_pct")
    st.checkbox("Nur ganze Stück kaufen und verkaufen", key=P + "ganze",
                help="Aus: Bruchstücke (z. B. Sparplan-Anteile). An: der Rest bleibt auf dem Verrechnungskonto.")

    st.markdown("#### 2 · Werte und angenommene Wertsteigerung")
    _hinzufuegen(h)
    pos = _positionen_editor()
    s[P + "pos_aktuell"] = pos
    if pos:
        summe = sum(x["anteil"] or 0 for x in pos)
        c1, c2, c3 = st.columns([2, 1, 1])
        c1.caption(f"Summe der Anteile: {_de(summe, 2)} %" + ("" if abs(summe - 100) < 0.01 else " – muss 100 % sein"))
        if c2.button("⚖️ Gleich verteilen", key=P + "gleich", width="stretch"):
            anteil = round(100.0 / len(pos), 4)
            s[P + "pos_basis"] = [dict(x, anteil=anteil) for x in pos]
            s[P + "pos_basis"][-1]["anteil"] = round(100.0 - anteil * (len(pos) - 1), 4)
            s[P + "pos_ver"] = s.get(P + "pos_ver", 0) + 1
            st.rerun()
        if c3.button("🔄 Kurse aktualisieren", key=P + "kurse", width="stretch"):
            fehlt = _kurse_aktualisieren(h, pos)
            if fehlt:
                st.warning("Kein aktueller Kurs für: " + ", ".join(fehlt))
            st.rerun()
        hinweise = [t for t in (_historisch(h, x) for x in pos) if t]
        if hinweise:
            st.caption("Zur Orientierung (keine Prognose): " + " · ".join(hinweise))

    st.markdown("#### 3 · Entnahme und Laufzeit")
    c = st.columns(4)
    c[0].number_input("Monatliche Entnahme (€, netto)", min_value=0.0, step=50.0, format="%.2f", key=P + "entnahme")
    c[1].number_input("Entnahme ab Monat", min_value=1, max_value=I.MAX_JAHRE * 12, step=1, key=P + "entnahme_start",
                      help="1 = ab dem ersten Monat nach dem Kauf")
    c[2].number_input("Laufzeit (Jahre)", min_value=1, max_value=I.MAX_JAHRE, step=1, key=P + "jahre")
    c[3].number_input("Ziel-Endwert (€, optional)", min_value=0.0, step=10_000.0, format="%.2f", key=P + "ziel",
                      help="0 = kein Ziel. Sonst prüft der Rechner, ob der Wert am Ende erreicht wird, und rechnet "
                           "aus, was dafür nötig wäre.")

    st.markdown("#### 4 · Steuer (optional)")
    st.checkbox("Abgeltungsteuer beim Verkauf berücksichtigen", key=P + "steuer",
                help="Steuer auf den Gewinnanteil der verkauften Stück (Kurs − Einstand), abzüglich "
                     "Teilfreistellung; Sparerpauschbetrag je Kalenderjahr; Verluste in den Verlusttopf. "
                     "Die Entnahme bleibt netto – es wird entsprechend mehr verkauft.")
    if s.get(P + "steuer"):
        c = st.columns(2)
        c[0].number_input("Steuersatz (%)", min_value=0.0, max_value=60.0, step=0.1, format="%.3f",
                          key=P + "steuersatz", help="26,375 % = 25 % Abgeltungsteuer + Soli; mit Kirchensteuer "
                                                     "ca. 27,8–28,0 %")
        c[1].number_input("Sparerpauschbetrag je Jahr (€)", min_value=0.0, step=100.0, format="%.2f",
                          key=P + "pauschbetrag", help="1.000 € Einzelperson, 2.000 € Ehepaar")

    p = {k: s.get(P + k) for k in SKALAR}
    p["start"] = (s.get(P + "start") or datetime.date.today()).isoformat()
    p["positionen"] = pos
    p = I.bereinigen(p)
    s[P + "p"] = p
    return p


# ------------------------------------------------------------------------------------------ Ergebnis
def _ampel(r, p):
    if r["ampel"] == I.GRUEN:
        u = "Entnahme gedeckt – und das Kapital wächst weiter"
        d = (f"Nach {p['jahre']} Jahren {_eur(r['endwert'], 0)} statt {_eur(p['kapital'], 0)} Startkapital, "
             f"bei {_eur(r['summe_entnahme'], 0)} Entnahmen.")
    elif r["ampel"] == I.GELB:
        u = "Entnahme gedeckt – aber das Kapital schrumpft"
        d = (f"Nach {p['jahre']} Jahren noch {_eur(r['endwert'], 0)} von {_eur(p['kapital'], 0)}"
             + (f"; das Kapital sinkt ab Jahr {r['erster_rueckgang']}." if r["erster_rueckgang"] else "."))
    else:
        m = r["monate"][r["leer_monat"] - 1]
        u = "Kapital reicht nicht"
        d = (f"Im Monat {r['leer_monat']} ({m['datum']:%m/%Y}) kann die Entnahme nicht mehr voll gezahlt werden – "
             f"nach {(r['leer_monat'] - 1) // 12} Jahren und {(r['leer_monat'] - 1) % 12} Monaten.")
    zuwachs = I.monatszuwachs_start(p)
    d += (f" Wertzuwachs im ersten Monat ≈ {_eur(zuwachs)} gegenüber {_eur(p['entnahme'])} Entnahme."
          if p["entnahme"] else "")
    st.markdown(f'<div class="ir-ampel" style="--ir-f:{FARBE[r["ampel"]]}"><div class="s">{I.SYMBOL[r["ampel"]]}'
                f'</div><div><div class="u">{_e(u)}</div><div class="d">{_e(d)}</div></div></div>',
                unsafe_allow_html=True)


def _kauf_tabelle(r, p):
    st.dataframe(pd.DataFrame([{
        "Wert": x["name"], "WKN/ISIN": x["wkn"] or x["isin"], "Kurs": _eur(x["kurs"], 4 if x["kurs"] < 10 else 2),
        "Stück": _stk(x["stueck"], p["ganze"]), "Kurswert": _eur(x["investiert"]), "Gebühr": _eur(x["gebuehr"]),
        "Einstand je Stück": _eur(x["einstand"], 4 if x["einstand"] < 10 else 2),
        "Steigerung p. a.": _de(x["steigerung"], 2, True) + " %"} for x in r["kauf"]]),
        hide_index=True, width="stretch")
    st.caption(f"Investiert {_eur(r['investiert'])} · Rest auf dem Verrechnungskonto {_eur(r['rest'])} "
               "(ohne Zinsen, deckt zuerst die Entnahmen).")


def _kennzahlen(r, p):
    gew = I.gewichtete_steigerung(p)
    grenze = I.max_entnahme(p)
    karten = [
        _karte("Endwert", _eur(r["endwert"], 0), f"nach {p['jahre']} Jahren ({r['monate'][-1]['datum']:%m/%Y})"),
        _karte("Summe Entnahmen", _eur(r["summe_entnahme"], 0), f"{_eur(p['entnahme'])} je Monat ab Monat "
                                                                f"{p['entnahme_start']}"),
        _karte("Gewinn insgesamt", _eur(r["gewinn"], 0, True), "Endwert + Entnahmen − Startkapital"),
        _karte("Steigerung (gewichtet)", _de(gew, 2, True) + " % p. a.", "Annahme"),
        _karte("Max. Entnahme bei Kapitalerhalt", _eur(grenze) if grenze is not None else "–",
               "Endwert ≥ Startkapital, ganze Laufzeit"),
    ]
    if p["steuer"]:
        karten.append(_karte("Steuern gesamt", _eur(r["summe_steuer"], 0), f"Verkäufe {_eur(r['summe_verkauf'], 0)}"))
    st.markdown('<div class="ir-raster">' + "".join(karten) + "</div>", unsafe_allow_html=True)


def _ziel(r, p):
    if not p["ziel"]:
        return
    st.markdown("#### 🎯 Ziel-Endwert")
    if r["ziel_erreicht"]:
        st.success(f"Ziel erreicht: {_eur(r['endwert'], 0)} ≥ {_eur(p['ziel'], 0)} nach {p['jahre']} Jahren "
                   f"(Puffer {_eur(r['endwert'] - p['ziel'], 0)}).")
    else:
        st.warning(f"Ziel verfehlt: {_eur(r['endwert'], 0)} statt {_eur(p['ziel'], 0)} – es fehlen "
                   f"{_eur(p['ziel'] - r['endwert'], 0)}.")
    e = I.max_entnahme(p, ziel=p["ziel"])
    st_ = I.noetige_steigerung(p, p["ziel"])
    k = I.noetiges_kapital(p, p["ziel"])
    karten = [
        _karte("Höchste Entnahme für das Ziel", _eur(e) if e is not None else "nicht erreichbar",
               "bei den angenommenen Steigerungen"),
        _karte("Nötige Steigerung", (_de(st_[1], 2, True) + " % p. a.") if st_ else "über +100 Pp.",
               (f"{_de(st_[0], 2, True)} Prozentpunkte auf jede Annahme") if st_ else "bei dieser Entnahme"),
        _karte("Nötiges Startkapital", _eur(k, 0) if k is not None else "–", "bei dieser Entnahme und Steigerung"),
    ]
    st.markdown('<div class="ir-raster">' + "".join(karten) + "</div>", unsafe_allow_html=True)


def _charts(r, p):
    m = r["monate"]
    kum, s_ = [], 0.0
    for x in m:
        s_ += x["entnahme"]
        kum.append(s_)
    x_ = [x["datum"] for x in m]
    fig = go.Figure([go.Scatter(x=x_, y=[x["gesamt"] for x in m], name="Kapital (Depot + Konto)", mode="lines"),
                     go.Scatter(x=x_, y=kum, name="Entnahmen kumuliert", mode="lines"),
                     go.Scatter(x=x_, y=[p["kapital"]] * len(m), name="Startkapital", mode="lines",
                                line=dict(dash="dot", color="#94A3B8"))])
    if p["ziel"]:
        fig.add_trace(go.Scatter(x=x_, y=[p["ziel"]] * len(m), name="Ziel-Endwert", mode="lines",
                                 line=dict(dash="dash", color="#F5B942")))
    fig.update_layout(title="Entwicklung des Kapitals", height=380, margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(UI.chart_stil(fig, flaeche="Kapital (Depot + Konto)"), width="stretch")
    fig = go.Figure([go.Scatter(x=x_, y=[x["stueck"][i] for x in m], name=pos["name"][:40], mode="lines")
                     for i, pos in enumerate(r["kauf"])])
    fig.update_layout(title="Stückzahl", height=280, margin=dict(l=10, r=10, t=50, b=10),
                      legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")


def _jahrestabelle(r, p):
    zeilen = []
    for y in r["jahre"]:
        z = {"Jahr": y["jahr"], "Kalenderjahr": y["kalenderjahr"], "Kapital Anfang": _eur(y["anfang"], 0),
             "Wertzuwachs": _eur(y["zuwachs"], 0, True), "Entnahmen": _eur(y["entnahme"], 0),
             "Kapital Ende": _eur(y["ende"], 0), "Gedeckt": "✅" if y["gedeckt"] else "❌"}
        if p["steuer"]:
            z["Steuer"] = _eur(y["steuer"], 0)
        for i, pos in enumerate(r["kauf"]):
            z[f"Stück {pos['name'][:18]}"] = _stk(y["stueck"][i], p["ganze"])
        zeilen.append(z)
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch",
                 height=min(38 + 35 * len(zeilen), 600))


# ------------------------------------------------------------------------------------------ Szenarien / Link
def _szenarien_lesen(h):
    if not h.get("speichern"):
        return st.session_state.get(P + "szenarien_lokal") or I.leer()
    return I.szenarien_bereinigen(h["lesen"](h["pfad"], None))


def _szenarien_aendern(h, aendern, text):
    if not h.get("speichern"):
        st.session_state[P + "szenarien_lokal"] = aendern(st.session_state.get(P + "szenarien_lokal") or I.leer())
        return True
    ok, _ = h["aktualisiere"](h["pfad"], aendern, I.leer(), f"investitionsrechner: {text} [skip ci]")
    return ok


def _szenarien(h, p):
    st.markdown("#### 💾 Szenarien")
    c1, c2 = st.columns([3, 1])
    name = c1.text_input("Name des Szenarios", key=P + "sz_name", placeholder="z. B. Rente ab 60")
    if c2.button("💾 Speichern", key=P + "sz_speichern", width="stretch"):
        if not name.strip():
            st.warning("Bitte einen Namen eingeben.")
        elif _szenarien_aendern(h, lambda d: I.szenario_setzen(d, name, p, datetime.datetime.now()
                                                               .isoformat(timespec="seconds")), "Szenario gespeichert"):
            st.success(f"„{name.strip()}“ gespeichert.")
        else:
            st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")
    d = _szenarien_lesen(h)
    if d["szenarien"]:
        namen = [s["name"] for s in d["szenarien"]]
        c1, c2, c3 = st.columns([3, 1, 1])
        i = c1.selectbox("Gespeicherte Szenarien", range(len(namen)), key=P + "sz_i",
                         format_func=lambda i: f"{namen[i]} ({d['szenarien'][i]['stand'][:10]})")
        if c2.button("📂 Laden", key=P + "sz_laden", width="stretch"):
            _laden(d["szenarien"][i]["p"])
            st.rerun()
        if c3.button("🗑️ Löschen", key=P + "sz_loeschen", width="stretch"):
            weg = namen[i]
            if _szenarien_aendern(h, lambda x: I.szenario_entfernen(x, weg), "Szenario gelöscht"):
                st.rerun()


def _permanentlink(h, p):
    text = I.in_link(p)
    try:
        st.query_params.from_dict({"ansicht": "investitionsrechner", "ir": text})
    except Exception:  # noqa: BLE001
        pass
    st.markdown("#### 🔗 Permanentlink")
    st.code(f"{(h.get('app_url') or '').rstrip('/')}/?ansicht=investitionsrechner&ir={text}", language=None,
            wrap_lines=True)
    st.caption("Ruft genau diese Variante wieder auf (Werte, Annahmen, Entnahme, Steuer). Nur für dich nutzbar – "
               "die Ansicht ist auf den Admin beschränkt.")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    _init(h)
    st.caption("Kapital in Werte investieren, Stückzahl zum aktuellen Kurs, angenommene Wertsteigerung, feste "
               "monatliche Entnahme – mit Zinseszins-Verlauf und Prüfung, ob die Entnahme gedeckt ist und das "
               "Kapital trotzdem wächst.")
    p = _eingaben(h)
    fehler = I.pruefen(p)
    if fehler:
        for f in fehler:
            st.info(f)
        _szenarien(h, p)
        return
    r = I.simulieren(p)
    st.markdown("### Ergebnis")
    _ampel(r, p)
    _kauf_tabelle(r, p)
    _kennzahlen(r, p)
    _ziel(r, p)
    t1, t2 = st.tabs(["📈 Verlauf", "📅 Jahrestabelle"])
    with t1:
        _charts(r, p)
    with t2:
        _jahrestabelle(r, p)
    _szenarien(h, p)
    _permanentlink(h, p)
    st.caption("Modellrechnung mit konstanter Steigerung ohne Kursschwankungen, ohne Verkaufsgebühren und "
               "Kirchensteuer – keine Prognose und keine Anlageberatung. Es werden keine Orders ausgeführt.")
