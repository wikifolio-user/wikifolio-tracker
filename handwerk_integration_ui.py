"""Bereich "Integration (Stufe 9)" der Handwerksbewertung (Etappe 5c, FA-49): Checklisten Tag 1 / 30 / 100 Tage /
12 Monate mit Verantwortlichem, Frist, Status und Nachweis; Festlegung zentral/eigenstaendig je Prozess.
Rechnen: handwerk/integration.py.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import integration as IG
from handwerk import prozesse as PZ

S = U.S
TEILE = ["Checklisten", "Prozesse zentral/eigenständig"]


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def seite(a):
    st.markdown("##### Integration (Stufe 9)")
    prof = U._profil()
    s = IG.stand(a, prof)
    U._raster([U._karte(ph, f"{x['erledigt']}/{len(x['zeilen'])}", "erledigt bzw. entfällt",
                        "ok" if x["erledigt"] == len(x["zeilen"]) else "")
               for ph, x in s["phasen"].items()]
              + [U._karte("Prozesse festgelegt", f"{len(PZ.PROZESSE) - len(s['offen_prozesse'])}/{len(PZ.PROZESSE)}",
                          f"{s['zentral']} zentralisiert")])
    for h in IG.offene_kriterien(a, prof):
        st.caption("Offen für die Freigabe: " + h)
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "ig_teil", label_visibility="collapsed")
    darf = bool(U._rollen())
    if teil == TEILE[0]:
        ph = st.selectbox("Phase", IG.PHASEN, key=S + "ig_phase")
        st.caption("Checkliste: Vorschlag dieser Anwendung (im Verbundprofil änderbar); die Akte behält ihre Liste ab "
                   "dem ersten Eintrag. „erledigt“ braucht einen Nachweis, „entfällt“ eine Begründung.")
        df = st.data_editor(
            pd.DataFrame([{"Punkt": z["punkt"], "Verantwortlich": z["verantwortlich"], "Frist": z["frist"],
                           "Status": z["status"], "Nachweis / Begründung": z["nachweis"]}
                          for z in s["phasen"][ph]["zeilen"]]),
            hide_index=True, width="stretch", disabled=["Punkt"] if darf else True,
            key=f"{S}ig_ed_{ph}_{U._token()}",
            column_config={"Status": st.column_config.SelectboxColumn(options=list(IG.STATUS), required=True)})
        if st.button("💾 Checkliste übernehmen", key=S + "ig_ok", type="primary", disabled=not darf):
            _speichern(a, [lambda z=z: IG.punkt_setzen(
                a, ph, z["Punkt"], verantwortlich=z["Verantwortlich"], frist=z["Frist"], status=z["Status"] or "offen",
                nachweis=z["Nachweis / Begründung"], nutzer=U._nutzer_name(), rolle=U._rolle_text(), profil=prof)
                for z in _records(df)])
    else:
        st.caption("Je Prozess: zentralisieren (Verbund übernimmt) oder bewusst eigenständig – Begründung Pflicht.")
        df = st.data_editor(
            pd.DataFrame([{"ID": pid, "Prozess": name,
                           "Festlegung": (s["prozesse"][pid] or {}).get("festlegung"),
                           "Begründung": (s["prozesse"][pid] or {}).get("begruendung", "")}
                          for pid, name in PZ.PROZESSE.items()]),
            hide_index=True, width="stretch", disabled=["ID", "Prozess"] if darf else True,
            key=f"{S}ig_pz_{U._token()}",
            column_config={"Festlegung": st.column_config.SelectboxColumn(options=list(IG.FESTLEGUNG))})
        if st.button("💾 Festlegungen übernehmen", key=S + "ig_pz_ok", type="primary", disabled=not darf):
            _speichern(a, [lambda z=z: IG.prozess_setzen(a, z["ID"], z["Festlegung"], z["Begründung"],
                                                          nutzer=U._nutzer_name(), rolle=U._rolle_text())
                           for z in _records(df)])


def _speichern(a, schritte):
    n, fehler = 0, False
    for f in schritte:
        try:
            n += bool(f())
        except IG.IntegrationFehler as x:
            U._fehler(x)
            fehler = True
    if n:
        U._geaendert()
        st.success(f"{n} Eintrag/Einträge gespeichert.")
        if not fehler:
            st.rerun()
