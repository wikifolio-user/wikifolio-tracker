"""Regelbasierte Pruefassistenz ohne KI (docs/handwerk/06_scoring.md, Widerspruchsregeln W-*).

Regeln erzeugen nur Hinweise und Rueckfrage-Vorschlaege. Sie aendern keine Werte und urteilen nicht.
Etappe 2: W-10 bis W-13 (Stufe 4). Etappe 3a: W-01 bis W-08 (Rueckfragen aus dem Inhaberinterview, Stufe 5).
Die Schwellen sind Vorgaben ohne Branchenquelle (in 06 · 6.5 dokumentiert).
"""
from handwerk import finanzen as F
from handwerk import werte as W

SCHWELLE_W10 = 5.0     # % Abweichung Umsatz Abschluss vs. Summe 12 BWA-Monate
SCHWELLE_W11 = 10.0    # % Abweichung Personalaufwand vs. Σ Arbeitgeberkosten Mitarbeiterliste
SCHWELLE_W12 = 5.0     # % Abweichung Umsatz BWA vs. Umsatz laut USt-Voranmeldungen (Kalenderjahr)

SCHWELLE_W04 = 12      # von 17 Aufgaben "nur Inhaber" (03 · 3.6)
SCHWELLE_W08_PP = 5.0  # Prozentpunkte Abweichung Materialquote letztes Jahr vs. Mittel der Vorjahre (eigene Zahlen)

REGELN = {
    "W-01": "Nachfolger genannt (INT-25), aber nicht als Nachfolgeoption bzw. ohne Vertretungsfähigkeit",
    "W-02": "Gewünschte Mitarbeitsdauer (INT-24) kürzer als zugesagte Übergangsphase (INH-10)",
    "W-03": "Inhabergebundener Umsatz (INH-13) ≤ 10 %, aber ≥ 3 Top-10-Kunden inhabergebunden",
    "W-04": "≥ 12 von 17 Aufgaben nur beim Inhaber, aber Ausfallfrage (INT-26) unbeantwortet",
    "W-05": "Aufgeschobene Investitionen (INT-12) leer, aber Investitionsstau festgestellt",
    "W-06": "Nicht wiederholbare Umsätze (INT-14) leer, aber Einmaleffekte erfasst",
    "W-07": "Kalkulation (INT-15) leer und Stundenverrechnungssatz (KPI-06) unbekannt",
    "W-08": "Außerbuchhalterische Vorgänge verneint (INT-27), Materialquote untypisch für den Betrieb (nur intern)",
    "W-10": "Umsatz Jahresabschluss vs. Summe der 12 BWA-Monate",
    "W-11": "Personalaufwand Abschluss vs. Σ Arbeitgeberkosten der Mitarbeiterliste (PER-01)",
    "W-12": "Umsatz laut BWA vs. Umsatzsteuer-Voranmeldungen (FIN-20)",
    "W-13": "Mitarbeiterzahl (STA-14) vs. Mitarbeiterliste (PER-01)",
}


STUFE = {**{f"W-0{i}": 5 for i in range(1, 9)}, **{f"W-1{i}": 4 for i in range(4)}}


def _abw(a, b):
    return abs(a - b) / abs(b) * 100 if b else None


def _fmt(x):
    return f"{x:,.0f} €".replace(",", ".")


def _per01(a):
    wo = a["antworten"].get("PER-01")
    if not wo or wo.get("status") != "erfasst" or not isinstance(wo.get("wert"), list):
        return None
    return wo["wert"]


def _leer(a, fid):
    wo = a["antworten"].get(fid)
    return not (wo and wo.get("status") == "erfasst" and not W.leer(wo.get("wert")))


def _interview(a, treffer, ok, offen):
    """W-01 ... W-08. Erst pruefbar, wenn das Inhaberinterview begonnen hat (mind. eine INT-Antwort)."""
    if not any(k.startswith("INT-") and not _leer(a, k) for k in a["antworten"]):
        offen.append("W-01 … W-08: prüfbar, sobald das Inhaberinterview begonnen hat (Bereich Besichtigung → "
                     "Interviews).")
        return
    from handwerk import anlagen as AN
    from handwerk import normalisierung as N
    from handwerk import organisation as O

    def t(regel, text, rueckfrage, an="inhaber"):
        treffer.append({"regel": regel, "text": text, "rueckfrage": rueckfrage, "an": an})

    # W-01
    if _leer(a, "INT-25"):
        ok.append("W-01: kein Nachfolger genannt")
    else:
        fue04 = W.zahl(a["antworten"].get("FUE-04"))
        if _leer(a, "INH-12") or (fue04 is not None and fue04 < 3):
            t("W-01", "INT-25 nennt eine Nachfolge, aber " + ("INH-12 (Nachfolgeoptionen) ist leer." if _leer(a, "INH-12")
                                                              else f"die beste Vertretungsnote (FUE-04) ist {fue04:g} < 3."),
              "Sie nennen eine Person als Nachfolge. Welche Inhaberaufgaben hat sie bereits nachweislich übernommen?")
        else:
            ok.append("W-01")
    # W-02
    i24, h10 = W.zahl(a["antworten"].get("INT-24")), W.zahl(a["antworten"].get("INH-10"))
    if i24 is None or h10 is None:
        offen.append("W-02: braucht INT-24 und INH-10.")
    elif i24 < h10:
        t("W-02", f"Gewünschte Mitarbeit {i24:g} Monate (INT-24) < zugesagte Übergangsphase {h10:g} Monate (INH-10).",
          "Die zugesagte Übergangsphase (INH-10) ist länger als die gewünschte Mitarbeitsdauer (INT-24). Welcher Wert gilt?")
    else:
        ok.append("W-02")
    # W-03
    from handwerk import geschaeft as G
    i13, ku = W.zahl(a["antworten"].get("INH-13")), G.kunden(a)
    if i13 is None or not ku["vorhanden"]:
        offen.append("W-03: braucht INH-13 und die Top-10-Kunden (KUN-04).")
    elif i13 <= 10 and len(ku["inhabergebunden"]) >= 3:
        t("W-03", f"INH-13 = {i13:g} %, aber {len(ku['inhabergebunden'])} Top-10-Kunden als inhabergebunden markiert.",
          "Der inhabergebundene Umsatzanteil wirkt zu niedrig. Bitte für die Top-10-Kunden einzeln bestätigen.")
    else:
        ok.append("W-03")
    # W-04
    bekannt = [x for _, x, _ in O.matrix(a) if x]
    if not bekannt:
        offen.append("W-04: braucht die Aufgabenmatrix (Bereich Inhaber & Organisation).")
    else:
        n = sum(O.nur_inhaber(x) for x in bekannt)
        if n >= SCHWELLE_W04 and _leer(a, "INT-26"):
            t("W-04", f"{n} von 17 Aufgaben nur beim Inhaber, INT-26 (Ausfall ab morgen) ist nicht beantwortet.",
              "Was passiert konkret in Woche 1, wenn Sie ausfallen? Wer zeichnet, wer bestellt, wer stellt Rechnungen?")
        else:
            ok.append("W-04")
    # W-05 (Gewerkeschwelle Fahrzeugalter liegt nicht vor -> ueberfaellige Anlagen als Nachweis)
    stau = not _leer(a, "BES-13")
    ueber = AN.investitionsstau(a)["ueberfaellig"] if AN.liste(a) else []
    if _leer(a, "INT-12") and (stau or ueber):
        t("W-05", "INT-12 ist leer, aber " + ("BES-13 nennt sichtbaren Investitionsstau" if stau else
                                             f"{len(ueber)} Anlage(n) sind überfällig") + ".",
          "Bei der Besichtigung wurde Investitionsbedarf festgestellt. Welche Investitionen wurden aufgeschoben?")
    else:
        ok.append("W-05")
    # W-06
    einmal = not _leer(a, "FIN-16") or any(b["art"] in ("NOR-11", "NOR-12", "NOR-13") for b in N.liste(a))
    if _leer(a, "INT-14") and einmal:
        t("W-06", "INT-14 ist leer, aber FIN-16 bzw. Bereinigungen nennen Einmaleffekte.",
          "Laut Unterlagen gab es Einmaleffekte. Welche Umsätze sind nicht wiederholbar?")
    else:
        ok.append("W-06")
    # W-07
    if _leer(a, "INT-15") and _leer(a, "KPI-06"):
        t("W-07", "INT-15 (Kalkulation) ist leer und der Stundenverrechnungssatz KPI-06 ist nicht erfasst.",
          "Bitte ein reales Angebot mit Kalkulation vorlegen.")
    else:
        ok.append("W-07")
    # W-08: nur interner Pruefhinweis, keine Frage an den Inhaber
    i27 = a["antworten"].get("INT-27")
    verneint = bool(i27 and i27.get("status") == "erfasst" and str(i27.get("wert")).strip().lower() in ("nein", "keine"))
    quoten = [(j, F.roh(a, j, "materialaufwand") / F.roh(a, j, "umsatz") * 100) for j in F.jahre(a)
              if F.roh(a, j, "materialaufwand") is not None and F.roh(a, j, "umsatz")]
    if not verneint:
        ok.append("W-08: INT-27 nicht verneint")
    elif len(quoten) < 3:
        offen.append("W-08: braucht die Materialquote aus mindestens 3 Jahren (Vergleich mit den eigenen Vorjahren; "
                     "Branchenwerte sind nicht hinterlegt).")
    else:
        mittel = sum(q for _, q in quoten[:-1]) / (len(quoten) - 1)
        j, q = quoten[-1]
        if abs(q - mittel) > SCHWELLE_W08_PP:
            t("W-08", f"INT-27 verneint; Materialquote {j} {q:.1f} % weicht um {abs(q - mittel):.1f} Prozentpunkte vom "
                      f"Mittel der Vorjahre ({mittel:.1f} %) ab.",
              "Prüfhinweis an die Steuerprüfung (Formulierung durch Fachmann, keine Frage an den Inhaber).", "intern")
        else:
            ok.append("W-08")


def pruefen(a):
    """{"treffer": [...], "ok": [...], "nicht_pruefbar": [...]}; Treffer = {"regel", "text", "rueckfrage", "an"}."""
    treffer, ok, offen = [], [], []
    _interview(a, treffer, ok, offen)

    # W-10: je Geschaeftsjahr mit Abschluss-Umsatz und 12 BWA-Monaten
    geprueft = False
    for j in F.jahre(a):
        u = F.roh(a, j, "umsatz")
        summe, n = F.bwa_jahressumme(a, j, "umsatz")
        if u is None or summe is None:
            continue
        geprueft = True
        d = _abw(summe, u)
        if d is not None and d > SCHWELLE_W10:
            treffer.append({"regel": "W-10", "text": f"{j}: Umsatz laut Abschluss {_fmt(u)}, Summe BWA {_fmt(summe)} "
                                                     f"(Abweichung {d:.1f} % > {SCHWELLE_W10:.0f} %).",
                            "rueckfrage": f"Bitte erläutern Sie die Abweichung zwischen Jahresabschluss und BWA {j} "
                                          "beim Umsatz (z. B. Abgrenzungen, Schlussrechnungen, Bestandsveränderung).",
                            "an": "inhaber"})
        else:
            ok.append(f"W-10 {j}: Abweichung {d:.1f} %")
    if not geprueft:
        offen.append("W-10: braucht ein Geschäftsjahr mit Umsatz im Abschluss und allen 12 BWA-Monaten.")

    # W-11: letztes Jahr mit Personalaufwand gegen aktuelle Mitarbeiterliste
    js = [j for j in F.jahre(a) if F.roh(a, j, "personalaufwand") is not None]
    liste = _per01(a)
    if not js or not liste:
        offen.append("W-11: braucht Personalaufwand im Abschluss und die Mitarbeiterliste PER-01.")
    else:
        kosten = [W.parse_zahl(F._spalte(z, "Arbeitgeberkosten")) for z in liste]
        if any(k is None for k in kosten):
            offen.append(f"W-11: Arbeitgeberkosten fehlen bei {sum(k is None for k in kosten)} von {len(kosten)} "
                         "Mitarbeitern.")
        else:
            j, pa, s = js[-1], F.roh(a, js[-1], "personalaufwand"), sum(kosten)
            d = _abw(s, pa)
            if d is not None and d > SCHWELLE_W11:
                treffer.append({"regel": "W-11", "text": f"Personalaufwand {j} {_fmt(pa)}, Σ Arbeitgeberkosten "
                                                         f"Mitarbeiterliste {_fmt(s)} (Abweichung {d:.1f} % > "
                                                         f"{SCHWELLE_W11:.0f} %).",
                                "rueckfrage": "Bitte gleichen Sie die Mitarbeiterliste mit dem Personalaufwand ab "
                                              "(fehlende Personen, Aushilfen, Inhabergehalt, Abfindungen?).",
                                "an": "inhaber"})
            else:
                ok.append(f"W-11: Abweichung {d:.1f} %")

    # W-12: je Kalenderjahr mit 12 Monaten Umsatz BWA und Umsatz laut USt-VA; dazu Angabe FIN-20
    fin20 = a["antworten"].get("FIN-20")
    if fin20 and fin20.get("status") == "erfasst" and fin20.get("wert") is False:
        treffer.append({"regel": "W-12", "text": "Laut FIN-20 sind die Umsatzsteuer-Voranmeldungen nicht mit der BWA "
                                                 "abgestimmt.",
                        "rueckfrage": "Bitte stellen Sie die Umsatzsteuer-Voranmeldungen der letzten 24 Monate bereit.",
                        "an": "inhaber"})
    jahre_bwa = sorted({int(m[:4]) for m in F.bwa_monate(a)})
    geprueft = False
    for j in jahre_bwa:
        bwa, _ = F.bwa_jahressumme(a, j, "umsatz")
        ust, _ = F.bwa_jahressumme(a, j, "ust_umsatz")
        if bwa is None or ust is None:
            continue
        geprueft = True
        d = _abw(bwa, ust)
        if d is not None and d > SCHWELLE_W12:
            treffer.append({"regel": "W-12", "text": f"{j}: Umsatz BWA {_fmt(bwa)}, laut USt-Voranmeldungen {_fmt(ust)} "
                                                     f"(Abweichung {d:.1f} % > {SCHWELLE_W12:.0f} %). Nur ein "
                                                     "Hinweis – Ursachen können harmlos sein (Ist-/Soll-Versteuerung, "
                                                     "steuerfreie Umsätze).",
                            "rueckfrage": f"Bitte erläutern Sie die Abweichung zwischen BWA-Umsatz und "
                                          f"Umsatzsteuer-Voranmeldungen {j}.", "an": "inhaber"})
        else:
            ok.append(f"W-12 {j}: Abweichung {d:.1f} %")
    if not geprueft and not any(t["regel"] == "W-12" for t in treffer):
        offen.append("W-12: braucht 12 BWA-Monate eines Jahres mit Umsatz und Umsatz laut USt-Voranmeldung.")

    # W-13: Koepfe STA-14 vs. Zeilen der Mitarbeiterliste
    k = W.zahl(a["antworten"].get("STA-14"))
    if k is None or not liste:
        offen.append("W-13: braucht STA-14 und die Mitarbeiterliste PER-01.")
    elif int(k) != len(liste):
        treffer.append({"regel": "W-13", "text": f"STA-14 nennt {int(k)} Mitarbeiter, die Mitarbeiterliste hat "
                                                 f"{len(liste)} Einträge.",
                        "rueckfrage": "Bitte prüfen Sie die Mitarbeiterliste auf Vollständigkeit (Azubis, Minijobber, "
                                      "ruhende Arbeitsverhältnisse).", "an": "inhaber"})
    else:
        ok.append(f"W-13: {len(liste)} Mitarbeiter")
    return {"treffer": treffer, "ok": ok, "nicht_pruefbar": offen}


def offene_treffer(a, stufe=None):
    """Treffer, zu denen noch keine Rueckfrage mit dieser Regel angelegt ist (optional nur einer Stufe)."""
    mit_rf = {r.get("regel") for r in a.get("rueckfragen", []) if r.get("regel")}
    return [t for t in pruefen(a)["treffer"] if t["regel"] not in mit_rf and (stufe is None or STUFE[t["regel"]] == stufe)]
