"""Bereiche "Bereinigung E1–E6", "Anlagen & Investitionsstau" und "Besichtigung (Stufe 5)" der
Handwerksbewertung (Etappe 2b).

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Fotos werden lokal verkleinert, ohne
EXIF-Daten neu gespeichert und liegen nur verschluesselt in der Akte.
"""
import datetime
import html

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import anlagen as AN
from handwerk import besichtigung as BS
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import kennzahlen as KZ
from handwerk import normalisierung as N
from handwerk import prozess as P
from handwerk import werte as W
from handwerk_finanzen_ui import zahl_text

S = U.S
BESICHTIGUNG_TEILE = ["Betrieb", "Baustellen", "Beobachtungen & Fotos", "Interviews & weitere Fragen"]


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


# ---------------------------------------------------------------- Bereinigung E1-E6

def bereinigung(a):
    st.markdown("##### Bereinigung und Ergebnisstufen E1–E6")
    st.caption("Jede Bereinigung hat genau eine Stufe und genau ein Ziel: Ergebnis, Brücke (Unternehmenswert → "
               "Eigenkapitalwert) oder einmaliger Kapitalbedarf. Derselbe Posten darf nicht in zwei Zielen stehen. "
               "Für den Kaufpreis gilt E4; E5/E6 fließen erst in Grenzpreis und Wertsteigerung (Etappe 3).")
    js = F.jahre(a)
    if not js:
        st.info("Erst Jahreswerte erfassen (Bereich Finanzen) – E1 ist das EBIT laut Abschluss.")
    else:
        jahr = st.selectbox("Bezugsjahr", list(reversed(js)), key=S + "nor_jahr")
        w = N.wasserfall(a, jahr)
        for f in w["doppelzaehlung"]:
            st.error("Doppelzählung: " + f)
        if w["fehlt"]:
            st.warning("Nicht berechenbar, es fehlt: " + ", ".join(w["fehlt"]))
        U._raster([U._karte(f"{s} · {N.STUFEN_TEXT[s]}", zahl_text(w["stufen"][s]),
                            "Kaufpreisbasis" if s == "E4" else "", "ok" if s == "E4" else "")
                   for s in ("E1", *N.STUFEN)])
        werte = [w["stufen"][s] for s in ("E1", *N.STUFEN)]
        if all(x is not None for x in werte):
            st.bar_chart(pd.DataFrame({"Ergebnis": werte}, index=["E1", *N.STUFEN]))
        if w["positionen"]:
            st.dataframe(pd.DataFrame([{"Stufe": p["stufe"], "ID": p["id"], "Position": p["text"],
                                        "Wirkung": zahl_text(p["wirkung"]), "Herkunft": W.HERKUNFT.get(p["herkunft"], ""),
                                        "Beleg": p["beleg"], "Begründung": p["begruendung"]} for p in w["positionen"]]),
                         hide_index=True, width="stretch")
        for ziel in ("bruecke", "kapitalbedarf"):
            if w[ziel]:
                st.markdown(f"**{N.ZIELE[ziel]}** (einmalig, nicht im Ergebnis): " + " · ".join(
                    f"{b['id']} {N.ARTEN[b['art']][0]} {zahl_text(b['betrag'])}" for b in w[ziel]))
    _bereinigung_neu(a)
    _bereinigung_liste(a)


def _bereinigung_neu(a):
    darf = _darf()
    with st.expander("➕ Bereinigung erfassen", expanded=not N.liste(a)):
        art = st.selectbox("Art", list(N.ARTEN), key=S + "nor_art",
                           format_func=lambda k: f"{k} · {N.ARTEN[k][0]} ({N.ARTEN[k][1]})")
        lab, stufe, richtung, ziele = N.ARTEN[art]
        hinweis = {"+": "erhöht das Ergebnis (positiver Betrag)", "-": "senkt das Ergebnis (negativer Betrag)",
                   "±": "Vorzeichen je nach Fall (+ erhöht das Ergebnis)",
                   "R": "jährlichen Bedarf positiv eintragen – die Wirkung ist Abschreibungen − Bedarf"}[richtung]
        st.caption(f"Standardstufe {stufe}. Betrag: {hinweis}.")
        js = F.jahre(a)
        with st.form(f"{S}nor_form_{art}_{U._token()}", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            jahr = c1.selectbox("Jahr", ["nachhaltig"] + [str(j) for j in reversed(js)])
            betrag = c2.text_input("Betrag €", placeholder="z. B. -95.000")
            st_wahl = c3.selectbox("Stufe", N.STUFEN, N.STUFEN.index(stufe))
            c1, c2 = st.columns(2)
            ziel = c1.selectbox("Wirkt auf", ziele, format_func=N.ZIELE.get)
            posten = c2.text_input("Posten (für die Doppelzählungsprüfung, optional)",
                                   placeholder="z. B. Investitionsstau Fuhrpark")
            c1, c2 = st.columns(2)
            herk = c1.selectbox("Herkunft", list(W.HERKUNFT), list(W.HERKUNFT).index("dokument"),
                                format_func=W.HERKUNFT.get)
            beleg = c2.text_input("Beleg", placeholder="Pflicht bei Herkunft Dokument")
            begr = st.text_area("Begründung (Pflicht)", height=70)
            if st.form_submit_button("Erfassen", type="primary", disabled=not darf):
                try:
                    b = N.anlegen(a, {"art": art, "jahr": int(jahr) if jahr.isdigit() else jahr, "betrag": betrag,
                                      "stufe": st_wahl, "wirkt_auf": ziel, "posten": posten, "herkunft": herk,
                                      "beleg": beleg, "begruendung": begr}, **_wer())
                    U._geaendert()
                    st.success(f"{b['id']} erfasst.")
                except N.NormFehler as e:
                    U._fehler(e)


def _bereinigung_liste(a):
    bs = N.liste(a)
    if not bs:
        return
    st.markdown("**Alle Bereinigungen**")
    st.dataframe(pd.DataFrame([{"ID": b["id"], "Art": f"{b['art']} {N.ARTEN[b['art']][0]}", "Jahr": str(b["jahr"]),
                                "Betrag": zahl_text(b["betrag"]), "Stufe": b["stufe"], "Ziel": N.ZIELE[b["wirkt_auf"]],
                                "Posten": b.get("posten", ""), "Herkunft": W.HERKUNFT.get(b["herkunft"], ""),
                                "Begründung": b["begruendung"]} for b in bs]), hide_index=True, width="stretch")
    with st.expander("🗑 Bereinigung löschen"):
        c1, c2, c3 = st.columns([1, 2, 1])
        bid = c1.selectbox("ID", [b["id"] for b in bs], key=S + "nor_del_id")
        begr = c2.text_input("Begründung", key=f"{S}nor_del_b_{U._token()}")
        if c3.button("Löschen", key=S + "nor_del", disabled=not (_darf() and begr.strip())):
            N.entfernen(a, bid, begruendung=begr, **_wer())
            U._geaendert()
            st.rerun()


# ---------------------------------------------------------------- Anlagen

def anlagen(a):
    st.markdown("##### Anlagen und Investitionsstau")
    stichtag = KZ.stichtag(a)
    inv = AN.investitionsstau(a, stichtag)
    U._raster([U._karte(f"Ersatzbedarf {h} Monate", zahl_text(inv["horizonte"][h]), "kumuliert, inkl. Reparaturen",
                        "warn" if h == 12 and inv["horizonte"][h] else "") for h in AN.HORIZONTE] + [
        U._karte("Überfällig (Investitionsstau)", zahl_text(inv["ueberfaellig_summe"]),
                 f"{len(inv['ueberfaellig'])} Anlage(n) mit Restnutzung ≤ 0", "warn" if inv["ueberfaellig"] else "ok"),
        U._karte("Wachstumsinvestitionen", zahl_text(inv["wachstum"]), "getrennt, nicht im Ersatzbedarf"),
        U._karte("Unvollständig", len(inv["unvollstaendig"]), "nicht mitgezählt", "warn" if inv["unvollstaendig"] else ""),
    ])
    st.caption(f"Stichtag {stichtag:%d.%m.%Y} (Bewertungsstichtag, sonst heute). Ersatz fällig, wenn Restnutzung bzw. "
               "Ersatzjahr im Horizont liegt; Betrag = Wiederbeschaffungswert. Unvollständige Anlagen werden nicht "
               "geschätzt.")
    for x in inv["unvollstaendig"][:10]:
        st.caption("unvollständig: " + x)
    darf = _darf()
    c1, c2 = st.columns(2)
    if c1.button("🚐 Fahrzeuge aus der Fahrzeugliste (ANL-03) übernehmen", key=S + "anl_kfz", disabled=not darf):
        n = AN.fahrzeuge_uebernehmen(a, **_wer())
        if n:
            U._geaendert()
        st.success(f"{n} Fahrzeug(e) übernommen – Wiederbeschaffungswert und Restnutzung ergänzen.")
    with c2.popover("📥 Anlagenverzeichnis importieren"):
        up = st.file_uploader("Excel/CSV mit Kopfzeile", type=["xlsx", "xls", "csv"], key=f"{S}anl_up_{U._token()}")
        if st.button("Anhängen an das Verzeichnis", key=S + "anl_imp", disabled=not (up and darf)):
            try:
                zeilen, spalten = AN.import_erkennen(up.name, up.getvalue())
                n = AN.setzen(a, [dict(x) for x in AN.liste(a)] + zeilen, **_wer())
                if n:
                    U._geaendert()
                st.success(f"{len(zeilen)} Anlage(n) importiert (erkannte Spalten: {', '.join(spalten)}).")
            except AN.AnlagenFehler as e:
                U._fehler(e)
    _anlagen_editor(a)
    _stau_uebernehmen(a, inv)
    with st.expander("Weitere Angaben zu Anlagen (ANL-01, ANL-04 … ANL-07)"):
        U._fragen_formular(a, [K.fragen_nach_id()[f] for f in ("ANL-01", "ANL-04", "ANL-05", "ANL-06", "ANL-07")],
                           "anl", pflicht_stufe=4)


def _anlagen_editor(a):
    darf = _darf()
    herk_lab = {k: v for k, v in W.HERKUNFT.items()}
    rueck = {v: k for k, v in herk_lab.items()}
    spalten = ["id", "kategorie", "bezeichnung", "baujahr", "wiederbeschaffungswert", "buchwert", "zustand",
               "restnutzung_jahre", "ersatz_jahr", "reparaturbedarf", "eigentum", "notwendig", "herkunft", "beleg"]
    df = pd.DataFrame([{**{k: x.get(k) for k in spalten}, "herkunft": herk_lab.get(x["herkunft"])}
                       for x in AN.liste(a)], columns=spalten)
    with st.form(f"{S}anl_form_{U._token()}"):
        ed = st.data_editor(df, hide_index=True, num_rows="dynamic", width="stretch", key=S + "anl_ed",
                            disabled=["id"] if darf else True, column_config={
                                "id": st.column_config.TextColumn("ID"),
                                "kategorie": st.column_config.SelectboxColumn("Kategorie", options=list(AN.KATEGORIEN)),
                                "bezeichnung": st.column_config.TextColumn("Bezeichnung", required=True),
                                "baujahr": st.column_config.NumberColumn("Baujahr", format="%d"),
                                "wiederbeschaffungswert": st.column_config.NumberColumn("Wiederbeschaffung €", format="%.0f"),
                                "buchwert": st.column_config.NumberColumn("Buchwert €", format="%.0f"),
                                "zustand": st.column_config.NumberColumn("Zustand 0–5", min_value=0, max_value=5, step=1),
                                "restnutzung_jahre": st.column_config.NumberColumn("Restnutzung J.", format="%.1f"),
                                "ersatz_jahr": st.column_config.NumberColumn("Ersatzjahr", format="%d"),
                                "reparaturbedarf": st.column_config.NumberColumn("Reparatur €", format="%.0f"),
                                "eigentum": st.column_config.SelectboxColumn("Eigentum", options=list(AN.EIGENTUM)),
                                "notwendig": st.column_config.CheckboxColumn("notwendig", help="aus = Wachstumsinvestition"),
                                "herkunft": st.column_config.SelectboxColumn("Herkunft", options=list(herk_lab.values())),
                                "beleg": st.column_config.TextColumn("Beleg")})
        if st.form_submit_button("💾 Anlagen übernehmen", type="primary", disabled=not darf):
            zeilen = []
            for z in ed.to_dict("records"):
                if not str(z.get("bezeichnung") or "").strip() or str(z.get("bezeichnung")) == "nan":
                    continue
                z = {k: (None if isinstance(v, float) and pd.isna(v) else v) for k, v in z.items()}
                z["herkunft"] = rueck.get(z.get("herkunft"), "beobachtung_pruefer")
                zeilen.append(z)
            try:
                n = AN.setzen(a, zeilen, **_wer())
                if n:
                    U._geaendert()
                st.success(f"{n} Anlage(n) geändert.")
            except AN.AnlagenFehler as e:
                U._fehler(e)


def _stau_uebernehmen(a, inv):
    with st.expander("➡️ Investitionsstau in die Bereinigung übernehmen"):
        st.caption("Ein Posten wirkt entweder als nachhaltige Instandhaltung im Ergebnis oder einmalig in "
                   "Kapitalbedarf bzw. Brücke – nie doppelt. Posten: „Investitionsstau Anlagen“.")
        wahl = {"ueberfaellig": f"überfällig ({zahl_text(inv['ueberfaellig_summe'])})",
                **{h: f"{h} Monate ({zahl_text(inv['horizonte'][h])})" for h in AN.HORIZONTE}}
        c1, c2 = st.columns(2)
        h = c1.selectbox("Betrag", list(wahl), format_func=wahl.get, key=S + "stau_h")
        ziel = c2.selectbox("Wirkt auf", ["kapitalbedarf", "bruecke"], format_func=N.ZIELE.get, key=S + "stau_z")
        betrag = inv["ueberfaellig_summe"] if h == "ueberfaellig" else inv["horizonte"][h]
        begr = st.text_input("Begründung", key=f"{S}stau_b_{U._token()}")
        if st.button("Übernehmen", key=S + "stau_ok", disabled=not (_darf() and begr.strip() and betrag)):
            try:
                N.anlegen(a, {"art": "NOR-15", "jahr": "nachhaltig", "betrag": -betrag, "stufe": "E3", "wirkt_auf": ziel,
                              "posten": "Investitionsstau Anlagen", "herkunft": "berechnet",
                              "begruendung": f"{begr.strip()} (Anlagenverzeichnis, {wahl[h]})"}, **_wer())
                U._geaendert()
                st.success("Übernommen (Bereich Bereinigung).")
            except N.NormFehler as e:
                U._fehler(e)


# ---------------------------------------------------------------- Besichtigung

def besichtigung(a):
    st.markdown("##### Besichtigung und Interviews (Stufe 5)")
    z = BS.zusammenfassung(a)
    d = BS.daten(a)
    bt = d["betrieb"]
    U._raster([
        U._karte("Protokoll Betrieb", "unterschrieben" if bt.get("unterschrieben_von") else "offen",
                 f"{bt.get('unterschrieben_von', '')} {U._datum(bt.get('unterschrieben_am')) if bt.get('unterschrieben_am') else ''}",
                 "ok" if bt.get("unterschrieben_von") else "warn"),
        U._karte("Baustellenbögen", len(d["baustellen"]),
                 "nötig für dieses Gewerk" if BS.baustellen_fragen(a) else "für dieses Gewerk nicht vorgesehen"),
        U._karte("Beobachtungen", z["anzahl"], f"Mängel {z['je_art']['dokumentierter_mangel']} · Eindrücke "
                 f"{z['je_art']['subjektiver_eindruck']} · positiv {z['je_art']['positiv']} · Fotos {z['fotos']}"),
        U._karte("Mängel (geschätzt)", zahl_text(sum(z["maengel_kosten"].values())),
                 " · ".join(f"{p}: {zahl_text(v)}" for p, v in z["maengel_kosten"].items())),
    ])
    teil = st.radio("Teil", BESICHTIGUNG_TEILE, horizontal=True, key=S + "bes_teil", label_visibility="collapsed")
    {"Betrieb": _betrieb, "Baustellen": _baustellen, "Beobachtungen & Fotos": _beobachtungen,
     "Interviews & weitere Fragen": _interviews}[teil](a)


def _unterschrift(a, ort, key):
    ziel = BS.daten(a)["betrieb"] if ort == "Betrieb" else BS._baustelle(a, ort)
    if ziel.get("unterschrieben_von"):
        st.success(f"Unterschrieben von {ziel['unterschrieben_von']} am {U._datum(ziel['unterschrieben_am'])}.")
    c1, c2, c3 = st.columns([2, 1, 1])
    name = c1.text_input("Name (Prüfer)", key=f"{S}uz_n_{key}_{U._token()}")
    datum = c2.date_input("Datum", datetime.date.today(), key=f"{S}uz_d_{key}", format="DD.MM.YYYY")
    if c3.button("✍ Unterschreiben", key=f"{S}uz_{key}", disabled=not (_darf() and name.strip())):
        BS.unterschreiben(a, ort, name, datum.isoformat(), **_wer())
        U._geaendert()
        st.rerun()


def _betrieb(a):
    st.caption("Bewertung 0–5 (5 = sehr gut). Getrennt davon: Mängel mit Foto/Beleg und subjektive Eindrücke "
               "unter „Beobachtungen & Fotos“.")
    U._fragen_formular(a, [f for f in K.fragen_fuer(stufe=5, cluster=P.cluster_der_akte(a)) if f["id"].startswith("BES-")],
                       "bes", pflicht_stufe=5)
    st.markdown("**Protokoll unterschreiben**")
    _unterschrift(a, "Betrieb", "betrieb")


def _baustellen(a):
    fragen = BS.baustellen_fragen(a)
    if not fragen:
        st.info("Für die Gewerke dieses Betriebs ist kein Baustellenbogen vorgesehen (nur Bau-, Ausbau- und TGA-Gewerke).")
        return
    darf = _darf()
    d = BS.daten(a)
    if st.button("➕ Neuer Baustellenbogen", key=S + "bau_neu", disabled=not darf):
        BS.baustelle_anlegen(a, **_wer())
        U._geaendert()
        st.rerun()
    if not d["baustellen"]:
        st.caption("Noch kein Baustellenbogen.")
        return
    nr = st.selectbox("Baustelle", [s["nr"] for s in d["baustellen"]], key=S + "bau_nr",
                      format_func=lambda n: f"Baustelle {n}" + (" ✓" if not BS.baustelle_offen(a, n) else
                                                                 f" – {len(BS.baustelle_offen(a, n))} Pflicht offen"))
    s = BS._baustelle(a, nr)
    U._fragen_formular(a, fragen, f"bau{nr}", pflicht_stufe=5, antworten=s["antworten"],
                       setzer=lambda fid, wo: BS.baustelle_antwort_setzen(a, nr, fid, wo, **_wer()))
    st.markdown("**Bogen unterschreiben**")
    _unterschrift(a, nr, f"bau{nr}")
    with st.expander("🗑 Baustellenbogen löschen"):
        begr = st.text_input("Begründung", key=f"{S}bau_del_b_{nr}_{U._token()}")
        if st.button("Löschen", key=f"{S}bau_del_{nr}", disabled=not (darf and begr.strip())):
            try:
                BS.baustelle_entfernen(a, nr, begruendung=begr, **_wer())
                U._geaendert()
                st.rerun()
            except BS.BesichtigungFehler as e:
                U._fehler(e)


def _beobachtungen(a):
    darf = _darf()
    d = BS.daten(a)
    orte = ["Betrieb"] + [f"Baustelle {s['nr']}" for s in d["baustellen"]]
    with st.expander("➕ Beobachtung erfassen", expanded=not d["beobachtungen"]):
        st.caption("📷 Fotos: Personen sollen nicht erkennbar sein. Fotos werden verkleinert, Standort- und "
                   "Gerätedaten (EXIF) entfernt und nur verschlüsselt in der Akte gespeichert.")
        with st.form(f"{S}obs_form_{U._token()}", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            ort = c1.selectbox("Ort", orte)
            art = c2.selectbox("Art", list(BS.ARTEN), format_func=BS.ARTEN.get)
            prio = c3.selectbox("Priorität", BS.PRIORITAETEN, 1)
            c1, c2 = st.columns(2)
            bereich = c1.text_input("Bereich", placeholder="z. B. Lager, Fahrzeuge, Gerüst")
            kosten = c2.text_input("Kostenschätzung € (optional)")
            text = st.text_area("Beschreibung", height=70)
            c1, c2 = st.columns(2)
            beleg = c1.text_input("Beleg (z. B. Prüfbuch fehlt, Protokoll-Nr.)")
            verantw = c2.text_input("Verantwortlich (Rolle, kein Name nötig)")
            fotos = st.file_uploader("Fotos", type=["jpg", "jpeg", "png"], accept_multiple_files=True)
            if st.form_submit_button("Erfassen", type="primary", disabled=not darf):
                try:
                    o = BS.beobachtung_anlegen(a, {"ort": ort, "art": art, "prioritaet": prio, "bereich": bereich,
                                                   "kosten_schaetzung": kosten, "text": text, "beleg": beleg,
                                                   "verantwortlich": verantw},
                                               [(f.name, f.getvalue()) for f in fotos or []], **_wer())
                    U._geaendert()
                    st.success(f"{o['id']} erfasst.")
                except BS.BesichtigungFehler as e:
                    U._fehler(e)
    if not d["beobachtungen"]:
        return
    filt = st.multiselect("Art filtern", list(BS.ARTEN), format_func=BS.ARTEN.get, key=S + "obs_filter")
    for o in d["beobachtungen"]:
        if filt and o["art"] not in filt:
            continue
        with st.container(border=True):
            st.markdown(f"**{o['id']}** · {html.escape(o['ort'])} · {html.escape(o['bereich'] or '—')} · "
                        f"{BS.ARTEN[o['art']]} · Priorität {o['prioritaet']} · "
                        f"{zahl_text(o['kosten_schaetzung'])}  \n{html.escape(o['text'])}"
                        + (f"  \nBeleg: {html.escape(o['beleg'])}" if o["beleg"] else ""))
            if o["foto_ids"]:
                cols = st.columns(min(len(o["foto_ids"]), 3))
                for i, h in enumerate(o["foto_ids"]):
                    if h in a["dateien"]:
                        cols[i % len(cols)].image(BS.foto_inhalt(a, h), width="stretch")
            begr = st.text_input("Begründung zum Löschen", key=f"{S}obs_b_{o['id']}_{U._token()}",
                                 label_visibility="collapsed", placeholder="Begründung zum Löschen")
            if st.button("Löschen", key=f"{S}obs_del_{o['id']}", disabled=not (darf and begr.strip())):
                BS.beobachtung_entfernen(a, o["id"], begruendung=begr, **_wer())
                U._geaendert()
                st.rerun()


def _kultur_abgleich(a):
    with st.expander("Kulturmerkmale: Inhaber- und Mitarbeitersicht (für Regel W-15)"):
        st.caption("Je Merkmal die Note 0–5 aus dem Inhaberinterview und die zusammengefasste Note aus den "
                   "Mitarbeitergesprächen (eine Note, keine Namen). Weichen beide um ≥ 2 Noten ab, schlägt W-15 eine "
                   "Rückfrage vor.")
        ka = a.get("kultur_aussagen") or {}
        merk = BS.kultur_merkmale()
        df = pd.DataFrame([{"id": f["id"], "Merkmal": f["frage"], "Inhaber": (ka.get(f["id"]) or {}).get("inhaber"),
                            "Mitarbeiter": (ka.get(f["id"]) or {}).get("mitarbeiter")} for f in merk])
        nc = st.column_config.NumberColumn(min_value=0, max_value=5, step=1, format="%d")
        neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}kul_{U._token()}",
                             disabled=["id", "Merkmal"] if _darf() else True,
                             column_config={"id": None, "Inhaber": nc, "Mitarbeiter": nc})
        if st.button("💾 Kulturmerkmale übernehmen", key=S + "kul_ok", disabled=not _darf()):
            try:
                n = BS.kultur_setzen(a, {r["id"]: {"inhaber": r["Inhaber"], "mitarbeiter": r["Mitarbeiter"]}
                                         for r in neu.to_dict("records")}, **_wer())
                if n:
                    U._geaendert()
                    st.rerun()
                st.info("Keine Änderungen.")
            except BS.BesichtigungFehler as e:
                U._fehler(e)


def _interviews(a):
    st.caption("Inhaberinterview, Mitarbeiter, Kultur, Prozesse, Zukunft. Die Rückfrage-Regeln W-01 … W-08 stehen "
               "unter den Fragen.")
    cl = P.cluster_der_akte(a)
    fragen = [f for f in K.fragen_fuer(stufe=5, cluster=cl) if not f["id"].startswith(("BES-", "BAU-"))]
    module = sorted({f["modul"] for f in fragen})
    offen = {}
    for f in P.offene_pflichtfragen(a, 5):
        offen[f["modul"]] = offen.get(f["modul"], 0) + 1
    modul = st.selectbox("Modul", module, key=S + "s5_modul",
                         format_func=lambda m: f"{m} – {offen[m]} Pflicht offen" if offen.get(m) else f"{m} ✓")
    U._fragen_formular(a, [f for f in fragen if f["modul"] == modul], "s5_" + modul, pflicht_stufe=5)
    _kultur_abgleich(a)
    st.markdown("**Rückfrage-Regeln W-01 … W-08 und W-15**")
    import handwerk_finanzen_ui as FU
    FU.regeln_anzeigen(a, 5)
