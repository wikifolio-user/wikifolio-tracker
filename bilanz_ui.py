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

import bilanz_board as BRD
import bilanz_bot as BOT
import bilanz_import as I
import bilanz_pdf as PDF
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
.bil-dtitel { font-weight:700; font-size:.95rem; color:#F4F6FA; margin:8px 0 -4px; }
.bil-tab-rahmen { overflow-x:auto; margin:4px 0 10px; border-radius:14px; border:1px solid rgba(255,255,255,.10);
    background:rgba(255,255,255,.025); }
.bil-tab { width:100% !important; display:table !important; margin:0 !important; border-collapse:collapse; font-size:.9rem; font-variant-numeric:tabular-nums; }
.bil-tab th { position:sticky; top:0; background:#1B2230; color:#F4F6FA; font-weight:700; font-size:.82rem;
    letter-spacing:.02em; text-transform:uppercase; padding:10px 12px; text-align:left;
    border-bottom:2px solid rgba(124,156,255,.55); white-space:nowrap; }
.bil-tab td { padding:8px 12px; border-bottom:1px solid rgba(255,255,255,.06); color:#E3E6EB; vertical-align:middle; }
.bil-tab .z { text-align:right; white-space:nowrap; }
.bil-tab td.pos { min-width:190px; } .bil-tab .pos-in { display:flex; gap:10px; align-items:center; }
.bil-tab .n { font-weight:600; } .bil-tab .roh { color:#8F96A3; font-size:.75rem; margin-top:1px; }
.bil-tab tr.abschnitt td { background:rgba(124,156,255,.10); color:#C9D6FF; font-weight:700; font-size:.78rem;
    letter-spacing:.06em; text-transform:uppercase; padding:7px 12px; }
.bil-tab tr.abschnitt.aus td { background:rgba(255,255,255,.04); color:#A9ACB0; text-transform:none; letter-spacing:0; }
.bil-tab tr.kern td { background:rgba(124,156,255,.06); } .bil-tab tr.kern .n, .bil-tab tr.kern .z { font-weight:800; color:#FFFFFF; }
.bil-tab tr.ignoriert td { color:#8F96A3; } .bil-tab tr.ignoriert .n { font-weight:400; font-style:italic; }
.bil-tab .st { flex:0 0 auto; width:22px; text-align:center; } .bil-tab .st.ok { color:#4ADE80; }
.bil-tab .st.aus { color:#6B7280; }
.bil-tab .auf { color:#4ADE80; } .bil-tab .ab { color:#F87171; } .bil-tab .gleich { color:#A9ACB0; }
.bil-tab .d { font-size:.8rem; }
@media (max-width: 760px) { .bil-tab { font-size:.82rem; } .bil-tab td, .bil-tab th { padding:7px 8px; }
    .bil-tab td.pos { min-width:150px; } .bil-tab .pos-in { gap:6px; }
    .bil-tab td.pos, .bil-tab th:first-child { position:sticky; left:0; z-index:1; background:#141A24; }
    .bil-tab tr.kern td.pos { background:#1A2130; } }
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
# Gliederung der Uebersicht: Abschnitt -> Positionen (Reihenfolge wie im Abschluss); Kernzeilen hervorgehoben
ABSCHNITTE = [("Aktiva", ["anlagevermoegen", "umlaufvermoegen", "vorraete", "forderungen", "liquide_mittel",
                          "bilanzsumme"]),
              ("Passiva", ["eigenkapital", "rueckstellungen", "verbindlichkeiten", "verbindlichkeiten_kurzfristig",
                           "verbindlichkeiten_langfristig", "bankverbindlichkeiten"]),
              ("Gewinn- und Verlustrechnung", ["umsatz", "personalaufwand", "ebitda", "abschreibungen", "ebit",
                                               "zinsaufwand", "steuern", "jahresueberschuss"])]
KERNZEILEN = {"bilanzsumme", "eigenkapital", "umsatz", "ebit", "jahresueberschuss"}


def _status(sicherheit, key):
    return "ok" if key and sicherheit >= 0.9 else "pruefen" if key else "aus"


def uebersicht_html(zeilen, perioden):
    """Lesbare Uebersicht der Zuordnung: je Abschnitt (Aktiva, Passiva, GuV) die Positionen mit Betraegen je Jahr
    und Veraenderung zum Vorjahr; Kernzeilen hervorgehoben, Originalzeile klein darunter, nicht Zugeordnetes am
    Ende. zeilen: [{"roh", "key", "werte", "status"}]."""
    namen = I.NAMEN
    reihen = []

    def zelle_betrag(w):
        return f'<td class="z">{_e(_eur(w)) if w is not None else "–"}</td>'

    def zeile(z, klasse=""):
        werte = list(z["werte"]) + [None] * (len(perioden) - len(z["werte"]))
        delta = ""
        if len(werte) > 1 and werte[0] is not None and werte[1] not in (None, 0):
            d = (werte[0] / werte[1] - 1) * 100
            delta = (f'<span class="{"auf" if d > 0.05 else "ab" if d < -0.05 else "gleich"}">'
                     f'{"▲" if d > 0.05 else "▼" if d < -0.05 else "■"}&nbsp;{_de(d)}&nbsp;%</span>')
        status = {"ok": '<span class="st ok" title="sicher erkannt">✔</span>',
                  "pruefen": '<span class="st warn" title="bitte prüfen">⚠️</span>',
                  "aus": '<span class="st aus" title="nicht zugeordnet">–</span>'}[z["status"]]
        titel = namen.get(z["key"], z["key"]) if z["key"] else "nicht zugeordnet"
        roh = f'<div class="roh">{_e(z["roh"])}</div>' if str(z["roh"]).strip() != titel else ""
        return (f'<tr class="{klasse}"><td class="pos"><div class="pos-in">{status}<div><div class="n">{_e(titel)}</div>{roh}</div></div></td>'
                + "".join(zelle_betrag(w) for w in werte[:len(perioden)]) + f'<td class="z d">{delta}</td></tr>')

    benutzt = set()
    for titel, keys in ABSCHNITTE:
        teil = [z for k in keys for z in zeilen if z["key"] == k]
        if not teil:
            continue
        benutzt.update(id(z) for z in teil)
        reihen.append(f'<tr class="abschnitt"><td colspan="{len(perioden) + 2}">{_e(titel)}</td></tr>')
        reihen += [zeile(z, "kern" if z["key"] in KERNZEILEN else "") for z in teil]
    rest = [z for z in zeilen if id(z) not in benutzt]
    if rest:
        reihen.append(f'<tr class="abschnitt aus"><td colspan="{len(perioden) + 2}">Nicht zugeordnet '
                      f'(fließt nicht in die Auswertung ein)</td></tr>')
        reihen += [zeile(z, "ignoriert") for z in rest]
    kopf = ("<tr><th>Position</th>" + "".join(f'<th class="z">{_e(p)}</th>' for p in perioden)
            + f'<th class="z">{"Δ " + _e(perioden[0]) if len(perioden) > 1 else ""}</th></tr>')
    return (f'<div class="bil-tab-rahmen"><table class="bil-tab"><thead>{kopf}</thead>'
            f'<tbody>{"".join(reihen)}</tbody></table></div>')


def _vorschau(datei_id, e, gj):
    """Erkennung einer Datei: lesbare Uebersicht (HTML) und darunter - per Schalter - die bearbeitbare Tabelle
    fuer Zuordnung und Jahre. Aenderungen bleiben erhalten, auch wenn der Schalter wieder aus ist.
    -> (bestaetigbare Erkennung, Anzahl unsicher)."""
    ss = st.session_state
    namen = {k: I.NAMEN.get(k, k) for k in I.POSITIONEN}
    rueck = {v: k for k, v in namen.items()}
    status = [_status(z["sicherheit"], z["key"]) for z in e["zeilen"]]
    if not e["zeilen"]:
        st.warning("Keine Zeilen erkannt.")
        return None, 0
    n_sicher, n_pruefen = status.count("ok"), status.count("pruefen")
    n_ignoriert = status.count("aus")
    st.markdown(f'<div class="bil-zusammen"><span>{len(status)}&nbsp;Zeilen</span>'
                f'<span class="ok">✔&nbsp;{n_sicher}&nbsp;sicher</span>'
                + (f'<span class="warn">⚠️&nbsp;{n_pruefen}&nbsp;prüfen</span>' if n_pruefen else "")
                + (f'<span class="aus">{n_ignoriert}&nbsp;nicht zugeordnet</span>' if n_ignoriert else "")
                + '</div>', unsafe_allow_html=True)
    platz = st.empty()                                  # Uebersicht oben, gefuellt nach der Bearbeitung
    speicher = P + "korr_" + datei_id                   # letzte Bearbeitung (Zuordnung, Jahre)
    bearbeiten = st.toggle("✏️ Zuordnung oder Jahre ändern", value=bool(n_pruefen), key=P + "bearb_" + datei_id)
    if bearbeiten:
        erk = _editor(datei_id, e, gj, namen, rueck, status, ss.get(speicher))
        if erk is None:
            return None, n_pruefen
        ss[speicher] = erk
    erk = ss.get(speicher) or {"datei": e["datei"], "perioden": list(e["perioden"]),
                               "zeilen": [{"roh": z["roh"], "key": z["key"], "werte": list(z["werte"])}
                                          for z in e["zeilen"]]}
    anzeigen = [{**z, "status": ("ok" if z["key"] == o["key"] and s == "ok" else
                                 "aus" if not z["key"] else "pruefen" if z["key"] == o["key"] else "ok")}
                for z, o, s in zip(erk["zeilen"], e["zeilen"], status)]
    platz.markdown(uebersicht_html(anzeigen, erk["perioden"]), unsafe_allow_html=True)
    return erk, n_pruefen


def _editor(datei_id, e, gj, namen, rueck, status, vorher=None):
    """Bearbeitbare Tabelle (Zuordnung je Zeile) und Jahr je Spalte; startet mit der letzten Bearbeitung (vorher),
    falls der Schalter zwischendurch aus war. -> Erkennung oder None (Jahre doppelt)."""
    perioden = list((vorher or e)["perioden"])
    keys = [z["key"] for z in (vorher or e)["zeilen"]]
    jahre_auswahl = list(range(datetime.date.today().year, 1989, -1))
    if perioden:
        st.caption("Spalte → Geschäftsjahr")
        sp = st.columns(min(len(perioden), 4))
        for i, p in enumerate(perioden):
            standard = p if p in jahre_auswahl else (gj - i if gj else jahre_auswahl[0])
            perioden[i] = sp[i % len(sp)].selectbox(f"Spalte {i + 1}", jahre_auswahl,
                                                    index=jahre_auswahl.index(standard),
                                                    key=f"{P}per_{datei_id}_{i}")
    text = {"ok": "✔ sicher", "pruefen": "⚠️ prüfen"}
    df = pd.DataFrame([{"Zeile in der Datei": z["roh"],
                        "Zuordnung": namen.get(k, IGNORIEREN) if k else IGNORIEREN,
                        "Sicherheit": text.get(s) or z["notiz"] or "nicht erkannt",
                        **{f"{perioden[i]}": z["werte"][i] for i in range(len(perioden))}}
                       for z, s, k in zip(e["zeilen"], status, keys)])
    spalten = {"Zeile in der Datei": st.column_config.TextColumn(disabled=True, width="large", pinned=True),
               "Zuordnung": st.column_config.SelectboxColumn(options=[IGNORIEREN] + list(namen.values()),
                                                             required=True, width="medium",
                                                             help="Antippen, um die Position zu ändern"),
               "Sicherheit": st.column_config.TextColumn(disabled=True, width="small")}
    for p in perioden:          # Betraege mit Tausendertrennzeichen (Sprache des Browsers), ohne Nachkommastellen
        spalten[f"{p}"] = st.column_config.NumberColumn(f"{p} (€)", format="localized", step=1, width="small")
    neu = st.data_editor(df, hide_index=True, width="stretch", column_config=spalten, key=f"{P}ed_{datei_id}",
                         num_rows="fixed", height=min(35 * (len(df) + 1) + 3, 1100))   # ganze Liste, kein Innen-Scrollen
    if len(set(perioden)) < len(perioden):
        st.error("Zwei Spalten haben dasselbe Jahr – bitte korrigieren.")
        return None
    zeilen = []
    for _, r in neu.iterrows():
        key = rueck.get(r["Zuordnung"]) if r["Zuordnung"] != IGNORIEREN else None
        werte = [None if pd.isna(r[f"{p}"]) else float(r[f"{p}"]) for p in perioden]
        zeilen.append({"roh": r["Zeile in der Datei"], "key": key, "werte": werte})
    return {"datei": e["datei"], "perioden": perioden, "zeilen": zeilen}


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


def _kurz(x):
    """Betrag kurz fuer Diagramm-Beschriftungen: 2,10 Mio. € · 95 Tsd. € · 800 €."""
    if x is None:
        return ""
    a = abs(x)
    if a >= 1e6:
        return f"{_de(x / 1e6, 2)}\u00a0Mio.\u00a0€"
    if a >= 1e3:
        return f"{_de(x / 1e3, 0)}\u00a0Tsd.\u00a0€"
    return f"{_de(x, 0)}\u00a0€"


def _veraenderung(werte):
    """(erster, letzter) -> Text "▲ 8,0 % p. a." bzw. Veraenderung zum Vorjahr; None ohne Basis."""
    w = [v for v in werte if v is not None]
    if len(w) < 2 or not w[0] or (w[0] < 0) != (w[-1] < 0):
        return None
    n = len(w) - 1
    pa = ((w[-1] / w[0]) ** (1 / n) - 1) * 100 if w[0] > 0 and w[-1] > 0 else (w[-1] / w[0] - 1) * 100 / n
    return pa


def _mini_balken(titel, jahre, werte, key):
    """Ein Wert ueber die Jahre: eigene Skala, Betrag ueber jedem Balken, letztes Jahr hervorgehoben,
    Wachstum p. a. im Titel."""
    pa = _veraenderung(werte)
    farbe_pa = "#4ADE80" if (pa or 0) > 0 else "#F87171" if (pa or 0) < 0 else "#A9ACB0"
    zusatz = (f' <span style="color:{farbe_pa};font-weight:600">{"▲" if pa > 0 else "▼" if pa < 0 else "■"}'
              f'&nbsp;{_de(pa)}&nbsp;% p.&nbsp;a.</span>' if pa is not None else "")
    st.markdown(f'<div class="bil-dtitel">{_e(titel)}{zusatz}</div>', unsafe_allow_html=True)
    farben = ["#F87171" if (w or 0) < 0 else ("#7C9CFF" if i == len(werte) - 1 else "#3B4A6B")
              for i, w in enumerate(werte)]
    fig = go.Figure(go.Bar(x=[str(j) for j in jahre], y=werte, marker_color=farben, text=[_kurz(w) for w in werte],
                           textposition="outside", cliponaxis=False, textfont={"size": 13, "color": "#F4F6FA"},
                           hovertemplate="%{x}: %{text}<extra></extra>"))
    hoch = max([abs(w) for w in werte if w is not None] or [1])
    fig.update_layout(height=230, showlegend=False, separators=",.", bargap=0.35,
                      margin={"l": 4, "r": 4, "t": 26, "b": 4},
                      xaxis={"type": "category", "tickfont": {"size": 13}},
                      yaxis={"visible": False, "range": [min(0, min([w or 0 for w in werte]) * 1.25), hoch * 1.25]})
    st.plotly_chart(_stil(fig), key=key, config={"displayModeBar": False, "staticPlot": False})


def _mini_linie(titel, jahre, d, farbe, key):
    """Eine Kennzahl in % ueber die Jahre: Wert an jedem Punkt, Jahre als feste Kategorien (keine 2.022,5)."""
    js = [j for j in jahre if j in d]
    if not js:
        return
    werte = [d[j] for j in js]
    delta = werte[-1] - werte[0] if len(werte) > 1 else None
    zusatz = (f' <span style="color:{"#4ADE80" if delta > 0 else "#F87171" if delta < 0 else "#A9ACB0"};'
              f'font-weight:600">{"+" if delta > 0 else ""}{_de(delta)}&nbsp;Pkt.</span>' if delta is not None else "")
    st.markdown(f'<div class="bil-dtitel">{_e(titel)}{zusatz}</div>', unsafe_allow_html=True)
    fig = go.Figure(go.Scatter(x=[str(j) for j in js], y=werte, mode="lines+markers+text",
                               text=[f"{_de(w)}\u00a0%" for w in werte], textposition="top center",
                               textfont={"size": 13, "color": "#F4F6FA"}, cliponaxis=False,
                               line={"color": farbe, "width": 3}, marker={"size": 9, "color": farbe},
                               hovertemplate="%{x}: %{text}<extra></extra>"))
    lo, hi = min(werte), max(werte)
    rand = max((hi - lo) * 0.6, abs(hi) * 0.25, 1)
    fig.update_layout(height=200, showlegend=False, separators=",.", margin={"l": 4, "r": 4, "t": 26, "b": 4},
                      xaxis={"type": "category", "tickfont": {"size": 13}},
                      yaxis={"visible": False, "range": [lo - rand, hi + rand]})
    st.plotly_chart(_stil(fig), key=key, config={"displayModeBar": False})


def _drei_spalten():
    """Drei Diagramme nebeneinander - am Handy untereinander (sonst unlesbar schmal)."""
    try:
        handy = UI.ist_smartphone()
    except Exception:
        handy = False
    return [st.container() for _ in range(3)] if handy else st.columns(3)


def _diagramme(jahre, wj, kennz):
    letzte = jahre[-5:]
    st.markdown("##### Ergebnis")
    sp = _drei_spalten()
    for spalte, (k, titel) in zip(sp, (("umsatz", "Umsatz"), ("ebit", "EBIT"),
                                       ("jahresueberschuss", "Jahresüberschuss"))):
        with spalte:
            _mini_balken(titel, letzte, [wj[j].get(k) for j in letzte], P + "ch_" + k)
    st.markdown("##### Rentabilität und Stabilität")
    sp = _drei_spalten()
    for spalte, (key, farbe) in zip(sp, (("ebit_marge_pct", "#22D3EE"), ("umsatzrendite_pct", "#4ADE80"),
                                         ("eigenkapitalquote_pct", "#A78BFA"))):
        with spalte:
            _mini_linie(F.KENNZAHLEN[key][0], letzte, kennz.get(key, {}), farbe, P + "ch_" + key)
    st.markdown("##### Bilanz und GuV im Vergleich")
    namen = [I.NAMEN.get(k, k) for k in DIAGRAMM_POS if any(wj[j].get(k) is not None for j in jahre[-2:])]
    pos = go.Figure()
    for j, farbe in zip(jahre[-2:], ("#3B4A6B", "#7C9CFF")[-len(jahre[-2:]):]):
        xs = [wj[j].get(k) for k in DIAGRAMM_POS if any(wj[x].get(k) is not None for x in jahre[-2:])]
        pos.add_bar(name=str(j), y=namen, orientation="h", marker_color=farbe, x=xs, text=[_kurz(x) for x in xs],
                    textposition="outside", cliponaxis=False, textfont={"size": 11},
                    hovertemplate="%{y} " + str(j) + ": %{text}<extra></extra>")
    alle = [wj[j].get(k) or 0 for j in jahre[-2:] for k in DIAGRAMM_POS]
    hoch, tief = max(alle + [1]), min(alle + [0])
    pos.update_layout(barmode="group", height=80 + 46 * len(namen), yaxis={"autorange": "reversed"},
                      xaxis={"visible": False, "range": [tief * 1.35, hoch * 1.35]},
                      legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0}, separators=",.",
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
    # fuer das Board-PDF: Eingaben und Checkliste mitgeben (nur in dieser Sitzung)
    bew["annahmen"] = {"mult_min": mult_min, "mult_max": max(mult_min, mult_max), "bereinigung": bereinigung,
                       "kapzins": kapzins, "stille_reserven": stille}
    bew["quali_antworten"] = antworten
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


# ------------------------------------------------------------------------------------------------ Board-Übersicht
BOARD_CSS = """<style>
.brd-kopf { display:flex; flex-wrap:wrap; gap:14px 24px; align-items:center; justify-content:space-between;
    padding:18px 22px; margin:4px 0 14px; border-radius:18px; border:1px solid rgba(124,156,255,.28);
    background:linear-gradient(135deg, rgba(124,156,255,.16), rgba(94,234,212,.06) 60%, rgba(255,255,255,.02)); }
.brd-kopf .eyebrow { color:#9FB3FF; font-size:.72rem; font-weight:700; letter-spacing:.14em; text-transform:uppercase; }
.brd-kopf .firma { color:#FFFFFF; font-size:1.55rem; font-weight:800; line-height:1.2; margin:2px 0; }
.brd-kopf .sub { color:#A9B1C4; font-size:.85rem; }
.brd-urteil { display:flex; align-items:center; gap:12px; padding:10px 16px; border-radius:14px;
    background:rgba(0,0,0,.22); border:1px solid rgba(255,255,255,.10); max-width:460px; }
.brd-urteil .dot { width:16px; height:16px; border-radius:50%; flex:0 0 auto; box-shadow:0 0 14px currentColor; }
.brd-urteil .titel { color:#FFFFFF; font-weight:800; font-size:1.05rem; }
.brd-urteil .satz { color:#C9CDD2; font-size:.82rem; }
.brd-urteil .zahl { color:#A9B1C4; font-size:.78rem; margin-top:2px; }
.brd-kpis { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; margin:0 0 16px; }
@media (max-width: 760px) { .brd-kpis { grid-template-columns:repeat(2, minmax(0,1fr)); gap:8px; }
    .brd-kopf { padding:14px 16px; } .brd-kopf .firma { font-size:1.25rem; } }
.brd-kpi { position:relative; padding:12px 14px 8px; border-radius:16px; background:rgba(255,255,255,.035);
    border:1px solid rgba(255,255,255,.08); min-width:0; overflow:hidden; }
.brd-kpi::before { content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--a); }
.brd-kpi .t { display:flex; justify-content:space-between; gap:6px; color:#A9B1C4; font-size:.76rem;
    font-weight:600; letter-spacing:.03em; text-transform:uppercase; }
.brd-kpi .w { color:#FFFFFF; font-size:1.45rem; font-weight:800; margin-top:4px; font-variant-numeric:tabular-nums;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.brd-kpi .d { display:inline-block; margin-top:3px; padding:1px 8px; border-radius:999px; font-size:.74rem;
    font-weight:700; background:rgba(255,255,255,.06); color:#C9CDD2; }
.brd-kpi .d.gut { background:rgba(74,222,128,.14); color:#86EFAC; } .brd-kpi .d.schlecht { background:rgba(248,113,113,.14); color:#FCA5A5; }
.brd-kpi .vj { color:#8F96A3; font-size:.72rem; margin-left:6px; }
.brd-kpi svg { display:block; width:100%; height:34px; margin-top:6px; }
@media (max-width: 760px) { .brd-kpi .w { font-size:1.15rem; } .brd-kpi .vj { display:block; margin:2px 0 0; }
    .brd-kpi .t span:last-child { display:none; } .brd-kpi .t { font-size:.68rem; }
    .brd-matrix { font-size:.76rem; } .brd-matrix td, .brd-matrix th { padding:5px 4px; } .brd-matrix .z { gap:4px; } }
.brd-titel { color:#F4F6FA; font-weight:800; font-size:1rem; margin:10px 0 2px; }
.brd-titel span { color:#8F96A3; font-weight:500; font-size:.8rem; margin-left:6px; }
.brd-matrix { width:100%; border-collapse:collapse; font-size:.86rem; font-variant-numeric:tabular-nums; }
.brd-matrix th { color:#A9B1C4; font-size:.74rem; font-weight:700; text-transform:uppercase; letter-spacing:.05em;
    text-align:right; padding:6px 8px; border-bottom:1px solid rgba(124,156,255,.45); }
.brd-matrix th:first-child { text-align:left; }
.brd-matrix td { padding:6px 8px; border-bottom:1px solid rgba(255,255,255,.06); color:#E3E6EB; text-align:right; white-space:nowrap; }
.brd-matrix td:first-child { text-align:left; white-space:normal; color:#C9CDD2; }
.brd-matrix .z { display:inline-flex; align-items:center; gap:6px; }
.brd-matrix .p { width:9px; height:9px; border-radius:50%; display:inline-block; }
.brd-liste { border-radius:16px; padding:12px 14px; margin:6px 0; border:1px solid rgba(255,255,255,.08);
    background:rgba(255,255,255,.03); }
.brd-liste.plus { border-color:rgba(74,222,128,.35); } .brd-liste.minus { border-color:rgba(248,113,113,.35); }
.brd-liste .k { font-weight:800; font-size:.9rem; margin-bottom:6px; }
.brd-liste.plus .k { color:#86EFAC; } .brd-liste.minus .k { color:#FCA5A5; }
.brd-liste ol { margin:0; padding-left:20px; color:#E3E6EB; font-size:.86rem; } .brd-liste li { margin:3px 0; }
</style>"""
STUFE_FARBE = {"gut": "#4ADE80", "neutral": "#FBBF24", "kritisch": "#F87171", None: "#6B7280"}


def _sparkline(reihe, farbe):
    """Kleiner Verlauf als Inline-SVG (keine Achsen); bei < 2 Punkten leer."""
    if len(reihe) < 2:
        return ""
    w = [v for _, v in reihe]
    lo, hi = min(w), max(w)
    spanne = (hi - lo) or 1.0
    pkt = [(i / (len(w) - 1) * 100, 30 - (v - lo) / spanne * 26) for i, v in enumerate(w)]
    linie = " ".join(f"{x:.1f},{y:.1f}" for x, y in pkt)
    flaeche = f"0,34 {linie} 100,34"
    x, y = pkt[-1]
    return (f'<svg viewBox="0 0 100 34" preserveAspectRatio="none"><polygon points="{flaeche}" fill="{farbe}" '
            f'fill-opacity=".12"/><polyline points="{linie}" fill="none" stroke="{farbe}" stroke-width="2" '
            f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/><circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" '
            f'fill="{farbe}" vector-effect="non-scaling-stroke"/></svg>')


def _kpi_delta(k):
    if k["delta"] is None:
        return ""
    d, e = k["delta"], k["einheit"]
    vz = "+" if d >= 0 else "−"
    if e == "€":
        txt = f"{vz}{_de(abs(k['delta_rel']))} %" if k["delta_rel"] is not None else f"{vz}{_kurz(abs(d))}"
    elif e == "%":
        txt = f"{vz}{_de(abs(d))} Pp."
    else:
        txt = f"{vz}{_de(abs(d))} {e}"
    klasse = "" if k["besser"] is None else "gut" if k["besser"] else "schlecht"
    pfeil = "▲" if d > 0 else "▼" if d < 0 else "■"
    return (f'<span class="d {klasse}">{pfeil} {_e(txt)}</span>'
            f'<span class="vj">ggü. {k["vorjahr"]}: {_e(_kpi_wert(k["alt"], e))}</span>')


def _kpi_wert(x, einheit):
    return _kurz(x) if einheit == "€" else _wert(x, einheit)


def _pdf_erstellen(firma, branche, jahre, wj, kennz, kom, bew, hinweise, tr):
    try:
        return PDF.bericht(firma, branche, jahre, wj, kennz, kom, bew, hinweise, tr,
                           quali=(bew or {}).get("quali_antworten"), annahmen=(bew or {}).get("annahmen"))
    except Exception:                      # kein Traceback anzeigen/melden: koennte Firmendaten enthalten
        return None


def _pdf_knopf(pdf, firma, jahr, key):
    if not pdf:
        st.warning("Der PDF-Bericht konnte nicht erstellt werden.")
        return
    st.download_button("Board-Bericht als PDF", pdf, file_name=PDF.dateiname(firma, jahr),
                       mime="application/pdf", key=key, icon=":material/picture_as_pdf:", type="primary")


def _board(firma, branche, jahre, wj, kennz, kom, bew, pdf=None):
    st.markdown(BOARD_CSS, unsafe_allow_html=True)
    stufe, titel, satz = BRD.urteil(jahre, wj, kom)
    n = BRD.ampel_zaehler(kom)
    zeitraum = f"{jahre[0]}–{jahre[-1]}" if len(jahre) > 1 else str(jahre[-1])
    st.markdown(
        f'<div class="brd-kopf"><div><div class="eyebrow">Board-Übersicht · Firmenbewertung</div>'
        f'<div class="firma">{_e(firma or "Unternehmen")}</div><div class="sub">Geschäftsjahre {zeitraum}'
        f'{" · " + _e(branche) if branche else ""} · Stand {jahre[-1]}</div></div>'
        f'<div class="brd-urteil"><span class="dot" style="background:{STUFE_FARBE[stufe]};color:{STUFE_FARBE[stufe]}">'
        f'</span><div><div class="titel">Gesamtbild: {titel}</div><div class="satz">{_e(satz)}</div>'
        f'<div class="zahl">🟢 {n["gut"]} · 🟡 {n["neutral"]} · 🔴 {n["kritisch"]} Faustregeln</div></div></div></div>',
        unsafe_allow_html=True)

    teile = []
    for k in BRD.kpis(jahre, wj, kennz):
        farbe = STUFE_FARBE[k["stufe"]]
        teile.append(f'<div class="brd-kpi" style="--a:{farbe}"><div class="t"><span>{_e(k["name"])}</span>'
                     f'<span>{k["jahr"]}</span></div><div class="w">{_e(_kpi_wert(k["wert"], k["einheit"]))}</div>'
                     f'{_kpi_delta(k)}{_sparkline(k["reihe"], farbe)}</div>')
    st.markdown('<div class="brd-kpis">' + "".join(teile) + "</div>", unsafe_allow_html=True)

    links, rechts = _zwei_spalten()
    with links:
        st.markdown('<div class="brd-titel">Wertkorridor<span>Eigenkapitalwert, Einstellungen im Tab '
                    'Unternehmenswert</span></div>', unsafe_allow_html=True)
        _wertkorridor(bew)
    with rechts:
        st.markdown(f'<div class="brd-titel">Bilanzstruktur {jahre[-1]}<span>Anteil an der Bilanzsumme</span></div>',
                    unsafe_allow_html=True)
        _struktur(wj[jahre[-1]])
    if len(jahre) > 1:
        st.markdown('<div class="brd-titel">Umsatz, EBIT und Marge<span>Balken in €, Linie EBIT-Marge</span></div>',
                    unsafe_allow_html=True)
        _umsatz_ebit(jahre, wj, kennz)
    links, rechts = _zwei_spalten()
    with links:
        st.markdown('<div class="brd-titel">Ampel-Matrix<span>Faustregeln je Jahr</span></div>',
                    unsafe_allow_html=True)
        st.markdown(_matrix_html(jahre, kennz), unsafe_allow_html=True)
    with rechts:
        staerken, risiken = BRD.top(kom)
        st.markdown('<div class="brd-titel">Kernaussagen</div>', unsafe_allow_html=True)
        st.markdown(_liste_html("Top-Stärken", staerken, "plus", "Keine grünen Punkte.")
                    + _liste_html("Top-Risiken", risiken, "minus", "Keine roten oder gelben Punkte."),
                    unsafe_allow_html=True)
    st.caption("Ampel nach festen Faustregeln aus der Kreditpraxis (keine Norm, keine KI). Entscheidungshilfe – "
               "ersetzt keine Due Diligence.")
    _pdf_knopf(pdf, firma, jahre[-1], P + "dl_pdf_board")
    st.caption("🔒 Das PDF wird lokal in der App erstellt (ohne KI) und nicht gespeichert. 9 Seiten A4 quer: "
               "Deckblatt, Executive Summary, Finanzentwicklung, Bilanz, Unternehmenswert, Checkliste, "
               "Prüfhinweise, Anhang.")


def _zwei_spalten():
    if UI.ist_smartphone():
        return st.container(), st.container()
    return st.columns(2, gap="large")


def _liste_html(titel, punkte, klasse, leer):
    inhalt = "<ol>" + "".join(f"<li>{_e(p)}</li>" for p in punkte) + "</ol>" if punkte else f"<div>{_e(leer)}</div>"
    return f'<div class="brd-liste {klasse}"><div class="k">{_e(titel)}</div>{inhalt}</div>'


def _matrix_html(jahre, kennz):
    zeilen = BRD.matrix(jahre[-4:], kennz)
    if not zeilen:
        return "<div>Keine Kennzahlen.</div>"
    kopf = "<tr><th>Kennzahl</th>" + "".join(f"<th>{j}</th>" for j in jahre[-4:]) + "</tr>"
    body = ""
    for z in zeilen:
        zellen = "".join(
            f'<td><span class="z"><span class="p" style="background:{STUFE_FARBE[s]}"></span>'
            f'{_e(_wert(w, z["einheit"]))}</span></td>' for _, w, s in z["zellen"])
        body += f"<tr><td>{_e(z['name'])}</td>{zellen}</tr>"
    return f'<div style="overflow-x:auto"><table class="brd-matrix">{kopf}{body}</table></div>'


def _wertkorridor(bew):
    """Football-Field: je Verfahren ein Balken (Spanne) bzw. Punkt, Gesamtspanne hervorgehoben, Kaufpreis als Linie."""
    bew = bew or {}
    if "spanne" not in bew:
        st.info("Keine Wertspanne berechenbar (EBIT bzw. Jahresüberschuss ≤ 0).")
        return
    zeilen = [("Gesamtspanne", *bew["spanne"], "#5EEAD4", True)]
    if "multiplikator" in bew:
        zeilen.append(("Multiplikator", *bew["multiplikator"]["ek_quali"], "#7C9CFF", False))
    if "ertragswert" in bew:
        w = bew["ertragswert"]["quali"]
        zeilen.append(("Ertragswert", w, w, "#A78BFA", False))
    if "substanzwert" in bew:
        zeilen.append(("Substanzwert", bew["substanzwert"], bew["substanzwert"], "#94A3B8", False))
    kp = bew.get("kaufpreis")
    st.markdown(korridor_html(zeilen, kp), unsafe_allow_html=True)
    if bew.get("kaufpreis_lage"):
        farbe = "🔴" if bew["kaufpreis_lage"] == "über der Spanne" else "🟢"
        mult = (f" · entspricht {_de(bew['kaufpreis_multiple'])}-fachem EBIT"
                if bew.get("kaufpreis_multiple") is not None else "")
        st.markdown(f"{farbe} Kaufpreis **{bew['kaufpreis_lage']}**{mult}")
    else:
        st.caption("Kaufpreis im Tab *Unternehmenswert* eintragen, um ihn hier einzuordnen.")


def korridor_html(zeilen, kaufpreis=None):
    """zeilen = [(Name, von, bis, Farbe, hervorheben)] -> HTML-Football-Field (ohne Plotly, druckt scharf)."""
    werte = [v for z in zeilen for v in z[1:3]] + ([kaufpreis] if kaufpreis else [])
    lo, hi = min(werte), max(werte)
    rand = (hi - lo) * 0.08 or 1
    lo, hi = lo - rand, hi + rand

    def pos(x):
        return (x - lo) / (hi - lo) * 100

    def hlp(x):
        return f"left:{pos(x):.2f}%"

    reihen = ""
    for name, a, b, farbe, hervor in zeilen:
        breite = max(pos(b) - pos(a), 0)
        if breite < 1.2:                     # Punktwert
            rand_kl = " l" if pos(a) > 85 else " r" if pos(a) < 15 else ""
            balken = (f'<span class="fp" style="{hlp(a)};background:{farbe}"></span>'
                      f'<span class="fl u{rand_kl}" style="{hlp(a)}">{_e(_kurz(a))}</span>')
        else:
            balken = (f'<span class="fb{" h" if hervor else ""}" style="left:{pos(a):.2f}%;width:{breite:.2f}%;'
                      f'background:{farbe}"></span>'
                      # Beschriftung ueber dem Balken; am Rand nach innen, damit nichts abgeschnitten wird
                      f'<span class="fl {"l" if pos(a) > 18 else "r"}" style="{hlp(a)}">{_e(_kurz(a))}</span>'
                      f'<span class="fl {"r" if pos(b) < 82 else "l"}" style="{hlp(b)}">{_e(_kurz(b))}</span>')
        reihen += f'<div class="fr"><div class="fn{" h" if hervor else ""}">{_e(name)}</div><div class="ft">{balken}</div></div>'
    linie = ""
    if kaufpreis:
        linie = (f'<div class="fk" style="{hlp(kaufpreis)}"><span>Kaufpreis {_e(_kurz(kaufpreis))}</span></div>')
    null = f'<div class="f0" style="{hlp(0)}"></div>' if lo < 0 < hi else ""
    return (KORRIDOR_CSS + f'<div class="ff"><div class="fw">{null}{linie}</div>{reihen}</div>')


KORRIDOR_CSS = """<style>
.ff { position:relative; margin:8px 0 6px; padding-top:22px; }
.ff .fw { position:absolute; left:118px; right:8px; top:0; bottom:0; pointer-events:none; }
.ff .fk { position:absolute; top:0; bottom:0; border-left:2px dashed #F87171; z-index:2; }
.ff .fk span { position:absolute; top:0; left:4px; color:#FCA5A5; font-size:.72rem; font-weight:700; white-space:nowrap; }
.ff .f0 { position:absolute; top:18px; bottom:0; border-left:1px solid rgba(255,255,255,.18); }
.ff .fr { display:flex; align-items:center; height:40px; }
.ff .fn { flex:0 0 118px; color:#A9B1C4; font-size:.78rem; padding-right:8px; }
.ff .fn.h { color:#FFFFFF; font-weight:800; }
.ff .ft { position:relative; flex:1; height:100%; margin-right:8px; border-bottom:1px solid rgba(255,255,255,.05); }
.ff .fb { position:absolute; top:14px; height:12px; border-radius:6px; opacity:.85; }
.ff .fb.h { top:11px; height:18px; opacity:1; box-shadow:0 0 18px rgba(94,234,212,.35); }
.ff .fp { position:absolute; top:13px; width:14px; height:14px; margin-left:-7px; transform:rotate(45deg); border-radius:2px; }
.ff .fl { position:absolute; top:28px; transform:translateX(-50%); color:#C9CDD2; font-size:.68rem; white-space:nowrap; }
.ff .fl.l { transform:translateX(-100%); top:-3px; } .ff .fl.r { transform:none; top:-3px; }
.ff .fl.u { top:28px; } .ff .fl.u.l { transform:translateX(-100%); } .ff .fl.u.r { transform:none; }
@media (max-width: 760px) { .ff .fw { left:92px; } .ff .fn { flex-basis:92px; font-size:.72rem; } }
</style>"""


def _struktur(w):
    s = BRD.bilanzstruktur(w)
    if not s:
        st.info("Keine Bilanzsumme vorhanden.")
        return
    farben = {"Anlagevermögen": "#7C9CFF", "Umlaufvermögen": "#5EEAD4", "Sonstige Aktiva": "#64748B",
              "Eigenkapital": "#4ADE80", "Rückstellungen": "#FBBF24", "Verbindlichkeiten": "#F87171"}
    fig = go.Figure()
    for seite, teile in (("Passiva", s["passiva"]), ("Aktiva", s["aktiva"])):
        for name, wert, pct in teile:
            fig.add_trace(go.Bar(y=[seite], x=[pct], name=name, orientation="h", marker_color=farben[name],
                                 text=[f"{name}<br>{_de(pct, 0)} %" if pct >= 18 else f"{_de(pct, 0)} %" if pct >= 7 else ""],
                                 textposition="inside", insidetextanchor="middle",
                                 textfont=dict(color="#0B1020", size=11),
                                 hovertemplate=f"{name}: {_eur(wert)} ({_de(pct)} %)<extra></extra>"))
    fig.update_layout(barmode="stack", height=190, margin=dict(l=10, r=10, t=10, b=10), showlegend=False,
                      xaxis=dict(visible=False, range=[0, 100]), bargap=0.35)
    st.plotly_chart(_stil(fig, ["Passiva", "Aktiva"]), key=P + "brd_struktur", config={"displayModeBar": False})
    st.caption(f"Bilanzsumme {_eur(s['bilanzsumme'])}")


def _umsatz_ebit(jahre, wj, kennz):
    x = [str(j) for j in jahre]
    ums = [wj[j].get("umsatz") for j in jahre]
    ebit = [wj[j].get("ebit") for j in jahre]
    marge = [kennz.get("ebit_marge_pct", {}).get(j) for j in jahre]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=ums, name="Umsatz", marker_color="#7C9CFF",
                         text=[_kurz(v) if v is not None else "" for v in ums], textposition="outside",
                         hovertemplate="Umsatz %{x}: %{y:,.0f} €<extra></extra>"))
    fig.add_trace(go.Bar(x=x, y=ebit, name="EBIT", marker_color="#5EEAD4",
                         text=[_kurz(v) if v is not None else "" for v in ebit], textposition="outside",
                         hovertemplate="EBIT %{x}: %{y:,.0f} €<extra></extra>"))
    if any(m is not None for m in marge):
        fig.add_trace(go.Scatter(x=x, y=marge, name="EBIT-Marge", yaxis="y2", mode="lines+markers+text",
                                 line=dict(color="#FBBF24", width=3), marker=dict(size=8),
                                 text=[f"{_de(m)} %" if m is not None else "" for m in marge],
                                 textposition="top center", textfont=dict(color="#FBBF24"),
                                 hovertemplate="EBIT-Marge %{x}: %{y:.1f} %<extra></extra>"))
    hoch = max([v for v in ums + ebit if v is not None] + [1])
    mhoch = max([m for m in marge if m is not None] + [1])
    # Balken im unteren Teil, Margen-Linie darueber - nichts ueberdeckt sich
    fig.update_layout(barmode="group", height=360, margin=dict(l=10, r=10, t=30, b=10), bargap=0.3,
                      xaxis=dict(type="category"), yaxis=dict(visible=False, range=[0, hoch * 1.75]),
                      yaxis2=dict(overlaying="y", side="right", visible=False,
                                  range=[-mhoch * 2.3, mhoch * 1.3]),
                      legend=dict(orientation="h", y=1.08, yanchor="bottom", x=0))
    st.plotly_chart(_stil(fig, None), key=P + "brd_ums", config={"displayModeBar": False})


# ------------------------------------------------------------------------------------------------ Fragen
def _fragen(kontext, basis):
    """Frage-Bot: Antworten kommen lokal aus bilanz_bot (Stichwoerter + berechnete Zahlen), keine KI."""
    ss = st.session_state
    if ss.get(P + "chat_basis") != basis:          # neue Daten -> neues Gespraech
        ss[P + "chat_basis"], ss[P + "chat"] = basis, []
    verlauf = ss.setdefault(P + "chat", [])
    st.caption("🔒 Die Antworten entstehen **lokal aus deinen Zahlen** – ohne KI, nichts verlässt die App. "
               "Der Bot versteht Stichwörter wie Kennzahlen, Positionen, Unternehmenswert, Risiken oder "
               "Prüfhinweise. " + BOT.HINWEIS)
    schnell = st.pills("Schnellfragen", BOT.BEISPIELE, key=P + "chat_pill", label_visibility="collapsed")
    box = st.container()                           # Verlauf oberhalb, Eingabe darunter
    frage = st.chat_input("Frage zur Firma stellen, z. B. „Wie hoch ist die EBIT-Marge?“", key=P + "chat_ein")
    if schnell and ss.get(P + "chat_pill_alt") != schnell:
        frage = frage or schnell
    ss[P + "chat_pill_alt"] = schnell
    if frage:
        verlauf.append(("user", frage))
        verlauf.append(("assistant", BOT.antwort(frage, kontext)))
        del verlauf[:-30]
    with box:
        if not verlauf:
            with st.chat_message("assistant", avatar=":material/smart_toy:"):
                st.markdown(BOT.antwort("hilfe", kontext))
        for rolle, text in verlauf:
            with st.chat_message(rolle, avatar=":material/smart_toy:" if rolle == "assistant" else ":material/person:"):
                st.markdown(text)
        if verlauf and st.button("Gespräch leeren", key=P + "chat_leeren", icon=":material/delete_sweep:"):
            ss[P + "chat"] = []
            st.rerun()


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
    tabs = st.tabs(["📊 Board-Übersicht", "Kennzahlen", "Entwicklung", "Unternehmenswert", "Einordnung", "💬 Fragen"])
    with tabs[0]:
        board_box = st.container()          # wird nach der Bewertung gefuellt (braucht deren Eingaben)
    with tabs[1]:
        _karten(kennz, jahre)
        if len(jahre) > 1:
            _tabelle_jahre(kennz, jahre)
    with tabs[2]:
        if len(jahre) < 2:
            st.info("Für die Entwicklung mindestens zwei Jahre hochladen.")
        if tr.get("umsatz_cagr_pct") is not None:
            a, b = tr["umsatz_spanne"]
            st.markdown(f"**Umsatzwachstum {a}–{b}:** {_de(tr['umsatz_cagr_pct'])} % pro Jahr")
        _diagramme(jahre, wj, kennz)
    with tabs[3]:
        bew = _bewertung(jahre, wj)
    kom = F.kommentar(jahre, wj, kennz, tr, bew)
    pdf = _pdf_erstellen(firma.strip(), branche.strip(), jahre, wj, kennz, kom, bew, hinweise, tr)
    with board_box:
        _board(firma.strip(), branche.strip(), jahre, wj, kennz, kom, bew, pdf)
    with tabs[4]:
        st.caption("Einordnung nach festen Faustregeln aus der Kreditpraxis (keine Norm, kein KI-Text).")
        for stufe, text in kom:
            st.markdown(f"{STUFE_ICON[stufe]} {_e(text)}")
        stamm = {"firma": firma.strip(), "branche": branche.strip()}
        st.download_button("Bericht herunterladen (.md)", _bericht(stamm, jahre, kennz, kom, bew, hinweise),
                           file_name=f"Firmenbewertung_{jahre[-1]}.md", mime="text/markdown", key=P + "dl_bericht",
                           icon=":material/download:")
        _pdf_knopf(pdf, firma.strip(), jahre[-1], P + "dl_pdf_einordnung")
    with tabs[5]:
        _fragen({"jahre": jahre, "wj": wj, "kennz": kennz, "tr": tr, "bew": bew, "kom": kom, "hinweise": hinweise,
                 "firma": firma.strip()}, aktuell)
