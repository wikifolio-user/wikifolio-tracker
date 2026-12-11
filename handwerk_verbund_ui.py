"""Bereich "Abschlussbericht & Verbund" der Handwerksbewertung (Etappe 5d): Abschlussbericht (PDF, Excel,
Managementpraesentation), Vergleich/Rangliste mehrerer Akten (FA-51) und Holding-Dashboard (FA-53).
Rechnen: handwerk/bericht.py und handwerk/verbund.py.

Weitere Akten werden mit ihrem Passwort geoeffnet; in der Sitzung bleibt nur eine Momentaufnahme ohne Detaildaten.
DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import io
import re

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import akte as A
from handwerk import bericht as B
from handwerk import bewertung as BW
from handwerk import prozess as P
from handwerk import verbund as V

S = U.S
TEILE = ["Abschlussbericht", "Vergleich & Rangliste", "Holding-Dashboard"]


def seite(a):
    st.markdown("##### Abschlussbericht & Verbund")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "vb_teil", label_visibility="collapsed")
    {TEILE[0]: _bericht, TEILE[1]: _vergleich, TEILE[2]: _dashboard}[teil](a)


def _bewertungsteil():
    """Entsperrter Bewertungsteil der aktuellen Akte, nur fuer berechtigte Rollen."""
    if not (U._rollen() & P.BEWERTUNGSTEIL_ROLLEN):
        return None
    t = U._ss().get(S + "bewertung")
    return BW.teil_ergaenzen(t) if t is not None and U._ss().get(S + "bw_schluessel") else None


def _dateiname(a):
    return re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "_", a["kopf"]["name"]).strip("_")[:40] or "akte"


def _bericht(a):
    teil = _bewertungsteil()
    st.caption(f"{len(B.KAPITEL)} Kapitel aus den erfassten und berechneten Werten; fehlende Angaben stehen als "
               "„nicht erfasst“ im Bericht. Jede Seite trägt „Vertraulich – intern“ und den Stichtag. "
               + ("Beträge aus dem Bewertungsteil sind enthalten." if teil is not None else
                  "Ohne entsperrten Bewertungsteil (Bereich „Bewertungsteil 🔒“) fehlen die Kapitel 35–38 mit "
                  "Beträgen."))
    with st.expander("Kapitelübersicht"):
        st.markdown("\n".join(f"{i}. {t}" for i, t in enumerate(B.KAPITEL, 1)))
    if st.button("📄 Bericht erzeugen", key=S + "vb_erzeugen"):
        prof = U._profil()
        try:
            U._ss()[S + "vb_dateien"] = {"pdf": B.pdf(a, prof, teil), "xlsx": B.excel(a, prof, teil),
                                        "folien": B.folien_pdf(a, prof, teil)}
        except Exception as e:  # noqa: BLE001 – Anzeige statt Absturz, keine Meldung nach aussen
            U._fehler(e)
    d = U._ss().get(S + "vb_dateien")
    if d:
        n = _dateiname(a)
        c1, c2, c3 = st.columns(3)
        c1.download_button("⬇️ Bericht (PDF)", d["pdf"], file_name=f"Abschlussbericht_{n}.pdf",
                           mime="application/pdf", key=S + "vb_pdf")
        c2.download_button("⬇️ Tabellen (Excel)", d["xlsx"], file_name=f"Abschlussbericht_{n}.xlsx", key=S + "vb_xl",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        c3.download_button("⬇️ Präsentation (PDF 16:9)", d["folien"], file_name=f"Praesentation_{n}.pdf",
                           mime="application/pdf", key=S + "vb_folien")
        st.caption("Die Dateien sind nicht verschlüsselt – nur intern weitergeben.")


def _liste():
    return U._ss().setdefault(S + "vb_liste", [])


def _aufnehmen(s):
    liste = [x for x in _liste() if x["name"] != s["name"]]
    liste.append(s)
    U._ss()[S + "vb_liste"] = liste


def _vergleich(a):
    prof = U._profil()
    st.caption("Weitere Akten mit ihrem Passwort öffnen. Behalten wird nur eine Momentaufnahme (Score, Status, "
               "Kennzahlen) – keine Antworten, Dokumente oder Personen. Beträge aus dem Bewertungsteil nur, wenn "
               "dessen Passwort angegeben wird. Gleichnamige Akten werden ersetzt.")
    if st.button("➕ Aktuelle Akte aufnehmen", key=S + "vb_aktuell"):
        _aufnehmen(V.momentaufnahme(a, prof, _bewertungsteil()))
    with st.form(S + "vb_form", clear_on_submit=True):
        datei = st.file_uploader("Weitere Akte (.hwakte)", type=["hwakte"], key=S + "vb_up")
        c1, c2 = st.columns(2)
        pw = c1.text_input("Passwort der Akte", type="password", key=S + "vb_pw")
        bpw = c2.text_input("Passwort Bewertungsteil (optional)", type="password", key=S + "vb_bpw")
        if st.form_submit_button("Akte hinzufügen") and datei and pw:
            try:
                x = A.akte_laden(datei.getvalue(), pw)
                t = None
                if bpw and x.get("bewertung_blob") and (U._rollen() & P.BEWERTUNGSTEIL_ROLLEN):
                    t = BW.teil_ergaenzen(A.bewertung_entschluesseln(x["bewertung_blob"], bpw))
                _aufnehmen(V.momentaufnahme(x, prof, t))
                del x, t
            except A.AkteFehler as e:
                U._fehler(e)
    liste = _liste()
    if not liste:
        st.info("Noch keine Akte im Vergleich.")
        return
    r = V.rangliste(liste, prof)
    df = pd.DataFrame([{
        "Rang": x["rang"], "Akte": x["name"], "Stufe": x["stufe"], "Score": x["score"],
        "Bandbreite": f"{x['bandbreite'][0]:.0f}–{x['bandbreite'][1]:.0f}" if x["score"] is not None else "",
        "Klasse": x["klasse"] or "", "Datenqualität": x["datenqualitaet"], "K1": x["k1"], "K2 offen": x["k2"],
        "Vorschlag": x["vorschlag"], "Entscheidung": x["entscheidung"] + (" ✔" if x["endgueltig"] else ""),
        "Umsatz": x["umsatz"], "EBIT": x["ebit"], "Kapitalbedarf": x["kapitalbedarf"], "Grenzpreis": x["grenzpreis"],
        "Stichtag": x["stichtag"], "Hinweise": "; ".join(x["hinweise"])} for x in r])
    st.dataframe(df, width="stretch", hide_index=True)
    st.caption("Rang nach Gesamtscore. Nur Zeilen ohne Hinweis sind voll vergleichbar (Stichtag aktuell, "
               "abschließend bewertet, keine Demo-Daten). Der Rang ist keine Entscheidung.")
    c1, c2 = st.columns(2)
    buf = io.BytesIO()
    df.to_excel(buf, index=False, sheet_name="Rangliste")
    c1.download_button("⬇️ Rangliste (Excel, intern)", buf.getvalue(), file_name="Rangliste.xlsx", key=S + "vb_rl",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if c2.button("Vergleich leeren", key=S + "vb_leeren"):
        U._ss()[S + "vb_liste"] = []
        st.rerun()


def _e(x):
    return "—" if x is None else BW.eur(x)


def _dashboard(a):
    liste = _liste()
    if not liste:
        st.info("Das Dashboard rechnet mit den Akten aus „Vergleich & Rangliste“ – dort zuerst Akten aufnehmen.")
        return
    d = V.dashboard(liste, U._profil())
    pl, vb, kp, sy, ig = d["pipeline"], d["verbund"], d["kapital"], d["synergien"], d["integration"]
    st.markdown("###### Pipeline")
    U._raster([U._karte("In Prüfung", str(pl["anzahl"]), "Akten vor Abschluss Stufe 8"),
               U._karte("Empfohlen", str(pl["empfohlen"]), "Status „Aufnahme (unter Auflagen) empfohlen“")]
              + [U._karte(f"Stufe {k}", str(v), "Akten") for k, v in pl["je_stufe"].items()])
    st.markdown("###### Verbund (aufgenommene Betriebe)")
    U._raster([U._karte("Betriebe", str(vb["anzahl"]), "Stufen 1–8 freigegeben"),
               U._karte("Umsatz", _e(vb["umsatz"]["summe"]), f"{vb['umsatz']['fehlt']} ohne Wert", "warn"),
               U._karte("EBIT", _e(vb["ebit"]["summe"]), f"{vb['ebit']['fehlt']} ohne Wert", "warn")])
    st.caption("Gruppensummen: " + vb["hinweis"] + ".")
    st.markdown("###### Kapital, Synergien, Integration")
    U._raster([
        U._karte("Kapitalbedarf Pipeline", _e(kp["bedarf_pipeline"]["summe"]),
                 f"{kp['bedarf_pipeline']['fehlt']} ohne Bewertungsteil"),
        U._karte("Investitionsbudget", _e(kp["budget"]), "Verbundprofil (invest_max)"),
        U._karte("Spielraum", _e(kp["spielraum"]), "Budget − Bedarf", "warn" if (kp["spielraum"] or 0) < 0 else ""),
        U._karte("Synergien geplant", _e(sy["geplant"]["summe"]), "gewichtet, €/Jahr"),
        U._karte("Synergien realisiert", _e(sy["realisiert"]["summe"]), "€/Jahr"),
        U._karte("Integration Rest", "—" if ig["rest_pt"] is None else f"{ig['rest_pt']:,.0f} PT".replace(",", "."),
                 "freie Kapazität − Bedarf Pipeline", "warn" if (ig["rest_pt"] or 0) < 0 else "")])
    st.caption("Kapital: " + kp["hinweis"] + ".")
