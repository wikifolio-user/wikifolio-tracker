"""Trading Intelligence - E-Mail-Benachrichtigung (SMTP, z. B. Gmail) mit Chart-Bild, Duplikatsperre und Verlauf.

Zugang NUR ueber Umgebungsvariablen (im Workflow aus GitHub-Secrets): SMTP_USER, SMTP_PASSWORD (bei Gmail ein
App-Passwort), MAIL_TO (Empfaenger, Standard = SMTP_USER), optional SMTP_HOST (Standard smtp.gmail.com) und
SMTP_PORT (Standard 465, SSL). Zugangsdaten werden nie protokolliert oder gespeichert.

Benachrichtigungsarten: fruehwarnung, einstieg, invalidierung, ausstieg, system (kritische Stoerung).
Duplikatsperre: jede Mail hat einen Schluessel (Signal + Art + Inhalt); ein bereits gesendeter Schluessel wird
nicht erneut verschickt. Systemmails hoechstens alle SYSTEM_PAUSE_H Stunden je Stoerung.
Verlauf: state/ti/mails.json (Zeit, Art, Betreff, Ergebnis) - ohne Zugangsdaten.
"""
import datetime
import hashlib
import io
import os
import re
import smtplib
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

PFAD = "state/ti/mails.json"
APP_URL = os.environ.get("APP_URL") or "https://zzvuvqwe6.streamlit.app"   # wie app.APP_URL
SYSTEM_PAUSE_H = 6
MAX_JE_LAUF = 10
SENDE_PAUSE = 5                              # Sekunden zwischen Wiederholungen
ARTEN = {"fruehwarnung": "Frühwarnung", "einstieg": "Einstiegsalarm", "invalidierung": "Invalidierungsalarm",
         "ausstieg": "Ausstiegsalarm", "system": "Systemstörung", "test": "Test"}


def konfiguration(env=None):
    env = os.environ if env is None else env
    user, pw = (env.get("SMTP_USER") or "").strip(), (env.get("SMTP_PASSWORD") or "").replace(" ", "").strip()
    if not user or not pw:
        return None
    try:
        port = int(env.get("SMTP_PORT") or 465)
    except ValueError:
        port = 465
    return {"host": (env.get("SMTP_HOST") or "smtp.gmail.com").strip(), "port": port, "user": user, "pw": pw,
            "an": empfaenger(env.get("MAIL_TO"), user), "an_hinweis": empfaenger_hinweis(env.get("MAIL_TO"))}


_ADRESSE = re.compile(r"^[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[A-Za-z]{2,}$")


def empfaenger(mail_to, user):
    """MAIL_TO, wenn es eine gueltige Adresse ist (auch mehrere, durch Komma getrennt), sonst SMTP_USER."""
    teile = [t.strip() for t in str(mail_to or "").replace(";", ",").split(",") if t.strip()]
    if teile and all(_ADRESSE.match(t) for t in teile):
        return ", ".join(teile)
    return user


def empfaenger_hinweis(mail_to):
    """Hinweis ohne die Adresse selbst, wenn MAIL_TO gesetzt, aber keine gueltige Adresse ist."""
    teile = [t.strip() for t in str(mail_to or "").replace(";", ",").split(",") if t.strip()]
    if teile and not all(_ADRESSE.match(t) for t in teile):
        return "MAIL_TO ist keine gültige E-Mail-Adresse – es wird an SMTP_USER gesendet"
    return None


def _de(x, n=2):
    if x is None:
        return "–"
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x):
    return "–" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def link(symbol, richtung):
    from urllib.parse import quote
    return f"{APP_URL}/?ansicht=trading&symbol={quote(symbol)}&richtung={richtung}"


# ---------------------------------------------------------------------------------------------------- Inhalt
def _signal_daten(art, e, r, zeit_iso, modell_validiert):
    """Gemeinsame Inhalte fuer Mail-Text, HTML und PDF."""
    x = e[r]
    mk = x.get("marken") or {}
    tech = e.get("technik") or {}
    h20 = (x.get("historie") or {}).get("20") or {}
    h60 = (x.get("historie") or {}).get("60") or {}
    ris, aud = x.get("risiko") or {}, x.get("audit") or {}
    kombi = bool(x.get("kombis"))
    betreff = (f"[{ARTEN[art]}] {r.upper()} {e['name']} ({e['symbol']}) · Score {x['score']}"
               + (" · Kombi-Signal (historisch geprüft)" if kombi else
                  "" if modell_validiert else " · Modell nicht validiert"))
    warum = "; ".join(x.get("setup_texte") or []) or "–"
    quote_txt = (f"{round(h20['quote'] * 100)} % (95-%-KI {round(h20['ki'][0] * 100)}–{round(h20['ki'][1] * 100)} %, "
                 f"Basis {round(h20['basis_quote'] * 100)} %)" if h20.get("quote") is not None and x.get("hist_validiert")
                 else "nicht statistisch validiert – keine Trefferquote angegeben")
    zeilen = [
        ("Wertpapier", f"{e['name']} ({e['symbol']}{', ' + e['isin'] if e.get('isin') else ''})"),
        ("Kurs / Zeit", f"{_de(tech.get('kurs'))} – Tagesschluss {tech.get('datum')} · Scan {zeit_iso}"),
        ("Richtung", r.upper()),
        ("Opportunity Score", f"{x['score']} – {x['klasse']} (Bewertung, keine Erfolgswahrscheinlichkeit"
                              + ("" if modell_validiert else "; Score-Modell im Testzeitraum NICHT validiert") + ")"),
        ("Marktphase", tech.get("marktphase") or "–"),
        ("Einstiegsspanne", f"{_de(mk['zone'][0])} – {_de(mk['zone'][1])}" if mk else "–"),
        ("Einstiegstrigger", (f"Kurs {'über' if r == 'long' else 'unter'} {_de(mk.get('trigger'))} innerhalb von "
                              f"3 Handelstagen") if mk else "–"),
        ("Stop-Loss / Invalidierung", f"{_de(mk.get('stop'))} (Risiko {_de((mk.get('risiko_pct') or 0) * 100, 1)} % vom Einstieg)"
         if mk else "–"),
        ("Kursziele 1 / 2 / 3", " / ".join(_de(z) for z in (mk.get("ziele") or [])) or "–"),
        ("Chance-Risiko", " / ".join(f"{_de(c, 1)}:1" for c in (mk.get("crv") or [])) or "–"),
        ("Zeithorizont", "20–60 Handelstage (Haltedauer der historischen Auswertung)"),
        ("Technische Bestätigungen", warum),
        *([("Kombi-Signal (historisch geprüft)", "; ".join(
            f"{k['text']} – Lernzeitraum {k['lern']['n']} Fälle, Ø {_pct(k['lern']['mittel'])}; Test ab 2019 "
            f"{k['test']['n']} Fälle, Ø {_pct(k['test']['mittel'])}, {round(k['test']['quote'] * 100)} % positiv "
            f"(Basis {round(k['test']['basis_quote'] * 100)} %), 20 Handelstage" for k in x["kombis"][:3]))]
          if kombi else []),
        ("Historisch vergleichbare Lagen", f"{h20.get('n', 0)} Fälle aus {h20.get('werte', 0)} Werten, davon "
                                           f"{h20.get('n_eff', 0)} ohne Überlappung; Median 20 T. {_pct(h20.get('median'))}, "
                                           f"60 T. {_pct(h60.get('median'))}"),
        ("Trefferquote (20 T.)", quote_txt),
        ("Gegenargumente", "; ".join((aud.get("kritisch") or []) + (aud.get("einwaende") or [])) or "keine"),
        ("Risikofaktoren", "; ".join((ris.get("gruende") or []) + (ris.get("faktoren") or [])
                                     + ((e.get("makro") or {}).get("offene_risiken") or [])) or "keine"),
        ("Chart im Dashboard", link(e["symbol"], r)),
    ]
    lang = r == "long"
    if mk:
        tun = (f"{'Kauf' if lang else 'Short'}-Idee: erst aktiv werden, wenn der Kurs "
               f"{'über' if lang else 'unter'} {_de(mk.get('trigger'))} {'steigt' if lang else 'fällt'} "
               f"(innerhalb von 3 Handelstagen). Absicherung bei {_de(mk.get('stop'))}.")
    else:
        tun = "Beobachten – keine Einstiegsmarken vorhanden."
    ziele = mk.get("ziele") or []
    kacheln = [("Einstieg ab", _de(mk.get("trigger"))), ("Stop", _de(mk.get("stop"))),
               ("Ziel 1", _de(ziele[0]) if ziele else "–"),
               ("CRV", f"{_de(mk.get('crv_haupt'), 1)}:1" if mk.get("crv_haupt") else "–")]
    if kombi:
        guete = ("gruen", "Kombi-Signal – in der Vergangenheit geprüft (Lern- und Testzeitraum)")
    elif modell_validiert:
        guete = ("gruen", f"Score {x['score']} – Modell im Testzeitraum validiert")
    else:
        guete = ("gelb", f"Score {x['score']} ({x['klasse']}) – nur Bewertung, Modell NICHT validiert")
    kurz = (f"{ARTEN[art]}: {r.upper()} {e['name']} – Score {x['score']}, CRV {_de(mk.get('crv_haupt'), 1)}:1, "
            f"Trigger {_de(mk.get('trigger'))}, Stop {_de(mk.get('stop'))}. Warum: {warum}")
    return {"betreff": betreff, "zeilen": zeilen, "kurz": kurz, "tun": tun, "kacheln": kacheln, "guete": guete,
            "warum": warum, "richtung": r, "titel": f"{r.upper()} · {e['name']}", "symbol": e["symbol"],
            "untertitel": f"{ARTEN[art]} · {e['symbol']} · Kurs {_de(tech.get('kurs'))} ({tech.get('datum')})",
            "link": link(e["symbol"], r), "test": art == "test"}


FARBE = {"long": "#15803d", "short": "#b91c1c", None: "#475569"}
GUETE = {"gruen": ("#dcfce7", "#14532d"), "gelb": ("#fef3c7", "#78350f"), "grau": ("#e2e8f0", "#1e293b")}
TEST_HINWEIS = ("TEST – KEIN SIGNAL. Diese Mail prüft nur den E-Mail-Versand und zeigt das Format am Wert mit dem "
                "höchsten Score des letzten Scans. Echte Alarme kommen nur, wenn alle Kriterien erfüllt sind.")


def karte_html(d, bild=True, pdf=True):
    """Uebersichtliche HTML-Mail: farbiger Kopf (LONG gruen / SHORT rot), "Was tun?", vier Kennzahl-Kacheln,
    Guete-Hinweis, Begruendung, Chart; Details im PDF-Anhang."""
    import html as H
    f = FARBE.get(d.get("richtung"), FARBE[None])
    gb, gt = GUETE[d["guete"][0]] if d.get("guete") else GUETE["grau"]
    test = (f"<tr><td style='background:#fde68a;color:#78350f;padding:8px 16px;font-weight:bold;font-size:12px'>"
            f"{H.escape(TEST_HINWEIS)}</td></tr>") if d.get("test") else ""
    kacheln = "".join(
        f"<td width='25%' style='background:#f1f5f9;padding:10px 6px;text-align:center;border:3px solid #ffffff'>"
        f"<div style='color:#475569;font-size:12px'>{H.escape(k)}</div>"
        f"<div style='color:#0f172a;font-size:16px;font-weight:bold;white-space:nowrap'>{H.escape(v)}</div></td>"
        for k, v in d.get("kacheln") or [])
    zeilen = "".join(f"<tr><td style='color:#475569;padding:3px 8px 3px 0;vertical-align:top;white-space:nowrap'>"
                     f"{H.escape(k)}</td><td style='color:#0f172a;padding:3px 0'>{H.escape(v)}</td></tr>"
                     for k, v in d.get("eckdaten") or [])
    return (
        "<table width='100%' cellpadding='0' cellspacing='0' style='max-width:640px;font-family:Arial,sans-serif;"
        "background:#ffffff;border:1px solid #e2e8f0'>" + test +
        f"<tr><td style='background:{f};color:#ffffff;padding:16px'>"
        f"<div style='font-size:24px;font-weight:bold'>{H.escape(d['titel'])}</div>"
        f"<div style='font-size:13px;opacity:.9'>{H.escape(d.get('untertitel', ''))}</div></td></tr>"
        f"<tr><td style='padding:14px 16px 6px 16px;color:#0f172a'><div style='font-size:12px;color:#475569;"
        f"text-transform:uppercase;letter-spacing:.5px'>Was tun?</div>"
        f"<div style='font-size:17px;font-weight:bold'>{H.escape(d['tun'])}</div></td></tr>"
        + (f"<tr><td style='padding:6px 10px'><table width='100%' cellpadding='0' cellspacing='0'><tr>{kacheln}"
           f"</tr></table></td></tr>" if kacheln else "")
        + (f"<tr><td style='padding:6px 16px'><div style='background:{gb};color:{gt};padding:8px 10px;"
           f"font-size:13px;font-weight:bold'>{H.escape(d['guete'][1])}</div></td></tr>" if d.get("guete") else "")
        + (f"<tr><td style='padding:8px 16px;color:#0f172a;font-size:14px'><b>Warum:</b> {H.escape(d['warum'])}"
           f"</td></tr>" if d.get("warum") else "")
        + (f"<tr><td style='padding:4px 16px'><table cellpadding='0' cellspacing='0' style='font-size:13px'>{zeilen}"
           f"</table></td></tr>" if zeilen else "")
        + ("<tr><td style='padding:8px 16px'><img src='cid:chart' style='max-width:100%' alt='Chart'></td></tr>"
           if bild else "")
        + f"<tr><td style='padding:8px 16px 16px 16px;font-size:13px;color:#475569'>"
          + ("📎 Alle Details (Historie, Trefferquote, Gegenargumente, Risiken) im PDF-Anhang. " if pdf else "")
          + f"<a href='{H.escape(d['link'])}' style='color:{f};font-weight:bold'>Chart im Dashboard öffnen</a><br>"
            "Keine Anlageberatung. Es werden keine Orders ausgeführt.</td></tr></table>")


def signal_mail(art, e, r, zeit_iso, modell_validiert):
    """Scan-Eintrag e, Richtung r -> (betreff, text, html). Enthaelt alle Pflichtangaben (Etappe-3-Vorgabe);
    die HTML-Fassung zeigt das Wesentliche, die Details stehen im PDF (signal_bericht)."""
    d = _signal_daten(art, e, r, zeit_iso, modell_validiert)
    text = (d["kurz"] + "\n\nWas tun? " + d["tun"] + "\n\n" + "\n".join(f"{k}: {v}" for k, v in d["zeilen"])
            + "\n\nKeine Anlageberatung. Es werden keine Orders ausgeführt.")
    return d["betreff"], text, karte_html(d)


def signal_bericht(art, e, r, zeit_iso, modell_validiert):
    """Inhalt fuer das PDF (pdf_bericht)."""
    d = _signal_daten(art, e, r, zeit_iso, modell_validiert)
    return {k: d[k] for k in ("titel", "untertitel", "tun", "kacheln", "guete", "warum", "richtung", "test")} | {
        "details": [z for z in d["zeilen"] if z[0] != "Chart im Dashboard"] + [("Dashboard", d["link"])],
        "dateiname": f"{d['symbol'].lstrip('^')}_{r}_{zeit_iso[:10]}.pdf"}


def status_mail(art, sig, status, grund, zeit_iso, kurs=None):
    """Invalidierungs- oder Ausstiegsalarm zu einem zuvor gemeldeten Signal."""
    betreff = f"[{ARTEN[art]}] {sig['richtung'].upper()} {sig['name']} ({sig['symbol']}) – {grund}"
    mk = sig.get("marken") or {}
    text = (f"{ARTEN[art]} für das am {sig['datum']} gemeldete Setup.\n\nGrund: {grund}\nStatus: {status}\n"
            f"Aktueller Kurs: {_de(kurs)} ({zeit_iso})\nTrigger {_de(mk.get('trigger'))}, Stop {_de(mk.get('stop'))}, "
            f"Ziele {' / '.join(_de(z) for z in mk.get('ziele') or [])}\nChart: {link(sig['symbol'], sig['richtung'])}\n\n"
            "Keine Anlageberatung. Es werden keine Orders ausgeführt.")
    ziele = mk.get("ziele") or []
    d = {"titel": f"{ARTEN[art].upper()} · {sig['richtung'].upper()} {sig['name']}", "richtung":
         sig["richtung"] if art == "ausstieg" else None,
         "untertitel": f"zum Setup vom {sig['datum']} · {sig['symbol']}",
         "tun": (f"Setup ist ungültig: {grund}" if art == "invalidierung" else f"Ziel erreicht: {grund}"),
         "kacheln": [("Kurs jetzt", _de(kurs)), ("Trigger", _de(mk.get("trigger"))), ("Stop", _de(mk.get("stop"))),
                     ("Ziel 1", _de(ziele[0]) if ziele else "–")],
         "guete": ("grau", f"Status: {status}"), "link": link(sig["symbol"], sig["richtung"])}
    return betreff, text, karte_html(d, bild=False, pdf=False)


def system_mail(status, zeit_iso):
    probleme = status.get("kritisch") or []
    betreff = f"[{ARTEN['system']}] Trading Intelligence: {len(probleme)} kritische Störung(en)"
    agenten = "\n".join(f"- {z['name']}: {z['status']} {'; '.join(z['fehler'])}" for z in
                        (status.get("agenten") or {}).values() if z["status"] != "ok")
    text = (f"Der System Supervisor meldet um {zeit_iso}:\n\n" + "\n".join(f"- {p}" for p in probleme)
            + (f"\n\nAgenten:\n{agenten}" if agenten else "") + f"\n\nDatenquellen: {status.get('quellen')}\n"
            "Solange Daten fehlen oder veraltet sind, werden keine neuen Einstiegssignale versendet.\n"
            f"Dashboard: {APP_URL}/?ansicht=trading")
    return betreff, text, None


# ---------------------------------------------------------------------------------------------------- Chart-Bild
def _mpl():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


def _chart_zeichnen(a1, a2, kerzen, x, titel):
    """Kurs, SMA 50/200, Einstiegszone, Trigger, Stop, Ziele, Unterstuetzung/Widerstand (a1) und RSI (a2)."""
    import numpy as np
    import ti_technik as T
    ind = T.indikatoren(kerzen)
    n = min(180, ind["n"])
    xs = np.arange(n)
    o, h, lo, c = (ind[k][-n:] for k in ("o", "h", "l", "c"))
    farbe = np.where(c >= o, "#16a34a", "#dc2626")
    a1.vlines(xs, lo, h, color=farbe, linewidth=0.8)
    a1.vlines(xs, np.minimum(o, c), np.maximum(o, c), color=farbe, linewidth=3)
    a1.plot(xs, ind["sma50"][-n:], color="#4f6bd8", linewidth=1, label="SMA 50")
    a1.plot(xs, ind["sma200"][-n:], color="#ca8a04", linewidth=1, label="SMA 200")
    mk = (x or {}).get("marken")
    if mk:
        a1.axhspan(mk["zone"][0], mk["zone"][1], color="#7c9cff", alpha=0.2, label="Einstiegszone")
        a1.axhline(mk["trigger"], color="#9333ea", linewidth=1, label="Trigger")
        a1.axhline(mk["stop"], color="#dc2626", linestyle="--", linewidth=1.2, label="Stop")
        for j, z in enumerate(mk["ziele"]):
            a1.axhline(z, color="#16a34a", linestyle=":", linewidth=1.2)
            a1.text(n - 1, z, f" Ziel {j + 1}", va="bottom", ha="right", fontsize=8, color="#16a34a")
    for y, t in ((ind["support"][-1], "Unterstützung"), (ind["widerstand"][-1], "Widerstand")):
        if y == y:
            a1.axhline(y, color="#888", linewidth=0.8)
            a1.text(0, y, f" {t}", va="bottom", fontsize=8, color="#666")
    a1.set_title(titel, fontsize=11)
    a1.legend(loc="upper left", fontsize=7, ncol=3)
    a1.grid(alpha=0.2)
    a2.plot(xs, ind["rsi"][-n:], color="#ea580c", linewidth=1)
    a2.axhline(70, color="#999", linestyle=":", linewidth=0.8)
    a2.axhline(30, color="#999", linestyle=":", linewidth=0.8)
    a2.set_ylim(0, 100)
    a2.set_ylabel("RSI")
    tick = list(range(0, n, max(1, n // 6)))
    a2.set_xticks(tick)
    a2.set_xticklabels([ind["datum"][-n:][i] for i in tick], fontsize=8)


def chart_png(kerzen, x, richtung, titel):
    """PNG (bytes) des Charts -> bytes oder None (matplotlib nicht installiert / zu wenige Kerzen)."""
    plt = _mpl()
    if plt is None or not kerzen or len(kerzen) < 60:
        return None
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, gridspec_kw={"height_ratios": [3.2, 1]})
    _chart_zeichnen(a1, a2, kerzen, x, titel)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return buf.getvalue()


def pdf_bericht(d, kerzen=None, x=None):
    """A4-PDF: Seite 1 Kopf (LONG gruen / SHORT rot), "Was tun?", Kennzahlen, Guete, Begruendung, Chart;
    folgende Seiten alle Details. -> bytes oder None (ohne matplotlib)."""
    plt = _mpl()
    if plt is None:
        return None
    import textwrap
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Rectangle
    f = FARBE.get(d.get("richtung"), FARBE[None])
    buf = io.BytesIO()
    B, HO = 8.27, 11.69

    def seite():
        fig = plt.figure(figsize=(B, HO))
        if d.get("test"):
            fig.text(0.5, 0.5, "TEST", fontsize=120, color="#f59e0b", alpha=0.12, ha="center", va="center",
                     rotation=30)
        return fig

    def fuss(fig, nr):
        fig.text(0.06, 0.025, "Keine Anlageberatung. Es werden keine Orders ausgeführt.", fontsize=7, color="#64748b")
        fig.text(0.94, 0.025, f"Seite {nr}", fontsize=7, color="#64748b", ha="right")

    with PdfPages(buf, metadata={"Title": d["titel"], "Creator": "Trading Intelligence"}) as pdf:
        fig = seite()
        fig.patches.append(Rectangle((0, 0.89), 1, 0.11, transform=fig.transFigure, color=f, zorder=0))
        fig.text(0.06, 0.95, d["titel"], fontsize=24, weight="bold", color="white", va="center")
        fig.text(0.06, 0.91, d.get("untertitel", ""), fontsize=10, color="white", va="center")
        y = 0.865
        if d.get("test"):
            fig.text(0.06, y, "\n".join(textwrap.wrap(TEST_HINWEIS, 100)), fontsize=8.5, color="#92400e",
                     weight="bold", va="top")
            y -= 0.04
        fig.text(0.06, y, "WAS TUN?", fontsize=8, color="#475569", va="top")
        fig.text(0.06, y - 0.015, "\n".join(textwrap.wrap(d["tun"], 70)), fontsize=13, weight="bold",
                 color="#0f172a", va="top")
        y -= 0.015 + 0.022 * len(textwrap.wrap(d["tun"], 70)) + 0.015
        kach = d.get("kacheln") or []
        for i, (k, v) in enumerate(kach):
            x0 = 0.06 + i * 0.22
            fig.patches.append(Rectangle((x0, y - 0.06), 0.2, 0.06, transform=fig.transFigure, color="#f1f5f9"))
            fig.text(x0 + 0.1, y - 0.017, k, fontsize=8, color="#475569", ha="center", va="center")
            fig.text(x0 + 0.1, y - 0.04, v, fontsize=13, weight="bold", color="#0f172a", ha="center", va="center")
        if kach:
            y -= 0.075
        if d.get("guete"):
            gb, gt = GUETE[d["guete"][0]]
            fig.patches.append(Rectangle((0.06, y - 0.03), 0.88, 0.03, transform=fig.transFigure, color=gb))
            fig.text(0.075, y - 0.015, d["guete"][1], fontsize=9.5, weight="bold", color=gt, va="center")
            y -= 0.045
        if d.get("warum"):
            w = textwrap.wrap("Warum: " + d["warum"], 105)[:5]
            fig.text(0.06, y, "\n".join(w), fontsize=9, color="#0f172a", va="top")
            y -= 0.017 * len(w) + 0.015
        if kerzen and len(kerzen) >= 60:
            unten = 0.06
            hoehe = max(0.2, y - unten - 0.02)
            a1 = fig.add_axes([0.1, unten + hoehe * 0.27, 0.84, hoehe * 0.7])
            a2 = fig.add_axes([0.1, unten, 0.84, hoehe * 0.22], sharex=a1)
            _chart_zeichnen(a1, a2, kerzen, x, "Tageschart (letzte 180 Handelstage)")
            plt.setp(a1.get_xticklabels(), visible=False)
        fuss(fig, 1)
        pdf.savefig(fig)
        plt.close(fig)
        # Details
        details = d.get("details") or []
        nr, i = 2, 0
        while i < len(details):
            fig = seite()
            fig.text(0.06, 0.95, "Details", fontsize=18, weight="bold", color=f, va="top")
            fig.text(0.06, 0.92, d["titel"], fontsize=10, color="#475569", va="top")
            y = 0.89
            while i < len(details):
                k, v = details[i]
                w = textwrap.wrap(str(v), 78) or ["–"]
                hoehe = 0.0155 * len(w) + 0.012
                if y - hoehe < 0.06:
                    break
                fig.patches.append(Rectangle((0.06, y - hoehe + 0.004), 0.88, 0.0008, transform=fig.transFigure,
                                             color="#e2e8f0"))
                fig.text(0.06, y, k, fontsize=9, weight="bold", color="#334155", va="top")
                fig.text(0.33, y, "\n".join(w), fontsize=9, color="#0f172a", va="top", linespacing=1.35)
                y -= hoehe
                i += 1
            fuss(fig, nr)
            pdf.savefig(fig)
            plt.close(fig)
            nr += 1
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------- Versand
def nachricht(cfg, betreff, text, html=None, bild=None, pdf=None, pdf_name="bericht.pdf"):
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = betreff, cfg["user"], cfg["an"]
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain="trading-intelligence")
    m.set_content(text)
    if html:
        m.add_alternative(html, subtype="html")
        if bild:
            m.get_payload()[1].add_related(bild, maintype="image", subtype="png", cid="<chart>")
    elif bild:
        m.add_attachment(bild, maintype="image", subtype="png", filename="chart.png")
    if pdf:
        m.add_attachment(pdf, maintype="application", subtype="pdf", filename=pdf_name)
    return m


def senden(cfg, m, smtp_klasse=None, versuche=3, pause=None):
    """-> (ok, fehlertext ohne Zugangsdaten). Wiederholt bei Netz-/Serverfehlern; Anmeldefehler sofort."""
    klasse = smtp_klasse or (smtplib.SMTP_SSL if cfg["port"] == 465 else smtplib.SMTP)
    letzter = None
    for v in range(versuche):
        try:
            with klasse(cfg["host"], cfg["port"], timeout=30) as s:
                if cfg["port"] != 465 and hasattr(s, "starttls"):
                    s.starttls()
                s.login(cfg["user"], cfg["pw"])
                s.send_message(m)
            return True, None
        except smtplib.SMTPAuthenticationError:
            return False, "Anmeldung abgelehnt (App-Passwort prüfen)"
        except smtplib.SMTPRecipientsRefused:
            return False, "Empfängeradresse abgelehnt (Secret MAIL_TO prüfen – nur die reine Adresse eintragen)"
        except smtplib.SMTPSenderRefused:
            return False, "Absender abgelehnt (Secret SMTP_USER prüfen)"
        except Exception as ex:
            letzter = type(ex).__name__
            time.sleep((SENDE_PAUSE if pause is None else pause) * (v + 1))
    return False, f"Versand fehlgeschlagen ({letzter})"


def schluessel(*teile):
    return hashlib.sha256("|".join(str(t) for t in teile).encode()).hexdigest()[:20]


def gesendet(log, schl):
    return any(e.get("schluessel") == schl and e.get("ok") for e in (log or {}).get("eintraege") or [])


def system_faellig(log, schl, jetzt):
    for e in reversed((log or {}).get("eintraege") or []):
        if e.get("schluessel") == schl and e.get("ok"):
            try:
                t = datetime.datetime.fromisoformat(e["zeit"])
            except (KeyError, ValueError):
                continue
            return (jetzt - t).total_seconds() > SYSTEM_PAUSE_H * 3600
    return True


def protokoll(log, eintraege):
    log = log if isinstance(log, dict) else {"eintraege": []}
    return {"eintraege": ((log.get("eintraege") or []) + eintraege)[-500:]}


def test_mail(scan, zeit_iso):
    """Test-Mail: prueft den Zugang und zeigt das Format an einem echten Eintrag des letzten Scans (deutlich als
    Test gekennzeichnet, kein Signal). -> (betreff, text, html, (eintrag, richtung) oder None)"""
    werte = [e for e in (scan or {}).get("werte") or [] for r in ("long", "short") if e[r].get("marken")]
    betreff = "[Test] Trading Intelligence – E-Mail-Versand funktioniert"
    if not werte:
        text = (f"Test-Mail der Trading Intelligence ({zeit_iso}). Der E-Mail-Versand funktioniert.\n"
                f"Es liegt noch kein Scan mit Marken vor. Dashboard: {APP_URL}/?ansicht=trading")
        return betreff, text, None, None
    e = max(werte, key=lambda x: max(x["long"]["score"], x["short"]["score"]))
    r = "long" if e["long"]["score"] >= e["short"]["score"] else "short"
    _, t, h = signal_mail("test", e, r, zeit_iso, False)
    return betreff, TEST_HINWEIS + "\n\n" + t, h, (e, r)
