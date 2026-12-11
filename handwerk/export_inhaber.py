"""Fragebogen fuer den Inhaber (Excel/PDF) und Re-Import der Antworten (docs/handwerk/03_fragenkatalog.md 3.7).

Der Export wird gegen eine POSITIVLISTE gebaut: Er enthaelt nur Fragetexte, Antwortformat, die vom Inhaber
selbst stammenden Antworten, angeforderte Unterlagen mit Frist und Rueckfragen an den Inhaber. Noten,
Pruefereinschaetzungen, Scores, Preise, Bewertungsteil, Audit und interne Rueckfragen gehen nie hinaus.
Beim Import wird nichts still ueberschrieben: abweichende vorhandene Werte erscheinen als Konflikt.
"""
import datetime
import io

from handwerk import dokumente as D
from handwerk import kataloge as K
from handwerk import prozess as P
from handwerk import werte as W

INHABER_HERKUNFT = {"aussage_inhaber", "dokument"}
BLATT = "Fragebogen"
PDF_MAX_ZEICHEN = 600
SPALTEN = ["ID", "Bereich", "Frage", "Antwortformat", "Ihre Antwort", "Beleg / Dateiname", "Bemerkung"]
FORMAT = {
    "text": "Text", "zahl": "Zahl", "betrag": "Betrag in €", "prozent": "Prozent (0–100)", "jahr": "Jahr (JJJJ)",
    "datum": "Datum (TT.MM.JJJJ)", "janein": "ja / nein", "auswahl": "eine Option", "mehrfach": "Optionen mit ; trennen",
    "note05": "Einschätzung 0–5 mit Begründung", "liste": "Tabelle – als Text oder Anlage",
    "aufgabe": "Wer führt aus? Wer vertritt? Dokumentiert (ja/teilweise/nein)? Zeitanteil Inhaber %",
    "matrix": "als Anlage", "pruefpunkt": "Unterlage oder Erläuterung",
}
UNBEKANNT_WOERTER = {"unbekannt", "weiß nicht", "weiss nicht", "k.a.", "k. a.", "keine angabe"}


def fragen_fuer_export(a, stufen, nur_offene=True):
    """Fragen, die der Inhaber beantworten kann (erwartete Herkunft Dokument/Inhaber), gefiltert."""
    cl = P.cluster_der_akte(a)
    aus = []
    for f in K.fragen():
        if f["stufe"] not in stufen or f["erwartete_herkunft"] not in INHABER_HERKUNFT:
            continue
        if not K.passt_cluster(f, cl):
            continue
        wo = a["antworten"].get(f["id"])
        if nur_offene and W.ist_erledigt(wo):
            continue
        aus.append(f)
    return aus


def _vorbelegung(a, f):
    """Nur eigene Angaben des Inhabers/aus Dokumenten werden vorbelegt (Positivliste)."""
    wo = a["antworten"].get(f["id"])
    if not wo or wo.get("herkunft") not in INHABER_HERKUNFT or wo.get("status") != "erfasst":
        return ""
    w = wo.get("wert")
    if f["antworttyp"] == "pruefpunkt" and isinstance(w, dict):
        return ""                        # Status, Befund und Fachfreigabe sind interne Pruefergebnisse
    if isinstance(w, bool):
        return "ja" if w else "nein"
    if isinstance(w, dict):
        return W.anzeige(wo)
    if isinstance(w, list):
        if w and isinstance(w[0], dict):
            return " | ".join("; ".join(f"{k}: {v}" for k, v in z.items() if str(v).strip()) for z in w)
        return "; ".join(str(x) for x in w)
    return str(w)


def inhalt(a, stufen, nur_offene=True):
    """Reine Daten des Exports (fuer Excel, PDF und Tests) - nur Felder der Positivliste."""
    fr = fragen_fuer_export(a, stufen, nur_offene)
    zeilen = []
    for f in fr:
        fmt = FORMAT.get(f["antworttyp"], f["antworttyp"])
        if f["optionen_liste"]:
            fmt += ": " + " / ".join(f["optionen_liste"])
        elif f["id"] == "STA-10":
            fmt += ": siehe Blatt Gewerke"
        zeilen.append([f["id"], f["modul"], f["frage"], fmt, _vorbelegung(a, f), "", ""])
    unterlagen = [[d["id"], d["kategorie"], d["dokument"], _datum(d["frist"]), d["status"]]
                  for d in D.liste(a) if d["status"] in ("Angefordert", "Unvollständig", "Veraltet")]
    rueck = [[f"R-{r['nr']}", r["text"], r.get("frage_id", ""), ""]
             for r in a["rueckfragen"] if r["an"] == "inhaber" and r["status"] == "offen"]
    return {"betrieb": a["kopf"]["name"], "demo": bool(a.get("demo")), "erstellt": datetime.date.today().isoformat(),
            "stufen": sorted(stufen), "fragen": zeilen, "unterlagen": unterlagen, "rueckfragen": rueck}


def _datum(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else ""
    except ValueError:
        return iso


def excel(a, stufen, nur_offene=True):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    d = inhalt(a, stufen, nur_offene)
    wb = Workbook()
    ws = wb.active
    ws.title = BLATT
    kopf = f"Fragebogen für {d['betrieb']} – Stand {_datum(d['erstellt'])} – vertraulich"
    if d["demo"]:
        kopf = "DEMO-DATEN – nicht real. " + kopf
    ws.append([kopf])
    ws.append(["Bitte nur die Spalten „Ihre Antwort“, „Beleg“ und „Bemerkung“ ausfüllen. "
               "Wenn Sie etwas nicht wissen: „unbekannt“ eintragen und in „Bemerkung“ kurz begründen."])
    ws.append(SPALTEN)
    for z in d["fragen"]:
        ws.append(z)
    fett = Font(bold=True)
    for c in ws[3]:
        c.font = fett
        c.fill = PatternFill("solid", fgColor="DDE7F0")
    ws["A1"].font = Font(bold=True, size=12)
    for col, breite in zip("ABCDEFG", (10, 18, 60, 28, 40, 22, 30)):
        ws.column_dimensions[col].width = breite
    for row in ws.iter_rows(min_row=4):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A4"

    u = wb.create_sheet("Unterlagen")
    u.append(["ID", "Kategorie", "Unterlage", "Frist", "Status"])
    for z in d["unterlagen"]:
        u.append(z)
    u.column_dimensions["C"].width = 70
    r = wb.create_sheet("Rückfragen")
    r.append(["Nr", "Rückfrage", "Bezug", "Ihre Antwort"])
    for z in d["rueckfragen"]:
        r.append(z)
    r.column_dimensions["B"].width = 70
    r.column_dimensions["D"].width = 50
    g = wb.create_sheet("Gewerke")
    g.append(["ID", "Gewerk"])
    for x in K.gewerke():
        g.append([x["id"], x["gewerk"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf(a, stufen, nur_offene=True):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    d = inhalt(a, stufen, nur_offene)
    st = getSampleStyleSheet()
    klein = st["BodyText"].clone("klein", fontSize=8, leading=10)

    def p(t):
        return Paragraph(_xml(t), klein)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title="Fragebogen")
    el = []
    if d["demo"]:
        el.append(Paragraph("<b>DEMO-DATEN – nicht real</b>", st["Heading3"]))
    el.append(Paragraph(_xml(f"Fragebogen für {d['betrieb']}"), st["Heading2"]))
    el.append(Paragraph(_xml(f"Stand {_datum(d['erstellt'])} – vertraulich. Wenn Sie etwas nicht wissen, schreiben "
                             "Sie „unbekannt“ und begründen Sie kurz."), klein))
    el.append(Spacer(1, 4 * mm))
    daten = [[p("ID"), p("Frage"), p("Format"), p("Ihre Antwort")]]
    for z in d["fragen"]:
        vb = str(z[4] or "")
        if len(vb) > PDF_MAX_ZEICHEN:                  # lange Listen (z. B. Mitarbeiterliste) sprengen die PDF-Seite
            vb = vb[:PDF_MAX_ZEICHEN].rstrip() + " … (vollständig in der Excel-Datei)"
        daten.append([p(z[0]), p(z[2]), p(z[3]), p(vb)])
    t = Table(daten, colWidths=[16 * mm, 80 * mm, 40 * mm, 46 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE7F0"))]))
    el.append(t)
    if d["unterlagen"]:
        el.append(Spacer(1, 5 * mm))
        el.append(Paragraph("Angeforderte Unterlagen", st["Heading3"]))
        u = [[p("Unterlage"), p("Frist")]] + [[p(z[2]), p(z[3])] for z in d["unterlagen"]]
        tu = Table(u, colWidths=[150 * mm, 32 * mm], repeatRows=1)
        tu.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey)]))
        el.append(tu)
    if d["rueckfragen"]:
        el.append(Spacer(1, 5 * mm))
        el.append(Paragraph("Rückfragen", st["Heading3"]))
        r = [[p("Nr"), p("Rückfrage"), p("Ihre Antwort")]] + [[p(z[0]), p(z[1]), p("")] for z in d["rueckfragen"]]
        tr = Table(r, colWidths=[14 * mm, 100 * mm, 68 * mm], repeatRows=1)
        tr.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey)]))
        el.append(tr)
    doc.build(el)
    return buf.getvalue()


def _xml(t):
    t = str(t or "")
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return "".join(c if ord(c) < 0x2000 or c in "–—„“”‘’…€•" else "?" for c in t)


# ---------------------------------------------------------------- Re-Import

def _parse(f, roh):
    """(wert, fehler). roh ist ein Zelleninhalt."""
    typ = f["antworttyp"]
    if isinstance(roh, (datetime.datetime, datetime.date)):
        d = roh.date() if isinstance(roh, datetime.datetime) else roh
        return (d.isoformat() if typ == "datum" else d.year if typ == "jahr" else str(d)), None
    s = str(roh).strip()
    if typ in ("zahl", "betrag", "prozent", "jahr"):
        x = W.parse_zahl(s)
        if x is None:
            return None, "keine Zahl"
        if typ == "prozent" and not 0 <= x <= 100:
            return None, "Prozent außerhalb 0–100"
        if typ == "jahr":
            if not 1800 <= x <= 2200:
                return None, "kein Jahr"
            return int(x), None
        return x, None
    if typ == "janein":
        k = s.lower()
        if k in ("ja", "j", "yes", "x", "true", "1"):
            return True, None
        if k in ("nein", "n", "no", "false", "0"):
            return False, None
        return None, "ja oder nein erwartet"
    if typ == "datum":
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
            try:
                return datetime.datetime.strptime(s, fmt).date().isoformat(), None
            except ValueError:
                pass
        return None, "Datum TT.MM.JJJJ erwartet"
    if typ == "auswahl" and f["optionen_liste"]:
        treffer = [o for o in f["optionen_liste"] if o.lower() == s.lower()]
        return (treffer[0], None) if treffer else (None, "keine der Optionen")
    if typ == "auswahl" and f["id"] == "STA-10":
        ids = {g["id"] for g in K.gewerke()}
        namen = {g["gewerk"].lower(): g["id"] for g in K.gewerke()}
        if s.upper() in ids:
            return s.upper(), None
        return (namen[s.lower()], None) if s.lower() in namen else (None, "Gewerk nicht im Katalog")
    if typ == "mehrfach" and f["optionen_liste"]:
        teile = [t.strip() for t in s.replace(",", ";").split(";") if t.strip()]
        gueltig = [o for o in f["optionen_liste"] if o.lower() in {t.lower() for t in teile}]
        if len(gueltig) != len(teile):
            return None, "unbekannte Option"
        return gueltig, None
    return s, None                                 # Text, Listen und Aufgaben: Rohtext (Pruefer strukturiert)


def importieren(a, xlsx_bytes):
    """Liest einen ausgefuellten Fragebogen. Ergebnis: Liste von Vorschlaegen
    {id, frage, wert_objekt|None, alt_anzeige, neu_anzeige, konflikt, fehler, gleich}. Schreibt nichts."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    except Exception as e:                         # beschaedigte oder falsche Datei
        raise ValueError("Datei ist keine lesbare Excel-Datei.") from e
    if BLATT not in wb.sheetnames:
        raise ValueError(f"Blatt „{BLATT}“ fehlt – ist das ein exportierter Fragebogen?")
    erlaubt = {f["id"]: f for f in K.fragen() if f["erwartete_herkunft"] in INHABER_HERKUNFT}
    vorschlaege = []
    kopf_gefunden = False
    for row in wb[BLATT].iter_rows(values_only=True):
        row = list(row) + [None] * 7
        if not kopf_gefunden:
            kopf_gefunden = [str(x or "").strip() for x in row[:7]] == SPALTEN
            continue
        fid = str(row[0] or "").strip()
        roh, beleg, bem = row[4], str(row[5] or "").strip(), str(row[6] or "").strip()
        if not fid or roh is None or not str(roh).strip():
            continue
        f = erlaubt.get(fid)
        if not f:
            vorschlaege.append({"id": fid, "frage": "", "wert_objekt": None, "alt_anzeige": "", "neu_anzeige": str(roh),
                                "konflikt": False, "gleich": False, "fehler": "unbekannte oder nicht freigegebene Frage"})
            continue
        if str(roh).strip().lower() in UNBEKANNT_WOERTER:
            wo = W.wert(status="unbekannt", herkunft="aussage_inhaber", begruendung=bem or "laut Inhaber unbekannt",
                        beleg=beleg)
            fehler = None
        else:
            wert, fehler = _parse(f, roh)
            wo = None if fehler else W.wert(wert, herkunft="aussage_inhaber", beleg=beleg,
                                            begruendung=bem, sicherheit="mittel")
        alt = a["antworten"].get(fid)
        gleich = bool(wo and alt and P._vergleichbar(alt)["wert"] == wo["wert"]
                      and alt.get("status") == wo["status"])
        konflikt = bool(wo and alt and W.ist_erledigt(alt) and not gleich)
        vorschlaege.append({"id": fid, "frage": f["frage"], "wert_objekt": wo, "alt_anzeige": W.anzeige(alt, ""),
                            "neu_anzeige": W.anzeige(wo, str(roh)), "konflikt": konflikt, "gleich": gleich,
                            "fehler": fehler})
    if not kopf_gefunden:
        raise ValueError("Kopfzeile des Fragebogens nicht gefunden.")
    return vorschlaege


def uebernehmen(a, vorschlaege, ids, *, nutzer, rolle=""):
    """Uebernimmt die ausgewaehlten Vorschlaege (Herkunft: Inhaberaussage). Gibt die Anzahl zurueck."""
    n = 0
    for v in vorschlaege:
        if v["id"] in ids and v["wert_objekt"] and not v["fehler"] and not v["gleich"]:
            if P.antwort_setzen(a, v["id"], v["wert_objekt"], nutzer=nutzer, rolle=rolle):
                n += 1
    return n
