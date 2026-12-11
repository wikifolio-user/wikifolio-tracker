"""Bereich "Risiken & Massnahmen" der Handwerksbewertung (Etappe 4c-1): Risikoregister mit Erwartungswert,
maximal plausiblem Schaden und Risikoscore; Massnahmenplan mit Vorschlaegen, Nachweis, Freigabe und Sperre.
Rechnen: handwerk/risiken.py.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import datetime

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import redflags as RF
from handwerk import risiken as RI

S = U.S
TEILE = ["Risikoregister", "Maßnahmenplan"]
NEU = "➕ neues Risiko"
NEU_M = "➕ neue Maßnahme"


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _e(x):
    return "—" if x is None else f"{x:,.0f} €".replace(",", ".")


def seite(a):
    st.markdown("##### Risiken & Maßnahmen (Stufe 4–8)")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "ri_teil", label_visibility="collapsed")
    {"Risikoregister": _register, "Maßnahmenplan": _plan}[teil](a)


# ---------------------------------------------------------------- Risikoregister

def _register(a):
    au = RI.auswertung(a)
    U._raster([
        U._karte("Risiken", str(len(au["zeilen"])), f"{len(au['je_kategorie'])} Kategorien"),
        U._karte("Erwartungswert offen", _e(au["erwartungswert_offen"]), "nicht im Wert berücksichtigt"),
        U._karte("Erwartungswert im Wert", _e(au["erwartungswert_im_wert"]), "Ergebnis, Brücke oder Kapitalbedarf"),
        U._karte("Risikoscore", "—" if au["score"] is None else f"{au['score']:.0f} / 100",
                 au["grund"] or "100 − Σ offen ÷ E4"),
        U._karte("Existenzbedrohend", str(len(au["existenzbedrohend"])), ", ".join(au["existenzbedrohend"]) or "—",
                 "warn" if au["existenzbedrohend"] else "ok")])
    for z in au["zeilen"]:
        if z["existenz"]:
            st.error(f"{z['id']} {z['kategorie']}: {z['beschreibung']} – maximal plausibler Schaden "
                     f"{_e(z['schaden_max'])} ({', '.join(z['existenz'])}).")
    st.caption("Erwartungswert = Wahrscheinlichkeit × Schaden bei Eintritt. Existenzbedrohend: maximal plausibler "
               "Schaden ≥ Eigenkapital des letzten Abschlusses oder vom Prüfer markiert. Die Normierung des "
               "Risikoscores auf E4 ist eine Vorgabe ohne Quelle; er fließt nicht in den Gesamtscore.")
    if au["zeilen"]:
        st.dataframe(pd.DataFrame([{
            "ID": z["id"], "Kategorie": z["kategorie"], "Beschreibung": z["beschreibung"],
            "W. %": f"{z['wahrscheinlichkeit']:g}", "Schaden": _e(z["schaden_erwartet"]), "max.": _e(z["schaden_max"]),
            "Erwartungswert": _e(z["erwartungswert"]), "im Wert": RI.IN_WERT[z["in_wert"]],
            "Restrisiko": z["restrisiko"] or "—", "Red Flag": z["red_flag"] or "—"} for z in au["zeilen"]]),
            hide_index=True, width="stretch")
    _risiko_formular(a)


def _risiko_formular(a):
    darf = _darf()
    wahl = st.selectbox("Risiko bearbeiten", [NEU] + [r["id"] for r in RI.risiken(a)], key=S + "ri_wahl")
    r = {} if wahl == NEU else next(x for x in RI.risiken(a) if x["id"] == wahl)
    kats = list(RI.kategorien(U._profil()))
    if r.get("kategorie") and r["kategorie"] not in kats:
        kats.append(r["kategorie"])
    rfs = [""] + [x["id"] for x in RF.register(a)]
    with st.form(f"{S}ri_form_{wahl}_{U._token()}"):
        c1, c2 = st.columns(2)
        kat = c1.selectbox("Kategorie", kats, kats.index(r["kategorie"]) if r.get("kategorie") in kats else 0)
        quelle = c2.text_input("Quelle (Pflicht)", r.get("quelle", ""), placeholder="Dokument, Beobachtung, Aussage …")
        besch = st.text_input("Beschreibung (Pflicht)", r.get("beschreibung", ""))
        ursache = st.text_input("Ursache", r.get("ursache", ""))
        c1, c2, c3 = st.columns(3)
        w = c1.text_input("Wahrscheinlichkeit %", "" if r.get("wahrscheinlichkeit") is None else f"{r['wahrscheinlichkeit']:g}")
        se = c2.text_input("Schaden bei Eintritt €", "" if r.get("schaden_erwartet") is None else f"{r['schaden_erwartet']:.0f}")
        sm = c3.text_input("Maximal plausibler Schaden €", "" if r.get("schaden_max") is None else f"{r['schaden_max']:.0f}")
        c1, c2, c3 = st.columns(3)
        zr = c1.text_input("Zeitraum", r.get("zeitraum", ""), placeholder="z. B. 24 Monate")
        er = c2.selectbox("Erkennbarkeit", ["", *RI.ERKENNBARKEIT],
                          (["", *RI.ERKENNBARKEIT]).index(r.get("erkennbarkeit") or ""))
        rr = c3.selectbox("Restrisiko", ["", *RI.RESTRISIKO], (["", *RI.RESTRISIKO]).index(r.get("restrisiko") or ""))
        gm = st.text_input("Gegenmaßnahme", r.get("gegenmassnahme", ""))
        c1, c2, c3 = st.columns(3)
        kg = c1.text_input("Kosten Gegenmaßnahme €",
                           "" if r.get("kosten_gegenmassnahme") is None else f"{r['kosten_gegenmassnahme']:.0f}")
        vw = c2.text_input("Verantwortlich", r.get("verantwortlich", ""))
        iw = c3.selectbox("Im Wert berücksichtigt", list(RI.IN_WERT), list(RI.IN_WERT).index(r.get("in_wert") or "nein"),
                          format_func=RI.IN_WERT.get)
        c1, c2 = st.columns(2)
        rf = c1.selectbox("Red Flag (optional)", rfs, rfs.index(r.get("red_flag") or "") if (r.get("red_flag") or "") in rfs else 0)
        ex = c2.checkbox("existenzbedrohend (Prüferurteil)", bool(r.get("existenzbedrohend")))
        ok = st.form_submit_button("💾 Risiko speichern", disabled=not darf, type="primary")
    if ok:
        neu = {"kategorie": kat, "beschreibung": besch, "ursache": ursache, "quelle": quelle, "wahrscheinlichkeit": w,
               "schaden_erwartet": se, "schaden_max": sm, "zeitraum": zr, "erkennbarkeit": er, "gegenmassnahme": gm,
               "kosten_gegenmassnahme": kg, "verantwortlich": vw, "restrisiko": rr, "in_wert": iw, "red_flag": rf,
               "existenzbedrohend": ex}
        try:
            if wahl == NEU:
                RI.risiko_anlegen(a, neu, profil=U._profil(), **_wer())
            elif not RI.risiko_aendern(a, wahl, neu, profil=U._profil(), **_wer()):
                st.info("Keine Änderungen.")
                return
            U._geaendert()
            st.rerun()
        except RI.RisikoFehler as e:
            U._fehler(e)
    if wahl != NEU:
        with st.expander("Risiko löschen"):
            b = st.text_input("Begründung", key=S + "ri_del_b")
            if st.button("🗑️ Löschen", key=S + "ri_del", disabled=not darf):
                try:
                    RI.risiko_loeschen(a, wahl, begruendung=b, **_wer())
                    U._geaendert()
                    st.rerun()
                except RI.RisikoFehler as e:
                    U._fehler(e)


# ---------------------------------------------------------------- Massnahmenplan

def _plan(a):
    sp = RI.sperre(a)
    if sp:
        st.warning("**Sperre:** Eine Aufnahmeempfehlung kann nicht endgültig gesetzt werden, solange:\n\n"
                   + "\n".join("- " + g for g in sp))
    else:
        st.success("Keine Sperre durch zwingende Maßnahmen oder offene Red Flags Klasse 2.")
    darf = _darf()
    vs = RI.vorschlaege(a)
    if vs:
        st.markdown("**Vorschläge** (aus Red Flags Klasse 2–4 und Risiken mit Gegenmaßnahme)")
        for i, v in enumerate(vs):
            c1, c2 = st.columns([5, 1])
            c1.caption(f"{v['grund']}: {v['titel']} – Priorität {v['prioritaet']}"
                       + (", vor Aufnahme" if v["vor_aufnahme"] else ""))
            if c2.button("Übernehmen", key=f"{S}mn_vs_{i}", disabled=not darf):
                try:
                    RI.massnahme_anlegen(a, {**v, "verantwortlich": U._rolle_text() or U._nutzer_name()}, **_wer())
                    U._geaendert()
                    st.rerun()
                except RI.RisikoFehler as e:
                    U._fehler(e)
    ms = RI.massnahmen(a)
    if ms:
        st.dataframe(pd.DataFrame([{
            "ID": m["id"], "Titel": m["titel"], "Priorität": m["prioritaet"], "vor Aufnahme": "ja" if m["vor_aufnahme"] else "",
            "Verantwortlich": m["verantwortlich"], "Frist": m["frist"] or "—", "Kosten": _e(m["kosten"]),
            "abhängig von": ", ".join(m["abhaengig_von"]) or "—", "Status": RI.FREIGABE[m["freigabe"]],
            "Bezug": m["red_flag"] or m["risiko"] or "—"} for m in ms]), hide_index=True, width="stretch")
        heute = datetime.date.today().isoformat()
        ueber = [m["id"] for m in ms if m["frist"] and m["frist"] < heute and m["freigabe"] == "offen"]
        if ueber:
            st.caption("Frist überschritten: " + ", ".join(ueber))
    _massnahme_formular(a, darf)


def _massnahme_formular(a, darf):
    ms = RI.massnahmen(a)
    wahl = st.selectbox("Maßnahme bearbeiten", [NEU_M] + [m["id"] for m in ms], key=S + "mn_wahl")
    m = {} if wahl == NEU_M else next(x for x in ms if x["id"] == wahl)
    with st.form(f"{S}mn_form_{wahl}_{U._token()}"):
        titel = st.text_input("Titel (Pflicht)", m.get("titel", ""))
        c1, c2, c3 = st.columns(3)
        prio = c1.selectbox("Priorität", RI.PRIORITAET, RI.PRIORITAET.index(m.get("prioritaet") or "mittel"))
        vw = c2.text_input("Verantwortlich (Pflicht)", m.get("verantwortlich", ""))
        frist = c3.text_input("Frist (JJJJ-MM-TT)", m.get("frist", ""))
        c1, c2 = st.columns(2)
        kosten = c1.text_input("Kosten €", "" if m.get("kosten") is None else f"{m['kosten']:.0f}")
        ab = c2.text_input("Abhängig von (IDs, Komma)", ", ".join(m.get("abhaengig_von") or []))
        wirkung = st.text_input("Erwartete Wirkung", m.get("wirkung", ""))
        nw = st.text_input("Erforderlicher Nachweis", m.get("nachweis_erforderlich", ""))
        va = st.checkbox("vor Aufnahme zu erledigen (zwingend ist immer vor Aufnahme)", bool(m.get("vor_aufnahme")))
        ok = st.form_submit_button("💾 Maßnahme speichern", disabled=not darf, type="primary")
    if ok:
        neu = {"titel": titel, "prioritaet": prio, "verantwortlich": vw, "frist": frist, "kosten": kosten,
               "abhaengig_von": ab, "wirkung": wirkung, "nachweis_erforderlich": nw, "vor_aufnahme": va,
               "red_flag": m.get("red_flag", ""), "risiko": m.get("risiko", "")}
        try:
            if wahl == NEU_M:
                RI.massnahme_anlegen(a, neu, **_wer())
            elif not RI.massnahme_aendern(a, wahl, neu, **_wer()):
                st.info("Keine Änderungen.")
                return
            U._geaendert()
            st.rerun()
        except RI.RisikoFehler as e:
            U._fehler(e)
    if wahl == NEU_M:
        return
    st.caption(f"Status: {RI.FREIGABE[m['freigabe']]}"
               + (f" · Nachweis: {m['nachweis']} (von {m['erfuellt']['von']})" if m.get("erfuellt") else "")
               + (f" · freigegeben von {m['freigegeben']['von']} am {m['freigegeben']['am'][:10]}"
                  if m.get("freigegeben") else ""))
    c1, c2 = st.columns(2)
    nachweis = c1.text_input("Nachweis (Dokument, Datum, wer)", key=S + "mn_nw")
    if c1.button("✔️ Als erfüllt melden", key=S + "mn_erf", disabled=not darf or m["freigabe"] == "freigegeben"):
        try:
            RI.erfuellt_setzen(a, wahl, nachweis=nachweis, **_wer())
            U._geaendert()
            st.rerun()
        except RI.RisikoFehler as e:
            U._fehler(e)
    c2.caption("Freigabe durch Beteiligungsmanager oder Geschäftsführung Gruppe, nicht durch die meldende Person.")
    if c2.button("✅ Freigeben", key=S + "mn_frei", disabled=not darf or m["freigabe"] != "erfuellt"):
        try:
            RI.freigeben(a, wahl, nutzer=U._nutzer_name(), rollen=U._rollen(), rolle=U._rolle_text(),
                         vier_augen=U._profil().get("vier_augen", True))
            U._geaendert()
            st.rerun()
        except (RI.RisikoFehler, RF.RedFlagFehler) as e:
            U._fehler(e)
