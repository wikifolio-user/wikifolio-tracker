"""Bereich "Bewertungsteil 🔒" der Handwerksbewertung (Etappe 3b): Parameter, Bewertungsverfahren mit Spanne,
Bruecke zum Eigenkapitalwert, Kapitalbedarf 36 Monate, Grenzpreis mit Finanzierungspruefung, AWH-Pruefung und
Verhandlungsnotizen. Rechnen: handwerk/bewertung.py (deterministisch, getestet).

Alle Eingaben und Ergebnisse liegen im Bewertungsteil, der mit einem zweiten Passwort verschluesselt ist. Das
Passwort bleibt nach dem Entsperren nur im Sitzungsspeicher, damit Aenderungen sofort wieder verschluesselt
werden; "Sperren" und das Schliessen der Akte entfernen es. In den Pruefteil gelangt nur ein Status ohne Betraege.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Keine Marktparameter-Vorgaben: was fehlt,
bleibt leer und das Verfahren zeigt "nicht berechenbar".
"""
import math

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import akte as A
from handwerk import audit as AU
from handwerk import bewertung as BW
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import prozess as P
from handwerk import werte as W
from handwerk_finanzen_ui import zahl_text

S = U.S
TEILE = ["Parameter", "Verfahren & Spanne", "Brücke", "Kapitalbedarf", "Grenzpreis", "Szenarien & Schocks", "Wertsteigerung",
         "AWH-Prüfung", "Notizen"]
AWH_ROLLEN = {"bm", "finanz"}


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _leer(x):
    return x is None or (isinstance(x, float) and math.isnan(x)) or (isinstance(x, str) and not x.strip())


def _records(df):
    """DataFrame-Zeilen als dicts; NaN/leere Zellen -> None."""
    return [{k: (None if _leer(v) else v) for k, v in z.items()} for z in df.to_dict("records")]


def _df(zeilen, spalten):
    return pd.DataFrame([{k: z.get(k) for k in spalten} for z in zeilen], columns=spalten)


# ---------------------------------------------------------------- Entsperren, Speichern

def bereich(a):
    st.markdown("##### Bewertungsteil (zweites Passwort)")
    st.caption("Unternehmenswert, Brücke, Kapitalbedarf, Grenzpreis und Verhandlungsnotizen. Der Teil ist mit einem "
               "eigenen Passwort verschlüsselt – wer nur das Akten-Passwort kennt (z. B. technischer Prüfer), sieht "
               "ihn nicht. In den Prüfteil gelangt nur ein Status ohne Beträge (für die Freigabe der Stufe 6).")
    if not (U._rollen() & P.BEWERTUNGSTEIL_ROLLEN):
        st.warning("Nur für Geschäftsführung, Beteiligungsmanager und Finanzanalyst.")
        return
    teil = U._ss().get(S + "bewertung")
    if teil is None or not U._ss().get(S + "bw_schluessel"):
        _entsperren(a)
        return
    BW.teil_ergaenzen(teil)
    _status_auffrischen(a, teil)
    st.markdown('<div class="hw-band">Entscheidungshilfe: Werte und Grenzpreis sind Rechenergebnisse aus Ihren '
                'Eingaben. Die Aufnahmeentscheidung treffen autorisierte Personen (Freigabe Stufe 6 im '
                'Vier-Augen-Prinzip).</div>', unsafe_allow_html=True)
    teil_wahl = st.radio("Teil", TEILE, horizontal=True, key=S + "bw_teil", label_visibility="collapsed")
    {"Parameter": _parameter, "Verfahren & Spanne": _verfahren, "Brücke": _bruecke, "Kapitalbedarf": _kapitalbedarf,
     "Grenzpreis": _grenzpreis, "Szenarien & Schocks": _szenarien, "Wertsteigerung": _wertsteigerung, "AWH-Prüfung": _awh,
     "Notizen": _notizen}[teil_wahl](a, teil)
    st.divider()
    with st.expander("Pflichtangaben Stufe 6 (Prüfteil: Normalisierung, Synergien, Beteiligungsmodell)"):
        st.caption("NOR-Beträge werden aus den Bereinigungen übernommen (Herkunft „berechnet“); eine eigene "
                   "Antwort wird nicht überschrieben.")
        U._fragen_formular(a, K.fragen_fuer(pflicht_stufe=6), "s6", pflicht_stufe=6)
    if st.button("🔒 Sperren (Bewertungsteil und Passwort aus dem Speicher entfernen)", key=S + "bw_zu"):
        sperren()
        st.rerun()


def _status_auffrischen(a, teil):
    """Pruefteil-Status nachziehen, wenn sich Pruefdaten (Bereinigungen, Finanzen) seit dem Speichern geaendert haben."""
    neu = BW.status(a, teil, U._profil())
    alt = a.get("bewertung_status") or {}
    if {k: v for k, v in neu.items() if k != "am"} != {k: v for k, v in alt.items() if k != "am"}:
        a["bewertung_status"] = neu
        U._geaendert()


def sperren():
    U._ss()[S + "bewertung"] = None
    U._ss()[S + "bw_schluessel"] = None


def _entsperren(a):
    if a.get("bewertung_blob"):
        with st.form(f"{S}bw_auf_{U._token()}"):
            pw = st.text_input("Passwort Bewertungsteil", type="password")
            if st.form_submit_button("Entsperren"):
                try:
                    teil = BW.teil_ergaenzen(A.bewertung_entschluesseln(a["bewertung_blob"], pw))
                    U._ss()[S + "bewertung"], U._ss()[S + "bw_schluessel"] = teil, pw
                    st.rerun()
                except A.AkteFehler as e:
                    U._fehler(e)
        return
    st.info("Noch kein Bewertungsteil angelegt. Das Passwort muss sich vom Akten-Passwort unterscheiden und wird "
            "nirgends gespeichert – ohne es ist der Bewertungsteil nicht wiederherstellbar.")
    with st.form(f"{S}bw_neu_{U._token()}"):
        c1, c2 = st.columns(2)
        pw1 = c1.text_input("Passwort Bewertungsteil", type="password")
        pw2 = c2.text_input("Wiederholen", type="password")
        if st.form_submit_button("🔐 Bewertungsteil anlegen"):
            if pw1 != pw2:
                st.error("Die Passwörter stimmen nicht überein.")
                return
            teil = BW.teil_ergaenzen(A.bewertung_leer())
            try:
                _speichern(a, teil, "angelegt", pw1)
                st.rerun()
            except A.AkteFehler as e:
                U._fehler(e)


def _speichern(a, teil, was, passwort=None):
    """Verschluesselt den Bewertungsteil neu, schreibt den Status ohne Betraege in den Pruefteil und protokolliert
    nur WAS geaendert wurde (kein Inhalt im Audit)."""
    pw = passwort or U._ss().get(S + "bw_schluessel")
    teil["aktualisiert_am"] = W.jetzt()
    a["bewertung_blob"] = A.bewertung_verschluesseln(teil, pw)
    a["bewertung_status"] = BW.status(a, teil, U._profil())
    AU.anhaengen(a["audit"], nutzer=U._nutzer_name(), rolle=U._rolle_text(), objekt="bewertungsteil",
                 aktion=f"{was} (verschlüsselt)")
    U._ss()[S + "bewertung"], U._ss()[S + "bw_schluessel"] = teil, pw
    U._geaendert()


def _uebernehmen(a, teil, was, aenderung):
    """aenderung(teil) auf einer Kopie ausfuehren; erst bei Erfolg speichern."""
    import copy
    neu = copy.deepcopy(teil)
    try:
        aenderung(neu)
        _speichern(a, neu, was)
        st.success("Übernommen und verschlüsselt – zum Aufbewahren die Akte speichern.")
        st.rerun()
    except (BW.BewertungFehler, A.AkteFehler) as e:
        U._fehler(e)


# ---------------------------------------------------------------- Parameter

def _parameter(a, teil):
    st.markdown("**Parameter** – Werte für den niedrigen, mittleren und hohen Unternehmenswert. Jede Zahl braucht "
                "eine Quelle (z. B. Bundesbank-Zinsstruktur, Gutachten, Bankangebot). Es gibt keine Vorgaben außer "
                "denen der Spezifikation (DSCR-Minimum 1,3 · Synergieanteil 0 % · Reserve 2 Monatskosten).")
    st.caption("Zinsen und Zuschläge in %. Niedriger Wert = höherer Zins. Leer gelassene Spannenwerte nehmen den "
               "mittleren Wert. Parameter ohne Spanne haben nur „mittel“.")
    zeilen = []
    for k, (lab, spanne, vorgabe) in BW.PARAMETER.items():
        z = teil["parameter"].get(k) or {}
        zeilen.append({"key": k, "Parameter": lab, "niedrig": z.get("niedrig"), "mittel": z.get("mittel"),
                       "hoch": z.get("hoch"), "Quelle": z.get("quelle", ""),
                       "Vorgabe": "" if vorgabe is None else f"{vorgabe:g}", "Spanne": "ja" if spanne else "–"})
    df = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch",
                        key=f"{S}bw_param_{U._token()}", disabled=["key", "Parameter", "Vorgabe", "Spanne"],
                        column_config={"key": None,
                                       "niedrig": st.column_config.NumberColumn(format="%.2f"),
                                       "mittel": st.column_config.NumberColumn(format="%.2f"),
                                       "hoch": st.column_config.NumberColumn(format="%.2f")})
    if st.button("💾 Parameter übernehmen", key=S + "bw_param_ok", type="primary"):
        z = {r["key"]: {"niedrig": r["niedrig"], "mittel": r["mittel"], "hoch": r["hoch"], "quelle": r["Quelle"]}
             for r in _records(df)}
        _uebernehmen(a, teil, "Parameter geändert", lambda t: BW.parameter_setzen(t, z))


# ---------------------------------------------------------------- Verfahren

def _wertzeile(name, werte, extra=""):
    return {"Verfahren": name, **{f: zahl_text(werte[f]) for f in BW.FAELLE}, "Hinweis": extra}


def _verfahren(a, teil):
    js = F.jahre(a)
    if not js:
        st.info("Erst Jahreswerte erfassen (Bereich Finanzen) und bereinigen (Bereich Bereinigung E1–E6).")
        return
    c1, c2 = st.columns(2)
    bj = c1.selectbox("Bezugsjahr Ergebnis (E4)", list(reversed(js)),
                      index=list(reversed(js)).index(BW.bezugsjahr(a, teil)), key=f"{S}bw_bj_{U._token()}")
    leit = c2.selectbox("Leitverfahren für Grenzpreis", list(BW.FORTFUEHRUNG),
                        index=list(BW.FORTFUEHRUNG).index(teil["leitverfahren"])
                        if teil["leitverfahren"] in BW.FORTFUEHRUNG else 0,
                        format_func=BW.VERFAHREN.get, key=f"{S}bw_leit_{U._token()}")
    if (bj, leit) != (BW.bezugsjahr(a, teil), teil["leitverfahren"]):
        if st.button("💾 Bezugsjahr/Leitverfahren übernehmen", key=S + "bw_bj_ok"):
            _uebernehmen(a, teil, "Bezugsjahr/Leitverfahren geändert",
                         lambda t: t.update(bezugsjahr=bj, leitverfahren=leit))
    v = BW.verfahren(a, teil)
    br = BW.bruecke(a, teil)
    ek = BW.eigenkapitalwerte(a, teil, v, br)
    zeilen = []
    for k, e in v["verfahren"].items():
        if e["werte"]["mittel"] is None:
            zeilen.append({"Verfahren": e["name"], "niedrig": "—", "mittel": "nicht berechenbar", "hoch": "—",
                           "Hinweis": ("gesperrt: " if e.get("gesperrt") else "fehlt: ") + "; ".join(e["fehlt"])})
        else:
            zeilen.append(_wertzeile(e["name"], e["werte"], " · ".join(e["hinweis"] + e["fehlt"])))
    st.markdown("**Unternehmenswert (Enterprise Value) je Verfahren**")
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    for h in v["hinweise"]:
        st.warning(h)
    ekz = [_wertzeile(BW.VERFAHREN[k], w) for k, w in ek.items() if w["mittel"] is not None]
    if ekz:
        st.markdown("**Eigenkapitalwert = Unternehmenswert + Brücke (gleicher Fall)**")
        st.dataframe(pd.DataFrame(ekz).drop(columns="Hinweis"), hide_index=True, width="stretch")
    elif br["fehlt"]:
        st.info("Eigenkapitalwert nicht berechenbar – Brücke unvollständig: " + "; ".join(br["fehlt"]))
    st.caption(f"{len(v['berechnet'])} Verfahren berechnet (Freigabe Stufe 6 braucht mindestens zwei). "
               "Multiplikatoren nur mit eigenen Vergleichstransaktionen samt Quelle.")
    _eingaben_verfahren(a, teil)


def _eingaben_verfahren(a, teil):
    with st.expander("Planung für DCF (je Jahr)"):
        sp = ["jahr", "ebit", "afa", "invest", "delta_nwc"]
        df = st.data_editor(_df(teil["planung"], sp), num_rows="dynamic", hide_index=True, width="stretch",
                            key=f"{S}bw_plan_{U._token()}",
                            column_config={"jahr": st.column_config.NumberColumn("Jahr", format="%d"),
                                           "ebit": "EBIT €", "afa": "Abschreibungen €", "invest": "Investitionen €",
                                           "delta_nwc": "Δ Working Capital €"})
        if st.button("💾 Planung übernehmen", key=S + "bw_plan_ok"):
            z = _records(df)
            _uebernehmen(a, teil, "Planung geändert", lambda t: t.update(planung=BW.planung_normalisieren(z)))
    with st.expander("Vergleichstransaktionen (Multiplikator)"):
        sp = ["bezeichnung", "basis", "multiple", "quelle", "datum"]
        df = st.data_editor(_df(teil["vergleich"], sp), num_rows="dynamic", hide_index=True, width="stretch",
                            key=f"{S}bw_vgl_{U._token()}",
                            column_config={"basis": st.column_config.SelectboxColumn("Basis", options=["EBIT", "EBITDA"]),
                                           "multiple": st.column_config.NumberColumn("Multiplikator", format="%.2f"),
                                           "bezeichnung": "Transaktion", "quelle": "Quelle (Pflicht)",
                                           "datum": "Datum"})
        if st.button("💾 Vergleichsdaten übernehmen", key=S + "bw_vgl_ok"):
            z = _records(df)
            _uebernehmen(a, teil, "Vergleichstransaktionen geändert",
                         lambda t: t.update(vergleich=BW.vergleich_normalisieren(z)))
    with st.expander("Zeitwerte der betriebsnotwendigen Anlagen (Substanzwert)"):
        sp = ["bezeichnung", "wert", "herkunft"]
        df = st.data_editor(_df(teil["zeitwerte"], sp), num_rows="dynamic", hide_index=True, width="stretch",
                            key=f"{S}bw_zw_{U._token()}",
                            column_config={"herkunft": st.column_config.SelectboxColumn(
                                "Herkunft", options=["Gutachten", "Prüfer"]),
                                "wert": st.column_config.NumberColumn("Zeitwert €", format="%.0f"),
                                "bezeichnung": "Anlage / Gruppe"})
        if st.button("💾 Zeitwerte übernehmen", key=S + "bw_zw_ok"):
            z = _records(df)
            _uebernehmen(a, teil, "Zeitwerte geändert", lambda t: t.update(zeitwerte=BW.zeitwerte_normalisieren(z)))
    with st.expander("Liquidation (Veräußerungserlöse und Kosten)"):
        sp = ["bezeichnung", "art", "niedrig", "mittel", "hoch"]
        df = st.data_editor(_df(teil["liquidation"], sp), num_rows="dynamic", hide_index=True,
                            width="stretch", key=f"{S}bw_liq_{U._token()}",
                            column_config={"art": st.column_config.SelectboxColumn("Art", options=["Erlös", "Kosten"]),
                                           "bezeichnung": "Position"})
        if st.button("💾 Liquidationswerte übernehmen", key=S + "bw_liq_ok"):
            z = _records(df)
            _uebernehmen(a, teil, "Liquidationswerte geändert",
                         lambda t: t.update(liquidation=BW.liquidation_normalisieren(z)))


# ---------------------------------------------------------------- Bruecke

def _bruecke(a, teil):
    st.markdown("**Brücke Unternehmenswert → Eigenkapitalwert** (− mindert, + erhöht)")
    st.caption("Automatisch: Nettofinanzverschuldung, Gesellschafterdarlehen ohne Rangrücktritt, Gewährleistungs-"
               "kataster (außer NOR-17 steht schon in der Brücke) und Bereinigungen mit Ziel Brücke. "
               "„niedrig“ ist jeweils der ungünstigste Wert.")
    br = BW.bruecke(a, teil)
    for f in br["fehlt"]:
        st.warning("Fehlt: " + f)
    if br["positionen"]:
        z = [{"Position": x["name"], **{f: zahl_text(x[f]) for f in BW.FAELLE}, "Quelle": x["quelle"]}
             for x in br["positionen"]]
        z.append({"Position": "Summe", **{f: zahl_text(br["summe"][f]) for f in BW.FAELLE}, "Quelle": ""})
        st.dataframe(pd.DataFrame(z), hide_index=True, width="stretch")
    st.markdown("**Weitere Positionen**")
    sp = ["bezeichnung", "art", "min", "wahrscheinlich", "max", "quelle"]
    df = st.data_editor(_df(teil["bruecke"], sp), num_rows="dynamic", hide_index=True, width="stretch",
                        key=f"{S}bw_br_{U._token()}",
                        column_config={"art": st.column_config.SelectboxColumn("Art", options=list(BW.BRUECKE_ARTEN)),
                                       "bezeichnung": "Position", "min": "min €", "wahrscheinlich": "wahrscheinlich €",
                                       "max": "max €", "quelle": "Quelle / Begründung (Pflicht)"})
    if st.button("💾 Brücke übernehmen", key=S + "bw_br_ok", type="primary"):
        z = _records(df)
        _uebernehmen(a, teil, "Brücke geändert", lambda t: t.update(bruecke=BW.bruecke_normalisieren(z)))


# ---------------------------------------------------------------- Kapitalbedarf

def _kapitalbedarf(a, teil):
    st.markdown("**Kapitalbedarf 36 Monate (Base-Fall)**")
    st.caption("Abflüsse positiv. Dazu automatisch: Darlehensablösung (wenn gewählt), Kapitalbedarf-Bereinigungen, "
               "Investitionsstau aus dem Anlagenverzeichnis, einmalige Kosten des Führungsaufbaus, Liquiditätsreserve; "
               "abzüglich operativem Cashflow ÷ 12 je Monat.")
    sp = ["monat", "art", "betrag", "bedingung"]
    df = st.data_editor(_df(teil["zahlungen"], sp), num_rows="dynamic", hide_index=True, width="stretch",
                        key=f"{S}bw_zahl_{U._token()}",
                        column_config={"monat": st.column_config.NumberColumn("Monat (1–36)", min_value=1,
                                                                              max_value=36, format="%d"),
                                       "art": st.column_config.SelectboxColumn("Art", options=list(BW.KAP_ARTEN)),
                                       "betrag": st.column_config.NumberColumn("Betrag €", format="%.0f"),
                                       "bedingung": "Bedingung (Pflicht bei Earn-out)"})
    abl = st.checkbox("Bestehende Bankdarlehen (FIN-05) in Monat 1 ablösen", teil["darlehen_abloesen"],
                      key=f"{S}bw_abl_{U._token()}")
    if st.button("💾 Zahlungen übernehmen", key=S + "bw_zahl_ok", type="primary"):
        z = _records(df)
        _uebernehmen(a, teil, "Zahlungsplan geändert",
                     lambda t: t.update(zahlungen=BW.zahlungen_normalisieren(z), darlehen_abloesen=abl))
    earn = st.toggle("Earn-out einrechnen", True, key=S + "bw_earn")
    kb = BW.kapitalbedarf(a, teil, U._profil(), earnout=earn)
    U._raster([U._karte("Spitzenbedarf", zahl_text(kb["spitze"]),
                        f"in Monat {kb['monat_spitze']}" if kb["monat_spitze"] else "kein Bedarf",
                        "warn" if kb["spitze"] else ""),
               U._karte("Kaufpreiszahlungen", zahl_text(sum(v for k, v in kb["je_art"].items()
                                                         if k in BW.KAUFPREIS_ARTEN) or None))])
    for h in kb["hinweise"]:
        st.caption("ℹ️ " + h)
    st.line_chart(pd.DataFrame({"kumuliert €": [m["kumuliert"] for m in kb["monate"]]},
                               index=[m["monat"] for m in kb["monate"]]))
    st.dataframe(pd.DataFrame([{"Posten": k, "Summe 36 Monate": zahl_text(v)} for k, v in kb["je_art"].items()]),
                 hide_index=True, width="stretch")


# ---------------------------------------------------------------- Szenarien und Schocks (Etappe 4c-2)

def _irr(r):
    re = r.get("rendite") or {}
    if re.get("irr") is None:
        return re.get("grund") or "—"
    return f"{re['irr'] * 100:.1f} %".replace(".", ",")


def _amort(r):
    re = r.get("rendite") or {}
    if re.get("einsatz") is None or re.get("grund", "").startswith(("Haltedauer", "kein Eigen")):
        return "—"
    return "nicht in der Haltedauer" if re.get("amortisation") is None else \
        f"{re['amortisation']:.1f} Jahre".replace(".", ",")


def _szenarien(a, teil):
    from handwerk import szenarien as SZ
    SZ.ergaenzen(teil)
    st.markdown("**Szenarien** – Abweichungen gegenüber dem Bezugsjahr, Jahr 1 nach Aufnahme.")
    st.caption("Keine Vorgabewerte: Jedes Szenario rechnet erst, wenn Sie Abweichungen mit Begründung eintragen. "
               "Base ohne Eintrag = Ausgangslage. Variabel ist nur Material- und Fremdleistungsaufwand; alle anderen "
               "Kosten gelten als fix. Kritisch: DSCR < 1,0 oder Liquidität < 0.")
    zeilen = [{"Szenario": n, **{SZ.PARAMETER[k][0]: (teil["szenarien"].get(n) or {}).get("werte", {}).get(k)
                                 for k in SZ.PARAMETER},
               "Begründung": (teil["szenarien"].get(n) or {}).get("begruendung", "")} for n in SZ.SZENARIEN]
    df = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=f"{S}bw_sz_{U._token()}",
                        disabled=["Szenario"],
                        column_config={SZ.PARAMETER[k][0]: st.column_config.NumberColumn(format="%.2f")
                                       for k in SZ.PARAMETER})
    if st.button("💾 Szenarien übernehmen", key=S + "bw_sz_ok", type="primary"):
        rs = _records(df)

        def setzen(t):
            for z in rs:
                SZ.szenario_setzen(t, z["Szenario"], {k: z[SZ.PARAMETER[k][0]] for k in SZ.PARAMETER},
                                   z["Begründung"])
        _uebernehmen(a, teil, "Szenarien geändert", setzen)
    erg = SZ.szenarien(a, teil)
    b = SZ.basis(a, teil)
    if b["fehlt"]:
        st.info("Nicht berechenbar – es fehlen: " + "; ".join(b["fehlt"]) + ".")
        return
    st.caption(f"Akquisitionsdarlehen auf Basis: {b['preis_quelle']}. Synergien laut Register netto "
               f"{zahl_text(b['synergie_netto'])} je Jahr (Anteil je Szenario).")
    st.dataframe(pd.DataFrame([{"Szenario": n, "Umsatz": zahl_text(r.get("umsatz")),
                                "Ergebnis": zahl_text(r.get("ergebnis")), "Cashflow": zahl_text(r.get("cashflow")),
                                "Liquidität": zahl_text(r.get("liquiditaet")),
                                "DSCR": "—" if r.get("dscr") is None else f"{r['dscr']:.2f}".replace(".", ","),
                                "Zusätzl. Finanzierung": zahl_text(r.get("finanzierungsbedarf")),
                                "Wert (Ertragswert)": zahl_text(r.get("wert")),
                                "IRR": _irr(r), "Amortisation": _amort(r),
                                "Lage": "⚠️ kritisch" if r.get("kritisch") else ("" if r["definiert"] else "nicht definiert")}
                               for n, r in erg.items()]), hide_index=True, width="stretch")
    ws = SZ.wertsteigerung(a, teil)
    st.caption("Rendite: Eigenkapitaleinsatz in Jahr 0 (Kaufpreis − Akquisitionsdarlehen + übrige Zahlungen des "
               "Kapitalbedarfs + abgelöste Darlehen), danach der Szenario-Cashflow (nach Kapitaldienst) in jedem Jahr "
               "der Haltedauer, am Ende Ertragswert − Restschulden. Haltedauer = Parameter ohne Vorgabe. "
               "Wertsteigerung E6 − E4: " + (zahl_text(ws["wert"]) if ws["wert"] is not None else ws["grund"]) + ".")
    st.markdown("**Einzelschocks und Belastungsgrenzen** (auf das Base-Szenario)")
    sc = SZ.schocks(a, teil)
    df2 = st.data_editor(pd.DataFrame([{"Schock": f"{k} {v['name']}", "Einheit": v["einheit"],
                                         "Stärke": v["staerke"]} for k, v in sc["schocks"].items()]),
                         hide_index=True, width="stretch", key=f"{S}bw_sk_{U._token()}",
                         disabled=["Schock", "Einheit"],
                         column_config={"Stärke": st.column_config.NumberColumn(format="%.2f", min_value=0)})
    if st.button("💾 Schockstärken übernehmen", key=S + "bw_sk_ok"):
        w = {z["Schock"].split(" ")[0]: z["Stärke"] for z in _records(df2)}
        _uebernehmen(a, teil, "Schockstärken geändert", lambda t: SZ.schock_setzen(t, w))

    def _st(x):
        return "—" if x is None else f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    st.dataframe(pd.DataFrame([{
        "Schock": f"{k} {v['name']}", "Belastungsgrenze": (_st(v["grenze"]) + " " + v["einheit"]
                                                         if v["grenze"] is not None else v["grenze_text"] or v["grund"]),
        "Ergebnis bei Stärke": zahl_text((v["ergebnis"] or {}).get("ergebnis")),
        "Liquidität bei Stärke": zahl_text((v["ergebnis"] or {}).get("liquiditaet")),
        "DSCR bei Stärke": "—" if not v["ergebnis"] or v["ergebnis"].get("dscr") is None
        else f"{v['ergebnis']['dscr']:.2f}".replace(".", ",")} for k, v in sc["schocks"].items()]),
        hide_index=True, width="stretch")
    st.caption("Belastungsgrenze = kleinste Stärke, ab der DSCR < 1,0 oder die Liquidität am Ende von Jahr 1 negativ "
               "wird (Bisektion). Beteiligungsrendite und Verschuldungsverlauf je Szenario folgen in Etappe 5.")


# ---------------------------------------------------------------- Wertsteigerung (Etappe 5c)

def _wertsteigerung(a, teil):
    from handwerk import wertsteigerung as WS
    WS.ergaenzen(teil)
    prof = U._profil()
    au = WS.auswertung(a, teil)
    st.markdown("**Wertsteigerungsplan** – Potenzial nach der Aufnahme, getrennt vom heutigen Wert.")
    st.caption("Keine Vorgabewerte: Je Hebel Ergebnis-Wirkung je Jahr, Wahrscheinlichkeit und Begründung eintragen. "
               "Wertänderung = Ergebnis × Wahrscheinlichkeit × (1 − Steuersatz) ÷ (i − g) − einmalige Kosten − "
               "Investition (Parameter des Ertragswerts, mittlerer Fall). Hebelliste im Verbundprofil änderbar.")
    U._raster([U._karte("Heutiger Ertragswert (mittel)", zahl_text(au["heute"]), "ohne Hebel"),
               U._karte("Wertänderung aller Hebel", zahl_text(au["summe"]) if au["summe"] is not None else "—",
                        au["grund"] or "Potenzial, nicht Teil des Kaufpreises"),
               U._karte("Ergebnis gewichtet je Jahr", zahl_text(au["ergebnis_gewichtet"]), ""),
               U._karte("Kosten und Investitionen", zahl_text(au["kosten"]), "")])
    namen = list(WS.hebel(prof)) + [n for n in teil["wertsteigerung"] if n not in WS.hebel(prof)]
    zeilen = [{"Hebel": n, **{WS.FELDER[k][0]: (teil["wertsteigerung"].get(n) or {}).get("werte", {}).get(k)
                              for k in WS.FELDER},
               "Begründung": (teil["wertsteigerung"].get(n) or {}).get("begruendung", "")} for n in namen]
    df = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=f"{S}bw_ws_{U._token()}",
                        disabled=["Hebel"],
                        column_config={WS.FELDER[k][0]: st.column_config.NumberColumn(format="%.0f")
                                       for k in WS.FELDER})
    if st.button("💾 Hebel übernehmen", key=S + "bw_ws_ok", type="primary"):
        rs = _records(df)

        def setzen(t):
            for z in rs:
                WS.hebel_setzen(t, z["Hebel"], {k: z[WS.FELDER[k][0]] for k in WS.FELDER}, z["Begründung"], prof)
        _uebernehmen(a, teil, "Wertsteigerungshebel geändert", setzen)
    if au["zeilen"]:
        st.dataframe(pd.DataFrame([{"Hebel": z["hebel"], "Ergebnis gewichtet": zahl_text(z["gewichtet"]),
                                    "Wertänderung": zahl_text(z["wertaenderung"]),
                                    "Dauer Monate": "—" if z["dauer"] is None else f"{z['dauer']:g}",
                                    "Begründung": z["begruendung"]} for z in au["zeilen"]]),
                     hide_index=True, width="stretch")


# ---------------------------------------------------------------- Grenzpreis

def _grenzpreis(a, teil):
    st.markdown("**Grenzpreis** = Eigenkapitalwert (Leitverfahren, mittel) + gesicherte Synergien − einmalige "
                "Aufnahmekosten; danach so weit gesenkt, bis der DSCR im Bear-Fall das Minimum erreicht.")
    gp = BW.grenzpreis(a, teil, U._profil())
    for f in gp["fehlt"]:
        st.warning("Fehlt: " + f)
    dscr = gp["dscr"]
    U._raster([
        U._karte("Eigenkapitalwert", zahl_text(gp["ek_wert"]), BW.VERFAHREN[gp["leitverfahren"]]),
        U._karte("Synergien (Anteil)", zahl_text(gp["synergien"]), f"{BW.p(teil, 'synergie_anteil') or 0:g} %"),
        U._karte("Aufnahmekosten", zahl_text(gp["aufnahmekosten"]), "Zahlungsplan + Führungsaufbau"),
        U._karte("vor Finanzierung", zahl_text(gp["vor_finanzierung"])),
        U._karte("Grenzpreis", zahl_text(gp["grenzpreis"]), gp["finanzierung"] or "",
                 "ok" if gp["finanzierung"] == "bestanden" else "warn" if gp["finanzierung"] else ""),
        U._karte("DSCR Bear-Fall", "—" if dscr is None else ("∞" if dscr == float("inf") else f"{dscr:.2f}"),
                 f"Minimum {gp['dscr_min']:g}")])
    for h in gp["hinweise"]:
        st.info(h)
    kv = BW.kaufpreis_vergleich(a, gp)
    if kv:
        (st.error if kv["ueber"] else st.success)(
            f"Kaufpreisvorstellung (STA-23) {zahl_text(kv['vorstellung'])} liegt "
            + ("über" if kv["ueber"] else "unter") + " dem Grenzpreis.")
    st.caption("Der Grenzpreis ist die rechnerische Obergrenze aus Ihren Parametern – keine Empfehlung. "
               "Szenarien (Bear/Bull, Verlustausgleich) folgen in Etappe 4.")


# ---------------------------------------------------------------- AWH

def _awh(a, teil):
    st.markdown("**AWH-Struktur prüfen**")
    st.caption("Das AWH-Verfahren ist strukturell umgesetzt (Ø E3 der letzten drei Jahre ÷ Basiszins + "
               "Risikozuschlag + individuelle Zu-/Abschläge). Parameter und Gewichtung sind gegen das "
               "AWH-Handbuch (aktuelle Fassung) zu prüfen. Bis dahin heißt das Verfahren „nicht verifiziert“.")
    v = teil.get("awh_verifiziert")
    if v:
        st.success(f"Verifiziert von {v['von']} am {U._datum(v['am'])} – Quelle: {v['quelle']}")
    darf = bool(U._rollen() & AWH_ROLLEN)
    if not darf:
        st.caption("Bestätigen dürfen Beteiligungsmanager und Finanzanalyst.")
    with st.form(f"{S}bw_awh_{U._token()}"):
        q = st.text_input("Quelle (Handbuch, Fassung, Seite)", (v or {}).get("quelle", ""), disabled=not darf)
        c1, c2 = st.columns(2)
        ok = c1.form_submit_button("✅ Parameter gegen Handbuch geprüft", disabled=not darf)
        zurueck = c2.form_submit_button("Bestätigung zurücknehmen", disabled=not darf or not v)
    if ok:
        if not q.strip():
            st.error("Quelle ist Pflicht.")
        else:
            _uebernehmen(a, teil, "AWH-Parameter bestätigt", lambda t: t.update(
                awh_verifiziert={"von": U._nutzer_name(), "am": W.jetzt(), "quelle": q.strip()}))
    if zurueck:
        _uebernehmen(a, teil, "AWH-Bestätigung zurückgenommen", lambda t: t.update(awh_verifiziert=None))


# ---------------------------------------------------------------- Notizen

def _notizen(a, teil):
    with st.form(f"{S}bw_form_{U._token()}"):
        og = st.text_input("Vorläufige Kaufpreis-Obergrenze (€)",
                           "" if teil.get("kaufpreis_obergrenze_vorlaeufig") is None
                           else str(teil["kaufpreis_obergrenze_vorlaeufig"]))
        ogb = st.text_area("Begründung der Obergrenze", teil.get("obergrenze_begruendung", ""))
        notiz = st.text_area("Verhandlungsnotizen", teil.get("verhandlungsnotizen", ""), height=160)
        if st.form_submit_button("💾 Notizen übernehmen"):
            x = W.parse_zahl(og) if og.strip() else None
            if og.strip() and x is None:
                st.error("Obergrenze ist keine Zahl.")
                return
            _uebernehmen(a, teil, "Notizen geändert", lambda t: t.update(
                kaufpreis_obergrenze_vorlaeufig=x, obergrenze_begruendung=ogb.strip(),
                verhandlungsnotizen=notiz.strip()))
