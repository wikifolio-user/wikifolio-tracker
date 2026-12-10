"""Regelbasierte Pruefassistenz ohne KI (docs/handwerk/06_scoring.md, Widerspruchsregeln W-*).

Regeln erzeugen nur Hinweise und Rueckfrage-Vorschlaege. Sie aendern keine Werte und urteilen nicht.
Etappe 2: W-10 bis W-13. Die Schwellen sind Vorgaben ohne Branchenquelle (in 06 · 6.5 dokumentiert).
"""
from handwerk import finanzen as F
from handwerk import werte as W

SCHWELLE_W10 = 5.0     # % Abweichung Umsatz Abschluss vs. Summe 12 BWA-Monate
SCHWELLE_W11 = 10.0    # % Abweichung Personalaufwand vs. Σ Arbeitgeberkosten Mitarbeiterliste
SCHWELLE_W12 = 5.0     # % Abweichung Umsatz BWA vs. Umsatz laut USt-Voranmeldungen (Kalenderjahr)

REGELN = {
    "W-10": "Umsatz Jahresabschluss vs. Summe der 12 BWA-Monate",
    "W-11": "Personalaufwand Abschluss vs. Σ Arbeitgeberkosten der Mitarbeiterliste (PER-01)",
    "W-12": "Umsatz laut BWA vs. Umsatzsteuer-Voranmeldungen (FIN-20)",
    "W-13": "Mitarbeiterzahl (STA-14) vs. Mitarbeiterliste (PER-01)",
}


def _abw(a, b):
    return abs(a - b) / abs(b) * 100 if b else None


def _fmt(x):
    return f"{x:,.0f} €".replace(",", ".")


def _per01(a):
    wo = a["antworten"].get("PER-01")
    if not wo or wo.get("status") != "erfasst" or not isinstance(wo.get("wert"), list):
        return None
    return wo["wert"]


def pruefen(a):
    """{"treffer": [...], "ok": [...], "nicht_pruefbar": [...]}; Treffer = {"regel", "text", "rueckfrage", "an"}."""
    treffer, ok, offen = [], [], []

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


def offene_treffer(a):
    """Treffer, zu denen noch keine Rueckfrage mit dieser Regel angelegt ist."""
    mit_rf = {r.get("regel") for r in a.get("rueckfragen", []) if r.get("regel")}
    return [t for t in pruefen(a)["treffer"] if t["regel"] not in mit_rf]
