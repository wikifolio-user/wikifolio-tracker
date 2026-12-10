"""Bereich "Inhaber & Organisation" der Handwerksbewertung (Etappe 3a): Aufgabenmatrix, Inhaberabhaengigkeitsindex,
Ausfallsimulation, zweite Fuehrungsebene mit Fuehrungsbedarf, Kunden und Auftragsbestand, Projekte und
Gewaehrleistungskataster.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Personen erscheinen nur mit Kennung (MA-07).
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import geschaeft as G
from handwerk import kataloge as K
from handwerk import organisation as O
from handwerk import werte as W
from handwerk_finanzen_ui import zahl_text

S = U.S
TEILE = ["Aufgabenmatrix", "Index & Ausfallsimulation", "Führungsebene", "Kunden & Aufträge",
         "Projekte & Gewährleistung"]


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _prozent(x):
    return "—" if x is None else f"{x:.1f} %".replace(".", ",")


def _leer(v):
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "None", "nan")


def seite(a):
    st.markdown("##### Inhaber und Organisation (Stufe 4)")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "org_teil", label_visibility="collapsed")
    {"Aufgabenmatrix": _matrix, "Index & Ausfallsimulation": _index, "Führungsebene": _fuehrung,
     "Kunden & Aufträge": _kunden, "Projekte & Gewährleistung": _projekte}[teil](a)


# ---------------------------------------------------------------- Aufgabenmatrix

def _matrix(a):
    st.caption("Je Aufgabe: Wer führt aus? Wer vertritt (Kennung, kein Name nötig) und für wie lange? Ist die Aufgabe "
               "dokumentiert? Daraus entstehen Index und Ausfallsimulation. Leere Zeilen bleiben unbekannt.")
    darf = _darf()
    herk = {k: v for k, v in W.HERKUNFT.items()}
    rueck = {v: k for k, v in herk.items()}
    zeilen, roh = [], []
    for f, x, wo in O.matrix(a):
        if wo and wo.get("status") == "erfasst" and not x:
            roh.append(f"{f['id']}: {W.anzeige(wo)}")
        zeilen.append({"ID": f["id"], "Aufgabe": f["frage"].removeprefix("Wer ").rstrip("?"),
                       "Wer führt aus": x["ausfuehrend"] if x else None, "Vertretung": x["vertretung"] if x else "",
                       "Vertretung bis": x["vertretung_bis"] if x else None,
                       "Dokumentiert": x["dokumentiert"] if x else None,
                       "Zeit Inhaber %": x["zeitanteil_inhaber"] if x else None,
                       "Herkunft": herk.get(wo["herkunft"]) if x else herk["aussage_inhaber"],
                       "Beleg": (wo.get("beleg") or "") if x else ""})
    for r in roh:
        st.caption("Rohtext aus dem Fragebogen (noch nicht strukturiert): " + r[:200])
    with st.form(f"{S}matrix_{U._token()}"):
        ed = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=S + "matrix_ed",
                            disabled=["ID", "Aufgabe"] if darf else True, column_config={
                                "Wer führt aus": st.column_config.SelectboxColumn(options=list(O.AUSFUEHREND)),
                                "Vertretung": st.column_config.TextColumn(help="Kennung, z. B. MA-07"),
                                "Vertretung bis": st.column_config.SelectboxColumn(
                                    options=list(O.DAUERN), help="Wie lange kann die Vertretung übernehmen?"),
                                "Dokumentiert": st.column_config.SelectboxColumn(options=list(O.DOKU)),
                                "Zeit Inhaber %": st.column_config.NumberColumn(min_value=0, max_value=100),
                                "Herkunft": st.column_config.SelectboxColumn(options=list(herk.values()))})
        if st.form_submit_button("💾 Aufgabenmatrix übernehmen", type="primary", disabled=not darf):
            neu = {}
            for z, alt in zip(ed.to_dict("records"), O.matrix(a)):
                fid = z["ID"]
                if _leer(z.get("Wer führt aus")):
                    if alt[1] is not None:
                        neu[fid] = None
                    continue
                neu[fid] = {"ausfuehrend": z["Wer führt aus"],
                            "vertretung": "" if _leer(z.get("Vertretung")) else z["Vertretung"],
                            "vertretung_bis": None if _leer(z.get("Vertretung bis")) else z["Vertretung bis"],
                            "dokumentiert": None if _leer(z.get("Dokumentiert")) else z["Dokumentiert"],
                            "zeitanteil_inhaber": None if _leer(z.get("Zeit Inhaber %")) else z["Zeit Inhaber %"],
                            "herkunft": rueck.get(z.get("Herkunft"), "aussage_inhaber"),
                            "beleg": "" if _leer(z.get("Beleg")) else z["Beleg"]}
            try:
                n = O.aufgaben_setzen(a, neu, **_wer())
                if n:
                    U._geaendert()
                    st.success(f"{n} Aufgabe(n) übernommen.")
                else:
                    st.info("Keine Änderungen.")
            except O.OrgFehler as e:
                U._fehler(e)
    with st.expander("Weitere Angaben zum Inhaber (INH-01 … INH-17)"):
        U._fragen_formular(a, [f for f in K.fragen() if f["modul"] == "Inhaberabhängigkeit"
                               and f["antworttyp"] != "aufgabe"], "inh", pflicht_stufe=4)


# ---------------------------------------------------------------- Index und Ausfall

def _index(a):
    profil = U._profil()
    ix = O.index(a, profil)
    ab = O.abdeckung(a)
    U._raster([
        U._karte("Inhaberabhängigkeit", "—" if ix["wert"] is None else f"{ix['wert']:.0f} / 100",
                 ix["einstufung"] + (" · vorläufig" if ix["vorlaeufig"] else ""),
                 "warn" if ix["wert"] is not None and ix["wert"] > 60 else ""),
        U._karte("Bekanntes Gewicht", _prozent(ix["bekannt_anteil"] * 100),
                 "unter 70 % → vorläufig", "warn" if ix["vorlaeufig"] else "ok"),
        U._karte("Abdeckung 2. Ebene", _prozent(None if ab["wert"] is None else ab["wert"] * 100),
                 ab["grund"] or f"{len(ab['abgedeckt'])} Inhaberaufgaben mit Vertretung ≥ 3"),
    ])
    st.dataframe(pd.DataFrame([{"Komponente": c["text"], "Gewicht": c["gewicht"],
                                "Ausprägung 0–1": "unbekannt" if c["a"] is None else f"{c['a']:.2f}",
                                "Grundlage": c["grund"]} for c in ix["komponenten"]]), hide_index=True, width="stretch")
    st.caption("Index = 100 × Σ(Gewicht × Ausprägung) ÷ Σ Gewicht, nur bekannte Komponenten (05 · 5.8). Gewichte sind "
               "Vorgaben ohne Quelle und im Verbundprofil änderbar. Einstufung: bis 20 gering · 40 mäßig · "
               "60 erheblich · 80 hoch · darüber kritisch.")
    st.markdown("**Ausfallsimulation**")
    au = O.ausfall(a, profil)
    if au["unbekannt"]:
        st.caption(f"{len(au['unbekannt'])} Aufgabe(n) nicht strukturiert erfasst – sie fehlen in der Simulation.")
    st.dataframe(pd.DataFrame([{
        "Ausfall": d["dauer"], "Aufgaben ohne Vertretung": len(d["ohne_vertretung"]),
        "Umsatz-Risiko (Abwanderung)": zahl_text(d["umsatz_risiko"]) if d["umsatz_risiko"] is not None else d["umsatz_grund"],
        "Kosten-Risiko (Interim)": zahl_text(d["kosten_risiko"]) if d["kosten_risiko"] is not None else d["kosten_grund"],
        "Liquidität": zahl_text(d["liquiditaet"]) if d["liquiditaet"] is not None else "—",
        "Hinweis Liquidität": d["liquiditaet_grund"]} for d in au["dauern"]]), hide_index=True, width="stretch")
    st.caption("Umsatz-Risiko = inhabergebundener Umsatz (INH-13 × Umsatz "
               f"{au['jahr'] or '—'}) × Abwanderungsfaktor; Faktoren "
               + " / ".join(f"{v:g} %" for v in au["abwanderung_pct"].values())
               + " sind Annahmen (Verbundprofil). Liquidität: ohne Rechnungsstellung verzögert sich der Zahlungseingang "
               "um die Ausfalldauer.")
    with st.expander("Aufgaben ohne Vertretung je Dauer"):
        namen = {f["id"]: f["frage"] for f in O.aufgaben_fragen()}
        for d in au["dauern"]:
            st.caption(f"**{d['dauer']}:** " + ("; ".join(f"{i} {namen[i]}" for i in d["ohne_vertretung"]) or "keine"))


# ---------------------------------------------------------------- Fuehrungsebene

def _fuehrung(a):
    darf = _darf()
    profil = U._profil()
    fu = O.fuehrung(a)
    st.caption("Führungsrollen mit Noten 0–5 (5 = sehr gut) und den Inhaberaufgaben, die die Person übernehmen kann. "
               "Daraus werden FUE-01 … FUE-10 berechnet (beste Note bzw. höchstes Abwanderungsrisiko). Manuelle "
               "Änderungen dieser Fragen werden beim nächsten Übernehmen überschrieben.")
    ids = [f["id"] for f in O.aufgaben_fragen()]
    rollen = pd.DataFrame([{**{k: r[k] for k in ("id", "kennung", "rolle", *O.NOTEN, "doku", "bindung", "abwanderung")},
                            "aufgaben": ", ".join(r["aufgaben"])} for r in fu["rollen"]],
                          columns=["id", "kennung", "rolle", *O.NOTEN, "doku", "bindung", "abwanderung", "aufgaben"])
    bedarf = pd.DataFrame(fu["bedarf"], columns=["art", "bezeichnung", "fte", "gehalt", "quelle", "ueberlappung_monate"])
    note = (lambda t: st.column_config.NumberColumn(t, min_value=0, max_value=5, step=1))
    with st.form(f"{S}fue_{U._token()}"):
        st.markdown("**Führungsrollen**")
        ed_r = st.data_editor(rollen, num_rows="dynamic", hide_index=True, width="stretch", key=S + "fue_ed",
                              disabled=["id"] if darf else True, column_config={
                                  "id": "ID", "kennung": st.column_config.TextColumn("Kennung", required=True),
                                  "rolle": st.column_config.SelectboxColumn("Rolle", options=list(O.ROLLEN)),
                                  "verantwortung": note("Verantwortung"), "entscheidung": note("Entscheidung"),
                                  "vertretung": note("Vertretung"), "fachlich": note("Fachlich"),
                                  "fuehrung": note("Führung"), "nachfolge": note("Nachfolge"),
                                  "doku": st.column_config.CheckboxColumn("Aufgaben dokumentiert"),
                                  "bindung": "Bindung",
                                  "abwanderung": st.column_config.SelectboxColumn("Abwanderung", options=list(O.RISIKO)),
                                  "aufgaben": st.column_config.TextColumn("Übernehmbare Aufgaben",
                                                                          help="z. B. INH-A02, INH-A06")})
        st.markdown("**Führungsbedarf bei Inhaberausscheiden (FUE-11)**")
        st.caption("Gehalt nur mit Quelle (Angebot, Tarif, eigene Daten) – es werden keine Marktwerte angenommen.")
        ed_b = st.data_editor(bedarf, num_rows="dynamic", hide_index=True, width="stretch", key=S + "bed_ed",
                              disabled=not darf, column_config={
                                  "art": st.column_config.SelectboxColumn("Art", options=list(O.BEDARF_ART)),
                                  "bezeichnung": "Bezeichnung", "fte": st.column_config.NumberColumn("FTE"),
                                  "gehalt": st.column_config.NumberColumn("Jahresgehalt brutto €", format="%.0f"),
                                  "quelle": st.column_config.TextColumn("Quelle", required=True),
                                  "ueberlappung_monate": st.column_config.NumberColumn("Überlappung Monate")})
        if st.form_submit_button("💾 Führungsebene übernehmen", type="primary", disabled=not darf):
            r_neu = [{k: (None if _leer(v) and k not in ("aufgaben",) else v) for k, v in z.items()}
                     for z in ed_r.to_dict("records") if not _leer(z.get("kennung"))]
            for z in r_neu:
                z["aufgaben"] = "" if _leer(z.get("aufgaben")) else z["aufgaben"]
                z["id"] = z.get("id") or ""
            b_neu = [z for z in ed_b.to_dict("records") if not _leer(z.get("art"))]
            try:
                n = O.fuehrung_setzen(a, r_neu, b_neu, **_wer())
                if n:
                    U._geaendert()
                    st.success(f"Übernommen ({n} Änderung(en), einschließlich FUE-Antworten).")
                else:
                    st.info("Keine Änderungen.")
            except O.OrgFehler as e:
                U._fehler(e)
    st.caption("Aufgaben-IDs: " + " · ".join(f"{f['id']} {f['frage'].removeprefix('Wer ').rstrip('?')}"
                                             for f in O.aufgaben_fragen() if f["id"] in ids))
    if fu["bedarf"]:
        an = O.annahmen(profil)
        zeilen = [{"Art": f"{b['art']} {O.BEDARF_ART[b['art']]}", "Bezeichnung": b["bezeichnung"], "FTE": b["fte"],
                   "laufend €/Jahr": zahl_text(O.bedarf_kosten(b, profil)["laufend"]),
                   "einmalig €": zahl_text(O.bedarf_kosten(b, profil)["einmalig"]), "Quelle": b["quelle"]}
                  for b in fu["bedarf"]]
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
        st.caption(f"Laufend = FTE × Gehalt × (1 + {an['lohnnebenkosten_pct']:g} % Lohnnebenkosten) → E4. Einmalig = "
                   f"FTE × Gehalt × {an['recruiting_pct']:g} % Recruiting + Überlappung × Monatskosten → Kapitalbedarf "
                   "(Etappe 3b). Prozentsätze sind Vorgaben im Verbundprofil.")
        if st.button("➡️ Laufende Kosten als Bereinigung (E4) übernehmen", key=S + "fue_nor", disabled=not darf):
            try:
                ids_neu = O.fuehrung_als_bereinigung(a, profil, **_wer())
                U._geaendert()
                st.success("Bereinigung(en) " + ", ".join(ids_neu) + " angelegt (Bereich Bereinigung E1–E6).")
            except Exception as e:                      # OrgFehler oder NormFehler (z. B. Doppelzaehlung)
                U._fehler(e)
    with st.expander("Weitere Angaben zur Führung (FUE-12)"):
        U._fragen_formular(a, [K.fragen_nach_id()["FUE-12"]], "fue", pflicht_stufe=4)


# ---------------------------------------------------------------- Kunden und Auftraege

def _kunden(a):
    ku, au = G.kunden(a), G.auftragsbestand(a)
    karten = []
    if ku["vorhanden"]:
        karten += [U._karte("Top-1-Kunde", _prozent(ku["top1"]), f"Anteil am Umsatz {ku['jahr']}" if ku["jahr"] else ku["grund"],
                            "warn" if (ku["top1"] or 0) > 20 else ""),
                   U._karte("Top-3 / Top-10", f"{_prozent(ku['top3'])} / {_prozent(ku['top10'])}",
                            f"{ku['anzahl']} Kunden erfasst" + (f", {ku['ohne_umsatz']} ohne Umsatz" if ku["ohne_umsatz"] else "")),
                   U._karte("Inhabergebunden (Top-Kunden)", len(ku["inhabergebunden"]),
                            ", ".join(ku["inhabergebunden"]) or "keiner", "warn" if len(ku["inhabergebunden"]) >= 3 else "")]
    else:
        karten.append(U._karte("Kunden", "—", ku["grund"]))
    if au["vorhanden"]:
        karten += [U._karte("Verbindlicher Bestand", zahl_text(au["je_klasse"]["verbindlich"]),
                            "Reichweite " + ("—" if au["reichweite_monate"] is None else
                                             f"{au['reichweite_monate']:.1f} Monate".replace(".", ","))),
                   U._karte("Weitere Klassen", zahl_text(sum(v for k, v in au["je_klasse"].items() if k != "verbindlich")),
                            "Rahmen, mündlich, Angebote, erwartet, Anfragen – nicht als Bestand gezählt")]
    else:
        karten.append(U._karte("Auftragsbestand", "—", au["grund"]))
    U._raster(karten)
    st.caption("Konzentration = Umsatz der größten Kunden ÷ Umsatz laut Abschluss. Reichweite = verbindlicher "
               "Bestand ÷ (Jahresumsatz ÷ 12). Verbindlichkeit je Auftrag: " + ", ".join(G.VERBINDLICHKEIT) + ".")
    q = K.fragen_nach_id()
    U._fragen_formular(a, [q[i] for i in ("KUN-01", "KUN-03", "KUN-04", "KUN-05", "AUF-01", "AUF-02", "AUF-03")],
                       "kun", pflicht_stufe=4)


# ---------------------------------------------------------------- Projekte und Gewaehrleistung

def _projekte(a):
    pr, gw = G.projekte(a), G.gewaehrleistung(a)
    karten = []
    if pr["vorhanden"]:
        karten.append(U._karte("Verlustprojekte", len(pr["verlustprojekte"]), ", ".join(pr["verlustprojekte"]) or "keine",
                               "warn" if pr["verlustprojekte"] else "ok"))
        if pr["unvollstaendig"]:
            karten.append(U._karte("Projekte ohne Kosten", len(pr["unvollstaendig"]), ", ".join(pr["unvollstaendig"]),
                                   "warn"))
    else:
        karten.append(U._karte("Projekte", "—", pr["grund"]))
    if gw["vorhanden"]:
        s = gw["summe"]
        karten.append(U._karte("Gewährleistung (wahrscheinlich)", zahl_text(s["wahrscheinlich"]),
                               f"Spanne {zahl_text(s['min'])} – {zahl_text(s['max'])}",
                               "warn" if gw["ohne_schaetzung"] or gw["unplausibel"] else ""))
        for t, lst in (("ohne Schätzung", gw["ohne_schaetzung"]), ("min ≤ wahrscheinlich ≤ max verletzt", gw["unplausibel"])):
            if lst:
                st.warning(f"Gewährleistung {t}: " + ", ".join(lst))
    else:
        karten.append(U._karte("Gewährleistung", "—", gw["grund"]))
    U._raster(karten)
    if pr["vorhanden"]:
        st.dataframe(pd.DataFrame([{"Projekt": p["projekt"], "Auftragswert": zahl_text(p["auftragswert"]),
                                    "Fertig %": p["fertig"], "Kosten bisher": zahl_text(p["bisher"]),
                                    "Restkosten": zahl_text(p["rest"]), "Nachtrag genehmigt": zahl_text(p["nachtrag_genehmigt"]),
                                    "Nachtrag offen": zahl_text(p["nachtrag_offen"]),
                                    "erw. Ergebnis": zahl_text(p["ergebnis"]), "Marge": _prozent(p["marge"])}
                                   for p in pr["projekte"]]), hide_index=True, width="stretch")
        st.caption("Erwartetes Ergebnis = Auftragswert + genehmigte Nachträge − bisherige Kosten − erwartete "
                   "Restkosten. Offene Nachträge zählen nicht. Zuordnung über die Spalte Projekt.")
    q = K.fragen_nach_id()
    U._fragen_formular(a, [q[i] for i in ("PRJ-01", "PRJ-02", "PRJ-03", "PRJ-04", "PRJ-07", "GEW-01", "GEW-02",
                                          "GEW-04")], "prj", pflicht_stufe=4)
