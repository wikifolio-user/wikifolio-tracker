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
def signal_mail(art, e, r, zeit_iso, modell_validiert):
    """Scan-Eintrag e, Richtung r -> (betreff, text, html). Enthaelt alle Pflichtangaben (Etappe-3-Vorgabe)."""
    x = e[r]
    mk = x.get("marken") or {}
    tech = e.get("technik") or {}
    h20 = (x.get("historie") or {}).get("20") or {}
    h60 = (x.get("historie") or {}).get("60") or {}
    ris, aud = x.get("risiko") or {}, x.get("audit") or {}
    betreff = (f"[{ARTEN[art]}] {r.upper()} {e['name']} ({e['symbol']}) · Score {x['score']}"
               + (" · Kombi-Signal (historisch geprüft)" if x.get("kombis") else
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
          if x.get("kombis") else []),
        ("Historisch vergleichbare Lagen", f"{h20.get('n', 0)} Fälle aus {h20.get('werte', 0)} Werten, davon "
                                           f"{h20.get('n_eff', 0)} ohne Überlappung; Median 20 T. {_pct(h20.get('median'))}, "
                                           f"60 T. {_pct(h60.get('median'))}"),
        ("Trefferquote (20 T.)", quote_txt),
        ("Gegenargumente", "; ".join((aud.get("kritisch") or []) + (aud.get("einwaende") or [])) or "keine"),
        ("Risikofaktoren", "; ".join((ris.get("gruende") or []) + (ris.get("faktoren") or [])
                                     + ((e.get("makro") or {}).get("offene_risiken") or [])) or "keine"),
        ("Chart im Dashboard", link(e["symbol"], r)),
    ]
    kurz = (f"{ARTEN[art]}: {r.upper()} {e['name']} – Score {x['score']}, CRV {_de(mk.get('crv_haupt'), 1)}:1, "
            f"Trigger {_de(mk.get('trigger'))}, Stop {_de(mk.get('stop'))}. Warum: {warum}")
    text = kurz + "\n\n" + "\n".join(f"{k}: {v}" for k, v in zeilen) + "\n\nKeine Anlageberatung. Es werden keine " \
        "Orders ausgeführt."
    import html as H
    html = ("<div style='font-family:Arial,sans-serif;font-size:14px'>"
            f"<p style='font-size:15px'><b>{H.escape(kurz)}</b></p><table cellpadding='4' style='border-collapse:collapse'>"
            + "".join(f"<tr><td style='color:#555;vertical-align:top'>{H.escape(k)}</td><td>"
                      + (f"<a href='{H.escape(v)}'>Chart öffnen</a>" if k == "Chart im Dashboard" else H.escape(v))
                      + "</td></tr>" for k, v in zeilen)
            + "</table><p><img src='cid:chart' style='max-width:100%'></p>"
              "<p style='color:#777'>Keine Anlageberatung. Es werden keine Orders ausgeführt.</p></div>")
    return betreff, text, html


def status_mail(art, sig, status, grund, zeit_iso, kurs=None):
    """Invalidierungs- oder Ausstiegsalarm zu einem zuvor gemeldeten Signal."""
    betreff = f"[{ARTEN[art]}] {sig['richtung'].upper()} {sig['name']} ({sig['symbol']}) – {grund}"
    mk = sig.get("marken") or {}
    text = (f"{ARTEN[art]} für das am {sig['datum']} gemeldete Setup.\n\nGrund: {grund}\nStatus: {status}\n"
            f"Aktueller Kurs: {_de(kurs)} ({zeit_iso})\nTrigger {_de(mk.get('trigger'))}, Stop {_de(mk.get('stop'))}, "
            f"Ziele {' / '.join(_de(z) for z in mk.get('ziele') or [])}\nChart: {link(sig['symbol'], sig['richtung'])}\n\n"
            "Keine Anlageberatung. Es werden keine Orders ausgeführt.")
    return betreff, text, None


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
def chart_png(kerzen, x, richtung, titel):
    """PNG (bytes) mit Kurs, SMA 50/200, Einstiegszone, Trigger, Stop, Zielen, Unterstuetzung/Widerstand und RSI.
    -> bytes oder None (matplotlib nicht installiert / zu wenige Kerzen)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        return None
    import ti_technik as T
    if not kerzen or len(kerzen) < 60:
        return None
    ind = T.indikatoren(kerzen)
    n = min(180, ind["n"])
    xs = np.arange(n)
    o, h, lo, c = (ind[k][-n:] for k in ("o", "h", "l", "c"))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, gridspec_kw={"height_ratios": [3.2, 1]})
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
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------- Versand
def nachricht(cfg, betreff, text, html=None, bild=None):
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
    if not werte:
        text = (f"Test-Mail der Trading Intelligence ({zeit_iso}). Der E-Mail-Versand funktioniert.\n"
                f"Es liegt noch kein Scan mit Marken vor. Dashboard: {APP_URL}/?ansicht=trading")
        return "[Test] Trading Intelligence – E-Mail-Versand funktioniert", text, None, None
    e = max(werte, key=lambda x: max(x["long"]["score"], x["short"]["score"]))
    r = "long" if e["long"]["score"] >= e["short"]["score"] else "short"
    _, t, h = signal_mail("test", e, r, zeit_iso, False)
    hinweis = ("TEST – KEIN SIGNAL. Diese Mail prüft nur den E-Mail-Versand und zeigt das Format am Wert mit dem "
               "höchsten Score des letzten Scans. Echte Alarme kommen nur, wenn alle Kriterien erfüllt sind.")
    import html as H
    return ("[Test] Trading Intelligence – E-Mail-Versand funktioniert", hinweis + "\n\n" + t,
            f"<p style='color:#b45309;font-weight:bold'>{H.escape(hinweis)}</p>" + h, (e, r))
