"""Index- & Futures-Systeme - Oberflaeche. Phase 0: Machbarkeit, Quellen, Regeln, Wettbewerbe, Maerkte, Plattformen.
Es werden keine Orders ausgefuehrt. Daten: index_regeln.py. Teilt Darstellung und Erfassung mit momentum_ui."""
import html

import streamlit as st

import index_regeln as IR
import momentum_ui as MU

P = "idx_"
STERNE = {0: "○○○", 1: "●○○", 2: "●●○", 3: "●●●"}
COPY_ICON = {"teilweise": "◐ teilweise", "nicht umsetzbar": "✕ nicht umsetzbar"}


def _e(x):
    return html.escape(str(x if x is not None else ""))


def _machbarkeit():
    st.caption("Bewertung je 0–3: frei lesbare Regelquellen · Konkretheit der Regeln · Automatisierbarkeit · kostenlos testbare Daten. "
               "Hohe Wettbewerbsrenditen zählen bewusst NICHT mit.")
    for t in IR.rangfolge():
        p, stufe = IR.machbarkeit(t)
        with st.container(border=True):
            st.markdown(f"**{_e(t['id'])} · {_e(t['name'])}** — Machbarkeit **{p}/12 ({stufe})** · {_e(t['maerkte'])}")
            st.markdown(f"Quellen {STERNE[t['quellen']]} · Regeln {STERNE[t['regeln']]} · Automatisierbar "
                        f"{STERNE[t['automatisierbar']]} · Daten {STERNE[t['daten']]} · Copy-Trading: "
                        f"{COPY_ICON.get(t['copy'], t['copy'])}")
            st.caption(f"{t['fazit']} → Nächster Schritt: {t['naechster_schritt']}")


def _regeln():
    namen = [t["name"] for t in IR.rangfolge()]
    wahl = st.selectbox("Trader", namen, key=P + "trader")
    liste = IR.regeln(wahl)
    if not liste:
        st.info("Für diesen Trader gibt es noch keine Regel aus einer auswertbaren Quelle.")
    if wahl == IR.HT:
        _henrik()
    st.markdown("".join(MU._regel_html(r, IR.QUELLEN) for r in liste), unsafe_allow_html=True)


def _henrik():
    import pandas as pd
    st.warning(IR.HT_HINWEIS)
    with st.expander("Ablauf Long-Setup (Business Zone, zweiter Ausbruch)", expanded=True):
        for schritt, rid, stand in IR.HT_ABLAUF:
            st.markdown(f"- **{_e(schritt)}** · {_e(rid)} — _{_e(stand)}_")
    with st.expander("Testvarianten HT-01 … HT-05"):
        st.dataframe(pd.DataFrame([{"ID": a, "Variante": b, "Regeln": c, "Daten": d, "Kostenlos testbar": e}
                                   for a, b, c, d, e in IR.HT_VARIANTEN]), hide_index=True, width="stretch", key=P + "ht_var")
        for x in IR.HT_TESTPLAN:
            st.caption("• " + x)


def _wettbewerb():
    import pandas as pd
    st.dataframe(pd.DataFrame([{"Zeitraum": a, "Wettbewerb": b, "Platz": c, "Name": d, "Netto %": e}
                               for a, b, c, d, e in IR.WETTBEWERB]), hide_index=True, width="stretch", key=P + "wcc",
                 column_config={"Netto %": st.column_config.NumberColumn(format="%.1f %%")})
    for h in IR.WETTBEWERB_HINWEISE:
        st.caption("• " + h)


def seite(h):
    st.markdown(MU.CSS, unsafe_allow_html=True)
    st.markdown("### 🧭 Index- & Futures-Systeme")
    st.markdown(f'<div class="mom-kopf">🔬 Forschungsstand <b>{_e(IR.VERSION)}</b> – Phase 0 (Quellen + Machbarkeit). Noch '
                "<b>keine Strategien, kein Backtest, kein Paper-Test</b>. Es werden keine Orders ausgeführt; Echtgeldhandel ist "
                "technisch nicht vorgesehen. Keine Anlageberatung.</div>", unsafe_allow_html=True)
    fehler = IR.pruefen()
    if fehler:
        st.error("Register inkonsistent: " + "; ".join(fehler))
    tabs = st.tabs(["Machbarkeit", "Regeln", "Quellen", "Wettbewerbe", "Märkte & Daten", "Plattformen", "Status", "Erfassen"])
    with tabs[0]:
        _machbarkeit()
    with tabs[1]:
        _regeln()
    with tabs[2]:
        import pandas as pd
        st.dataframe(pd.DataFrame([{"ID": q["id"], "Trader": q["trader"], "Art": q["art"], "Titel": q["titel"], "Datum": q["datum"],
                                    "Zugriff": q["zugriff"], "Status": q["status"], "Inhalt": q["inhalt"], "URL": q["url"]}
                                   for q in IR.QUELLEN]), hide_index=True, width="stretch", key=P + "quellen",
                     column_config={"URL": st.column_config.LinkColumn("URL")})
        st.caption("Videos, Livestreams und Telegram werden nicht heruntergeladen bzw. keine fremden Untertitel gelesen; Bezahlinhalte "
                   "werden nicht umgangen – deren Inhalt ist NICHT ausgewertet.")
    with tabs[3]:
        _wettbewerb()
    with tabs[4]:
        import pandas as pd
        st.dataframe(pd.DataFrame([{"Kontrakt": a, "Markt": b, "Börse": c, "Punktwert": d, "Tick": e, "Daten (kostenlos)": f}
                                   for a, b, c, d, e, f in IR.MAERKTE]), hide_index=True, width="stretch", key=P + "maerkte")
        st.caption(IR.MAERKTE_HINWEIS)
        st.caption("Order Flow (Footprint, Delta, CVD) braucht Tickdaten mit Aggressor-Seite – kostenlos nicht verfügbar. Intraday-"
                   "Backtests ab 2015 laufen zunächst auf 1-min-CFD-Kursen (Kennzeichnung „CFD-Basis“).")
    with tabs[5]:
        import pandas as pd
        st.dataframe(pd.DataFrame([{"Name": a, "Art": b, "Möglichkeiten": c, "Für Nutzer in DE": d, "Bemerkung": e}
                                   for a, b, c, d, e in IR.PLATTFORMEN]), hide_index=True, width="stretch", key=P + "plattf")
        st.caption("Stand Wissen/Websites – Konditionen und Verfügbarkeit vor einer Kontoeröffnung selbst prüfen. Futures-Paper-Trading "
                   "läuft zunächst als eigene Simulation (deine Entscheidung).")
    with tabs[6]:
        for nr, inhalt, stand in IR.ETAPPEN:
            st.markdown(f"**Phase {nr}** · {_e(inhalt)} — _{_e(stand)}_")
    with tabs[7]:
        MU._erfassen(h, [t["name"] for t in IR.rangfolge()])
