"""Momentum-Systeme (Qullamaggie / Martin Luk) - Oberflaeche. Etappe 1: Quellenregister, Regelwerke, Playbooks.
Es werden keine Orders ausgefuehrt. Logik/Daten: momentum_regeln.py.
h = {"lesen", "aktualisiere", "speichern"}; eigene Erfassungen in state/momentum/erfassung.json (nur anhaengen)."""
import datetime
import html

import streamlit as st

import momentum_regeln as MR

P = "mom_"
PFAD_ERFASSUNG = "state/momentum/erfassung.json"
KAT_FARBE = {"A": "#15803d", "B": "#2563eb", "C": "#ca8a04", "D": "#b91c1c"}
PROG = {"ja": "✔ programmierbar", "teilweise": "◐ Näherung nötig", "nein": "✋ diskretionär"}

CSS = """<style>
.mom-kopf { border-radius:14px; padding:10px 14px; margin:4px 0 10px; border:1px solid rgba(250,204,21,.45);
    background:rgba(250,204,21,.06); color:#F3E7C0; font-size:.88rem; }
.mom-flex { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .mom-flex { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.mom-kachel { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-radius:14px; padding:10px 12px; }
.mom-kachel .t { color:#A9ACB0; font-size:.76rem; } .mom-kachel .w { color:#fff; font-size:1.2rem; font-weight:700; }
.mom-regel { background:rgba(255,255,255,.035); border:1px solid rgba(255,255,255,.08); border-radius:12px; padding:8px 12px;
    margin-bottom:6px; }
.mom-regel .kopf { font-size:.78rem; color:#A9ACB0; } .mom-regel .txt { color:#E8ECF6; font-size:.9rem; margin:2px 0; }
.mom-regel .zit { color:#C9CED8; font-size:.8rem; font-style:italic; border-left:2px solid rgba(255,255,255,.2); padding-left:8px; }
.mom-regel .hin { color:#E9C46A; font-size:.78rem; margin-top:3px; }
.mom-kat { display:inline-block; border-radius:6px; padding:0 6px; color:#fff; font-weight:700; font-size:.75rem; margin-right:4px; }
</style>"""


def _e(x):
    return html.escape(str(x if x is not None else ""))


def _regel_html(r, quellen=None):
    q = next((x for x in (quellen or MR.QUELLEN) if x["id"] == r["quelle"]), None)
    quelle = (f'<a href="{_e(q["url"])}" target="_blank">{_e(q["id"])}</a>' if q else "keine Quelle")
    param = ", ".join(f"{k}={v}" for k, v in r["parameter"].items())
    return (f'<div class="mom-regel"><div class="kopf"><span class="mom-kat" style="background:{KAT_FARBE[r["kategorie"]]}">'
            f'{_e(r["kategorie"])}</span><b>{_e(r["id"])}</b> · {_e(r["bereich"])} · {_e(PROG.get(r["programmierbar"]))} · {quelle}</div>'
            f'<div class="txt">{_e(r["text"])}</div>'
            + (f'<div class="zit">„{_e(r["zitat"])}“</div>' if r["zitat"] else "")
            + (f'<div class="kopf">Parameter: {_e(param)}</div>' if param else "")
            + (f'<div class="hin">⚠️ {_e(r["hinweis"])}</div>' if r["hinweis"] else "") + "</div>")


def _system(system):
    s = MR.statistik().get(system, {})
    st.markdown('<div class="mom-flex">' + "".join(
        f'<div class="mom-kachel"><div class="t">Kategorie {k} · {_e(MR.KATEGORIEN[k])}</div><div class="w">{s.get(k, 0)}</div></div>'
        for k in MR.KATEGORIEN) + "</div>", unsafe_allow_html=True)
    if system == MR.ML:
        st.warning("Für Martin Luk konnte bisher **keine Originalquelle inhaltlich ausgewertet** werden (nur Videos/X). Die Regeln "
                   "unten sind fast alle **Kategorie D = Annahmen** und dienen nur als Testgerüst, bis sie verifiziert sind.")
    for setup in [x for x in MR.setups(system) if x != "alle"]:
        with st.expander(f"Playbook: {setup}", expanded=False):
            for bereich, liste in MR.playbook(system, setup).items():
                st.markdown(f"**{bereich}**")
                st.markdown("".join(_regel_html(r) for r in liste), unsafe_allow_html=True)
    with st.expander("Allgemeine Regeln (alle Setups)"):
        st.markdown("".join(_regel_html(r) for r in MR.regeln(system, "alle")), unsafe_allow_html=True)


def _quellen():
    import pandas as pd
    st.dataframe(pd.DataFrame([{"ID": q["id"], "Trader": q["trader"], "Art": q["art"], "Titel": q["titel"], "Datum": q["datum"],
                                "Zugriff": q["zugriff"], "Status": q["status"], "Inhalt": q["inhalt"], "URL": q["url"]}
                               for q in MR.QUELLEN]),
                 hide_index=True, width="stretch", key=P + "quellen",
                 column_config={"URL": st.column_config.LinkColumn("URL")})
    st.caption("„gelesen“ = Volltext ausgewertet. Videos/Livestreams werden nach deiner Vorgabe nicht heruntergeladen und keine fremden "
               "Untertitel gelesen – deren Inhalt ist NICHT ausgewertet, auch wenn der Titel erfasst ist. X/Twitter ist ohne "
               "Anmeldung nicht erreichbar. Relevante Zeitstempel folgen, sobald Video-Inhalte (z. B. über deine Erfassung) vorliegen.")


def _erfassen(h, trader_liste=None):
    st.caption("Hier trägst du Aussagen aus Videos/Interviews/X ein (z. B. beim Ansehen der TraderLion-Interviews mit Martin Luk). "
               "Einträge werden nur angehängt und mit Zeit gespeichert; ich ordne sie danach als Regel mit Kategorie ein.")
    with st.form(P + "erf_form", clear_on_submit=True):
        sp = st.columns(2)
        trader = sp[0].selectbox("Trader", trader_liste or [MR.ML, MR.QM], key=P + "erf_trader")
        url = sp[1].text_input("Quelle (URL)", key=P + "erf_url")
        sp2 = st.columns(2)
        zeit = sp2[0].text_input("Zeitstempel im Video (z. B. 12:34)", key=P + "erf_zeit")
        bereich = sp2[1].selectbox("Bereich", MR.BEREICHE, key=P + "erf_bereich")
        aussage = st.text_area("Aussage (möglichst wörtlich)", key=P + "erf_aussage")
        ok = st.form_submit_button("Speichern")
    if ok:
        if not aussage.strip():
            st.error("Bitte eine Aussage eintragen.")
        elif not h.get("speichern"):
            st.error("Speichern im State-Repo nicht möglich.")
        else:
            eintrag = {"zeit": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "trader": trader,
                       "url": url.strip()[:300], "zeitstempel": zeit.strip()[:20], "bereich": bereich, "aussage": aussage.strip()[:2000]}
            try:
                erg, _ = h["aktualisiere"](PFAD_ERFASSUNG, lambda alt: {"eintraege": list((alt or {}).get("eintraege") or []) + [eintrag]},
                                           {"eintraege": []}, "momentum: Erfassung [skip ci]")
            except Exception:
                erg = None
            (st.success if erg else st.error)("Gespeichert." if erg else "Speichern fehlgeschlagen.")
    try:
        d, _ = h["lesen"](PFAD_ERFASSUNG, {"eintraege": []})
    except Exception:
        d = {"eintraege": []}
    eintraege = (d or {}).get("eintraege") or []
    if eintraege:
        import pandas as pd
        st.dataframe(pd.DataFrame(eintraege[::-1]), hide_index=True, width="stretch", key=P + "erf_liste")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### 🚀 Momentum-Systeme · Qullamaggie & Martin Luk")
    st.markdown(f'<div class="mom-kopf">🔬 Forschungsstand <b>{_e(MR.VERSION)}</b> – Etappe 1 (Quellen + Regelwerk). Es gibt noch '
                "<b>keine Scanner-Signale, keinen Backtest und keinen Paper-Test</b>; alles Weitere folgt etappenweise. Es werden "
                "keine Orders ausgeführt. Keine Anlageberatung.</div>", unsafe_allow_html=True)
    fehler = MR.pruefen()
    if fehler:
        st.error("Regelwerk inkonsistent: " + "; ".join(fehler))
    tabs = st.tabs(["Status", "Quellen", "System A · Qullamaggie", "System B · Martin Luk", "Widersprüche & offen", "Datenbedarf",
                    "Erfassen"])
    with tabs[0]:
        for nr, inhalt, stand in MR.ETAPPEN:
            st.markdown(f"**Etappe {nr}** · {_e(inhalt)} — _{_e(stand)}_")
        st.caption("Kategorien: A Originalquelle eindeutig · B durch dokumentierte Trades nachvollziehbar · C plausible Interpretation · "
                   "D experimentelle Annahme. Eigene Interpretationen werden nie als Originalregel geführt. System C (Hybrid) entsteht "
                   "erst nach getrennten Tests von A und B.")
    with tabs[1]:
        _quellen()
    with tabs[2]:
        _system(MR.QM)
    with tabs[3]:
        _system(MR.ML)
    with tabs[4]:
        for w in MR.WIDERSPRUECHE:
            st.markdown(f"- **{', '.join(w['regeln'])}:** {_e(w['text'])} → _{_e(w['umgang'])}_")
        st.markdown("**Offene Punkte**")
        for o in MR.OFFEN:
            st.markdown(f"- {_e(o)}")
    with tabs[5]:
        import pandas as pd
        st.dataframe(pd.DataFrame([{"Daten": a, "Stand": b, "Quelle/Weg": c} for a, b, c in MR.DATENBEDARF]), hide_index=True,
                     width="stretch", key=P + "daten")
        st.caption("Ohne delistete Werte und Intraday-Historie wird ein Backtest Survivorship Bias enthalten und Einstiege nur auf "
                   "Tagesbasis annähern – das wird in Etappe 3 ausdrücklich so gekennzeichnet.")
    with tabs[6]:
        _erfassen(h)
