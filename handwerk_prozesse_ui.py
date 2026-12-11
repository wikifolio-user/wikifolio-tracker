"""Bereich "Prozesse & IT" der Handwerksbewertung: Prozessraster PRZ-01 (25 Prozesse × 8 Dimensionen),
Kopfmonopole, IT-Checkliste mit Reifegrad und IT-Angaben IT-01 ... IT-08. Rechnen: handwerk/prozesse.py.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import kataloge as K
from handwerk import prozesse as PZ
from handwerk import scoring as SC

S = U.S
TEILE = ["Prozessraster", "Kopfmonopole", "IT & Digitalisierung"]
NA = "n. a."
KOPF = "nur im Kopf von"


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _z(x, nk=1):
    return "—" if x is None else f"{x:.{nk}f}".replace(".", ",")


def _fragen(a, ids, key):
    fn = K.fragen_nach_id()
    U._fragen_formular(a, [fn[i] for i in ids], key)


def _vorschlag(a, kids):
    kr = SC.kriterien(a, U._profil())
    st.dataframe(pd.DataFrame([{"Kriterium": k, "Bezeichnung": kr[k]["kriterium"],
                                "Note": "—" if kr[k]["note"] is None else str(kr[k]["note"]), "Quelle": kr[k]["quelle"],
                                "Grundlage": (kr[k]["auto"] or {}).get("eingang") or kr[k]["grund"]} for k in kids]),
                 hide_index=True, width="stretch")


def seite(a):
    st.markdown("##### Prozesse & IT (Stufe 4–5)")
    st.caption("Noten 0–5, höher = reifer. Schwellen und die gleiche Gewichtung der IT-Checkliste sind Vorgaben ohne "
               "Branchenquelle.")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "pz_teil", label_visibility="collapsed")
    {"Prozessraster": _raster, "Kopfmonopole": _kopf, "IT & Digitalisierung": _it}[teil](a)


def _raster(a):
    st.caption("Je Prozess und Dimension eine Note 0–5. Fehleranfälligkeit: 5 = kaum Fehler. Prozesse, die im "
               "Gewerk nicht vorkommen, als n. a. markieren – sie zählen nicht im Durchschnitt. „nur im Kopf von“: "
               "Kennung der Person (z. B. MA-07 oder Inhaber).")
    r = PZ.raster_lesen(a)
    df = pd.DataFrame([{"Prozess": f"{pid} {name}", NA: bool((r.get(pid) or {}).get("na")),
                        **{d: ((r.get(pid) or {}).get("noten") or {}).get(d) for d in PZ.DIMENSIONEN},
                        KOPF: (r.get(pid) or {}).get("kopf") or ""} for pid, name in PZ.PROZESSE.items()])
    nc = st.column_config.NumberColumn(min_value=0, max_value=5, step=1, format="%d")
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}pz_ras_{U._token()}",
                         disabled=["Prozess"] if darf else True,
                         column_config={NA: st.column_config.CheckboxColumn(NA),
                                        KOPF: st.column_config.TextColumn(KOPF),
                                        **{d: nc for d in PZ.DIMENSIONEN}})
    if st.button("💾 Prozessraster übernehmen", key=S + "pz_ras_ok", disabled=not darf):
        try:
            zeilen = {z["Prozess"].split(" ")[0]: {"na": bool(z[NA]), "noten": {d: z[d] for d in PZ.DIMENSIONEN},
                                                   "kopf": z[KOPF]} for z in neu.to_dict("records")}
            if PZ.raster_setzen(a, zeilen, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except PZ.ProzessFehler as e:
            U._fehler(e)
    x = PZ.raster(a)
    U._raster([U._karte("Ø Prozessreife", _z(x["mittel"], 2), f"{x['bewertet']} von {x['zutreffend']} Prozessen",
                        "" if x["ausreichend"] else "warn")]
              + [U._karte(d, _z(v), "Ø je Dimension") for d, v in x["je_dimension"].items()])
    if x["schwaechste"]:
        st.caption("Schwächste Prozesse: " + " · ".join(f"{z['id']} {z['name']} Ø {_z(z['mittel'])}"
                                                        for z in x["schwaechste"]))
    _vorschlag(a, ["PRZ-01"])


def _kopf(a):
    st.caption("Prozesse, die nur eine Person beherrscht. Gezählt wird jeder Prozess einmal – aus PRZ-02 und aus der "
               "Spalte „nur im Kopf von“ des Prozessrasters.")
    with st.expander("Kopfmonopole und Verbesserungen bearbeiten (PRZ-02, PRZ-03)", expanded=True):
        _fragen(a, ["PRZ-02", "PRZ-03"], "pz_kopf")
    km = PZ.kopfmonopole(a)
    if km:
        st.dataframe(pd.DataFrame([{"Prozess": k["prozess"], "Person(en)": ", ".join(k["personen"]) or "—",
                                    "Quelle": ", ".join(k["quelle"])} for k in km]), hide_index=True, width="stretch")
    elif PZ.kopfmonopole_bekannt(a):
        st.caption("Keine Kopfmonopole erfasst.")
    _vorschlag(a, ["PRZ-02", "MIT-05", "INH-01"])


def _it(a):
    st.markdown("**IT-Checkliste → IT-Reifegrad 0–100 (PRZ-03)**")
    st.caption("Jeder Punkt zählt gleich. Unbekannte Punkte ergeben eine Spanne (unbekannt = nein bzw. ja); liegen "
               "beide Enden in verschiedenen Noten, bleibt PRZ-03 offen, bis die Punkte geklärt sind.")
    c = PZ.it_check(a)
    df = pd.DataFrame([{"Punkt": f"{k} {t}", "Antwort": c.get(k) or ""} for k, t in PZ.IT_CHECKLISTE.items()])
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}pz_it_{U._token()}",
                         disabled=["Punkt"] if darf else True,
                         column_config={"Antwort": st.column_config.SelectboxColumn(
                             "Antwort", options=["", *PZ.IT_ANTWORTEN])})
    if st.button("💾 IT-Checkliste übernehmen", key=S + "pz_it_ok", disabled=not darf):
        try:
            if PZ.it_check_setzen(a, {z["Punkt"].split(" ")[0]: z["Antwort"] for z in neu.to_dict("records")}, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except PZ.ProzessFehler as e:
            U._fehler(e)
    rg = PZ.it_reifegrad(a)
    u = PZ.it_uebersicht(a)
    U._raster([
        U._karte("IT-Reifegrad", f"{rg['min']:.0f}" if not rg["offen"] else f"{rg['min']:.0f}–{rg['max']:.0f}",
                 f"{rg['ja']} ja, {rg['nein']} nein, {len(rg['offen'])} offen", "warn" if rg["offen"] else ""),
        U._karte("Software (IT-01)", str(u["software"]), "Einträge"),
        U._karte("Software- und Lizenzkosten", f"{u['kosten_jahr']:,.0f} €".replace(",", "."), "je Jahr (IT-01, IT-05)"),
        U._karte("Lizenzen nicht übertragbar", str(len(u["nicht_uebertragbar"])), ", ".join(u["nicht_uebertragbar"]) or "—",
                 "warn" if u["nicht_uebertragbar"] else ""),
        U._karte("Kein vollständiger Export", str(len(u["kein_export"])), ", ".join(u["kein_export"]) or "—",
                 "warn" if u["kein_export"] else "")])
    with st.expander("IT-Angaben bearbeiten (IT-01 … IT-08)"):
        _fragen(a, ["IT-01", "IT-02", "IT-03", "IT-04", "IT-05", "IT-06", "IT-07", "IT-08"], "pz_it_f")
    st.caption("PRZ-05 (Datenportabilität, Lizenzen) und PRZ-06 (Datensicherung, IT-Sicherheit) bewertet der Prüfer "
               "manuell unter Risiken & Scoring – die Angaben oben sind die Grundlage.")
    _vorschlag(a, ["PRZ-03", "PRZ-05", "PRZ-06"])
