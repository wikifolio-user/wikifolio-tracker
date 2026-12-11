"""Bereich "Beteiligungsmodelle" der Handwerksbewertung (Etappe 5a, FA-38): Akzeptanz des Verkaeufers (MOD-01..04),
Noten 0-5 je Modell und Pruefmerkmal mit Begruendung, Eignungsempfehlung. Rechnen: handwerk/beteiligung.py.
Die Empfehlung ersetzt keine Entscheidung durch autorisierte Personen.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import beteiligung as BT
from handwerk import kataloge as K

S = U.S
TEILE = ["Bewertung der Modelle", "Angaben des Verkäufers"]


def seite(a):
    st.markdown("##### Beteiligungsmodelle (Stufe 6)")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "bt_teil", label_visibility="collapsed")
    if teil == TEILE[1]:
        st.caption("MOD-01 steuert die Empfehlung: Ein vom Verkäufer nicht akzeptiertes Modell wird nicht empfohlen.")
        U._fragen_formular(a, [K.fragen_nach_id()[f] for f in ("MOD-01", "MOD-02", "MOD-03", "MOD-04")], "bt_mod")
        return
    _bewertung(a)


def _bewertung(a):
    prof = U._profil()
    e = BT.eignung(a, prof)
    akz = e["akzeptiert"]
    U._raster([
        U._karte("Akzeptiert (MOD-01)", "nicht erfasst" if akz is None else f"{len(akz)} von {len(BT.MODELLE)}",
                 "" if akz is not None else "unter „Angaben des Verkäufers“", "" if akz is not None else "warn"),
        U._karte("Bewertet", str(sum(1 for z in e["zeilen"] if z["anzahl"])), f"von {len(BT.MODELLE)} Modellen"),
        U._karte("Geeignet", str(sum(1 for z in e["zeilen"] if z["empfehlung"] == "geeignet")),
                 " · ".join(e["rang"][:3]) or "—")])
    st.caption(f"Empfehlung = gleich gewichteter Durchschnitt aller {len(e['merkmale'])} Merkmale (erst wenn alle "
               f"benotet sind): ab {BT.GEEIGNET_AB:g} geeignet, ab {BT.BEDINGT_AB:g} bedingt geeignet, sonst "
               "ungeeignet – Schwellen sind Vorgaben ohne Quelle. Die Empfehlung ist keine Entscheidung; die "
               "Aufnahmeentscheidung treffen autorisierte Personen.")
    st.dataframe(pd.DataFrame([{
        "Modell": z["modell"], "Akzeptiert": "—" if z["akzeptiert"] is None else ("ja" if z["akzeptiert"] else "nein"),
        "Noten": f"{z['anzahl']}/{len(e['merkmale'])}",
        "Durchschnitt": "—" if z["schnitt"] is None else f"{z['schnitt']:.2f}".replace(".", ","),
        "Empfehlung": z["empfehlung"], "Hinweis": z["grund"]} for z in e["zeilen"]]), hide_index=True, width="stretch")

    st.markdown("**Noten je Modell und Merkmal** (" + BT.NOTE_HILFE + ")")
    zeilen = [{"Modell": z["modell"], **{m: z["noten"].get(m) for m in e["merkmale"]}, "Begründung": z["begruendung"]}
              for z in e["zeilen"]]
    darf = bool(U._rollen())
    df = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch", disabled=["Modell"] if darf else True,
                        key=f"{S}bt_ed_{U._token()}",
                        column_config={m: st.column_config.NumberColumn(m, min_value=0, max_value=5, step=1)
                                       for m in e["merkmale"]})
    if st.button("💾 Noten übernehmen", key=S + "bt_ok", type="primary", disabled=not darf):
        n, fehler = 0, False
        try:
            for z in df.astype(object).where(df.notna(), None).to_dict("records"):
                n += BT.bewertung_setzen(a, z["Modell"], {m: z[m] for m in e["merkmale"]}, z["Begründung"],
                                         nutzer=U._nutzer_name(), rolle=U._rolle_text(), profil=prof)
        except BT.BeteiligungFehler as x:
            U._fehler(x)
            fehler = True
        if n:
            U._geaendert()
            st.success(f"{n} Modell(e) gespeichert.")
            if not fehler:
                st.rerun()
