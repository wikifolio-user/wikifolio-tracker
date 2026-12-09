"""Streamlit-Seite "📑 Bilanzauswertung": Bilanz/GuV hochladen, Kennzahlen fest berechnen (bilanz.py),
Kommentar per KI (bilanz_ki.py). Hochgeladene Dateien bleiben im Speicher der Sitzung - nichts wird im
GitHub-State abgelegt. Entscheidungshilfe, keine Steuer-, Rechts- oder Anlageberatung."""
import datetime
import html
import io
import json

import plotly.graph_objects as go
import streamlit as st

import bilanz as B
import bilanz_ki as K
import ui_stil as UI

P = "bil_"
CSS = """<style>
.bil-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .bil-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.bil-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px;
    padding:10px 14px; min-width:0; }
.bil-karte.pos { border-color:rgba(74,222,128,.55); } .bil-karte.neg { border-color:rgba(248,113,113,.55); }
.bil-karte .t { color:#A9ACB0; font-size:.78rem; } .bil-karte .w { font-size:1.15rem; font-weight:700; }
.bil-karte .d { color:#C9CDD2; font-size:.8rem; }
</style>"""

# Kennzahl -> (Anzeigename, Einheit, hoeher ist besser)
KENNZAHLEN = {
    "eigenkapitalquote_pct": ("Eigenkapitalquote", "%", True),
    "verschuldungsgrad_pct": ("Verschuldungsgrad", "%", False),
    "liquiditaet_1_grades_pct": ("Liquidität 1. Grades", "%", True),
    "liquiditaet_2_grades_pct": ("Liquidität 2. Grades", "%", True),
    "liquiditaet_3_grades_pct": ("Liquidität 3. Grades", "%", True),
    "working_capital": ("Working Capital", "€", True),
    "anlagendeckungsgrad_1_pct": ("Anlagendeckung I", "%", True),
    "anlagendeckungsgrad_2_pct": ("Anlagendeckung II", "%", True),
    "ebit_marge_pct": ("EBIT-Marge", "%", True),
    "umsatzrendite_pct": ("Umsatzrendite", "%", True),
    "eigenkapitalrendite_pct": ("Eigenkapitalrendite", "%", True),
    "gesamtkapitalrendite_pct": ("Gesamtkapitalrendite", "%", True),
}
POSITIONEN = {"bilanzsumme": "Bilanzsumme", "eigenkapital": "Eigenkapital", "verbindlichkeiten": "Verbindlichkeiten",
              "anlagevermoegen": "Anlagevermögen", "umlaufvermoegen": "Umlaufvermögen",
              "liquide_mittel": "Liquide Mittel", "umsatz": "Umsatz", "ebit": "EBIT",
              "jahresueberschuss": "Jahresüberschuss"}


def _e(x):
    return html.escape(str(x))


def _de(x, n=1):
    return "–" if x is None else f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _wert(x, einheit):
    # geschuetztes Leerzeichen: Einheit bricht auf dem Handy nicht allein in die naechste Zeile
    return "–" if x is None else (f"{_de(x, 0)}\u00a0€" if einheit == "€" else f"{_de(x)}\u00a0%")


def _karten(kennz):
    teile = []
    for key, (name, einheit, hoeher_besser) in KENNZAHLEN.items():
        if key not in kennz:
            continue
        akt, vj = kennz[key]["aktuell"], kennz[key]["vorjahr"]
        klasse, delta = "", ""
        if akt is not None and vj is not None:
            d = akt - vj
            if abs(d) > 1e-9:
                klasse = "pos" if (d > 0) == hoeher_besser else "neg"
            delta = (f"{'+' if d >= 0 else '−'}{_de(abs(d), 0)}\u00a0€" if einheit == "€"
                     else f"{'+' if d >= 0 else '−'}{_de(abs(d))}\u00a0Pp.") + f" · Vorjahr {_wert(vj, einheit)}"
        teile.append(f'<div class="bil-karte {klasse}"><div class="t">{_e(name)}</div>'
                     f'<div class="w">{_e(_wert(akt, einheit))}</div><div class="d">{_e(delta)}</div></div>')
    st.markdown('<div class="bil-raster">' + "".join(teile) + "</div>", unsafe_allow_html=True)


def _diagramm(daten):
    pos = {**daten["bilanz"], **daten["guv"]}
    namen = [POSITIONEN[k] for k in POSITIONEN if k in pos]
    if not namen:
        return
    fig = go.Figure()
    for periode, titel, farbe in (("vorjahr", "Vorjahr", "#6B7280"), ("aktuell", "Aktuell", "#22D3EE")):
        fig.add_bar(name=titel, y=namen, x=[pos[k].get(periode) for k in POSITIONEN if k in pos],
                    orientation="h", marker_color=farbe)
    fig.update_layout(barmode="group", height=60 + 38 * len(namen), yaxis={"autorange": "reversed"},
                      xaxis={"tickformat": ",.0f"}, legend={"orientation": "h"}, margin={"l": 10, "r": 10, "t": 30, "b": 10},
                      separators=",.")
    try:
        fig = UI.chart_stil(fig)
    except Exception:
        pass
    # alle Positionsnamen zeigen (Plotly blendet auf schmalen Bildschirmen sonst jede zweite Beschriftung aus)
    fig.update_yaxes(tickmode="array", tickvals=namen, ticktext=namen, automargin=True)
    st.plotly_chart(fig, key=P + "chart", config={"displayModeBar": False})


def _ki(h, daten, stamm):
    ss = st.session_state
    st.markdown("#### 🤖 KI-Kommentar")
    secrets = h.get("secrets")
    namen = list(K.ANBIETER)
    mit_key = [n for n in namen if K.key_holen(n, secrets)]
    if ss.get(P + "anbieter") not in namen:
        ss[P + "anbieter"] = (mit_key or namen)[0]
    anbieter = st.selectbox("Anbieter", namen, key=P + "anbieter",
                               format_func=lambda n: n + ("" if n in mit_key else " (kein Key)"))
    if ss.get(P + "modell_fuer") != anbieter:             # Standardmodell bei Anbieterwechsel setzen
        ss[P + "modell"], ss[P + "modell_fuer"] = K.ANBIETER[anbieter][1], anbieter
    modell = st.text_input("Modell", key=P + "modell", help="Exakte Modell-ID laut Doku des Anbieters")
    st.caption("🔒 " + K.ANBIETER[anbieter][2])
    key = K.key_holen(anbieter, secrets)
    if not key:
        st.info(f"Für {anbieter} fehlt `{K.ANBIETER[anbieter][0]}` in den Secrets.")
    zustimmung = st.checkbox("Die Daten sind meine eigenen oder der Kunde hat der Verarbeitung durch diesen "
                             "KI-Anbieter zugestimmt (AVV liegt vor).", key=P + "zustimmung")
    if st.button("Auswertung erstellen", key=P + "start", type="primary", icon=":material/auto_awesome:",
                 disabled=not (key and zustimmung)):
        system, user = K.prompts(daten)
        with st.spinner("KI schreibt die Auswertung …"):
            try:
                ss[P + "text"] = K.aufrufen(anbieter, modell.strip(), system, user, key, post=h.get("post"))
                ss[P + "meta"] = f"{anbieter} · {modell.strip()}"
                ss[P + "text_fuer"] = json.dumps(daten, sort_keys=True, default=str)
            except Exception as e:
                st.error(f"KI-Aufruf fehlgeschlagen: {e}")
    text = ss.get(P + "text")
    if not text:
        return
    if ss.get(P + "text_fuer") != json.dumps(daten, sort_keys=True, default=str):
        st.warning("Der Kommentar gehört zu anderen Daten – bitte neu erstellen.")
    fremd = B.zahlen_im_text_pruefen(text, daten)
    if fremd:
        st.warning("Diese Zahlen im Text stehen nicht in den Daten – bitte prüfen: " + ", ".join(fremd))
    with st.container(border=True):
        st.markdown(text)
        st.caption(f"Erstellt mit {ss.get(P + 'meta', '')}")
    bericht = f"# Bilanzauswertung {stamm['unternehmen']} – Geschäftsjahr {stamm['jahr']}\n\n{text}\n"
    st.download_button("Bericht (.md)", bericht, file_name=f"Bilanzauswertung_{stamm['jahr']}.md",
                       mime="text/markdown", key=P + "dl_bericht", icon=":material/download:")


def seite(h=None):
    """h: {"secrets": st.secrets (optional), "post": requests.post-Ersatz fuer Tests (optional)}"""
    h = h or {}
    ss = st.session_state
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 📑 Bilanzauswertung")
    st.caption("Kennzahlen werden fest berechnet, die KI schreibt nur die Interpretation. Entscheidungshilfe – "
               "keine Steuer-, Rechts- oder Anlageberatung. Hochgeladene Dateien werden nicht gespeichert.")

    with st.expander("❓ So funktioniert's"):
        st.markdown("Excel oder CSV mit drei Spalten **Position | Aktuell | Vorjahr** hochladen. Positionsnamen "
                    "wie *Umsatzerlöse*, *A. Anlagevermögen* oder *Kurzfristige Verbindlichkeiten* werden erkannt; "
                    "deutsche Zahlenformate (1.250.000,50) gehen auch.")
        st.download_button("Vorlage herunterladen (.xlsx)", B.vorlage_xlsx(), file_name="Bilanz_Vorlage.xlsx",
                           key=P + "dl_vorlage", icon=":material/download:")

    # Auswahlliste statt Zahlenfeld: das +/- des Zahlenfelds schneidet die Jahreszahl auf dem Handy ab
    jahre = list(range(datetime.date.today().year, 1999, -1))
    sp = st.columns([3, 2])
    unternehmen = sp[0].text_input("Unternehmen", key=P + "firma", placeholder="Muster GmbH")
    jahr = sp[1].selectbox("Geschäftsjahr", jahre, index=1, key=P + "jahr")
    sp = st.columns(2)
    branche = sp[0].text_input("Branche (optional)", key=P + "branche")
    kontext = sp[1].text_input("Besonderheiten", key=P + "kontext",
                               placeholder="z. B. Umzug")

    datei = st.file_uploader("Bilanz/GuV hochladen", type=["xlsx", "xls", "csv"], key=P + "datei")
    if datei is None:
        if st.button("Mit Beispieldaten ausprobieren", key=P + "beispiel", icon=":material/science:"):
            ss[P + "beispiel_an"] = True
        if not ss.get(P + "beispiel_an"):
            return
        quelle, name = io.BytesIO(B.vorlage_xlsx()), "beispiel.xlsx"
        st.caption("Beispieldaten aktiv – eigene Datei hochladen, um sie zu ersetzen.")
    else:
        ss[P + "beispiel_an"] = False
        quelle, name = io.BytesIO(datei.getvalue()), datei.name

    try:
        daten = B.auswertung_erstellen(quelle, unternehmen.strip(), branche.strip(), int(jahr), kontext.strip(),
                                       name=name)
    except Exception as e:
        st.error(f"Datei konnte nicht gelesen werden: {e}")
        return

    if daten["pruefhinweise"]:
        with st.expander(f"⚠️ {len(daten['pruefhinweise'])} Prüfhinweise", expanded=True):
            st.markdown("\n".join(f"- {_e(x)}" for x in daten["pruefhinweise"]))
    if not daten["kennzahlen"]:
        st.warning("Keine Kennzahlen berechenbar – bitte die Positionsnamen der Datei prüfen.")
        return

    st.markdown("#### Kennzahlen")
    _karten(daten["kennzahlen"])
    st.markdown("#### Positionen im Vorjahresvergleich")
    _diagramm(daten)
    with st.expander("🧾 Rohdaten für die KI (JSON)"):
        st.json(daten, expanded=False)
        st.download_button("Kennzahlen (.json)", json.dumps(daten, ensure_ascii=False, indent=2),
                           file_name=f"Kennzahlen_{int(jahr)}.json", mime="application/json", key=P + "dl_json")
    _ki(h, daten, {"unternehmen": unternehmen.strip(), "jahr": int(jahr)})
