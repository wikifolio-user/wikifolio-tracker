"""Bereiche "Finanzen (Stufe 4)" und "Detailprüfung (Stufe 4)" der Handwerksbewertung (Etappe 2a).

Jahresabschluss-Import ueber den vorhandenen Importer, BWA-Monatswerte, Finanzierung, Kennzahlen, Working
Capital, "profitabel, aber illiquide" und die Pruefregeln W-10 bis W-13. Alle Werte werden lokal und
deterministisch berechnet; fehlende Werte bleiben fehlend.

DATENSCHUTZ: Kein KI- und kein Netzwerkaufruf (wie handwerk_ui.py).
"""
import html

import pandas as pd
import streamlit as st

import handwerk_ui as U
from handwerk import finanzen as F
from handwerk import kataloge as K
from handwerk import kennzahlen as KZ
from handwerk import prozess as P
from handwerk import regeln as R
from handwerk import werte as W

S = U.S
TEILE = ["Jahresabschlüsse", "BWA (Monate)", "Finanzierung", "Kennzahlen", "Working Capital & Liquidität",
         "Prüfregeln"]
STATUS_WAHL = U.STATUS_WAHL


def zahl_text(x, einheit="€", nachkomma=None):
    """Deutsche Darstellung; None -> '—' (nie 0)."""
    if x is None:
        return "—"
    if nachkomma is None:
        nachkomma = 0 if einheit in ("€",) or abs(x) >= 1000 else 1
    s = f"{x:,.{nachkomma}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} {einheit}".strip() if einheit else s


def _darf():
    return bool(U._rollen())


def seite(a):
    st.markdown("##### Finanzen (Stufe 4 – Detaillierte Unternehmensprüfung)")
    st.caption("Datenquellen sind Dateien (Excel, CSV, Text-PDF, DATEV-Summen- und Saldenliste) oder Ihre Eingabe. "
               "Eine Schnittstelle zu ERP- oder Handwerkersoftware ist nicht vorhanden. Fehlende Werte bleiben "
               "fehlend – nichts wird geschätzt oder mit 0 ersetzt.")
    teil = st.radio("Teil", TEILE, horizontal=True, key=S + "fin_teil", label_visibility="collapsed")
    {"Jahresabschlüsse": _jahre, "BWA (Monate)": _bwa, "Finanzierung": _finanzierung, "Kennzahlen": _kennzahlen,
     "Working Capital & Liquidität": _wc, "Prüfregeln": _regeln}[teil](a)


# ---------------------------------------------------------------- Jahresabschluesse

def _jahre(a):
    js = F.jahre(a)
    if js:
        zeilen = []
        for feld, (lab, gr) in F.FELDER.items():
            werte = {str(j): F.jahr_wo(a, j, feld) for j in js}
            if not any(werte.values()):
                continue
            z = {"Gruppe": gr, "Position": lab}
            for j, wo in werte.items():
                if not wo:
                    z[j] = ""
                elif wo["status"] != "erfasst":
                    z[j] = W.anzeige(wo)
                else:
                    z[j] = zahl_text(W.zahl(wo), "") + (" 📄" if wo["herkunft"] == "dokument" else " ✍")
            zeilen.append(z)
        st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
        st.caption("📄 = aus Dokument · ✍ = andere Herkunft (Aussage, Annahme …). Details je Wert im Verlauf.")
    else:
        st.info("Noch keine Jahreswerte erfasst. Importieren Sie einen Jahresabschluss oder tragen Sie die Werte ein.")
    _import(a)
    _jahr_editor(a, js)


def _import(a):
    darf = _darf()
    with st.expander("📥 Jahresabschluss importieren (Excel, CSV, Text-PDF, DATEV-SuSa)",
                     expanded=not F.jahre(a)):
        st.caption("Die Datei wird nur in dieser Sitzung gelesen und nicht gespeichert. Hängen Sie sie bei Bedarf "
                   "unter Stufe 3 → Unterlagen an. Gescannte PDFs (ohne Text) werden nicht erkannt.")
        c1, c2 = st.columns([3, 1])
        up = c1.file_uploader("Datei", type=["xlsx", "xls", "csv", "pdf", "txt"], key=f"{S}fin_up_{U._token()}")
        gj = c2.number_input("Geschäftsjahr (falls nicht in der Datei)", 1990, 2100, value=None, step=1,
                             key=S + "fin_gj")
        if st.button("Erkennen", key=S + "fin_erkennen", disabled=not (up and darf)):
            try:
                U._ss()[S + "fin_vorschau"] = F.import_erkennen(up.name, up.getvalue(), int(gj) if gj else None)
            except Exception as e:                          # Importer meldet Formatfehler als Ausnahme
                U._ss()[S + "fin_vorschau"] = None
                st.error(f"Datei nicht erkannt: {e}")
        v = U._ss().get(S + "fin_vorschau")
        if not v:
            return
        for h in v["hinweise"]:
            st.caption("ℹ️ " + str(h))
        if not v["zeilen"]:
            st.warning("Keine Zahlenzeilen erkannt.")
            return
        perioden = v["perioden"]
        st.markdown("**Vorschau prüfen:** Zuordnung je Zeile (— = ignorieren) und Geschäftsjahr je Spalte.")
        cols = st.columns(len(perioden))
        jahre_zu = []
        for i, p in enumerate(perioden):
            jahre_zu.append(cols[i].number_input(f"Spalte {i + 1} = Geschäftsjahr", 1990, 2100,
                                                 value=int(p) if p else None, step=1, key=f"{S}fin_pj_{i}_{v['datei']}"))
        labels = {k: f"{lab} ({gr})" for k, (lab, gr) in F.FELDER.items()}
        df = pd.DataFrame([{"Zeile": z["roh"], "Zuordnung": labels.get(z["feld"], "—"),
                            **{f"Spalte {i + 1}": z["werte"][i] if i < len(z["werte"]) else None
                               for i in range(len(perioden))}} for z in v["zeilen"]])
        ed = st.data_editor(df, hide_index=True, width="stretch", key=S + "fin_vorschau_ed",
                            disabled=["Zeile"] + [f"Spalte {i + 1}" for i in range(len(perioden))],
                            column_config={"Zuordnung": st.column_config.SelectboxColumn(
                                options=["—"] + list(labels.values()), required=True)})
        rueck = {lab: k for k, lab in labels.items()}
        if st.button("✅ Bestätigen und übernehmen", key=S + "fin_uebernehmen", type="primary", disabled=not darf):
            for z, zu in zip(v["zeilen"], ed["Zuordnung"].tolist()):
                z["feld"] = rueck.get(zu)
            try:
                n, hinweise = F.import_uebernehmen(a, v, jahre_zuordnung=[int(j) if j else None for j in jahre_zu],
                                                   nutzer=U._nutzer_name(), rolle=U._rolle_text())
                if n:
                    U._geaendert()
                st.success(f"{n} Wert(e) übernommen (Herkunft: Dokument „{v['datei']}“).")
                for h in hinweise:
                    st.warning(h)
                U._ss()[S + "fin_vorschau"] = None
            except (F.FinanzFehler, W.WertFehler) as e:
                U._fehler(e)


def _jahr_editor(a, js):
    darf = _darf()
    with st.expander("✍ Werte eines Geschäftsjahres eintragen oder korrigieren"):
        c1, c2 = st.columns(2)
        jahr = c1.number_input("Geschäftsjahr", 1990, 2100, value=js[-1] if js else None, step=1, key=S + "fin_ej")
        gruppe = c2.selectbox("Gruppe", F.GRUPPEN, key=S + "fin_eg",
                              help="Betrieb = Zeiterfassung, Vertrieb, Personal – Grundlage der Handwerkskennzahlen.")
        if not jahr:
            st.caption("Bitte ein Geschäftsjahr wählen.")
            return
        jahr = int(jahr)
        felder = [k for k, (_, g) in F.FELDER.items() if g == gruppe]
        zeilen = []
        for k in felder:
            wo = F.jahr_wo(a, jahr, k)
            zeilen.append({"Feld": k, "Position": F.FELDER[k][0],
                           "Wert": W.zahl(wo) if wo and wo["status"] == "erfasst" else None,
                           "Status": STATUS_WAHL[wo["status"]] if wo else STATUS_WAHL["erfasst"],
                           "Herkunft": W.HERKUNFT[wo["herkunft"]] if wo else W.HERKUNFT["dokument"],
                           "Beleg / Begründung": (wo.get("beleg") if wo and wo["status"] == "erfasst"
                                                  else (wo or {}).get("begruendung", "")) or ""})
        with st.form(f"{S}fin_ed_{jahr}_{gruppe}_{U._token()}"):
            ed = st.data_editor(pd.DataFrame(zeilen), hide_index=True, width="stretch", key=S + "fin_ed_tab",
                                disabled=["Feld", "Position"] if darf else True, column_order=[
                                    "Position", "Wert", "Status", "Herkunft", "Beleg / Begründung"],
                                column_config={
                                    "Wert": st.column_config.NumberColumn(format="%.2f"),
                                    "Status": st.column_config.SelectboxColumn(options=list(STATUS_WAHL.values()),
                                                                               required=True),
                                    "Herkunft": st.column_config.SelectboxColumn(options=list(W.HERKUNFT.values()),
                                                                                 required=True)})
            if st.form_submit_button("💾 Übernehmen", disabled=not darf, type="primary"):
                _jahr_anwenden(a, jahr, ed)


def _jahr_anwenden(a, jahr, ed):
    status_rueck = {v: k for k, v in STATUS_WAHL.items()}
    herk_rueck = {v: k for k, v in W.HERKUNFT.items()}
    n, fehler = 0, []
    for z in ed.to_dict("records"):
        feld, x = z["Feld"], z["Wert"]
        x = None if x is None or pd.isna(x) else float(x)
        stat = status_rueck.get(z["Status"], "erfasst")
        zusatz = str(z["Beleg / Begründung"] or "").strip()
        alt = F.jahr_wo(a, jahr, feld)
        try:
            if stat == "erfasst" and x is None:
                wo = None                                      # leer = Wert entfernen
            elif stat == "erfasst":
                alt_begr = alt.get("begruendung", "") if alt and alt.get("status") == "erfasst" else ""
                wo = W.wert(x, herkunft=herk_rueck.get(z["Herkunft"], "dokument"), beleg=zusatz, begruendung=alt_begr,
                            sicherheit=(alt or {}).get("sicherheit", "mittel"), von=U._nutzer_name())
            else:
                wo = W.wert(status=stat, herkunft=herk_rueck.get(z["Herkunft"], "dokument"), begruendung=zusatz,
                            von=U._nutzer_name())
            if wo is None and alt is None:
                continue
            n += F.jahr_wert_setzen(a, jahr, feld, wo, nutzer=U._nutzer_name(), rolle=U._rolle_text())
        except (W.WertFehler, F.FinanzFehler) as e:
            fehler.append(f"{F.FELDER[feld][0]}: {e}")
    if n:
        U._geaendert()
        st.success(f"{n} Wert(e) geändert.")
    elif not fehler:
        st.info("Keine Änderungen.")
    for f in fehler:
        st.error(f)


# ---------------------------------------------------------------- BWA

def _bwa(a):
    darf = _darf()
    erg = F.bwa_auswertung(a, 12)
    ms = F.bwa_monate(a)
    U._raster([
        U._karte("Erfasste Monate", len(ms), f"lückenlos bis zuletzt: {erg['lueckenlos']}" +
                 (f" · {ms[0]} bis {ms[-1]}" if ms else ""), "ok" if erg["lueckenlos"] >= 36 else "warn"),
        U._karte("Liquiditätstief (12 M.)", zahl_text(erg["tief"][1]) if erg["tief"] else "—",
                 erg["tief"][0] if erg["tief"] else "Kontostand nicht erfasst",
                 "warn" if erg["negativ"] else ""),
        U._karte("Monate mit negativem Stand", len(erg["negativ"]), ", ".join(erg["negativ"]) or "keine",
                 "warn" if erg["negativ"] else "ok"),
        U._karte("Saisonaler Liquiditätsabschlag", zahl_text(erg["liquiditaets_abschlag"]),
                 "Ø Monatsendstand − Minimum (12 Monate)"),
    ])
    if erg["saison"]:
        st.markdown("**Saisonverlauf Umsatz** (Monat ÷ Ø aller erfassten Monate)")
        st.bar_chart(pd.DataFrame({"Faktor": [erg["saison"].get(m) for m in range(1, 13)]},
                                  index=[f"{m:02d}" for m in range(1, 13)]))
    if erg["kontostand"]:
        st.markdown("**Liquidität Monatsende** (letzte 12 Monate)")
        st.line_chart(pd.DataFrame({"Kontostand": list(erg["kontostand"].values())}, index=list(erg["kontostand"])))
    with st.expander("📥 BWA importieren (Excel/CSV)", expanded=not ms):
        st.caption("Monate als Spalten (z. B. „01/2024“, „Jan 2024“) und Positionen als Zeilen – oder umgekehrt. "
                   "Erkannt werden: " + ", ".join(F.BWA_FELDER.values()) + ". Vorhandene Monatswerte anderer "
                   "Positionen bleiben erhalten.")
        up = st.file_uploader("BWA-Datei", type=["xlsx", "xls", "csv"], key=f"{S}bwa_up_{U._token()}")
        if st.button("Erkennen", key=S + "bwa_erkennen", disabled=not (up and darf)):
            try:
                U._ss()[S + "bwa_vorschau"] = dict(F.bwa_import_erkennen(up.name, up.getvalue()), datei=up.name)
            except F.FinanzFehler as e:
                U._ss()[S + "bwa_vorschau"] = None
                U._fehler(e)
        v = U._ss().get(S + "bwa_vorschau")
        if v:
            st.dataframe(pd.DataFrame(v["monate"]).T.rename(columns=F.BWA_FELDER), width="stretch")
            for h in v["hinweise"][:10]:
                st.caption("ℹ️ " + h)
            if v["nicht_zugeordnet"]:
                st.caption("Nicht zugeordnet: " + ", ".join(v["nicht_zugeordnet"]))
            if st.button("✅ Übernehmen", key=S + "bwa_uebernehmen", type="primary", disabled=not darf):
                n = 0
                for m, werte in v["monate"].items():
                    alt = (F.finanzen(a)["bwa"].get(m) or {}).get("werte", {})
                    n += F.bwa_setzen(a, m, {**alt, **werte}, herkunft="dokument", beleg=v["datei"],
                                      nutzer=U._nutzer_name(), rolle=U._rolle_text())
                if n:
                    U._geaendert()
                st.success(f"{n} Monat(e) übernommen.")
                U._ss()[S + "bwa_vorschau"] = None
    with st.expander("✍ Monatswerte bearbeiten"):
        st.caption("Neue Zeile = neuer Monat (JJJJ-MM). Zeile löschen = Monat entfernen. Leere Zelle = Wert nicht "
                   "vorhanden.")
        zeilen = []
        for m in ms:
            e = F.finanzen(a)["bwa"][m]
            zeilen.append({"Monat": m, **{lab: e["werte"].get(k) for k, lab in F.BWA_FELDER.items()},
                           "Herkunft": W.HERKUNFT.get(e["herkunft"], ""), "Beleg": e.get("beleg", "")})
        df = pd.DataFrame(zeilen, columns=["Monat", *F.BWA_FELDER.values(), "Herkunft", "Beleg"])
        with st.form(f"{S}bwa_ed_{U._token()}"):
            ed = st.data_editor(df, hide_index=True, num_rows="dynamic", width="stretch", key=S + "bwa_ed_tab",
                                disabled=not darf, column_config={
                                    "Monat": st.column_config.TextColumn(required=True),
                                    "Herkunft": st.column_config.SelectboxColumn(options=list(W.HERKUNFT.values())),
                                    **{lab: st.column_config.NumberColumn(format="%.2f") for lab in F.BWA_FELDER.values()}})
            if st.form_submit_button("💾 Übernehmen", disabled=not darf, type="primary"):
                _bwa_anwenden(a, ed, ms)


def _bwa_anwenden(a, ed, vorher):
    herk_rueck = {v: k for k, v in W.HERKUNFT.items()}
    n, fehler, gesehen = 0, [], set()
    for z in ed.to_dict("records"):
        m = F.monat_parse(z.get("Monat"))
        if not m:
            if str(z.get("Monat") or "").strip():
                fehler.append(f"Monat „{z.get('Monat')}“ nicht erkannt (Format JJJJ-MM).")
            continue
        gesehen.add(m)
        werte = {k: z.get(lab) for k, lab in F.BWA_FELDER.items()
                 if z.get(lab) is not None and not pd.isna(z.get(lab))}
        try:
            n += F.bwa_setzen(a, m, werte, herkunft=herk_rueck.get(z.get("Herkunft"), "dokument"),
                              beleg=str(z.get("Beleg") or ""), nutzer=U._nutzer_name(), rolle=U._rolle_text())
        except F.FinanzFehler as e:
            fehler.append(str(e))
    for m in set(vorher) - gesehen:
        n += F.bwa_setzen(a, m, {}, nutzer=U._nutzer_name(), rolle=U._rolle_text())
    if n:
        U._geaendert()
        st.success(f"{n} Monat(e) geändert.")
    for f in fehler:
        st.error(f)


# ---------------------------------------------------------------- Finanzierung

def _finanzierung(a):
    sd = KZ.schuldendienst(a)
    fz = F.finanzierung(a, KZ.stichtag(a))
    d, le, kk, gd = fz["darlehen"], fz["leasing"], fz["kontokorrent"], fz["gesellschafterdarlehen"]
    U._raster([
        U._karte("Darlehen Restschuld", zahl_text(d["restschuld"]) if d else "—",
                 f"{d['anzahl']} Darlehen · Kapitaldienst {zahl_text(d['kapitaldienst_pa'])} p. a." if d else "FIN-05 offen"),
        U._karte("Fällig in 12 / 24 / 36 Monaten",
                 " / ".join(zahl_text(d["faellig_bis"][h]) for h in (12, 24, 36)) if d else "—",
                 "Restschuld mit Laufzeitende im Zeitraum"),
        U._karte("Change of Control", d["change_of_control"] if d else "—",
                 "Darlehen mit Kündigungsrecht bei Eigentümerwechsel", "warn" if d and d["change_of_control"] else ""),
        U._karte("Leasing p. a.", zahl_text(le["rate_pa"]) if le else "—",
                 f"{le['anzahl']} Verträge · Restwerte {zahl_text(le['restwerte'])}" if le else "FIN-06 offen"),
        U._karte("Kontokorrent", zahl_text(kk["linie"]) if kk else "—",
                 f"max. Ausnutzung {zahl_text(kk['ausnutzung_max'])}" if kk else "FIN-07 offen"),
        U._karte("Gesellschafterdarlehen", zahl_text((gd["mit_rangruecktritt"] + gd["ohne_rangruecktritt"])) if gd else "—",
                 f"davon mit Rangrücktritt {zahl_text(gd['mit_rangruecktritt'])}" if gd else "FIN-08 offen"),
        U._karte("Nettofinanzverschuldung", zahl_text(sd["nfv"]) if sd else "—",
                 (f"{zahl_text(sd['nfv_x_ebitda'], 'x EBITDA', 1)} · {sd['jahr']}" if sd and sd["nfv_x_ebitda"] is not None
                  else "Bankverbindlichkeiten − liquide Mittel")),
        U._karte("Kapitaldienstdeckung", zahl_text(sd["kd_deckung"], "x", 2) if sd else "—",
                 "EBITDA ÷ (Zins + Tilgung + Leasing)"),
    ])
    for h in fz["hinweise"] + ((sd or {}).get("fehlt") or []):
        st.caption("ℹ️ " + h)
    st.caption("Laufzeit bis als JJJJ-MM oder TT.MM.JJJJ. „Change of Control“ und „Rangrücktritt“: ja/nein.")
    U._fragen_formular(a, [K.fragen_nach_id()[f] for f in ("FIN-05", "FIN-06", "FIN-07", "FIN-08", "FIN-09")],
                       "fin_fz", pflicht_stufe=4)


# ---------------------------------------------------------------- Kennzahlen

def _kennzahlen(a):
    u = KZ.uebersicht(a, U._profil())
    if not u["jahre"]:
        st.info("Noch keine Jahreswerte – erst Jahresabschlüsse importieren oder eintragen.")
        return
    gruppe = st.selectbox("Gruppe", KZ.GRUPPEN, key=S + "kz_gruppe")
    js, last = u["jahre"], u["jahre"][-1]
    zeilen = []
    for k, (lab, einheit, gr, formel, _) in KZ.KENNZAHLEN.items():
        if gr != gruppe:
            continue
        z = {"Kennzahl": lab}
        for j in js:
            z[str(j)] = zahl_text(u["werte"][j][k]["wert"], einheit)
        vg = u["vergleich"][k]
        z["Δ Vorjahr"] = zahl_text(vg["delta"], einheit if einheit != "%" else "Pp.")
        z["Ø3J" + (" (gew.)" if u["gewichtet"] else "")] = zahl_text(vg["d3j"], einheit)
        z["Formel"] = formel
        info = u["werte"][last][k]
        z[f"Hinweis {last}"] = ("fehlt: " + ", ".join(info["fehlt"])) if info["fehlt"] else "; ".join(info["hinweis"])
        zeilen.append(z)
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    st.caption("Keine Einstufung als „gut“ oder „branchenüblich“: Dafür fehlen Vergleichsdaten mit Quelle "
               "(Verbundprofil). Ø3J nur, wenn alle drei Jahre vorliegen. Gesamtleistung = Umsatz + "
               "Bestandsveränderung (+ aktivierte Eigenleistungen, falls ausgewiesen).")


# ---------------------------------------------------------------- Working Capital und Liquiditaet

def _wc(a):
    lw = KZ.liquiditaetswarnung(a)
    if lw["status"] == "ja":
        st.warning(f"⚠️ **Profitabel, aber illiquide ({lw['jahr']})**: " + "; ".join(lw["gruende"]))
    elif lw["status"] == "nein":
        st.success("Kein Hinweis auf „profitabel, aber illiquide“" + (f" ({lw['jahr']})." if lw["jahr"] else "."))
    else:
        st.info("„Profitabel, aber illiquide“ nicht prüfbar.")
    if lw["fehlt"]:
        st.caption("Nicht geprüft, weil es fehlt: " + "; ".join(lw["fehlt"]))
    wachstum = st.number_input("Geplanter Umsatzzuwachs in € (für den Working-Capital-Mehrbedarf)", 0.0,
                               value=None, step=50_000.0, key=S + "wc_wachstum")
    wc = KZ.working_capital(a, wachstum=wachstum)
    if not wc:
        st.info("Noch keine Jahreswerte erfasst.")
        return
    U._raster([
        U._karte(f"Working Capital {wc['jahr']}", zahl_text(wc["nwc"]),
                 "Vorräte + Ford. aLuL + nicht abgerechnet − Verb. aLuL − Anzahlungen"),
        U._karte("WC in % vom Umsatz", zahl_text(wc["quote"], "%", 1)),
        U._karte("DSO / DIO / DPO", " / ".join(zahl_text(wc[k], "", 0) for k in ("dso", "dio", "dpo")), "Tage"),
        U._karte("Cash Conversion Cycle", zahl_text(wc["ccc"], "Tage", 0), "DSO + DIO − DPO"),
        U._karte("Saisonaler Mehrbedarf", zahl_text(wc["saison_abschlag"]), "aus BWA-Kontoständen (12 Monate)"),
        U._karte("Mehrbedarf bei Wachstum", zahl_text(wc["wachstum_bedarf"]), "WC-Quote × Umsatzzuwachs"),
    ])
    for h in wc["fehlt"]:
        st.caption("fehlt: " + h)
    for h in wc["hinweis"]:
        st.caption("ℹ️ " + h)
    with st.expander("Angaben zu Lager und Working Capital (WC-01 … WC-06)"):
        U._fragen_formular(a, [f for f in K.fragen_fuer(stufe=4) if f["id"].startswith("WC-")], "fin_wc",
                           pflicht_stufe=4)


# ---------------------------------------------------------------- Pruefregeln

def _regeln(a, stufe=4):
    regeln_anzeigen(a, stufe)


def regeln_anzeigen(a, stufe):
    """Treffer der Pruefregeln einer Stufe (4: W-10 … W-14, W-16; 5: W-01 … W-08, W-15) mit Rueckfrage-Knopf."""
    darf = _darf()
    st.caption("Die Regeln vergleichen Angaben aus verschiedenen Quellen. Ein Treffer ist ein Hinweis, kein Urteil – "
               "er wird über eine Rückfrage geklärt. Werte werden nie automatisch geändert.")
    alle = R.pruefen(a)
    nur = (lambda x: R.STUFE[x[:4]] == stufe)
    erg = {"treffer": [t for t in alle["treffer"] if R.STUFE[t["regel"]] == stufe],
           "ok": [x for x in alle["ok"] if nur(x)], "nicht_pruefbar": [x for x in alle["nicht_pruefbar"] if nur(x)]}
    mit_rf = {r.get("regel") for r in a["rueckfragen"] if r.get("regel")}
    if not erg["treffer"]:
        st.success("Keine Treffer.")
    for i, t in enumerate(erg["treffer"]):
        with st.container(border=True):
            st.markdown(f"**{t['regel']}** · {html.escape(R.REGELN[t['regel']])}  \n{html.escape(t['text'])}")
            if t["regel"] in mit_rf:
                st.caption("✅ Rückfrage zu dieser Regel ist angelegt (Bereich Rückfragen).")
            else:
                st.caption("Vorschlag Rückfrage: " + t["rueckfrage"])
                if st.button("Rückfrage anlegen", key=f"{S}rg_{t['regel']}_{i}", disabled=not darf):
                    P.rueckfrage_anlegen(a, t["rueckfrage"], an=t["an"], regel=t["regel"],  # an=intern bei W-08
                                         nutzer=U._nutzer_name(), rolle=U._rolle_text())
                    U._geaendert()
                    st.rerun()
    if erg["ok"]:
        st.caption("Ohne Befund: " + " · ".join(erg["ok"]))
    for x in erg["nicht_pruefbar"]:
        st.caption("Nicht prüfbar – " + x)


# ---------------------------------------------------------------- Detailpruefung Stufe 4

def detailpruefung(a):
    st.markdown("##### Detailprüfung (Stufe 4)")
    st.caption("Alle Fragen der Stufe 4 nach Modul. \\* = Pflicht für die Freigabe von Stufe 4. Strukturierte "
               "Werkzeuge für Inhaberabhängigkeit, Personal, Kunden und Projekte folgen in Etappe 3 – bis dahin "
               "werden die Angaben hier erfasst.")
    cl = P.cluster_der_akte(a)
    fragen = K.fragen_fuer(stufe=4, cluster=cl)
    module = sorted({f["modul"] for f in fragen})
    offen = {}
    for f in P.offene_pflichtfragen(a, 4):
        offen[f["modul"]] = offen.get(f["modul"], 0) + 1
    modul = st.selectbox("Modul", module, key=S + "s4_modul",
                         format_func=lambda m: f"{m} – {offen[m]} Pflicht offen" if offen.get(m) else f"{m} ✓")
    U._fragen_formular(a, [f for f in fragen if f["modul"] == modul], "s4_" + modul, pflicht_stufe=4)
