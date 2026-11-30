"""ASIO Etappe 5 - Selbsttest, Agentenstatus, Wochen- und Monatsbericht.

Selbsttest (bei jedem Wochenlauf und im Dashboard): Hash-Ketten aller ASIO-Logs, Herzschlag des 15-Minuten-Dienstes,
Lebenszyklus aktuell, Register gueltig, Rekonstruktion ladbar. Der Agent gilt nur als "aktiv", wenn seine Ausfuehrung
nachgewiesen ist (Herzschlag juenger als erlaubt) - sonst "gestoert" bzw. "keine Daten".

Berichte (Workflow signal-intelligence.yml, sonntags):
  Wochenbericht   jede Woche per Mail (Text + HTML): Signale der Woche, Ergebnisse, Statuswechsel, Challenger,
                  Warnungen, Selbsttest.
  Monatsbericht   einmal je Monat (erster Lauf im neuen Monat) als PDF-Anhang: Vormonat vollstaendig, Muster,
                  Lebenszyklus, Optimierung, Qualitaet im Zeitverlauf.
Doppelversand verhindert state/ti/asio_berichte.json. Alle Zahlen beschreibend, simuliert, ohne Kosten.
"""
import datetime
import io
import json

import ti_asio as ASIO
import ti_asio_analyse as X
import ti_asio_challenger as CC
import ti_asio_lebenszyklus as LZ
import ti_signale as SIG

BERICHTE = "state/ti/asio_berichte.json"
TRIGGER = "state/ti/trigger.json"
HERZ_MAX_MIN_WERKTAG = 60          # 15-min-Dienst: Herzschlag werktags 6-21 Uhr UTC hoechstens 60 Minuten alt
HERZ_MAX_STD_SONST = 72


# ---------------------------------------------------------------------------------------------------- Status
def _iso(x):
    try:
        t = datetime.datetime.fromisoformat(str(x))
        return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def selbsttest(lesen, jetzt, rekon=None):
    """lesen(pfad, default) -> Liste [(pruefung, ok|None, text)]. None = nicht pruefbar (z. B. noch keine Daten)."""
    aus = []
    for name, pfad in (("Signal-Log", ASIO.PFAD), ("Änderungslog Lebenszyklus", LZ.LOG_PFAD),
                       ("Optimierungslog", CC.OPT_LOG)):
        d = lesen(pfad, None)
        if not d or not d.get("eintraege"):
            aus.append((name, None, "noch keine Einträge"))
            continue
        ok, nr = SIG.kette_pruefen(d)
        aus.append((name, ok, f"{len(d['eintraege'])} Einträge, Hash-Kette " + ("unverändert" if ok else
                                                                                 f"ab Eintrag {nr} verändert")))
    herz = ((lesen(TRIGGER, {}) or {}).get("asio") or {})
    t = _iso(herz.get("zeit"))
    if not t:
        aus.append(("Herzschlag 15-Minuten-Dienst", None, "noch kein Lauf nachgewiesen"))
    else:
        alter = (jetzt - t).total_seconds() / 60
        werktag = jetzt.weekday() < 5 and 6 <= jetzt.hour <= 21
        grenze = HERZ_MAX_MIN_WERKTAG if werktag else HERZ_MAX_STD_SONST * 60
        ok = alter <= grenze and not herz.get("fehler")
        aus.append(("Herzschlag 15-Minuten-Dienst", ok,
                    f"letzter Lauf vor {alter:.0f} min" + (f", Fehler: {herz['fehler']}" if herz.get("fehler") else "")))
    lz = lesen(LZ.PFAD, None)
    t = _iso((lz or {}).get("stand"))
    aus.append(("Lebenszyklus", None if not t else (jetzt - t).total_seconds() < 4 * 86400,
                "noch nicht angelegt" if not t else f"Stand {t:%d.%m.%Y %H:%M}, {len((lz or {}).get('muster') or {})} "
                                                    "Muster"))
    reg = lesen(CC.REGISTER, None)
    if reg:
        ok = bool((reg.get("aktiv") or {}).get("id")) and isinstance(reg.get("kandidaten"), dict)
        aus.append(("Register Champion/Challenger", ok, f"aktiv: {(reg.get('aktiv') or {}).get('id')}, getestet "
                                                        f"{len(reg.get('getestet') or [])} von {len(CC.raum())}"))
    else:
        aus.append(("Register Champion/Challenger", None, "noch kein Wochenlauf"))
    rk = rekon if rekon is not None else ASIO.rekonstruktion_laden()
    aus.append(("Rekonstruktion", bool(rk and rk.get("faelle")), f"{len((rk or {}).get('faelle') or [])} Fälle"))
    return aus


def agent_status(test):
    """'aktiv' nur, wenn die Ausfuehrung nachgewiesen ist und keine Pruefung fehlschlaegt."""
    herz = next((ok for n, ok, _ in test if n.startswith("Herzschlag")), None)
    if any(ok is False for _, ok, _ in test):
        return "gestört"
    if herz is None:
        return "noch nicht nachgewiesen"
    return "aktiv"


def naechste_laeufe(jetzt):
    """Naechster 15-Minuten-Lauf (werktags 5-21 Uhr UTC) und naechster Wochenlauf (So 02:41 UTC) - geplant."""
    t = jetzt.replace(second=0, microsecond=0) + datetime.timedelta(minutes=15 - jetzt.minute % 15)
    while not (t.weekday() < 5 and 5 <= t.hour <= 21):
        t = (t + datetime.timedelta(hours=1)).replace(minute=0)
    w = jetzt.replace(hour=2, minute=41, second=0, microsecond=0) + datetime.timedelta(days=(6 - jetzt.weekday()) % 7)
    if w <= jetzt:
        w += datetime.timedelta(days=7)
    return t, w


# ---------------------------------------------------------------------------------------------------- Kennzahlen
def live_kennzahlen(log, von=None, bis=None):
    """Live registrierte Signale im Zeitraum [von, bis) nach Erkennungszeit."""
    st = ASIO.stand(log)
    sig = []
    for s in st.values():
        t = _iso(s["signal"].get("erkannt"))
        if t and (von is None or t >= von) and (bis is None or t < bis):
            sig.append(s)
    ende = [s for s in sig if s["ende"]]
    netto = [s["ende"].get("netto") for s in ende if s["ende"].get("netto") is not None]
    kl = {k: sum(1 for s in ende if s["ende"].get("klasse") == k) for k in ASIO.KLASSEN}
    gew, verl = [x for x in netto if x > 0], [x for x in netto if x < 0]
    staerke = [s["signal"].get("staerke") for s in sig if s["signal"].get("staerke") is not None]
    return {"registriert": len(sig), "ausgegeben": sum(1 for s in sig if s["signal"].get("status") == "ausgegeben"),
            "gefiltert": sum(1 for s in sig if s["signal"].get("status") == "gefiltert"),
            "offen": sum(1 for s in sig if not s["ende"]), "abgeschlossen": len(ende), "klassen": kl,
            "quote": kl["erfolgreich"] / len(netto) if netto else None,
            "mittel": sum(netto) / len(netto) if netto else None,
            "pf": sum(gew) / -sum(verl) if verl else None,
            "staerke": sum(staerke) / len(staerke) if staerke else None,
            "je_muster": _je_muster(ende)}


def _je_muster(ende):
    g = {}
    for s in ende:
        d = s["signal"]
        g.setdefault(LZ.schluessel(d["index"], d["ebene"], d["richtung"]), []).append(s["ende"].get("netto") or 0)
    return {k: {"n": len(v), "mittel": sum(v) / len(v)} for k, v in g.items()}


def log_im_zeitraum(log, von, bis):
    aus = []
    for e in (log or {}).get("eintraege") or []:
        t = _iso((e.get("daten") or {}).get("zeit") or e.get("zeit"))
        if t and von <= t < bis:
            aus.append(e)
    return aus


# ---------------------------------------------------------------------------------------------------- Berichte
def _p(x, n=3):
    return "–" if x is None else f"{x * 100:+.{n}f} %".replace(".", ",")


def _q(x):
    return "–" if x is None else f"{round(x * 100)} %"


def _pf(x):
    return "–" if x is None else f"{x:.2f}".replace(".", ",")


def _name(k):
    import ti_intraday as I
    import ti_trigger as TR
    sym, eb, r = LZ._teile(k)
    return f"{I.INDIZES.get(sym, {}).get('name', sym)} · {TR.EBENE_NAME.get(eb, eb)} · {r.upper()}"


def inhalt(lesen, jetzt, von, bis, rekon=None):
    """Gemeinsamer Inhalt fuer Wochen- und Monatsbericht -> dict"""
    log = lesen(ASIO.PFAD, SIG.leer())
    lz = lesen(LZ.PFAD, None) or {}
    reg = lesen(CC.REGISTER, None) or CC.leeres_register()
    rk = rekon if rekon is not None else (ASIO.rekonstruktion_laden() or {})
    faelle = X.faelle_sammeln(rk, log)
    ub = X.ueberblick(faelle) if faelle else {"staerkste": [], "schwaechste": [], "fehlsignale": [], "drift": []}
    test = selbsttest(lesen, jetzt, rk)
    return {"von": von, "bis": bis, "live": live_kennzahlen(log, von, bis), "gesamt": live_kennzahlen(log),
            "lz_aenderungen": log_im_zeitraum(lesen(LZ.LOG_PFAD, None), von, bis),
            "opt": log_im_zeitraum(lesen(CC.OPT_LOG, None), von, bis), "lz": lz, "reg": reg, "ub": ub,
            "test": test, "status": agent_status(test), "rekon_n": len(faelle),
            "jahre": X.jahresverlauf(faelle) if faelle else []}


def text_bericht(d, titel):
    lv, g = d["live"], d["gesamt"]
    z = [f"{titel} ({d['von']:%d.%m.%Y} – {(d['bis'] - datetime.timedelta(seconds=1)):%d.%m.%Y})",
         f"Agentenstatus: {d['status']}", "",
         "SIGNALE IM ZEITRAUM (live registriert)",
         f"- registriert {lv['registriert']}, davon per Mail {lv['ausgegeben']}, gefiltert {lv['gefiltert']}, "
         f"noch offen {lv['offen']}",
         f"- abgeschlossen {lv['abgeschlossen']}: " + ", ".join(f"{k} {v}" for k, v in lv["klassen"].items() if v)
         if lv["abgeschlossen"] else "- noch keine abgeschlossenen Signale",
         f"- Trefferquote {_q(lv['quote'])}, Ø je Signal {_p(lv['mittel'])}, Profit Factor {_pf(lv['pf'])}",
         f"- seit Start insgesamt: {g['registriert']} Signale, {g['abgeschlossen']} abgeschlossen, Trefferquote "
         f"{_q(g['quote'])}, Ø {_p(g['mittel'])}", ""]
    if lv["je_muster"]:
        z.append("ERGEBNIS JE MUSTER (Zeitraum)")
        for k, v in sorted(lv["je_muster"].items(), key=lambda kv: -kv[1]["mittel"]):
            z.append(f"- {_name(k)}: {v['n']} Signale, Ø {_p(v['mittel'])}")
        z.append("")
    z.append("LEBENSZYKLUS")
    mu = (d["lz"] or {}).get("muster") or {}
    gesp = [k for k, v in mu.items() if v["status"] == "gesperrt"]
    ein = [k for k, v in mu.items() if v.get("nur_mit_trend")]
    z.append(f"- gesperrt: {', '.join(_name(k) for k in gesp) or 'keine'}")
    z.append(f"- nur mit dem Trend: {', '.join(_name(k) for k in ein) or 'keine'}")
    for e in d["lz_aenderungen"]:
        dd = e["daten"]
        z.append(f"- {e['art']}: {_name(e['signal_id'])} {dd.get('von') or '–'} → {dd.get('zu') or dd.get('status') or '–'}"
                 + (f" ({dd.get('grund')})" if dd.get("grund") else ""))
    vor = (d["lz"] or {}).get("vorschlaege") or {}
    if vor:
        z.append(f"- FREIGABE NÖTIG: {', '.join(_name(k) for k in vor)}")
    z += ["", "OPTIMIERUNG (Champion/Challenger)", f"- aktiv: {(d['reg'].get('aktiv') or {}).get('text') or 'Standard'}"]
    for e in d["opt"]:
        dd = e["daten"]
        z.append(f"- {e['art']}: {(dd.get('variante') or {}).get('text') or e['signal_id']} → "
                 f"{dd.get('status') or dd.get('grund') or dd.get('zu') or ''}")
    frei = [k for k in (d["reg"].get("kandidaten") or {}).values() if k["status"] == "freigabefähig"]
    if frei:
        z.append(f"- FREIGABEFÄHIG: {', '.join(k['text'] for k in frei)}")
    ub = d["ub"]
    z += ["", "MUSTER-QUALITÄT (alle bewerteten Trigger, unabhängige Fälle)",
          f"- belegt im Plus: {', '.join(_name('|'.join(x['gruppe'][:3])) for x in ub['staerkste'][:3]) or 'keine'}",
          f"- belegt im Minus: {', '.join(_name('|'.join(x['gruppe'][:3])) for x in ub['schwaechste'][:3]) or 'keine'}",
          f"- Qualität verändert: {len(ub['drift'])} Muster", "", "SELBSTTEST"]
    z += [f"- {'✓' if ok else '✗' if ok is False else '·'} {n}: {t}" for n, ok, t in d["test"]]
    z += ["", "Alle Zahlen beschreibend und simuliert, ohne Kosten. Keine Anlageberatung, es werden keine Orders "
              "ausgeführt."]
    return "\n".join(z)


def html_bericht(text):
    import html as H
    zeilen = []
    for z in text.split("\n"):
        if z and z.upper() == z and not z.startswith("-"):
            zeilen.append(f"<h3 style='margin:14px 0 4px 0;color:#1e293b'>{H.escape(z.title())}</h3>")
        elif z.startswith("- "):
            farbe = "#b91c1c" if ("✗" in z or "FREIGABE" in z or "gestört" in z) else "#0f172a"
            zeilen.append(f"<div style='color:{farbe};margin-left:8px'>• {H.escape(z[2:])}</div>")
        elif z:
            zeilen.append(f"<div><b>{H.escape(z)}</b></div>")
    return ("<div style='font-family:Arial,sans-serif;font-size:14px;max-width:680px'>" + "".join(zeilen)
            + "</div>")


def pdf_bericht(d, titel):
    """Monatsbericht als A4-PDF: Textseiten + Qualitaet im Zeitverlauf. -> bytes oder None"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages
    except ImportError:
        return None
    import textwrap
    text = text_bericht(d, titel)
    buf = io.BytesIO()
    with PdfPages(buf, metadata={"Title": titel, "Creator": "ASIO"}) as pdf:
        zeilen = []
        for z in text.split("\n"):
            zeilen += textwrap.wrap(z, 105) or [""]
        for i in range(0, len(zeilen), 62):
            fig = plt.figure(figsize=(8.27, 11.69))
            if i == 0:
                fig.text(0.06, 0.965, titel, fontsize=16, weight="bold", color="#1e3a8a", va="top")
            y = 0.93 if i == 0 else 0.96
            for z in zeilen[i:i + 62]:
                fett = bool(z) and z.upper() == z and not z.startswith("-")
                fig.text(0.06, y, z, fontsize=8.6, weight="bold" if fett else "normal",
                         color="#b91c1c" if "✗" in z or "FREIGABE" in z else "#0f172a", va="top", family="DejaVu Sans")
                y -= 0.0143
            fig.text(0.94, 0.02, f"Seite {i // 62 + 1}", fontsize=7, ha="right", color="#64748b")
            pdf.savefig(fig)
            plt.close(fig)
        jv = [j for j in d.get("jahre") or [] if j.get("mittel") is not None]
        if jv:
            fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.27, 11.69))
            a1.bar([j["jahr"] for j in jv], [j["mittel"] * 100 for j in jv],
                   color=["#16a34a" if j["mittel"] > 0 else "#dc2626" for j in jv])
            a1.set_title("Ø Ergebnis je Signal und Jahr (alle Muster, unabhängige Fälle, %)", fontsize=10)
            a1.tick_params(axis="x", labelrotation=60, labelsize=7)
            a2.plot([j["jahr"] for j in jv], [(j["quote"] or 0) * 100 for j in jv], marker="o", color="#4f46e5")
            a2.set_title("Trefferquote je Jahr (%)", fontsize=10)
            a2.tick_params(axis="x", labelrotation=60, labelsize=7)
            a2.set_ylim(0, 100)
            fig.tight_layout()
            pdf.savefig(fig)
            plt.close(fig)
    return buf.getvalue()


def faellig(berichte, jetzt):
    """-> (woche_faellig, monat_faellig, vormonat (erster, erster_naechster))"""
    b = berichte or {}
    woche = b.get("woche") != jetzt.strftime("%G-W%V")
    erster = jetzt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    vor = (erster - datetime.timedelta(days=1)).replace(day=1)
    monat = b.get("monat") != vor.strftime("%Y-%m")
    return woche, monat, (vor, erster)


def berichte_senden(sp, jetzt, sende, rekon=None):
    """Wochenbericht (jede Woche) und Monatsbericht (PDF, einmal je Monat) - ohne Doppelversand.
    sende(betreff, text, html, pdf, pdf_name) -> bool"""
    b = sp.lesen(BERICHTE, {}) or {}
    woche, monat, (vm_von, vm_bis) = faellig(b, jetzt)
    neu = dict(b)
    if woche:
        von = jetzt - datetime.timedelta(days=7)
        d = inhalt(sp.lesen, jetzt, von, jetzt, rekon)
        t = text_bericht(d, "ASIO-Wochenbericht")
        if sende(f"[ASIO] Wochenbericht · {d['live']['registriert']} Signale · Agent {d['status']}", t,
                 html_bericht(t), None, None):
            neu["woche"] = jetzt.strftime("%G-W%V")
    if monat:
        d = inhalt(sp.lesen, jetzt, vm_von, vm_bis, rekon)
        titel = f"ASIO-Monatsbericht {vm_von:%m/%Y}"
        t = text_bericht(d, titel)
        if sende(f"[ASIO] Monatsbericht {vm_von:%m/%Y} (PDF)", t, html_bericht(t), pdf_bericht(d, titel),
                 f"ASIO_Monatsbericht_{vm_von:%Y-%m}.pdf"):
            neu["monat"] = vm_von.strftime("%Y-%m")
    if neu != b:
        sp.aktualisieren(BERICHTE, lambda _: neu, {}, "ASIO-Berichte")
    return neu


def json_sicher(x):
    return json.loads(json.dumps(x, default=str))
