"""Bereich "Monitoring (Stufe 10)" der Handwerksbewertung (Etappe 6, FA-54): Monatswerte Ist/Plan, Plan-Ist-Vergleich,
Fruehwarnungen mit Bearbeitung und Nachpruefung der Aufnahmeentscheidung (Vier-Augen-Prinzip).
Rechnen: handwerk/monitoring.py.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import datetime

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import monitoring as MO

S = U.S
TEILE = ["Monatswerte", "Plan-Ist", "Frühwarnungen", "Nachprüfung"]


def seite(a):
    st.markdown("##### Monitoring (Stufe 10)")
    prof = U._profil()
    if MO.aufnahme_datum(a) is None:
        st.info("Die Akte ist noch nicht aufgenommen (Stufe 8 nicht freigegeben). Monatswerte können trotzdem "
                "erfasst werden; die Nachprüfung zählt ab der Freigabe von Stufe 8.")
    ws = MO.warnungen(a, prof)
    rot = sum(1 for w in ws if w["stufe"] == "rot" and not w["bearbeitet"])
    gelb = sum(1 for w in ws if w["stufe"] == "gelb" and not w["bearbeitet"])
    fl = MO.faellig(a, prof)
    U._raster([U._karte("Monate erfasst", str(len(MO.monate(a))), "Ist und/oder Plan"),
               U._karte("Rote Warnungen offen", str(rot), "unbearbeitet", "warn" if rot else "ok"),
               U._karte("Gelbe Warnungen offen", str(gelb), "unbearbeitet", "warn" if gelb else ""),
               U._karte("Nachprüfung", "fällig" if fl else "nicht fällig", "; ".join(fl)[:120] or
                        "jährlich bzw. bei Rot", "warn" if fl else "")])
    for h in MO.offene_kriterien(a, prof):
        st.caption("Offen für die Freigabe (Jahresreview): " + h)
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "mo_teil", label_visibility="collapsed")
    {TEILE[0]: _monatswerte, TEILE[1]: _plan_ist, TEILE[2]: _warnungen, TEILE[3]: _nachpruefung}[teil](a, prof)


def _monat_wahl(a, key):
    heute = datetime.date.today()
    vorschlag = f"{heute.year:04d}-{heute.month:02d}"
    ms = sorted(set(MO.monate(a)) | {vorschlag}, reverse=True)
    return st.selectbox("Monat", ms, key=S + key)


def _monatswerte(a, prof):
    c1, c2 = st.columns([1, 1])
    with c1:
        m = _monat_wahl(a, "mo_monat")
    with c2:
        neu = st.text_input("Anderer Monat (JJJJ-MM)", key=S + "mo_neu")
    monat = neu.strip() or m
    st.caption("Ist und Plan je Kennzahl, leer = nicht erfasst. Ohne Plan gibt es keinen Plan-Ist-Alarm. "
               "Bestandsgrößen zum Monatsende, alle anderen als Monatswert.")
    zeilen = {z["kennzahl"]: z for z in MO.plan_ist(a, monat)} if monat else {}
    df = st.data_editor(
        pd.DataFrame([{"Kennzahl": n, "Einheit": e, "Plan": (zeilen.get(k) or {}).get("plan"),
                       "Ist": (zeilen.get(k) or {}).get("ist")} for k, (n, e, _) in MO.KENNZAHLEN.items()]),
        column_config={"Plan": st.column_config.NumberColumn(), "Ist": st.column_config.NumberColumn()},
        disabled=["Kennzahl", "Einheit"], hide_index=True, width="stretch", key=f"{S}mo_ed_{monat}_{U._token()}")
    darf = bool(U._rollen() & MO.ERFASSEN_ROLLEN)
    if st.button("💾 Monat speichern", key=S + "mo_ok", disabled=not darf):
        keys = list(MO.KENNZAHLEN)
        ist = {keys[i]: z["Ist"] for i, z in enumerate(df.to_dict("records"))}
        plan = {keys[i]: z["Plan"] for i, z in enumerate(df.to_dict("records"))}
        try:
            if MO.monat_setzen(a, monat, ist, plan, nutzer=U._nutzer_name(), rolle=U._rolle_text()):
                U._geaendert()
                st.rerun()
            else:
                st.info("Keine Änderung.")
        except MO.MonitoringFehler as e:
            U._fehler(e)
    if not darf:
        st.caption("Erfassen: Beteiligungsmanager, Finanzanalyst oder Geschäftsführung.")


def _z(x, nach=0):
    return "" if x is None else MO._de(x, nach)


def _plan_ist(a, prof):
    if not MO.monate(a):
        st.info("Noch keine Monatswerte erfasst.")
        return
    m = _monat_wahl(a, "mo_pi_monat")
    st.dataframe(pd.DataFrame([{
        "Kennzahl": z["name"], "Einheit": z["einheit"], "Plan": _z(z["plan"]), "Ist": _z(z["ist"]),
        "Abweichung": _z(z["abweichung"]), "Abw. %": _z(z["abweichung_pct"], 1), "Vorjahr": _z(z["vorjahr"]),
        "ggü. Vorjahr %": _z(z["vorjahr_pct"], 1)} for z in MO.plan_ist(a, m)]), width="stretch", hide_index=True)
    np = MO.nicht_pruefbar(a, m, prof)
    if np:
        st.caption("Nicht prüfbar in diesem Monat: " + "; ".join(f"{k}: {v}" for k, v in np.items()))


def _warnungen(a, prof):
    st.caption("Regeln (Schwellen ohne Branchenquelle, im Verbundprofil änderbar): "
               + " · ".join(f"{k} {t}" for k, t in MO.regeln(prof).items()))
    ws = MO.warnungen(a, prof)
    if not ws:
        st.success("Keine Frühwarnung in den erfassten Monaten.")
        return
    st.dataframe(pd.DataFrame([{
        "Monat": w["monat"], "Regel": w["regel"], "Stufe": "🔴 rot" if w["stufe"] == "rot" else "🟡 gelb",
        "Befund": w["text"], "Bearbeitet": (w["bearbeitet"] or {}).get("begruendung", "")} for w in ws]),
        width="stretch", hide_index=True)
    with st.form(f"{S}mo_wf_{U._token()}"):
        k = st.selectbox("Warnung", [w["schluessel"] for w in ws])
        b = st.text_area("Begründung bzw. Maßnahme (Pflicht)")
        ok = st.form_submit_button("✔️ Als bearbeitet markieren", disabled=not U._rollen())
    if ok:
        try:
            if MO.warnung_bearbeiten(a, k, b, nutzer=U._nutzer_name(), rolle=U._rolle_text()):
                U._geaendert()
                st.rerun()
        except MO.MonitoringFehler as e:
            U._fehler(e)


def _nachpruefung(a, prof):
    st.caption("Fällig 12 Monate nach der Aufnahme bzw. der letzten bestätigten Nachprüfung und sofort, wenn eine "
               "rote Warnung seit 3 Monaten unbearbeitet ist (Vorgaben, im Verbundprofil änderbar). Das Ergebnis "
               "setzt die Geschäftsführung, eine zweite Person bestätigt. Die Aufnahmeentscheidung selbst wird dabei "
               "nicht geändert – bei „Neubewertung erforderlich“ ist sie im Bereich Entscheidung neu zu prüfen.")
    fl = MO.faellig(a, prof)
    for g in fl:
        st.warning("Fällig: " + g)
    xs = MO.daten(a)["nachpruefungen"]
    if xs:
        st.dataframe(pd.DataFrame([{
            "Am": x["am"][:10], "Ergebnis": x["ergebnis"], "Von": x["von"], "Begründung": x["begruendung"],
            "Maßnahmen": x["massnahmen"],
            "Bestätigt": f"{x['bestaetigung']['von']} {x['bestaetigung']['am'][:10]}" if x["bestaetigung"] else "offen"}
            for x in xs]), width="stretch", hide_index=True)
    rollen = U._rollen()
    with st.form(f"{S}mo_nf_{U._token()}"):
        erg = st.selectbox("Ergebnis", MO.ERGEBNIS)
        begr = st.text_area("Begründung (Pflicht)")
        mass = st.text_area("Maßnahmen (Pflicht bei „Maßnahmen erforderlich“)")
        ok = st.form_submit_button("⚖️ Nachprüfung festhalten", disabled=not (rollen & MO.SETZEN_ROLLEN))
    if ok:
        try:
            MO.nachpruefung_setzen(a, erg, begr, massnahmen=mass, anlass="; ".join(fl), nutzer=U._nutzer_name(),
                                   rollen=rollen)
            U._geaendert()
            st.rerun()
        except MO.MonitoringFehler as e:
            U._fehler(e)
    if MO.offene_nachpruefung(a):
        bb = st.text_input("Begründung der Bestätigung", key=S + "mo_bb")
        if st.button("✅ Nachprüfung bestätigen", key=S + "mo_np_ok", disabled=not (rollen & MO.BESTAETIGEN_ROLLEN)):
            try:
                MO.nachpruefung_bestaetigen(a, bb, nutzer=U._nutzer_name(), rollen=rollen,
                                            vier_augen=U._profil().get("vier_augen", True))
                U._geaendert()
                st.rerun()
            except MO.MonitoringFehler as e:
                U._fehler(e)
