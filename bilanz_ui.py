"""Streamlit-Seite "📑 Bilanzauswertung" - Firmenbewertung fuer Kaufentscheidungen.

Ablauf: Dateien hochladen (Excel/CSV beliebig aufgebaut, Text-PDF, DATEV-SuSa) -> automatische Erkennung
(bilanz_import.py) -> Vorschau mit Treffer-Sicherheit, Korrektur und Bestaetigung -> Kennzahlen je Jahr, Trends,
Wertspanne und Einordnung nach Faustregeln (firmenwert.py).

DATENSCHUTZ: Es gibt auf dieser Seite KEINEN KI-Aufruf und keinen anderen Netzwerkaufruf. Hochgeladene Dateien
bleiben nur im Speicher der Sitzung, nichts wird im GitHub-State oder anderswo abgelegt. Fehler werden nur lokal
angezeigt (keine Fehlermeldung mit Inhalten nach Discord/Logs). Entscheidungshilfe, keine Beratung."""
import datetime
import hashlib
import html
import io

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import bilanz_import as I
import firmenwert as F
import ui_stil as UI

P = "bil_"
IGNORIEREN = "— ignorieren —"
CSS = """<style>
.bil-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .bil-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.bil-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px;
    padding:10px 14px; min-width:0; }
.bil-karte.pos { border-color:rgba(74,222,128,.55); } .bil-karte.neg { border-color:rgba(248,113,113,.55); }
.bil-karte .t { color:#A9ACB0; font-size:.78rem; } .bil-karte .w { font-size:1.15rem; font-weight:700; }
.bil-karte .d { color:#C9CDD2; font-size:.8rem; }
.bil-schutz { border-radius:12px; padding:8px 12px; margin:4px 0 10px; border:1px solid rgba(74,222,128,.45);
    background:rgba(74,222,128,.07); color:#D7F5E1; font-size:.85rem; }
.bil-zusammen { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 8px; font-size:.82rem; }
.bil-zusammen span { padding:3px 10px; border-radius:999px; background:rgba(255,255,255,.06);
    border:1px solid rgba(255,255,255,.10); color:#C9CDD2; white-space:nowrap; }
.bil-zusammen .ok { border-color:rgba(74,222,128,.45); color:#BBF7D0; }
.bil-zusammen .warn { border-color:rgba(251,191,36,.55); color:#FDE68A; }
.bil-zusammen .aus { color:#A9ACB0; }
</style>"""
STUFE_ICON = {"gut": "🟢", "neutral": "🟡", "kritisch": "🔴"}
DIAGRAMM_POS = ["bilanzsumme", "eigenkapital", "verbindlichkeiten", "anlagevermoegen", "umlaufvermoegen",
                "liquide_mittel", "umsatz", "ebit", "jahresueberschuss"]


def _e(x):
    return html.escape(str(x))


def _de(x, n=1):
    return "–" if x is None else f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _wert(x, einheit):
    # geschuetztes Leerzeichen: Einheit bricht auf dem Handy nicht allein in die naechste Zeile
    if x is None:
        return "–"
    if einheit == "€":
        return f"{_de(x, 0)} €"
    if einheit in ("x", "J."):
        return f"{_de(x, 1)} {einheit}"
    return f"{_de(x)} %"


def _eur(x):
    return _wert(x, "€")


# ------------------------------------------------------------------------------------------------ Beispiel
def beispiel_xlsx() -> bytes:
    """Bewusst „unordentliche“ Beispieldatei (Titelzeilen, TEUR, Veraenderungsspalte), um die Erkennung zu zeigen."""
    zeilen = [["Muster GmbH – Jahresabschlüsse (in TEUR)", None, None, None, None], [None] * 5,
              ["Position", "31.12.2024", "31.12.2023", "31.12.2022", "Veränderung %"],
              ["A. Anlagevermögen", 720, 410, 400, 75.6], ["B. Umlaufvermögen", 530, 570, 520, -7.0],
              ["I. Vorräte", 140, 120, 110, 16.7], ["II. Forderungen aus Lieferungen und Leistungen", 240, 260, 230, -7.7],
              ["IV. Kassenbestand, Guthaben bei Kreditinstituten", 150, 190, 180, -21.1],
              ["Summe Aktiva", 1250, 980, 920, 27.6], ["A. Eigenkapital", 310, 285, 240, 8.8],
              ["B. Rückstellungen", 50, 45, 40, 11.1], ["Verbindlichkeiten gegenüber Kreditinstituten", 470, 270, 300, 74.1],
              ["Kurzfristige Verbindlichkeiten", 420, 380, 340, 10.5],
              ["Langfristige Verbindlichkeiten", 470, 270, 300, 74.1],
              ["Umsatzerlöse", 2100, 1950, 1800, 7.7], ["Personalaufwand", 780, 700, 650, 11.4],
              ["Abschreibungen", 60, 35, 33, 71.4], ["EBIT", 95, 140, 130, -32.1],
              ["Zinsen und ähnliche Aufwendungen", 18, 11, 12, 63.6], ["Jahresüberschuss", 62, 98, 85, -36.7]]
    puffer = io.BytesIO()
    pd.DataFrame(zeilen).to_excel(puffer, index=False, header=False)
    return puffer.getvalue()


# ------------------------------------------------------------------------------------------------ Vorschau
def _vorschau(datei_id, e, gj):
    """Zeigt die Erkennung einer Datei als bearbeitbare Tabelle. -> (bestaetigbare Erkennung, Anzahl unsicher)."""
    namen = {k: I.NAMEN.get(k, k) for k in I.POSITIONEN}
    rueck = {v: k for k, v in namen.items()}
    perioden = list(e["perioden"])
    jahre_auswahl = list(range(datetime.date.today().year, 1989, -1))
    if perioden:
        st.caption("Spalte → Geschäftsjahr")
        sp = st.columns(min(len(perioden), 4))
        for i, p in enumerate(perioden):
            standard = p if p in jahre_auswahl else (gj - i if gj else jahre_auswahl[0])
            perioden[i] = sp[i % len(sp)].selectbox(f"Spalte {i + 1}", jahre_auswahl,
                                                    index=jahre_auswahl.index(standard),
                                                    key=f"{P}per_{datei_id}_{i}")
    df = pd.DataFrame([{"Zeile in der Datei": z["roh"],
                        "Zuordnung": namen.get(z["key"], IGNORIEREN) if z["key"] else IGNORIEREN,
                        "Sicherheit": ("✔ sicher" if z["sicherheit"] >= 0.9 else "⚠️ prüfen" if z["key"] else
                                       (z["notiz"] or "nicht erkannt")),
                        **{f"{perioden[i]}": z["werte"][i] for i in range(len(perioden))}}
                       for z in e["zeilen"]])
    if df.empty:
        st.warning("Keine Zeilen erkannt.")
        return None, 0
    n_sicher = int((df["Sicherheit"] == "✔ sicher").sum())
    n_pruefen = int((df["Sicherheit"] == "⚠️ prüfen").sum())
    n_ignoriert = len(df) - n_sicher - n_pruefen
    st.markdown(f'<div class="bil-zusammen"><span>{len(df)}&nbsp;Zeilen</span>'
                f'<span class="ok">✔&nbsp;{n_sicher}&nbsp;sicher</span>'
                + (f'<span class="warn">⚠️&nbsp;{n_pruefen}&nbsp;prüfen</span>' if n_pruefen else "")
                + (f'<span class="aus">{n_ignoriert}&nbsp;nicht zugeordnet</span>' if n_ignoriert else "")
                + '</div>', unsafe_allow_html=True)
    spalten = {"Zeile in der Datei": st.column_config.TextColumn(disabled=True, width="large", pinned=True),
               "Zuordnung": st.column_config.SelectboxColumn(options=[IGNORIEREN] + list(namen.values()),
                                                             required=True, width="medium",
                                                             help="Antippen, um die Position zu ändern"),
               "Sicherheit": st.column_config.TextColumn(disabled=True, width="small")}
    for p in perioden:          # Betraege mit Tausendertrennzeichen (Sprache des Browsers), ohne Nachkommastellen
        spalten[f"{p}"] = st.column_config.NumberColumn(f"{p} (€)", format="localized", step=1, width="small")
    neu = st.data_editor(df, hide_index=True, width="stretch", column_config=spalten, key=f"{P}ed_{datei_id}",
                         num_rows="fixed", height=min(35 * (len(df) + 1) + 3, 1100))   # ganze Liste, kein Innen-Scrollen
    unsicher = int((df["Sicherheit"] == "⚠️ prüfen").sum())
    zeilen = []
    for _, r in neu.iterrows():
        key = rueck.get(r["Zuordnung"]) if r["Zuordnung"] != IGNORIEREN else None
        werte = [None if pd.isna(r[f"{p}"]) else float(r[f"{p}"]) for p in perioden]
        zeilen.append({"roh": r["Zeile in der Datei"], "key": key, "werte": werte})
    if len(set(perioden)) < len(perioden):
        st.error("Zwei Spalten haben dasselbe Jahr – bitte korrigieren.")
        return None, unsicher
    return {"datei": e["datei"], "perioden": perioden, "zeilen": zeilen}, unsicher


def _erkennung_holen(name, daten, gj, rahmen):
    ss = st.session_state
    sig = hashlib.sha256(daten).hexdigest()[:16] + f"_{gj}_{rahmen}"
    cache = ss.setdefault(P + "erk_cache", {})
    if sig not in cache:
        try:
            cache[sig] = I.erkennen(name, daten, gj, rahmen)
        except ValueError as ex:
            cache[sig] = {"fehler": str(ex)}
        except Exception:
            cache[sig] = {"fehler": "Datei konnte nicht ausgewertet werden (Format nicht erkannt)."}
    return sig, cache[sig]


# ------------------------------------------------------------------------------------------------ Ergebnisse
def _karten(kennz, jahre):
    if not jahre:
        return
    j, vj = jahre[-1], (jahre[-2] if len(jahre) > 1 else None)
    teile = []
    for key, (name, einheit, hoeher_besser) in F.KENNZAHLEN.items():
        akt = kennz.get(key, {}).get(j)
        if akt is None:
            continue
        alt = kennz.get(key, {}).get(vj) if vj else None
        klasse, delta = "", ""
        if alt is not None:
            d = akt - alt
            if abs(d) > 1e-9:
                klasse = "pos" if (d > 0) == hoeher_besser else "neg"
            zeichen = "+" if d >= 0 else "−"
            schritt = (f"{zeichen}{_de(abs(d), 0)} €" if einheit == "€" else
                       f"{zeichen}{_de(abs(d))} Pp." if einheit == "%" else f"{zeichen}{_de(abs(d))}")
            delta = f"{schritt} · {vj}: {_wert(alt, einheit)}"
        teile.append(f'<div class="bil-karte {klasse}"><div class="t">{_e(name)} {j}</div>'
                     f'<div class="w">{_e(_wert(akt, einheit))}</div><div class="d">{_e(delta)}</div></div>')
    st.markdown('<div class="bil-raster">' + "".join(teile) + "</div>", unsafe_allow_html=True)


def _tabelle_jahre(kennz, jahre):
    zeilen = []
    for key, (name, einheit, _) in F.KENNZAHLEN.items():
        if key in kennz:
            zeilen.append({"Kennzahl": name, **{str(j): _wert(kennz[key].get(j), einheit) for j in jahre}})
    if zeilen:
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=P + "tab_kennz")


def _stil(fig, namen=None):
    try:
        fig = UI.chart_stil(fig)
    except Exception:
        pass
    if namen:
        # alle Positionsnamen zeigen (Plotly blendet auf schmalen Bildschirmen sonst jede zweite Beschriftung aus)
        fig.update_yaxes(tickmode="array", tickvals=namen, ticktext=namen, automargin=True)
    return fig


def _diagramme(jahre, wj, kennz):
    farben = ["#6B7280", "#94A3B8", "#38BDF8", "#22D3EE", "#A78BFA"]
    fig = go.Figure()
    letzte = jahre[-5:]
    for i, j in enumerate(letzte):
        fig.add_bar(name=str(j), x=["Umsatz", "EBIT", "Jahresüberschuss"],
                    y=[wj[j].get("umsatz"), wj[j].get("ebit"), wj[j].get("jahresueberschuss")],
                    marker_color=farben[len(farben) - len(letzte) + i])
    fig.update_layout(barmode="group", height=320, legend={"orientation": "h"}, separators=",.",
                      margin={"l": 10, "r": 10, "t": 30, "b": 10}, yaxis={"tickformat": ",.0f"})
    st.plotly_chart(_stil(fig), key=P + "ch_guv", config={"displayModeBar": False})
    marge = go.Figure()
    for key, farbe in (("ebit_marge_pct", "#22D3EE"), ("eigenkapitalquote_pct", "#A78BFA"),
                       ("umsatzrendite_pct", "#4ADE80")):
        d = kennz.get(key, {})
        if d:
            marge.add_scatter(x=[str(j) for j in jahre if j in d], y=[d[j] for j in jahre if j in d],
                              name=F.KENNZAHLEN[key][0], mode="lines+markers", line={"color": farbe})
    marge.update_layout(height=280, legend={"orientation": "h"}, separators=",.", yaxis={"ticksuffix": " %"},
                        margin={"l": 10, "r": 10, "t": 30, "b": 10})
    st.plotly_chart(_stil(marge), key=P + "ch_marge", config={"displayModeBar": False})
    namen = [I.NAMEN.get(k, k) for k in DIAGRAMM_POS if any(wj[j].get(k) is not None for j in jahre[-2:])]
    pos = go.Figure()
    for j, farbe in zip(jahre[-2:], ("#6B7280", "#22D3EE")[-len(jahre[-2:]):]):
        pos.add_bar(name=str(j), y=namen, orientation="h", marker_color=farbe,
                    x=[wj[j].get(k) for k in DIAGRAMM_POS if any(wj[x].get(k) is not None for x in jahre[-2:])])
    pos.update_layout(barmode="group", height=60 + 38 * len(namen), yaxis={"autorange": "reversed"},
                      xaxis={"tickformat": ",.0f"}, legend={"orientation": "h"}, separators=",.",
                      margin={"l": 10, "r": 10, "t": 30, "b": 10})
    st.plotly_chart(_stil(pos, namen), key=P + "ch_pos", config={"displayModeBar": False})


def _bewertung(jahre, wj):
    st.caption("Ergebnis ist eine **Spanne für den Eigenkapitalwert** (Kaufpreis für 100 % der Anteile, nach Abzug "
               "der Nettofinanzschulden). Alle Annahmen sind änderbar. Keine Bewertung nach IDW S1, keine Beratung.")
    sp = st.columns(2)
    mult_min = sp[0].number_input("EBIT-Multiplikator von", 0.5, 30.0, 4.0, 0.5, key=P + "m_min")
    mult_max = sp[1].number_input("bis", 0.5, 30.0, 7.0, 0.5, key=P + "m_max")
    st.caption("Kleine und mittlere Firmen werden häufig mit etwa 4- bis 8-fachem EBIT gehandelt – stark abhängig von "
               "Branche, Größe und Risiko. Aktuelle Branchenwerte (z. B. KMU-Multiples von Finance-Magazin) "
               "selbst prüfen.")
    sp = st.columns(2)
    bereinigung = sp[0].number_input("Bereinigung EBIT (€/Jahr)", -10_000_000.0, 10_000_000.0, 0.0, 5_000.0,
                                     key=P + "bereinig", help="z. B. + zu hohes Inhabergehalt, + Einmalkosten, "
                                     "− fehlendes marktübliches Geschäftsführergehalt, − ausbleibende Miete")
    kapzins = sp[1].number_input("Kapitalisierungszins (%)", 1.0, 40.0, 12.0, 0.5, key=P + "kapzins",
                                 help="Rendite, die du als Käufer verlangst. Für kleine Firmen oft 10–20 %.")
    sp = st.columns(2)
    stille = sp[0].number_input("Stille Reserven (€)", -10_000_000.0, 100_000_000.0, 0.0, 10_000.0, key=P + "stille",
                                help="z. B. Grundstück über Buchwert")
    preis = sp[1].number_input("Geforderter Kaufpreis (€, optional)", 0.0, 1_000_000_000.0, 0.0, 10_000.0,
                               key=P + "preis")
    with st.expander("✅ Checkliste: qualitative Faktoren", expanded=False):
        st.caption("Gewichte sind eine eigene Vereinfachung: gut +2 %, neutral 0, kritisch −5 %, unbekannt −1 %; "
                   "insgesamt begrenzt auf −30 % bis +15 %.")
        antworten = {}
        for key, frage, erkl in F.CHECKLISTE:
            antworten[key] = st.radio(frage, list(F.STUFEN), index=3, horizontal=True, key=P + "q_" + key, help=erkl)
    bew = F.bewerten(jahre, wj, mult_min, max(mult_min, mult_max), bereinigung, kapzins, stille, antworten,
                     preis or None)
    if "fehler" in bew:
        st.warning(bew["fehler"])
        return bew
    kacheln = []
    if "spanne" in bew:
        kacheln.append(("Wertspanne Eigenkapital", f"{_eur(bew['spanne'][0])} – {_eur(bew['spanne'][1])}"))
    if "multiplikator" in bew:
        lo, hi = bew["multiplikator"]["ek_quali"]
        kacheln.append(("Multiplikator (nach Checkliste)", f"{_eur(lo)} – {_eur(hi)}"))
    if "ertragswert" in bew:
        kacheln.append((f"Ertragswert bei {_de(kapzins)} %", _eur(bew["ertragswert"]["quali"])))
        kacheln.append(("Steuerlicher Wert (Faktor 13,75)", _eur(bew["ertragswert"]["steuerlich"])))
    if "substanzwert" in bew:
        kacheln.append(("Substanzwert (EK + stille Reserven)", _eur(bew["substanzwert"])))
    kacheln.append(("Nettofinanzschulden", _eur(bew["nettofinanzschulden"])))
    if bew.get("kaufpreis_multiple") is not None:
        kacheln.append(("Kaufpreis entspricht", f"{_de(bew['kaufpreis_multiple'])}-fachem EBIT"))
    st.markdown('<div class="bil-raster">' + "".join(
        f'<div class="bil-karte"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div></div>' for t, w in kacheln)
        + "</div>", unsafe_allow_html=True)
    basis = []
    if "ebit_basis" in bew:
        basis.append(f"bereinigtes EBIT {_eur(bew['ebit_basis'])} (Ø {bew['ebit_jahre']} Jahre)")
    if "jue_basis" in bew:
        basis.append(f"bereinigter Jahresüberschuss {_eur(bew['jue_basis'])}")
    basis.append(f"Checkliste {'+' if bew['quali_faktor'] >= 0 else '−'}{_de(abs(bew['quali_faktor']) * 100)} %")
    st.caption("Basis: " + " · ".join(basis) + ". Der steuerliche Wert (vereinfachtes Ertragswertverfahren, "
               "§ 203 BewG) liegt für kleine Firmen meist deutlich über Marktpreisen – nur als Vergleich.")
    _wertdiagramm(bew)
    for h in bew.get("hinweise", []):
        st.caption("ℹ️ " + h)
    return bew


def _wertdiagramm(bew):
    balken = []
    if "multiplikator" in bew:
        balken.append(("Multiplikator", *bew["multiplikator"]["ek_quali"]))
    if "ertragswert" in bew:
        w = bew["ertragswert"]["quali"]
        balken.append(("Ertragswert", w * 0.98, w * 1.02))
    if "substanzwert" in bew:
        s = bew["substanzwert"]
        balken.append(("Substanzwert", s * 0.98, s * 1.02))
    if not balken:
        return
    namen = [b[0] for b in balken]
    fig = go.Figure(go.Bar(y=namen, x=[b[2] - b[1] for b in balken], base=[b[1] for b in balken], orientation="h",
                           marker_color=["#22D3EE", "#A78BFA", "#94A3B8"][:len(balken)],
                           hovertemplate="%{base:,.0f} € – %{x:,.0f} €<extra></extra>"))
    if bew.get("kaufpreis"):
        fig.add_vline(x=bew["kaufpreis"], line_color="#F87171", line_dash="dash",
                      annotation_text="Kaufpreis", annotation_position="top")
    fig.update_layout(height=80 + 45 * len(balken), separators=",.", xaxis={"tickformat": ",.0f"},
                      margin={"l": 10, "r": 10, "t": 30, "b": 10}, showlegend=False)
    st.plotly_chart(_stil(fig, namen), key=P + "ch_wert", config={"displayModeBar": False})


def _bericht(stamm, jahre, kennz, kom, bew, hinweise) -> str:
    z = [f"# Firmenbewertung {stamm['firma'] or 'ohne Namen'}", "",
         f"Jahre: {', '.join(map(str, jahre))} · Branche: {stamm['branche'] or '–'}", "",
         "Erstellt lokal in der App (ohne KI). Entscheidungshilfe, keine Steuer-, Rechts- oder Anlageberatung.", "",
         "## Kennzahlen", "", "| Kennzahl | " + " | ".join(map(str, jahre)) + " |",
         "|---|" + "---|" * len(jahre)]
    for key, (name, einheit, _) in F.KENNZAHLEN.items():
        if key in kennz:
            z.append(f"| {name} | " + " | ".join(_wert(kennz[key].get(j), einheit) for j in jahre) + " |")
    z += ["", "## Einordnung", ""] + [f"- {STUFE_ICON[s]} {t}" for s, t in kom]
    if bew and "spanne" in bew:
        z += ["", "## Wertspanne", "", f"- Eigenkapitalwert: {_eur(bew['spanne'][0])} – {_eur(bew['spanne'][1])}"]
        if "ertragswert" in bew:
            z.append(f"- Ertragswert ({_de(bew['ertragswert']['kapzins_pct'])} %): {_eur(bew['ertragswert']['quali'])}")
        if "substanzwert" in bew:
            z.append(f"- Substanzwert: {_eur(bew['substanzwert'])}")
    if hinweise:
        z += ["", "## Prüfhinweise", ""] + [f"- {h}" for h in hinweise]
    return "\n".join(z).replace(" ", " ") + "\n"


# ------------------------------------------------------------------------------------------------ Seite
def seite(h=None):
    """h wird nicht mehr benoetigt (kein KI-Aufruf); bleibt fuer die Einbindung in app.py kompatibel."""
    ss = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 📑 Bilanzauswertung & Firmenbewertung")
    st.markdown('<div class="bil-schutz">🔒 <b>Datenschutz:</b> Alles wird nur in dieser Sitzung berechnet. '
                "Es werden <b>keine Daten an KI-Dienste</b> oder andere externe Dienste gesendet und nichts "
                "gespeichert – nach dem Schließen oder Neuladen sind die Daten weg.</div>", unsafe_allow_html=True)

    with st.expander("❓ So funktioniert's"):
        st.markdown("1. **Dateien hochladen** – auch mehrere (z. B. ein Jahresabschluss pro Jahr):\n"
                    "   - Excel/CSV in beliebigem Aufbau (Titelzeilen, Jahresspalten, TEUR werden erkannt)\n"
                    "   - Jahresabschluss als **Text-PDF** (z. B. aus dem Unternehmensregister; gescannte PDFs nicht)\n"
                    "   - **DATEV Summen- und Saldenliste** (SKR03 oder SKR04)\n"
                    "2. **Vorschau prüfen**: Zuordnung und Werte lassen sich korrigieren; ⚠️ = bitte prüfen.\n"
                    "3. **Übernehmen** – erst dann wird gerechnet: Kennzahlen je Jahr, Entwicklung, Wertspanne, "
                    "Einordnung.")

    jahre_liste = list(range(datetime.date.today().year, 1999, -1))
    sp = st.columns([3, 2])
    firma = sp[0].text_input("Unternehmen", key=P + "firma", placeholder="Muster GmbH")
    gj = sp[1].selectbox("Letztes Geschäftsjahr", jahre_liste, index=1, key=P + "jahr",
                         help="Wird nur genutzt, wenn eine Datei keine Jahreszahlen enthält.")
    branche = st.text_input("Branche (optional)", key=P + "branche")

    dateien = st.file_uploader("Jahresabschlüsse hochladen", type=["xlsx", "xls", "csv", "pdf"],
                               accept_multiple_files=True, key=P + "dateien")
    quellen = [(d.name, d.getvalue()) for d in (dateien or [])]
    if not quellen:
        if st.button("Mit Beispieldaten ausprobieren", key=P + "beispiel", icon=":material/science:"):
            ss[P + "beispiel_an"] = True
        if not ss.get(P + "beispiel_an"):
            return
        quellen = [("Beispiel_Muster_GmbH.xlsx", beispiel_xlsx())]
        st.caption("Beispieldaten (erfundene Muster GmbH) – eigene Datei hochladen, um sie zu ersetzen.")
    else:
        ss[P + "beispiel_an"] = False

    st.markdown("#### 1 · Erkennung prüfen")
    bestaetigbar, offen, sigs = [], 0, []
    for name, daten in quellen:
        rahmen = None
        sig, e = _erkennung_holen(name, daten, gj, None)
        if e.get("format") == "susa":
            rahmen = st.radio(f"Kontenrahmen für {name}", ["SKR03", "SKR04"], horizontal=True,
                              index=["SKR03", "SKR04"].index(e.get("rahmen") or "SKR03"), key=P + "rahmen_" + sig)
            if rahmen != e.get("rahmen"):
                sig, e = _erkennung_holen(name, daten, gj, rahmen)
        sigs.append(sig)
        if "fehler" in e:
            st.error(f"{name}: {e['fehler']}")
            continue
        n_ok = sum(1 for z in e["zeilen"] if z["key"])
        fmt = {"tabelle": "Tabelle", "pdf": "PDF", "susa": "DATEV-SuSa"}[e["format"]]
        with st.expander(f"📄 {name} · {fmt} · {n_ok} Positionen erkannt", expanded=len(quellen) == 1):
            for x in e["hinweise"]:
                st.caption("ℹ️ " + x)
            erk, unsicher = _vorschau(sig, e, gj)
            offen += unsicher
            if erk:
                bestaetigbar.append(erk)
    if not bestaetigbar:
        return
    if offen:
        st.info(f"{offen} Zuordnung(en) mit ⚠️ – bitte kurz prüfen, dann übernehmen.")
    aktuell = repr([(b["perioden"], [(z["key"], z["werte"]) for z in b["zeilen"]]) for b in bestaetigbar])
    if st.button("Zuordnung übernehmen und auswerten", type="primary", key=P + "ok", icon=":material/check:"):
        ss[P + "bestaetigt"] = aktuell
    if ss.get(P + "bestaetigt") != aktuell:
        if ss.get(P + "bestaetigt"):
            st.warning("Die Vorschau wurde geändert – bitte erneut übernehmen.")
        return

    werte, h_merge = I.zusammenfuehren(bestaetigbar)
    jahre, wj, kennz, h_erg = F.kennzahlen_je_jahr(werte)
    if not jahre or not kennz:
        st.warning("Keine Kennzahlen berechenbar – bitte die Zuordnung prüfen.")
        return
    hinweise = h_merge + h_erg + F.pruefhinweise(jahre, wj)
    tr = F.trends(jahre, wj, kennz)

    st.markdown("#### 2 · Auswertung")
    if hinweise:
        with st.expander(f"⚠️ {len(hinweise)} Prüfhinweise", expanded=False):
            st.markdown("\n".join(f"- {_e(x)}" for x in hinweise))
    tabs = st.tabs(["Kennzahlen", "Entwicklung", "Unternehmenswert", "Einordnung"])
    with tabs[0]:
        _karten(kennz, jahre)
        if len(jahre) > 1:
            _tabelle_jahre(kennz, jahre)
    with tabs[1]:
        if len(jahre) < 2:
            st.info("Für die Entwicklung mindestens zwei Jahre hochladen.")
        if tr.get("umsatz_cagr_pct") is not None:
            a, b = tr["umsatz_spanne"]
            st.markdown(f"**Umsatzwachstum {a}–{b}:** {_de(tr['umsatz_cagr_pct'])} % pro Jahr")
        _diagramme(jahre, wj, kennz)
    with tabs[2]:
        bew = _bewertung(jahre, wj)
    kom = F.kommentar(jahre, wj, kennz, tr, bew)
    with tabs[3]:
        st.caption("Einordnung nach festen Faustregeln aus der Kreditpraxis (keine Norm, kein KI-Text).")
        for stufe, text in kom:
            st.markdown(f"{STUFE_ICON[stufe]} {_e(text)}")
        stamm = {"firma": firma.strip(), "branche": branche.strip()}
        st.download_button("Bericht herunterladen (.md)", _bericht(stamm, jahre, kennz, kom, bew, hinweise),
                           file_name=f"Firmenbewertung_{jahre[-1]}.md", mime="text/markdown", key=P + "dl_bericht",
                           icon=":material/download:")
