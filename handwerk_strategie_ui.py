"""Bereich "Markt & Strategie" der Handwerksbewertung (Etappe 4b): Lieferanten mit internem Einkaufsvergleich,
Markt und Zukunftsmatrix, Synergieregister, Strategic Fit. Rechnen: handwerk/strategie.py (deterministisch, getestet).

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py). Marktdaten werden nie automatisch geholt; die
Quelle traegt der Pruefer ein. Der Einkaufsvergleich mit Verbund-Konditionen ist intern und geht nie in den
Inhaber-Fragebogen.
"""
import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import kataloge as K
from handwerk import scoring as SC
from handwerk import strategie as SG

S = U.S
TEILE = ["Lieferanten", "Markt & Zukunft", "Synergien", "Strategic Fit"]


def _darf():
    return bool(U._rollen())


def _wer():
    return {"nutzer": U._nutzer_name(), "rolle": U._rolle_text()}


def _e(x):
    return "—" if x is None else f"{x:,.0f} €".replace(",", ".")


def _pz(x):
    return "—" if x is None else f"{x:.1f} %".replace(".", ",")


def _leer(v):
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "None", "nan")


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
    st.markdown("##### Markt & Strategie (Stufe 4–6)")
    st.caption("Alle Schwellen sind Vorgaben ohne Branchenquelle. Hypothetische Synergien sind nie im heutigen Wert "
               "enthalten.")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "sg_teil", label_visibility="collapsed")
    {"Lieferanten": _lieferanten, "Markt & Zukunft": _markt, "Synergien": _synergien,
     "Strategic Fit": _fit}[teil](a)


# ---------------------------------------------------------------- Lieferanten

def _lieferanten(a):
    with st.expander("Lieferanten-Angaben bearbeiten (LIE-01 … LIE-05)"):
        _fragen(a, ["LIE-01", "LIE-02", "LIE-03", "LIE-04", "LIE-05"], "sg_lie")
    li = SG.lieferanten(a)
    if not li["vorhanden"]:
        st.info(li["grund"] + ".")
        return
    U._raster([
        U._karte("Lieferanten", str(len(li["liste"])), f"Basis: {li['basis'] or '—'}"),
        U._karte("Größter Lieferant", _pz(li["top1"]), "Anteil am Einkauf", ""),
        U._karte("Top 3", _pz(li["top3"]), li["grund"] or "Anteil am Einkauf"),
        U._karte("Gebunden", str(sum(l["blockiert"] for l in li["liste"])), "Exklusiv, Mindestabnahme, Hersteller",
                 "warn" if any(l["blockiert"] for l in li["liste"]) else ""),
        U._karte("Konditionen nicht übertragbar", str(len(li["nicht_uebertragbar"])),
                 ", ".join(li["nicht_uebertragbar"]) or "—", "warn" if li["nicht_uebertragbar"] else "")])
    st.dataframe(pd.DataFrame([{"Kennung": l["kennung"], "Kategorie": l["kategorie"], "Volumen": _e(l["volumen"]),
                                "Bindungen": ", ".join(l["bindungen"]) or "—", "gebunden": "ja" if l["blockiert"] else "",
                                "Konditionen übertragbar": l["uebertragbar"]} for l in li["liste"]]),
                 hide_index=True, width="stretch")
    if li["nicht_uebertragbar"]:
        st.caption("Nicht übertragbare Konditionen bei Gesellschafterwechsel: als negative Synergie „Verlust von "
                   "Konditionen“ prüfen.")
    st.markdown("**Einkaufsvergleich mit Verbund-Konditionen (intern)**")
    st.caption("Konditionsvorteil in % des Volumens und einmalige Umstellungskosten je Lieferant; Quelle Pflicht. "
               "Gebundene Lieferanten zählen nicht mit. Keine Vorgabewerte.")
    ek = SG.einkauf(a)
    df = pd.DataFrame([{"Lieferant": l["kennung"], "Vorteil %": (ek.get(l["kennung"]) or {}).get("vorteil_pct"),
                        "Umstellung €": (ek.get(l["kennung"]) or {}).get("umstellung"),
                        "Quelle": (ek.get(l["kennung"]) or {}).get("quelle") or ""} for l in li["liste"]])
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}sg_ek_{U._token()}",
                         disabled=["Lieferant"] if darf else True)
    c1, c2 = st.columns(2)
    if c1.button("💾 Einkaufsvergleich übernehmen", key=S + "sg_ek_ok", disabled=not darf):
        try:
            n = SG.einkauf_setzen(a, {r["Lieferant"]: {"vorteil_pct": None if _leer(r["Vorteil %"]) else r["Vorteil %"],
                                                       "umstellung": None if _leer(r["Umstellung €"]) else r["Umstellung €"],
                                                       "quelle": "" if _leer(r["Quelle"]) else r["Quelle"]}
                                      for r in neu.to_dict("records")}, **_wer())
            if n:
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except SG.StrategieFehler as e:
            U._fehler(e)
    v = SG.einkaufsvorteil(a)
    st.caption(f"Netto-Einkaufsvorteil: {_e(v['brutto_jahr'])} je Jahr, einmalige Umstellung {_e(v['umstellung'])}."
               + ("" if not v["ausgeschlossen"] else " Nicht berücksichtigt: "
                  + "; ".join(f"{k} ({g})" for k, g in v["ausgeschlossen"])))
    if c2.button("➕ Als Synergie (Idee) ins Register", key=S + "sg_ek_syn", disabled=not darf):
        try:
            SG.synergie_aus_einkauf(a, **_wer())
            U._geaendert()
            st.rerun()
        except SG.StrategieFehler as e:
            U._fehler(e)


# ---------------------------------------------------------------- Markt und Zukunft

def _markt(a):
    st.caption("Marktpotenzial (MAR-01) und Fachkräfte (MAR-05) lassen sich nur mit Quelle bewerten (Feld Nachweis "
               "unter Risiken & Scoring → Kriterien). Daten werden nicht automatisch geholt.")
    with st.expander("Markt-Angaben bearbeiten (MAR-01 … MAR-05, ZUK-02)"):
        _fragen(a, ["MAR-01", "MAR-02", "MAR-03", "MAR-04", "MAR-05", "ZUK-02"], "sg_mar")
    st.markdown("**Zukunftsmatrix (ZUK-01): Wirkung −2 … +2 je Treiber und Horizont (Jahre)**")
    z = SG.zukunft(a)
    df = pd.DataFrame([{"Treiber": t, **{f"{h} J.": (z["matrix"].get(t) or {}).get(h) for h in SG.HORIZONTE}}
                       for t in SG.TREIBER])
    nc = st.column_config.NumberColumn(min_value=-2, max_value=2, step=1, format="%d")
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}sg_zuk_{U._token()}",
                         disabled=["Treiber"] if darf else True,
                         column_config={f"{h} J.": nc for h in SG.HORIZONTE})
    if st.button("💾 Zukunftsmatrix übernehmen", key=S + "sg_zuk_ok", disabled=not darf):
        try:
            if SG.zukunft_setzen(a, {r["Treiber"]: {h: r[f"{h} J."] for h in SG.HORIZONTE}
                                     for r in neu.to_dict("records")}, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except SG.StrategieFehler as e:
            U._fehler(e)
    U._raster([U._karte(f"Saldo {h} J.", "—" if s["n"] == 0 else f"{s['summe']:+d}", f"{s['n']} Treiber")
               for h, s in z["saldo"].items()]
              + [U._karte("Nötige Investitionen", _e(z["investitionen_summe"]),
                          f"{len(z['investitionen'])} Themen (ZUK-02)"
                          + (f", {z['investitionen_ohne_betrag']} ohne Betrag" if z["investitionen_ohne_betrag"] else ""))])
    _vorschlag(a, ["MAR-01", "MAR-02", "MAR-03", "MAR-04", "MAR-05"])


# ---------------------------------------------------------------- Synergien

def _synergien(a):
    st.caption("Wirkung je Jahr = Einsparung + Zusatzgewinn (Zusatzumsatz nur zur Information), gewichtet mit der "
               "Wahrscheinlichkeit. Status: " + " · ".join(SG.STATUS_SYN) + ". Negative Synergien zählen mit 100 %, "
               "außer eine Begründung ist erfasst. Arten negativ: " + ", ".join(SG.NEG_ARTEN) + ".")
    with st.expander("Synergieregister bearbeiten (SYN-01 positiv, SYN-02 negativ)", expanded=True):
        _fragen(a, ["SYN-01", "SYN-02"], "sg_syn")
    sy = SG.synergien(a)
    for h in sy["hinweise"]:
        st.caption("• " + h)
    if not sy["vorhanden"]:
        return
    U._raster([
        U._karte("E5: vertraglich gesichert", _e(sy["e5"]), "je Jahr (NOR-29)"),
        U._karte("E6: geprüft/geplant gewichtet", _e(sy["e6"]), "je Jahr (NOR-30)"),
        U._karte("Negative Synergien", _e(sy["negativ_summe"]), "je Jahr", "warn" if sy["negativ_summe"] else ""),
        U._karte("Netto je Jahr", _e(sy["netto"]), "ohne Ideen", "ok" if sy["netto"] > 0 else "warn"),
        U._karte("Ideen (nicht gezählt)", _e(sy["je_status"]["Idee"]), "gewichtet"),
        U._karte("Umsetzungskosten", _e(sy["umsetzung_summe"]), "einmalig, ohne Ideen")])
    st.caption(f"Synergiewert nach 5.11 (Σ Wirkung × Wahrscheinlichkeit − Umsetzungskosten, alle Status): "
               f"{_e(sy['synergiewert'])}.")
    if st.button("➕ Als Bereinigungen E5/E6 übernehmen", key=S + "sg_syn_ber", disabled=not _darf()):
        try:
            ids = SG.als_bereinigung(a, **_wer())
            U._geaendert()
            st.success("Angelegt: " + ", ".join(ids) + " (Bereich Bereinigung E1–E6).")
        except (SG.StrategieFehler, ValueError) as e:
            U._fehler(e)
    _vorschlag(a, ["STR-03"])


# ---------------------------------------------------------------- Strategic Fit

def _fit(a):
    st.markdown("**Strategischer Beitrag (SYN-05): Note 0–5 je Dimension**")
    b = SG.beitrag(a)
    df = pd.DataFrame([{"Dimension": d, "Note": b["noten"].get(d)} for d in SG.BEITRAG])
    darf = _darf()
    neu = st.data_editor(df, hide_index=True, width="stretch", key=f"{S}sg_bei_{U._token()}",
                         disabled=["Dimension"] if darf else True,
                         column_config={"Note": st.column_config.NumberColumn(min_value=0, max_value=5, step=1,
                                                                              format="%d")})
    if st.button("💾 Beitrag übernehmen", key=S + "sg_bei_ok", disabled=not darf):
        try:
            if SG.beitrag_setzen(a, {r["Dimension"]: r["Note"] for r in neu.to_dict("records")}, **_wer()):
                U._geaendert()
                st.rerun()
            st.info("Keine Änderungen.")
        except SG.StrategieFehler as e:
            U._fehler(e)
    i = SG.integration(a, U._profil())
    st.caption(f"Integrationskapazität: Bedarf {i['bedarf'] if i['bedarf'] is not None else '—'} Personentage "
               f"({i['quelle'] or 'SYN-04 bzw. IT-07'}), frei im Verbund {i['frei'] if i['frei'] else '—'}"
               + (f" – {i['grund']}" if i["grund"] else "") + ". Die freie Kapazität steht im Verbundprofil.")
    with st.expander("Überschneidungen und Integrationsbedarf bearbeiten (SYN-03, SYN-04, IT-07)"):
        _fragen(a, ["SYN-03", "SYN-04", "IT-07"], "sg_fit")
    _vorschlag(a, ["STR-01", "STR-02", "STR-04", "STR-05", "STR-06"])
    t = SC.bewerten(a, U._profil())["teilscores"]["Strategischer Fit"]
    st.caption("Teilscore Strategischer Fit (STR-01/02/04/06, MAR): "
               + ("—  " + t["grund"] if t["punkte"] is None else f"{t['punkte']:.0f} / 100"))
