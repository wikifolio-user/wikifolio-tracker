"""Bereich "Recht & Steuern" der Handwerksbewertung (Etappe 4a): Pruefpunkte RE-01 ... RE-20 und ST-01 ... ST-07 mit
Status, Befund und fachlicher Freigabe (Rechtsberatung bzw. Steuerberater, Vier-Augen-Prinzip). Rechnen und Regeln:
handwerk/pruefpunkte.py. Die Anwendung beurteilt keine Rechtsfragen; sie haelt fest, was Fachleute feststellen.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import pruefpunkte as PP
from handwerk import prozess as P
from handwerk import werte as W

S = U.S
MODULE = {"RE": "Recht / Handwerksrecht", "ST": "Steuern"}


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _pflicht(p):
    return "—" if p is None else f"S{p}"


def seite(a):
    st.markdown("##### Recht & Steuern (Stufe 4)")
    st.caption("Je Prüfpunkt Status und Befund; danach gibt eine Fachperson frei (Recht: Rechtsberatung, Steuern: "
               "Steuerberater) – eine andere Person als die bewertende. Jede Änderung hebt die Freigabe auf. "
               "Ein Verdacht ist keine Tatsache; die Anwendung beurteilt keine Rechtsfragen.")
    ub = PP.uebersicht(a)
    offen = PP.offene_kriterien(a, 4)
    U._raster([
        U._karte("Erfasst", f"{sum(p['erfasst'] for p in ub)} / {len(ub)}", "Prüfpunkte"),
        U._karte("Kritisch", str(sum(p["status"] == "kritisch" for p in ub)), "Red Flags R-02/R-04/R-13 prüfen",
                 "warn" if any(p["status"] == "kritisch" for p in ub) else ""),
        U._karte("Fachlich freigegeben", str(sum(bool(p["freigabe"]) for p in ub)), "Vier-Augen-Prinzip"),
        U._karte("Offen für Stufe 4", str(len(offen)), "Freigabebedingung", "warn" if offen else "ok")])
    modul = st.radio("Modul", list(MODULE), horizontal=True, key=S + "pp_modul", format_func=MODULE.get,
                     label_visibility="collapsed")
    zeilen = [p for p in ub if p["id"].startswith(modul + "-")]
    st.dataframe(pd.DataFrame([{
        "ID": p["id"], "Prüfpunkt": p["frage"], "Pflicht": _pflicht(p["pflicht_stufe"]), "Kriterium": p["kriterium"],
        "Status": ("—" if not p["erfasst"] else PP.STATUS.get(p["status"], "nicht klassifiziert")),
        "Befund": p["befund"] or (p["roh"] or ""),
        "Freigabe": f"{p['freigabe']['von']} ({P.ROLLEN[p['freigabe']['rolle']]})" if p["freigabe"] else ""}
        for p in zeilen]), hide_index=True, width="stretch")
    for x in offen:
        st.caption("• " + x)
    pid = st.selectbox("Prüfpunkt bearbeiten", [p["id"] for p in zeilen], key=S + "pp_wahl",
                       format_func=lambda i: f"{i} · {next(p['frage'] for p in zeilen if p['id'] == i)}")
    _formular(a, pid)


def _formular(a, pid):
    darf = _darf()
    x = PP.lesen(a, pid) or {}
    if x.get("roh"):
        st.info(f"Freitext (z. B. aus dem Inhaber-Fragebogen): {x['roh'][:500]} – bitte klassifizieren.")
    stati = list(PP.STATUS)
    herk = list(W.HERKUNFT)
    with st.form(f"{S}pp_form_{pid}_{U._token()}"):
        c1, c2 = st.columns(2)
        status = c1.selectbox("Status", stati, stati.index(x["status"]) if x.get("status") in stati else 1,
                              format_func=PP.STATUS.get, disabled=not darf)
        h = c2.selectbox("Herkunft", herk, herk.index(x["herkunft"]) if x.get("herkunft") in herk else 0,
                         format_func=W.HERKUNFT.get, disabled=not darf)
        befund = st.text_area("Befund / Begründung (Pflicht außer bei „unauffällig“)",
                              x.get("befund") or x.get("roh") or "", disabled=not darf)
        beleg = st.text_input("Beleg (Dokument, Datum)", x.get("beleg") or "", disabled=not darf)
        ok = st.form_submit_button("💾 Prüfpunkt speichern", disabled=not darf, type="primary")
    if ok:
        try:
            if PP.setzen(a, pid, status=status, befund=befund, herkunft=h, beleg=beleg, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except PP.PruefpunktFehler as e:
            U._fehler(e)
    if x.get("freigabe"):
        f = x["freigabe"]
        st.success(f"Fachlich freigegeben von {f['von']} ({P.ROLLEN[f['rolle']]}) am {f['am'][:10]}.")
    elif x.get("status") and x["status"] != "offen":
        r = PP.freigabe_rolle(pid)
        st.caption(f"Bewertet von {x.get('von') or '—'}. Fachfreigabe durch die Rolle {P.ROLLEN[r]}.")
        if st.button("✅ Fachlich freigeben", key=S + "pp_frei", disabled=not darf):
            try:
                PP.freigeben(a, pid, nutzer=U._nutzer_name(), rollen=U._rollen(),
                             vier_augen=U._profil().get("vier_augen", True), rolle=U._rolle_text())
                U._geaendert()
                st.rerun()
            except PP.PruefpunktFehler as e:
                U._fehler(e)
