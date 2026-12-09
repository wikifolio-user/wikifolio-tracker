"""Board-Bericht der Firmenbewertung als PDF (A4 quer) - komplett lokal mit reportlab, ohne KI und ohne Netzwerk.

Seiten: 1 Deckblatt (vertraulich) · 2 Executive Summary · 3 Finanzentwicklung · 4 Bilanzstruktur und Kennzahlen ·
5 Unternehmenswert · 6 Checkliste · 7 Prüfhinweise und Methodik · 8–9 Anhang (alle Zahlen).
Es wird nichts neu bewertet: Der Bericht nimmt genau die Ergebnisse der Ansicht (firmenwert, bilanz_board).
"""
from __future__ import annotations

import datetime
import html
import io

import bilanz_board as BRD
import bilanz_import as I
import firmenwert as F

# Standardschrift Helvetica (WinAnsi/cp1252) kennt diese Zeichen nicht
_ERSATZ = {"−": "-", "→": "->", "≈": "ca.", "≥": ">=", "≤": "<=", "×": "x", "÷": "/", "•": "-", "▲": "+",
           "▼": "-", "✓": "", "⚠": "", "️": "", "🟢": "", "🟡": "", "🔴": "",}

NAVY = "#0B1B3F"
NAVY2 = "#132A5E"
AKZENT = "#2F6FED"
TUERKIS = "#14B8A6"
VIOLETT = "#7C3AED"
GOLD = "#D97706"
TINTE = "#0F172A"
GRAU = "#64748B"
HELLGRAU = "#94A3B8"
LINIE = "#E2E8F0"
FLAECHE = "#F5F7FB"
STUFE_FARBE = {"gut": "#059669", "neutral": "#D97706", "kritisch": "#DC2626", None: "#94A3B8"}
# Reihenfolge der Positionen im Anhang: Aktiva, Passiva, GuV
POSITIONEN = ["anlagevermoegen", "umlaufvermoegen", "vorraete", "forderungen", "liquide_mittel", "bilanzsumme",
              "eigenkapital", "rueckstellungen", "verbindlichkeiten", "verbindlichkeiten_kurzfristig",
              "verbindlichkeiten_langfristig", "bankverbindlichkeiten", "umsatz", "personalaufwand", "abschreibungen",
              "ebitda", "ebit", "zinsaufwand", "steuern", "jahresueberschuss"]


# --------------------------------------------------------------------------------------------- Formate
def _roh(text) -> str:
    s = str(text if text is not None else "")
    for a, b in _ERSATZ.items():
        s = s.replace(a, b)
    return s.encode("cp1252", "ignore").decode("cp1252")


def _t(text) -> str:
    return html.escape(_roh(text))


def _de(x, n=1) -> str:
    if x is None:
        return "–"
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _eur(x) -> str:
    return "–" if x is None else f"{_de(x, 0)} €"


def _kurz(x) -> str:
    if x is None:
        return "–"
    a = abs(x)
    if a >= 1e6:
        return f"{_de(x / 1e6, 2)} Mio. €"
    if a >= 1e3:
        return f"{_de(x / 1e3, 0)} Tsd. €"
    return f"{_de(x, 0)} €"


def _wert(x, einheit) -> str:
    if x is None:
        return "–"
    if einheit == "€":
        return _eur(x)
    if einheit == "x":
        return f"{_de(x)}-fach"
    if einheit == "J.":
        return f"{_de(x)} J."
    return f"{_de(x)} %"


def dateiname(firma: str, jahr, heute=None) -> str:
    sauber = "".join(c if c.isalnum() or c in "-" else "_" for c in (firma or "Firma"))[:40].strip("_") or "Firma"
    return f"Board-Bericht_{sauber}_{jahr}_{(heute or datetime.date.today()).isoformat()}.pdf"


# --------------------------------------------------------------------------------------------- Grafiken
def _farbe(h):
    from reportlab.lib import colors
    return colors.HexColor(h)


def _balken(kategorien, reihen, breite, hoehe, linie=None):
    """Gruppiertes Balkendiagramm mit Werten ueber den Balken; reihen = [(Name, Werte, Farbe)];
    linie = (Name, Werte in %, Farbe) als Linie im oberen Band mit eigenen Beschriftungen."""
    from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
    d = Drawing(breite, hoehe)
    unten, oben = 26, hoehe - 26
    band = (oben - unten) * (0.62 if linie else 0.86)
    alle = [v for _, w, _ in reihen for v in w if v is not None]
    hoch = max([abs(v) for v in alle] + [1])
    n_kat, n_r = len(kategorien), len(reihen)
    gruppe = (breite - 20) / max(n_kat, 1)
    bb = min(gruppe * 0.7 / max(n_r, 1), 60)
    d.add(Line(10, unten, breite - 10, unten, strokeColor=_farbe(LINIE), strokeWidth=1))
    mitten = []
    for i, kat in enumerate(kategorien):
        x0 = 10 + i * gruppe + (gruppe - bb * n_r) / 2
        mitten.append(10 + i * gruppe + gruppe / 2)
        for r, (_, werte, farbe) in enumerate(reihen):
            v = werte[i]
            if v is None:
                continue
            h = max(abs(v) / hoch * band, 0.5)
            y = unten if v >= 0 else unten - h
            d.add(Rect(x0 + r * bb, y, bb - 3, h, fillColor=_farbe(farbe), strokeColor=None, rx=2, ry=2))
            d.add(String(x0 + r * bb + (bb - 3) / 2, unten + (h if v >= 0 else 0) + 4, _roh(_kurz(v)),
                         fontName="Helvetica", fontSize=7.5, fillColor=_farbe(GRAU), textAnchor="middle"))
        d.add(String(mitten[-1], unten - 14, str(kat), fontName="Helvetica-Bold", fontSize=9,
                     fillColor=_farbe(TINTE), textAnchor="middle"))
    if linie:
        name, werte, farbe = linie
        w = [v for v in werte if v is not None]
        if w:
            lo, hi = min(w + [0]), max(w + [1])
            y0, y1 = unten + band + 22, oben - 8
            pts = []
            for x, v in zip(mitten, werte):
                if v is None:
                    continue
                y = y0 + (v - lo) / ((hi - lo) or 1) * (y1 - y0)
                pts.append((x, y, v))
            if len(pts) > 1:
                d.add(PolyLine([c for x, y, _ in pts for c in (x, y)], strokeColor=_farbe(farbe), strokeWidth=2.2))
            for x, y, v in pts:
                d.add(Circle(x, y, 3.2, fillColor=_farbe(farbe), strokeColor=_farbe("#FFFFFF"), strokeWidth=1))
                d.add(String(x, y + 7, f"{_de(v)} %", fontName="Helvetica-Bold", fontSize=8,
                             fillColor=_farbe(farbe), textAnchor="middle"))
    # Legende
    x = 12
    for name, _, farbe in reihen + ([linie] if linie else []):
        d.add(Rect(x, hoehe - 10, 8, 8, fillColor=_farbe(farbe), strokeColor=None, rx=1.5, ry=1.5))
        d.add(String(x + 12, hoehe - 9, _roh(name), fontName="Helvetica", fontSize=8, fillColor=_farbe(GRAU)))
        x += 16 + len(name) * 4.6
    return d


def _korridor(zeilen, kaufpreis, breite, hoehe_zeile=30):
    """Football-Field: zeilen = [(Name, von, bis, Farbe, hervorheben)]; Kaufpreis als gestrichelte Linie."""
    from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
    links, rechts = 130, 20
    hoehe = len(zeilen) * hoehe_zeile + 34
    d = Drawing(breite, hoehe)
    werte = [v for z in zeilen for v in z[1:3]] + ([kaufpreis] if kaufpreis else [])
    lo, hi = min(werte), max(werte)
    rand = (hi - lo) * 0.1 or abs(hi) * 0.1 or 1
    lo, hi = lo - rand, hi + rand
    spur = breite - links - rechts

    def px(v):
        return links + (v - lo) / (hi - lo) * spur

    for i, (name, a, b, farbe, hervor) in enumerate(zeilen):
        y = hoehe - 30 - i * hoehe_zeile
        d.add(Line(links, y - 8, breite - rechts, y - 8, strokeColor=_farbe(LINIE), strokeWidth=0.5))
        d.add(String(0, y, _roh(name), fontName="Helvetica-Bold" if hervor else "Helvetica", fontSize=9,
                     fillColor=_farbe(TINTE if hervor else GRAU)))
        if px(b) - px(a) < 3:
            x = px(a)
            d.add(Polygon([x, y + 9, x + 6, y + 3, x, y - 3, x - 6, y + 3], fillColor=_farbe(farbe), strokeColor=None))
            d.add(String(x + 10, y, _roh(_kurz(a)), fontName="Helvetica", fontSize=8, fillColor=_farbe(GRAU)))
        else:
            h = 12 if hervor else 9
            d.add(Rect(px(a), y + 3 - h / 2, px(b) - px(a), h, fillColor=_farbe(farbe), strokeColor=None,
                       rx=h / 2, ry=h / 2))
            d.add(String(px(a) - 4, y, _roh(_kurz(a)), fontName="Helvetica", fontSize=8, fillColor=_farbe(GRAU),
                         textAnchor="end"))
            d.add(String(px(b) + 4, y, _roh(_kurz(b)), fontName="Helvetica", fontSize=8, fillColor=_farbe(GRAU)))
    if kaufpreis:
        x = px(kaufpreis)
        d.add(Line(x, 4, x, hoehe - 12, strokeColor=_farbe("#DC2626"), strokeWidth=1.6, strokeDashArray=[4, 3]))
        d.add(String(x, hoehe - 10, _roh(f"Kaufpreis {_kurz(kaufpreis)}"), fontName="Helvetica-Bold", fontSize=8.5,
                     fillColor=_farbe("#DC2626"), textAnchor="middle"))
    return d


def _struktur(s, breite):
    """Aktiva/Passiva als gestapelte Balken in % der Bilanzsumme."""
    from reportlab.graphics.shapes import Drawing, Rect, String
    farben = {"Anlagevermögen": AKZENT, "Umlaufvermögen": TUERKIS, "Sonstige Aktiva": HELLGRAU,
              "Eigenkapital": "#059669", "Rückstellungen": GOLD, "Verbindlichkeiten": "#DC2626"}
    d = Drawing(breite, 120)
    links, spur = 60, breite - 70
    for i, (seite, teile) in enumerate((("Aktiva", s["aktiva"]), ("Passiva", s["passiva"]))):
        y = 76 - i * 52
        d.add(String(0, y + 10, seite, fontName="Helvetica-Bold", fontSize=9.5, fillColor=_farbe(TINTE)))
        x = links
        for name, _, pct in teile:
            w = max(pct, 0) / 100 * spur
            d.add(Rect(x, y, w, 30, fillColor=_farbe(farben.get(name, HELLGRAU)), strokeColor=_farbe("#FFFFFF"),
                       strokeWidth=1))
            if pct >= 9:
                d.add(String(x + w / 2, y + 18, _roh(name), fontName="Helvetica-Bold", fontSize=7.5,
                             fillColor=_farbe("#FFFFFF"), textAnchor="middle"))
                d.add(String(x + w / 2, y + 7, f"{_de(pct, 0)} %", fontName="Helvetica", fontSize=7.5,
                             fillColor=_farbe("#FFFFFF"), textAnchor="middle"))
            x += w
    return d


def _sparkline(reihe, farbe, breite=120, hoehe=26):
    from reportlab.graphics.shapes import Circle, Drawing, PolyLine
    d = Drawing(breite, hoehe)
    if len(reihe) < 2:
        return d
    w = [v for _, v in reihe]
    lo, hi = min(w), max(w)
    sp = (hi - lo) or 1
    pts = [(i / (len(w) - 1) * (breite - 6) + 3, 3 + (v - lo) / sp * (hoehe - 6)) for i, v in enumerate(w)]
    d.add(PolyLine([c for p in pts for c in p], strokeColor=_farbe(farbe), strokeWidth=1.8))
    d.add(Circle(*pts[-1], 2.4, fillColor=_farbe(farbe), strokeColor=None))
    return d


# --------------------------------------------------------------------------------------------- Bericht
def bericht(firma, branche, jahre, wj, kennz, kom, bew, hinweise, tr=None, quali=None, annahmen=None,
            erstellt=None) -> bytes:
    """-> PDF als Bytes. quali = {checklisten_key: stufe}, annahmen = Eingaben aus dem Tab Unternehmenswert."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer,
                                    Table, TableStyle, Frame, BaseDocTemplate)

    bew = bew or {}
    tr = tr or {}
    erstellt = erstellt or datetime.date.today()
    firma = (firma or "").strip() or "Unternehmen"
    seite_b, seite_h = landscape(A4)
    rand = 16 * mm
    breite = seite_b - 2 * rand
    stufe, titel, satz = BRD.urteil(jahre, wj, kom)
    zaehler = BRD.ampel_zaehler(kom)
    zeitraum = f"{jahre[0]}–{jahre[-1]}" if len(jahre) > 1 else str(jahre[-1])

    # ---------------------------------------------------------------- Stile
    def stil(name, **kw):
        basis = dict(fontName="Helvetica", fontSize=9.5, leading=13, textColor=_farbe(TINTE), alignment=TA_LEFT)
        basis.update(kw)
        return ParagraphStyle(name, **basis)

    S = {
        "eyebrow": stil("eyebrow", fontName="Helvetica-Bold", fontSize=8, textColor=_farbe(AKZENT), leading=10),
        "h1": stil("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=2),
        "lead": stil("lead", fontSize=10.5, leading=15, textColor=_farbe(GRAU)),
        "h2": stil("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=6, spaceAfter=4),
        "text": stil("text"),
        "klein": stil("klein", fontSize=8, leading=10.5, textColor=_farbe(GRAU)),
        "zelle": stil("zelle", fontSize=8.5, leading=11),
        "zelle_b": stil("zelle_b", fontName="Helvetica-Bold", fontSize=8.5, leading=11),
        "kpi_t": stil("kpi_t", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=_farbe(GRAU)),
        "kpi_w": stil("kpi_w", fontName="Helvetica-Bold", fontSize=17, leading=20),
        "kpi_d": stil("kpi_d", fontSize=8, leading=10, textColor=_farbe(GRAU)),
        "liste": stil("liste", fontSize=9.5, leading=13, leftIndent=12, bulletIndent=0, spaceAfter=3),
    }

    def P(text, s="text"):
        return Paragraph(text, S[s])

    def kopf(eyebrow, titel_, lead=None):
        teile = [P(_t(eyebrow.upper()), "eyebrow"), Spacer(1, 3), P(_t(titel_), "h1")]
        if lead:
            teile.append(P(_t(lead), "lead"))
        teile.append(Spacer(1, 8))
        return teile

    def tabelle(daten, spalten, kopfzeile=True, zebra=True, ausrichtung=None, extra=None):
        t = Table(daten, colWidths=spalten, repeatRows=1 if kopfzeile else 0)
        st = [("FONT", (0, 0), (-1, -1), "Helvetica", 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), _farbe(TINTE)),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.4, _farbe(LINIE))]
        if kopfzeile:
            st += [("BACKGROUND", (0, 0), (-1, 0), _farbe(NAVY)), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                   ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8)]
        if zebra:
            for r in range(1 if kopfzeile else 0, len(daten)):
                if r % 2 == 0:
                    st.append(("BACKGROUND", (0, r), (-1, r), _farbe(FLAECHE)))
        for spalte in (ausrichtung or []):
            st.append(("ALIGN", (spalte, 0), (spalte, -1), "RIGHT"))
        t.setStyle(TableStyle(st + (extra or [])))
        return t

    def karte(inhalt, farbe=LINIE, hintergrund="#FFFFFF", breite_=None, linke_leiste=None):
        t = Table([[inhalt]], colWidths=[breite_] if breite_ else None)
        st = [("BOX", (0, 0), (-1, -1), 0.8, _farbe(farbe)), ("BACKGROUND", (0, 0), (-1, -1), _farbe(hintergrund)),
              ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
              ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if linke_leiste:
            st.append(("LINEBEFORE", (0, 0), (0, -1), 4, _farbe(linke_leiste)))
        t.setStyle(TableStyle(st))
        return t

    # ---------------------------------------------------------------- Seitenrahmen
    def deckblatt(c, doc):
        c.saveState()
        c.setFillColor(_farbe(NAVY))
        c.rect(0, 0, seite_b, seite_h, stroke=0, fill=1)
        c.setFillColor(_farbe(NAVY2))
        c.circle(seite_b - 60, seite_h + 40, 260, stroke=0, fill=1)
        c.setFillColor(_farbe(AKZENT))
        c.rect(0, 0, 10, seite_h, stroke=0, fill=1)
        c.setFillColor(_farbe(TUERKIS))
        c.rect(rand, seite_h - 64, 64, 4, stroke=0, fill=1)
        c.setFillColor(_farbe("#9DB7FF"))
        c.setFont("Helvetica-Bold", 10)
        c.drawString(rand, seite_h - 84, _roh("VERTRAULICH  ·  BOARD-BERICHT"))
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 38)
        c.drawString(rand, seite_h / 2 + 40, _roh(firma)[:44])
        c.setFont("Helvetica", 18)
        c.setFillColor(_farbe("#C7D2FE"))
        c.drawString(rand, seite_h / 2 + 8, _roh("Bilanzauswertung und Firmenbewertung"))
        c.setFont("Helvetica", 11)
        c.setFillColor(_farbe("#A5B4FC"))
        unter = f"Geschäftsjahre {zeitraum}" + (f"  ·  {branche}" if branche else "") + \
            f"  ·  erstellt am {erstellt.strftime('%d.%m.%Y')}"
        c.drawString(rand, seite_h / 2 - 16, _roh(unter))
        # Urteil-Plakette
        x, y = rand, seite_h / 2 - 92
        c.setFillColor(_farbe("#0F2350"))
        c.roundRect(x, y, 330, 52, 10, stroke=0, fill=1)
        c.setFillColor(_farbe(STUFE_FARBE[stufe]))
        c.circle(x + 26, y + 26, 9, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(x + 46, y + 30, _roh(f"Gesamtbild: {titel}"))
        c.setFont("Helvetica", 9)
        c.setFillColor(_farbe("#C7D2FE"))
        c.drawString(x + 46, y + 15, _roh(f"{zaehler['gut']} gut · {zaehler['neutral']} beobachten · "
                                          f"{zaehler['kritisch']} kritisch (Faustregeln)"))
        if "spanne" in bew:
            x2 = x + 350
            c.setFillColor(_farbe("#0F2350"))
            c.roundRect(x2, y, 300, 52, 10, stroke=0, fill=1)
            c.setFillColor(_farbe("#99F6E4"))
            c.setFont("Helvetica", 9)
            c.drawString(x2 + 16, y + 32, _roh("Wertspanne Eigenkapital"))
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 14)
            c.drawString(x2 + 16, y + 14, _roh(f"{_kurz(bew['spanne'][0])} – {_kurz(bew['spanne'][1])}"))
        c.setFont("Helvetica", 7.5)
        c.setFillColor(_farbe("#8EA0D0"))
        c.drawString(rand, 26, _roh("Lokal erstellt, ohne KI. Entscheidungshilfe nach vereinfachten Verfahren und "
                                    "Faustregeln – keine Bewertung nach IDW S1, keine Steuer-, Rechts- oder "
                                    "Anlageberatung, ersetzt keine Due Diligence."))
        c.restoreState()

    def rahmen(c, doc):
        c.saveState()
        c.setFillColor(_farbe(NAVY))
        c.rect(0, seite_h - 6, seite_b, 6, stroke=0, fill=1)
        c.setFillColor(_farbe(AKZENT))
        c.rect(0, seite_h - 6, 120, 6, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 7.5)
        c.setFillColor(_farbe(GRAU))
        c.drawString(rand, seite_h - 22, _roh(f"{firma.upper()}  ·  FIRMENBEWERTUNG {zeitraum}"))
        c.drawRightString(seite_b - rand, seite_h - 22, _roh("VERTRAULICH"))
        c.setStrokeColor(_farbe(LINIE))
        c.setLineWidth(0.6)
        c.line(rand, 30, seite_b - rand, 30)
        c.setFont("Helvetica", 7)
        c.setFillColor(_farbe(HELLGRAU))
        c.drawString(rand, 19, _roh("Entscheidungshilfe aus den eingereichten Abschlüssen – keine Beratung, "
                                    "ersetzt keine Due Diligence. Lokal erstellt, ohne KI."))
        c.restoreState()

    class Nummeriert(rl_canvas.Canvas):
        """Seitenzahl 'Seite x von y' (zweiter Durchlauf ueber gespeicherte Seitenzustaende)."""

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._seiten = []

        def showPage(self):
            self._seiten.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._seiten)
            for zustand in self._seiten:
                self.__dict__.update(zustand)
                if self._pageNumber > 1:
                    self.setFont("Helvetica", 7.5)
                    self.setFillColor(_farbe(GRAU))
                    self.drawRightString(seite_b - rand, 19, f"Seite {self._pageNumber} von {n}")
                super().showPage()
            super().save()

    puffer = io.BytesIO()
    doc = BaseDocTemplate(puffer, pagesize=(seite_b, seite_h), leftMargin=rand, rightMargin=rand,
                          topMargin=34, bottomMargin=40, title=_roh(f"Board-Bericht {firma}"),
                          author="Firmenbewertung (lokal)", subject="Vertraulich", creator="wikifolio-tracker")
    rahmen_frame = Frame(rand, 40, breite, seite_h - 34 - 40, id="inhalt", leftPadding=0, rightPadding=0,
                         topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="deck", frames=[Frame(0, 0, seite_b, seite_h, id="leer")],
                                       onPage=deckblatt),
                          PageTemplate(id="inhalt", frames=[rahmen_frame], onPage=rahmen)])
    story = [NextPageTemplate("inhalt"), Spacer(1, 1), PageBreak()]

    # ---------------------------------------------------------------- 2 Executive Summary
    story += kopf("Executive Summary", f"Gesamtbild: {titel}", satz)
    kp = BRD.kpis(jahre, wj, kennz)
    kacheln = []
    for k in kp:
        farbe = STUFE_FARBE[k["stufe"]]
        wert = _kurz(k["wert"]) if k["einheit"] == "€" else _wert(k["wert"], k["einheit"])
        delta = ""
        if k["delta"] is not None:
            vz = "+" if k["delta"] >= 0 else "-"
            if k["einheit"] == "€" and k["delta_rel"] is not None:
                delta = f"{vz}{_de(abs(k['delta_rel']))} %"
            elif k["einheit"] == "%":
                delta = f"{vz}{_de(abs(k['delta']))} Pp."
            else:
                delta = f"{vz}{_de(abs(k['delta']))} {k['einheit']}"
            dfarbe = GRAU if k["besser"] is None else ("#059669" if k["besser"] else "#DC2626")
            alt = _kurz(k["alt"]) if k["einheit"] == "€" else _wert(k["alt"], k["einheit"])
            delta = f'<font color="{dfarbe}"><b>{_t(delta)}</b></font>  ggü. {k["vorjahr"]}: {_t(alt)}'
        inhalt = [P(_t(f"{k['name'].upper()}  {k['jahr']}"), "kpi_t"), P(_t(wert), "kpi_w"), P(delta, "kpi_d"),
                  _sparkline(k["reihe"], farbe, breite=breite / 3 - 40)]
        kacheln.append(karte(inhalt, breite_=breite / 3 - 8, linke_leiste=farbe))
    reihen = [kacheln[i:i + 3] + [""] * (3 - len(kacheln[i:i + 3])) for i in range(0, len(kacheln), 3)]
    if reihen:
        t = Table(reihen, colWidths=[breite / 3] * 3)
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        story.append(t)
    staerken, risiken = BRD.top(kom)

    def punkte(liste, leer):
        return [Paragraph(_t(x), S["liste"], bulletText="•") for x in liste] or [P(_t(leer), "klein")]

    wert_text = []
    if "spanne" in bew:
        wert_text.append(P(f"<b>{_t(_eur(bew['spanne'][0]))} – {_t(_eur(bew['spanne'][1]))}</b>", "text"))
        if bew.get("kaufpreis_lage"):
            f_ = "#DC2626" if bew["kaufpreis_lage"] == "über der Spanne" else "#059669"
            wert_text.append(P(f'Kaufpreis {_t(_eur(bew["kaufpreis"]))}: <font color="{f_}"><b>'
                               f'{_t(bew["kaufpreis_lage"])}</b></font>', "text"))
        if bew.get("kaufpreis_multiple") is not None:
            wert_text.append(P(_t(f"entspricht {_de(bew['kaufpreis_multiple'])}-fachem bereinigtem EBIT"), "klein"))
    else:
        wert_text.append(P(_t("Keine Wertspanne berechenbar (EBIT bzw. Jahresüberschuss ≤ 0)."), "text"))
    drittel = breite / 3 - 8
    t = Table([[karte([P("<b>Top-Stärken</b>", "zelle_b"), Spacer(1, 4)] + punkte(staerken, "Keine grünen Punkte."),
                      "#A7F3D0", "#F0FDF4", drittel),
                karte([P("<b>Top-Risiken</b>", "zelle_b"), Spacer(1, 4)] + punkte(risiken, "Keine Warnsignale."),
                      "#FECACA", "#FEF2F2", drittel),
                karte([P("<b>Wertspanne Eigenkapital</b>", "zelle_b"), Spacer(1, 4)] + wert_text,
                      "#BFDBFE", "#EFF6FF", drittel)]], colWidths=[breite / 3] * 3)
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, PageBreak()]

    # ---------------------------------------------------------------- 3 Finanzentwicklung
    story += kopf("Finanzentwicklung", "Umsatz, Ergebnis und Marge",
                  (f"Umsatzwachstum {tr['umsatz_spanne'][0]}–{tr['umsatz_spanne'][1]}: "
                   f"{_de(tr['umsatz_cagr_pct'])} % pro Jahr") if tr.get("umsatz_cagr_pct") is not None else None)
    kat = [str(j) for j in jahre]
    story.append(_balken(kat, [("Umsatz", [wj[j].get("umsatz") for j in jahre], AKZENT),
                               ("EBIT", [wj[j].get("ebit") for j in jahre], TUERKIS),
                               ("Jahresüberschuss", [wj[j].get("jahresueberschuss") for j in jahre], VIOLETT)],
                         breite, 250, linie=("EBIT-Marge", [kennz.get("ebit_marge_pct", {}).get(j) for j in jahre],
                                             GOLD)))
    story.append(Spacer(1, 10))
    guv = ["umsatz", "personalaufwand", "abschreibungen", "ebitda", "ebit", "zinsaufwand", "steuern",
           "jahresueberschuss"]
    daten = [["Gewinn- und Verlustrechnung"] + kat]
    for key in guv:
        if any(wj[j].get(key) is not None for j in jahre):
            daten.append([_roh(I.NAMEN.get(key, key))] + [_roh(_eur(wj[j].get(key))) for j in jahre])
    sp = [breite * 0.34] + [breite * 0.66 / len(jahre)] * len(jahre)
    story += [tabelle(daten, sp, ausrichtung=range(1, len(jahre) + 1)), PageBreak()]

    # ---------------------------------------------------------------- 4 Bilanzstruktur und Kennzahlen
    j = jahre[-1]
    story += kopf("Bilanz und Stabilität", f"Bilanzstruktur {j} und Kennzahlen-Ampel")
    s = BRD.bilanzstruktur(wj[j])
    links = []
    if s:
        links += [P(_t(f"Bilanzsumme {_eur(s['bilanzsumme'])}"), "h2"), _struktur(s, breite * 0.42)]
    matrix = BRD.matrix(jahre[-4:], kennz)
    daten = [["Kennzahl"] + [str(x) for x in jahre[-4:]]]
    extra = []
    for r, z in enumerate(matrix, start=1):
        zeile = [_roh(z["name"])]
        for c_, (_, w, st_) in enumerate(z["zellen"], start=1):
            zeile.append(_roh(_wert(w, z["einheit"])))
            if st_:
                extra.append(("TEXTCOLOR", (c_, r), (c_, r), _farbe(STUFE_FARBE[st_])))
                extra.append(("FONT", (c_, r), (c_, r), "Helvetica-Bold", 8.5))
        daten.append(zeile)
    breite_m = breite * 0.54
    n = len(jahre[-4:])
    rechts = [P("Kennzahlen-Ampel", "h2"),
              tabelle(daten, [breite_m * 0.40] + [breite_m * 0.60 / n] * n, ausrichtung=range(1, n + 1),
                      extra=extra),
              Spacer(1, 4),
              P('<font color="#059669"><b>grün</b></font> gut · <font color="#D97706"><b>orange</b></font> '
                'beobachten · <font color="#DC2626"><b>rot</b></font> kritisch – Grenzen siehe Methodik', "klein")]
    t = Table([[links, rechts]], colWidths=[breite * 0.44, breite * 0.56])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [t, PageBreak()]

    # ---------------------------------------------------------------- 5 Unternehmenswert
    story += kopf("Unternehmenswert", "Wertkorridor nach drei Verfahren",
                  "Wert des Eigenkapitals (Kaufpreis für 100 % der Anteile nach Abzug der Nettofinanzschulden)")
    if "spanne" in bew:
        zeilen = [("Gesamtspanne", *bew["spanne"], TUERKIS, True)]
        if "multiplikator" in bew:
            zeilen.append(("EBIT-Multiplikator", *bew["multiplikator"]["ek_quali"], AKZENT, False))
        if "ertragswert" in bew:
            w = bew["ertragswert"]["quali"]
            zeilen.append(("Ertragswert", w, w, VIOLETT, False))
            zeilen.append(("Steuerlich (13,75)", bew["ertragswert"]["steuerlich"], bew["ertragswert"]["steuerlich"],
                           HELLGRAU, False))
        if "substanzwert" in bew:
            zeilen.append(("Substanzwert", bew["substanzwert"], bew["substanzwert"], GRAU, False))
        story += [_korridor(zeilen, bew.get("kaufpreis"), breite), Spacer(1, 10)]
    a = annahmen or {}
    daten = [["Verfahren / Annahme", "Wert", "Erläuterung"]]
    if "multiplikator" in bew and bew.get("ebit_basis"):
        f1, f2 = (v / bew["ebit_basis"] for v in bew["multiplikator"]["ev"])
        daten.append(["EBIT-Multiplikator", f"{_de(f1)} bis {_de(f2)}-fach",
                      _roh(f"auf bereinigtes EBIT {_eur(bew['ebit_basis'])} (Ø {bew['ebit_jahre']} Jahre)")])
        daten.append(["Unternehmenswert (EV)", _roh(f"{_eur(bew['multiplikator']['ev'][0])} – "
                                                    f"{_eur(bew['multiplikator']['ev'][1])}"), "vor Nettofinanzschulden"])
    if "ertragswert" in bew:
        daten.append(["Kapitalisierungszins", f"{_de(bew['ertragswert']['kapzins_pct'])} %",
                      _roh(f"auf bereinigten Jahresüberschuss {_eur(bew['jue_basis'])}")])
    if a.get("bereinigung"):
        daten.append(["Bereinigung EBIT", _roh(_eur(a["bereinigung"])), "pro Jahr, z. B. Inhabergehalt, Einmalkosten"])
    if a.get("stille_reserven"):
        daten.append(["Stille Reserven", _roh(_eur(a["stille_reserven"])), "im Substanzwert enthalten"])
    daten.append(["Nettofinanzschulden", _roh(_eur(bew.get("nettofinanzschulden"))), "Bankschulden − liquide Mittel"])
    if bew.get("quali_faktor") is not None:
        q = bew["quali_faktor"]
        daten.append(["Checkliste (qualitativ)", f"{'+' if q >= 0 else '-'}{_de(abs(q) * 100)} %",
                      "Zu-/Abschlag auf Multiplikator- und Ertragswert"])
    if bew.get("kaufpreis"):
        daten.append(["Geforderter Kaufpreis", _roh(_eur(bew["kaufpreis"])),
                      _roh(f"{bew.get('kaufpreis_lage', '')}"
                           + (f", {_de(bew['kaufpreis_multiple'])}-faches EBIT"
                              if bew.get("kaufpreis_multiple") is not None else ""))])
    story.append(tabelle([[_roh(x) for x in z] for z in daten], [breite * 0.24, breite * 0.24, breite * 0.52],
                         ausrichtung=[1]))
    for h in bew.get("hinweise", []):
        story.append(P("Hinweis: " + _t(h), "klein"))
    story.append(PageBreak())

    # ---------------------------------------------------------------- 6 Checkliste
    story += kopf("Qualitative Faktoren", "Checkliste für den Kauf",
                  "Was nicht in der Bilanz steht – Einschätzung aus dem Tab Unternehmenswert")
    q = quali or {}
    daten = [["Faktor", "Einschätzung", "Worauf achten"]]
    extra = []
    farbe_q = {"gut": "#059669", "neutral": "#D97706", "kritisch": "#DC2626", "unbekannt": GRAU}
    for r, (key, frage, erkl) in enumerate(F.CHECKLISTE, start=1):
        antwort = q.get(key, "unbekannt")
        daten.append([_roh(frage), _roh(antwort), _roh(erkl)])
        extra += [("TEXTCOLOR", (1, r), (1, r), _farbe(farbe_q.get(antwort, GRAU))),
                  ("FONT", (1, r), (1, r), "Helvetica-Bold", 8.5)]
    story.append(tabelle(daten, [breite * 0.30, breite * 0.14, breite * 0.56], extra=extra))
    story.append(Spacer(1, 6))
    story.append(P(_t("Gewichte (eigene Vereinfachung): gut +2 %, neutral 0, kritisch −5 %, unbekannt −1 %; "
                      "insgesamt begrenzt auf −30 % bis +15 %."), "klein"))
    story.append(PageBreak())

    # ---------------------------------------------------------------- 7 Prüfhinweise und Methodik
    story += kopf("Datenqualität und Methodik", "Prüfhinweise und Annahmen")
    hin = [Paragraph(_t(x), S["liste"], bulletText="•") for x in (hinweise or [])[:25]] or [P(_t("Keine Auffälligkeiten gefunden."), "text")]
    if len(hinweise or []) > 25:
        hin.append(P(_t(f"… und {len(hinweise) - 25} weitere (siehe App)."), "klein"))
    daten = [["Kennzahl", "kritisch", "gut ab"]]
    for key, (krit, gut, hoeher) in BRD.AMPEL.items():
        name, einheit, _ = F.KENNZAHLEN[key]
        zeichen = ("<", "≥") if hoeher else (">", "≤")
        daten.append([_roh(name), _roh(f"{zeichen[0]} {_wert(krit, einheit)}"), _roh(f"{zeichen[1]} {_wert(gut, einheit)}")])
    methodik = [P("Ampel-Grenzen (Faustregeln aus der Kreditpraxis, keine Norm)", "h2"),
                tabelle(daten, [breite * 0.22, breite * 0.12, breite * 0.12], ausrichtung=[1, 2]),
                Spacer(1, 8),
                P(_t("Verfahren: EBIT-Multiplikator auf das bereinigte Ø-EBIT der letzten bis zu 3 Jahre minus "
                     "Nettofinanzschulden; Ertragswert = bereinigter Jahresüberschuss ÷ Kapitalisierungszins; "
                     "Substanzwert = Eigenkapital + stille Reserven; steuerlicher Wert nach § 203 BewG nur als "
                     "Vergleich. Die Spanne ist keine Bewertung nach IDW S1."), "klein")]
    t = Table([[[P("Prüfhinweise", "h2")] + hin, methodik]], colWidths=[breite * 0.5, breite * 0.5])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (0, 0), 14)]))
    story += [t, PageBreak()]

    # ---------------------------------------------------------------- 8 Anhang
    story += kopf("Anhang", "Alle Zahlen je Geschäftsjahr")
    sp = [breite * 0.34] + [breite * 0.66 / len(jahre)] * len(jahre)
    daten = [["Kennzahl"] + kat]
    for key, (name, einheit, _) in F.KENNZAHLEN.items():
        if key in kennz:
            daten.append([_roh(name)] + [_roh(_wert(kennz[key].get(x), einheit)) for x in jahre])
    story += [tabelle(daten, sp, ausrichtung=range(1, len(jahre) + 1)), PageBreak()]
    story += kopf("Anhang", "Bilanz- und GuV-Positionen")
    daten = [["Position"] + kat]
    for key in POSITIONEN + [k for k in I.NAMEN if k not in POSITIONEN]:
        if any(wj[x].get(key) is not None for x in jahre):
            daten.append([_roh(I.NAMEN[key])] + [_roh(_eur(wj[x].get(key))) for x in jahre])
    story.append(tabelle(daten, sp, ausrichtung=range(1, len(jahre) + 1)))

    doc.build(story, canvasmaker=Nummeriert)
    return puffer.getvalue()
