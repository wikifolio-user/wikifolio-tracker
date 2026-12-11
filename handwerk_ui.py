"""Streamlit-Seite "🔧 Handwerksbewertung" - Aufnahme und Pruefung von Handwerksbetrieben fuer einen Verbund.

Etappe 1 (docs/handwerk/10_implementierungsplan.md): verschluesselte Akte, Verbundprofil mit Zielprofil und
Rollen, Stufen 1-3 mit Pflichtfeldern und Freigaben, Vorqualifizierung mit vorlaeufigem Score,
Unterlagenanforderung, Rueckfragen, Fragebogen-Export/-Import fuer den Inhaber, geschuetzter Bewertungsteil,
Audit Trail, Demo-Akte. Etappe 2a: Finanzen und Detailpruefung der Stufe 4 (handwerk_finanzen_ui.py).
Etappe 2b: Bereinigung E1-E6, Anlagen/Investitionsstau, Besichtigung Stufe 5 (handwerk_pruefung_ui.py).
Etappe 3a: Inhaber & Organisation (handwerk_organisation_ui.py). Etappe 3b: Bewertungsteil mit Verfahren, Bruecke,
Kapitalbedarf 36 Monate und Grenzpreis, Stufe 6 (handwerk_bewertung_ui.py). Etappe 3c: Risiken & Scoring mit
Kriteriennoten, Datenqualitaet, Klassifizierung und Red Flags (handwerk_scoring_ui.py). Etappe 4a: Personal &
Kultur (handwerk_personal_ui.py), Pruefpunkte Recht & Steuern mit Fachfreigabe (handwerk_recht_ui.py). Etappe 4b:
Markt & Strategie mit Lieferanten, Zukunftsmatrix, Synergieregister, Strategic Fit (handwerk_strategie_ui.py).
Prozesse & IT: Prozessraster, Kopfmonopole, IT-Checkliste mit Reifegrad (handwerk_prozesse_ui.py). Etappe 4c:
Risikoregister und Massnahmenplan mit Sperre (handwerk_risiko_ui.py).
Spaetere Etappen erscheinen als graue Karten "In Etappe n geplant".

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf. Daten liegen nur verschluesselt in der Datei beim Nutzer und
waehrend der Sitzung im Speicher. Fehler werden nicht nach aussen gemeldet (siehe app.py).
"""
import datetime
import html
import re

import pandas as pd
import streamlit as st

from handwerk import akte as A
from handwerk import audit as AU
from handwerk import demo as DEMO
from handwerk import dokumente as D
from handwerk import export_inhaber as X
from handwerk import kataloge as K
from handwerk import prozess as P
from handwerk import vorqualifizierung as V
from handwerk import werte as W

S = "hw_"
STATUS_WAHL = {"erfasst": "erfasst", "unbekannt": "unbekannt", "nicht_anwendbar": "n. a."}
MATRIX_BEREICH = {"ZUK-01": "Markt & Strategie", "SYN-05": "Markt & Strategie",   # Matrizen, nur dort bearbeitbar
                  "PRZ-01": "Prozesse & IT"}
AUTOMATISCH = {"VQ-01", "VQ-03"}          # schreibt die Vorqualifizierung
BEREICHE = ["Übersicht", "Stammdaten (Stufe 1)", "Vorqualifizierung (Stufe 2)",
            "Vertraulichkeit & Unterlagen (Stufe 3)", "Finanzen (Stufe 4)", "Detailprüfung (Stufe 4)",
            "Inhaber & Organisation", "Bereinigung E1–E6", "Anlagen & Investitionsstau", "Besichtigung (Stufe 5)",
            "Personal & Kultur", "Recht & Steuern", "Markt & Strategie", "Prozesse & IT",
            "Risiken & Scoring", "Risiken & Maßnahmen", "Beteiligungsmodelle", "Entscheidung (Stufe 7–8)", "Integration (Stufe 9)",
            "Monitoring (Stufe 10)", "Abschlussbericht & Verbund", "Inhaber-Fragebogen", "Rückfragen", "Stufen & Freigaben",
            "Bewertungsteil 🔒", "Verlauf (Audit)"]
GEPLANT = []                                  # alle Etappen umgesetzt
CSS = """<style>
.hw-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .hw-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.hw-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px;
    padding:10px 14px; min-width:0; overflow-wrap:anywhere; }
.hw-karte .t { color:#A9ACB0; font-size:.78rem; } .hw-karte .w { font-size:1.1rem; font-weight:700; }
.hw-karte .d { color:#C9CDD2; font-size:.78rem; }
.hw-karte.warn { border-color:rgba(251,191,36,.6); } .hw-karte.ok { border-color:rgba(74,222,128,.5); }
.hw-karte.geplant { opacity:.55; border-style:dashed; }
.hw-band { border-radius:10px; padding:6px 12px; margin:4px 0 8px; font-weight:700; text-align:center;
    background:rgba(251,191,36,.15); border:1px solid rgba(251,191,36,.6); color:#FDE68A; }
.hw-schutz { border-radius:12px; padding:8px 12px; margin:4px 0 10px; border:1px solid rgba(74,222,128,.45);
    background:rgba(74,222,128,.07); color:#D7F5E1; font-size:.85rem; }
.hw-stufen { display:flex; flex-wrap:wrap; gap:4px; margin:6px 0 10px; }
.hw-stufen span { padding:3px 9px; border-radius:999px; font-size:.75rem; border:1px solid rgba(255,255,255,.15);
    white-space:nowrap; }
.hw-stufen .freigegeben { background:rgba(74,222,128,.18); } .hw-stufen .zur_freigabe { background:rgba(96,165,250,.2); }
.hw-stufen .in_bearbeitung { background:rgba(251,191,36,.15); } .hw-stufen .geplant { opacity:.45; }
</style>"""


# ---------------------------------------------------------------- Sitzung

def _ss():
    return st.session_state


def _nutzer_name():
    n = _ss().get("_nutzer")
    return (n or {}).get("name") or "lokal"


def _app_admin():
    n = _ss().get("_nutzer")
    return n is None or n.get("rolle") == "admin"


def _profil():
    if S + "profil" not in _ss():
        _ss()[S + "profil"] = A.verbundprofil_standard()
    return _ss()[S + "profil"]


def _rollen():
    return P.rollen_von(_profil(), _nutzer_name())


def _rolle_text():
    return ",".join(sorted(_rollen()))


def _token():
    return _ss().setdefault(S + "token", 0)


def _akte_setzen(a, bewertung=None):
    _ss()[S + "akte"] = a
    _ss()[S + "geaendert"] = False
    _ss()[S + "datei"] = None
    _ss()[S + "bewertung"] = bewertung
    _ss()[S + "bw_schluessel"] = None
    _ss()[S + "import"] = None
    _ss()[S + "token"] = _token() + 1


def _geaendert():
    _ss()[S + "geaendert"] = True
    _ss()[S + "datei"] = None


def _karte(titel, wert, detail="", art=""):
    return (f'<div class="hw-karte {art}"><div class="t">{html.escape(titel)}</div>'
            f'<div class="w">{html.escape(str(wert))}</div><div class="d">{html.escape(detail)}</div></div>')


def _raster(karten):
    st.markdown('<div class="hw-raster">' + "".join(karten) + "</div>", unsafe_allow_html=True)


def _datum(iso):
    try:
        return datetime.date.fromisoformat(str(iso)[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return str(iso or "")


def _fehler(e):
    st.error(str(e))


# ---------------------------------------------------------------- Einstieg

def seite():
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 🔧 Handwerksbewertung")
    st.markdown('<div class="hw-schutz">🔒 Vertraulich: Alles wird lokal berechnet – kein KI- und kein '
                'Netzwerkaufruf. Akten liegen nur verschlüsselt als Datei bei Ihnen; auf dem Server wird nichts '
                'gespeichert. Entscheidungshilfe, keine Rechts-, Steuer- oder Bewertungsberatung.</div>',
                unsafe_allow_html=True)
    _verbund_box()
    a = _ss().get(S + "akte")
    if not a:
        _start()
        return
    _kopf(a)
    bereich = st.selectbox("Bereich", BEREICHE, key=S + "bereich")
    {"Übersicht": _uebersicht, "Stammdaten (Stufe 1)": _stufe1, "Vorqualifizierung (Stufe 2)": _stufe2,
     "Vertraulichkeit & Unterlagen (Stufe 3)": _stufe3, "Finanzen (Stufe 4)": _finanzen,
     "Detailprüfung (Stufe 4)": _stufe4, "Inhaber & Organisation": _organisation, "Bereinigung E1–E6": _bereinigung,
     "Anlagen & Investitionsstau": _anlagen, "Besichtigung (Stufe 5)": _besichtigung,
     "Inhaber-Fragebogen": _fragebogen,
     "Rückfragen": _rueckfragen, "Stufen & Freigaben": _freigaben, "Personal & Kultur": _personal,
     "Recht & Steuern": _recht, "Markt & Strategie": _markt, "Prozesse & IT": _prozesse,
     "Risiken & Maßnahmen": _risiken, "Risiken & Scoring": _scoring, "Beteiligungsmodelle": _beteiligung,
     "Entscheidung (Stufe 7–8)": _entscheidung, "Integration (Stufe 9)": _integration,
     "Monitoring (Stufe 10)": _monitoring, "Abschlussbericht & Verbund": _verbund,
     "Bewertungsteil 🔒": _bewertungsteil,
     "Verlauf (Audit)": _verlauf}[bereich](a)


def _start():
    st.caption("Noch keine Akte geöffnet.")
    t1, t2, t3 = st.tabs(["📂 Akte öffnen", "➕ Neue Akte", "🧪 Demo ansehen"])
    with t1:
        datei = st.file_uploader("Akte (.hwakte)", type=["hwakte"], key=S + "up_akte")
        pw = st.text_input("Passwort", type="password", key=S + "pw_oeffnen")
        if st.button("Öffnen", key=S + "oeffnen", disabled=not (datei and pw)):
            try:
                a = A.akte_laden(datei.getvalue(), pw)
                _akte_setzen(a)
                st.rerun()
            except A.AkteFehler as e:
                _fehler(e)
    with t2:
        if not _rollen():
            st.warning("Ihnen ist im Verbundprofil keine Rolle zugeordnet – Sie können keine Akte anlegen.")
            return
        name = st.text_input("Name des Betriebs", key=S + "neu_name")
        gew = st.selectbox("Hauptgewerk", [g["id"] for g in K.gewerke()], format_func=K.gewerk_label, key=S + "neu_gew")
        form = st.selectbox("Geplante Aufnahmeform", list(A.AUFNAHMEFORMEN), format_func=A.AUFNAHMEFORMEN.get,
                            key=S + "neu_form")
        if st.button("Akte anlegen", key=S + "neu_ok", disabled=not name.strip()):
            a = A.neue_akte(name, gew, aufnahmeform=form, nutzer=_nutzer_name(), rolle=_rolle_text())
            P.antwort_setzen(a, "STA-01", W.wert(name.strip(), herkunft="aussage_inhaber"), nutzer=_nutzer_name())
            P.antwort_setzen(a, "STA-10", W.wert(gew, herkunft="aussage_inhaber"), nutzer=_nutzer_name())
            _akte_setzen(a)
            _geaendert()
            st.rerun()
        st.caption("Das Passwort vergeben Sie beim ersten Speichern. Es wird nirgends gespeichert und kann nicht "
                   "wiederhergestellt werden.")
    with t3:
        st.write("Eine Beispielakte mit **erfundenen** Daten (Sanitärbetrieb), um die Abläufe auszuprobieren.")
        if st.button("Demo-Akte laden", key=S + "demo"):
            _akte_setzen(DEMO.demo_akte(_nutzer_name()))
            st.rerun()


def _kopf(a):
    k = a["kopf"]
    if a.get("demo"):
        st.markdown('<div class="hw-band">DEMO-DATEN – nicht real</div>', unsafe_allow_html=True)
    ok, nr = A.audit_ok(a)
    if not ok:
        st.error(f"⚠️ Der Änderungsverlauf ist ab Eintrag {nr} nicht schlüssig – die Datei wurde womöglich verändert.")
    st.markdown(f"**{html.escape(k['name'])}** · {html.escape(K.gewerk_label(k['gewerk_haupt']))} · "
                f"{html.escape(A.AUFNAHMEFORMEN.get(k['aufnahmeform'], k['aufnahmeform']))} · "
                f"Stufe {P.aktuelle_stufe(a)}: {html.escape(K.STUFEN[P.aktuelle_stufe(a)])}")
    if not P.rollen_konfiguriert(_profil()):
        st.caption("ℹ️ Im Verbundprofil sind keine Rollen zugeordnet – Sie haben alle Rollen (Einzelbetrieb).")
    elif not _rollen():
        st.warning("Ihnen ist im Verbundprofil keine Rolle zugeordnet – nur Lesen.")
    with st.expander("💾 Speichern / schließen" + (" – ⚠️ ungespeicherte Änderungen" if _ss().get(S + "geaendert") else ""),
                     expanded=bool(_ss().get(S + "geaendert"))):
        _speichern(a)


def _speichern(a):
    st.caption("Die Akte wird mit AES-256 verschlüsselt und als Datei heruntergeladen. Ohne Passwort ist sie "
               "nicht lesbar – es gibt keine Wiederherstellung. Mindestens 12 Zeichen.")
    c1, c2 = st.columns(2)
    pw1 = c1.text_input("Passwort", type="password", key=S + "pw1")
    pw2 = c2.text_input("Passwort wiederholen", type="password", key=S + "pw2")
    if st.button("🔐 Verschlüsselte Datei erzeugen", key=S + "erzeugen", disabled=not pw1):
        if pw1 != pw2:
            st.error("Die Passwörter stimmen nicht überein.")
        else:
            try:
                blob, version = A.akte_speichern(a, pw1, nutzer=_nutzer_name())
                a["version"] = version
                _ss()[S + "datei"] = blob
            except A.AkteFehler as e:
                _fehler(e)
    if _ss().get(S + "datei"):
        name = re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "_", a["kopf"]["name"]).strip("_")[:40] or "akte"
        st.download_button("⬇️ Akte herunterladen", _ss()[S + "datei"],
                           file_name=f"{name}_{datetime.date.today():%Y-%m-%d}.hwakte",
                           mime="application/octet-stream", key=S + "dl",
                           on_click=lambda: _ss().__setitem__(S + "geaendert", False))
    st.divider()
    verwerfen = True
    if _ss().get(S + "geaendert"):
        verwerfen = st.checkbox("Ungespeicherte Änderungen verwerfen", key=S + "verwerfen")
    if st.button("Akte schließen", key=S + "schliessen", disabled=not verwerfen):
        for k in ("akte", "datei", "bewertung", "bw_schluessel", "import", "geaendert", "pw1", "pw2"):
            _ss().pop(S + k, None)
        _ss()[S + "token"] = _token() + 1
        st.rerun()


# ---------------------------------------------------------------- Verbundprofil

def _verbund_box():
    p = _profil()
    titel = f"🏢 Verbundprofil: {p.get('name', '')}" + (" (Vorgaben, nicht gespeichert)" if p.get("standard") else
                                                         f" · Version {p.get('version')}")
    with st.expander(titel):
        st.caption("Zielprofil, Ausschlusskriterien und Rollen des Verbunds. Alle Werte sind Vorgaben ohne "
                   "Branchenquelle und hier änderbar. Gespeichert wird das Profil verschlüsselt als eigene Datei.")
        c1, c2 = st.columns(2)
        datei = c1.file_uploader("Verbundprofil öffnen (.hwverbund)", type=["hwverbund"], key=S + "up_verbund")
        pw = c2.text_input("Passwort Verbundprofil", type="password", key=S + "pw_verbund")
        if c2.button("Profil öffnen", key=S + "verbund_oeffnen", disabled=not (datei and pw)):
            try:
                _ss()[S + "profil"] = A.verbund_laden(datei.getvalue(), pw)
                st.rerun()
            except A.AkteFehler as e:
                _fehler(e)
        darf = _app_admin()
        if not darf:
            st.info("Ändern darf nur ein Administrator des Dashboards.")
        _zielprofil_form(p, darf)
        if darf:
            c1, c2 = st.columns(2)
            v1 = c1.text_input("Neues Passwort Verbundprofil", type="password", key=S + "vpw1")
            v2 = c2.text_input("Wiederholen", type="password", key=S + "vpw2")
            if st.button("🔐 Profil-Datei erzeugen", key=S + "verbund_erzeugen", disabled=not v1):
                if v1 != v2:
                    st.error("Die Passwörter stimmen nicht überein.")
                else:
                    try:
                        _ss()[S + "verbund_datei"] = A.verbund_speichern(p, v1)
                    except A.AkteFehler as e:
                        _fehler(e)
            if _ss().get(S + "verbund_datei"):
                st.download_button("⬇️ Verbundprofil herunterladen", _ss()[S + "verbund_datei"],
                                   file_name=f"verbundprofil_{datetime.date.today():%Y-%m-%d}.hwverbund",
                                   mime="application/octet-stream", key=S + "verbund_dl")


def _zielprofil_form(p, darf):
    zp = p["zielprofil"]
    gids = [g["id"] for g in K.gewerke()]
    with st.form(S + "zielprofil"):
        name = st.text_input("Name des Profils", p.get("name", ""), disabled=not darf)
        kern = st.multiselect("Kerngewerke", gids, zp["gewerke_kern"], format_func=K.gewerk_label, disabled=not darf)
        erg = st.multiselect("Ergänzende Gewerke", gids, zp["gewerke_ergaenzend"], format_func=K.gewerk_label,
                             disabled=not darf)
        aus = st.multiselect("Ausgeschlossene Gewerke", gids, zp["gewerke_ausgeschlossen"], format_func=K.gewerk_label,
                             disabled=not darf)
        c1, c2, c3 = st.columns(3)
        km = c1.number_input("Max. Entfernung km", 0.0, 2000.0, float(zp["max_entfernung_km"] or 0), 5.0, disabled=not darf)
        umin = c2.number_input("Umsatz min €", 0.0, None, float(zp["umsatz_min"] or 0), 100_000.0, format="%.0f",
                               disabled=not darf)
        umax = c3.number_input("Umsatz max €", 0.0, None, float(zp["umsatz_max"] or 0), 100_000.0, format="%.0f",
                               disabled=not darf)
        c1, c2, c3 = st.columns(3)
        mmin = c1.number_input("Mitarbeiter min", 0, 100_000, int(zp["ma_min"] or 0), disabled=not darf)
        mmax = c2.number_input("Mitarbeiter max", 0, 100_000, int(zp["ma_max"] or 0), disabled=not darf)
        marge = c3.number_input("EBIT-Marge min %", -50.0, 100.0, float(zp["ebit_marge_min"] or 0), 0.5, disabled=not darf)
        c1, c2 = st.columns(2)
        ek = c1.number_input("Eigenkapitalquote min %", -100.0, 100.0, float(zp["ek_quote_min"] or 0), 1.0,
                             disabled=not darf)
        nv = c2.number_input("Nettoverschuldung max (× EBITDA)", 0.0, 50.0,
                             float(zp["nettoverschuldung_max_x_ebitda"] or 0), 0.5, disabled=not darf)
        formen = st.multiselect("Gewünschte Aufnahmeformen", list(A.AUFNAHMEFORMEN), zp["aufnahmeformen"],
                                format_func=A.AUFNAHMEFORMEN.get, disabled=not darf)
        ko = st.text_area("Ausschlusskriterien (eines je Zeile)", "\n".join(zp["ausschlusskriterien"]), disabled=not darf)
        gew3 = st.checkbox("Ø3J der Kennzahlen gewichtet (1/2/3, neuestes Jahr = 3)", bool(zp.get("gewichtung_3j")),
                           disabled=not darf)
        from handwerk import organisation as O
        an = O.annahmen(p)
        with st.expander("Annahmen Inhaberabhängigkeit und Führung (Vorgaben ohne Quelle)"):
            st.caption("Gewichte des Index (5.8), Abwanderungsfaktoren der Ausfallsimulation, Lohnnebenkosten und "
                       "Recruiting (5.9). Interimskosten je Monat haben keine Vorgabe – ohne Eingabe bleibt das "
                       "Kosten-Risiko „nicht berechenbar“.")
            cols = st.columns(3)
            gew = {k: cols[i % 3].number_input(f"Gewicht {O.KOMPONENTEN[k]}", 0.0, 100.0,
                                               float(an["inhaber_gewichte"][k]), 1.0, disabled=not darf, key=S + "an_g_" + k)
                   for i, k in enumerate(O.KOMPONENTEN)}
            cols = st.columns(3)
            abw = {d: cols[i % 3].number_input(f"Abwanderung {d} %", 0.0, 100.0, float(an["abwanderung_pct"][d]), 1.0,
                                               disabled=not darf, key=S + "an_a_" + d)
                   for i, d in enumerate(O.DAUERN)}
            c1, c2, c3 = st.columns(3)
            lnk = c1.number_input("Lohnnebenkosten %", 0.0, 100.0, float(an["lohnnebenkosten_pct"]), 1.0, disabled=not darf)
            rec = c2.number_input("Recruiting % Jahresgehalt", 0.0, 100.0, float(an["recruiting_pct"]), 1.0,
                                  disabled=not darf)
            interim = c3.text_input("Interimskosten €/Monat (leer = keine Angabe)",
                                    "" if an["interim_monatskosten"] is None else f"{an['interim_monatskosten']:.0f}",
                                    disabled=not darf)
        from handwerk import risiken as RI
        with st.expander("Kategorien des Risikoregisters"):
            st.caption("Eine Kategorie je Zeile. Leer = die 18 Vorgabe-Kategorien dieser Anwendung (ohne Quelle).")
            rk = st.text_area("Risikokategorien", "\n".join(zp.get("risiko_kategorien") or RI.KATEGORIEN),
                              disabled=not darf, key=S + "an_rk", height=140)
        from handwerk import beteiligung as BT
        with st.expander("Prüfmerkmale der Beteiligungsmodelle"):
            st.caption("Ein Merkmal je Zeile. Leer = die 14 Vorgabe-Merkmale dieser Anwendung (ohne Quelle).")
            bm = st.text_area("Prüfmerkmale", "\n".join(zp.get("beteiligung_merkmale") or BT.MERKMALE),
                              disabled=not darf, key=S + "an_bm", height=140)
        from handwerk import integration as IG
        from handwerk import wertsteigerung as WS
        with st.expander("Integrations-Checklisten und Wertsteigerungshebel"):
            st.caption("Ein Punkt je Zeile. Leer = Vorschlag dieser Anwendung (ohne Quelle). Eine Akte behält ihre "
                       "Checkliste ab dem ersten Eintrag.")
            ip_neu = {ph: st.text_area(f"Checkliste {ph}", "\n".join((zp.get("integration_punkte") or {}).get(ph)
                                                                      or IG.PUNKTE[ph]),
                                       disabled=not darf, key=S + "an_ip_" + ph, height=120) for ph in IG.PHASEN}
            wh = st.text_area("Wertsteigerungshebel", "\n".join(zp.get("wertsteigerung_hebel") or WS.HEBEL),
                              disabled=not darf, key=S + "an_wh", height=140)
        from handwerk import monitoring as MO
        with st.expander("Monitoring: Frühwarnschwellen (Vorgaben ohne Quelle)"):
            st.caption("Schwellen der Frühwarnregeln M-01 … M-06 und der Nachprüfung. Keine Branchenquelle – an "
                       "eigene Erfahrung anpassen.")
            ms0 = MO.schwellen(p)
            cols = st.columns(3)
            ms = {k: cols[i % 3].number_input(MO.SCHWELLEN_NAMEN[k], 0.0, 1000.0, float(v), 0.5, disabled=not darf,
                                              key=S + "an_ms_" + k)
                  for i, (k, v) in enumerate(ms0.items())}
        from handwerk import personal as PE
        with st.expander("Haltewahrscheinlichkeit von Schlüsselpersonen (Vorgabe ohne Quelle)"):
            st.caption("Erwartete Haltequote je Abwanderungsrisiko – keine Branchenquelle, bitte an eigene Erfahrung "
                       "anpassen.")
            hq0 = PE.annahmen(p)["haltequote_pct"]
            cols = st.columns(3)
            hq = {r: cols[i].number_input(f"Halten bei Risiko {r} %", 0.0, 100.0, float(hq0[r]), 1.0, disabled=not darf,
                                          key=S + "an_h_" + r) for i, r in enumerate(hq0)}
        ip0 = zp.get("integration_frei_pt")
        ipt = st.text_input("Freie Integrationskapazität Verbund (Personentage, leer = keine Angabe)",
                            "" if ip0 is None else f"{ip0:g}", disabled=not darf, key=S + "an_ipt",
                            help="Für STR-05: benötigter Integrationsaufwand gegen freie Kapazität. Keine Vorgabe.")
        vier = st.checkbox("Vier-Augen-Prinzip bei Freigaben", p.get("vier_augen", True), disabled=not darf,
                           help="Ausschalten nur im Einzelbetrieb – wird bei jeder Freigabe vermerkt.")
        rollen_df = pd.DataFrame([{"Benutzer": b, "Rollen": ", ".join(r)} for b, r in (p.get("rollen") or {}).items()]
                                 or [{"Benutzer": "", "Rollen": ""}])
        st.caption("Rollen: " + ", ".join(f"{k} = {v}" for k, v in P.ROLLEN.items()) +
                   ". Ohne Einträge hat jeder angemeldete Benutzer alle Rollen.")
        rollen_neu = st.data_editor(rollen_df, num_rows="dynamic", disabled=not darf, key=S + "rollen_ed",
                                    width="stretch")
        if st.form_submit_button("Zielprofil übernehmen", disabled=not darf):
            rollen = {}
            for _, z in rollen_neu.iterrows():
                b = str(z.get("Benutzer") or "").strip()
                r = [x.strip() for x in str(z.get("Rollen") or "").split(",") if x.strip() in P.ROLLEN]
                if b and r:
                    rollen[b] = r
            p.update({"name": name.strip() or "Verbundprofil", "vier_augen": vier, "rollen": rollen, "standard": False})
            zp.update({"gewerke_kern": kern, "gewerke_ergaenzend": erg, "gewerke_ausgeschlossen": aus,
                       "max_entfernung_km": km, "umsatz_min": umin, "umsatz_max": umax, "ma_min": mmin,
                       "ma_max": mmax, "ebit_marge_min": marge, "ek_quote_min": ek,
                       "nettoverschuldung_max_x_ebitda": nv, "aufnahmeformen": formen, "gewichtung_3j": gew3,
                       "ausschlusskriterien": [x.strip() for x in ko.splitlines() if x.strip()],
                       "inhaber_gewichte": gew, "abwanderung_pct": abw, "lohnnebenkosten_pct": lnk,
                       "recruiting_pct": rec, "interim_monatskosten": W.parse_zahl(interim) if interim.strip() else None,
                       "haltequote_pct": hq,
                       "integration_frei_pt": W.parse_zahl(ipt) if ipt.strip() else None,
                       "risiko_kategorien": [x.strip() for x in rk.splitlines() if x.strip()]
                       if [x.strip() for x in rk.splitlines() if x.strip()] != list(RI.KATEGORIEN) else [],
                       "beteiligung_merkmale": [x.strip() for x in bm.splitlines() if x.strip()]
                       if [x.strip() for x in bm.splitlines() if x.strip()] != list(BT.MERKMALE) else [],
                       "integration_punkte": {ph: z for ph, z in ((ph, [x.strip() for x in t.splitlines() if x.strip()])
                                                                  for ph, t in ip_neu.items())
                                              if z and z != list(IG.PUNKTE[ph])},
                       "wertsteigerung_hebel": [x.strip() for x in wh.splitlines() if x.strip()]
                       if [x.strip() for x in wh.splitlines() if x.strip()] != list(WS.HEBEL) else [],
                       "monitoring_schwellen": {k: v for k, v in ms.items() if v != MO.SCHWELLEN[k]}})
            _ss()[S + "verbund_datei"] = None
            st.success("Zielprofil übernommen – zum Aufbewahren die Profil-Datei erzeugen und herunterladen.")


# ---------------------------------------------------------------- Fragen

def _optionen(f):
    if f["id"] == "STA-10":
        return [g["id"] for g in K.gewerke()]
    if f["id"] == "VQ-07":
        return [V.KEINES] + list(_profil()["zielprofil"]["ausschlusskriterien"])
    return f["optionen_liste"]


def _fmt(f):
    return K.gewerk_label if f["id"] == "STA-10" else str


def _eingabe(f, wo, key, darf):
    """Eingabefeld passend zum Antworttyp. Gibt den Rohwert zurueck (None = leer)."""
    typ = f["antworttyp"]
    w = wo.get("wert") if wo and wo.get("status") == "erfasst" else None
    lab = "Antwort"
    if typ in ("zahl", "betrag", "prozent", "jahr"):
        txt = "" if w is None else (f"{w:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").rstrip("0").rstrip(",")
                                    if isinstance(w, float) else str(w))
        return st.text_input(lab, txt, key=key, disabled=not darf, label_visibility="collapsed",
                             placeholder={"betrag": "Betrag in €", "prozent": "Prozent", "jahr": "JJJJ"}.get(typ, "Zahl"))
    if typ == "datum":
        try:
            d = datetime.date.fromisoformat(w) if w else None
        except ValueError:
            d = None
        return st.date_input(lab, d, key=key, disabled=not darf, label_visibility="collapsed", format="DD.MM.YYYY")
    if typ == "janein":
        opts = ["—", "ja", "nein"]
        i = 0 if w is None else (1 if w else 2)
        return st.selectbox(lab, opts, i, key=key, disabled=not darf, label_visibility="collapsed")
    if typ == "note05":
        opts = ["—", 0, 1, 2, 3, 4, 5]
        return st.selectbox(lab, opts, opts.index(w) if w in opts[1:] else 0, key=key, disabled=not darf,
                            label_visibility="collapsed")
    if typ == "auswahl" and _optionen(f):
        opts = ["—"] + _optionen(f)
        fmt = _fmt(f)
        return st.selectbox(lab, opts, opts.index(w) if w in opts else 0, key=key, disabled=not darf,
                            label_visibility="collapsed", format_func=lambda x: x if x == "—" else fmt(x))
    if typ == "mehrfach" and _optionen(f):
        opts = _optionen(f)
        return st.multiselect(lab, opts, [x for x in (w or []) if x in opts], key=key, disabled=not darf,
                              label_visibility="collapsed")
    if typ == "aufgabe":                    # strukturiert, nur ueber die Aufgabenmatrix (handwerk_organisation_ui)
        st.caption(f"{W.anzeige(wo, 'noch nicht erfasst')} – bearbeiten im Bereich „Inhaber & Organisation“ → "
                   "Aufgabenmatrix.")
        return None
    if typ == "pruefpunkt":                 # strukturiert, nur im Bereich Recht & Steuern (Status, Fachfreigabe)
        from handwerk import pruefpunkte as PP
        x = PP.lesen({"antworten": {f["id"]: wo}} if wo else {"antworten": {}}, f["id"])
        st.caption(("noch nicht erfasst" if not x else PP.STATUS.get(x["status"], "nicht klassifiziert"))
                   + " – bearbeiten im Bereich „Recht & Steuern“.")
        return None
    if f["id"] in MATRIX_BEREICH:           # strukturiert, nur im zugehoerigen Bereich
        st.caption(("erfasst" if w else "noch nicht erfasst") + f" – bearbeiten im Bereich „{MATRIX_BEREICH[f['id']]}“.")
        return None
    if typ == "liste":
        spalten = K.spalten_fuer_liste(f)
        if isinstance(w, str):
            st.caption(f"Rohtext aus Fragebogen: {w[:300]}")
            w = None
        df = pd.DataFrame(w or [], columns=spalten).astype(str) if w else pd.DataFrame(columns=spalten)
        return st.data_editor(df, num_rows="dynamic", key=key, disabled=not darf, width="stretch",
                              column_config={c: st.column_config.TextColumn(c) for c in spalten})
    return st.text_input(lab, "" if w is None else str(w), key=key, disabled=not darf, label_visibility="collapsed")


def _roh_zu_wert(f, roh, alt_wo):
    """(wert|None, fehler|None). None = leer."""
    typ = f["antworttyp"]
    if typ in ("aufgabe", "pruefpunkt") or f["id"] in MATRIX_BEREICH:    # unveraendert lassen (Status/Herkunft koennen sich aendern)
        return ((alt_wo or {}).get("wert") if (alt_wo or {}).get("status") == "erfasst" else None), None
    if roh is None:
        return None, None
    if typ in ("zahl", "betrag", "prozent", "jahr"):
        if not str(roh).strip():
            return None, None
        x = W.parse_zahl(roh)
        if x is None:
            return None, "keine gültige Zahl"
        if typ == "prozent" and not -100 <= x <= 100:
            return None, "Prozent außerhalb −100…100"
        if typ == "jahr":
            return int(x), None
        return (int(x) if typ == "zahl" and x == int(x) else x), None
    if typ == "datum":
        return (roh.isoformat() if roh else None), None
    if typ == "janein":
        return {"—": None, "ja": True, "nein": False}[roh], None
    if typ in ("note05", "auswahl"):
        return (None if roh == "—" else roh), None
    if typ == "mehrfach":
        return (list(roh) or None), None
    if typ == "liste":
        zeilen = [{k: str(v).strip() for k, v in z.items() if str(v).strip() not in ("", "None", "nan")}
                  for z in roh.to_dict("records")]
        zeilen = [z for z in zeilen if z]
        if not zeilen and alt_wo and isinstance(alt_wo.get("wert"), str):
            return alt_wo["wert"], None                       # Rohtext behalten, bis strukturiert erfasst
        return (zeilen or None), None
    s = str(roh).strip()
    return (s or None), None


def _fragen_formular(a, fragen, key, pflicht_stufe=None, antworten=None, setzer=None):
    """Formular fuer eine Fragenliste: Antwort, Status, Herkunft, Beleg/Begruendung. Speichert mit Audit.
    `antworten`/`setzer` erlauben eine andere Ablage als a["antworten"] (z. B. Baustellenbogen):
    setzer(fid, wert_objekt_oder_None) -> bool (geaendert)."""
    darf = bool(_rollen())
    quelle = a["antworten"] if antworten is None else antworten
    t = _token()
    werte = {}
    with st.form(f"{S}form_{key}_{t}"):
        for f in fragen:
            wo = quelle.get(f["id"])
            pflicht = " \\*" if f["pflicht_stufe"] == pflicht_stufe and pflicht_stufe else ""
            herk = W.HERKUNFT.get(wo["herkunft"], "") if wo else ""
            st.markdown(f"**{f['id']}** · {html.escape(f['frage'])}{pflicht}"
                        + (f"  <span style='color:#A9ACB0;font-size:.78rem'>({herk})</span>" if herk else ""),
                        unsafe_allow_html=True)
            k = f"{S}q_{key}_{f['id']}_{t}"
            roh = _eingabe(f, wo, k + "_w", darf)
            c1, c2, c3 = st.columns([1, 1.4, 2.2])
            stat = c1.selectbox("Status", list(STATUS_WAHL), list(STATUS_WAHL).index(wo["status"]) if wo else 0,
                                format_func=STATUS_WAHL.get, key=k + "_s", disabled=not darf)
            hk = wo["herkunft"] if wo else f["erwartete_herkunft"]
            herkunft = c2.selectbox("Herkunft", list(W.HERKUNFT), list(W.HERKUNFT).index(hk),
                                    format_func=W.HERKUNFT.get, key=k + "_h", disabled=not darf)
            zusatz_alt = (wo.get("begruendung") if wo and wo["status"] != "erfasst" else (wo or {}).get("beleg", "")) or ""
            zusatz = c3.text_input("Beleg bzw. Begründung", zusatz_alt, key=k + "_b", disabled=not darf,
                                   placeholder="Beleg (Dokument) – bei unbekannt/n. a. Begründung Pflicht")
            werte[f["id"]] = (f, roh, stat, herkunft, zusatz)
        abgeschickt = st.form_submit_button("💾 Antworten übernehmen", disabled=not darf, type="primary")
    if abgeschickt:
        _formular_anwenden(a, werte, quelle, setzer)


def _formular_anwenden(a, werte, quelle=None, setzer=None):
    nutzer, rolle = _nutzer_name(), _rolle_text()
    quelle = a["antworten"] if quelle is None else quelle
    fehler, n = [], 0
    for fid, (f, roh, stat, herkunft, zusatz) in werte.items():
        alt = quelle.get(fid)
        try:
            if stat == "erfasst":
                wert, fe = _roh_zu_wert(f, roh, alt)
                if fe:
                    fehler.append(f"{fid}: {fe}")
                    continue
                if wert is None:
                    if alt and alt.get("status") == "erfasst":
                        n += (setzer(fid, None) if setzer else
                              P.antwort_loeschen(a, fid, nutzer=nutzer, rolle=rolle, begruendung="Feld geleert"))
                    continue
                alt_begr = alt.get("begruendung", "") if alt and alt.get("status") == "erfasst" else ""
                wo = W.wert(wert, herkunft=herkunft, beleg=zusatz, von=nutzer, begruendung=alt_begr,
                            sicherheit=(alt or {}).get("sicherheit", "mittel"))
            else:
                wo = W.wert(status=stat, herkunft=herkunft, begruendung=zusatz, von=nutzer)
            if setzer:
                n += bool(setzer(fid, wo))
            elif P.antwort_setzen(a, fid, wo, nutzer=nutzer, rolle=rolle):
                n += 1
                if fid == "STA-10" and wo["status"] == "erfasst":
                    P.kopf_setzen(a, "gewerk_haupt", wo["wert"], nutzer=nutzer, rolle=rolle)
                if fid == "STA-01" and wo["status"] == "erfasst":
                    P.kopf_setzen(a, "name", wo["wert"], nutzer=nutzer, rolle=rolle)
        except W.WertFehler as e:
            fehler.append(f"{fid}: {e}")
    if n:
        _geaendert()
        st.success(f"{n} Antwort(en) übernommen.")
    elif not fehler:
        st.info("Keine Änderungen.")
    for x in fehler:
        st.error(x)


# ---------------------------------------------------------------- Bereiche

def _stufen_leiste(a):
    teile = []
    for n in range(1, 11):
        s = a["stufen"][str(n)]["status"]
        cls = s if n <= P.UMGESETZT_BIS else "geplant"
        teile.append(f'<span class="{cls}" title="{html.escape(K.STUFEN[n])}">{n} · {html.escape(P.STATUS[s])}</span>')
    st.markdown('<div class="hw-stufen">' + "".join(teile) + "</div>", unsafe_allow_html=True)


def _uebersicht(a):
    _stufen_leiste(a)
    offen = {n: len(P.offene_pflichtfragen(a, n)) for n in range(1, P.UMGESETZT_BIS + 1)}
    dz = D.zusammenfassung(a)
    vq = a.get("vorqualifizierung")
    rf = [r for r in a["rueckfragen"] if r["status"] == "offen"]
    karten = [
        _karte("Aktuelle Stufe", P.aktuelle_stufe(a), K.STUFEN[P.aktuelle_stufe(a)]),
        _karte("Offene Pflichtfragen", sum(offen.values()), " · ".join(f"S{n}: {v}" for n, v in offen.items()),
               "warn" if sum(offen.values()) else "ok"),
        _karte("Unterlagen", f"{dz['erledigt']}/{dz['gesamt']}",
               f"angefordert {dz['status']['Angefordert']} · eingegangen {dz['status']['Eingegangen']} · "
               f"überfällig {dz['ueberfaellig']}", "warn" if dz["ueberfaellig"] else ""),
        _karte("Vorläufiger Score", "—" if not vq or vq["score"] is None else f"{vq['score']:.0f} / 100",
               "nur Stufe 2, Abdeckung 5 Kriterien" if vq else "Vorqualifizierung noch nicht berechnet",
               "warn" if vq and vq["ko"] else ""),
        _karte("Offene Rückfragen", len(rf), f"an Inhaber: {sum(r['an'] == 'inhaber' for r in rf)}"),
    ] + _finanz_karten(a) + _pruef_karten(a)
    _raster(karten)
    if vq and vq["ko"]:
        st.warning("Ausschlusskriterium aus dem Zielprofil erfüllt: " +
                   "; ".join(p["text"] for p in vq["pruefungen"] if p["status"] == "verletzt"))
    if GEPLANT:
        st.markdown("**Weitere Prüfbereiche**")
        _raster([_karte(t, f"Etappe {e}", "In Etappe " + e + " geplant", "geplant") for t, e in GEPLANT])
        st.caption("Graue Karten sind noch nicht umgesetzt und haben keine Funktion.")
    st.caption("Schnittstellen zu ERP- oder Handwerkersoftware sind nicht vorhanden – Daten kommen über Dateien "
               "bzw. manuelle Erfassung.")


def _finanz_karten(a):
    from handwerk import finanzen as F
    from handwerk import kennzahlen as KZ
    from handwerk import regeln as R
    js = F.jahre(a)
    if not js:
        return [_karte("Finanzen", "—", "noch keine Jahreswerte (Bereich Finanzen)")]
    kz = KZ.berechnen(a, js[-1])
    m = kz["ebit_marge"]["wert"]
    lw = KZ.liquiditaetswarnung(a)
    tr = R.pruefen(a)["treffer"]
    return [
        _karte("Geschäftsjahre", f"{js[0]}–{js[-1]}" if len(js) > 1 else js[0], f"{len(js)} Jahr(e) erfasst"),
        _karte(f"EBIT-Marge {js[-1]}", "—" if m is None else f"{m:.1f} %".replace(".", ","), "aus Jahreswerten"),
        _karte("Profitabel, aber illiquide", lw["status"], "; ".join(lw["gruende"])[:80],
               "warn" if lw["status"] == "ja" else ""),
        _karte("Prüfregel-Treffer", len(tr), " · ".join(t["regel"] for t in tr), "warn" if tr else "ok"),
    ]


def _pruef_karten(a):
    from handwerk import anlagen as AN
    from handwerk import besichtigung as BS
    from handwerk import finanzen as F
    from handwerk import kennzahlen as KZ
    from handwerk import normalisierung as N
    from handwerk import organisation as O
    karten = []
    ix = O.index(a, _profil())
    if ix["wert"] is not None:
        karten.append(_karte("Inhaberabhängigkeit", f"{ix['wert']:.0f} / 100",
                             ix["einstufung"] + (" · vorläufig" if ix["vorlaeufig"] else ""),
                             "warn" if ix["wert"] > 60 else ""))
    js = F.jahre(a)
    if js and N.liste(a):
        e4 = N.wasserfall(a, js[-1])["stufen"]["E4"]
        karten.append(_karte(f"E4 {js[-1]} (Kaufpreisbasis)", "—" if e4 is None else f"{e4:,.0f} €".replace(",", "."),
                             f"{len(N.liste(a))} Bereinigung(en)"))
    if AN.liste(a):
        inv = AN.investitionsstau(a, KZ.stichtag(a))
        karten.append(_karte("Investitionsstau 12 Monate", f"{inv['horizonte'][12]:,.0f} €".replace(",", "."),
                             f"überfällig {len(inv['ueberfaellig'])} · unvollständig {len(inv['unvollstaendig'])}",
                             "warn" if inv["ueberfaellig"] else ""))
    z = BS.zusammenfassung(a)
    if z["anzahl"]:
        karten.append(_karte("Mängel (Besichtigung)", z["je_art"]["dokumentierter_mangel"],
                             f"Priorität hoch: {z['maengel_kosten']['hoch']:,.0f} €".replace(",", "."),
                             "warn" if z["maengel_kosten"]["hoch"] or z["maengel_ohne_kosten"] else ""))
    from handwerk import scoring as SC
    sc = SC.bewerten(a, _profil())
    if sc["score"] is not None:
        lo, hi = sc["bandbreite"]
        karten.append(_karte("Score" + (" (vorläufig)" if sc["nicht_abschliessend"] else ""), f"{sc['score']:.0f} / 100",
                             f"Bandbreite {lo:.0f}–{hi:.0f} · {sc['klasse']}", "warn" if sc["nicht_abschliessend"]
                             or sc["deckel"] else "ok"))
    rf = sc["redflags"]
    if rf["k1_bestaetigt"] or rf["k1_verdacht"] or rf["k2_offen"] or rf["unklassifiziert"]:
        karten.append(_karte("Red Flags", f"K1 {len(rf['k1_bestaetigt'])} · K2 {len(rf['k2_offen'])}",
                             f"Verdacht K1 {len(rf['k1_verdacht'])} · nicht klassifiziert {len(rf['unklassifiziert'])}",
                             "warn"))
    bs = a.get("bewertung_status")
    if bs:                                              # nur Status, Betraege bleiben im Bewertungsteil
        karten.append(_karte("Bewertung (Stufe 6)", f"{len(bs['verfahren'])} Verfahren",
                             ("Grenzpreis berechnet" if bs["grenzpreis"] else "Grenzpreis offen")
                             + (f" · Finanzierung {bs['finanzierung']}" if bs["finanzierung"] else ""),
                             "ok" if bs["grenzpreis"] and bs["kapitalbedarf"] else "warn"))
    return karten


def _stufe1(a):
    st.markdown("##### Stufe 1 – Erstkontakt und Unternehmensanlage")
    st.caption("\\* = Pflicht für die Freigabe von Stufe 1. Wenn etwas nicht bekannt ist: Status „unbekannt“ mit "
               "Begründung – nie eine Zahl raten.")
    _cluster_mix(a)
    _fragen_formular(a, K.fragen_fuer(stufe=1, cluster=P.cluster_der_akte(a)), "s1", pflicht_stufe=1)


def _cluster_mix(a):
    darf = bool(_rollen())
    with st.expander("Geschäftsmodell-Mix (Cluster) und Bilanzierung"):
        st.caption("Bestimmt, welche Fragen und Unterlagen erscheinen. Das Hauptgewerk zählt immer mit.")
        mix = a["kopf"].get("cluster_anteile") or {}
        df = pd.DataFrame([{"Cluster": f"{c} – {n}", "Umsatzanteil %": float(mix.get(c, 0) or 0)}
                           for c, n in K.CLUSTER.items()])
        with st.form(f"{S}mix_{_token()}"):
            neu = st.data_editor(df, disabled=["Cluster"] if darf else True, hide_index=True, width="stretch",
                                 column_config={"Umsatzanteil %": st.column_config.NumberColumn(min_value=0, max_value=100)})
            opts = ["unbekannt", "bilanz", "euer"]
            bil = st.selectbox("Bilanzierung", opts, opts.index(a["kopf"].get("bilanzierung", "unbekannt")),
                               format_func={"unbekannt": "unbekannt (aus Rechtsform ableiten)", "bilanz": "Bilanz",
                                            "euer": "Einnahmenüberschussrechnung"}.get, disabled=not darf)
            if st.form_submit_button("Übernehmen", disabled=not darf):
                werte = {r["Cluster"].split(" – ")[0]: float(r["Umsatzanteil %"] or 0) for r in neu.to_dict("records")}
                werte = {k: v for k, v in werte.items() if v > 0}
                summe = sum(werte.values())
                if werte and abs(summe - 100) > 0.5:
                    st.error(f"Die Anteile ergeben {summe:.0f} % statt 100 %.")
                else:
                    a1 = P.kopf_setzen(a, "cluster_anteile", werte, nutzer=_nutzer_name(), rolle=_rolle_text())
                    a2 = P.kopf_setzen(a, "bilanzierung", bil, nutzer=_nutzer_name(), rolle=_rolle_text())
                    if a1 or a2:
                        _geaendert()
                        st.success("Übernommen.")


def _stufe2(a):
    st.markdown("##### Stufe 2 – Automatische Vorqualifizierung")
    fr = [f for f in K.fragen_fuer(stufe=2, cluster=P.cluster_der_akte(a)) if f["id"] not in AUTOMATISCH]
    _fragen_formular(a, fr, "s2", pflicht_stufe=2)
    st.markdown("**Abgleich mit dem Zielprofil**")
    if st.button("🔄 Vorqualifizierung berechnen", key=S + "vq", disabled=not _rollen()):
        erg = V.berechnen(a, _profil())
        V.uebernehmen(a, erg, nutzer=_nutzer_name(), rolle=_rolle_text())
        _geaendert()
    vq = a.get("vorqualifizierung")
    if not vq:
        st.info("Noch nicht berechnet.")
        return
    symbol = {"ok": "✅", "verletzt": "⛔", "unklar": "❔"}
    st.dataframe(pd.DataFrame([{"Prüfung": p["pruefung"], "Ergebnis": symbol[p["status"]] + " " + p["status"],
                                "Erläuterung": p["text"]} for p in vq["pruefungen"]]),
                 hide_index=True, width="stretch")
    kat = K.kriterium_nach_id()
    _raster([_karte("Vorläufiger Score", "—" if vq["score"] is None else f"{vq['score']:.0f} / 100",
                    f"Abdeckung {vq['abdeckung']:.0f} % der 5 Kriterien", "warn" if vq["ko"] else "")] +
            [_karte(f"{kid} {kat[kid]['kriterium'][:38]}", "unbekannt" if n is None else f"{n} / 5", "")
             for kid, n in vq["noten"].items()])
    st.caption(f"{vq['hinweis']} Berechnet am {_datum(vq['berechnet_am'])} mit Profil „{vq['profil']}“. "
               "Schwellen: Vorgaben ohne Branchenquelle (kriterien.csv).")
    if vq["ko"]:
        alt = a["stufen"]["2"].get("ausnahme_ko", "")
        neu = st.text_area("Begründete Ausnahme (sonst keine Freigabe von Stufe 2)", alt, key=f"{S}ko_{_token()}",
                           disabled=not _rollen())
        if neu != alt and st.button("Ausnahme speichern", key=S + "ko_ok"):
            P.stufe_feld_setzen(a, 2, "ausnahme_ko", neu.strip(), nutzer=_nutzer_name(), rolle=_rolle_text())
            _geaendert()
            st.rerun()


def _finanzen(a):
    import handwerk_finanzen_ui as FU
    FU.seite(a)


def _stufe4(a):
    import handwerk_finanzen_ui as FU
    FU.detailpruefung(a)


def _organisation(a):
    import handwerk_organisation_ui as OU
    OU.seite(a)


def _bereinigung(a):
    import handwerk_pruefung_ui as PU
    PU.bereinigung(a)


def _anlagen(a):
    import handwerk_pruefung_ui as PU
    PU.anlagen(a)


def _besichtigung(a):
    import handwerk_pruefung_ui as PU
    PU.besichtigung(a)


def _stufe3(a):
    st.markdown("##### Stufe 3 – Vertraulichkeit und Datenanforderung")
    _fragen_formular(a, K.fragen_fuer(stufe=3, cluster=P.cluster_der_akte(a)), "s3", pflicht_stufe=3)
    _unterlagen(a)


def _unterlagen(a):
    darf = bool(_rollen())
    st.markdown("**Unterlagen**")
    liste = D.liste(a)
    dz = D.zusammenfassung(a)
    st.caption(f"{dz['gesamt']} für diesen Betrieb relevante Unterlagen (nach Gewerk, Rechtsform, Bilanzierung). "
               f"Erledigt (geprüft/nicht erforderlich): {dz['erledigt']} · überfällig: {dz['ueberfaellig']}. "
               "Fehlende Unterlagen senken später die Bewertungssicherheit.")
    c1, c2, c3 = st.columns([1.2, 1, 1])
    bis = c1.selectbox("Anfordern bis Stufe", [3, 4], 1, key=S + "anf_bis")
    frist = c2.date_input("Frist", datetime.date.today() + datetime.timedelta(days=21), key=S + "anf_frist",
                          format="DD.MM.YYYY")
    if c3.button("📨 Alle noch nicht angeforderten anfordern", key=S + "anf", disabled=not darf):
        ids = [d["id"] for d in liste if d["anfordern_ab_stufe"] <= bis]
        n = D.anfordern(a, ids, frist.isoformat(), nutzer=_nutzer_name(), rolle=_rolle_text())
        if n:
            _geaendert()
        st.success(f"{n} Unterlage(n) angefordert.")
        liste = D.liste(a)
    kat = st.multiselect("Kategorie", sorted({d["kategorie"] for d in liste}), key=S + "dok_kat")
    nur = st.checkbox("Nur offene/überfällige", key=S + "dok_offen")
    zeigen = [d for d in liste if (not kat or d["kategorie"] in kat)
              and (not nur or d["status"] in D.OFFEN or d["ueberfaellig"])]
    df = pd.DataFrame([{"ID": d["id"], "Unterlage": d["dokument"], "ab Stufe": d["anfordern_ab_stufe"],
                        "Status": d["status"],
                        "Frist": datetime.date.fromisoformat(d["frist"]) if d["frist"] else None,
                        "Bemerkung": d["bemerkung"], "Dateien": len(d["dateien"]),
                        "⚠": "überfällig" if d["ueberfaellig"] else ""} for d in zeigen])
    if df.empty:
        st.info("Keine Unterlagen in dieser Auswahl.")
        return
    with st.form(f"{S}dok_{_token()}"):
        ed = st.data_editor(df, hide_index=True, width="stretch", key=S + "dok_ed",
                            disabled=True if not darf else ["ID", "Unterlage", "ab Stufe", "Dateien", "⚠"],
                            column_config={"Status": st.column_config.SelectboxColumn(options=list(P.DOK_STATUS),
                                                                                      required=True),
                                           "Frist": st.column_config.DateColumn(format="DD.MM.YYYY")})
        if st.form_submit_button("💾 Änderungen übernehmen", disabled=not darf):
            n = 0
            for z in ed.to_dict("records"):
                fr = z["Frist"]
                fr = fr.isoformat()[:10] if hasattr(fr, "isoformat") and not pd.isna(fr) else ""
                n += P.dokument_setzen(a, z["ID"], status=z["Status"], frist=fr, bemerkung=str(z["Bemerkung"] or ""),
                                       nutzer=_nutzer_name(), rolle=_rolle_text())
            if n:
                _geaendert()
            st.success(f"{n} Unterlage(n) geändert.")
    with st.expander("📎 Datei an eine Unterlage anhängen"):
        st.caption("Die Datei wird verschlüsselt in der Akte gespeichert (max. 10 MB je Datei, 45 MB gesamt). "
                   "Es gibt keine automatische Inhaltserkennung – die Zuordnung treffen Sie.")
        did = st.selectbox("Unterlage", [d["id"] for d in liste],
                           format_func=lambda i: f"{i} – {K.dokument_nach_id()[i]['dokument']}", key=S + "anh_dok")
        up = st.file_uploader("Datei", type=[e.strip(".") for e in P.DATEI_TYPEN], key=f"{S}anh_up_{_token()}")
        if st.button("Anhängen", key=S + "anh_ok", disabled=not (up and darf)):
            try:
                P.datei_anhaengen(a, did, up.name, up.getvalue(), nutzer=_nutzer_name(), rolle=_rolle_text())
                _geaendert()
                st.success("Angehängt.")
            except P.ProzessFehler as e:
                _fehler(e)
        for h in (a["dokumente"].get(did) or {}).get("dateien", []):
            info = a["dateien"].get(h, {})
            c1, c2 = st.columns([3, 1])
            c1.download_button(f"⬇️ {info.get('name')} ({info.get('groesse', 0) / 1024:.0f} KB)", P.datei_inhalt(a, h),
                               file_name=info.get("name", "datei"), key=f"{S}dl_{h[:12]}")
            if c2.button("Entfernen", key=f"{S}rm_{h[:12]}", disabled=not darf):
                P.datei_entfernen(a, did, h, nutzer=_nutzer_name(), rolle=_rolle_text())
                _geaendert()
                st.rerun()


def _fragebogen(a):
    st.markdown("##### Fragebogen für den Inhaber")
    st.caption("Der Inhaber hat keinen Zugang zur Anwendung. Er erhält einen Fragebogen als Excel (zum Ausfüllen) "
               "und PDF (zum Ausdrucken). Enthalten sind nur Fragen, die er beantworten kann, angeforderte "
               "Unterlagen und Rückfragen an ihn – **keine** Noten, Einschätzungen, Scores, Preise oder internen Notizen.")
    c1, c2 = st.columns([2, 1])
    stufen = c1.multiselect("Fragen aus Stufe", [1, 2, 3, 4, 5], [1, 4], key=S + "fb_stufen",
                            format_func=lambda n: f"{n} – {K.STUFEN[n]}")
    nur_offen = c2.checkbox("Nur unbeantwortete", True, key=S + "fb_offen")
    d = X.inhalt(a, set(stufen), nur_offen)
    st.write(f"{len(d['fragen'])} Fragen · {len(d['unterlagen'])} angeforderte Unterlagen · "
             f"{len(d['rueckfragen'])} Rückfragen")
    if st.button("📄 Fragebogen erzeugen", key=S + "fb_erzeugen", disabled=not stufen):
        try:
            _ss()[S + "fb_dateien"] = (X.excel(a, set(stufen), nur_offen), X.pdf(a, set(stufen), nur_offen))
            AU.anhaengen(a["audit"], nutzer=_nutzer_name(), rolle=_rolle_text(), objekt="export/inhaber",
                              aktion="Fragebogen erzeugt", neu={"stufen": sorted(stufen), "fragen": len(d["fragen"])})
            _geaendert()
        except Exception as e:                    # z. B. fehlendes openpyxl
            st.error(f"Fragebogen konnte nicht erzeugt werden ({type(e).__name__}).")
    if _ss().get(S + "fb_dateien"):
        xl, pdf = _ss()[S + "fb_dateien"]
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", a["kopf"]["name"])[:30]
        c1, c2 = st.columns(2)
        c1.download_button("⬇️ Excel", xl, file_name=f"Fragebogen_{name}.xlsx", key=S + "fb_xl",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        c2.download_button("⬇️ PDF", pdf, file_name=f"Fragebogen_{name}.pdf", key=S + "fb_pdf", mime="application/pdf")
    st.divider()
    st.markdown("**Ausgefüllten Fragebogen einlesen**")
    up = st.file_uploader("Excel-Fragebogen", type=["xlsx"], key=f"{S}fb_up_{_token()}")
    if up and st.button("Einlesen", key=S + "fb_lesen"):
        try:
            _ss()[S + "import"] = X.importieren(a, up.getvalue())
        except ValueError as e:
            _fehler(e)
    vs = _ss().get(S + "import")
    if vs is None:
        return
    if not vs:
        st.info("Keine ausgefüllten Antworten gefunden.")
        return
    df = pd.DataFrame([{"übernehmen": not (v["konflikt"] or v["fehler"] or v["gleich"]), "ID": v["id"],
                        "Frage": v["frage"][:80], "bisher": v["alt_anzeige"], "neu": v["neu_anzeige"],
                        "Hinweis": v["fehler"] or ("Konflikt mit bisherigem Wert" if v["konflikt"] else
                                                   ("unverändert" if v["gleich"] else ""))} for v in vs])
    st.caption("Vorschläge prüfen: Konflikte und fehlerhafte Zeilen sind nicht vorausgewählt. Übernommene Werte "
               "erhalten die Herkunft „Inhaberaussage“.")
    ed = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}imp_ed_{_token()}",
                        disabled=["ID", "Frage", "bisher", "neu", "Hinweis"])
    if st.button("✅ Ausgewählte übernehmen", key=S + "imp_ok", disabled=not _rollen()):
        ids = {z["ID"] for z in ed.to_dict("records") if z["übernehmen"]}
        n = X.uebernehmen(a, vs, ids, nutzer=_nutzer_name(), rolle=_rolle_text())
        _ss()[S + "import"] = None
        if n:
            _geaendert()
        st.success(f"{n} Antwort(en) übernommen.")


def _rueckfragen(a):
    st.markdown("##### Rückfragen")
    darf = bool(_rollen())
    st.caption("Rückfragen „an Inhaber“ gehen in den Fragebogen-Export. „Intern“ (z. B. an Steuerberater) nie.")
    with st.form(f"{S}rf_neu_{_token()}", clear_on_submit=True):
        text = st.text_area("Neue Rückfrage")
        c1, c2 = st.columns(2)
        an = c1.selectbox("An", ["inhaber", "intern"], format_func={"inhaber": "Inhaber", "intern": "intern"}.get)
        fid = c2.selectbox("Bezug (optional)", [""] + [f["id"] for f in K.fragen()])
        if st.form_submit_button("Anlegen", disabled=not darf):
            try:
                P.rueckfrage_anlegen(a, text, an=an, frage_id=fid, nutzer=_nutzer_name(), rolle=_rolle_text())
                _geaendert()
            except P.ProzessFehler as e:
                _fehler(e)
    for r in sorted(a["rueckfragen"], key=lambda r: (r["status"] != "offen", r["nr"])):
        with st.container(border=True):
            st.markdown(f"**R-{r['nr']}** · an {r['an']} · {r['status']}" +
                        (f" · Bezug {r['frage_id']}" if r.get("frage_id") else "") + f"  \n{html.escape(r['text'])}")
            if r["status"] == "offen":
                ant = st.text_input("Antwort", key=f"{S}rf_a_{r['nr']}_{_token()}", disabled=not darf)
                if st.button("Als beantwortet markieren", key=f"{S}rf_ok_{r['nr']}", disabled=not (darf and ant.strip())):
                    P.rueckfrage_beantworten(a, r["nr"], ant.strip(), nutzer=_nutzer_name(), rolle=_rolle_text())
                    _geaendert()
                    st.rerun()
            else:
                st.caption(f"Antwort: {r['antwort']}")


def _freigaben(a):
    st.markdown("##### Stufen und Freigaben")
    p = _profil()
    vier = p.get("vier_augen", True)
    st.caption("Vier-Augen-Prinzip: " + ("aktiv – freigeben darf nicht, wer eingereicht hat." if vier else
                                         "ausgeschaltet (Einzelbetrieb) – wird bei jeder Freigabe vermerkt."))
    rollen = _rollen()
    for n in range(1, 11):
        s = a["stufen"][str(n)]
        ver, frei, etappe = P.STUFEN_ROLLEN[n]
        with st.expander(f"Stufe {n} – {K.STUFEN[n]} · {P.STATUS[s['status']]}", expanded=(n == P.aktuelle_stufe(a))):
            st.caption("Verantwortlich: " + ", ".join(P.ROLLEN[r] for r in ver) + " · Freigabe: " +
                       ", ".join(P.ROLLEN[r] for r in frei))
            if n > P.UMGESETZT_BIS:
                st.info(f"In Etappe {etappe} geplant.")
                continue
            ok, hind = P.freigabe_moeglich(a, n)
            for h in hind:
                st.markdown(f"- {html.escape(h)}")
            offen = P.offene_pflichtfragen(a, n)
            if offen:
                st.caption("Offen: " + ", ".join(f["id"] for f in offen[:20]) + (" …" if len(offen) > 20 else ""))
            if s.get("freigabe"):
                fg = s["freigabe"]
                st.success(f"Freigegeben von {fg['von']} ({fg['rolle']}) am {_datum(fg['am'])}"
                           + ("" if fg.get("vier_augen") else " – ohne Vier-Augen-Prinzip"))
            begr = st.text_input("Begründung / Vermerk", key=f"{S}fg_b_{n}_{_token()}")
            c1, c2, c3, c4 = st.columns(4)
            try:
                if c1.button("Einreichen", key=f"{S}fg_e_{n}", disabled=not ok or s["status"] in ("zur_freigabe", "freigegeben")):
                    P.einreichen(a, n, nutzer=_nutzer_name(), rollen=rollen)
                    _geaendert()
                    st.rerun()
                if c2.button("Freigeben", key=f"{S}fg_f_{n}", disabled=s["status"] != "zur_freigabe"):
                    P.freigeben(a, n, nutzer=_nutzer_name(), rollen=rollen, vier_augen=vier, begruendung=begr)
                    _geaendert()
                    st.rerun()
                if c3.button("Zurückweisen", key=f"{S}fg_z_{n}", disabled=s["status"] not in ("zur_freigabe", "freigegeben")):
                    P.zurueckweisen(a, n, nutzer=_nutzer_name(), rollen=rollen, begruendung=begr)
                    _geaendert()
                    st.rerun()
                if c4.button("Zurückstellen", key=f"{S}fg_r_{n}", disabled=s["status"] == "zurueckgestellt"):
                    P.stufe_sonderstatus(a, n, "zurueckgestellt", nutzer=_nutzer_name(), rollen=rollen, begruendung=begr)
                    _geaendert()
                    st.rerun()
            except P.ProzessFehler as e:
                _fehler(e)


def _personal(a):
    import handwerk_personal_ui as PU
    PU.seite(a)


def _recht(a):
    import handwerk_recht_ui as RU
    RU.seite(a)


def _markt(a):
    import handwerk_strategie_ui as MU
    MU.seite(a)


def _prozesse(a):
    import handwerk_prozesse_ui as ZU
    ZU.seite(a)


def _risiken(a):
    import handwerk_risiko_ui as RU
    RU.seite(a)


def _beteiligung(a):
    import handwerk_beteiligung_ui as BU
    BU.seite(a)


def _entscheidung(a):
    import handwerk_entscheidung_ui as EU
    EU.seite(a)


def _integration(a):
    import handwerk_integration_ui as IU
    IU.seite(a)


def _monitoring(a):
    import handwerk_monitoring_ui as MU
    MU.seite(a)


def _verbund(a):
    import handwerk_verbund_ui as VU
    VU.seite(a)


def _scoring(a):
    import handwerk_scoring_ui as SU
    SU.seite(a)


def _bewertungsteil(a):
    import handwerk_bewertung_ui as BU
    BU.bereich(a)


def _verlauf(a):
    st.markdown("##### Änderungsverlauf")
    ok, nr = A.audit_ok(a)
    st.markdown("✅ Kette schlüssig (SHA-256)." if ok else f"⚠️ Kette ab Eintrag {nr} gebrochen.")
    zeilen = [{"Nr": e["nr"], "Zeit": e["am"].replace("T", " "), "Benutzer": e["nutzer"], "Rolle": e["rolle"],
               "Objekt": e["objekt"], "Aktion": e["aktion"], "Begründung": e["begruendung"],
               "neu": _kurz(e.get("neu"))} for e in reversed(a["audit"][-300:])]
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")


def _kurz(x):
    if isinstance(x, dict) and "wert" in x:
        return W.anzeige(x)[:60]
    s = "" if x is None else str(x)
    return s[:60] + ("…" if len(s) > 60 else "")
