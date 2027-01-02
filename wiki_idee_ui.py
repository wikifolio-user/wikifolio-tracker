"""KI_Invest_System (Wiki-Idee) - Oberflaeche des Modelldepots (Rechenlogik in wiki_idee.py).

Nach Bedarf: "Liste jetzt erstellen" bewertet alle Werte neu (Bewertungssystem + Investoren-Checks), holt die
aktuellen Kurse (ls-tc.de) und zeigt Kaeufe/Verkaeufe mit einem Chart der Veraenderungen. Das Modelldepot
(state/wiki_idee/depot.json) aendert sich erst mit "Als umgesetzt uebernehmen" (rueckgaengig moeglich).
Heutiger Depotwert: Tagesschlusskurse aus dem Katalog des Watchlist-Agenten.
"""
import datetime
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import aktien_signal as AS
import etf_merkmale as EM
import formate as FMT
import klassen_score as KS
import kurs_vorrat as KV
import schritte
import speicherleiste as SL
import ui_stil as UI
import wiki_dividenden as WD
import wiki_idee as WI
import wiki_vergleich as WV

PFAD_DEPOT = "state/wiki_idee/depot.json"
SL_BEREICH = "ki_invest"
PFAD_RANG = "state/wiki_idee/rangliste.json"
TEIL_TITEL = {k: t for k, t, _ in WI.BAUSTEINE}
VORSCHLAG = "_wiki_vorschlag"
SIGNAL_HILFE = ("Chartbild wie in den 📶 Index-Signalen: EMA/SMA 50/100/200 + MACD, RSI, WaveTrend, Squeeze, DMI "
                "auf Tag, Woche und Monat (−100 stark bärisch … +100 stark bullisch; T/W/M = Tag/Woche/Monat). "
                "Nur Info – fließt NICHT in Kauf, Verkauf oder Rangfolge ein (Backtest mit 1.967 Aktien: keine "
                "Vorhersagekraft).")


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def _signal_cache(symbol, _stempel):
    import requests
    return AS.abrufen(symbol, requests.get)


def signale(h, symbole):
    """{symbol: Signal} fuer Aktien (parallel, 3 Std zwischengespeichert). Fehler -> "keine Daten"."""
    symbole = sorted({s for s in symbole if s})
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    stempel = f"{jetzt.date()}-{jetzt.hour // 3}"
    get = h.get("signal_get")

    def eins(sym):
        try:
            return sym, (AS.abrufen(sym, get, jetzt) if get else _signal_cache(sym, stempel))
        except Exception as ex:
            return sym, AS.leer(type(ex).__name__)
    if not symbole:
        return {}
    with ThreadPoolExecutor(8) as pool:
        return dict(pool.map(eins, symbole))


def _symbol(p):
    """Yahoo-Kuerzel einer Aktie (Qualitaets-Score: id = Kuerzel)."""
    if p.get("art") != "aktie":
        return ""
    return str(p.get("ticker") or "") or (str(p.get("id") or "") if not str(p.get("id") or "").startswith("H:")
                                          else "")


def _investor_namen():
    """{check_id: Name der Boersenlegende} aus der Registry der Investoren-Checks."""
    try:
        import investor_checks as IC
        return {cid: r["investor"] for cid, r in IC.REGISTRY.items() if r.get("kategorie") not in ("Risiko", "Signale")}
    except Exception:
        return {}


def _warum_kurz(p, ohne_platz=False):
    """Kurzbegruendung einer Position (ohne Platz, wenn der schon daneben steht)."""
    k = WI.begruendung(p, _investor_namen())["kurz"]
    if ohne_platz and k.startswith("Platz "):
        k = k.split(" · ", 1)[1] if " · " in k else ""
    return k
try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:
    BERLIN = None


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _datum_de(text):
    d = _datum(text)
    return d.strftime("%d.%m.%Y") if d else "–"


def tageskurse(katalog_teile):
    """{WKN/ISIN (gross): kurs EUR} aus dem Katalog (taeglicher Schlusskurs)."""
    aus = {}
    for d in katalog_teile or []:
        felder = (d or {}).get("felder") or []
        for z in (d or {}).get("zeilen") or []:
            w = dict(zip(felder, z))
            try:
                k = float(w.get("kurs") or 0)
            except (TypeError, ValueError):
                continue
            if k > 0:
                for kenn in (w.get("kennung"), w.get("isin")):
                    if kenn:
                        aus.setdefault(str(kenn).upper(), k)
    return aus


def aktuelle_preise(depot, kurse):
    """{positions-id: kurs heute} - nur Werte mit Kurs im Katalog."""
    aus = {}
    for i, p in (depot.get("positionen") or {}).items():
        k = next((kurse[x.upper()] for x in (p.get("wkn"), p.get("isin")) if x and x.upper() in kurse), None)
        if k:
            aus[i] = k
    return aus


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def _vergleich_cache(symbol, start_iso, _stempel):
    import requests
    return WV.abrufen(symbol, datetime.date.fromisoformat(start_iso), requests.get)


def vergleich_laden(h, symbol, start):
    """Vergleichskurse ab dem Start (3 Std zwischengespeichert). -> (kurse, fehler)"""
    get = h.get("vergleich_get")
    try:
        if get:
            return WV.abrufen(symbol, start, get)
        jetzt = datetime.datetime.now(datetime.timezone.utc)
        return _vergleich_cache(symbol, start.isoformat(), f"{jetzt.date()}-{jetzt.hour // 3}")
    except Exception as ex:                      # nie die Seite abbrechen
        return [], type(ex).__name__


def _wertchart(depot, wert_heute, heute, vergleich=None, vergleich_name=""):
    punkte = [(datetime.datetime.combine(_datum(d), datetime.time(18)), w) for d, w in depot.get("historie") or []
              if _datum(d)]
    if wert_heute is not None:
        jetzt = _jetzt().replace(tzinfo=None)
        if not punkte or jetzt > punkte[-1][0]:
            punkte.append((jetzt, wert_heute))
    start = float(depot.get("startkapital") or WI.STARTKAPITAL)
    fig = go.Figure()
    fig.add_hline(y=start, line=dict(color="rgba(148,163,184,.6)", dash="dot", width=1))
    if vergleich:
        fig.add_trace(go.Scatter(x=[datetime.datetime.combine(d, datetime.time(18)) for d, _ in vergleich],
                                 y=[w for _, w in vergleich], mode="lines", name=vergleich_name,
                                 line=dict(color="rgba(148,163,184,.9)", dash="dash", width=1.6),
                                 hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.0f} €<extra>Vergleich</extra>"))
    fig.add_trace(go.Scatter(x=[d for d, _ in punkte], y=[w for _, w in punkte], mode="lines+markers",
                             name="Modelldepot", hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.0f} €<extra></extra>"))
    x_achse = dict(type="date", tickformat="%d.%m.%y")
    if punkte and (punkte[-1][0] - punkte[0][0]).days < 7:          # kurzer Verlauf: eine Woche zeigen
        mitte = punkte[0][0]
        x_achse["range"] = [mitte - datetime.timedelta(days=1), mitte + datetime.timedelta(days=7)]
    fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), showlegend=bool(vergleich), xaxis=x_achse,
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
                      yaxis=dict(ticksuffix=" €", tickformat=",.0f"))
    return UI.chart_stil(fig, flaeche="Depotwert")


def _positionen_tabelle(pos, preise, gesamt, sig=None):
    zeilen = []
    for p in sorted(pos, key=lambda p: p["rang"]):
        heute = preise.get(p["id"]) or p["kurs"]
        wert = p["stueck"] * heute
        z = {"Rang": p["rang"], "Name": p["name"], "WKN/ISIN": p.get("wkn") or p.get("isin") or "",
             "Gruppe": p.get("gruppe") or "", "Gesamt": p["mix"]}
        if p["art"] == "aktie":
            for k in ("score", "investoren", "unterbewertung", "qualitaet_kurs"):
                z[TEIL_TITEL[k]] = (p.get("teile") or {}).get(k)
            if sig is not None:
                s_ = sig.get(_symbol(p))
                z["Signal"] = (s_ or {}).get("punkte")
                z["Chartbild"] = AS.chartbild(s_)
        kauf = WI.einstand(p)
        z.update({"Stück": p["stueck"], "Kurs Kauf €": kauf, "Kurs heute €": heute, "Wert €": wert,
                  "Anteil %": wert / gesamt * 100 if gesamt else None,
                  "seit Kauf %": (heute / kauf - 1) * 100 if kauf else None,
                  "Warum": _warum_kurz(p) if p.get("detail") else "–"})
        zeilen.append(z)
    return pd.DataFrame(zeilen)


def _tabelle(df, key):
    cfg = {"Rang": st.column_config.NumberColumn(width="small"),
           "Gesamt": st.column_config.NumberColumn("Gesamt", format="%.0f",
                                                   help="Gesamt-Score aus allen Bausteinen (Rangfolge)"),
           "Stück": st.column_config.NumberColumn(format="%d"),
           "Kurs Kauf €": st.column_config.NumberColumn(format="%.2f"),
           "Kurs heute €": st.column_config.NumberColumn(format="%.2f"),
           "Wert €": st.column_config.NumberColumn(format="%.0f"),
           "Anteil %": st.column_config.NumberColumn(format="%.2f"),
           "seit Kauf %": st.column_config.NumberColumn(format="%+.1f"),
           "Signal": st.column_config.NumberColumn("Signal", format="%+d", help=SIGNAL_HILFE),
           "Chartbild": st.column_config.TextColumn("Chartbild", help=SIGNAL_HILFE),
           "Warum": st.column_config.TextColumn("Warum", width="large",
                                                help="Kurzbegründung – ausführlich unter „🔍 Warum dieser Wert?“")}
    cfg.update({t: st.column_config.ProgressColumn(t, min_value=0, max_value=100, format="%.0f")
                for t in TEIL_TITEL.values() if t in df.columns})
    st.dataframe(df, hide_index=True, width="stretch", column_config=cfg, key=key,
                 height=min(38 + 35 * len(df), 640))


def _kacheln(df):
    """Positionen als Kacheln: Flaeche = Wert, gruppiert nach Branche/Region, Farbe = seit Kauf %."""
    ids, labels, parents, werte, farben, texte = [], [], [], [], [], []
    for g, teil in df.groupby(df["Gruppe"].replace({"–": "Sonstige", "": "Sonstige"})):
        ids.append(f"g:{g}")
        labels.append(g)
        parents.append("")
        werte.append(float(teil["Wert €"].sum()))
        farben.append(0.0)
        texte.append(FMT.eur(float(teil["Wert €"].sum()), 0))      # Gruppe: neutral (0 %)
        for _, r in teil.iterrows():
            ids.append(f"g:{g}/{r['Name']}/{r['WKN/ISIN']}")
            labels.append(str(r["Name"])[:26])
            parents.append(f"g:{g}")
            werte.append(float(r["Wert €"]))
            seit = r["seit Kauf %"] if pd.notna(r["seit Kauf %"]) else 0.0
            farben.append(float(seit))
            texte.append(f"{FMT.eur(float(r['Wert €']), 0)} · {FMT.pct(seit, 1, vz=True)} · Gesamt {r['Gesamt']:.0f}"
                         if pd.notna(r["Gesamt"]) else f"{FMT.eur(float(r['Wert €']), 0)} · {FMT.pct(seit, 1, vz=True)}")
    fig = go.Figure(go.Treemap(ids=ids, labels=labels, parents=parents, values=werte, branchvalues="total",
                               text=texte, textinfo="label+text", tiling=dict(pad=3),
                               textfont=dict(size=13), pathbar=dict(visible=True),
                               marker=dict(colors=farben, colorscale=[[0, "#EF4444"], [0.5, "#334155"], [1, "#22C55E"]],
                                           cmid=0, cmin=-10, cmax=10, showscale=True,
                                           colorbar=dict(title="seit Kauf %", thickness=10)),
                               hovertemplate="<b>%{label}</b><br>%{text}<extra></extra>"))
    fig.update_layout(height=480, margin=dict(l=4, r=4, t=4, b=4))
    return UI.chart_stil(fig, schrumpfen=False)


def _balken(df, titel):
    d = df.sort_values("Wert €")
    farben = ["#34D399" if (v or 0) >= 0 else "#F87171" for v in d["seit Kauf %"]]
    fig = go.Figure(go.Bar(x=d["Wert €"], y=d["Name"], orientation="h", marker_color=farben,
                           customdata=d[["Stück", "seit Kauf %"]].values,
                           hovertemplate="%{y}<br>%{x:,.0f} € · %{customdata[0]} Stück · "
                                         "%{customdata[1]:+.1f} % seit Kauf<extra></extra>"))
    fig.update_layout(height=max(260, 18 * len(d) + 60), margin=dict(l=10, r=10, t=30, b=10), title=titel,
                      xaxis=dict(ticksuffix=" €", tickformat=",.0f"), yaxis=dict(tickfont=dict(size=10)))
    return UI.chart_stil(fig, schrumpfen=False)


def _jetzt():
    return datetime.datetime.now(BERLIN) if BERLIN else datetime.datetime.now()


def liste_erstellen(h, depot):
    """Bewertung aller Werte + aktuelle Kurse + Umschichtung (ohne Speichern). -> Vorschlag (dict)"""
    # Werte direkt aus "Ranglisten & Screener": Aktien = Rangliste Qualitaets-Score, ETFs = ETF-Score
    lies = h["lesen_taeglich"]
    alle = [x for x in UI.parallel_lesen(lies, [f"state/qualitaet/alle_{i}.json" for i in range(6)], None)
            if isinstance(x, dict)]
    fx = {k: v[1] for k, v in (lies("state/top50_fx.json", {}) or {}).items()
          if isinstance(v, (list, tuple)) and len(v) > 1}
    yahoo_isin = (lies("state/top50_yahoo.json", {}) or {}).get("isin") or {}
    inv = {}
    for teil in UI.parallel_lesen(h["lesen_taeglich"], [f"state/investoren/ergebnis_{i:02d}.json" for i in range(16)],
                                  None):
        inv.update((teil or {}).get("werte") or {})
    katalog = [x for x in UI.parallel_lesen(h["lesen_taeglich"], [f"state/planer/katalog_gross_{i}.json"
                                                                  for i in range(4)], None) if isinstance(x, dict)]
    eur = tageskurse(katalog)                       # EUR-Tagesschluss je WKN/ISIN
    ids = KV.kennung_ids(lies("state/top50_ids.json", {}) or {}, lies("state/top50_wikifolios.json", {}) or {})
    aktien, nur_ls = WI.handelbar(WI.aktien_aus_qualitaet(alle, yahoo_isin, fx), ids)
    bewertet = [(e, {}) for e in aktien + WI.etfs_aus_katalog(katalog)]
    rang_a, aus, rang_e = WI.ranglisten(bewertet, inv, KS.HEBEL, EM.merkmale, eur, KS.je_kennung(katalog, "etf"),
                                        heute=_jetzt().date())
    if len(rang_a) < WI.N_AKTIEN or len(rang_e) < WI.N_ETF:
        raise ValueError(f"Zu wenige bewertete Werte ({len(rang_a)} Aktien, {len(rang_e)} ETFs) – die Daten der "
                         "Agenten sind gerade unvollständig.")
    etappe2 = _etappe2_anreichern(rang_a, rang_e, inv,
                                  stand_q=max((str(x.get("stand") or "") for x in alle), default=""),
                                  stand_k=max((str(x.get("stand") or "") for x in katalog), default=""))
    # gehaltene Werte ueber die ISIN den Ranglisten zuordnen (sonst Verkauf + Neukauf desselben Werts)
    depot = WI.ids_angleichen({k: v for k, v in depot.items() if k != "vorher"}, rang_a, rang_e) if depot else {}
    jobs = []
    for w in WI.kurs_kandidaten(depot, rang_a, rang_e):
        iid = next((ids[k.upper()] for k in (w.get("wkn"), w.get("isin")) if k and k.upper() in ids), None)
        if iid:
            jobs.append((w["id"], iid))

    def holen(job):
        try:
            k = h["live_kurs"](job[1])
            return job[0], (float(k) if k and float(k) > 0 else None)
        except Exception:
            return job[0], None
    with ThreadPoolExecutor(8) as pool:
        live = {i: k for i, k in pool.map(holen, jobs) if k}
    # ohne aktuellen Kurs: letzter Tagesschluss in EUR (statt des alten Kaufkurses)
    tages = aktuelle_preise(depot, eur)
    for w in rang_a + rang_e:
        tages.setdefault(w["id"], w.get("kurs"))
    live, verworfen = WI.live_pruefen(live, tages)
    preise = {**aktuelle_preise(depot, eur), **live}
    splits = WI.split_verdacht(depot, preise)
    jetzt = _jetzt()
    neu, liste = WI.umschichten({k: v for k, v in depot.items() if k != "vorher"}, rang_a, rang_e, preise,
                                jetzt.date().isoformat(), zeitpunkt=jetzt.strftime("%Y-%m-%dT%H:%M"))
    neu["ausgeschlossen"] = aus[:200]
    return {"zeit": jetzt.strftime("%d.%m.%Y, %H:%M Uhr"), "neu": neu, "liste": liste, "basis": WI.signatur(depot),
            "splits": splits, "verworfen": verworfen,
            "alt": {k: x for k, x in depot.items() if k != "vorher"},
            "live": len(live), "kandidaten": len(jobs), "nur_ls": nur_ls, "aktien_basis": len(aktien),
            "etappe2": etappe2, "rang": {"stand": jetzt.date().isoformat(),
                                                                   "aktien": rang_a[:100], "etf": rang_e[:40]}}


AKTION_FARBE = {"Neu": "#22C55E", "Kauf": "#86EFAC", "Verkauf": "#FCA5A5", "Raus": "#EF4444"}


def _raus_grund(i, rang):
    """Warum ein Wert das Depot verlaesst: aktueller Platz oder nicht mehr in der Rangliste."""
    for art, liste in (("aktie", (rang or {}).get("aktien") or []), ("etf", (rang or {}).get("etf") or [])):
        for w in liste:
            if w["id"] == i:
                return f"jetzt nur noch Platz {w['rang']} (Score {w['mix']:.0f}) – bessere Werte rücken nach"
    return ("nicht mehr unter den vorderen Plätzen bzw. nicht mehr bewertbar (Warnsignal, kein Kurs in EUR "
            "oder keine ISIN)")


def _anreichern(zeilen, neu, alt, rang=None):
    """Auftraege + Score, Rang, Gruppe (Branche bzw. Region/Thema), Gewicht und Begruendung."""
    pos_neu, pos_alt = neu.get("positionen") or {}, (alt or {}).get("positionen") or {}
    wert = float(neu.get("wert") or 0) or 1.0
    aus = []
    for z in zeilen:
        p = pos_neu.get(z["id"]) or pos_alt.get(z["id"]) or {}
        g = p.get("gruppe") or "–"
        if z["aktion"] == "Raus":
            warum = _raus_grund(z["id"], rang)
        elif z["aktion"] == "Verkauf":
            warum = "zurück aufs Zielgewicht (Kurs gestiegen bzw. Depot neu gewichtet)"
        elif z["aktion"] == "Kauf":
            warum = "aufs Zielgewicht aufgestockt"
        else:
            warum = _warum_kurz(pos_neu.get(z["id"]) or {}) if (pos_neu.get(z["id"]) or {}).get("detail") else ""
        aus.append(dict(z, score=p.get("mix"), rang=p.get("rang"), gruppe="Sonstige" if g == "–" else g,
                        art_text="Aktie" if z["art"] == "aktie" else "ETF", warum=warum,
                        gewicht=(pos_neu.get(z["id"]) or {}).get("wert", 0) / wert * 100))
    return aus


def _filter(zeilen, key):
    """Mehrfachfilter Art / Aktion / Gruppe fuer Charts und Aufsteiger-Listen."""
    f1, f2, f3 = st.columns(3)
    arten = f1.multiselect("Art", ["Aktie", "ETF"], key=f"{key}_art", placeholder="alle")
    aktionen = f2.multiselect("Aktion", [a for a in ("Neu", "Kauf", "Verkauf", "Raus")
                                         if any(z["aktion"] == a for z in zeilen)], key=f"{key}_akt",
                              placeholder="alle")
    gruppen = f3.multiselect("Branche / Region", sorted({z["gruppe"] for z in zeilen}), key=f"{key}_grp",
                             placeholder="alle")
    return [z for z in zeilen if (not arten or z["art_text"] in arten) and (not aktionen or z["aktion"] in aktionen)
            and (not gruppen or z["gruppe"] in gruppen)]


def _treemap(zeilen, farbe):
    """Kacheln Art -> Branche/Region -> Wert; Flaeche = Betrag, Farbe = Aktion oder Score."""
    ids, labels, parents, werte, farben, texte = [], [], [], [], [], []
    summen = {}
    for z in zeilen:
        b = abs(z["betrag"])
        for k in (z["art_text"], f'{z["art_text"]}/{z["gruppe"]}'):
            summen[k] = summen.get(k, 0) + b
    for k, v in summen.items():
        ids.append(k)
        labels.append(("Aktien" if k == "Aktie" else "ETFs" if k == "ETF" else k.split("/", 1)[-1]))
        parents.append("" if "/" not in k else k.split("/", 1)[0])
        werte.append(v)
        farben.append("#1E293B" if "/" not in k else "#273449")
        texte.append(f"{FMT.eur(v, 0)}")
    skala = []
    for z in zeilen:
        ids.append(f'{z["art_text"]}/{z["gruppe"]}/{z["id"]}')
        labels.append(z["name"][:28])
        parents.append(f'{z["art_text"]}/{z["gruppe"]}')
        werte.append(abs(z["betrag"]))
        farben.append(AKTION_FARBE[z["aktion"]] if farbe == "Aktion" else None)
        skala.append(z.get("score"))
        texte.append(f'{z["aktion"]} {z["stueck"]} St. · {FMT.eur(z["betrag"], 0, vz=True)}'
                     + (f' · Score {z["score"]:.0f}' if z.get("score") is not None else ""))
    if farbe == "Aktion":
        marker = dict(colors=farben)
    else:
        werte_sc = [s_ for s_ in skala if s_ is not None]
        lo, hi = (min(werte_sc), max(werte_sc)) if werte_sc else (0, 100)
        hi = hi if hi > lo else lo + 1
        marker = dict(colors=farben[:len(summen)] + [s_ if s_ is not None else lo for s_ in skala],
                      colorscale=[[0, "#F87171"], [0.5, "#FBBF24"], [1, "#22C55E"]], cmin=lo, cmax=hi,
                      showscale=True, colorbar=dict(title="Score", thickness=10))
    marker["line"] = dict(width=1, color="rgba(15,23,42,.9)")
    fig = go.Figure(go.Treemap(ids=ids, labels=labels, parents=parents, values=werte, branchvalues="total",
                               marker=marker, text=texte, textinfo="label+text", maxdepth=3,
                               textfont=dict(size=13, color="#0B1220"), outsidetextfont=dict(size=15, color="#E2E8F0"),
                               pathbar=dict(visible=True, textfont=dict(size=13)),
                               hovertemplate="<b>%{label}</b><br>%{text}<extra></extra>", tiling=dict(pad=3)))
    fig.update_layout(height=560, margin=dict(l=4, r=4, t=28, b=4))
    return UI.chart_stil(fig, schrumpfen=False)


def _streuchart(zeilen):
    """Score (x) gegen Betrag (y): oben rechts = gut bewertet und gross gekauft."""
    fig = go.Figure()
    for a in ("Neu", "Kauf", "Verkauf", "Raus"):
        d = [z for z in zeilen if z["aktion"] == a]
        if not d:
            continue
        fig.add_trace(go.Scatter(
            x=[z.get("score") for z in d], y=[z["betrag"] for z in d], mode="markers", name=a,
            marker=dict(color=AKTION_FARBE[a], size=[8 + min(abs(z["betrag"]) / 150, 18) for z in d],
                        line=dict(width=1, color="rgba(0,0,0,.35)")),
            text=[f'{z["name"]} ({z["art_text"]}, {z["gruppe"]})' for z in d],
            hovertemplate="%{text}<br>Score %{x:.0f} · %{y:+,.0f} €<extra></extra>"))
    fig.add_hline(y=0, line=dict(color="rgba(148,163,184,.5)", width=1))
    fig.update_layout(height=440, margin=dict(l=10, r=10, t=10, b=10), xaxis_title="Score (0–100)",
                      yaxis=dict(title="Betrag", ticksuffix=" €", tickformat="+,.0f"),
                      legend=dict(orientation="h", y=-0.18))
    return UI.chart_stil(fig, schrumpfen=False)


def _etappe2_anreichern(rang_a, rang_e, inv, stand_q="", stand_k=""):
    """Datenvertrauen + Vergleichsmodell classic_v2 je Wert (nur Anzeige, die Auswahl bleibt unveraendert) und ein
    Bericht: Vergleich aktives Modell <-> classic_v2 und Wirkung einer Hochrechnung fehlender Daten."""
    from investor_checks import basis as IB
    from kennzahlen import classic_v2 as V2
    from kennzahlen import datenvertrauen as DV
    from kennzahlen import fehlwerte as FWL
    zeilen, hoch, mit_fp = [], [], 0
    for w in rang_a:
        d = w.setdefault("detail", {})
        q = dict(d.get("q") or {}, gesamt=(w.get("teile") or {}).get("score"))
        i_ = inv.get(w.get("ticker") or "") or {}
        typ = IB.sektor_typ({"sektor": "", "branche": w.get("gruppe") or ""})
        dv = DV.aktie(q, i_, stand=stand_q, sektor_typ=typ)
        v2 = V2.bewerte(q, i_)
        d["dv"] = {"score": dv["score"], "teile": dv["teile"], "warnungen": dv["warnungen"][:3]}
        d["v2"] = {k: v2[k] for k in ("v2", "qualitaet_v2", "risiko", "gewichte")}
        zeilen.append({"id": w["id"], "v1": w["mix"], "v2": v2["v2"]})
        if isinstance(q.get("fp"), dict) and q.get("pt"):
            mit_fp += 1
            hoch.append({"id": w["id"], "v1": q["gesamt"], "v2": FWL.hochgerechnet(q["pt"], q["fp"])[1]})
    for w in rang_e:
        d = w.setdefault("detail", {})
        dv = DV.etf(d.get("etf") or {}, stand=stand_k)
        d["dv"] = {"score": dv["score"], "teile": dv["teile"], "warnungen": dv["warnungen"][:3]}
    namen = {w["id"]: w["name"] for w in rang_a}
    top_dv = [w["detail"]["dv"]["score"] for w in rang_a[:WI.N_AKTIEN] if w["detail"]["dv"]["score"] is not None]
    # Etappe 3: erweiterte Teilbewertungen - Mittel der Top 50 und Rangkorrelation zum Qualitaets-Score
    # (hohe Korrelation = misst weitgehend dasselbe -> Doppelzaehlungsgefahr)
    erweitert = {}
    for kz_, titel in (("eq", "Earnings Quality"), ("pr", "Profitabilität"), ("cf", "Cashflow-Qualität"),
                       ("ka", "Kapitalallokation")):
        paare = [((w["detail"].get("inv") or {}).get("x") or {}).get(kz_) for w in rang_a]
        mit = [{"id": w["id"], "v1": (w.get("teile") or {}).get("score"), "v2": p}
               for w, p in zip(rang_a, paare) if p is not None and (w.get("teile") or {}).get("score") is not None]
        top = [p for p in paare[:WI.N_AKTIEN] if p is not None]
        erweitert[kz_] = {"titel": titel, "n": len(mit), "top_mittel": round(sum(top) / len(top)) if top else None,
                          "korr_qualitaet": V2.vergleich(mit, WI.N_AKTIEN).get("spearman") if len(mit) >= 3 else None}
    v = V2.vergleich(zeilen, WI.N_AKTIEN)
    h = V2.vergleich(hoch, WI.N_AKTIEN) if len(hoch) >= 3 else None
    for erg in (v, h):
        if erg:
            erg["neu_in_top"] = [namen.get(i, i) for i in erg.get("neu_in_top", [])[:10]]
            erg["raus_aus_top"] = [namen.get(i, i) for i in erg.get("raus_aus_top", [])[:10]]
    return {"erweitert": erweitert,
            "dv_top_mittel": round(sum(top_dv) / len(top_dv)) if top_dv else None,
            "dv_top_unter70": sum(1 for x in top_dv if x < 70), "n": len(rang_a), "mit_fp": mit_fp,
            "v2": {k: v.get(k) for k in ("n", "spearman", "top_gleich", "top", "neu_in_top", "raus_aus_top")},
            "hoch": {k: h.get(k) for k in ("n", "spearman", "top_gleich", "top", "neu_in_top", "raus_aus_top")}
            if h else None}


def _etappe2_zeigen(e):
    """Bericht Etappe 2 - nur Information, die Liste nutzt weiter das aktive Modell."""
    if not e:
        return
    with st.expander("🧪 Datenvertrauen, erweiterte Analyse & Vergleichsmodelle (nur Information)"):
        c1, c2 = st.columns(2)
        c1.metric("Ø Datenvertrauen Top 50", f"{e['dv_top_mittel']}/100" if e.get("dv_top_mittel") is not None
                  else "–", f"{e['dv_top_unter70']} Werte unter 70", delta_color="off")
        v2 = e.get("v2") or {}
        c2.metric("classic_v2: gleiche Top 50", f"{v2.get('top_gleich', '–')} von {v2.get('top', '–')}",
                  f"Rangkorrelation {v2['spearman']:.2f}".replace(".", ",") if v2.get("spearman") is not None
                  else "", delta_color="off")
        st.caption("**classic_v2** = katalogkonform: 55 % Qualität (Red-Flag-Abzug höchstens 30) + 35 % Legenden-"
                   "Konsens + 10 % Risiko. Der Risiko-Score ist **vorläufig, nicht katalogbestätigt** (aus Risiko-Stufe "
                   "und Risiko-Modellen). Aktiv bleibt das heutige Modell.")
        if v2.get("neu_in_top"):
            st.markdown("**Mit classic_v2 neu in den Top 50:** " + ", ".join(v2["neu_in_top"]))
            st.markdown("**Fielen heraus:** " + ", ".join(v2.get("raus_aus_top") or []))
        erw = e.get("erweitert") or {}
        if erw:
            st.markdown("**Erweiterte Analyse (Etappe 3):** Mittel der Top 50 und Rangkorrelation mit dem "
                        "Qualitäts-Score – nahe 1 heißt „misst weitgehend dasselbe“ (Doppelzählungsgefahr).")
            st.dataframe(pd.DataFrame([{"Teilbewertung": v["titel"], "Ø Top 50": v["top_mittel"],
                                        "Korrelation mit Qualität": v["korr_qualitaet"], "Aktien mit Daten": v["n"]}
                                       for v in erw.values()]), hide_index=True, width="stretch", key="wiki_e3",
                         column_config={"Korrelation mit Qualität": st.column_config.NumberColumn(format="%.2f")})
            if not any(v["n"] for v in erw.values()):
                st.caption("Die erweiterte Analyse schreibt der Investoren-Agent ab seinem nächsten Wochenlauf mit.")
        h = e.get("hoch")
        st.markdown("**Fehlende Daten im Qualitäts-Score:** Heute zählt ein Kriterium ohne Daten 0 Punkte.")
        if h:
            st.caption(f"Würde man die Punkte je Bereich auf die Kriterien mit Daten hochrechnen, blieben "
                       f"{h.get('top_gleich')} von {h.get('top')} der Top 50 (nach Qualitäts-Score) gleich, "
                       f"Rangkorrelation {h['spearman']:.2f}. ".replace(".", ",", 1)
                       + (f"Neu oben: {', '.join(h['neu_in_top'][:6])}." if h.get("neu_in_top") else ""))
        else:
            st.caption(f"Die Angabe, welche Punkte wegen fehlender Daten fehlen, schreibt der Qualitäts-Agent ab "
                       f"seinem nächsten Lauf mit (rollierend) – bisher bei {e.get('mit_fp', 0)} von {e.get('n')} "
                       "Aktien vorhanden.")


def _veraenderungschart(zeilen, n=25):
    """Die groessten Kaeufe und Verkaeufe (je hoechstens n), nach Betrag sortiert."""
    kauf = sorted([z for z in zeilen if z["betrag"] > 0], key=lambda z: -z["betrag"])[:n]
    verk = sorted([z for z in zeilen if z["betrag"] < 0], key=lambda z: z["betrag"])[:n]
    d = sorted(kauf + verk, key=lambda z: z["betrag"])
    fig = go.Figure(go.Bar(
        x=[z["betrag"] for z in d], y=[f'{z["name"][:30]}' for z in d], orientation="h",
        marker_color=[AKTION_FARBE[z["aktion"]] for z in d],
        customdata=[[z["aktion"], z["stueck"], z["kurs"]] for z in d],
        hovertemplate="%{customdata[0]} · %{y}<br>%{x:+,.0f} € · %{customdata[1]} Stück zu "
                      "%{customdata[2]:,.2f} €<extra></extra>"))
    fig.update_layout(height=max(260, 20 * len(d) + 60), margin=dict(l=10, r=10, t=10, b=10),
                      xaxis=dict(ticksuffix=" €", tickformat="+,.0f"), yaxis=dict(tickfont=dict(size=10)))
    return UI.chart_stil(fig, schrumpfen=False)


HP_CSS = """<style>
.hp { display:flex; flex-direction:column; gap:6px; margin:4px 0 10px; }
.hp-z { display:grid; grid-template-columns:52px 58px 1fr auto; align-items:center; gap:10px; padding:8px 12px;
        border-radius:14px; background:rgba(148,163,184,.07); border:1px solid rgba(148,163,184,.16); }
.hp-z.hp-top { background:linear-gradient(90deg, rgba(251,191,36,.16), rgba(148,163,184,.05)); }
.hp-platz { font-size:1.65rem; font-weight:800; text-align:center; font-variant-numeric:tabular-nums;
            letter-spacing:-.02em; }
.hp-p1 { color:#FBBF24; } .hp-p2 { color:#CBD5E1; } .hp-p3 { color:#D97706; }
.hp-bew { font-size:.8rem; font-weight:800; text-align:center; padding:4px 0; border-radius:8px; }
.hp-hoch { color:#052E16; background:#4ADE80; } .hp-runter { color:#450A0A; background:#F87171; }
.hp-gleich { color:#E2E8F0; background:rgba(148,163,184,.28); }
.hp-neu { color:#422006; background:#FBBF24; } .hp-wieder { color:#082F49; background:#7DD3FC; }
.hp-name b { display:block; font-size:.98rem; line-height:1.25; }
.hp-name small { opacity:.75; font-size:.78rem; line-height:1.3; }
.hp-vor { text-align:right; font-size:.75rem; opacity:.8; line-height:1.3; white-space:nowrap; }
.hp-vor b { display:block; font-size:1rem; opacity:1; }
.hp-raus { opacity:.7; }
.hp-warum { display:block; color:#A5B4FC; opacity:.95 !important; }
@media (max-width: 640px) {
  .hp-z { grid-template-columns:40px 46px 1fr; gap:8px; padding:7px 9px; }
  .hp-vor { grid-column:3; text-align:left; white-space:normal; margin-top:-4px; }
  .hp-vor b { display:inline; font-size:.8rem; margin-right:3px; }
  .hp-vor br { display:none; } .hp-vor .hp-tr::before { content:" · "; }
  .hp-platz { font-size:1.3rem; }
}
</style>"""
BEWEGUNG = {"hoch": "▲ {d}", "runter": "▼ {d}", "gleich": "=", "neu": "NEU", "wieder": "RE"}


def _score_text(p):
    """Aktien: Qualitaets-Score wie in Ranglisten & Screener + Gesamt; ETFs: ETF-Score."""
    q = (p.get("teile") or {}).get("score")
    if p.get("art") == "aktie" and q is not None:
        return f"Qualität {q:.0f} · Gesamt {p['mix']:.0f}" if p.get("mix") is not None else f"Qualität {q:.0f}"
    return f"ETF-Score {p['mix']:.0f}" if p.get("mix") is not None else ""


def _hitparade_html(zeilen, raus, titel):
    """Chartliste wie in einer Musik-Hitparade: Platz, Bewegung, Name, Wochen/Listen, hoechster Platz."""
    h = [HP_CSS, f'<div class="hp" role="list" aria-label="{_esc(titel)}">']
    for z in zeilen:
        p = z["p"]
        bew = BEWEGUNG[z["bewegung"]].format(d=abs(z["delta"] or 0))
        top = " hp-top" if z["platz"] <= 3 else ""
        pk = f" hp-p{z['platz']}" if z["platz"] <= 3 else ""
        info = " · ".join(x for x in (
            "ETF" if p["art"] == "etf" else (p.get("gruppe") or ""),
            _score_text(p),
            f"{p['stueck']} Stück · {FMT.eur(p['stueck'] * p['kurs'], 0)}") if x and x != "–")
        vor = (f"<b>{z['vorher']}</b>letzte Liste" if z["vorher"] else "<b>–</b>letzte Liste")
        warum = _warum_kurz(p) if p.get("detail") else ""
        h.append(f'<div class="hp-z{top}" role="listitem"><div class="hp-platz{pk}">{z["platz"]}</div>'
                 f'<div class="hp-bew hp-{z["bewegung"]}">{bew}</div>'
                 f'<div class="hp-name"><b>{_esc(p["name"])}</b><small>{_esc(info)}</small>'
                 + (f'<small class="hp-warum">💡 {_esc(warum)}</small>' if warum else "") + '</div>'
                 f'<div class="hp-vor">{vor}<br><span class="hp-tr">{z["listen"]}. Liste · bester Platz {z["best"]}'
                 '</span></div></div>')
    h.append("</div>")
    if raus:
        h.append('<div class="hp hp-raus"><div style="font-weight:700;margin:6px 0 2px">⬇️ Aus den Charts gefallen'
                 f' ({len(raus)})</div>')
        for r in raus:
            p = r["p"]
            h.append(f'<div class="hp-z" role="listitem"><div class="hp-platz">–</div>'
                     f'<div class="hp-bew hp-runter">RAUS</div><div class="hp-name"><b>{_esc(p["name"])}</b>'
                     f'<small>{_esc(p.get("gruppe") or "")}</small></div>'
                     f'<div class="hp-vor"><b>{r["vorher"]}</b>letzte Liste</div></div>')
        h.append("</div>")
    return "".join(h)


def _esc(t):
    return str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _charts_zeigen(neu_depot, alt_depot, key):
    """Hitparade der Aktien (Top 50) und ETFs (Top 20) im Vergleich zum vorigen Stand."""
    stat = (alt_depot or {}).get("charts") or {}
    t1, t2 = st.tabs(["🎵 Aktien-Charts", "🎵 ETF-Charts"])
    for tab, art, titel in ((t1, "aktie", "Aktien"), (t2, "etf", "ETFs")):
        with tab:
            zeilen, raus = WI.hitparade(neu_depot, alt_depot, art, stat)
            if not zeilen:
                st.caption("Keine Werte.")
                continue
            neu_n = sum(1 for z in zeilen if z["bewegung"] in ("neu", "wieder"))
            hoch = sum(1 for z in zeilen if z["bewegung"] == "hoch")
            runter = sum(1 for z in zeilen if z["bewegung"] == "runter")
            st.caption(f"Top {len(zeilen)} {titel} nach Score · {neu_n} Neueinsteiger · {hoch} gestiegen · "
                       f"{runter} gefallen · {len(raus)} raus. Bewegung gegenüber der letzten übernommenen Liste "
                       "(NEU = erstmals dabei, RE = Wiedereinstieg).")
            st.markdown(_hitparade_html(zeilen, raus, f"{titel}-Charts"), unsafe_allow_html=True)


def _auf_ab(zeilen, n=10):
    """Aufsteiger (neu + aufgestockt) und Absteiger (raus + reduziert) nebeneinander."""
    def karte(titel, liste, plus):
        st.markdown(f"**{titel}** ({len(liste)})")
        if not liste:
            st.caption("–")
            return
        for z in liste[:n]:
            sc = f' · Score {z["score"]:.0f}' if z.get("score") is not None else ""
            st.markdown(f'<div class="wiki-aa"><span class="{"pt-up" if plus else "pt-down"}">'
                        f'{"▲" if plus else "▼"} {FMT.eur(abs(z["betrag"]), 0)}</span> '
                        f'{z["aktion"]} · <b>{z["name"][:34]}</b><br><small>{z["stueck"]} Stück · '
                        f'{z["art_text"]} · {z["gruppe"]}{sc}</small>'
                        + (f'<br><small class="wiki-warum">💡 {_esc(z["warum"])}</small>' if z.get("warum") else "")
                        + '</div>', unsafe_allow_html=True)
        if len(liste) > n:
            st.caption(f"… und {len(liste) - n} weitere (Tabelle unten)")
    st.markdown("<style>.wiki-aa{padding:6px 0;border-bottom:1px solid rgba(148,163,184,.15);"
                "line-height:1.35}.wiki-warum{opacity:.85}</style>", unsafe_allow_html=True)
    try:
        import portfolio_builder_ui as _PB
        handy = _PB._smartphone()
    except Exception:
        handy = False
    c1, c2 = (st.container(), st.container()) if handy else st.columns(2)
    with c1:
        karte("⬆️ Aufsteiger: neu & aufgestockt",
              sorted([z for z in zeilen if z["betrag"] > 0], key=lambda z: -z["betrag"]), True)
    with c2:
        karte("⬇️ Absteiger: raus & reduziert",
              sorted([z for z in zeilen if z["betrag"] < 0], key=lambda z: z["betrag"]), False)


def _vorschlag_zeigen(h, v):
    zeilen, summe = WI.betraege(v["liste"])
    neu = v["neu"]
    st.markdown(f"**Liste vom {v['zeit']}**")
    k1, k2 = st.columns(2)
    k3, k4 = st.columns(2)
    k1.metric("Depotwert jetzt", FMT.eur(neu["wert"], 0))
    k2.metric("Anpassungen", f"{len(zeilen)}", f"{sum(1 for z in zeilen if z['betrag'] < 0)} Verkäufe · "
              f"{sum(1 for z in zeilen if z['betrag'] > 0)} Käufe", delta_color="off")
    k3.metric("Verkaufen für", FMT.eur(summe["verkauf"], 0))
    k4.metric("Kaufen für", FMT.eur(summe["kauf"], 0), f"Kasse danach {FMT.eur(neu['kasse'], 0)}", delta_color="off")
    st.caption(f"Aktuelle Kurse von ls-tc.de für {v['live']} von {v['kandidaten']} Werten, übrige mit dem letzten "
               "Tagesschluss. Im wikifolio kann der Ausführungskurs abweichen – erst verkaufen, dann kaufen. "
               f"Auswahl aus {FMT.zahl(v.get('aktien_basis') or 0, 0)} Aktien des Qualitäts-Scores "
               + ("mit ISIN, die bei Lang & Schwarz handelbar sind." if v.get("nur_ls") else
                  "mit ISIN (Handelbarkeit bei Lang & Schwarz bitte im wikifolio prüfen)."))
    ruhe = sum(1 for p in (neu.get("positionen") or {}).values() if p.get("ruhe"))
    if ruhe:
        st.caption(f"🧘 Nicht-handeln-Zone: {ruhe} gehaltene Position{'en' if ruhe != 1 else ''} weich"
                   f"{'en' if ruhe != 1 else 't'} höchstens {WI.NICHT_HANDELN * 100:.0f} % vom Zielwert ab und "
                   f"{'werden' if ruhe != 1 else 'wird'} nicht angepasst – spart Aufträge und Spread.")
    if v.get("verworfen"):
        st.caption(f"{len(v['verworfen'])} Live-Kurs(e) wichen um mehr als 50 % vom letzten Tagesschluss ab und wurden "
                   "verworfen – dort gilt der Tagesschluss.")
    splits = v.get("splits") or []
    if splits:
        st.error("⚠️ **Möglicher Aktiensplit oder Kapitalmaßnahme** – die Stückzahl im Modelldepot stimmt dann nicht "
                 "mehr, und die Liste schlägt falsche Käufe/Verkäufe vor:\n\n"
                 + "\n".join(f"- **{_esc(x['name'])}**: gespeichert {FMT.eur(x['vorher'], 2)} → jetzt "
                             f"{FMT.eur(x['jetzt'], 2)} (Faktor ≈ {x['faktor']:.2f})".replace(".", ",", 1)
                             for x in splits)
                 + "\n\nBitte die Stückzahl im wikifolio prüfen, unter „✏️ Bestand an meine echte Umsetzung anpassen“ "
                 "korrigieren und die Liste neu erstellen.")
    _etappe2_zeigen(v.get("etappe2"))
    if not zeilen:
        st.success("Keine Anpassungen nötig – das Depot entspricht der aktuellen Rangliste.")
    else:
        reich = _anreichern(zeilen, neu, v.get("alt"), v.get("rang"))
        gefiltert = _filter(reich, "wiki_vf")
        if not gefiltert:
            st.info("Kein Auftrag passt zum Filter.")
        else:
            ansicht = st.pills("Darstellung", ["🎵 Charts", "🗺️ Gewichtung", "⭐ Bewertung", "↕️ Käufe/Verkäufe"],
                               default="🎵 Charts", key="wiki_ansicht") or "🎵 Charts"
            if ansicht == "🎵 Charts":
                _charts_zeigen(neu, v.get("alt") or {}, "vorschlag")
            elif ansicht == "🗺️ Gewichtung":
                einheitlich = len({z["aktion"] for z in gefiltert}) == 1
                farbe = st.segmented_control("Farbe", ["Aktion", "Score"], default="Score" if einheitlich else "Aktion",
                                             key=f"wiki_farbe_{int(einheitlich)}") or "Aktion"
                st.caption("Fläche = Betrag, gruppiert nach Art und Branche bzw. Region/Thema. Grün = kaufen, "
                           "rot = verkaufen (bei „Score“: grün = hoch bewertet). Kachel antippen = hineinzoomen.")
                st.plotly_chart(_treemap(gefiltert, farbe), width="stretch", key="wiki_treemap",
                                config={"displayModeBar": False})
            elif ansicht == "⭐ Bewertung":
                st.caption("Je weiter rechts, desto besser bewertet; oberhalb der Linie wird gekauft, darunter "
                           "verkauft. Punktgröße = Betrag.")
                st.plotly_chart(_streuchart(gefiltert), width="stretch", key="wiki_streu",
                                config={"displayModeBar": False})
            else:
                st.caption("Die größten Käufe und Verkäufe (je höchstens 25).")
                st.plotly_chart(_veraenderungschart(gefiltert), width="stretch", key="wiki_veraenderung",
                                config={"displayModeBar": False})
            _auf_ab(gefiltert)
        quelle = {**((v.get("alt") or {}).get("positionen") or {}), **(neu.get("positionen") or {})}
        sym = {z["id"]: _symbol({**quelle.get(z["id"], {}), "id": z["id"], "art": z["art"]}) for z in zeilen}
        sig_v = (signale(h, sym.values()) if st.session_state.get("wiki_signal", True) and any(sym.values())
                 else {})
        df = pd.DataFrame([{"Aktion": z["aktion"], "Stück": z["stueck"], "Name": z["name"],
                            "Signal": (sig_v.get(sym[z["id"]]) or {}).get("punkte"),
                            "Chartbild": AS.chartbild(sig_v.get(sym[z["id"]])) if sym[z["id"]] else "",
                            "WKN/ISIN": z["wkn"] or z["isin"], "Art": "Aktie" if z["art"] == "aktie" else "ETF",
                            "Kurs jetzt €": z["kurs"], "Betrag €": z["betrag"], "Bestand vorher": z["vorher"],
                            "Bestand nachher": z["nachher"], "Stück ausgeführt": z["stueck"],
                            "Ausführungskurs €": z["kurs"]} for z in zeilen], index=[z["id"] for z in zeilen])
        st.markdown("**Deine tatsächliche Umsetzung im wikifolio** – weicht etwas ab, hier die echten Werte "
                    "eintragen (Stück **0** = nicht ausgeführt). Übernommen wird genau das.")
        ist_df = st.data_editor(
            df, hide_index=True, width="stretch", key=f"wiki_ist_{v['zeit']}", height=min(38 + 35 * len(df), 560),
            disabled=[c for c in df.columns if c not in ("Stück ausgeführt", "Ausführungskurs €")],
            column_config={"Kurs jetzt €": st.column_config.NumberColumn(format="%.2f"),
                           "Betrag €": st.column_config.NumberColumn(format="%+.2f"),
                           "Signal": st.column_config.NumberColumn("Signal", format="%+d", help=SIGNAL_HILFE),
                           "Chartbild": st.column_config.TextColumn("Chartbild", help=SIGNAL_HILFE),
                           "Stück ausgeführt": st.column_config.NumberColumn(min_value=0, step=1, format="%d"),
                           "Ausführungskurs €": st.column_config.NumberColumn(min_value=0.0, step=0.01,
                                                                              format="%.2f")})
        st.session_state["_wiki_ist"] = {i: {"stueck": int(r["Stück ausgeführt"] or 0),
                                             "kurs": float(r["Ausführungskurs €"] or 0) or None}
                                         for i, r in ist_df.iterrows()}
        st.download_button("⬇️ Liste als CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                           file_name=f"KI_Invest_System_liste_{neu['laeufe'][-1]['zeit'].replace(':', '')}.csv",
                           mime="text/csv", key="wiki_vorschlag_csv")
    split_ok = not splits or st.checkbox("Geprüft: kein Split – die Kursbewegung ist echt", key="wiki_split_ok")
    b1, b2 = st.columns(2)
    if b1.button("✅ Als umgesetzt übernehmen", key="wiki_uebernehmen", type="primary", width="stretch",
                 disabled=not h.get("schreiben_ok", True) or not split_ok,
                 help="Setzt das Modelldepot auf diesen Stand – die nächste Liste rechnet davon aus."):
        konflikt = []

        neu_ist = WI.ausfuehren(v.get("alt") or {}, neu, st.session_state.get("_wiki_ist") or {})
        neu_ist["charts"] = WI.charts_fortschreiben((v.get("alt") or {}).get("charts"), neu_ist)

        def aendern(gespeichert):
            neu_ = WI.uebernehmen(gespeichert or {}, neu_ist, v["basis"])
            if neu_ is None:
                konflikt.append(True)
            return neu_
        ok, _ = h["schreiben"](PFAD_DEPOT, aendern, {}, "wiki-idee: umschichtung übernommen [skip ci]")
        if konflikt:
            st.error("Das Modelldepot wurde inzwischen geändert – bitte die Liste neu erstellen.")
        elif ok:
            h["schreiben"](PFAD_RANG, lambda _alt: v["rang"], {}, "wiki-idee: rangliste [skip ci]")
            st.session_state.pop(VORSCHLAG, None)
            st.session_state["_wiki_meldung"] = "✅ Übernommen – das Modelldepot ist auf dem neuen Stand."
            st.rerun()
        else:
            st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")
    if b2.button("✖️ Verwerfen", key="wiki_verwerfen", width="stretch"):
        st.session_state.pop(VORSCHLAG, None)
        st.rerun()


def seite(h):
    """h: {"lesen": ungecachtes Lesen, "lesen_taeglich", "schreiben": gh_aktualisiere, "schreiben_ok": bool,
    "live_kurs": instrument_id -> kurs}"""
    schritte.leiste(st, "wiki")
    depot = h["lesen"](PFAD_DEPOT, {}) or {}
    rang = h["lesen"](PFAD_RANG, {}) or {}
    heute = _jetzt().date()
    if st.session_state.get("_wiki_meldung"):
        st.success(st.session_state.pop("_wiki_meldung"))

    # 1 - Liste erstellen
    schritte.titel(st, "wiki", 1)
    st.caption("Nimmt die Aktien aus dem ⭐ Qualitäts-Score und die ETFs aus dem 🏅 ETF-Score von „Ranglisten & "
               "Screener“, ergänzt um Investoren-Checks und fairen Wert, holt die aktuellen Kurse und berechnet die Käufe und Verkäufe für das Modelldepot"
               + ("." if depot.get("positionen") else " – beim ersten Mal die Startkäufe für 100.000 €."))
    if st.button("📋 Liste jetzt erstellen", key="wiki_erstellen", type="primary", width="stretch"):
        with st.spinner("Bewerte alle Werte und hole aktuelle Kurse …"):
            try:
                st.session_state[VORSCHLAG] = liste_erstellen(h, depot)
            except Exception as e:
                st.error(f"Liste konnte nicht erstellt werden: {e}")
    v = st.session_state.get(VORSCHLAG)
    if v:
        _vorschlag_zeigen(h, v)

    if not depot.get("positionen"):
        _methodik()
        return

    # 2 - Ueberblick
    katalog = [d for d in UI.parallel_lesen(h["lesen_taeglich"], [f"state/planer/katalog_gross_{i}.json"
                                                                  for i in range(4)], None) if isinstance(d, dict)]
    preise = aktuelle_preise(depot, tageskurse(katalog))
    wert_heute = WI.bewerten_depot(depot, preise)
    start = float(depot.get("startkapital") or WI.STARTKAPITAL)
    pos = list(depot["positionen"].values())
    a = [p for p in pos if p["art"] == "aktie"]
    e = [p for p in pos if p["art"] == "etf"]
    schritte.titel(st, "wiki", 2)
    k1, k2 = st.columns(2)
    k3, k4 = st.columns(2)
    k1.metric("Depotwert heute", FMT.eur(wert_heute, 0), FMT.eur(wert_heute - start, 0, vz=True) + " seit Start")
    k2.metric("Entwicklung seit Start", FMT.pct((wert_heute / start - 1) * 100, 1, vz=True),
              f"Start {_datum_de(depot.get('start'))}", delta_color="off")
    k3.metric("Positionen", f"{len(a)} Aktien · {len(e)} ETFs", f"Kasse {FMT.eur(depot.get('kasse') or 0, 0)}",
              delta_color="off")
    laeufe = depot.get("laeufe") or []
    k4.metric("Letzte Umschichtung", _datum_de(depot.get("stand")), f"{len(laeufe)} Umschichtung" + ("en" if len(laeufe) != 1 else ""),
              delta_color="off")
    st.caption(f"Kurse „heute“: letzter Tagesschluss aus den Ranglisten-Daten ({len(preise)} von {len(pos)} Werten; "
               "fehlende mit dem zuletzt gespeicherten Kurs). Dividenden zählen, sobald sie unter „💶 Dividenden“ "
               "in die Kasse gebucht sind. Modellrechnung – keine "
               "echten Trades, keine Anlageberatung.")
    splits_heute = WI.split_verdacht(depot, preise)
    if splits_heute:
        st.warning("⚠️ Möglicher Aktiensplit bei " + ", ".join(x["name"] for x in splits_heute)
                   + " – bitte Stückzahl im wikifolio prüfen und unten unter „Bestand anpassen“ korrigieren.")
    wahl = st.selectbox("Vergleich mit", list(WV.VERGLEICHE), format_func=lambda k: WV.VERGLEICHE[k][0],
                        key="wiki_vergleich", index=list(WV.VERGLEICHE).index(WV.STANDARD),
                        help="Vergleichswert ab dem Start des Modelldepots, auf das Startkapital umgerechnet.")
    linie, kz = None, None
    start_tag = _datum(depot.get("start"))
    if start_tag:
        kurse, fehler = vergleich_laden(h, wahl, start_tag)
        linie = WV.skalieren(kurse, start_tag, start) if kurse else None
        if linie:
            kz = WV.kennzahlen(WV.depot_punkte(depot, wert_heute, heute), linie, start)
        else:
            st.caption(f"Vergleichskurse nicht verfügbar ({fehler or 'kein Kurs bis zum Starttag'}).")
    if kz:
        name, mit_div = WV.VERGLEICHE[wahl]
        v1, v2, v3 = st.columns(3)
        v1.metric("Modelldepot seit Start", FMT.pct(kz["depot_pct"], 1, vz=True),
                  f"größter Rückgang {FMT.pct(kz['depot_dd'], 1)}", delta_color="off")
        v2.metric("Vergleich seit Start", FMT.pct(kz["vergleich_pct"], 1, vz=True),
                  f"größter Rückgang {FMT.pct(kz['vergleich_dd'], 1)}", delta_color="off")
        vp = kz["vorsprung_pp"]
        v3.metric("Vorsprung", FMT.zahl(vp, 1, vz=True) + " Pp",
                  "✅ besser als der Vergleich" if vp > 0.05 else
                  ("🔻 schlechter als der Vergleich" if vp < -0.05 else "gleichauf"), delta_color="off",
                  help="Prozentpunkte: Entwicklung des Modelldepots minus Entwicklung des Vergleichs seit Start")
        st.caption(f"Vergleich: {name}, Tagesschluss in € bis {_datum_de(kz['vergleich_bis'].isoformat())}. "
                   + ("Beide mit Dividenden (beim Modelldepot die gebuchten) – fair vergleichbar. "
                      if mit_div else "Der Vergleich enthält keine Dividenden, das Modelldepot die gebuchten – "
                      "das Depot ist dadurch im Vorteil. ")
                   + "Größter Rückgang des Modelldepots nur aus den gespeicherten Ständen (Umschichtungen, "
                   "Korrekturen, heute) – Tiefs dazwischen sind nicht erfasst; beim Vergleich täglich.")
    st.plotly_chart(_wertchart(depot, wert_heute, heute, linie, WV.VERGLEICHE[wahl][0]), width="stretch",
                    key="wiki_chart", config={"displayModeBar": False})
    _dividenden(h, depot)

    # 3 - Positionen
    schritte.titel(st, "wiki", 3)
    sig = None
    if a and st.toggle("📶 Signal-Spalte (Chartbild, nur Info)", value=True, key="wiki_signal",
                       help=SIGNAL_HILFE):
        with st.spinner("Hole Tageskurse für die Signal-Spalte …"):
            sig = signale(h, [_symbol(p) for p in a])
    reiter = st.tabs([f"📈 Aktien ({len(a)})", f"🌍 ETFs ({len(e)})"])
    for tab, liste, titel, key in ((reiter[0], a, "Aktien", "a"), (reiter[1], e, "ETFs", "e")):
        with tab:
            if not liste:
                st.info("Keine Positionen.")
                continue
            df = _positionen_tabelle(liste, preise, wert_heute, sig if key == "a" else None)
            st.caption(f"{titel}: {FMT.eur(df['Wert €'].sum(), 0)} "
                       f"({FMT.pct(df['Wert €'].sum() / wert_heute * 100 if wert_heute else 0, 1)} des Depots) · "
                       "Score 0–100 · Balken: Wert je Position, grün = seit Kauf im Plus"
                       + (" · Signal/Chartbild: nur Info, ohne Einfluss auf Kauf/Verkauf" if key == "a" and sig else ""))
            _tabelle(df, f"wiki_tab_{key}")
            art = st.segmented_control("Darstellung", ["🎵 Charts", "🗺️ Kacheln", "📊 Balken"], default="🎵 Charts",
                                       key=f"wiki_pos_ansicht_{key}") or "🎵 Charts"
            if art == "🎵 Charts":
                vorher = depot.get("vorher") or {}
                zeilen_hp, raus_hp = WI.hitparade(depot, vorher, "aktie" if key == "a" else "etf",
                                                  vorher.get("charts") or {})
                st.caption("Platzierung nach Score, Bewegung gegenüber dem Stand vor der letzten Übernahme.")
                st.markdown(_hitparade_html(zeilen_hp, raus_hp, f"{titel}-Charts"), unsafe_allow_html=True)
            elif art == "🗺️ Kacheln":
                st.caption("Fläche = Wert der Position, gruppiert nach Branche bzw. Region/Thema; Farbe = "
                           "Entwicklung seit Kauf (grün plus, rot minus).")
                st.plotly_chart(_kacheln(df), width="stretch", key=f"wiki_kacheln_{key}",
                                config={"displayModeBar": False})
            else:
                st.plotly_chart(_balken(df, f"{titel} nach Wert"), width="stretch", key=f"wiki_balken_{key}",
                                config={"displayModeBar": False})
            st.download_button(f"⬇️ {titel} als CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                               file_name=f"KI_Invest_System_{key}_{depot.get('stand')}.csv", mime="text/csv",
                               key=f"wiki_csv_{key}")

    _warum_karte(depot)
    _korrektur(h, depot, preise)

    # 4 - Verlauf der Umschichtungen
    schritte.titel(st, "wiki", 4)
    if laeufe:
        namen = [f"{_datum_de(l['datum'])} {str(l.get('zeit') or '')[11:16]} · "
                 f"{'Korrektur' if l.get('korrektur') else 'Umschichtung'} · {len(l['auftraege'])} Änderung"
                 f"{'en' if len(l['auftraege']) != 1 else ''}"
                 .replace("  ", " ") for l in reversed(laeufe)]
        wahl = st.selectbox("Umschichtung", namen, key="wiki_lauf")
        lauf = list(reversed(laeufe))[namen.index(wahl)]
        if lauf["auftraege"]:
            zeilen, _ = WI.betraege(lauf["auftraege"])
            df = pd.DataFrame([{"Aktion": z["aktion"], "Stück": z["stueck"], "Name": z["name"],
                                "WKN/ISIN": z["wkn"] or z["isin"],
                                "Art": {"aktie": "Aktie", "etf": "ETF"}.get(z["art"], "Kasse"),
                                "Kurs €": z["kurs"], "Betrag €": z["betrag"], "vorher": z.get("vorher"),
                                "nachher": z.get("nachher"),
                                "geplant": z.get("geplant", z["stueck"]) if not lauf.get("korrektur") else None}
                               for z in zeilen])
            st.dataframe(df, hide_index=True, width="stretch", key="wiki_auftraege",
                         column_config={"Kurs €": st.column_config.NumberColumn(format="%.2f"),
                                        "Betrag €": st.column_config.NumberColumn(format="%+.2f")},
                         height=min(38 + 35 * len(df), 420))
        else:
            st.caption("Keine Anpassungen.")
    # Einheitliche Statuszeile (speicherleiste); den einen Schritt zurueck fuehrt das Modelldepot selbst ("vorher")
    def _zuruecknehmen():
        try:
            ok, _ = h["schreiben"](PFAD_DEPOT, lambda g: WI.rueckgaengig(g), {}, "wiki-idee: rückgängig [skip ci]")
        except Exception:
            ok = False
        if ok:
            SL.gespeichert(st.session_state, SL_BEREICH, merken=False)
            st.session_state["_wiki_meldung"] = "↶ Letzte Übernahme bzw. Korrektur zurückgenommen."
        else:
            SL.fehlgeschlagen(st.session_state, SL_BEREICH)
    if h.get("schreiben_ok", True):
        SL.leiste(st, SL_BEREICH, rueck=_zuruecknehmen, anzahl=1 if "vorher" in depot else 0,
                  hinweis="Rückgängig setzt das Modelldepot auf den Stand vor der letzten Übernahme oder Korrektur")
    else:
        SL.leiste(st, SL_BEREICH, modus="sitzung")
    aus = depot.get("ausgeschlossen") or []
    if aus:
        with st.expander(f"🚫 Wegen Warnsignalen ausgeschlossen ({len(aus)})"):
            st.dataframe(pd.DataFrame(aus).rename(columns={"name": "Aktie", "grund": "Grund"}), hide_index=True,
                         width="stretch", key="wiki_aus")

    # 5 - Rangliste & Methode
    schritte.titel(st, "wiki", 5)
    if rang.get("aktien"):
        with st.expander(f"🏁 Rangliste vom {_datum_de(rang.get('stand'))} (Top {len(rang['aktien'])} Aktien, "
                         f"Top {len(rang.get('etf') or [])} ETFs) – wer rückt nach?"):
            im_depot = set(depot["positionen"])
            for titel, liste in (("Aktien", rang["aktien"]), ("ETFs", rang.get("etf") or [])):
                st.markdown(f"**{titel}**")
                st.dataframe(pd.DataFrame([{"Rang": w["rang"], "Im Depot": "✓" if w["id"] in im_depot else "",
                                            "Name": w["name"], "Gruppe": w["gruppe"], "Gesamt": w["mix"],
                                            **{TEIL_TITEL[k]: v for k, v in (w.get("teile") or {}).items()
                                               if titel == "Aktien"},
                                            "Kurs €": w["kurs"]} for w in liste]),
                             hide_index=True, width="stretch", key=f"wiki_rang_{titel}",
                             column_config={"Gesamt": st.column_config.NumberColumn(format="%.0f"),
                                            "Kurs €": st.column_config.NumberColumn(format="%.2f")})
    _methodik()


WARUM_CSS = """<style>
.wk-karte { border:1px solid rgba(148,163,184,.22); border-radius:16px; padding:14px 16px; margin:6px 0 4px;
            background:rgba(148,163,184,.06); }
.wk-karte h4 { margin:12px 0 4px; font-size:.92rem; opacity:.9; }
.wk-karte h4:first-child { margin-top:0; }
.wk-karte p { margin:2px 0; font-size:.9rem; line-height:1.4; }
.wk-chip { display:inline-block; padding:2px 9px; margin:2px 4px 2px 0; border-radius:999px; font-size:.8rem; }
.wk-plus { background:rgba(34,197,94,.18); color:#86EFAC; } .wk-minus { background:rgba(239,68,68,.16); color:#FCA5A5; }
</style>"""


DIV_STATE = "_wiki_div"


def _dividenden(h, depot):
    """Dividenden seit der letzten Buchung pruefen und auf Klick in die Kasse buchen."""
    heute = _jetzt().date()
    von, bis = WD.zeitraum(depot, heute)
    bisher = WD.summe_gebucht(depot)
    titel = "💶 Dividenden" + (f" – bisher {FMT.eur(bisher, 2)} gebucht" if bisher else "")
    with st.expander(titel, expanded=bool(st.session_state.get(DIV_STATE))):
        if bis <= von:
            st.caption(f"Alles gebucht bis {von:%d.%m.%Y}. Neue Dividenden ab morgen prüfbar.")
            return
        st.caption(f"Ex-Tage vom {von + datetime.timedelta(days=1):%d.%m.%Y} bis {bis:%d.%m.%Y}. Gezählt wird die "
                   "Stückzahl am Vortag des Ex-Tags (aus den gespeicherten Umschichtungen); Betrag je Aktie von Yahoo, "
                   "mit dem Devisenkurs am Ex-Tag in Euro. Gebucht wird erst auf Klick.")
        abzuege = list(WD.ABZUEGE)
        alt = int(depot.get("dividenden_abzug") or 0)
        abzug = st.selectbox("Abzug (z. B. Quellensteuer)", abzuege, format_func=lambda x: f"{x} %",
                             index=abzuege.index(alt) if alt in abzuege else 0, key="wiki_div_abzug",
                             help="Kommt die Dividende im wikifolio gekürzt an (ausländische Quellensteuer), hier "
                                  "den Abzug wählen. 0 % = voller Betrag (brutto).")
        if st.button("🔎 Dividenden prüfen", key="wiki_div_pruefen", width="stretch"):
            get = h.get("dividenden_get")
            if get is None:
                import requests
                get = requests.get
            with st.spinner("Hole Dividenden und Devisenkurse …"):
                st.session_state[DIV_STATE] = {"erg": WD.pruefen(depot, heute, get, abzug),
                                               "basis": WI.signatur(depot), "abzug": abzug}
        d = st.session_state.get(DIV_STATE)
        if not d:
            return
        erg = d["erg"]
        if erg.get("luecke"):
            st.warning(f"Der Verlauf vor dem {erg['luecke']:%d.%m.%Y} ist nicht mehr gespeichert (es bleiben die letzten "
                       "30 Umschichtungen). Dividenden von Werten, die davor verkauft wurden, fehlen – bei Bedarf von "
                       "Hand ergänzen.")
        if d["abzug"] != abzug:                          # Abzug geaendert: Betraege neu rechnen, ohne neu zu laden
            for z in erg["zeilen"]:
                z["abzug_pct"], z["betrag"] = abzug, round(z["brutto"] * (1 - abzug / 100), 2)
            d["abzug"] = abzug
        zeilen = list(erg["zeilen"]) + [{"id": f["id"], "name": f["name"], "art": f["art"], "ex": None, "stueck": None,
                                         "je": None, "waehrung": "", "brutto": None, "betrag": 0.0,
                                         "hinweis": f["grund"]} for f in erg["fehlend"]]
        if not zeilen:
            st.info("Keine Dividenden im Zeitraum.")
        else:
            df = pd.DataFrame([{"Name": z["name"], "Art": "Aktie" if z["art"] == "aktie" else "ETF",
                                "Ex-Tag": _datum_de(z["ex"]) if z.get("ex") else "–", "Stück": z["stueck"],
                                "je Aktie": z["je"], "Währung": z["waehrung"], "Brutto €": z["brutto"],
                                "Betrag €": z["betrag"], "Hinweis": z.get("hinweis") or ""} for z in zeilen])
            st.caption("„Betrag €“ lässt sich ändern – z. B. auf den echten Betrag aus dem wikifolio. Bei Werten ohne "
                       "Daten (Hinweis) kannst du eine Dividende von Hand eintragen; 0 = nichts buchen.")
            ed = st.data_editor(df, hide_index=True, width="stretch", key=f"wiki_div_tab_{len(zeilen)}_{abzug}",
                                disabled=[c for c in df.columns if c != "Betrag €"],
                                height=min(38 + 35 * len(df), 420),
                                column_config={"je Aktie": st.column_config.NumberColumn(format="%.4f"),
                                               "Brutto €": st.column_config.NumberColumn(format="%.2f"),
                                               "Betrag €": st.column_config.NumberColumn(min_value=0.0, step=0.01,
                                                                                         format="%.2f")})
            for z, b in zip(zeilen, ed["Betrag €"].tolist()):
                z["betrag"] = float(b or 0)
        summe = round(sum(float(z.get("betrag") or 0) for z in zeilen), 2)
        text = (f"💶 {FMT.eur(summe, 2)} in die Kasse buchen" if summe > 0 else
                "Zeitraum als geprüft markieren (nichts buchen)")
        if st.button(text, key="wiki_div_buchen", type="primary", width="stretch",
                     disabled=not h.get("schreiben_ok", True),
                     help="Die Summe geht in die Kasse; die nächste Liste legt sie wieder an. Rückgängig möglich."):
            konflikt = []
            zeit = _jetzt().strftime("%Y-%m-%dT%H:%M")

            def aendern(g):
                neu = WD.buchen(g or {}, erg, zeilen, d["basis"], WI.signatur, zeit)
                if neu is None:
                    konflikt.append(True)
                    return None
                neu["dividenden_abzug"] = abzug
                return neu
            ok, _ = h["schreiben"](PFAD_DEPOT, aendern, {}, "wiki-idee: dividenden gebucht [skip ci]")
            if konflikt:
                st.error("Das Modelldepot wurde inzwischen geändert – bitte erneut prüfen.")
                st.session_state.pop(DIV_STATE, None)
            elif ok:
                st.session_state.pop(DIV_STATE, None)
                st.session_state["_wiki_meldung"] = (f"💶 {FMT.eur(summe, 2)} Dividenden in die Kasse gebucht."
                                                     if summe > 0 else "Dividenden-Zeitraum als geprüft markiert.")
                st.rerun()
            else:
                st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")
        verlauf = depot.get("dividenden") or []
        if verlauf:
            st.caption("Bisherige Buchungen: " + " · ".join(f"{_datum_de(b.get('zeit'))}: {FMT.eur(b.get('summe'), 2)}"
                                                           for b in reversed(verlauf[-5:])))


def _warum_karte(depot):
    """"Warum dieser Wert?" - vollstaendige Begruendung je Position aus den Daten von Ranglisten & Screener."""
    with st.expander("🔍 Warum dieser Wert? – Begründung je Position"):
        pos = sorted(depot["positionen"].values(), key=lambda p: (p["art"] != "aktie", p.get("rang") or 999))
        if not any(p.get("detail") for p in pos):
            st.info("Die ausführliche Begründung entsteht mit der nächsten Liste („Liste jetzt erstellen“ → "
                    "übernehmen) – dieser Stand wurde noch ohne Bewertungsdetails gespeichert.")
            return
        namen = [f'{"📈" if p["art"] == "aktie" else "🌍"} {p["name"]} · {_score_text(p)}' for p in pos]
        wahl = st.selectbox("Wert", namen, key="wiki_warum_wahl")
        p = pos[namen.index(wahl)]
        b = WI.begruendung(p, _investor_namen())
        h = [WARUM_CSS, '<div class="wk-karte">']
        if b["staerken"] or b["schwaechen"]:
            h.append("<h4>Stärken &amp; Schwächen</h4><p>"
                     + "".join(f'<span class="wk-chip wk-plus">+ {_esc(x)}</span>' for x in b["staerken"])
                     + "".join(f'<span class="wk-chip wk-minus">– {_esc(x)}</span>' for x in b["schwaechen"])
                     + "</p>")
        for titel, zeilen in b["abschnitte"]:
            h.append(f"<h4>{_esc(titel)}</h4>" + "".join(f"<p>{_esc(z)}</p>" for z in zeilen))
        h.append("</div>")
        st.markdown("".join(h), unsafe_allow_html=True)
        st.caption("Quelle: „🏆 Ranglisten & Screener“ (⭐ Qualitäts-Score bzw. 🏅 ETF-Score) und die Investoren-Checks "
                   "zum Zeitpunkt der Liste. Ausführlicher je Aktie unter „⚖️ Bewertung“.")


def _korrektur(h, depot, preise):
    """Bestand an die echte Umsetzung im wikifolio anpassen (Stueck, Kaufkurs, Positionen, Kasse)."""
    with st.expander("✏️ Bestand an meine echte Umsetzung anpassen"):
        st.caption("Stückzahl und Kaufkurs je Position ändern, Zeilen löschen (Zeile markieren → Papierkorb) oder "
                   "unten neue Positionen anfügen (Name, WKN/ISIN, Art, Stück, Kurs). Stück 0 entfernt eine "
                   "Position. Die Kasse ist dein tatsächlicher Kontostand im wikifolio.")
        pos = sorted(depot["positionen"].values(), key=lambda p: (p["art"], p.get("rang") or 999))
        df = pd.DataFrame([{"_id": p["id"], "Name": p["name"], "WKN/ISIN": p.get("wkn") or p.get("isin") or "",
                            "Art": "Aktie" if p["art"] == "aktie" else "ETF", "Stück": int(p["stueck"]),
                            "Kaufkurs €": float(WI.einstand(p))} for p in pos])
        with st.form("wiki_korrektur_form", border=False):
            ed = st.data_editor(df, hide_index=True, width="stretch", num_rows="dynamic", key="wiki_korrektur_tab",
                                column_order=["Name", "WKN/ISIN", "Art", "Stück", "Kaufkurs €"],
                                height=min(38 + 35 * (len(df) + 2), 560),
                                column_config={"Art": st.column_config.SelectboxColumn(options=["Aktie", "ETF"],
                                                                                        required=True),
                                               "Stück": st.column_config.NumberColumn(min_value=0, step=1,
                                                                                      format="%d"),
                                               "Kaufkurs €": st.column_config.NumberColumn(min_value=0.0, step=0.01,
                                                                                           format="%.2f")})
            kasse = st.number_input("Kasse €", min_value=0.0, value=float(depot.get("kasse") or 0), step=10.0,
                                    key="wiki_korrektur_kasse")
            gespeichert = st.form_submit_button("💾 Korrektur speichern", disabled=not h.get("schreiben_ok", True))
        if gespeichert:
            zeilen = []
            for _, r in ed.iterrows():
                kenn = str(r.get("WKN/ISIN") or "").strip()
                i = r.get("_id")
                zeilen.append({"id": i if isinstance(i, str) and i in depot["positionen"] else None,
                               "name": r.get("Name"), "wkn": kenn if len(kenn) <= 6 else "",
                               "isin": kenn if len(kenn) > 6 else "",
                               "art": "etf" if r.get("Art") == "ETF" else "aktie",
                               "stueck": 0 if pd.isna(r.get("Stück")) else r.get("Stück"),
                               "kurs": None if pd.isna(r.get("Kaufkurs €")) else r.get("Kaufkurs €")})
            jetzt = _jetzt()
            neu, aend = WI.korrigieren(depot, zeilen, kasse, jetzt.date().isoformat(),
                                       jetzt.strftime("%Y-%m-%dT%H:%M"))
            if not aend:
                st.info("Keine Änderungen.")
                return
            basis = WI.signatur(depot)
            konflikt = []

            def aendern(gespeichert):
                n = WI.uebernehmen(gespeichert or {}, neu, basis)
                if n is None:
                    konflikt.append(True)
                return n
            ok, _ = h["schreiben"](PFAD_DEPOT, aendern, {}, "wiki-idee: korrektur [skip ci]")
            if konflikt:
                st.error("Das Modelldepot wurde inzwischen geändert – bitte Seite neu laden.")
            elif ok:
                st.session_state["_wiki_meldung"] = (f"✏️ Korrektur gespeichert ({len(aend)} Änderung"
                                                     + ("en)." if len(aend) != 1 else ")."))
                st.rerun()
            else:
                st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")


def _methodik():
    with st.expander("ℹ️ So funktioniert das KI_Invest_System"):
        st.markdown(
            "- **Start:** 100.000 € – 70 % auf **50 Aktien**, 30 % auf **20 ETFs**, je Klasse gleich gewichtet "
            "(je Aktie ca. 1.400 €, je ETF 1.500 €), ganze Stück; die Restkasse wird auf die Positionen verteilt.\n"
            "- **Aktien** aus „🏆 Ranglisten & Screener“: "
            + ", ".join(f"{g} % {t}" for _, t, g in WI.BAUSTEINE) + ". "
            "*Qualitäts-Score* = die Punkte der Rangliste „⭐ Qualitäts-Score“ (nur Aktien mit ISIN, die bei Lang & "
            "Schwarz – dem Handelspartner von wikifolio – handelbar sind); *Investoren-Checks* = Urteil der Börsenlegenden (Buffett, Graham, Lynch, Greenblatt, "
            "Piotroski, Fisher …); *Unterbewertung* = Abstand fairer Wert zum Kurs; *Qualität × Kurs* = gute Firma, "
            "zuletzt schwacher Kurs. Fehlt ein Baustein (die Investoren-Checks laufen rollierend und decken noch "
            "nicht alle Aktien ab) oder ist der Investoren-Check älter als "
            f"{WI.MAX_ALTER_INVESTOREN} Tage, zählt er mit dem Median aller Aktien – fehlende Daten bringen so weder "
            "Vor- noch Nachteil, eine Aktie mit Qualitäts-Score 99 wird nicht gedeckelt.\n"
            "- **Angezeigt** wird bei Aktien der Qualitäts-Score wie in „Ranglisten & Screener“ und der Gesamt-Score "
            "aus allen Bausteinen; die Rangfolge richtet sich nach dem Gesamt-Score. Jede Position nennt unter „🔍 Warum dieser Wert?“ Platz, Score-Aufschlüsselung, Qualitäts-Punkte, "
            "Börsenlegenden, fairen Wert und den Auswahlgrund (direkt, Puffer, nachgerückt).\n"
            "- **Ausschluss:** Altman-Gefahrenzone, Beneish-Verdacht auf Bilanzmanipulation oder überwiegend "
            "Bilanz-Warnsignale.\n"
            f"- **ETFs** aus „🏆 Ranglisten & Screener“: der „🏅 ETF-Score“ (Rendite, Rendite je Risiko, Rückgang, "
            "Schwankung, Historie, Beständigkeit), ohne Hebel-/Short-Produkte, "
            f"mindestens {WI.MIN_ETF_JAHRE:.0f} Jahre Historie.\n"
            f"- **Streuung:** höchstens {WI.MAX_JE_SEKTOR} Aktien je Branche, höchstens {WI.MAX_JE_ETF_GRUPPE} ETFs "
            "je Region + Thema (sonst würden z. B. zehn fast gleiche S&P-500-ETFs gewählt).\n"
            f"- **Nach Bedarf:** „Liste jetzt erstellen“ bewertet neu und holt aktuelle Kurse (ls-tc.de). Ein Wert "
            f"bleibt, solange er in den Top {WI.PUFFER_AKTIEN} (Aktien) bzw. Top {WI.PUFFER_ETF} (ETFs) steht – kein "
            "Tausch wegen kleiner Score-Schwankungen; freie Plätze bekommen die Besten. "
            f"**Nicht-handeln-Zone:** Eine gehaltene Position wird nur dann auf ihr Zielgewicht gebracht, wenn ihr "
            f"Wert mehr als {WI.NICHT_HANDELN * 100:.0f} % davon abweicht – das erspart Mini-Aufträge, denn im wikifolio "
            "fallen zwar keine Ordergebühren an, der Spread zwischen Geld- und Briefkurs aber bei jedem Auftrag. "
            f"Bliebe dadurch zu wenig oder mehr als {WI.KASSE_REST_MAX * 100:.0f} % Kasse, werden die am stärksten "
            "abweichenden Positionen doch angepasst. Ein gehaltener Wert bleibt auch, wenn sein Stückpreis bis zum doppelten "
            "Budget je Position steigt.\n"
            "- **Sicherungen:** Verdacht auf Aktiensplit (Kurs seit der letzten Liste unter 55 % bzw. über 180 %) sperrt "
            "das Übernehmen, bis du es bestätigst; unplausible Live-Kurse (mehr als 50 % vom Tagesschluss entfernt) "
            "werden verworfen; von Hand angelegte Positionen werden über die ISIN erkannt.\n"
            "- **Übernehmen:** Erst wenn du die Liste im wikifolio umgesetzt hast und „Als umgesetzt übernehmen“ "
            "klickst, ändert sich das Modelldepot – die nächste Liste rechnet davon aus. Weicht deine Umsetzung ab "
            "(Teilausführung, anderer Kurs, Order nicht ausgeführt), trägst du vor dem Übernehmen die echten Stück "
            "und Kurse ein; später geht das jederzeit unter „Bestand an meine echte Umsetzung anpassen“ (auch Kasse, "
            "neue oder gelöschte Positionen). Rückgängig ist möglich.\n"
            "- **Vergleich:** Im Überblick läuft ein Vergleichswert ab dem Start mit, auf das Startkapital "
            "umgerechnet (Standard: MSCI World thesaurierend, mit Dividenden – wie das Modelldepot mit den gebuchten "
            "Dividenden; wählbar auch S&P 500 in €, DAX und ein ausschüttender Welt-ETF, dieser ohne Dividenden). Dazu Entwicklung seit Start, Vorsprung in "
            "Prozentpunkten und größter Rückgang.\n"
            "- **Dividenden:** Unter „💶 Dividenden“ prüft die App alle Dividenden seit der letzten Buchung "
            "(Ex-Tag, Stückzahl am Vortag aus den gespeicherten Umschichtungen, Betrag von Yahoo, Devisenkurs am "
            "Ex-Tag; ETFs über die ISIN). Optional ein pauschaler Abzug (Quellensteuer). Beträge lassen sich vor dem "
            "Buchen ändern; gebucht wird erst auf Klick in die Kasse, die nächste Liste legt sie wieder an.\n"
            "- **Signal-Spalte (nur Info):** Chartbild je Aktie wie in den 📶 Index-Signalen (Linien EMA/SMA "
            "50/100/200 und Indikatoren MACD, RSI, WaveTrend, Squeeze, DMI auf Tag, Woche, Monat; −100 … +100). Sie "
            "fließt nicht in Kauf, Verkauf oder Rangfolge ein: Im Backtest 2002–2026 mit 1.967 Aktien aus den USA "
            "und Europa sagte das Signal die Rendite des Folgemonats nicht voraus, und ein Signal-Anteil von "
            "20–50 % an der Bewertung verschlechterte Rendite und Sharpe-Quote.\n"
            "- **Kein Trading-Roboter:** Es werden keine Orders ausgeführt. Grundlage sind vergangene Daten; keine "
            "Anlageberatung.")
