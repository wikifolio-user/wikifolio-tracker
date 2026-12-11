"""Bereich "Personal & Kultur" der Handwerksbewertung (Etappe 4a): Struktur der anonymisierten Mitarbeiterliste,
Ruhestandsabgaenge als Spanne, Schluesselpersonen mit Verlustsimulation und erwarteter Haltequote, Kulturmerkmale je
Quelle. Rechnen: handwerk/personal.py (deterministisch, getestet).

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Personen erscheinen nur mit Kennung (MA-07);
Mitarbeiteraussagen nur zusammengefasst. Keine Bewertung nach geschuetzten Merkmalen - das Altersband dient nur der
Abschaetzung von Ruhestandsabgaengen.
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import personal as PE

S = U.S
TEILE = ["Personal", "Kultur"]


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _z(x, nk=0, e=""):
    return "—" if x is None else (f"{x:,.{nk}f}".replace(",", "X").replace(".", ",").replace("X", ".") + e)


def seite(a):
    st.markdown("##### Personal & Kultur (Stufe 4/5)")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "pk_teil", label_visibility="collapsed")
    {"Personal": _personal, "Kultur": _kultur}[teil](a)


def _personal(a):
    st.caption("Daten aus den Personal-Fragen (Detailprüfung → Personal) und den Führungsrollen (Inhaber & "
               "Organisation). Hier wird nur ausgewertet.")
    s = PE.struktur(a)
    if not s["vorhanden"]:
        st.info(s["grund"] + " – erfassen unter Detailprüfung (Stufe 4) → Personal.")
        return
    r = PE.ruhestand(a)
    sp = PE.schluesselpersonen(a, U._profil())
    u = PE.ueberstunden(a)
    ruh = (f"{r['per13']:g} laut PER-13 (Annahme)" if r["per13"] is not None else
           f"{r['sicher']}–{r['sicher'] + r['moeglich'] + r['ohne_altersband']}")
    U._raster([
        U._karte("Köpfe / FTE", f"{s['koepfe']} / {_z(s['fte'], 1)}", f"produktiv {s['produktiv']}"
                 + (f" · {s['fte_fehlt']} ohne Vollzeitanteil" if s["fte_fehlt"] else "")),
        U._karte("Ruhestand in 5 Jahren", ruh, f"Anteil {_z(r['anteil_min'], 1, ' %')}–{_z(r['anteil_max'], 1, ' %')} "
                 "(60+ sicher, 55–59 und ohne Band möglich)"),
        U._karte("Schlüsselpersonen", str(sp["anzahl"]), " · ".join(f"{k} {v}" for k, v in sp["je_risiko"].items() if v)
                 or "keine erfasst", "warn" if sp["je_risiko"]["hoch"] else ""),
        U._karte("Erwartete Haltequote", _z(sp["haltequote_pct"], 0, " %"),
                 "Vorgabe ohne Quelle (Verbundprofil)" + (f" · {sp['ohne_risiko']} ohne Risiko" if sp["ohne_risiko"] else "")),
        U._karte("Überstunden je MA", _z(u.get("stunden_je_ma"), 0, " h"),
                 f"Resturlaub {_z(u.get('tage_je_ma'), 1, ' Tage')}" if u["vorhanden"] else u["grund"])])
    c1, c2 = st.columns(2)
    c1.markdown("**Qualifikation**")
    c1.dataframe(pd.DataFrame([{"Qualifikation": k, "Köpfe": v} for k, v in sorted(s["qualifikation"].items())]),
                 hide_index=True, width="stretch")
    c2.markdown("**Altersband** (nur für Ruhestandsabgänge)")
    c2.dataframe(pd.DataFrame([{"Altersband": k, "Köpfe": v} for k, v in sorted(s["altersband"].items())]),
                 hide_index=True, width="stretch")
    st.markdown("**Schlüsselpersonen und Verlustsimulation**")
    if not sp["personen"]:
        st.caption("Keine Schlüsselpersonen erfasst (PER-11 oder Führungsrollen).")
        return
    st.dataframe(pd.DataFrame([{
        "Kennung": p["kennung"], "Grund/Rolle": p["grund"], "Quelle": p["quelle"], "Abwanderungsrisiko": p["risiko"],
        "Haltewahrscheinlichkeit": _z(p["halte_pct"], 0, " %"), "Ersetzbar in Monaten": _z(p["ersetzbar_monate"], 0),
        "Bindung": p["bindung"]} for p in sp["personen"]]), hide_index=True, width="stretch")
    v = sp["verlust"]
    st.caption(f"Fällt die am schwersten ersetzbare Person aus, fehlt sie bis zu {_z(v['max_monate'])} Monate; "
               f"alle zusammen {_z(v['summe_monate'])} Personenmonate"
               + (f" ({v['ohne_angabe']} ohne Angabe)" if v["ohne_angabe"] else "")
               + f". Erwartete Lücke nach Haltewahrscheinlichkeit: {_z(v['erwartete_luecke_monate'], 1)} Personenmonate. "
               f"Erwartet bleiben {_z(sp['erwartet_bleiben'], 1)} von {sp['anzahl'] - sp['ohne_risiko']} Personen. "
               "Haltewahrscheinlichkeiten: " + ", ".join(f"{k} {x:g} %" for k, x in sp["annahmen"].items())
               + " (Vorgabe ohne Quelle, änderbar im Verbundprofil).")


def _kultur(a):
    st.caption("19 Merkmale, je Quelle eine Note 0–5: Fakt/Dokument, Inhaberaussage, Mitarbeiteraussage (eine "
               "zusammengefasste Note, keine Namen), Prüfereinschätzung. Verdichtet wird nach Datenqualität "
               "(Fakt 1,0 · Prüfer 0,7 · Aussagen 0,4). Weichen Inhaber und Mitarbeiter um ≥ 2 Noten ab, schlägt W-15 "
               "eine Rückfrage vor. Eine Antwort im Fragenformular füllt die Quelle ihrer Herkunft, wenn hier nichts "
               "steht.")
    tab = PE.kultur_tabelle(a)
    ka = a.get("kultur_aussagen") or {}
    namen = {f["id"]: f["frage"] for f in PE.merkmale()}
    df = pd.DataFrame([{"id": m, "Merkmal": namen[m],
                        **{PE.QUELLEN[q][0]: (ka.get(m) or {}).get(q) for q in PE.QUELLEN},
                        "verdichtet": "—" if z["note"] is None else f"{z['note']:.1f}".replace(".", ",")}
                       for m, z in tab.items()])
    nc = st.column_config.NumberColumn(min_value=0, max_value=5, step=1, format="%d")
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}pk_kul_{U._token()}",
                         disabled=["id", "Merkmal", "verdichtet"] if darf else True,
                         column_config={"id": None, **{PE.QUELLEN[q][0]: nc for q in PE.QUELLEN}})
    if st.button("💾 Kulturmerkmale übernehmen", key=S + "pk_kul_ok", disabled=not darf):
        try:
            n = PE.kultur_setzen(a, {r["id"]: {q: r[PE.QUELLEN[q][0]] for q in PE.QUELLEN}
                                     for r in neu.to_dict("records")}, **_wer())
            if n:
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except PE.PersonalFehler as e:
            U._fehler(e)
    st.markdown("**Vorschläge für die Kriterien**")
    zeilen = []
    for kid, ms in PE.KULTUR_KRITERIEN.items():
        n, eingang, grund, _ = PE.kultur_kriterium(a, kid)
        zeilen.append({"Kriterium": kid, "Merkmale": ", ".join(ms), "Note": "—" if n is None else str(n),
                       "Grundlage": eingang or grund})
    zeilen.append({"Kriterium": "KUL-04", "Merkmale": "—", "Note": "manuell",
                   "Grundlage": "Erwartungen des Inhabers mit dem Verbund vereinbar: aus dem Interview (Risiken & Scoring)"})
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
