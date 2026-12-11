"""Bereich "Risiken & Scoring" der Handwerksbewertung (Etappe 3c): Ergebnis in der festen Reihenfolge 6.1
(Red Flags -> Datenlage -> Score mit Bandbreite -> Klassifizierung), Kriteriennoten mit Uebersteuerung und
n. a.-Freigabe im Vier-Augen-Prinzip, Red-Flag-Register mit Klassen und Massnahmen. Rechnen: handwerk/scoring.py
und handwerk/redflags.py (deterministisch, getestet).

Den Entscheidungsstatus schlaegt die Anwendung erst mit Stufe 7 vor (Etappe 5); entscheiden tun Menschen.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Betraege aus dem Bewertungsteil erscheinen
hier nicht - nur die Noten PRE-01/02/05.
"""
import html

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import redflags as RF
from handwerk import scoring as SC
from handwerk import werte as W

S = U.S
TEILE = ["Ergebnis", "Kriterien", "Red Flags"]


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _p(x):
    return "—" if x is None else f"{x:.0f}"


def seite(a):
    st.markdown("##### Risiken & Scoring")
    st.caption("Reihenfolge: Ausschlussprüfung (Red Flags Klasse 1) → Datenlage → Score mit Bandbreite → "
               "Klassifizierung. Ein guter Score hebt ein zwingendes Aufnahmehindernis nie auf. Alle Schwellen sind "
               "Vorgaben ohne Branchenquelle.")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "sc_teil", label_visibility="collapsed")
    erg = SC.bewerten(a, U._profil())
    {"Ergebnis": _ergebnis, "Kriterien": _kriterien, "Red Flags": _redflags}[teil](a, erg)


# ---------------------------------------------------------------- Ergebnis

def _ergebnis(a, erg):
    rf = erg["redflags"]
    st.markdown("**1 · Ausschlussprüfung**")
    if rf["k1_bestaetigt"]:
        st.error("Bestätigte Klasse-1-Red-Flag (zwingendes Aufnahmehindernis): " + ", ".join(rf["k1_bestaetigt"]))
    elif rf["k1_verdacht"]:
        st.warning("Klasse 1 im Status „Verdacht, ungeprüft“: " + ", ".join(rf["k1_verdacht"])
                   + " – sperrt die Aufnahme bis zur Klärung, senkt den Score nicht.")
    else:
        st.success("Keine offene Red Flag der Klasse 1.")
    if rf["unklassifiziert"]:
        st.warning(f"{len(rf['unklassifiziert'])} ausgelöste Red Flag(s) noch nicht klassifiziert (Teil „Red Flags“).")
    st.markdown("**2 · Datenlage**")
    if erg["nicht_abschliessend"]:
        st.markdown('<div class="hw-band">NICHT ABSCHLIESSEND BEWERTBAR – Score nur vorläufig</div>',
                    unsafe_allow_html=True)
        for g in erg["nicht_abschliessend"]:
            st.caption("• " + g)
    st.markdown("**3 · Score und 4 · Klassifizierung**")
    lo, hi = erg["bandbreite"]
    U._raster([
        U._karte("Score", _p(erg["score"]) + " / 100", f"Bandbreite {_p(lo)}–{_p(hi)} (unbekannt = 0 bzw. 5)",
                 "warn" if erg["nicht_abschliessend"] else "ok"),
        U._karte("Datenqualität", _p(erg["datenqualitaet"]) + " / 100", f"Minimum {SC.DATENQUALITAET_MIN:.0f}",
                 "warn" if erg["datenqualitaet"] < SC.DATENQUALITAET_MIN else ""),
        U._karte("Klassifizierung", erg["klasse"] or "—", ("vorläufig · " if erg["nicht_abschliessend"] else "")
                 + ("gedeckelt" if erg["klasse"] != erg["klasse_roh"] else "ohne Deckel"),
                 "warn" if erg["deckel"] else ""),
        U._karte("Red Flags", f"K1 {len(rf['k1_bestaetigt'])} · K2 {len(rf['k2_offen'])}",
                 f"{len(RF.register(a))} im Register")])
    for d in erg["deckel"]:
        st.caption("Deckel: " + d)
    if erg.get("existenzbedrohend"):
        st.error("Existenzbedrohende Einzelrisiken (unabhängig vom Score): " + ", ".join(erg["existenzbedrohend"])
                 + " – Details im Bereich Risiken & Maßnahmen.")
    if erg["kooperation"]:
        st.caption("Kooperation ohne Kapital: Bereich PRE entfällt, KOO zählt (Gewicht 5).")
    if erg["cluster"]:
        st.caption("Gewichtsfaktoren nach Cluster: " + ", ".join(f"{c} {v * 100:.0f} %" for c, v in erg["cluster"].items()))
    st.dataframe(pd.DataFrame([{"Bereich": f"{b} {d['name']}", "Gewicht": round(d["gewicht"], 2),
                                "Punkte": _p(d["punkte"]), "Abdeckung": f"{d['abdeckung']:.0f} %",
                                "bewertbar": "ja" if d["bewertbar"] else "nein (Lücke)",
                                "bewertet/unbekannt/n. a.": f"{d['n_bewertet']}/{d['n_unbekannt']}/{d['n_na']}"}
                               for b, d in erg["bereiche"].items()]), hide_index=True, width="stretch")
    st.markdown("**Teilscores**")
    st.dataframe(pd.DataFrame([{"Teilscore": k, "Punkte": _p(v["punkte"]), "Hinweis": v.get("hinweis") or v["grund"]}
                               for k, v in erg["teilscores"].items()]), hide_index=True, width="stretch")
    st.caption("Den Entscheidungsstatus (6.8) schlägt die Anwendung mit Stufe 7 vor (Etappe 5). Die Entscheidung "
               "treffen berechtigte Personen mit Begründung – nie der Algorithmus allein.")


# ---------------------------------------------------------------- Kriterien

def _kriterien(a, erg):
    kr = erg["kriterien"]
    bs = erg["bereiche"]
    b = st.selectbox("Bereich", list(bs), key=S + "sc_bereich",
                     format_func=lambda x: f"{x} {bs[x]['name']} – {_p(bs[x]['punkte'])} P., Abdeckung "
                                           f"{bs[x]['abdeckung']:.0f} %")
    ids = [k for k, r in kr.items() if r["bereich"] == b]
    st.dataframe(pd.DataFrame([{
        "ID": k, "Kriterium": kr[k]["kriterium"], "Gew.": kr[k]["gewicht"],
        "Note": "—" if kr[k]["note"] is None else str(kr[k]["note"]),
        "Status": {"na_offen": "n. a. (Freigabe offen)"}.get(kr[k]["status"], SC.STATUS.get(kr[k]["status"])),
        "Quelle": kr[k]["quelle"],
        "Vorschlag": _vorschlag(kr[k]),
        "Grund": kr[k]["grund"]} for k in ids]), hide_index=True, width="stretch")
    darf = _darf()
    kid = st.selectbox("Kriterium bearbeiten", ids, key=S + "sc_kid",
                       format_func=lambda k: f"{k} · {kr[k]['kriterium']}")
    r = kr[kid]
    st.caption(f"Anker: 0 = {r['anker'][0]} · 3 = {r['anker'][1]} · 5 = {r['anker'][2]}")
    if r["auto"] and r["auto"]["note"] is not None:
        st.caption(f"Automatischer Vorschlag: Note {r['auto']['note']} – {r['auto']['formel']}: {r['auto']['eingang']}")
    elif r["auto"]:
        st.caption("Automatisch nicht ableitbar: " + r["auto"]["grund"])
    e = r["eintrag"] or {}
    with st.form(f"{S}sc_form_{kid}_{U._token()}"):
        c1, c2, c3 = st.columns(3)
        status = c1.selectbox("Status", list(SC.STATUS), list(SC.STATUS).index(e.get("status", "bewertet")),
                              format_func=SC.STATUS.get, disabled=not darf)
        noten = ["—", 0, 1, 2, 3, 4, 5]
        n_alt = e.get("note") if e else (r["auto"] or {}).get("note")
        note = c2.selectbox("Note", noten, noten.index(n_alt) if n_alt in noten[1:] else 0,
                            format_func=lambda x: x if x == "—" else f"{x} – {SC.SKALA[x]}", disabled=not darf)
        sich = c3.selectbox("Sicherheit", SC.SICHERHEIT, SC.SICHERHEIT.index(e.get("sicherheit", "mittel")),
                            disabled=not darf)
        gl = st.selectbox("Grundlage (Herkunft des Nachweises)", SC.GRUNDLAGEN,
                          SC.GRUNDLAGEN.index(e["grundlage"]) if e.get("grundlage") in SC.GRUNDLAGEN else 0,
                          format_func=W.HERKUNFT.get, disabled=not darf)
        nachweis = st.text_input("Nachweis (Verweis auf Antwort/Dokument)", e.get("nachweis", ""), disabled=not darf)
        begr = st.text_area("Begründung (Pflicht; bei Übersteuerung des Vorschlags besonders wichtig)",
                            e.get("begruendung", ""), disabled=not darf)
        ok = st.form_submit_button("💾 Eintragen", disabled=not darf, type="primary")
    if ok:
        try:
            if SC.note_setzen(a, kid, status=status, note=None if note == "—" else note, grundlage=gl,
                              nachweis=nachweis, begruendung=begr, sicherheit=sich, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except SC.ScoringFehler as x:
            U._fehler(x)
    c1, c2 = st.columns(2)
    if e and c1.button("Eintrag entfernen (zurück zum Vorschlag)", key=S + "sc_weg", disabled=not darf):
        SC.eintrag_loeschen(a, kid, begruendung="zurück zum Vorschlag", **_wer())
        U._geaendert()
        st.rerun()
    if r["status"] == "na_offen":
        st.warning(f"n. a. eingetragen von {e['von']} – wartet auf Freigabe durch eine zweite Person.")
        if c2.button("✅ n. a. freigeben (Vier-Augen)", key=S + "sc_na", disabled=not darf):
            try:
                SC.na_freigeben(a, kid, **_wer())
                U._geaendert()
                st.rerun()
            except SC.ScoringFehler as x:
                U._fehler(x)


def _vorschlag(r):
    a = r["auto"]
    if a is None:
        return "manuell"
    return "—" if a["note"] is None else f"{a['note']} ({a['eingang']})"


# ---------------------------------------------------------------- Red Flags

def _redflags(a, erg):
    rf = erg["redflags"]
    darf = _darf()
    st.caption("Regeln R-01 … R-23 schlagen Red Flags vor. Erst mit Klasse, Status und Begründung stehen sie im "
               "Register (Freigabe Stufe 4 setzt voraus, dass jede ausgelöste Red Flag klassifiziert ist). Ein "
               "Verdacht wird nie als Tatsache dargestellt.")
    st.markdown("**Ausgelöst, noch nicht klassifiziert**")
    if not rf["unklassifiziert"]:
        st.success("Keine.")
    for i, t in enumerate(rf["unklassifiziert"]):
        with st.container(border=True):
            st.markdown(f"**{t['regel']} · {html.escape(t['titel'])}** – Vorschlag Klasse {t['klasse']} "
                        f"({RF.KLASSEN[t['klasse']]}), {RF.STATUS[t['status']]}  \n{html.escape(t['text'])}")
            _rf_form(a, f"neu_{t['regel']}", darf, regel=t["regel"], titel=t["titel"], text=t["text"],
                     klasse=t["klasse"], status=t["status"])
    st.markdown("**Register**")
    reg = RF.register(a)
    if reg:
        st.dataframe(pd.DataFrame([{
            "ID": x["id"], "Regel": x["regel"] or "manuell", "Titel": x["titel"],
            "Klasse": f"{x['klasse']} {RF.KLASSEN[x['klasse']]}", "Status": RF.STATUS[x["status"]],
            "Maßnahme": x["massnahme"], "erledigt": (x["erledigt"] or {}).get("nachweis", "")} for x in reg]),
            hide_index=True, width="stretch")
        rid = st.selectbox("Eintrag bearbeiten", [x["id"] for x in reg], key=S + "rf_wahl")
        x = next(y for y in reg if y["id"] == rid)
        if x["status"] == "verdacht":
            st.warning("Verdacht, ungeprüft – keine Tatsache.")
        _rf_form(a, f"alt_{rid}", darf, rid=rid, klasse=x["klasse"], status=x["status"], massnahme=x["massnahme"],
                 begruendung=x["begruendung"])
        if x["massnahme"] and not x["erledigt"]:
            with st.form(f"{S}rf_erl_{rid}_{U._token()}"):
                nw = st.text_input("Nachweis der erledigten Maßnahme (Dokument, Datum, wer)", disabled=not darf)
                if st.form_submit_button("✅ Maßnahme erledigt", disabled=not darf):
                    try:
                        RF.erledigt_setzen(a, rid, nachweis=nw, **_wer())
                        U._geaendert()
                        st.rerun()
                    except RF.RedFlagFehler as e:
                        U._fehler(e)
    else:
        st.caption("Noch keine Einträge.")
    with st.expander("Red Flag manuell erfassen"):
        _rf_form(a, "manuell", darf, titel="", text="", klasse=2, status="verdacht", manuell=True)
    with st.expander("Regeln ohne Befund bzw. nicht prüfbar"):
        st.caption("Ohne Befund: " + (" · ".join(rf["ausloeser"]["ok"]) or "—"))
        for r, g in rf["ausloeser"]["nicht_pruefbar"]:
            st.caption(f"{r} {RF.REGELN[r][0]}: nicht prüfbar – {g}")


def _rf_form(a, key, darf, *, regel=None, rid=None, titel="", text="", klasse=2, status="bestaetigt", massnahme="",
             begruendung="", manuell=False):
    with st.form(f"{S}rf_{key}_{U._token()}"):
        if manuell:
            titel = st.text_input("Titel", titel, disabled=not darf)
            text = st.text_area("Beschreibung / Befund", text, disabled=not darf)
        c1, c2 = st.columns(2)
        kl = c1.selectbox("Klasse", list(RF.KLASSEN), list(RF.KLASSEN).index(klasse),
                          format_func=lambda k: f"{k} – {RF.KLASSEN[k]}", disabled=not darf)
        stt = c2.selectbox("Status", list(RF.STATUS), list(RF.STATUS).index(status), format_func=RF.STATUS.get,
                           disabled=not darf)
        mn = st.text_input("Maßnahme (Pflicht bei Klasse 2)", massnahme, disabled=not darf)
        bg = st.text_input("Begründung (Pflicht)", begruendung, disabled=not darf)
        ok = st.form_submit_button("💾 " + ("Ändern" if rid else "Ins Register übernehmen"), disabled=not darf)
    if ok:
        try:
            if rid:
                RF.aendern(a, rid, klasse=kl, status=stt, massnahme=mn, begruendung=bg, **_wer())
            else:
                RF.anlegen(a, regel=regel, titel=titel, text=text, klasse=kl, status=stt, massnahme=mn,
                           begruendung=bg, **_wer())
            U._geaendert()
            st.rerun()
        except RF.RedFlagFehler as e:
            U._fehler(e)
