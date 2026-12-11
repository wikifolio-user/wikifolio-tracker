"""Abschlussbericht (FA-57, Abschnitt 49, Etappe 5d): 40 Kapitel als PDF, Excel und Managementpraesentation (PDF im
Folienformat 16:9). Die Kapitelliste ist ein Vorschlag dieser Anwendung (die Aufgabe nennt 40 Kapitel, aber keine
Titel). Jedes Kapitel zeigt nur erfasste bzw. berechnete Werte; fehlt etwas, steht dort ausdruecklich "nicht
erfasst" bzw. der Grund. Betraege aus dem Bewertungsteil (Kapitel 35-38) nur, wenn der Bewertungsteil entsperrt
uebergeben wird. Jede Seite: "Vertraulich – intern" und Stichtag. Kein KI- und kein Netzwerkaufruf.
"""
import datetime
import io

from handwerk import kataloge as K
from handwerk import werte as W

KAPITEL = (
    "Deckblatt und Vertraulichkeit", "Zusammenfassung", "Entscheidungsvorschlag und Entscheidung", "Stammdaten",
    "Aufnahmeform und Beteiligungsmodelle", "Prozessstand (Stufen und Freigaben)", "Unterlagen und Datenlage",
    "Datenqualität", "Gesamtscore und Bandbreite", "Teilscores", "Bereichsbewertung", "Red Flags",
    "Finanzen: Mehrjahresübersicht", "Kennzahlen", "Liquidität und Working Capital", "Finanzierung und Kapitaldienst",
    "Bereinigung E1–E6", "Inhaberabhängigkeit", "Ausfallsimulation Inhaber", "Zweite Führungsebene", "Personal",
    "Kultur", "Kunden und Aufträge", "Projekte und Gewährleistung", "Anlagen und Investitionsstau", "Besichtigung",
    "Recht, Steuern und Versicherungen", "Lieferanten und Einkauf", "Markt und Zukunft", "Synergien",
    "Strategic Fit", "Prozessreife und IT", "Risikoregister", "Maßnahmenplan", "Bewertung", "Kapitalbedarf und Grenzpreis",
    "Szenarien und Belastungsgrenzen", "Wertsteigerung und Rendite", "Integrationsplan",
    "Rückfragen, offene Punkte und Verlauf")
NICHT = "nicht erfasst"


def _e(x):
    return NICHT if x is None else f"{x:,.0f} €".replace(",", ".")


def _z(x, nach=0, einheit=""):
    return NICHT if x is None else (f"{x:,.{nach}f}".replace(",", "X").replace(".", ",").replace("X", ".")
                                    + (f" {einheit}" if einheit else ""))


def _fragen(a, praefixe):
    """Tabelle der Antworten zu Fragen mit diesen ID-Praefixen (nur erfasste bzw. begruendet markierte)."""
    zeilen = []
    for f in K.fragen():
        if f["id"].split("-")[0] not in praefixe:
            continue
        wo = a["antworten"].get(f["id"])
        if not wo:
            continue
        zeilen.append([f["id"], f["frage"], W.anzeige(wo), W.HERKUNFT.get(wo.get("herkunft"), "")])
    if not zeilen:
        return [("text", f"Zu {', '.join(praefixe)} ist nichts {NICHT}.".replace("nichts nicht erfasst",
                                                                              "noch nichts erfasst"))]
    return [("tabelle", ["ID", "Frage", "Antwort", "Herkunft"], zeilen)]


class _Ctx:
    def __init__(self, a, profil, teil):
        from handwerk import scoring as SC
        self.a, self.profil, self.teil = a, profil, teil
        self.e = SC.bewerten(a, profil)


# ---------------------------------------------------------------- Kapitel

def _k01(c):
    k = c.a["kopf"]
    t = [("text", f"Unternehmensakte {k['name']} – Vertraulich – intern."),
         ("text", f"Bewertungsstichtag: {k.get('bewertungsstichtag') or 'nicht gesetzt'} · erstellt "
                  f"{datetime.date.today().isoformat()}."),
         ("text", "Dieser Bericht enthält nur erfasste und deterministisch berechnete Werte. Er ist eine "
                  "Entscheidungsgrundlage; die Aufnahmeentscheidung treffen autorisierte Personen.")]
    if c.a.get("demo"):
        t.insert(0, ("text", "DEMO-DATEN – nicht real."))
    if not c.teil:
        t.append(("text", "Beträge aus dem Bewertungsteil sind nicht enthalten (Bewertungsteil nicht entsperrt)."))
    return t


def _k02(c):
    from handwerk import entscheidung as EN
    e, d = c.e, EN.daten(c.a)
    lo, hi = e["bandbreite"]
    return [("tabelle", ["Größe", "Wert"], [
        ["Gesamtscore", _z(e["score"])], ["Bandbreite", f"{_z(lo)} – {_z(hi)}"],
        ["Klassifizierung", e["klasse"] or NICHT], ["Datenqualität", _z(e["datenqualitaet"])],
        ["Nicht abschließend bewertbar", "; ".join(e["nicht_abschliessend"]) or "nein"],
        ["Existenzbedrohende Risiken", ", ".join(e.get("existenzbedrohend") or []) or "keine"],
        ["Entscheidung", (d.get("status") or "offen") + (" (endgültig)" if d.get("endgueltig") else "")]])]


def _k03(c):
    from handwerk import entscheidung as EN
    v = EN.vorschlag(c.a, c.profil, None, c.e)
    d = EN.daten(c.a)
    t = [("text", f"Vorschlag der Anwendung: {v['status']} (Regel: {v['regel']})."),
         ("tabelle", ["Bedingung", "trifft zu", "Hinweis", "Vorschlag"],
          [[z["bedingung"], {True: "ja", False: "nein", None: "nicht prüfbar"}[z["trifft"]], z["hinweis"],
            z["vorschlag"]] for z in v["zeilen"]])]
    if d.get("status"):
        t.append(("text", f"Entscheidung: {d['status']} – {d['von']} ({d['rolle']}), {d['am'][:10]}. Begründung: "
                          f"{d['begruendung']}" + (f" Auflagen: {d['auflagen']}" if d.get("auflagen") else "")))
        b = d.get("bestaetigung")
        t.append(("text", f"Bestätigt von {b['von']} am {b['am'][:10]}: {b['begruendung']}" if b
                  else "Nicht bestätigt – nicht endgültig."))
    else:
        t.append(("text", "Es ist noch kein Entscheidungsstatus gesetzt."))
    return t


def _k04(c):
    return _fragen(c.a, ("STA",))


def _k05(c):
    from handwerk import beteiligung as BT
    from handwerk.akte import AUFNAHMEFORMEN
    bt = BT.eignung(c.a, c.profil)
    form = AUFNAHMEFORMEN.get(c.a["kopf"].get("aufnahmeform"), c.a["kopf"].get("aufnahmeform") or NICHT)
    return [("text", f"Aufnahmeform: {form}. Akzeptiert (MOD-01): "
                     + ("nicht erfasst" if bt["akzeptiert"] is None else ", ".join(bt["akzeptiert"]) or "keines")),
            ("tabelle", ["Modell", "Noten", "Durchschnitt", "Empfehlung", "Hinweis"],
             [[z["modell"], f"{z['anzahl']}/{len(bt['merkmale'])}", _z(z["schnitt"], 2), z["empfehlung"], z["grund"]]
              for z in bt["zeilen"]])]


def _k06(c):
    from handwerk import prozess as P
    z = []
    for n in range(1, 11):
        s = c.a["stufen"][str(n)]
        fg = s.get("freigabe") or {}
        z.append([str(n), K.STUFEN[n], P.STATUS[s["status"]], f"{fg.get('von', '')} {fg.get('am', '')[:10]}".strip()])
    return [("tabelle", ["Stufe", "Bezeichnung", "Status", "Freigabe"], z)]


def _k07(c):
    dok = c.a.get("dokumente") or {}
    if not dok:
        return [("text", "Es sind keine Unterlagen erfasst.")]
    je = {}
    for v in dok.values():
        je[v.get("status", "")] = je.get(v.get("status", ""), 0) + 1
    return [("tabelle", ["Status", "Anzahl"], [[k, str(v)] for k, v in sorted(je.items())])]


def _k08(c):
    return [("text", f"Datenqualität {_z(c.e['datenqualitaet'])} von 100 (Anteil bewerteter Kriterien gewichtet nach "
                     "Herkunft, 06).")]


def _k09(c):
    lo, hi = c.e["bandbreite"]
    return [("text", f"Gesamtscore {_z(c.e['score'])}; Bandbreite {_z(lo)}–{_z(hi)} (offene Kriterien mit 0 bzw. 5). "
                     f"Klassifizierung roh: {c.e['klasse_roh'] or NICHT}; endgültig: {c.e['klasse'] or NICHT}"
                     + (f" ({'; '.join(c.e['deckel'])})" if c.e["deckel"] else "") + ".")]


def _k10(c):
    return [("tabelle", ["Teilscore", "Punkte", "Hinweis"],
             [[k, _z(t["punkte"]), t.get("grund") or t.get("hinweis", "")] for k, t in c.e["teilscores"].items()])]


def _k11(c):
    return [("tabelle", ["Bereich", "Name", "Punkte", "Abdeckung %", "bewertbar"],
             [[b, x["name"], _z(x["punkte"]), _z(x["abdeckung"]), "ja" if x["bewertbar"] else "nein"]
              for b, x in c.e["bereiche"].items()])]


def _k12(c):
    from handwerk import redflags as RF
    reg = RF.register(c.a)
    if not reg:
        return [("text", "Keine Red Flags im Register.")]
    return [("tabelle", ["ID", "Regel", "Titel", "Klasse", "Status", "erledigt"],
             [[x["id"], x["regel"] or "", x["titel"], str(x["klasse"]), RF.STATUS[x["status"]],
               "ja" if x.get("erledigt") else "nein"] for x in reg])]


def _k13(c):
    from handwerk import finanzen as F
    js = F.jahre(c.a)
    if not js:
        return [("text", "Es ist kein Geschäftsjahr erfasst.")]
    felder = (("umsatz", "Umsatz"), ("ebitda", "EBITDA"), ("ebit", "EBIT"), ("eigenkapital", "Eigenkapital"),
              ("liquide_mittel", "Liquide Mittel"))
    return [("tabelle", ["Position"] + [str(j) for j in js],
             [[lab] + [_e(F.wert(c.a, j, k)[0]) for j in js] for k, lab in felder])]


def _k14(c):
    from handwerk import finanzen as F
    from handwerk import kennzahlen as KZ
    js = F.jahre(c.a)
    if not js:
        return [("text", "Ohne Geschäftsjahr keine Kennzahlen.")]
    r = KZ.berechnen(c.a, js[-1])
    return [("tabelle", ["Kennzahl", "Einheit", f"Wert {js[-1]}", "Definition"],
             [[KZ.KENNZAHLEN[k][0], KZ.KENNZAHLEN[k][1],
               _z(v["wert"], 1) if v["wert"] is not None else "fehlt: " + ", ".join(v["fehlt"]), KZ.KENNZAHLEN[k][3]]
              for k, v in r.items()])]


def _k15(c):
    return _fragen(c.a, ("WC",))


def _k16(c):
    from handwerk import kennzahlen as KZ
    sd = KZ.schuldendienst(c.a)
    t = _fragen(c.a, ("FIN",))
    if sd:
        t.insert(0, ("text", "Kapitaldienst p. a.: " + _e(sd.get("kapitaldienst"))))
    return t


def _k17(c):
    from handwerk import finanzen as F
    from handwerk import normalisierung as N
    js = F.jahre(c.a)
    if not js:
        return [("text", "Ohne Geschäftsjahr keine Bereinigung.")]
    w = N.wasserfall(c.a, js[-1])["stufen"]
    t = [("tabelle", ["Stufe", f"Ergebnis {js[-1]}"], [[k, _e(v)] for k, v in w.items()])]
    b = N.liste(c.a)
    if b:
        t.append(("tabelle", ["ID", "Art", "Betrag", "wirkt auf"],
                  [[x["id"], x["art"], _e(x["betrag"]), x["wirkt_auf"]] for x in b]))
    return t


def _k18(c):
    from handwerk import organisation as O
    ix = O.index(c.a, c.profil)
    return [("text", f"Inhaberabhängigkeitsindex: {_z(ix['wert'])} ({ix.get('einstufung') or NICHT}"
                     + (", vorläufig" if ix.get("vorlaeufig") else "") + "; hoch = abhängig).")] + _fragen(c.a, ("INH",))


def _k19(c):
    from handwerk import organisation as O
    au = O.ausfall(c.a, c.profil)
    return [("tabelle", ["Dauer", "Umsatzrisiko", "Kostenrisiko", "Hinweis"],
             [[x["dauer"], _e(x.get("umsatz_risiko")), _e(x.get("kosten_risiko")), x.get("umsatz_grund", "")]
              for x in au["dauern"]])]


def _k20(c):
    return _fragen(c.a, ("FUE",))


def _k21(c):
    return _fragen(c.a, ("PER", "MIT"))


def _k22(c):
    return _fragen(c.a, ("KUL",))


def _k23(c):
    return _fragen(c.a, ("KUN", "AUF"))


def _k24(c):
    return _fragen(c.a, ("PRJ", "GEW"))


def _k25(c):
    from handwerk import anlagen as AN
    from handwerk import kennzahlen as KZ
    if not AN.liste(c.a):
        return [("text", "Anlagenverzeichnis leer.")] + _fragen(c.a, ("ANL",))
    h = AN.investitionsstau(c.a, KZ.stichtag(c.a))["horizonte"]
    return [("tabelle", ["Horizont Monate", "Investitionsstau"], [[str(k), _e(v)] for k, v in h.items()])] \
        + _fragen(c.a, ("ANL", "IMM"))


def _k26(c):
    return _fragen(c.a, ("BES", "BAU", "INT"))


def _k27(c):
    return _fragen(c.a, ("RE", "ST", "VER"))


def _k28(c):
    return _fragen(c.a, ("LIE",))


def _k29(c):
    return _fragen(c.a, ("MAR", "ZUK"))


def _k30(c):
    from handwerk import strategie as SG
    s = SG.synergien(c.a)
    if not s["vorhanden"]:
        return [("text", "Kein Synergieregister erfasst.")]
    return [("tabelle", ["Status", "gewichtet €/Jahr"], [[k, _e(v)] for k, v in s["je_status"].items()]),
            ("text", f"Negative Synergien: {_e(s['negativ_summe'])}; netto: {_e(s['netto'])}.")]


def _k31(c):
    return _fragen(c.a, ("SYN",))


def _k32(c):
    from handwerk import prozesse as PZ
    it = PZ.it_reifegrad(c.a)
    return [("text", f"IT-Reifegrad (Checkliste): {_z(it.get('min'))}–{_z(it.get('max'))} %; "
                     f"Kopfmonopole: {len(PZ.kopfmonopole(c.a))}.")] + _fragen(c.a, ("PRZ", "IT", "KPI"))


def _k33(c):
    from handwerk import risiken as RI
    au = RI.auswertung(c.a)
    if not au["zeilen"]:
        return [("text", "Keine Risiken erfasst.")]
    return [("text", f"Risikoscore {_z(au['score'])}; Erwartungswert offen {_e(au['erwartungswert_offen'])}."),
            ("tabelle", ["ID", "Kategorie", "Beschreibung", "W. %", "Erwartungswert", "max."],
             [[z["id"], z["kategorie"], z["beschreibung"], _z(z["wahrscheinlichkeit"]), _e(z["erwartungswert"]),
               _e(z["schaden_max"])] for z in au["zeilen"]])]


def _k34(c):
    from handwerk import risiken as RI
    m = RI.massnahmen(c.a)
    if not m:
        return [("text", "Keine Maßnahmen erfasst.")]
    t = [("tabelle", ["ID", "Titel", "Priorität", "verantwortlich", "Frist", "Freigabe"],
          [[x["id"], x["titel"], x["prioritaet"], x.get("verantwortlich", ""), x.get("frist", ""),
            RI.FREIGABE[x["freigabe"]]] for x in m])]
    g = RI.sperre(c.a)
    if g:
        t.append(("text", "Sperre: " + " ".join(g)))
    return t


def _ohne_teil(c):
    return [("text", "Bewertungsteil nicht entsperrt – Beträge nicht im Bericht.")] if not c.teil else None


def _k35(c):
    from handwerk import bewertung as BW
    x = _ohne_teil(c)
    if x:
        return x
    v = BW.verfahren(c.a, c.teil)
    return [("tabelle", ["Verfahren", "niedrig", "mittel", "hoch"],
             [[r["name"], _e(r["werte"]["niedrig"]), _e(r["werte"]["mittel"]), _e(r["werte"]["hoch"])]
              for r in v["verfahren"].values()])]


def _k36(c):
    from handwerk import bewertung as BW
    x = _ohne_teil(c)
    if x:
        return x
    kb = BW.kapitalbedarf(c.a, c.teil, c.profil)
    gp = BW.grenzpreis(c.a, c.teil, c.profil)
    return [("text", f"Kapitalbedarf-Spitze {_e(kb['spitze'])} (Monat {kb['monat_spitze'] or '—'}); Grenzpreis "
                     f"{_e(gp['grenzpreis']) if gp.get('grenzpreis') is not None else 'nicht berechenbar'}."), ("text", "Hinweise: " + "; ".join(kb["hinweise"] + gp["hinweise"]))]


def _k37(c):
    from handwerk import szenarien as SZ
    x = _ohne_teil(c)
    if x:
        return x
    sz = SZ.szenarien(c.a, c.teil)
    z = [[n, _e(r.get("ergebnis")), _e(r.get("liquiditaet")), _z(r.get("dscr"), 2)] for n, r in sz.items()
         if r["definiert"] and not r.get("fehlt")]
    sk = SZ.schocks(c.a, c.teil)["schocks"]
    t = [("tabelle", ["Szenario", "Ergebnis", "Liquidität", "DSCR"], z)] if z else \
        [("text", "Szenarien nicht berechenbar: " + "; ".join(SZ.basis(c.a, c.teil)["fehlt"]))]
    if sk:
        t.append(("tabelle", ["Schock", "Belastungsgrenze"],
                  [[f"{k} {v['name']}", (_z(v["grenze"], 2) + " " + v["einheit"]) if v["grenze"] is not None
                    else (v["grenze_text"] or v["grund"])] for k, v in sk.items()]))
    return t


def _k38(c):
    from handwerk import szenarien as SZ
    from handwerk import wertsteigerung as WS
    x = _ohne_teil(c)
    if x:
        return x
    ws = WS.auswertung(c.a, c.teil)
    base = SZ.szenarien(c.a, c.teil)["Base"]
    re = base.get("rendite") or {}
    summe = ("keine Hebel erfasst" if not ws["zeilen"] else _e(ws["summe"]) if ws["summe"] is not None
             else ws["grund"])
    return [("text", f"Wertsteigerung aller Hebel: {summe} "
                     f"(getrennt vom heutigen Ertragswert {_e(ws['heute'])})."),
            ("text", "Rendite Base: " + (f"IRR {_z(re['irr'] * 100, 1)} %" if re.get("irr") is not None
                                         else (re.get("grund") or NICHT)))]


def _k39(c):
    from handwerk import integration as IG
    s = IG.stand(c.a, c.profil)
    return [("tabelle", ["Phase", "erledigt", "Punkte"],
             [[ph, str(x["erledigt"]), str(len(x["zeilen"]))] for ph, x in s["phasen"].items()]),
            ("text", f"Prozesse zentralisiert: {s['zentral']}; ohne Festlegung: {len(s['offen_prozesse'])}.")]


def _k40(c):
    rf = c.a.get("rueckfragen") or []
    offen = [r for r in rf if r.get("status") == "offen"]
    return [("text", f"Rückfragen: {len(rf)}, davon offen {len(offen)}. Audit-Einträge: {len(c.a['audit'])}.")] + (
        [("tabelle", ["Nr", "Rückfrage", "an"], [[str(r.get("nr", "")), r.get("text", ""), r.get("an", "")]
                                                  for r in offen])] if offen else [])


FUNKTIONEN = [globals()[f"_k{i:02d}"] for i in range(1, 41)]


def inhalt(a, profil=None, teil=None):
    c = _Ctx(a, profil, teil)
    return [{"nr": i, "titel": t, "bloecke": f(c)} for i, (t, f) in enumerate(zip(KAPITEL, FUNKTIONEN), 1)]


# ---------------------------------------------------------------- Ausgabe

def _xml(t):
    from handwerk.export_inhaber import _xml as x
    return x(t)


def _fuss(a):
    return f"Vertraulich – intern · {a['kopf']['name']} · Stichtag {a['kopf'].get('bewertungsstichtag') or 'nicht gesetzt'}"


def pdf(a, profil=None, teil=None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    st = getSampleStyleSheet()
    klein = st["BodyText"].clone("klein", fontSize=8, leading=10)
    fuss = _fuss(a)

    def seite(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(14 * mm, 8 * mm, _xml(fuss))
        canvas.drawRightString(196 * mm, 8 * mm, f"Seite {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title="Abschlussbericht")
    el = []
    for k in inhalt(a, profil, teil):
        el.append(Paragraph(_xml(f"{k['nr']}. {k['titel']}"), st["Heading2"]))
        for b in k["bloecke"]:
            if b[0] == "text":
                el.append(Paragraph(_xml(b[1]), klein))
            else:
                daten = [[Paragraph(_xml(x), klein) for x in b[1]]] + \
                        [[Paragraph(_xml(str(x)[:500]), klein) for x in z] for z in b[2]]
                t = Table(daten, repeatRows=1, colWidths=[182 * mm / len(b[1])] * len(b[1]))
                t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE7F0"))]))
                el.append(t)
            el.append(Spacer(1, 2 * mm))
        if k["nr"] == 1:
            el.append(PageBreak())
    doc.build(el, onFirstPage=seite, onLaterPages=seite)
    return buf.getvalue()


def excel(a, profil=None, teil=None):
    """Ein Blatt je Kapitel; Werte als Text wie im PDF. Fusszeile 'Vertraulich – intern'."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    wb.remove(wb.active)
    for k in inhalt(a, profil, teil):
        ws = wb.create_sheet(f"{k['nr']:02d} {k['titel']}"[:31].replace("/", "-").replace(":", ""))
        ws.oddFooter.center.text = _fuss(a)
        ws["A1"] = f"{k['nr']}. {k['titel']}"
        ws["A1"].font = Font(bold=True, size=12)
        r = 3
        for b in k["bloecke"]:
            if b[0] == "text":
                ws.cell(r, 1, b[1])
                r += 2
                continue
            for i, h in enumerate(b[1], 1):
                ws.cell(r, i, h).font = Font(bold=True)
            for z in b[2]:
                r += 1
                for i, x in enumerate(z, 1):
                    ws.cell(r, i, str(x))
            r += 2
        ws.column_dimensions["A"].width = 18
        ws.column_dimensions["B"].width = 50
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FOLIEN = (2, 3, 10, 12, 33, 34, 36, 39)   # Managementpraesentation: Kernkapitel


def folien_pdf(a, profil=None, teil=None):
    """Managementpraesentation als PDF im Folienformat 16:9 (je Kernkapitel eine Folie, Tabellen gekuerzt)."""
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as cv
    breite, hoehe = 297 * mm, 167 * mm
    buf = io.BytesIO()
    c = cv.Canvas(buf, pagesize=(breite, hoehe))
    kap = {k["nr"]: k for k in inhalt(a, profil, teil)}
    for nr in FOLIEN:
        k = kap[nr]
        c.setFont("Helvetica-Bold", 18)
        c.drawString(15 * mm, hoehe - 20 * mm, _xml(k["titel"]))
        y = hoehe - 32 * mm
        c.setFont("Helvetica", 9)
        for b in k["bloecke"]:
            zeilen = [b[1]] if b[0] == "text" else [" · ".join(b[1])] + [" · ".join(str(x) for x in z) for z in b[2]]
            for t in zeilen:
                if y < 18 * mm:
                    break
                c.drawString(15 * mm, y, _xml(t)[:170])
                y -= 5 * mm
        c.setFont("Helvetica", 7)
        c.drawString(15 * mm, 8 * mm, _xml(_fuss(a)))
        c.showPage()
    c.save()
    return buf.getvalue()
