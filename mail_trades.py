"""Mail-Trades: Kauf-/Verkaufsmeldungen aus E-Mails (z. B. Trading-Signale von stock3) erkennen, auswerten und
ein Nachbilden SIMULIEREN. Reiner Rechenkern ohne Streamlit.

Sicherheit:
  - Das Postfach wird nur LESEND geoeffnet (IMAP EXAMINE + BODY.PEEK: Mails bleiben ungelesen, nichts wird
    verschoben oder geloescht). Zugangsdaten kommen nur aus den Secrets und werden nie gespeichert oder angezeigt.
  - Gespeichert werden nur die erkannten Trades (Datum, Art, Wertpapier, Zahlen, Betreff) - keine Mailtexte.
  - Es werden KEINE Orders ausgefuehrt. "Nachbilden" rechnet nur aus, was eine Kopie-Strategie getan haette.
"""
import datetime
import email
import email.header
import email.utils
import hashlib
import html as _html
import re

KAUF, VERKAUF = "Kauf", "Verkauf"
STANDARD_ABSENDER = "stock3.com"
STANDARD_HOST = "imap.gmail.com"
SECRET_NAMEN = ("MAIL_IMAP_HOST", "MAIL_IMAP_USER", "MAIL_IMAP_PASSWORT", "MAIL_ABSENDER")
MAX_MAILS = 500

# Schluesselwoerter (klein geschrieben, als ganze Woerter gesucht). Verkauf zuerst pruefen: "Teilverkauf" enthaelt
# kein "kauf" als ganzes Wort, "verkaufen" aber auch nicht - die Listen sind getrennt gepflegt.
VERKAUF_WORTE = ("verkauf", "verkaufen", "verkauft", "teilverkauf", "glattstellung", "glattstellen", "glattgestellt",
                 "ausstieg", "exit", "sell", "gewinnmitnahme", "position geschlossen", "geschlossen", "ausgestoppt",
                 "stop ausgelöst", "stopp ausgelöst", "schließen", "schliessen", "verkaufssignal",
                 "verkaufsorder")
KAUF_WORTE = ("kauf", "kaufen", "gekauft", "nachkauf", "kaufsignal", "einstieg", "buy", "long", "eröffnung",
              "position eröffnet", "neue position", "zukauf", "aufstocken", "aufgestockt", "kauforder")

ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")
WKN_RE = re.compile(r"\bWKN[:\s]*([A-Z0-9]{6})\b", re.I)
ZAHL = r"(\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
STUECK_RE = re.compile(ZAHL + r"\s*(?:Stück|Stk\.?|Stueck|Anteile|Aktien|shares)\b", re.I)
STUECK2_RE = re.compile(r"\b(?:Stück|Stückzahl|Stk\.?|Anzahl|Menge)[:\s]*" + ZAHL, re.I)
KURS_RE = re.compile(r"(?:\bzu\b|\bKurs\b|\bLimit\b|\bpreis\b|\bEinstieg\b|\bAusführungskurs\b|@)[:\s]*(?:ca\.\s*)?"
                     + ZAHL + r"\s*(EUR|€|USD|\$|CHF|Punkte|Pkt)?", re.I)
STOP_RE = re.compile(r"\bStop(?:p)?(?:[- ]?Loss)?(?:[- ]?Kurs)?[:\s]*(?:bei\s*)?" + ZAHL, re.I)
ZIEL_RE = re.compile(r"\b(?:Kursziel|Ziel|Target|Take[- ]?Profit)[:\s]*(?:bei\s*)?" + ZAHL, re.I)
BETRAG_RE = re.compile(r"\b(?:Betrag|Kurswert|Gesamt|Volumen|Summe)[:\s]*" + ZAHL + r"\s*(EUR|€|USD|\$)?", re.I)
# "Kauf: Siemens Energy" / "Kaufsignal Nvidia (US67066G1040)" -> Name nach dem Schluesselwort
NAME_RE = re.compile(r"(?:Kauf|Verkauf|Teilverkauf|Kaufsignal|Verkaufssignal|Einstieg|Ausstieg|Glattstellung|"
                     r"Nachkauf|Buy|Sell|Long|Exit)(?:signal)?\s*(?:[:\-–]|in|bei|von)?\s*"
                     r"([A-ZÄÖÜ][\w&.\-]*(?:\s+[A-ZÄÖÜ0-9][\w&.\-]*){0,4})")
STOPWORTE_NAME = {"zu", "bei", "ca", "Stück", "Stk", "Kurs", "Limit", "Stop", "Ziel", "WKN", "ISIN", "EUR", "USD"}

BROKER = (
    # (Name, API fuer Orders, deutsche Boerse/Xetra, Papierkonto, Bewertung, Hinweis)
    ("Interactive Brokers (auch über LYNX)", "ja – offizielle TWS-/Web-API", "ja (Xetra, Tradegate u. v. m.)",
     "ja", "geeignet",
     "Standard für automatisches Handeln von Privatkunden. Braucht ein laufendes IB-Gateway (kleiner Server/PC), "
     "Anmeldung mit 2FA etwa wöchentlich."),
    ("comdirect", "ja – REST-API inkl. Order", "ja", "nein",
     "eingeschränkt",
     "Order per API möglich, aber jede Sitzung muss per TAN (photoTAN-App) freigegeben werden – eher "
     "halbautomatisch."),
    ("Saxo Bank", "ja – OpenAPI", "ja", "ja (Simulationskonto)", "geeignet",
     "Offizielle API mit Simulationskonto; Verfügbarkeit für deinen Wohnsitz prüfen."),
    ("Alpaca", "ja – REST-API", "nein (nur US-Börsen)", "ja", "nur US-Werte",
     "Sehr einfach zu automatisieren, aber nur US-Aktien/ETFs; für deutsche Kunden eingeschränkt."),
    ("Trade Republic", "nein", "ja", "nein", "nicht möglich",
     "Keine offizielle API – Automatisierung nur über inoffizielle Wege (gegen die Nutzungsbedingungen)."),
    ("Scalable Capital", "nein", "ja", "nein", "nicht möglich", "Keine offizielle Handels-API."),
    ("flatex / ING / Consorsbank / DKB", "nein", "ja", "nein", "nicht möglich", "Keine Handels-API für Privatkunden."),
    ("wikifolio (als Trader)", "nein", "–", "–", "nicht möglich",
     "Keine öffentliche Handels-API – Trades im eigenen wikifolio lassen sich nicht automatisch auslösen."),
)


# ------------------------------------------------------------------------------------------ Hilfen
def zahl(x):
    """'1.234,56' / '1234.56' / '1 234' -> float oder None."""
    if x is None:
        return None
    s = str(x).strip().replace(" ", " ")
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "").replace(" ", "").replace(",", ".")
    elif "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".").replace(" ", "")
    try:
        return float(s)
    except ValueError:
        return None


def html_zu_text(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>|</h\d>", "\n", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = _html.unescape(h)
    return re.sub(r"[ \t\r\f\v]+", " ", h).strip()


def _kopf(x):
    try:
        return str(email.header.make_header(email.header.decode_header(x or "")))
    except Exception:
        return str(x or "")


def mail_lesen(roh):
    """Rohbytes einer Mail (RFC 822 / .eml) -> {betreff, absender, datum (ISO), text, id}."""
    msg = email.message_from_bytes(roh if isinstance(roh, (bytes, bytearray)) else str(roh).encode("utf-8"))
    teile_text, teile_html = [], []
    for teil in (msg.walk() if msg.is_multipart() else [msg]):
        if teil.get_content_maintype() == "multipart" or teil.get_filename():
            continue
        try:
            inhalt = teil.get_payload(decode=True) or b""
            text = inhalt.decode(teil.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        (teile_html if teil.get_content_type() == "text/html" else teile_text).append(text)
    text = "\n".join(teile_text).strip() or html_zu_text("\n".join(teile_html))
    try:
        datum = email.utils.parsedate_to_datetime(msg.get("Date")).date().isoformat()
    except Exception:
        datum = None
    mid = (msg.get("Message-ID") or "").strip()
    betreff = _kopf(msg.get("Subject"))
    return {"betreff": betreff, "absender": _kopf(msg.get("From")), "datum": datum, "text": text,
            "id": mid or hashlib.sha1((betreff + (datum or "") + text[:200]).encode()).hexdigest()}


def _hat(text, worte):
    t = text.lower()
    return any(re.search(r"(?<![\wäöü])" + re.escape(w) + r"(?![\wäöü])", t) for w in worte)


def _art(betreff, text):
    """Kauf/Verkauf - zuerst der Betreff, dann der Anfang des Texts. None = nicht eindeutig."""
    for quelle in (betreff, text[:600]):
        v, k = _hat(quelle, VERKAUF_WORTE), _hat(quelle, KAUF_WORTE)
        if v and not k:
            return VERKAUF
        if k and not v:
            return KAUF
        if v and k:   # beides genannt: welches Wort kommt zuerst?
            t = quelle.lower()
            pv = min((m.start() for w in VERKAUF_WORTE for m in re.finditer(re.escape(w), t)), default=10 ** 9)
            pk = min((m.start() for w in KAUF_WORTE for m in re.finditer(re.escape(w), t)), default=10 ** 9)
            return VERKAUF if pv <= pk else KAUF
    return None


def _erste(regex, text, gruppe=1):
    m = regex.search(text)
    return zahl(m.group(gruppe)) if m else None


def _name(betreff, text):
    for quelle in (betreff, text[:600]):
        m = NAME_RE.search(quelle)
        if m:
            worte = [w for w in m.group(1).split() if w.strip(".:") not in STOPWORTE_NAME]
            while worte and (zahl(worte[-1]) is not None or ISIN_RE.fullmatch(worte[-1])):
                worte.pop()
            if worte:
                return " ".join(worte)[:60]
    return None


def erkennen(mail):
    """Eine Mail -> Trade-dict oder None (kein Kauf/Verkauf erkennbar). Nur Zahlen und Kennungen, kein Mailtext.
    Felder: id, datum, art, name, isin, wkn, stueck, kurs, waehrung, betrag, stop, ziel, betreff, vollstaendig."""
    betreff, text = mail.get("betreff") or "", mail.get("text") or ""
    art = _art(betreff, text)
    if not art:
        return None
    alles = betreff + "\n" + text
    isin = ISIN_RE.search(alles)
    wkn = WKN_RE.search(alles)
    stueck = _erste(STUECK_RE, alles)
    if stueck is None:
        stueck = _erste(STUECK2_RE, alles)
    km = KURS_RE.search(alles)
    kurs = zahl(km.group(1)) if km else None
    waehrung = None
    if km and km.group(2):
        waehrung = {"€": "EUR", "$": "USD", "Pkt": "Punkte"}.get(km.group(2), km.group(2).upper())
    bm = BETRAG_RE.search(alles)
    betrag = zahl(bm.group(1)) if bm else (round(stueck * kurs, 2) if stueck and kurs else None)
    name = _name(betreff, text)
    t = {"id": mail.get("id"), "datum": mail.get("datum"), "art": art, "name": name,
         "isin": isin.group(1) if isin else None, "wkn": wkn.group(1).upper() if wkn else None,
         "stueck": stueck, "kurs": kurs, "waehrung": waehrung or ("EUR" if kurs else None), "betrag": betrag,
         "stop": _erste(STOP_RE, alles), "ziel": _erste(ZIEL_RE, alles), "betreff": betreff[:160]}
    t["vollstaendig"] = bool((t["name"] or t["isin"] or t["wkn"]) and t["kurs"])
    return t


def schluessel(t):
    """Wertpapier-Schluessel fuer die Auswertung: ISIN > WKN > Name."""
    return t.get("isin") or t.get("wkn") or (t.get("name") or "?").upper()


# ------------------------------------------------------------------------------------------ Postfach
def postfach_abrufen(host, benutzer, passwort, absender=STANDARD_ABSENDER, seit=None, max_mails=MAX_MAILS,
                     ordner="INBOX", imap_klasse=None):
    """Mails eines Absenders NUR LESEND holen. -> [mail_lesen(...)] (neueste zuletzt).
    absender: Teil der Absenderadresse (z. B. 'stock3.com' oder die genaue Adresse).
    Wirft RuntimeError mit verstaendlicher Meldung (ohne Zugangsdaten) bei Fehlern."""
    import imaplib
    klasse = imap_klasse or imaplib.IMAP4_SSL
    try:
        verb = klasse(host or STANDARD_HOST)
    except Exception as e:
        raise RuntimeError(f"Mailserver nicht erreichbar ({type(e).__name__}).") from None
    try:
        try:
            verb.login(benutzer, passwort)
        except Exception:
            raise RuntimeError("Anmeldung am Postfach fehlgeschlagen – Benutzer/App-Passwort in den Secrets "
                               "prüfen (bei Gmail: IMAP aktiv + App-Passwort mit 2-Faktor).") from None
        typ, _ = verb.select(ordner, readonly=True)       # EXAMINE: nichts wird veraendert
        if typ != "OK":
            raise RuntimeError(f"Ordner {ordner} nicht lesbar.")
        krit = ["FROM", '"%s"' % str(absender or STANDARD_ABSENDER).replace('"', "")]
        if seit:
            krit += ["SINCE", seit.strftime("%d-%b-%Y") if hasattr(seit, "strftime") else str(seit)]
        typ, daten = verb.search(None, *krit)
        if typ != "OK":
            raise RuntimeError("Suche im Postfach fehlgeschlagen.")
        nummern = (daten[0] or b"").split()[-max_mails:]
        mails = []
        for n in nummern:
            typ, teil = verb.fetch(n, "(BODY.PEEK[])")     # PEEK: Mail bleibt ungelesen
            if typ == "OK" and teil and isinstance(teil[0], tuple):
                mails.append(mail_lesen(teil[0][1]))
        return mails
    finally:
        try:
            verb.logout()
        except Exception:
            pass


def auswerten_mails(mails):
    """-> (trades, nicht_erkannt) - nicht_erkannt nur mit Datum + Betreff (kein Text)."""
    trades, rest, gesehen = [], [], set()
    for m in mails:
        if m.get("id") in gesehen:
            continue
        gesehen.add(m.get("id"))
        t = erkennen(m)
        if t:
            trades.append(t)
        else:
            rest.append({"id": m.get("id"), "datum": m.get("datum"), "betreff": (m.get("betreff") or "")[:160]})
    trades.sort(key=lambda t: (t.get("datum") or "", t.get("id") or ""))
    return trades, rest


# ------------------------------------------------------------------------------------------ Speicher
def leer():
    return {"trades": [], "nicht_erkannt": [], "abgerufen": None, "absender": None}


def zusammenfuehren(d, trades, nicht_erkannt, absender=None, jetzt=None):
    """Neue Ergebnisse in den Speicher uebernehmen (je Mail-ID einmal; manuelle Korrekturen bleiben)."""
    d = bereinigen(d)
    alt = {t["id"]: t for t in d["trades"]}
    for t in trades:
        if t["id"] in alt and alt[t["id"]].get("manuell"):
            continue
        alt[t["id"]] = t
    ids = set(alt)
    rest = {x["id"]: x for x in d["nicht_erkannt"] + list(nicht_erkannt) if x.get("id") not in ids}
    return {"trades": sorted(alt.values(), key=lambda t: (t.get("datum") or "", t.get("id") or "")),
            "nicht_erkannt": sorted(rest.values(), key=lambda x: x.get("datum") or "")[-300:],
            "abgerufen": (jetzt or datetime.datetime.now()).isoformat(timespec="minutes"),
            "absender": absender or d.get("absender")}


FELDER = ("id", "datum", "art", "name", "isin", "wkn", "stueck", "kurs", "waehrung", "betrag", "stop", "ziel",
          "betreff", "vollstaendig", "manuell")


def bereinigen(d):
    d = d if isinstance(d, dict) else {}
    trades = []
    for t in d.get("trades") or []:
        if isinstance(t, dict) and t.get("id") and t.get("art") in (KAUF, VERKAUF):
            trades.append({f: t.get(f) for f in FELDER})
    rest = [{"id": x.get("id"), "datum": x.get("datum"), "betreff": str(x.get("betreff") or "")[:160]}
            for x in (d.get("nicht_erkannt") or []) if isinstance(x, dict) and x.get("id")]
    return {"trades": trades[-3000:], "nicht_erkannt": rest[-300:], "abgerufen": d.get("abgerufen"),
            "absender": d.get("absender")}


# ------------------------------------------------------------------------------------------ Auswertung
def bestand(trades):
    """Je Wertpapier: Bestand (Stueck), Durchschnittskurs (gleitend), realisierter G/V, Anzahl Kaeufe/Verkaeufe.
    Ohne Stueckzahl zaehlt ein Trade als Signal (Anzahl), aber nicht im Bestand."""
    pos = {}
    for t in sorted(trades, key=lambda t: t.get("datum") or ""):
        p = pos.setdefault(schluessel(t), {"schluessel": schluessel(t), "name": t.get("name"), "isin": t.get("isin"),
                                           "wkn": t.get("wkn"), "stueck": 0.0, "einstand": None, "realisiert": 0.0,
                                           "kaeufe": 0, "verkaeufe": 0, "erster": t.get("datum"),
                                           "letzter": t.get("datum"), "letzter_kurs": None})
        p["name"] = p["name"] or t.get("name")
        p["letzter"] = t.get("datum") or p["letzter"]
        p["letzter_kurs"] = t.get("kurs") or p["letzter_kurs"]
        s, k = t.get("stueck"), t.get("kurs")
        if t["art"] == KAUF:
            p["kaeufe"] += 1
            if s and k:
                alt = p["stueck"] * (p["einstand"] or 0)
                p["stueck"] += s
                p["einstand"] = (alt + s * k) / p["stueck"]
        else:
            p["verkaeufe"] += 1
            if s and k and p["stueck"] > 0:
                menge = min(s, p["stueck"])
                p["realisiert"] += menge * (k - (p["einstand"] or k))
                p["stueck"] -= menge
                if p["stueck"] <= 1e-9:
                    p["stueck"], p["einstand"] = 0.0, None
    return sorted(pos.values(), key=lambda p: p["letzter"] or "", reverse=True)


def monate(trades):
    """-> [(JJJJ-MM, kaeufe, verkaeufe, betrag_kauf, betrag_verkauf)]."""
    m = {}
    for t in trades:
        k = (t.get("datum") or "????-??")[:7]
        z = m.setdefault(k, [0, 0, 0.0, 0.0])
        i = 0 if t["art"] == KAUF else 1
        z[i] += 1
        z[2 + i] += t.get("betrag") or 0.0
    return [(k, *v) for k, v in sorted(m.items())]


def kennzahlen(trades):
    b = bestand(trades)
    return {"anzahl": len(trades), "kaeufe": sum(1 for t in trades if t["art"] == KAUF),
            "verkaeufe": sum(1 for t in trades if t["art"] == VERKAUF),
            "werte": len(b), "offen": sum(1 for p in b if p["stueck"] > 0),
            "realisiert": round(sum(p["realisiert"] for p in b), 2),
            "vollstaendig": sum(1 for t in trades if t.get("vollstaendig")),
            "erster": min((t["datum"] for t in trades if t.get("datum")), default=None),
            "letzter": max((t["datum"] for t in trades if t.get("datum")), default=None)}


# ------------------------------------------------------------------------------------------ Nachbilden (Simulation)
def nachbilden(trades, kapital=10000.0, je_trade=1000.0, gebuehr=1.0, teilverkauf_anteil=0.5):
    """SIMULATION einer Kopie-Strategie: jeder Kauf investiert je_trade EUR (ganze Stueck, solange Bargeld reicht),
    jeder Verkauf verkauft die ganze Position (Betreff/Text 'Teilverkauf' -> teilverkauf_anteil).
    Nur Trades mit Kurs. Keine echten Orders! -> {orders, endwert_bar, offen, realisiert, gebuehren, uebersprungen}."""
    bar, pos, orders, realisiert, gebuehren, ueber = float(kapital), {}, [], 0.0, 0.0, []
    for t in sorted(trades, key=lambda t: t.get("datum") or ""):
        k, key = t.get("kurs"), schluessel(t)
        if not k or k <= 0:
            ueber.append((t.get("datum"), t.get("name") or key, "kein Kurs"))
            continue
        p = pos.setdefault(key, {"name": t.get("name") or key, "stueck": 0, "einstand": 0.0, "kurs": k})
        p["kurs"] = k
        if t["art"] == KAUF:
            stk = int(min(je_trade, bar - gebuehr) // k)
            if stk < 1:
                ueber.append((t.get("datum"), p["name"], "zu wenig Bargeld"))
                continue
            bar -= stk * k + gebuehr
            gebuehren += gebuehr
            p["einstand"] = (p["einstand"] * p["stueck"] + stk * k) / (p["stueck"] + stk)
            p["stueck"] += stk
            orders.append({"datum": t.get("datum"), "art": KAUF, "name": p["name"], "stueck": stk, "kurs": k,
                           "betrag": round(stk * k, 2)})
        else:
            if p["stueck"] < 1:
                ueber.append((t.get("datum"), p["name"], "kein Bestand"))
                continue
            teil = "teilverkauf" in ((t.get("betreff") or "").lower())
            stk = max(1, int(p["stueck"] * teilverkauf_anteil)) if teil else p["stueck"]
            bar += stk * k - gebuehr
            gebuehren += gebuehr
            realisiert += stk * (k - p["einstand"])
            p["stueck"] -= stk
            orders.append({"datum": t.get("datum"), "art": VERKAUF, "name": p["name"], "stueck": stk, "kurs": k,
                           "betrag": round(stk * k, 2), "gv": round(stk * (k - p["einstand"]), 2)})
    offen = [{"name": p["name"], "stueck": p["stueck"], "einstand": round(p["einstand"], 4), "kurs": p["kurs"],
              "wert": round(p["stueck"] * p["kurs"], 2)} for p in pos.values() if p["stueck"] > 0]
    depot = sum(o["wert"] for o in offen)
    return {"orders": orders, "bar": round(bar, 2), "offen": offen, "depotwert": round(depot, 2),
            "gesamt": round(bar + depot, 2), "rendite": round((bar + depot) / kapital * 100 - 100, 2) if kapital else None,
            "realisiert": round(realisiert, 2), "gebuehren": round(gebuehren, 2), "uebersprungen": ueber}
