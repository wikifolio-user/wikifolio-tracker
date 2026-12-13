"""Streamlit-Seite "🔬 Anlage-Check": eine Anlage (wikifolio, ETF, Aktie) aus ihrer echten Kursreihe pruefen,
mit einem Vergleichswert (Vorgabe: das eigene wikifolio) abgleichen und nach der Mehrfach-Methodik mit Ampeln
bewerten. Rechenkern: anlage_check.py. Nur Admin. Keine Anlageberatung, keine Orders.

h (von app.py): suche(begriff) -> Treffer, historie(instrument_id) -> [(ts_ms, kurs)] (wirft KursFehlt, solange
der Kursdienst laedt), lesen(pfad, standard), aktualisiere(pfad, aendern, default, message), pfad, speichern,
vergleiche: {Name: instrument_id} (das eigene wikifolio zuerst)."""
import datetime
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import anlage_check as A
import ui_stil as UI

P = "ac_"
OHNE = "— ohne Vergleich —"
FARBE = {A.GRUEN: "#4ADE80", A.GELB: "#FACC15", A.ROT: "#F87171", A.GRAU: "#94A3B8"}
MONATE = ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")

CSS = """<style>
.ac-gesamt { display:flex; gap:16px; align-items:center; border-radius:16px; padding:14px 18px; margin:6px 0 12px;
    background:rgba(255,255,255,.04); border:2px solid var(--ac-f, #94A3B8); }
.ac-gesamt .s { font-size:2.4rem; line-height:1; }
.ac-gesamt .u { font-size:1.25rem; font-weight:800; }
.ac-gesamt .d { color:#C9CDD2; font-size:.85rem; line-height:1.45; }
.ac-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .ac-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ac-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-left:4px solid
    var(--ac-f, #94A3B8); border-radius:12px; padding:8px 12px; min-width:0; }
.ac-karte .t { color:#A9ACB0; font-size:.76rem; } .ac-karte .w { font-size:1.08rem; font-weight:700; }
.ac-karte .d { color:#C9CDD2; font-size:.78rem; overflow-wrap:anywhere; }
</style>"""


def _e(x):
    return html.escape(str(x))


def _de(x, n=1, vz=False):
    if x is None:
        return "–"
    t = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return t.replace(",", "X").replace(".", ",").replace("X", ".")


def _wert(x):
    """Kriteriumswert mit Einheit."""
    if x["wert"] is None:
        return "–"
    e = x["einheit"]
    if e == " Tage":
        return f"{int(x['wert'])} Tage"
    return _de(x["wert"], 2 if e in ("", " Pp.") else 1) + e


def _grenzen(s):
    _, _, _, gruen, gelb, hoeher, e, _ = A.KRITERIUM[s]
    z = "≥" if hoeher else "≤"
    n = 2 if e in ("", " Pp.") else (0 if e == " Tage" else 1)
    return f"🟢 {z} {_de(gruen, n)}{e} · 🟡 {z} {_de(gelb, n)}{e}"


def _karte(titel, wert, detail, ampel):
    return (f'<div class="ac-karte" style="--ac-f:{FARBE[ampel]}"><div class="t">{_e(titel)}</div>'
            f'<div class="w">{A.SYMBOL[ampel]} {_e(wert)}</div><div class="d">{_e(detail)}</div></div>')


# ------------------------------------------------------------------------------------------ Daten
def _reihe(h, instrument_id):
    """-> (reihe, fehler). Fehlt der Wert noch im Kursdienst, kommt ein Hinweis statt einer Ausnahme."""
    try:
        return A.reihe_aus_roh(h["historie"](str(instrument_id))), None
    except LookupError:
        return [], "Die Kurse werden gerade im Hintergrund geladen – bitte in ein paar Sekunden erneut prüfen."
    except Exception as e:  # noqa: BLE001 - Kursquelle nicht erreichbar
        return [], f"Kurse nicht ladbar ({type(e).__name__})."


def _liste_lesen(h):
    if not h.get("speichern"):
        return st.session_state.get(P + "liste_lokal") or A.leer()
    return A.bereinigen(h["lesen"](h["pfad"], None))


def _liste_aendern(h, aendern, text):
    if not h.get("speichern"):
        st.session_state[P + "liste_lokal"] = aendern(st.session_state.get(P + "liste_lokal") or A.leer())
        return True
    ok, _ = h["aktualisiere"](h["pfad"], aendern, A.leer(), f"anlage-check: {text} [skip ci]")
    return ok


# ------------------------------------------------------------------------------------------ Auswahl
def _auswahl(h):
    s = st.session_state
    c1, c2 = st.columns([3, 1])
    q = c1.text_input("Anlage suchen (Name, WKN oder ISIN)", key=P + "q", placeholder="z. B. DE000LS9V6P4")
    if c2.button("🔎 Suchen", key=P + "suchen", width="stretch") and q.strip():
        s[P + "treffer"] = (h["suche"](q.strip()) or [])[:12]
        if not s[P + "treffer"]:
            st.warning("Nichts gefunden – WKN oder ISIN prüfen.")
    treffer = s.get(P + "treffer") or []
    if treffer:
        namen = [f"{t['name']} · {t.get('wkn') or t.get('isin') or ''} · {t.get('kategorie') or ''}" for t in treffer]
        i = st.selectbox("Treffer", range(len(treffer)), format_func=lambda i: namen[i], key=P + "treffer_i")
        if st.button("Diese Anlage prüfen", key=P + "waehlen", type="primary"):
            s[P + "anlage"] = dict(treffer[i])
            s.pop(P + "einstieg", None)
    return s.get(P + "anlage")


def _vergleich_waehlen(h):
    namen = list(h.get("vergleiche") or {}) + [OHNE]
    return st.selectbox("Vergleichen mit", namen, key=P + "basis",
                        help="Vorgabe: dein eigenes wikifolio. Daran wird die Passung (Korrelation, Beimischung) "
                             "bewertet.")


def _einstieg(anlage):
    """Optionaler eigener Einstieg -> (kaufdatum, kaufkurs, stueck) oder (None, None, None)."""
    vorgabe = st.session_state.get(P + "einstieg") or {}
    with st.expander("💶 Mein Einstieg (optional – für die Gewinnprüfung)", expanded=bool(vorgabe.get("kaufkurs"))):
        c1, c2, c3 = st.columns(3)
        try:
            d0 = datetime.date.fromisoformat(vorgabe.get("kaufdatum") or "")
        except ValueError:
            d0 = None
        kd = c1.date_input("Kaufdatum", value=d0, format="DD.MM.YYYY", key=P + f"kd_{anlage['instrument_id']}")
        kk = c2.number_input("Kaufkurs (€)", min_value=0.0, value=float(vorgabe.get("kaufkurs") or 0.0),
                             step=0.01, format="%.2f", key=P + f"kk_{anlage['instrument_id']}")
        stck = c3.number_input("Stück", min_value=0.0, value=float(vorgabe.get("stueck") or 0.0), step=1.0,
                               format="%.4f", key=P + f"st_{anlage['instrument_id']}")
    return (kd, kk, stck) if kd and kk > 0 else (None, None, None)


# ------------------------------------------------------------------------------------------ Ergebnis
def _gesamt(bew, anlage, k):
    g = bew["gesamt"]
    pkt = "–" if g["punkte"] is None else f"{g['punkte']:.0f} / 100 Punkte"
    hinw = "<br>".join(_e(x) for x in g["hinweise"])
    zusatz = " (vorläufig)" if g["vorlaeufig"] else ""
    st.markdown(
        f'<div class="ac-gesamt" style="--ac-f:{FARBE[g["ampel"]]}"><div class="s">{A.SYMBOL[g["ampel"]]}</div>'
        f'<div><div class="u">{_e(g["urteil"])}{zusatz} · {_e(pkt)}</div>'
        f'<div class="d">{_e(anlage["name"])} · Daten {k["start"]:%d.%m.%Y} – {k["ende"]:%d.%m.%Y} '
        f'({_de(k["jahre"], 1)} J.) · {g["abdeckung"]} % der Kriterien bewertbar'
        f'{"<br>" + hinw if hinw else ""}</div></div></div>', unsafe_allow_html=True)
    st.markdown('<div class="ac-raster">' + "".join(
        _karte(b["titel"], "–" if b["punkte"] is None else f"{b['punkte']:.0f} Pkt.",
               f"Gewicht {b['gewicht']} % · {b['bewertet']}/{b['kriterien']} bewertet", b["ampel"])
        for b in bew["bereiche"]) + "</div>", unsafe_allow_html=True)
    gut, schlecht = A.staerken_schwaechen(bew)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Stärken**")
        st.markdown("\n".join(f"- 🟢 {x['titel']}: {_wert(x)}" for x in gut) or "_keine grünen Kriterien_")
    with c2:
        st.markdown("**Schwächen**")
        st.markdown("\n".join(f"- 🔴 {x['titel']}: {_wert(x)}" for x in schlecht) or "_keine roten Kriterien_")


def _kriterien_tabelle(bew):
    zeilen = [{"Ampel": A.SYMBOL[x["ampel"]], "Bereich": A.BEREICH_TITEL[x["bereich"]], "Kriterium": x["titel"],
               "Wert": _wert(x), "Grenzen": _grenzen(x["schluessel"]), "Erklärung": x["erklaerung"]}
              for x in bew["kriterien"]]
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", height=(len(zeilen) + 1) * 35 + 3)


def _kennzahlen_karten(k):
    karten = [("Seit Beginn", _de(k["perf_gesamt"], 1, True) + " %"),
              ("Rendite p. a.", _de(k["rendite_pa"], 1, True) + " %" if k["rendite_pa"] is not None else "– (< 1 J.)"),
              ("1 Monat", _de(k["perf_1m"], 1, True) + " %"), ("3 Monate", _de(k["perf_3m"], 1, True) + " %"),
              ("6 Monate", _de(k["perf_6m"], 1, True) + " %"), ("1 Jahr", _de(k["perf_1j"], 1, True) + " %"),
              ("Schwankung p. a.", _de(k["vola"]) + " %"), ("Max. Verlust", _de(k["maxdd"]) + " %"),
              ("Abstand zum Hoch", _de(k["dd_akt"]) + " %"), ("Tage seit Hoch", str(k["tage_unter_hoch"])),
              ("Bester Monat", _de(k["bester_monat"], 1, True) + " %"),
              ("Schlechtester Monat", _de(k["schlechtester_monat"], 1, True) + " %")]
    st.markdown('<div class="ac-raster">' + "".join(
        f'<div class="ac-karte"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div></div>' for t, w in karten)
        + "</div>", unsafe_allow_html=True)


def _charts(reihe, k, v, name, basis_name):
    if v:
        df = pd.DataFrame(v["normiert"], columns=["Datum", name, basis_name]).set_index("Datum")
        fig = go.Figure([go.Scatter(x=df.index, y=df[c], name=c, mode="lines") for c in df.columns])
        fig.update_layout(title="Wertentwicklung im gemeinsamen Zeitraum (Start = 100)", height=380,
                          margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15))
        st.plotly_chart(UI.chart_stil(fig), width="stretch")
    else:
        fig = go.Figure([go.Scatter(x=[d for d, _ in reihe], y=[x for _, x in reihe], name=name, mode="lines")])
        fig.update_layout(title="Kursverlauf", height=340, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(UI.chart_stil(fig, flaeche=name), width="stretch")
    hoch, dd = 0.0, []
    for d, x in reihe:
        hoch = max(hoch, x)
        dd.append((d, (x / hoch - 1) * 100))
    fig = go.Figure([go.Scatter(x=[d for d, _ in dd], y=[x for _, x in dd], name="Rückgang vom Hoch", mode="lines",
                                fill="tozeroy", line=dict(color="#F87171"))])
    fig.update_layout(title="Rückgang vom Hoch (%)", height=260, margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")
    if v and v["rollierend"]:
        fig = go.Figure([go.Scatter(x=[d for d, _ in v["rollierend"]], y=[x for _, x in v["rollierend"]],
                                    name="Korrelation", mode="lines")])
        fig.update_layout(title=f"Korrelation zu {basis_name} (rollierend, 3 Monate)", height=260,
                          margin=dict(l=10, r=10, t=50, b=10), yaxis=dict(range=[-1, 1]))
        st.plotly_chart(UI.chart_stil(fig), width="stretch")
    if k["monate"]:
        tab = {}
        for (j, m), r in k["monate"]:
            tab.setdefault(j, {})[MONATE[m - 1]] = r
        df = pd.DataFrame.from_dict(tab, orient="index").reindex(columns=list(MONATE)).sort_index(ascending=False)
        st.markdown("**Monatsrenditen (%)**")
        st.dataframe(df.style.format(lambda x: "" if pd.isna(x) else _de(x, 1, True))
                     .map(lambda x: "" if pd.isna(x) else f"color:{'#4ADE80' if x > 0 else '#F87171'}"),
                     width="stretch")


def _vergleich_block(v, zeilen, basis_name):
    if not v:
        st.info("Zu wenig gemeinsame Handelstage mit dem Vergleichswert – Vergleich und Beimischung entfallen.")
        return
    c = st.columns(4)
    c[0].metric("Korrelation", _de(v["korrelation"], 2))
    c[1].metric("Beta", _de(v["beta"], 2))
    c[2].metric(f"Ø an den 10 % schwächsten Tagen von {basis_name[:24]}", _de(v["schwach_basis"], 2, True) + " %")
    c[3].metric("… die Anlage an denselben Tagen", _de(v["schwach_anlage"], 2, True) + " %")
    st.caption(f"Gemeinsamer Zeitraum {v['von']:%d.%m.%Y} – {v['bis']:%d.%m.%Y} ({v['tage']} Handelstage).")
    if zeilen:
        st.markdown(f"**Beimischung: {basis_name} plus Anteil der Anlage** (historisch, täglich auf den Anteil "
                    "zurückgesetzt, ohne Kosten und Steuern)")
        rendite = "rendite_pa" if zeilen[0]["rendite_pa"] is not None else "perf_gesamt"
        st.dataframe(pd.DataFrame([{
            "Anteil Anlage": f"{z['anteil']} %",
            ("Rendite p. a." if rendite == "rendite_pa" else "Rendite gesamt"): _de(z[rendite], 1, True) + " %",
            "Schwankung": _de(z["vola"]) + " %", "Max. Verlust": _de(z["maxdd"]) + " %",
            "Sharpe": _de(z["sharpe"], 2)} for z in zeilen]), hide_index=True, width="stretch")


def _mein_block(e, basis_name):
    if not e:
        return
    st.markdown("#### 💶 Mein Ergebnis")
    teile = [_karte("Gewinn seit Kauf", _de(e["perf"], 2, True) + " %",
                    f"seit {e['kaufdatum']:%d.%m.%Y} ({e['tage']} Tage), Kurs {_de(e['kurs'], 2)} €", e["ampel"])]
    if e.get("gewinn") is not None:
        teile.append(_karte("Gewinn in €", _de(e["gewinn"], 2, True) + " €", f"Wert {_de(e.get('wert'), 2)} €",
                            e["ampel"]))
    if e["perf_pa"] is not None:
        teile.append(_karte("Rendite p. a.", _de(e["perf_pa"], 2, True) + " %", "ab 1 Jahr Haltedauer", e["ampel"]))
    if e["vorsprung"] is not None:
        teile.append(_karte(f"Vorsprung zu {basis_name[:28]}", _de(e["vorsprung"], 2, True) + " Pp.",
                            "p. a." if e["perf_pa"] is not None else "gesamt, gleiche Zeit", e["ampel"]))
    st.markdown('<div class="ac-raster">' + "".join(teile) + "</div>", unsafe_allow_html=True)
    st.caption("Ampel: grün = mindestens so gut wie der Vergleich in derselben Zeit, gelb = bis 3 Prozentpunkte "
               "dahinter, rot = mehr. Ohne Vergleich: grün bei Gewinn, rot bei Verlust. Ohne Gebühren und Steuern.")


# ------------------------------------------------------------------------------------------ Teile der Seite
def _pruefen(h):
    anlage = _auswahl(h)
    if not anlage:
        st.info("Anlage suchen und auswählen – oder unter **📋 Meine Liste** eine gespeicherte öffnen.")
        return
    basis_name = _vergleich_waehlen(h)
    kd, kk, stck = _einstieg(anlage)
    reihe, fehler = _reihe(h, anlage["instrument_id"])
    if fehler:
        st.warning(fehler)
        st.button("🔄 Erneut prüfen", key=P + "erneut")
        return
    k = A.kennzahlen(reihe)
    if not k:
        st.warning(f"Zu wenig Kursdaten für {anlage['name']} (mindestens {A.MIN_PUNKTE} Handelstage).")
        return
    basis, v, zeilen = [], {}, []
    if basis_name != OHNE:
        basis_id = str(h["vergleiche"][basis_name])
        if basis_id == str(anlage["instrument_id"]):
            st.caption("Anlage und Vergleichswert sind gleich – Passung nicht bewertet.")
        else:
            basis, bf = _reihe(h, basis_id)
            if bf:
                st.caption(f"Vergleichswert: {bf}")
            v, zeilen = A.vergleich(reihe, basis), A.beimischung(reihe, basis)
    bew = A.bewerten(k, v, zeilen)
    _gesamt(bew, anlage, k)
    mein = A.mein_ergebnis(reihe, kd, kk, stck, basis or None) if kd else {}
    _mein_block(mein, basis_name)

    t1, t2, t3, t4 = st.tabs(["🚦 Alle Kriterien", "📊 Kennzahlen & Charts", "⚖️ Vergleich & Beimischung",
                              "💾 Speichern"])
    with t1:
        _kriterien_tabelle(bew)
    with t2:
        _kennzahlen_karten(k)
        _charts(reihe, k, v, anlage["name"], basis_name)
    with t3:
        if basis_name == OHNE:
            st.info("Kein Vergleichswert gewählt.")
        else:
            _vergleich_block(v, zeilen, basis_name)
    with t4:
        notiz = st.text_area("Notiz", value=(st.session_state.get(P + "einstieg") or {}).get("notiz", ""),
                             key=P + f"notiz_{anlage['instrument_id']}", max_chars=500)
        if st.button("💾 In meine Liste speichern", key=P + "speichern", type="primary"):
            eintrag = dict(anlage, kaufdatum=kd.isoformat() if kd else "", kaufkurs=kk or None,
                           stueck=stck or None, notiz=notiz, letzte=A.kurzfassung(bew, k, k["ende"]))
            if _liste_aendern(h, lambda d: A.eintrag_setzen(d, eintrag), f"{anlage['name']} gespeichert"):
                st.success("Gespeichert.")
            else:
                st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")
        st.caption("Gespeichert werden Anlage, optional dein Einstieg, die Notiz und das letzte Ergebnis – "
                   "nur für dich sichtbar.")
    st.caption("Grundlage: Tagesschlusskurse von ls-tc.de. Bestände, Trades und Gebühren einer Anlage liefert die "
               "Kursquelle nicht – sie fließen nicht ein. Faustregeln, keine Anlageberatung, kein Kaufsignal.")


def _liste(h):
    d = _liste_lesen(h)
    if not d["eintraege"]:
        st.info("Noch nichts gespeichert – eine geprüfte Anlage unter **🔎 Prüfen → 💾 Speichern** ablegen.")
        return
    zeilen = []
    for e in d["eintraege"]:
        l_ = e.get("letzte") or {}
        zeilen.append({"Ampel": A.SYMBOL.get(l_.get("ampel"), "⚪"), "Anlage": e["name"],
                       "WKN/ISIN": e["wkn"] or e["isin"], "Punkte": l_.get("punkte"),
                       "Rendite p. a.": _de(l_.get("rendite_pa"), 1, True) + " %" if l_.get("rendite_pa") is not None
                       else "–", "Max. Verlust": _de(l_.get("maxdd")) + " %", "Kursstand": l_.get("stand") or "–",
                       "Notiz": e["notiz"][:60]})
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    namen = [e["name"] for e in d["eintraege"]]
    i = st.selectbox("Eintrag", range(len(namen)), format_func=lambda i: namen[i], key=P + "liste_i")
    c1, c2, c3 = st.columns(3)
    if c1.button("🔎 Öffnen", key=P + "oeffnen", width="stretch"):
        e = d["eintraege"][i]
        st.session_state[P + "anlage"] = {x: e[x] for x in ("instrument_id", "name", "wkn", "isin", "kategorie")}
        st.session_state[P + "einstieg"] = {"kaufdatum": e["kaufdatum"], "kaufkurs": e["kaufkurs"],
                                           "stueck": e["stueck"], "notiz": e["notiz"]}
        st.success(f"{e['name']} geöffnet – zum Reiter **🔎 Prüfen** wechseln.")
    if c2.button("🔄 Alle neu bewerten", key=P + "alle", width="stretch"):
        _alle_neu(h, d)
    if c3.button("🗑️ Entfernen", key=P + "entfernen", width="stretch"):
        iid = d["eintraege"][i]["instrument_id"]
        if _liste_aendern(h, lambda x: A.eintrag_entfernen(x, iid), "Eintrag entfernt"):
            st.rerun()
        st.error("Entfernen fehlgeschlagen.")


def _alle_neu(h, d):
    """Jeden Eintrag mit aktuellen Kursen und dem eigenen wikifolio als Vergleich neu bewerten."""
    vergleiche = h.get("vergleiche") or {}
    basis = []
    if vergleiche:
        basis, _ = _reihe(h, next(iter(vergleiche.values())))
    neu, offen = {}, []
    for e in d["eintraege"]:
        reihe, fehler = _reihe(h, e["instrument_id"])
        k = A.kennzahlen(reihe) if not fehler else {}
        if not k:
            offen.append(e["name"])
            continue
        selbst = vergleiche and str(next(iter(vergleiche.values()))) == e["instrument_id"]
        v = {} if selbst or not basis else A.vergleich(reihe, basis)
        z = [] if selbst or not basis else A.beimischung(reihe, basis)
        neu[e["instrument_id"]] = A.kurzfassung(A.bewerten(k, v, z), k, k["ende"])

    def aendern(x):
        x = A.bereinigen(x)
        for e in x["eintraege"]:
            if e["instrument_id"] in neu:
                e["letzte"] = neu[e["instrument_id"]]
        return x
    if neu and _liste_aendern(h, aendern, "neu bewertet"):
        st.success(f"{len(neu)} Einträge neu bewertet.")
    if offen:
        st.warning("Noch ohne Kurse (bitte gleich erneut): " + ", ".join(offen))


def _methodik():
    st.markdown(
        f"Jede Anlage wird aus ihrer **Kursreihe** in bis zu **{len(A.KRITERIEN)} Kriterien** geprüft. Jedes Kriterium bekommt eine "
        "Ampel (🟢 100 · 🟡 50 · 🔴 0 Punkte, ⚪ = nicht bewertbar, zählt nicht). Die Punkte werden je **Bereich** "
        "gemittelt und mit dem Bereichsgewicht zum **Gesamturteil** zusammengeführt (fehlende Bereiche werden "
        f"herausgerechnet).\n\n"
        f"- **Gesamt:** 🟢 *Robust* ab {A.GRENZE_GESAMT[0]} Punkten, 🟡 *Mit Einschränkungen* ab "
        f"{A.GRENZE_GESAMT[1]}, darunter 🔴 *Kritisch*.\n"
        f"- **Bereich:** 🟢 ab {A.GRENZE_BEREICH[0]}, 🟡 ab {A.GRENZE_BEREICH[1]} Punkten.\n"
        "- **K.-o.-Regel:** Ist der Bereich *Risiko* oder *Belastbarkeit* rot, ist das Gesamturteil höchstens 🟡.\n"
        f"- **Vorläufig:** wenn weniger als {A.MIN_ABDECKUNG} % der Kriterien bewertbar sind (kurze Historie).\n"
        "- Renditen p. a., Sharpe, Sortino und Calmar erst ab **1 Jahr** Daten – kürzer hochgerechnet wäre "
        "irreführend.\n"
        "- **Passung** nur mit Vergleichswert: Korrelation und die historische Wirkung von "
        f"{A.BEIMISCHUNG_REFERENZ} % Beimischung auf max. Verlust und Sharpe des Pakets.")
    st.dataframe(pd.DataFrame([{"Bereich": t, "Gewicht": f"{g} %"} for _, t, g in A.BEREICHE]), hide_index=True)
    st.dataframe(pd.DataFrame([{"Bereich": A.BEREICH_TITEL[b], "Kriterium": t, "Grenzen": _grenzen(s),
                                "Erklärung": erkl} for s, b, t, _g, _y, _h, _e, erkl in A.KRITERIEN]),
                 hide_index=True, width="stretch")
    st.caption("Die Grenzen sind offen dokumentierte Faustregeln für langfristige Anlagen. Sie ersetzen keine "
               "Prüfung von Strategie, Beständen, Gebühren und Emittentenrisiko – und keine Anlageberatung.")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    st.caption("Prüft eine Anlage aus ihren echten Kursen und bewertet sie mit Ampeln – Rendite, Risiko, Effizienz, "
               "Konstanz, Erholung, Belastbarkeit und Passung zu deinem wikifolio.")
    t1, t2, t3 = st.tabs(["🔎 Prüfen", "📋 Meine Liste", "📐 Methodik"])
    with t1:
        _pruefen(h)
    with t2:
        _liste(h)
    with t3:
        _methodik()
