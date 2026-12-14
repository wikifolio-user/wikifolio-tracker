"""Streamlit-Seite "🔬 Anlage-Check": eine Anlage (wikifolio, ETF, Aktie) aus ihrer echten Kursreihe pruefen,
mit einem Vergleichswert (Vorgabe: das eigene wikifolio) abgleichen und nach der Mehrfach-Methodik mit Ampeln
bewerten. Bei kurzer Historie fuellt eine Modell-Prognose die fehlenden Kriterien (gekennzeichnet).
Rechenkern: anlage_check.py. Nur Admin. Keine Anlageberatung, keine Orders.

h (von app.py): suche(begriff) -> Treffer, historie(instrument_id) -> [(ts_ms, kurs)] (wirft KursFehlt, solange
der Kursdienst laedt), lesen(pfad, standard), aktualisiere(pfad, aendern, default, message), pfad, speichern,
vergleiche: {Name: instrument_id} (das eigene wikifolio zuerst), auflegung(instrument_id) -> {"datum", "kurs"}
oder None (optional: hinterlegtes Erstellungsdatum)."""
import datetime
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import anlage_check as A
import ui_stil as UI

P = "ac_"
OHNE = "— ohne Vergleich —"
FARBE = {A.GRUEN: "#4ADE80", A.GELB: "#FACC15", A.ROT: "#F87171", A.GRAU: "#94A3B8"}
MONATE = ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
MARKE = {A.PROGNOSE: ("Prognose", "#A78BFA"), A.ERSTELLUNG: ("seit Erstellung", "#38BDF8"),
         A.HOCHRECHNUNG: ("Hochrechnung", "#F472B6")}

CSS = """<style>
.ac-gesamt { display:flex; gap:16px; align-items:center; border-radius:16px; padding:14px 18px; margin:6px 0 10px;
    background:rgba(255,255,255,.04); border:2px solid var(--ac-f, #94A3B8); }
.ac-gesamt .s { font-size:2.4rem; line-height:1; }
.ac-gesamt .u { font-size:1.25rem; font-weight:800; }
.ac-gesamt .d { color:#C9CDD2; font-size:.85rem; line-height:1.45; }
.ac-balken { display:flex; height:8px; border-radius:6px; overflow:hidden; margin:8px 0 2px; background:rgba(255,255,255,.06); }
.ac-balken span { display:block; height:100%; }
.ac-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .ac-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.ac-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-left:4px solid
    var(--ac-f, #94A3B8); border-radius:12px; padding:8px 12px; min-width:0; }
.ac-karte .t { color:#A9ACB0; font-size:.76rem; line-height:1.3; } .ac-karte .w { font-size:1.08rem; font-weight:700; }
.ac-karte .d { color:#C9CDD2; font-size:.76rem; overflow-wrap:anywhere; line-height:1.35; }
.ac-dash { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:10px; margin:6px 0 12px; }
@media (max-width: 760px) { .ac-dash { grid-template-columns:1fr; } }
.ac-ber { background:rgba(255,255,255,.035); border:1px solid rgba(255,255,255,.08); border-top:3px solid
    var(--ac-f, #94A3B8); border-radius:14px; padding:10px 12px 6px; min-width:0; }
.ac-ber .k { display:flex; justify-content:space-between; align-items:baseline; gap:8px; margin-bottom:4px; }
.ac-ber .k b { font-size:1rem; } .ac-ber .k span { color:#A9ACB0; font-size:.78rem; white-space:nowrap; }
.ac-ber details { border-top:1px solid rgba(255,255,255,.06); }
.ac-ber summary { list-style:none; cursor:pointer; display:flex; align-items:center; gap:8px; padding:6px 0;
    font-size:.9rem; }
.ac-ber summary::-webkit-details-marker { display:none; }
.ac-ber summary .n { flex:1 1 auto; min-width:0; overflow-wrap:anywhere; }
.ac-ber summary .v { font-weight:700; white-space:nowrap; }
.ac-ber .x { color:#C9CDD2; font-size:.8rem; line-height:1.45; padding:0 0 8px 26px; }
.ac-tag { font-size:.66rem; padding:1px 6px; border-radius:8px; border:1px solid var(--ac-t); color:var(--ac-t);
    white-space:nowrap; }
.ac-legende { color:#A9ACB0; font-size:.78rem; margin:-4px 0 8px; }
</style>"""


def _e(x):
    return html.escape(str(x))


def _de(x, n=1, vz=False):
    if x is None:
        return "–"
    t = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return t.replace(",", "X").replace(".", ",").replace("X", ".")


def _pz(x, n=1, vz=False, e=" %"):
    """Zahl mit Einheit - fehlt der Wert, nur "–" (kein "– %")."""
    return "–" if x is None else _de(x, n, vz) + e


def _wert(x):
    """Kriteriumswert mit Einheit."""
    if x["wert"] is None:
        return "–"
    e = x["einheit"]
    if e == " Tage":
        return f"{int(x['wert'])} Tage"
    return _de(x["wert"], 2 if e == "" or (e == " Pp." and x.get("schluessel") != "index_vorsprung") else 1) + e


def _grenzen(s):
    _, _, _, gruen, gelb, hoeher, e, _ = A.KRITERIUM[s]
    z = "≥" if hoeher else "≤"
    n = 2 if e in ("", " Pp.") else (0 if e == " Tage" else 1)
    return f"🟢 {z} {_de(gruen, n)}{e} · 🟡 {z} {_de(gelb, n)}{e}"


def _tag(quelle):
    if quelle not in MARKE:
        return ""
    t, f = MARKE[quelle]
    return f'<span class="ac-tag" style="--ac-t:{f}">{_e(t)}</span>'


def _karte(titel, wert, detail, ampel=A.GRAU):
    return (f'<div class="ac-karte" style="--ac-f:{FARBE[ampel]}"><div class="t">{_e(titel)}</div>'
            f'<div class="w">{"" if ampel == A.GRAU else A.SYMBOL[ampel] + " "}{_e(wert)}</div>'
            f'<div class="d">{_e(detail)}</div></div>')


def _raster(karten):
    st.markdown('<div class="ac-raster">' + "".join(karten) + "</div>", unsafe_allow_html=True)


def _ist_wikifolio(anlage):
    t = f"{anlage.get('wkn') or ''} {anlage.get('isin') or ''} {anlage.get('name') or ''} " \
        f"{anlage.get('kategorie') or ''}".upper()
    return (anlage.get("wkn") or "").upper().startswith("LS9") or "LS9" in (anlage.get("isin") or "").upper() \
        or "WIKIFOLIO" in t


# ------------------------------------------------------------------------------------------ Daten
def _reihe(h, instrument_id):
    """-> (reihe, fehler). Fehlt der Wert noch im Kursdienst, kommt ein Hinweis statt einer Ausnahme."""
    try:
        return A.reihe_aus_roh(h["historie"](str(instrument_id))), None
    except LookupError:
        return [], "Die Kurse werden gerade im Hintergrund geladen – bitte in ein paar Sekunden erneut prüfen."
    except Exception as e:  # noqa: BLE001 - Kursquelle nicht erreichbar
        return [], f"Kurse nicht ladbar ({type(e).__name__})."


def _liste_lesen(h):
    if not h.get("speichern"):
        return st.session_state.get(P + "liste_lokal") or A.leer()
    return A.bereinigen(h["lesen"](h["pfad"], None))


def _liste_aendern(h, aendern, text):
    if not h.get("speichern"):
        st.session_state[P + "liste_lokal"] = aendern(st.session_state.get(P + "liste_lokal") or A.leer())
        return True
    ok, _ = h["aktualisiere"](h["pfad"], aendern, A.leer(), f"anlage-check: {text} [skip ci]")
    return ok


def _datum(x):
    try:
        return datetime.date.fromisoformat(str(x or "")[:10])
    except ValueError:
        return None


def auswerten(reihe, erstellung=None, startindex=None, basis=None, indizes=None):
    """Alles, was die Seite und "Alle neu bewerten" brauchen: -> (k, erst, prog, v, zeilen, bew, ix)."""
    k = A.kennzahlen(reihe)
    if not k:
        return {}, {}, {}, {}, [], A.bewerten({}), {}
    erst = A.seit_erstellung(reihe, erstellung, startindex) if erstellung and startindex else {}
    prog = A.prognose(k, reihe, erst)
    v = A.vergleich(reihe, basis) if basis else {}
    zeilen = A.beimischung(reihe, basis) if basis else []
    ix = A.index_vergleich(reihe, indizes, erst) if indizes else {}
    return k, erst, prog, v, zeilen, A.bewerten(k, v, zeilen, prog, erst, ix), ix


def _indizes_laden(h, ohne=None):
    """Kursreihen der grossen Indizes -> ({Name: Reihe}, [Namen ohne Kurse]). ohne: instrument_id der Anlage
    selbst (prueft man z. B. den MSCI-World-ETF, wird er nicht mit sich selbst verglichen)."""
    reihen, fehlt = {}, []
    for name, iid in (h.get("indizes") or {}).items():
        if ohne is not None and str(iid) == str(ohne):
            continue
        r, f = _reihe(h, iid)
        if f or not r:
            fehlt.append(name)
        else:
            reihen[name] = r
    return reihen, fehlt


# ------------------------------------------------------------------------------------------ Auswahl
def _auswahl(h):
    s = st.session_state
    c1, c2 = st.columns([3, 1])
    q = c1.text_input("Anlage suchen (Name, WKN oder ISIN)", key=P + "q", placeholder="z. B. DE000LS9V6P4")
    if c2.button("🔎 Suchen", key=P + "suchen", width="stretch") and q.strip():
        s[P + "treffer"] = (h["suche"](q.strip()) or [])[:12]
        if not s[P + "treffer"]:
            st.warning("Nichts gefunden – WKN oder ISIN prüfen.")
    treffer = s.get(P + "treffer") or []
    if treffer:
        namen = [f"{t['name']} · {t.get('wkn') or t.get('isin') or ''} · {t.get('kategorie') or ''}" for t in treffer]
        i = st.selectbox("Treffer", range(len(treffer)), format_func=lambda i: namen[i], key=P + "treffer_i")
        if st.button("Diese Anlage prüfen", key=P + "waehlen", type="primary"):
            s[P + "anlage"] = dict(treffer[i])
            s.pop(P + "einstieg", None)
            s.pop(P + "geladen", None)
    if not s.get(P + "anlage"):                    # zuletzt geoeffnete Anlage wieder anzeigen
        try:
            s[P + "anlage"] = _liste_lesen(h).get("zuletzt")
        except Exception:  # noqa: BLE001 - Speicher nicht erreichbar: dann eben ohne
            s[P + "anlage"] = None
    return s.get(P + "anlage")


def _eingaben_laden(h, anlage):
    """Beim Oeffnen einer Anlage die gemerkten Eingaben als Vorgabe setzen (einmal je Anlage und Sitzung)."""
    s, iid = st.session_state, str(anlage["instrument_id"])
    if s.get(P + "geladen") == iid:
        return
    try:
        gemerkt = _liste_lesen(h)["eingaben"].get(iid)
    except Exception:  # noqa: BLE001
        gemerkt = None
    if gemerkt:
        s[P + "einstieg"] = dict(s.get(P + "einstieg") or {}, **{k: v for k, v in gemerkt.items() if v})
    s[P + "geladen"] = iid
    s.pop(P + f"basis_{iid}", None)


def _eingaben_merken(h, anlage, plan):
    """Eingaben automatisch speichern, sobald sie sich aendern (der erste Lauf je Anlage ist die Ausgangslage)."""
    s, iid = st.session_state, str(anlage["instrument_id"])

    def iso(x):
        return x.isoformat() if isinstance(x, datetime.date) else ""
    werte = A.eingabe_bereinigen({
        "kaufdatum": iso(s.get(P + f"kd_{iid}")), "kaufkurs": s.get(P + f"kk_{iid}"),
        "stueck": s.get(P + f"st_{iid}"), "erstellung": iso(s.get(P + f"ed_{iid}")),
        "startindex": s.get(P + f"es_{iid}"), "entnahme": plan or {"aktiv": False}})
    if P + f"basis_{iid}" not in s:
        s[P + f"basis_{iid}"] = werte
        return
    if werte == s[P + f"basis_{iid}"]:
        return
    if _liste_aendern(h, lambda d: A.eingaben_setzen(d, anlage, werte), f"{anlage['name']}: Eingaben"):
        s[P + f"basis_{iid}"] = werte
        st.toast("Eingaben gespeichert", icon="💾")


def _vergleich_waehlen(h):
    namen = list(h.get("vergleiche") or {}) + [OHNE]
    return st.selectbox("Vergleichen mit", namen, key=P + "basis",
                        help="Vorgabe: dein eigenes wikifolio. Daran wird die Passung (Korrelation, Beimischung) "
                             "bewertet.")


def _erstellung(h, anlage, reihe):
    """Erstellungsdatum + Startwert (wikifolios: Indexstand 100) -> (datum, startwert) oder (None, None).
    Vorbelegt aus der gespeicherten Liste, sonst aus den hinterlegten Auflegungsdaten der App."""
    iid = str(anlage["instrument_id"])
    vorgabe = st.session_state.get(P + "einstieg") or {}
    d0, s0 = _datum(vorgabe.get("erstellung")), vorgabe.get("startindex")
    if not d0 and h.get("auflegung"):
        try:
            a = h["auflegung"](iid) or {}
        except Exception:  # noqa: BLE001 - Vorbelegung ist nur Komfort
            a = {}
        d0, s0 = _datum(a.get("datum")), a.get("kurs") or s0
    gemerkt = d0
    wiki = _ist_wikifolio(anlage)
    if not s0:
        s0 = 100.0 if wiki else 0.0
    vor_reihe = bool(reihe) and (d0 is None or d0 < reihe[0][0])
    titel = "📅 Stand seit Erstellung" + (" – Kursreihe beginnt erst später" if reihe and wiki and vor_reihe else "")
    with st.expander(titel, expanded=bool(d0) or wiki):
        c1, c2 = st.columns(2)
        d = c1.date_input("Erstellt am", value=d0, format="DD.MM.YYYY", min_value=datetime.date(1990, 1, 1),
                          max_value=datetime.date.today(), key=P + f"ed_{iid}",
                          help="wikifolios: Datum der Erstellung (steht auf der wikifolio-Seite). Die Börsenkurse "
                               "beginnen oft erst mit der Erstemission.")
        s = c2.number_input("Startwert bei Erstellung", min_value=0.0, value=float(s0), step=1.0, format="%.2f",
                            key=P + f"es_{iid}",
                            help="wikifolios starten immer bei Indexstand 100. Andere Anlagen: Kurs am Startdatum.")
        if reihe:
            st.caption(f"Börsenkurse ab {reihe[0][0]:%d.%m.%Y}. Aus Datum und Startwert folgen Rendite p. a., "
                       "Rendite 1 Jahr (geschätzt, wenn die Börsenkurse später beginnen) und Sharpe/Sortino seit "
                       "Erstellung – Verluste vor dem Börsenstart lassen sich daraus nicht ablesen.")
        if d and s > 0 and d != gemerkt and h.get("auflegung_speichern"):
            if st.button("📌 Erstellungsdatum für die App merken", key=P + f"merken_{iid}",
                         help="Wird dann hier und in den Prognosen der App automatisch vorbelegt."):
                try:
                    ok = h["auflegung_speichern"](iid, d, s)
                except Exception:  # noqa: BLE001 - Speicher nicht erreichbar
                    ok = False
                (st.success if ok else st.error)("Gemerkt." if ok else "Merken fehlgeschlagen.")
    if wiki and reihe and not d and reihe[0][0] - datetime.timedelta(days=60) > \
            (reihe[-1][0] - datetime.timedelta(days=365)):
        st.warning("📅 **Erstellungsdatum fehlt.** Die Börsenkurse reichen nur bis "
                   f"{reihe[0][0]:%d.%m.%Y} zurück – Rendite p. a. und 1 Jahr kommen deshalb nur aus der gedämpften "
                   "Prognose und liegen meist weit unter der echten Entwicklung. Datum oben unter "
                   "**Stand seit Erstellung** eintragen (steht auf der wikifolio-Seite).")
    return (d, s) if d and s > 0 else (None, None)


ANNAHMEN = ("Prognose, langfristig → 8 %", "Eigene Annahme (konstant)")


def _entnahme_eingaben(anlage, kurs, stck):
    """Eingaben fuer den Entnahmeplan (im Einstieg-Bereich) -> dict oder None (aus)."""
    iid = anlage["instrument_id"]
    v = (st.session_state.get(P + "einstieg") or {}).get("entnahme") or {}
    st.markdown("**📤 Entnahmeplan & Zukunftssimulation**")
    if not st.toggle("Entnahmeplan simulieren", value=bool(v.get("aktiv")), key=P + f"en_an_{iid}"):
        return None
    wert = round(stck * kurs, 2) if stck and kurs else 0.0
    c1, c2 = st.columns(2)
    kapital = c1.number_input("Anfangskapital (€)", min_value=0.0, step=1000.0, format="%.2f",
                              value=float(v.get("kapital") or wert or 100000.0), key=P + f"en_k_{iid}",
                              help="Vorgabe: Stück × aktueller Kurs, sonst 100.000 €.")
    entnahme = c2.number_input("Entnahme pro Monat (€)", min_value=0.0, step=50.0, format="%.2f",
                               value=float(v.get("entnahme") or 500.0), key=P + f"en_e_{iid}")
    c3, c4, c5 = st.columns(3)
    jahre = c3.number_input("Laufzeit (Jahre)", min_value=1, max_value=60, step=1,
                            value=int(v.get("jahre") or 25), key=P + f"en_j_{iid}")
    start = c4.number_input("Entnahme ab Jahr", min_value=0.0, max_value=40.0, step=1.0, format="%.0f",
                            value=float(v.get("start_jahre") or 0.0), key=P + f"en_s_{iid}",
                            help="0 = sofort; z. B. 5 = erst 5 Jahre wachsen lassen.")
    dyn = c5.number_input("Erhöhung p. a. (%)", min_value=0.0, max_value=10.0, step=0.5, format="%.1f",
                          value=float(v.get("dynamik_pa") or 2.0), key=P + f"en_d_{iid}",
                          help="Entnahme steigt jedes Jahr um diesen Satz (Inflationsausgleich).")
    annahme = st.radio("Rendite-Annahme", ANNAHMEN, horizontal=True, key=P + f"en_a_{iid}",
                       index=ANNAHMEN.index(v["annahme"]) if v.get("annahme") in ANNAHMEN else 0)
    rendite = None
    if annahme == ANNAHMEN[1]:
        rendite = st.number_input("Rendite p. a. (%)", min_value=-50.0, max_value=200.0, step=0.5, format="%.1f",
                                  value=float(v.get("rendite_pa") or 8.0), help="Frei wählbar von -50 % bis +200 %.", key=P + f"en_r_{iid}")
    return {"aktiv": True, "kapital": kapital, "entnahme": entnahme, "jahre": int(jahre), "start_jahre": start,
            "dynamik_pa": dyn, "annahme": annahme, "rendite_pa": rendite}


def _einstieg(anlage, kurs=None):
    """Optionaler eigener Einstieg + Entnahmeplan -> (kaufdatum, kaufkurs, stueck, plan) - Kauf (None, None, None)
    wenn nicht angegeben, plan None wenn aus."""
    vorgabe = st.session_state.get(P + "einstieg") or {}
    offen = bool(vorgabe.get("kaufkurs")) or bool((vorgabe.get("entnahme") or {}).get("aktiv"))
    with st.expander("💶 Mein Einstieg & Entnahmeplan (optional)", expanded=offen):
        c1, c2, c3 = st.columns(3)
        kd = c1.date_input("Kaufdatum", value=_datum(vorgabe.get("kaufdatum")), format="DD.MM.YYYY",
                           key=P + f"kd_{anlage['instrument_id']}")
        kk = c2.number_input("Kaufkurs (€)", min_value=0.0, value=float(vorgabe.get("kaufkurs") or 0.0),
                             step=0.01, format="%.2f", key=P + f"kk_{anlage['instrument_id']}")
        stck = c3.number_input("Stück", min_value=0.0, value=float(vorgabe.get("stueck") or 0.0), step=1.0,
                               format="%.4f", key=P + f"st_{anlage['instrument_id']}")
        plan = _entnahme_eingaben(anlage, kurs, stck)
    return ((kd, kk, stck) if kd and kk > 0 else (None, None, None)) + (plan,)


# ------------------------------------------------------------------------------------------ Ergebnis
def _gesamt(bew, anlage, k, erst, prog, ix=None):
    g = bew["gesamt"]
    pkt = "–" if g["punkte"] is None else f"{g['punkte']:.0f} / 100 Punkte"
    hinw = "<br>".join(_e(x) for x in g["hinweise"])
    zusatz = " (vorläufig)" if g["vorlaeufig"] else (" (prognosegestützt)" if g.get("prognose") else "")
    n = len(bew["kriterien"]) or 1
    gemessen, progn = g.get("ist_abdeckung", g["abdeckung"]), round(100 * (g.get("prognose") or 0) / n)
    balken = (f'<div class="ac-balken"><span style="width:{gemessen}%;background:#4ADE80"></span>'
              f'<span style="width:{progn}%;background:#A78BFA"></span></div>'
              f'<div class="d">Grundlage: {gemessen} % gemessen · {progn} % Prognose · '
              f'{max(0, 100 - gemessen - progn)} % offen</div>')
    daten = f"Börsenkurse {k['start']:%d.%m.%Y} – {k['ende']:%d.%m.%Y} ({_de(k['jahre'], 1)} J.)"
    if erst:
        daten += f" · erstellt {erst['datum']:%d.%m.%Y} ({_de(erst['jahre'], 1)} J.)"
    st.markdown(
        f'<div class="ac-gesamt" style="--ac-f:{FARBE[g["ampel"]]}"><div class="s">{A.SYMBOL[g["ampel"]]}</div>'
        f'<div style="flex:1;min-width:0"><div class="u">{_e(g["urteil"])}{zusatz} · {_e(pkt)}</div>'
        f'<div class="d">{_e(anlage["name"])} · {_e(daten)}</div>{balken}'
        f'{"<div class=d>" + hinw + "</div>" if hinw else ""}</div></div>', unsafe_allow_html=True)
    karten = []
    if erst:
        karten.append(_karte("Seit Erstellung", _pz(erst["perf"], 1, True),
                             (f"{_pz(erst['pa'], 1, True)} p. a. · " if erst["pa"] is not None else "")
                             + f"ab {erst['datum']:%d.%m.%Y} ({erst['tage']} Tage)"))
    karten.append(_karte("Seit Börsenstart", _pz(k["perf_gesamt"], 1, True),
                         f"ab {k['start']:%d.%m.%Y} ({k['tage']} Tage)"))
    mh = (prog or {}).get("monats")
    if mh:
        karten.append(_karte("Prognose 1 J. (monatsbasiert)", _pz(mh["rendite_1j"], 1, True),
                             f"Ø Monat {_pz(mh['monat_mittel'], 2, True)} × 12 (letzte {mh['monate']} Monate) · "
                             f"Spanne {_pz(mh['p10'], 0, True)} bis {_pz(mh['p90'], 0, True)}"))
    if prog:
        karten.append(_karte("Prognose p. a. (vorsichtig)", _pz(prog["rendite_pa"], 1, True),
                             f"Spanne 1 J.: {_pz(prog['horizonte'][0]['p10'], 0, True)} bis "
                             f"{_pz(prog['horizonte'][0]['p90'], 0, True)}"))
    if ix:
        karten.append(_karte("Vs. große Indizes", f"schlägt {ix['geschlagen']} von {ix['anzahl']}",
                             f"Ø Vorsprung {_pz(ix['vorsprung'], 1, True, ' Pp.')}", A._index_ampel(ix["vorsprung"])))
    karten.append(_karte("Schwankung p. a.", _pz(k["vola"]), "gemessen"))
    karten.append(_karte("Max. Verlust", _pz(k["maxdd"]), "bisher" + (
        f" · Prognose 1 J.: {_pz(prog['maxdd_median'], 0)}" if prog else "")))
    _raster(karten)


def _dashboard(bew, k=None):
    """Je Bereich eine Karte mit seinen Kriterien als kompakte Zeilen; Antippen zeigt Grenzen und Erklärung."""
    st.markdown(f'<div class="ac-legende">Antippen für Grenzen und Erklärung · {_tag(A.PROGNOSE)} = aus der '
                f'Modell-Prognose · {_tag(A.HOCHRECHNUNG)} = echte Monate + Prognose bis 1 Jahr · '
                f'{_tag(A.ERSTELLUNG)} = aus dem Stand seit Erstellung · ⚪ = nicht bewertbar'
                '</div>', unsafe_allow_html=True)
    teile = []
    for b in bew["bereiche"]:
        zeilen = []
        for x in (x for x in bew["kriterien"] if x["bereich"] == b["bereich"]):
            herkunft = {A.PROGNOSE: "Wert aus der Modell-Prognose (Historie zu kurz für eine Messung).",
                        A.HOCHRECHNUNG: "Auf 1 Jahr hochgerechnet: echte Entwicklung seit Börsenstart plus die "
                                        "restlichen Monate mit der gedämpften Prognose-Rendite. Mit eingetragenem "
                                        "Erstellungsdatum gilt stattdessen die echte Rendite seit Erstellung.",
                        A.ERSTELLUNG: "Wert aus dem Stand seit Erstellung (ab Startwert; 1 Jahr geschätzt, "
                                      "wenn die Börsenkurse später beginnen; Sharpe/Sortino mit der Schwankung "
                                      "der vorhandenen Börsenkurse)."}.get(x["quelle"], "Gemessen.")
            if x["schluessel"] == "maxdd" and x["quelle"] == A.IST and k and (k.get("tage") or 0) < A.MIN_TAGE_PA:
                herkunft = (f"Gemessen seit Börsenstart ({k['tage']} Tage) – kurze Zeit, daher eher zu niedrig. "
                            "Die Modell-Schätzung für 1 Jahr steht im Reiter 🔮 Prognose.")
            zeilen.append(
                f'<details><summary><span>{A.SYMBOL[x["ampel"]]}</span><span class="n">{_e(x["titel"])}</span>'
                f'{_tag(x["quelle"])}<span class="v">{_e(_wert(x))}</span></summary>'
                f'<div class="x">{_e(_grenzen(x["schluessel"]))}<br>{_e(x["erklaerung"])}<br>'
                f'<i>{_e(herkunft)}</i></div></details>')
        pkt = "–" if b["punkte"] is None else f"{b['punkte']:.0f} Pkt."
        teile.append(f'<div class="ac-ber" style="--ac-f:{FARBE[b["ampel"]]}"><div class="k"><b>'
                     f'{A.SYMBOL[b["ampel"]]} {_e(b["titel"])}</b><span>{_e(pkt)} · Gewicht {b["gewicht"]} %'
                     f'</span></div>{"".join(zeilen)}</div>')
    st.markdown('<div class="ac-dash">' + "".join(teile) + "</div>", unsafe_allow_html=True)


def _staerken(bew):
    gut, schlecht = A.staerken_schwaechen(bew)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Stärken**")
        st.markdown("\n".join(f"- 🟢 {x['titel']}: {_wert(x)}" + (f" *({x['quelle']})*" if x["quelle"] in A.PROGNOSE_QUELLEN
                                                                   else "") for x in gut)
                    or "_keine grünen Kriterien_")
    with c2:
        st.markdown("**Schwächen**")
        st.markdown("\n".join(f"- 🔴 {x['titel']}: {_wert(x)}" + (f" *({x['quelle']})*" if x["quelle"] in A.PROGNOSE_QUELLEN
                                                                   else "") for x in schlecht)
                    or "_keine roten Kriterien_")


def _prognose_block(prog, name):
    if not prog:
        st.info("Für eine Prognose sind mindestens rund 3 Monate Kurse nötig.")
        return
    st.markdown(
        f"**Erwartete Rendite {_pz(prog['rendite_pa'], 1, True)} p. a.** – gemischt aus der eigenen Entwicklung "
        f"{prog['basis']} ({_pz(prog['eigen_pa'], 1, True)} p. a., {_de(prog['jahre_info'], 1)} J.) mit "
        f"**{prog['gewicht']:.0f} %** Gewicht und dem langfristigen Anker {_de(prog['anker_pa'], 0)} % mit "
        f"{100 - prog['gewicht']:.0f} %. Schwankung {_pz(prog['sigma'])} ({prog['sigma_quelle']}).")
    stand = prog["stand"]
    xs = [stand + datetime.timedelta(days=round(m * 30.44)) for m, *_ in prog["pfad"]]
    fig = go.Figure([
        go.Scatter(x=xs, y=[p90 for *_, p90 in prog["pfad"]], mode="lines", line=dict(width=0), showlegend=False,
                   hoverinfo="skip"),
        go.Scatter(x=xs, y=[p10 for _m, _med, p10, _p90 in prog["pfad"]], mode="lines", line=dict(width=0),
                   fill="tonexty", fillcolor="rgba(167,139,250,.22)", name="80 %-Spanne"),
        go.Scatter(x=xs, y=[med for _m, med, *_ in prog["pfad"]], mode="lines", name="Mittlerer Pfad",
                   line=dict(color="#A78BFA", width=3))])
    fig.update_layout(title=f"{name}: Kursprognose 3 Jahre (Modell)", height=340,
                      margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")
    _raster([_karte(f"In {h['jahre']} Jahr{'en' if h['jahre'] > 1 else ''}", _pz(h["median"], 0, True),
                    f"80 %: {_pz(h['p10'], 0, True)} bis {_pz(h['p90'], 0, True)} · "
                    f"Verlust-Wkt. {_pz(h['verlust_wkt'], 0)}") for h in prog["horizonte"]]
           + [_karte("Max. Verlust in 1 Jahr", _pz(prog["maxdd_median"], 0),
                     f"typisch · jedes 10. Jahr {_pz(prog['maxdd_p10'], 0)} oder schlechter")])
    st.caption(f"Simulation mit {A.PROGNOSE_PFADE} Jahrespfaden (fester Startwert, also immer dasselbe Ergebnis). "
               "Ein Modell aus wenigen Daten, keine Vorhersage – je länger die echte Historie, desto mehr zählt sie "
               f"(Gewicht = Jahre ÷ (Jahre + {A.GLAUBW_JAHRE:.0f})).")


def _kennzahlen_karten(k, erst):
    karten = []
    if erst:
        karten.append(("Seit Erstellung", _pz(erst["perf"], 1, True)
                       + (f" ({_pz(erst['pa'], 1, True)} p. a.)" if erst["pa"] is not None else "")))
    karten += [("Seit Börsenstart", _pz(k["perf_gesamt"], 1, True)),
               ("Rendite p. a.", _pz(k["rendite_pa"], 1, True) if k["rendite_pa"] is not None else "– (< 1 J.)"),
               ("1 Monat", _pz(k["perf_1m"], 1, True)), ("3 Monate", _pz(k["perf_3m"], 1, True)),
               ("6 Monate", _pz(k["perf_6m"], 1, True)), ("1 Jahr", _pz(k["perf_1j"], 1, True)),
               ("Schwankung p. a.", _pz(k["vola"])), ("Max. Verlust", _pz(k["maxdd"])),
               ("Abstand zum Hoch", _pz(k["dd_akt"])), ("Tage seit Hoch", str(k["tage_unter_hoch"])),
               ("Bester Monat", _pz(k["bester_monat"], 1, True)),
               ("Schlechtester Monat", _pz(k["schlechtester_monat"], 1, True))]
    _raster(f'<div class="ac-karte"><div class="t">{_e(t)}</div><div class="w">{_e(w)}</div></div>'
            for t, w in karten)


def _charts(reihe, k, v, name, basis_name):
    if v:
        df = pd.DataFrame(v["normiert"], columns=["Datum", name, basis_name]).set_index("Datum")
        fig = go.Figure([go.Scatter(x=df.index, y=df[c], name=c, mode="lines") for c in df.columns])
        fig.update_layout(title="Wertentwicklung im gemeinsamen Zeitraum (Start = 100)", height=380,
                          margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15))
        st.plotly_chart(UI.chart_stil(fig), width="stretch")
    else:
        fig = go.Figure([go.Scatter(x=[d for d, _ in reihe], y=[x for _, x in reihe], name=name, mode="lines")])
        fig.update_layout(title="Kursverlauf", height=340, margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(UI.chart_stil(fig, flaeche=name), width="stretch")
    hoch, dd = 0.0, []
    for d, x in reihe:
        hoch = max(hoch, x)
        dd.append((d, (x / hoch - 1) * 100))
    fig = go.Figure([go.Scatter(x=[d for d, _ in dd], y=[x for _, x in dd], name="Rückgang vom Hoch", mode="lines",
                                fill="tozeroy", line=dict(color="#F87171"))])
    fig.update_layout(title="Rückgang vom Hoch (%)", height=260, margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")
    if v and v["rollierend"]:
        fig = go.Figure([go.Scatter(x=[d for d, _ in v["rollierend"]], y=[x for _, x in v["rollierend"]],
                                    name="Korrelation", mode="lines")])
        fig.update_layout(title=f"Korrelation zu {basis_name} (Tageswerte, rollierend 3 Monate)", height=260,
                          margin=dict(l=10, r=10, t=50, b=10), yaxis=dict(range=[-1, 1]))
        st.plotly_chart(UI.chart_stil(fig), width="stretch")
    if k["monate"]:
        tab = {}
        for (j, m), r in k["monate"]:
            tab.setdefault(j, {})[MONATE[m - 1]] = r
        df = pd.DataFrame.from_dict(tab, orient="index").reindex(columns=list(MONATE)).sort_index(ascending=False)
        st.markdown("**Monatsrenditen (%)**")
        st.dataframe(df.style.format(lambda x: "" if pd.isna(x) else _de(x, 1, True))
                     .map(lambda x: "" if pd.isna(x) else f"color:{'#4ADE80' if x > 0 else '#F87171'}"),
                     width="stretch")


def _vergleich_block(v, zeilen, basis_name):
    if not v:
        st.info("Zu wenig gemeinsame Handelstage mit dem Vergleichswert – Vergleich und Beimischung entfallen.")
        return
    woche = v.get("korrelation_basis") == "Wochen"
    _raster([
        _karte("Korrelation", _de(v["korrelation"], 2),
               (f"aus {v.get('wochen')} Wochenrenditen · täglich {_de(v.get('korrelation_tag'), 2)}" if woche
                else "aus Tagesrenditen")),
        _karte("Beta", _de(v["beta"], 2), f"Wochenbasis · täglich {_de(v.get('beta_tag'), 2)}" if woche
               else "Tagesbasis"),
        _karte(f"Schwächste 10 % Tage von {basis_name[:28]}", _pz(v["schwach_basis"], 2, True), "Ø je Tag"),
        _karte("… die Anlage an denselben Tagen", _pz(v["schwach_anlage"], 2, True), "Ø je Tag")])
    st.caption(f"Gemeinsamer Zeitraum {v['von']:%d.%m.%Y} – {v['bis']:%d.%m.%Y} ({v['tage']} Handelstage). "
               "Korrelation auf Wochenbasis, weil Tageskurse unterschiedlicher Börsenzeiten (z. B. US-Aktien im "
               "wikifolio) sonst künstlich nahe 0 liegen.")
    if zeilen:
        st.markdown(f"**Beimischung: {basis_name} plus Anteil der Anlage** (historisch, täglich auf den Anteil "
                    "zurückgesetzt, ohne Kosten und Steuern)")
        rendite = "rendite_pa" if zeilen[0]["rendite_pa"] is not None else "perf_gesamt"
        st.dataframe(pd.DataFrame([{
            "Anteil Anlage": f"{z['anteil']} %",
            ("Rendite p. a." if rendite == "rendite_pa" else "Rendite gesamt"): _pz(z[rendite], 1, True),
            "Schwankung": _pz(z["vola"]), "Max. Verlust": _pz(z["maxdd"]),
            "Sharpe": _de(z["sharpe"], 2)} for z in zeilen]), hide_index=True, width="stretch")


def _index_streifen(ix):
    """Kurzfassung des Indexvergleichs fuer die Uebersicht: je Index Vorsprung mit Ampel."""
    if not ix:
        return
    basis = ix["zeilen"][0]["basis"]
    st.markdown(f"**🌍 Im Vergleich zu den großen Indizes** · schlägt {ix['geschlagen']} von {ix['anzahl']} "
                f"<span class='ac-legende'>({_e(basis)}; Details im Reiter 🌍 Indizes)</span>",
                unsafe_allow_html=True)
    _raster(_karte(z["name"].split(" (")[0], _pz(z["vorsprung"], 1, True, " Pp."),
                   (f"Anlage {_pz(z['anlage_erst'], 1, True)} · Index {_pz(z['index_erst'], 1, True)}"
                    if "anlage_erst" in z else
                    f"Anlage {_pz(z.get('perf_anlage'), 1, True)} · Index {_pz(z.get('perf_index'), 1, True)}"),
                   z["ampel"]) for z in ix["zeilen"])


def _index_block(ix, name, fehlt):
    if not ix:
        st.info("Kein Indexvergleich möglich – zu wenig gemeinsame Kurse"
                + (f" (noch ohne Kurse: {', '.join(fehlt)})." if fehlt else "."))
        return
    gesamt = A._index_ampel(ix["vorsprung"])
    karten = [_karte("Gesamt", f"schlägt {ix['geschlagen']} von {ix['anzahl']}",
                     f"Ø Vorsprung {_pz(ix['vorsprung'], 1, True, ' Pp.')}", gesamt)]
    for z in ix["zeilen"]:
        if z["basis"].startswith("seit Erstellung"):
            detail = f"{z['basis']}: Anlage {_pz(z['anlage_erst'], 1, True)} · Index {_pz(z['index_erst'], 1, True)}"
        else:
            detail = f"{z['von']:%d.%m.%y}–{z['bis']:%d.%m.%y}: Anlage {_pz(z['perf_anlage'], 1, True)} · " \
                     f"Index {_pz(z['perf_index'], 1, True)}"
        karten.append(_karte(z["name"].split(" (")[0], _pz(z["vorsprung"], 1, True, " Pp."), detail, z["ampel"]))
    _raster(karten)
    fig = go.Figure([go.Scatter(x=[d for d, _ in ix["anlage"]], y=[x for _, x in ix["anlage"]], name=name,
                                mode="lines", line=dict(width=3))]
                    + [go.Scatter(x=[d for d, _ in z["kurve"]], y=[x for _, x in z["kurve"]],
                                  name=z["name"].split(" (")[0], mode="lines", line=dict(width=1.5))
                       for z in ix["zeilen"] if z["kurve"]])
    fig.update_layout(title=f"Wertentwicklung ab {ix['start']:%d.%m.%Y} (Start = 100)", height=380,
                      margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")
    if ix["anlage"] and len(ix["anlage"]) > 1 and ix["anlage"][1][0] - ix["anlage"][0][0] > datetime.timedelta(days=10):
        st.caption("Vor dem ersten Börsenkurs ist die Anlage nur als gerade Linie vom Startwert bekannt – der echte "
                   "Verlauf dazwischen fehlt.")
    st.markdown("**Im gemeinsamen Zeitraum der Börsenkurse**")
    st.dataframe(pd.DataFrame([{
        "Index": z["name"].split(" (")[0], "Anlage": _pz(z.get("perf_anlage"), 1, True),
        "Index ": _pz(z.get("perf_index"), 1, True), "Vorsprung": _pz(z.get("vorsprung_zeitraum"), 1, True, " Pp."),
        "Max. Verlust Anlage": _pz(z.get("maxdd_anlage")), "Max. Verlust Index": _pz(z.get("maxdd_index")),
        "Schwankung Index": _pz(z.get("vola_index")), "Korrelation": _de(z.get("korrelation"), 2),
        "Beta": _de(z.get("beta"), 2)} for z in ix["zeilen"]]), hide_index=True, width="stretch")
    st.caption("Ampel je Index: 🟢 Vorsprung ab 0 Prozentpunkten, 🟡 bis −3, 🔴 darunter – seit Erstellung (p. a. ab "
               "1 Jahr), sonst im gemeinsamen Zeitraum. Indizes über ETFs bzw. Zertifikate auf ls-tc.de, also inkl. "
               "deren Kosten; ohne Dividenden-Feinheiten. Der Mittelwert fließt als Kriterium in die Gesamtwertung."
               + (f" Noch ohne Kurse: {', '.join(fehlt)}." if fehlt else ""))


def _entnahme_block(plan, prog, k):
    if not plan:
        return
    st.markdown("#### 📤 Entnahmeplan & Zukunftssimulation")
    if plan["annahme"] == ANNAHMEN[1] and plan.get("rendite_pa") is not None:
        rendite, herkunft, ziel = plan["rendite_pa"], "eigene Annahme, konstant", None
    elif prog:
        rendite, ziel = prog["rendite_pa"], A.ANKER * 100
        herkunft = (f"Start mit der Prognose, Mehrertrag halbiert sich alle {_de(A.ENTNAHME_HALBWERT, 0)} Jahre "
                    f"Richtung {_de(ziel, 0)} %")
    else:
        st.info("Für die Prognose-Rendite sind zu wenig Kurse da – bitte eine eigene Rendite-Annahme wählen.")
        return
    vola = k.get("vola") or (prog or {}).get("sigma") or A.ANKER_VOLA * 100
    e = A.entnahmeplan(plan["kapital"], plan["entnahme"], plan["jahre"], rendite, vola, plan["start_jahre"],
                       plan["dynamik_pa"], ziel_pa=ziel)
    if not e:
        st.warning("Bitte Anfangskapital und Laufzeit angeben.")
        return
    amp = A.entnahme_ampel(e["erfolg_wkt"])
    j = e["jahre"]
    _raster([
        _karte("Plan hält bis zum Ende", _pz(e["erfolg_wkt"], 0),
               f"Wahrscheinlichkeit, dass das Geld {j} Jahre reicht"
               + (f" · sonst leer nach ~{_de(e['pleite_median_jahre'], 0)} J." if e["pleite_median_jahre"] else ""),
               amp),
        _karte("Kapital am Ende (typisch)", _pz(e["end_median"], 0, e=" €"),
               f"schlecht (10 %): {_pz(e['end_p10'], 0, e=' €')} · gut (90 %): {_pz(e['end_p90'], 0, e=' €')}"),
        _karte("Kapital erhalten", _pz(e["erhalt_wkt"], 0), "Wkt., dass am Ende mind. das Anfangskapital da ist",
               A.GRUEN if e["erhalt_wkt"] >= 50 else A.GELB),
        _karte(f"Sichere Entnahme ({A.ENTNAHME_SICHER} %)", _pz(e["sicher_entnahme"], 0, e=" € / Monat"),
               f"deine: {_pz(plan['entnahme'], 0, e=' €')} = {_pz(e['entnahmerate'], 1)} p. a. vom Kapital",
               A.GRUEN if plan["entnahme"] <= e["sicher_entnahme"] else A.ROT)])
    heute = datetime.date.today()
    xs = [heute.replace(year=heute.year + jj) if not (heute.month == 2 and heute.day == 29)
          else heute + datetime.timedelta(days=365 * jj) for jj, *_ in e["fan"]]
    fig = go.Figure([
        go.Scatter(x=xs, y=[p90 for *_, p90 in e["fan"]], mode="lines", line=dict(width=0), showlegend=False,
                   hoverinfo="skip"),
        go.Scatter(x=xs, y=[p10 for _j, p10, _m, _p in e["fan"]], mode="lines", line=dict(width=0), fill="tonexty",
                   fillcolor="rgba(52,211,153,.18)", name="80 %-Spanne"),
        go.Scatter(x=xs, y=[med for _j, _p, med, _q in e["fan"]], mode="lines", name="Typischer Verlauf",
                   line=dict(color="#34D399", width=3)),
        go.Scatter(x=[xs[0], xs[-1]], y=[e["kapital"]] * 2, mode="lines", name="Anfangskapital",
                   line=dict(color="#94A3B8", width=1, dash="dot"))])
    oben = max(e["kapital"] * 1.2, min(max(p90 for *_, p90 in e["fan"]), 3 * max(m for _j, _p, m, _q in e["fan"])))
    fig.update_yaxes(range=[0, oben])
    fig.update_layout(title=f"Kapital mit Entnahme – {e['pfade']} simulierte Verläufe", height=360,
                      margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(UI.chart_stil(fig), width="stretch")
    st.caption(f"Annahme: Rendite {_pz(rendite, 1)} p. a. ({herkunft}; Ø über die Laufzeit "
               f"{_pz(e['rendite_mittel'], 1)}), Schwankung {_pz(vola, 1)} p. a., Entnahme "
               f"ab Jahr {_de(plan['start_jahre'], 0)}, jährlich +{_de(plan['dynamik_pa'], 1)} %. Ohne Steuern, "
               "Kosten und Inflation des Kapitals; fester Zufalls-Startwert (gleiches Ergebnis bei gleichen "
               "Eingaben). Ampel: 🟢 ab 90 %, 🟡 ab 75 %. Simulation, keine Garantie.")


def _mein_block(e, basis_name):
    if not e:
        return
    st.markdown("#### 💶 Mein Ergebnis")
    teile = [_karte("Gewinn seit Kauf", _pz(e["perf"], 2, True),
                    f"seit {e['kaufdatum']:%d.%m.%Y} ({e['tage']} Tage), Kurs {_de(e['kurs'], 2)} €", e["ampel"])]
    if e.get("gewinn") is not None:
        teile.append(_karte("Gewinn in €", _pz(e["gewinn"], 2, True, " €"), f"Wert {_pz(e.get('wert'), 2, e=' €')}",
                            e["ampel"]))
    if e["perf_pa"] is not None:
        teile.append(_karte("Rendite p. a.", _pz(e["perf_pa"], 2, True), "ab 1 Jahr Haltedauer", e["ampel"]))
    if e["vorsprung"] is not None:
        teile.append(_karte(f"Vorsprung zu {basis_name[:28]}", _pz(e["vorsprung"], 2, True, " Pp."),
                            "p. a." if e["perf_pa"] is not None else "gesamt, gleiche Zeit", e["ampel"]))
    _raster(teile)
    st.caption("Ampel: grün = mindestens so gut wie der Vergleich in derselben Zeit, gelb = bis 3 Prozentpunkte "
               "dahinter, rot = mehr. Ohne Vergleich: grün bei Gewinn, rot bei Verlust. Ohne Gebühren und Steuern.")


# ------------------------------------------------------------------------------------------ Teile der Seite
def _pruefen(h):
    anlage = _auswahl(h)
    if not anlage:
        st.info("Anlage suchen und auswählen – oder unter **📋 Meine Liste** eine gespeicherte öffnen.")
        return
    basis_name = _vergleich_waehlen(h)
    _eingaben_laden(h, anlage)
    reihe, fehler = _reihe(h, anlage["instrument_id"])
    ed, es = _erstellung(h, anlage, reihe)
    kd, kk, stck, plan = _einstieg(anlage, reihe[-1][1] if reihe else None)
    _eingaben_merken(h, anlage, plan)
    if fehler:
        st.warning(fehler)
        st.button("🔄 Erneut prüfen", key=P + "erneut")
        return
    if not A.kennzahlen(reihe):
        st.warning(f"Zu wenig Kursdaten für {anlage['name']} (mindestens {A.MIN_PUNKTE} Handelstage).")
        return
    basis = []
    if basis_name != OHNE:
        basis_id = str(h["vergleiche"][basis_name])
        if basis_id == str(anlage["instrument_id"]):
            st.caption("Anlage und Vergleichswert sind gleich – Passung nicht bewertet.")
        else:
            basis, bf = _reihe(h, basis_id)
            if bf:
                st.caption(f"Vergleichswert: {bf}")
    indizes, idx_fehlt = _indizes_laden(h, anlage["instrument_id"])
    k, erst, prog, v, zeilen, bew, ix = auswerten(reihe, ed, es, basis, indizes)
    _gesamt(bew, anlage, k, erst, prog, ix)
    mein = A.mein_ergebnis(reihe, kd, kk, stck, basis or None) if kd else {}
    _mein_block(mein, basis_name)
    _entnahme_block(plan, prog, k)

    t1, t2, t6, t3, t4, t5 = st.tabs(["🚦 Übersicht", "🔮 Prognose", "🌍 Indizes", "📊 Kennzahlen & Charts",
                                      "⚖️ Vergleich", "💾 Speichern"])
    with t6:
        _index_block(ix, anlage["name"], idx_fehlt)
    with t1:
        _index_streifen(ix)
        _dashboard(bew, k)
        _staerken(bew)
    with t2:
        _prognose_block(prog, anlage["name"])
    with t3:
        _kennzahlen_karten(k, erst)
        _charts(reihe, k, v, anlage["name"], basis_name)
    with t4:
        if basis_name == OHNE:
            st.info("Kein Vergleichswert gewählt.")
        else:
            _vergleich_block(v, zeilen, basis_name)
    with t5:
        notiz = st.text_area("Notiz", value=(st.session_state.get(P + "einstieg") or {}).get("notiz", ""),
                             key=P + f"notiz_{anlage['instrument_id']}", max_chars=500)
        if st.button("💾 In meine Liste speichern", key=P + "speichern", type="primary"):
            eintrag = dict(anlage, kaufdatum=kd.isoformat() if kd else "", kaufkurs=kk or None,
                           stueck=stck or None, notiz=notiz, erstellung=ed.isoformat() if ed else "",
                           startindex=es, entnahme=plan, letzte=A.kurzfassung(bew, k, k["ende"]))
            if _liste_aendern(h, lambda d: A.eintrag_setzen(d, eintrag), f"{anlage['name']} gespeichert"):
                st.success("Gespeichert.")
            else:
                st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")
        st.caption("Gespeichert werden Anlage, Erstellungsdatum, optional dein Einstieg, die Notiz und das letzte "
                   "Ergebnis – nur für dich sichtbar.")
    st.caption("Grundlage: Tagesschlusskurse von ls-tc.de. Bestände, Trades und Gebühren einer Anlage liefert die "
               "Kursquelle nicht – sie fließen nicht ein. Faustregeln und Modell, keine Anlageberatung, kein "
               "Kaufsignal.")


def _liste(h):
    d = _liste_lesen(h)
    if not d["eintraege"]:
        st.info("Noch nichts gespeichert – eine geprüfte Anlage unter **🔎 Prüfen → 💾 Speichern** ablegen.")
        return
    zeilen = []
    for e in d["eintraege"]:
        l_ = e.get("letzte") or {}
        r = l_.get("rendite_pa")
        zeilen.append({"Ampel": A.SYMBOL.get(l_.get("ampel"), "⚪"), "Anlage": e["name"],
                       "WKN/ISIN": e["wkn"] or e["isin"], "Punkte": l_.get("punkte"),
                       "Rendite p. a.": _pz(r, 1, True) + (" (Prognose)" if r is not None
                                                           and l_.get("rendite_quelle") in A.PROGNOSE_QUELLEN else ""),
                       "Max. Verlust": _pz(l_.get("maxdd")), "Kursstand": l_.get("stand") or "–",
                       "Notiz": e["notiz"][:60]})
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    namen = [e["name"] for e in d["eintraege"]]
    i = st.selectbox("Eintrag", range(len(namen)), format_func=lambda i: namen[i], key=P + "liste_i")
    c1, c2, c3 = st.columns(3)
    if c1.button("🔎 Öffnen", key=P + "oeffnen", width="stretch"):
        e = d["eintraege"][i]
        st.session_state[P + "anlage"] = {x: e[x] for x in ("instrument_id", "name", "wkn", "isin", "kategorie")}
        st.session_state[P + "einstieg"] = {x: e.get(x) for x in ("kaufdatum", "kaufkurs", "stueck", "notiz",
                                                                   "erstellung", "startindex", "entnahme")}
        st.session_state[P + "geladen"] = e["instrument_id"]
        st.session_state.pop(P + f"basis_{e['instrument_id']}", None)
        st.success(f"{e['name']} geöffnet – zum Reiter **🔎 Prüfen** wechseln.")
    if c2.button("🔄 Alle neu bewerten", key=P + "alle", width="stretch"):
        _alle_neu(h, d)
    if c3.button("🗑️ Entfernen", key=P + "entfernen", width="stretch"):
        iid = d["eintraege"][i]["instrument_id"]
        if _liste_aendern(h, lambda x: A.eintrag_entfernen(x, iid), "Eintrag entfernt"):
            st.rerun()
        st.error("Entfernen fehlgeschlagen.")


def _alle_neu(h, d):
    """Jeden Eintrag mit aktuellen Kursen und dem eigenen wikifolio als Vergleich neu bewerten."""
    vergleiche = h.get("vergleiche") or {}
    basis_id = str(next(iter(vergleiche.values()))) if vergleiche else None
    basis = _reihe(h, basis_id)[0] if basis_id else []
    indizes, _ = _indizes_laden(h)
    neu, offen = {}, []
    for e in d["eintraege"]:
        reihe, fehler = _reihe(h, e["instrument_id"])
        b = [] if fehler or e["instrument_id"] == basis_id else basis
        eigene = {n: r for n, r in indizes.items() if str((h.get("indizes") or {}).get(n)) != e["instrument_id"]}
        k, _erst, _prog, _v, _z, bew, _ix = auswerten(reihe if not fehler else [], _datum(e.get("erstellung")),
                                                      e.get("startindex"), b, eigene)
        if not k:
            offen.append(e["name"])
            continue
        neu[e["instrument_id"]] = A.kurzfassung(bew, k, k["ende"])

    def aendern(x):
        x = A.bereinigen(x)
        for e in x["eintraege"]:
            if e["instrument_id"] in neu:
                e["letzte"] = neu[e["instrument_id"]]
        return x
    if neu and _liste_aendern(h, aendern, "neu bewertet"):
        st.success(f"{len(neu)} Einträge neu bewertet.")
    if offen:
        st.warning("Noch ohne Kurse (bitte gleich erneut): " + ", ".join(offen))


def _methodik():
    st.markdown(
        f"Jede Anlage wird aus ihrer **Kursreihe** in bis zu **{len(A.KRITERIEN)} Kriterien** geprüft. Jedes "
        "Kriterium bekommt eine Ampel (🟢 100 · 🟡 50 · 🔴 0 Punkte, ⚪ = nicht bewertbar, zählt nicht). Die Punkte "
        "werden je **Bereich** gemittelt und mit dem Bereichsgewicht zum **Gesamturteil** zusammengeführt "
        "(fehlende Bereiche werden herausgerechnet).\n\n"
        f"- **Gesamt:** 🟢 *Robust* ab {A.GRENZE_GESAMT[0]} Punkten, 🟡 *Mit Einschränkungen* ab "
        f"{A.GRENZE_GESAMT[1]}, darunter 🔴 *Kritisch*.\n"
        f"- **Bereich:** 🟢 ab {A.GRENZE_BEREICH[0]}, 🟡 ab {A.GRENZE_BEREICH[1]} Punkten.\n"
        "- **K.-o.-Regel:** Ist der Bereich *Risiko* oder *Belastbarkeit* rot, ist das Gesamturteil höchstens 🟡.\n"
        f"- **Vorläufig:** wenn weniger als {A.MIN_ABDECKUNG} % der Kriterien bewertbar sind.\n"
        "- **Gemessen** werden Renditen p. a., Sharpe, Sortino und Calmar erst ab **1 Jahr** Daten.\n"
        "- **Stand seit Erstellung:** Ist das Erstellungsdatum bekannt (wikifolios starten bei Indexstand 100), "
        "zählen Rendite p. a. und Dauer ab dort – auch wenn die Börsenkurse erst mit der Erstemission beginnen.\n"
        "- **Hochrechnung auf 1 Jahr:** Bei weniger als 1 Jahr Kursen (und ohne Erstellungsdatum) zählen Rendite "
        "p. a. und 1 Jahr als echte Entwicklung bisher plus die restlichen Monate mit der gedämpften "
        "Prognose-Rendite – nicht linear hochgezogen.\n"
        "- **Prognose bei kurzer Historie:** Fehlt ein Messwert, setzt ein Modell ihn ein (markiert "
        f"*Prognose*). Erwartete Rendite = eigene Rendite × Gewicht + {A.ANKER * 100:.0f} % Anker × (1 − Gewicht), "
        f"Gewicht = Jahre ÷ (Jahre + {A.GLAUBW_JAHRE:.0f}) – ein Höhenflug von wenigen Monaten zählt also wenig. "
        f"Schwankung wie gemessen (sonst {A.ANKER_VOLA * 100:.0f} %). Daraus folgen Sharpe, Sortino, Gewinnmonate, "
        f"schlechtester Monat und – per Simulation von {A.PROGNOSE_PFADE} Jahrespfaden – der zu erwartende "
        "max. Verlust (nur als Info im Prognose-Reiter – gemessene Werte gehen immer vor).\n"
        "- **Große Indizes:** Vorsprung zu MSCI World, S&P 500, Nasdaq-100 und DAX (über ETFs) – seit Erstellung, "
        "sonst im gemeinsamen Zeitraum; der Mittelwert ist ein Kriterium im Bereich *Rendite*.\n"
        "- **Passung** nur mit Vergleichswert: Korrelation (auf **Wochenbasis**, ab "
        f"{A.MIN_WOCHEN} Wochen) und die historische Wirkung von {A.BEIMISCHUNG_REFERENZ} % Beimischung auf "
        "max. Verlust und Sharpe des Pakets.")
    st.dataframe(pd.DataFrame([{"Bereich": t, "Gewicht": f"{g} %"} for _, t, g in A.BEREICHE]), hide_index=True)
    st.dataframe(pd.DataFrame([{"Bereich": A.BEREICH_TITEL[b], "Kriterium": t, "Grenzen": _grenzen(s),
                                "Erklärung": erkl} for s, b, t, _g, _y, _h, _e, erkl in A.KRITERIEN]),
                 hide_index=True, width="stretch")
    st.caption("Die Grenzen sind offen dokumentierte Faustregeln für langfristige Anlagen. Sie ersetzen keine "
               "Prüfung von Strategie, Beständen, Gebühren und Emittentenrisiko – und keine Anlageberatung.")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    st.caption("Prüft eine Anlage aus ihren echten Kursen und bewertet sie mit Ampeln – Rendite, Risiko, Effizienz, "
               "Konstanz, Erholung, Belastbarkeit und Passung zu deinem wikifolio. Bei kurzer Historie ergänzt eine "
               "gekennzeichnete Modell-Prognose.")
    t1, t2, t3 = st.tabs(["🔎 Prüfen", "📋 Meine Liste", "📐 Methodik"])
    with t1:
        _pruefen(h)
    with t2:
        _liste(h)
    with t3:
        _methodik()
