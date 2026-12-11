"""Bereich "Entscheidung (Stufe 7–8)" der Handwerksbewertung (Etappe 5b): Entscheidungsvorlage, Statusvorschlag
nach 6.8, Status setzen (Geschaeftsfuehrung) und bestaetigen (zweite Person), Sperre, Vertrag & Umsetzung.
Rechnen: handwerk/entscheidung.py. Die Anwendung schlaegt nur vor; entscheiden autorisierte Personen.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Betraege nur bei entsperrtem Bewertungsteil.
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import beteiligung as BT
from handwerk import entscheidung as EN
from handwerk import kataloge as K
from handwerk import scoring as SC

S = U.S
TEILE = ["Entscheidungsvorlage", "Status & Bestätigung", "Vertrag & Umsetzung (Stufe 8)"]


def _p(x):
    return "—" if x is None else f"{x:.0f}"


def _kapitalbedarf():
    """Spitze des Kapitalbedarfs nur aus dem entsperrten Bewertungsteil, sonst None."""
    teil = U._ss().get(S + "bewertung")
    if not teil:
        return None
    from handwerk import bewertung as BW
    return BW.kapitalbedarf(U._ss()[S + "akte"], teil, U._profil())["spitze"]


def seite(a):
    st.markdown("##### Entscheidung (Stufe 7–8)")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "en_teil", label_visibility="collapsed")
    prof = U._profil()
    e = SC.bewerten(a, prof)
    v = EN.vorschlag(a, prof, _kapitalbedarf(), e)
    {TEILE[0]: _vorlage, TEILE[1]: _status, TEILE[2]: _umsetzung}[teil](a, e, v)


def _vorlage(a, e, v):
    d = EN.daten(a)
    U._raster([
        U._karte("Gesamtscore", _p(e["score"]), f"Bandbreite {_p(e['bandbreite'][0])}–{_p(e['bandbreite'][1])}"),
        U._karte("Klassifizierung", e["klasse"] or "—", "; ".join(e["deckel"]) or ""),
        U._karte("Datenqualität", _p(e["datenqualitaet"]), ""),
        U._karte("Vorschlag 6.8", v["status"], v["regel"], "warn" if v["status"] not in EN.EMPFEHLUNG else "ok"),
        U._karte("Entscheidung", d.get("status") or "offen",
                 "endgültig" if d.get("endgueltig") else ("nicht bestätigt" if d.get("status") else ""),
                 "ok" if d.get("endgueltig") else "warn")])
    if e["nicht_abschliessend"]:
        st.warning("NICHT ABSCHLIESSEND BEWERTBAR: " + "; ".join(e["nicht_abschliessend"]))
    for x in e.get("existenzbedrohend") or []:
        st.error(f"Existenzbedrohendes Einzelrisiko {x} (Bereich Risiken & Maßnahmen).")
    st.markdown("**Teilscores**")
    st.dataframe(pd.DataFrame([{"Teilscore": k, "Punkte": _p(t["punkte"]), "Hinweis": t.get("grund") or t.get("hinweis", "")}
                               for k, t in e["teilscores"].items()]), hide_index=True, width="stretch")
    rf = e["redflags"]
    st.markdown(f"**Red Flags**: Klasse 1 bestätigt {', '.join(rf['k1_bestaetigt']) or '—'} · Klasse 1 Verdacht "
                f"{', '.join(rf['k1_verdacht']) or '—'} · Klasse 2 offen {', '.join(rf['k2_offen']) or '—'}")
    bt = BT.eignung(a, U._profil())
    st.markdown("**Beteiligungsmodelle (Empfehlung)**: " + (" · ".join(bt["rang"]) or "noch keines geeignet"))
    teil = U._ss().get(S + "bewertung")
    if teil:
        from handwerk import bewertung as BW
        gp = BW.grenzpreis(a, teil, U._profil())
        st.markdown(f"**Bewertungsteil (entsperrt)**: Kapitalbedarf-Spitze {BW.eur(_kapitalbedarf())} · "
                    f"Grenzpreis {BW.eur(gp.get('grenzpreis'))}")
    else:
        st.caption("Beträge (Kaufpreis, Grenzpreis, Kapitalbedarf) stehen nur im Bewertungsteil 🔒; entsperren, um "
                   "sie hier einzublenden und die Budgetregel zu prüfen.")
    st.markdown("**Vorschlagslogik 6.8** (erste zutreffende Zeile)")
    st.dataframe(pd.DataFrame([{"Bedingung": z["bedingung"],
                                "trifft zu": {True: "ja", False: "nein", None: "nicht prüfbar"}[z["trifft"]],
                                "Hinweis": z["hinweis"], "Vorschlag": z["vorschlag"]} for z in v["zeilen"]]),
                 hide_index=True, width="stretch")
    if v["nicht_pruefbar"]:
        st.info("Vor dem Vorschlag nicht prüfbar: " + "; ".join(v["nicht_pruefbar"]) + ".")
    st.caption("Der Vorschlag ist keine Entscheidung. Den Status setzt die Geschäftsführung Gruppe mit Begründung; "
               "endgültig wird er erst durch die Bestätigung einer zweiten Person.")


def _status(a, e, v):
    d = EN.daten(a)
    rollen = U._rollen()
    if d.get("status"):
        st.markdown(f"**Aktueller Status:** {d['status']} – gesetzt von {d['von']} ({d['rolle']}) am {d['am'][:10]}"
                    + (f"; bestätigt von {d['bestaetigung']['von']} am {d['bestaetigung']['am'][:10]}"
                       if d.get("bestaetigung") else " – **nicht endgültig**"))
        st.caption("Begründung: " + d["begruendung"] + (f" · Auflagen: {d['auflagen']}" if d.get("auflagen") else ""))
    g = EN.sperre(a)
    if g:
        st.error("Sperre (6.8): " + " ".join(g))
    with st.form(f"{S}en_form_{U._token()}"):
        st.markdown(f"Vorschlag der Anwendung: **{v['status']}** ({v['regel']})")
        status = st.selectbox("Status", EN.STATUS, EN.STATUS.index(d.get("status") or v["status"]))
        begr = st.text_area("Begründung (Pflicht)", d.get("begruendung", "") if d.get("status") else "")
        aufl = st.text_area("Auflagen (Pflicht bei „unter Auflagen“)", d.get("auflagen", ""))
        ok = st.form_submit_button("⚖️ Status setzen", disabled=not (rollen & EN.SETZEN_ROLLEN))
    if ok:
        try:
            EN.setzen(a, status, begr, auflagen=aufl, vorschlag_status=v["status"], nutzer=U._nutzer_name(),
                      rollen=rollen)
            U._geaendert()
            st.rerun()
        except EN.EntscheidungFehler as x:
            U._fehler(x)
    if not (rollen & EN.SETZEN_ROLLEN):
        st.caption("Status setzen: nur Rolle Geschäftsführung Gruppe.")
    if d.get("status") and not d.get("endgueltig"):
        bb = st.text_input("Begründung der Bestätigung", key=S + "en_bb")
        if st.button("✅ Bestätigen (endgültig)", key=S + "en_ok", disabled=not (rollen & EN.BESTAETIGEN_ROLLEN)):
            try:
                EN.bestaetigen(a, bb, nutzer=U._nutzer_name(), rollen=rollen,
                               vier_augen=U._profil().get("vier_augen", True))
                U._geaendert()
                st.rerun()
            except EN.EntscheidungFehler as x:
                U._fehler(x)


def _umsetzung(a, e, v):
    d = EN.daten(a)
    st.caption("Stufe 8: Kaufpreismechanik, Garantien, Wettbewerbsverbot; alle zwingenden Maßnahmen mit Nachweis "
               "erledigt; Verträge durch Fachleute freigegeben (außerhalb der Anwendung, Vermerk mit Datum).")
    for h in EN.offene_kriterien(a, 8):
        st.warning(h)
    U._fragen_formular(a, [f for f in K.fragen() if f["pflicht_stufe"] == 8], "en_s8", pflicht_stufe=8)
    u = d.get("umsetzung") or {}
    with st.form(f"{S}en_vt_{U._token()}"):
        text = st.text_input("Vermerk Vertragsfreigabe (wer, welche Verträge)", u.get("vertraege", ""))
        datum = st.text_input("Datum der Freigabe (JJJJ-MM-TT)", u.get("datum", ""))
        ok = st.form_submit_button("💾 Vermerk speichern", disabled=not U._rollen())
    if ok:
        try:
            EN.vertraege_vermerken(a, text, datum, nutzer=U._nutzer_name(), rolle=U._rolle_text())
            U._geaendert()
            st.rerun()
        except EN.EntscheidungFehler as x:
            U._fehler(x)
