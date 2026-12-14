"""Streamlit-Seite "📬 Mail-Trades": Kauf-/Verkaufsmeldungen eines Absenders (Vorgabe: stock3.com) aus dem Postfach
lesen, als Dashboard auswerten, ein Nachbilden simulieren und die Machbarkeit automatischer Orders je Broker zeigen.
Rechenkern: mail_trades.py. Nur Admin. Es werden KEINE Orders ausgefuehrt.

h (von app.py): secrets(name) -> Wert oder "" (nur gelesen, nie angezeigt), lesen(pfad, standard),
aktualisiere(pfad, aendern, default, message), pfad, speichern (bool)."""
import datetime
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import mail_trades as M

P = "mt_"
GRUEN, ROT = "#4ADE80", "#F87171"

CSS = """<style>
.mt-raster { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; margin:6px 0 12px; }
@media (max-width: 760px) { .mt-raster { grid-template-columns:repeat(2, minmax(0,1fr)); } }
.mt-karte { background:rgba(255,255,255,.04); border:1px solid rgba(255,255,255,.08); border-left:4px solid
    var(--mt-f, #94A3B8); border-radius:12px; padding:8px 12px; min-width:0; }
.mt-karte .t { color:#A9ACB0; font-size:.76rem; } .mt-karte .w { font-size:1.1rem; font-weight:700; }
.mt-karte .d { color:#C9CDD2; font-size:.76rem; overflow-wrap:anywhere; }
.mt-zeile { display:flex; gap:10px; align-items:center; padding:7px 10px; border-radius:10px; margin:4px 0;
    background:rgba(255,255,255,.035); border-left:4px solid var(--mt-f); font-size:.9rem; }
.mt-zeile .n { flex:1; min-width:0; overflow-wrap:anywhere; } .mt-zeile .v { font-weight:700; white-space:nowrap; }
.mt-zeile .s { color:#A9ACB0; font-size:.76rem; white-space:nowrap; }
</style>"""


def _e(x):
    return html.escape(str(x if x is not None else ""))


def _de(x, n=2, vz=False):
    if x is None:
        return "–"
    s = f"{x:+,.{n}f}" if vz else f"{x:,.{n}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _datum(iso):
    try:
        return datetime.date.fromisoformat(str(iso)[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return "–"


def _karte(titel, wert, detail="", farbe="#94A3B8"):
    return (f'<div class="mt-karte" style="--mt-f:{farbe}"><div class="t">{_e(titel)}</div>'
            f'<div class="w">{_e(wert)}</div><div class="d">{_e(detail)}</div></div>')


# ------------------------------------------------------------------------------------------ Speicher
def _lesen(h):
    if not h.get("speichern"):
        return st.session_state.get(P + "lokal") or M.leer()
    try:
        return M.bereinigen(h["lesen"](h["pfad"], None))
    except Exception:
        return M.leer()


def _aendern(h, aendern, text):
    if not h.get("speichern"):
        st.session_state[P + "lokal"] = aendern(st.session_state.get(P + "lokal") or M.leer())
        return True
    ok, _ = h["aktualisiere"](h["pfad"], aendern, M.leer(), f"mail-trades: {text} [skip ci]")
    return ok


def _uebernehmen(h, mails, absender):
    trades, rest = M.auswerten_mails(mails)
    ok = _aendern(h, lambda d: M.zusammenfuehren(d, trades, rest, absender), f"{len(trades)} Trades")
    if ok:
        st.success(f"{len(mails)} Mails gelesen · {len(trades)} Käufe/Verkäufe erkannt · "
                   f"{len(rest)} nicht erkannt.")
    else:
        st.error("Speichern fehlgeschlagen – bitte erneut versuchen.")


# ------------------------------------------------------------------------------------------ Abruf
def _abruf(h):
    sec = {n: (h.get("secrets") or (lambda _n: ""))(n) for n in M.SECRET_NAMEN}
    bereit = bool(sec["MAIL_IMAP_USER"] and sec["MAIL_IMAP_PASSWORT"])
    with st.expander("📥 Mails abrufen", expanded=not _lesen(h)["trades"]):
        c1, c2 = st.columns([2, 1])
        absender = c1.text_input("Absender (Adresse oder Teil davon)",
                                 value=sec["MAIL_ABSENDER"] or M.STANDARD_ABSENDER, key=P + "absender",
                                 help="Es werden nur Mails gelesen, deren Absender diesen Text enthält.")
        seit = c2.date_input("Ab Datum", value=datetime.date.today() - datetime.timedelta(days=365),
                             format="DD.MM.YYYY", key=P + "seit")
        if bereit:
            st.caption(f"Postfach: {_e(sec['MAIL_IMAP_HOST'] or M.STANDARD_HOST)} · nur lesend – Mails bleiben "
                       "ungelesen, nichts wird verschoben oder gelöscht.")
            if st.button("🔄 Postfach jetzt abrufen", type="primary", key=P + "abrufen"):
                with st.spinner("Lese Postfach …"):
                    try:
                        mails = M.postfach_abrufen(sec["MAIL_IMAP_HOST"] or M.STANDARD_HOST, sec["MAIL_IMAP_USER"],
                                                   sec["MAIL_IMAP_PASSWORT"], absender, seit)
                    except RuntimeError as e:
                        st.error(str(e))
                        mails = None
                if mails is not None:
                    _uebernehmen(h, mails, absender)
        else:
            st.info("Noch kein Postfach verbunden. Trage in den Streamlit-Secrets (App → Settings → Secrets) ein:\n\n"
                    "```toml\nMAIL_IMAP_HOST = \"imap.gmail.com\"   # GMX: imap.gmx.net · web.de: imap.web.de · "
                    "Outlook: outlook.office365.com\nMAIL_IMAP_USER = \"deine-adresse\"\n"
                    "MAIL_IMAP_PASSWORT = \"App-Passwort\"\nMAIL_ABSENDER = \"stock3.com\"   # optional\n```\n\n"
                    "Gmail: IMAP aktivieren und unter Google-Konto → Sicherheit → App-Passwörter ein Passwort "
                    "erzeugen (2-Faktor nötig). Tipp: eine eigene Adresse nur für die Signale anlegen und die "
                    "stock3-Mails per Filter dorthin weiterleiten.")
        st.markdown("**Oder ohne Postfach testen:** Mails als .eml hochladen (in Gmail: ⋮ → „Original "
                    "herunterladen“) oder Mailtext einfügen.")
        dateien = st.file_uploader(".eml-Dateien", type=["eml"], accept_multiple_files=True, key=P + "eml")
        text = st.text_area("Mailtext einfügen (Betreff in die erste Zeile)", key=P + "text", height=120)
        if st.button("Auswerten", key=P + "manuell", disabled=not (dateien or text.strip())):
            mails = [M.mail_lesen(d.getvalue()) for d in dateien or []]
            if text.strip():
                zeilen = text.strip().splitlines()
                mails.append({"betreff": zeilen[0], "text": "\n".join(zeilen[1:]),
                              "datum": datetime.date.today().isoformat(),
                              "id": "manuell-" + str(abs(hash(text)))})
            _uebernehmen(h, mails, absender)


# ------------------------------------------------------------------------------------------ Ansichten
def _uebersicht(trades):
    k = M.kennzahlen(trades)
    st.markdown('<div class="mt-raster">' + "".join([
        _karte("Erkannte Trades", str(k["anzahl"]), f"{_datum(k['erster'])} – {_datum(k['letzter'])}"),
        _karte("Käufe", str(k["kaeufe"]), "", GRUEN),
        _karte("Verkäufe", str(k["verkaeufe"]), "", ROT),
        _karte("Wertpapiere", str(k["werte"]), f"davon {k['offen']} mit offenem Bestand"),
        _karte("Realisiert (aus Stückzahlen)", _de(k["realisiert"], 0, True) + " €", "nur Trades mit Stück + Kurs",
               GRUEN if k["realisiert"] >= 0 else ROT),
        _karte("Vollständig erkannt", f"{k['vollstaendig']} von {k['anzahl']}", "Wertpapier + Kurs gefunden"),
    ]) + "</div>", unsafe_allow_html=True)
    mon = M.monate(trades)
    if mon:
        fig = go.Figure()
        fig.add_bar(x=[m[0] for m in mon], y=[m[1] for m in mon], name="Käufe", marker_color=GRUEN)
        fig.add_bar(x=[m[0] for m in mon], y=[-m[2] for m in mon], name="Verkäufe", marker_color=ROT)
        fig.update_layout(title="Käufe und Verkäufe je Monat", barmode="relative", height=300,
                          margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h"))
        st.plotly_chart(fig, width="stretch", key=P + "monate")
    st.markdown("##### Letzte Meldungen")
    for t in list(reversed(trades))[:12]:
        f = GRUEN if t["art"] == M.KAUF else ROT
        zahlen = " · ".join(x for x in (
            f"{_de(t['stueck'], 0)} Stk." if t.get("stueck") else "",
            f"zu {_de(t['kurs'])} {t.get('waehrung') or ''}".strip() if t.get("kurs") else "",
            f"Stop {_de(t['stop'])}" if t.get("stop") else "", f"Ziel {_de(t['ziel'])}" if t.get("ziel") else "") if x)
        st.markdown(f'<div class="mt-zeile" style="--mt-f:{f}"><span class="v">{_e(t["art"])}</span>'
                    f'<span class="n">{_e(t.get("name") or t.get("isin") or t.get("wkn") or "?")}'
                    f'<br><span class="s">{_e(zahlen)}</span></span><span class="s">{_datum(t.get("datum"))}</span>'
                    '</div>', unsafe_allow_html=True)


def _tabelle(trades):
    df = pd.DataFrame([{"Datum": _datum(t.get("datum")), "Art": t["art"], "Wertpapier": t.get("name"),
                        "ISIN": t.get("isin"), "WKN": t.get("wkn"), "Stück": t.get("stueck"), "Kurs": t.get("kurs"),
                        "Währung": t.get("waehrung"), "Betrag": t.get("betrag"), "Stop": t.get("stop"),
                        "Ziel": t.get("ziel"), "Betreff": t.get("betreff")} for t in reversed(trades)])
    art = st.multiselect("Art", [M.KAUF, M.VERKAUF], default=[M.KAUF, M.VERKAUF], key=P + "f_art")
    such = st.text_input("Suche (Name, ISIN, WKN)", key=P + "f_such")
    if art:
        df = df[df["Art"].isin(art)]
    if such.strip():
        s = such.strip().lower()
        df = df[df[["Wertpapier", "ISIN", "WKN", "Betreff"]].fillna("").apply(
            lambda r: s in " ".join(r).lower(), axis=1)]
    st.dataframe(df, width="stretch", hide_index=True)
    st.download_button("⬇️ Als CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       "mail_trades.csv", "text/csv", key=P + "csv")


def _bestand(trades):
    b = M.bestand(trades)
    if not b:
        st.info("Noch keine Trades.")
        return
    st.dataframe(pd.DataFrame([{
        "Wertpapier": p["name"] or p["schluessel"], "ISIN/WKN": p["isin"] or p["wkn"], "Käufe": p["kaeufe"],
        "Verkäufe": p["verkaeufe"], "Bestand (Stk.)": p["stueck"] or None,
        "Ø Einstand": round(p["einstand"], 2) if p["einstand"] else None, "Letzter Kurs": p["letzter_kurs"],
        "Realisiert €": round(p["realisiert"], 2) if p["realisiert"] else None,
        "Erste Meldung": _datum(p["erster"]), "Letzte Meldung": _datum(p["letzter"])} for p in b]),
        width="stretch", hide_index=True)
    st.caption("Bestand und Gewinn nur aus Meldungen mit Stückzahl und Kurs (gleitender Durchschnittskurs).")


def _nachbilden(trades):
    st.markdown("Was wäre passiert, wenn jede Meldung automatisch kopiert worden wäre? **Reine Simulation – es "
                "wird keine Order ausgelöst.**")
    c1, c2, c3 = st.columns(3)
    kapital = c1.number_input("Startkapital (€)", 100.0, 10_000_000.0, 10000.0, 1000.0, key=P + "n_kap")
    je = c2.number_input("Betrag je Kauf (€)", 10.0, 1_000_000.0, 1000.0, 100.0, key=P + "n_je")
    geb = c3.number_input("Gebühr je Order (€)", 0.0, 100.0, 1.0, 0.5, key=P + "n_geb")
    r = M.nachbilden(trades, kapital, je, geb)
    farbe = GRUEN if (r["rendite"] or 0) >= 0 else ROT
    st.markdown('<div class="mt-raster">' + "".join([
        _karte("Gesamtwert", _de(r["gesamt"], 0) + " €", f"Rendite {_de(r['rendite'], 1, True)} %", farbe),
        _karte("Bargeld", _de(r["bar"], 0) + " €"),
        _karte("Offene Positionen", _de(r["depotwert"], 0) + " €", f"{len(r['offen'])} Werte, zum letzten Meldekurs"),
        _karte("Realisiert", _de(r["realisiert"], 0, True) + " €", f"Gebühren {_de(r['gebuehren'], 0)} €",
               GRUEN if r["realisiert"] >= 0 else ROT),
        _karte("Simulierte Orders", str(len(r["orders"])), f"{len(r['uebersprungen'])} übersprungen"),
    ]) + "</div>", unsafe_allow_html=True)
    if r["orders"]:
        st.dataframe(pd.DataFrame([{"Datum": _datum(o["datum"]), "Art": o["art"], "Wertpapier": o["name"],
                                    "Stück": o["stueck"], "Kurs": o["kurs"], "Betrag €": o["betrag"],
                                    "G/V €": o.get("gv")} for o in reversed(r["orders"])]),
                     width="stretch", hide_index=True)
    if r["uebersprungen"]:
        with st.expander(f"Übersprungen ({len(r['uebersprungen'])})"):
            for d, n, grund in r["uebersprungen"]:
                st.write(f"{_datum(d)} · {n} – {grund}")
    st.caption("Annahmen: Ausführung genau zum gemeldeten Kurs, ganze Stück, Verkauf = ganze Position "
               "(„Teilverkauf“ = Hälfte), keine Steuern, kein Slippage. Ohne Stückzahl in der Mail bestimmt der "
               "„Betrag je Kauf“ die Größe.")


def _machbarkeit():
    st.markdown("""
**Kurz: Ja, das Nachbilden der Mail-Trades ist technisch umsetzbar – aber nur mit einem Broker, der eine offizielle
Handels-Schnittstelle (API) hat.** Die üblichen Neobroker (Trade Republic, Scalable) und wikifolio haben keine.
""")
    st.dataframe(pd.DataFrame([{"Broker": b[0], "Order per API": b[1], "Deutsche Börsen": b[2], "Papierkonto": b[3],
                                "Eignung": b[4], "Hinweis": b[5]} for b in M.BROKER]),
                 width="stretch", hide_index=True)
    st.markdown("""
**Empfohlener Weg (in Stufen, jede einzeln freizugeben):**
1. **Erkennen** (diese Seite): Mails lesen, Trades sauber erkennen, Trefferquote prüfen – mit echten Beispiel-Mails.
2. **Simulieren**: Nachbilden wie im Tab „Nachbilden“ – mehrere Wochen laufen lassen und mit den Original-Ergebnissen
   vergleichen.
3. **Papierkonto**: Konto bei Interactive Brokers/LYNX (oder Saxo) mit Papierhandel. Ein kleines Programm auf einem
   eigenen Rechner/Server (IB-Gateway muss dauerhaft laufen – Streamlit Cloud ist dafür ungeeignet) prüft alle
   1–5 Minuten das Postfach und legt **Limit-Orders im Papierkonto** an.
4. **Echtgeld nur mit Leitplanken**: Höchstbetrag je Order und je Tag, nur bekannte Wertpapiere (ISIN), nur
   Limit-Orders, Doppel-Schutz (jede Mail nur einmal), Not-Aus, Benachrichtigung bei jeder Order – und auf
   Wunsch „Bestätigen per Klick“ statt vollautomatisch.

**Grenzen:** Mails kommen mit Minuten Verzögerung (für Swing-Trades ok, für Daytrading nicht). Ändert der Absender
das Mail-Format, erkennt der Agent nichts mehr – deshalb Not-Aus bei unbekanntem Format. Signale aus einem
Börsenbrief nachzuhandeln ist für den Eigenbedarf erlaubt; die Weitergabe der Signale an andere nicht.
""")


def seite(h):
    st.markdown(CSS, unsafe_allow_html=True)
    st.caption("Liest Kauf- und Verkaufsmeldungen eines Absenders aus deinem Postfach (nur lesend), wertet sie aus und "
               "simuliert das Nachbilden. Es werden keine Orders ausgeführt.")
    _abruf(h)
    d = _lesen(h)
    trades = d["trades"]
    if d.get("abgerufen"):
        st.caption(f"Stand: {_e(d['abgerufen'].replace('T', ' '))} · Absender: {_e(d.get('absender') or '–')}")
    t1, t2, t3, t4, t5, t6 = st.tabs(["📊 Übersicht", "📋 Trades", "📦 Bestand", "🔁 Nachbilden (Simulation)",
                                      "🤖 Automatik machbar?", f"❔ Nicht erkannt ({len(d['nicht_erkannt'])})"])
    with t1:
        if trades:
            _uebersicht(trades)
        else:
            st.info("Noch keine Trades – oben Mails abrufen oder eine Beispiel-Mail einfügen.")
    with t2:
        if trades:
            _tabelle(trades)
    with t3:
        _bestand(trades)
    with t4:
        if trades:
            _nachbilden(trades)
    with t5:
        _machbarkeit()
    with t6:
        for x in reversed(d["nicht_erkannt"]):
            st.write(f"{_datum(x.get('datum'))} · {x.get('betreff') or '(ohne Betreff)'}")
        if not d["nicht_erkannt"]:
            st.caption("Alles erkannt.")
    if trades and st.checkbox("Gespeicherte Trades löschen …", key=P + "loeschen_frage") and \
            st.button("🗑️ Ja, alle gespeicherten Trades löschen", key=P + "loeschen"):
        if _aendern(h, lambda _d: M.leer(), "geleert"):
            st.rerun()
