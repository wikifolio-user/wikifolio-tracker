"""Stufe 2: Automatische Vorqualifizierung gegen das Zielprofil mit vorlaeufigem Score
(docs/handwerk/07_aufnahmeprozess.md, 7.3).

Der vorlaeufige Score nutzt nur Kriterien, die in Stufe 2 schon ableitbar sind (STR-01, STR-02, ERT-01,
LIQ-01, LIQ-02). ERT-01 wird hier aus dem AUSGEWIESENEN EBIT berechnet, nicht aus dem bereinigten
Ergebnis E4 - das ist im Ergebnis vermerkt. Der Score ist ausdruecklich vorlaeufig und nie
Entscheidungsgrundlage. Fehlende Angaben bleiben unbekannt und werden nicht mit 0 bewertet.
"""
from handwerk import kataloge as K
from handwerk import werte as W

# Stufen wie in kriterien.csv (Spalte "ableitung"); test_hw_vorqualifizierung prueft die Uebereinstimmung
UMSATZKLASSEN = {"<0,5 Mio.": (0, 500_000), "0,5–1 Mio.": (500_000, 1_000_000), "1–2,5 Mio.": (1_000_000, 2_500_000),
                 "2,5–5 Mio.": (2_500_000, 5_000_000), "5–10 Mio.": (5_000_000, 10_000_000),
                 "10–25 Mio.": (10_000_000, 25_000_000), ">25 Mio.": (25_000_000, float("inf"))}
KEINES = "Keines zutreffend"
FORM_ZU_AUFNAHME = {"Übernahme 100 %": "uebernahme_100", "Mehrheit": "mehrheit", "Minderheit": "minderheit",
                    "Stufenweise": "stufenweise", "Kapitalerhöhung": "kapitalerhoehung", "Nachfolge": "nachfolge",
                    "Kooperation ohne Kapital": "kooperation"}


def note_ert01(marge):
    if marge is None:
        return None
    for grenze, n in ((0, 0), (2, 1), (4, 2), (6, 3), (9, 4)):
        if marge < grenze or (grenze == 0 and marge <= 0):
            return n
    return 5


def note_liq01(faktor):
    if faktor is None:
        return None
    for grenze, n in ((5, 0), (4, 1), (3, 2), (2, 3), (1, 4)):
        if faktor > grenze:
            return n
    return 5


def note_liq02(quote):
    if quote is None:
        return None
    for grenze, n in ((0, 0), (10, 1), (20, 2), (30, 3), (40, 4)):
        if quote < grenze:
            return n
    return 5


def note_str01(gid, zp):
    if not gid:
        return None
    if gid in zp.get("gewerke_ausgeschlossen", []):
        return 0
    if gid in zp.get("gewerke_kern", []):
        return 5
    if gid in zp.get("gewerke_ergaenzend", []):
        return 3
    if zp.get("gewerke_kern") or zp.get("gewerke_ergaenzend"):
        return 0                                  # Zielprofil nennt Gewerke, dieses ist nicht dabei
    return None                                   # Zielprofil ohne Gewerkevorgabe -> nicht bewertbar


def note_str02(km, max_km):
    if km is None or not max_km:
        return None
    q = km / max_km * 100
    for grenze, n in ((25, 5), (50, 4), (75, 3), (100, 2), (150, 1)):
        if q <= grenze:
            return n
    return 0


def _letzte_kennzahlen(a):
    wo = a["antworten"].get("VQ-09")
    if not wo or wo.get("status") != "erfasst" or not isinstance(wo.get("wert"), list):
        return None
    zeilen = [z for z in wo["wert"] if W.parse_zahl(z.get("Jahr")) is not None]
    if not zeilen:
        return None
    return max(zeilen, key=lambda z: W.parse_zahl(z.get("Jahr")))


def kennzahlen(a):
    """EBIT-Marge, EK-Quote, Nettoverschuldung/EBITDA aus der juengsten Zeile von VQ-09 (sonst None)."""
    z = _letzte_kennzahlen(a)
    if not z:
        return {"jahr": None, "umsatz": None, "ebit_marge": None, "ek_quote": None, "nv_ebitda": None}
    u, ebit = W.parse_zahl(z.get("Umsatz €")), W.parse_zahl(z.get("EBIT €"))
    ebitda, nv = W.parse_zahl(z.get("EBITDA €")), W.parse_zahl(z.get("Nettofinanzverschuldung €"))
    marge = ebit / u * 100 if (u and ebit is not None) else None
    if nv is None or ebitda is None:
        nvx = None
    elif ebitda <= 0:
        nvx = float("inf") if nv > 0 else 0.0
    else:
        nvx = nv / ebitda
    return {"jahr": int(W.parse_zahl(z.get("Jahr"))), "umsatz": u, "ebit_marge": marge,
            "ek_quote": W.parse_zahl(z.get("Eigenkapitalquote %")), "nv_ebitda": nvx}


def _wert(a, fid):
    wo = a["antworten"].get(fid)
    return wo.get("wert") if wo and wo.get("status") == "erfasst" else None


def berechnen(a, profil):
    """Ergebnis-dict: pruefungen (je Kriterium ok/verletzt/unklar), ko (bool), noten, score, abdeckung."""
    zp = profil["zielprofil"]
    kz = kennzahlen(a)
    pr = []

    def pruef(name, status, text):
        pr.append({"pruefung": name, "status": status, "text": text})

    gid = a["kopf"].get("gewerk_haupt")
    n_str01 = note_str01(gid, zp)
    if gid in zp.get("gewerke_ausgeschlossen", []):
        pruef("Gewerk", "verletzt", f"{K.gewerk_label(gid)} ist im Zielprofil ausgeschlossen.")
    elif n_str01 is None:
        pruef("Gewerk", "unklar", "Zielprofil enthält keine Gewerkevorgabe.")
    elif n_str01 == 0:
        pruef("Gewerk", "verletzt", f"{K.gewerk_label(gid)} ist weder Kern- noch Ergänzungsgewerk.")
    else:
        pruef("Gewerk", "ok", f"{K.gewerk_label(gid)}: {'Kerngewerk' if n_str01 == 5 else 'ergänzendes Gewerk'}.")

    km = W.parse_zahl(_wert(a, "VQ-02"))
    max_km = W.parse_zahl(zp.get("max_entfernung_km"))
    if km is None:
        pruef("Region", "unklar", "Entfernung zum nächsten Verbundstandort nicht erfasst (VQ-02).")
    elif max_km and km > max_km:
        pruef("Region", "verletzt", f"{km:.0f} km > maximal {max_km:.0f} km.")
    else:
        pruef("Region", "ok", f"{km:.0f} km (maximal {max_km:.0f} km).")

    umin, umax = W.parse_zahl(zp.get("umsatz_min")), W.parse_zahl(zp.get("umsatz_max"))
    if kz["umsatz"] is not None:
        u_lo = u_hi = kz["umsatz"]
        quelle = f"Umsatz {kz['jahr']}"
    else:
        klasse = _wert(a, "STA-15")
        u_lo, u_hi = UMSATZKLASSEN.get(klasse, (None, None))
        quelle = f"Umsatzklasse {klasse}" if klasse else ""
    if u_lo is None:
        pruef("Umsatz", "unklar", "Umsatz unbekannt (STA-15/VQ-09).")
    elif (umin is not None and u_hi < umin) or (umax is not None and u_lo > umax):
        pruef("Umsatz", "verletzt", f"{quelle} liegt außerhalb der Zielspanne.")
    elif (umin is not None and u_lo < umin) or (umax is not None and u_hi > umax):
        pruef("Umsatz", "unklar", f"{quelle} überschneidet die Zielspanne nur teilweise.")
    else:
        pruef("Umsatz", "ok", f"{quelle} in der Zielspanne.")

    ma = W.parse_zahl(_wert(a, "STA-14"))
    mmin, mmax = W.parse_zahl(zp.get("ma_min")), W.parse_zahl(zp.get("ma_max"))
    if ma is None:
        pruef("Mitarbeiter", "unklar", "Mitarbeiterzahl unbekannt (STA-14).")
    elif (mmin is not None and ma < mmin) or (mmax is not None and ma > mmax):
        pruef("Mitarbeiter", "verletzt", f"{ma:.0f} Mitarbeiter außerhalb {mmin:.0f}–{mmax:.0f}.")
    else:
        pruef("Mitarbeiter", "ok", f"{ma:.0f} Mitarbeiter.")

    form = _wert(a, "STA-27")
    code = FORM_ZU_AUFNAHME.get(form) if form else a["kopf"].get("aufnahmeform")
    if not code:
        pruef("Aufnahmeform", "unklar", "Aufnahmeform nicht festgelegt.")
    elif code not in zp.get("aufnahmeformen", []):
        pruef("Aufnahmeform", "verletzt", "Aufnahmeform ist im Zielprofil nicht vorgesehen.")
    else:
        pruef("Aufnahmeform", "ok", "Aufnahmeform passt zum Zielprofil.")

    m_min = W.parse_zahl(zp.get("ebit_marge_min"))
    if kz["ebit_marge"] is None:
        pruef("EBIT-Marge", "unklar", "EBIT-Marge unbekannt (VQ-09).")
    elif m_min is not None and kz["ebit_marge"] < m_min:
        pruef("EBIT-Marge", "verletzt", f"{kz['ebit_marge']:.1f} % < Mindestmarge {m_min:.1f} % (ausgewiesen, unbereinigt).")
    else:
        pruef("EBIT-Marge", "ok", f"{kz['ebit_marge']:.1f} % (ausgewiesen, unbereinigt).")

    ek_min = W.parse_zahl(zp.get("ek_quote_min"))
    if kz["ek_quote"] is None:
        pruef("Eigenkapitalquote", "unklar", "Eigenkapitalquote unbekannt (VQ-09).")
    elif ek_min is not None and kz["ek_quote"] < ek_min:
        pruef("Eigenkapitalquote", "verletzt", f"{kz['ek_quote']:.1f} % < Minimum {ek_min:.1f} %.")
    else:
        pruef("Eigenkapitalquote", "ok", f"{kz['ek_quote']:.1f} %.")

    nv_max = W.parse_zahl(zp.get("nettoverschuldung_max_x_ebitda"))
    if kz["nv_ebitda"] is None:
        pruef("Verschuldung", "unklar", "Nettoverschuldung/EBITDA unbekannt (VQ-09).")
    elif nv_max is not None and kz["nv_ebitda"] > nv_max:
        pruef("Verschuldung", "verletzt", f"Nettoverschuldung = {_fx(kz['nv_ebitda'])} EBITDA > {nv_max:.1f}.")
    else:
        pruef("Verschuldung", "ok", f"Nettoverschuldung = {_fx(kz['nv_ebitda'])} EBITDA.")

    ausschluss = _wert(a, "VQ-07") or []
    for k in ausschluss:
        if k == KEINES:
            continue
        pruef("Ausschlusskriterium", "verletzt", str(k))

    noten = {"STR-01": n_str01, "STR-02": note_str02(km, max_km), "ERT-01": note_ert01(kz["ebit_marge"]),
             "LIQ-01": note_liq01(kz["nv_ebitda"]), "LIQ-02": note_liq02(kz["ek_quote"])}
    score, abdeckung = vorlaeufiger_score(noten)
    return {"pruefungen": pr, "ko": any(p["status"] == "verletzt" for p in pr), "noten": noten,
            "kennzahlen": kz, "score": score, "abdeckung": abdeckung, "berechnet_am": W.jetzt(),
            "profil": profil.get("name", ""), "profil_version": profil.get("version"),
            "hinweis": "Vorläufig: nur 5 ableitbare Kriterien, EBIT-Marge unbereinigt. Keine Entscheidungsgrundlage."}


def _fx(x):
    return "∞" if x == float("inf") else f"{x:.1f}×"


def vorlaeufiger_score(noten):
    """Score 0-100 ueber die bekannten Kriterien, gewichtet mit Bereichsgewicht x Kriteriumsgewicht.
    Abdeckung = Anteil des bekannten Gewichts an allen fuenf Kriterien."""
    kat = K.kriterium_nach_id()
    summe = gew_bekannt = gew_alle = 0.0
    for kid, n in noten.items():
        k = kat[kid]
        g = float(k["bereichsgewicht"]) * float(k["gewicht_im_bereich"].replace(",", "."))
        gew_alle += g
        if n is not None:
            gew_bekannt += g
            summe += g * n / 5 * 100
    if not gew_bekannt:
        return None, 0.0
    return round(summe / gew_bekannt, 1), round(gew_bekannt / gew_alle * 100, 1)


def uebernehmen(a, erg, *, nutzer, rolle=""):
    """Ergebnis in die Akte schreiben: Vorqualifizierung (fuer Stufe 2) sowie VQ-01 und VQ-03 als
    berechnete Antworten. 'unklar' wird als unbekannt mit Begruendung gespeichert, nie als ja/nein."""
    from handwerk import audit
    from handwerk import prozess as P
    alt = a.get("vorqualifizierung")
    a["vorqualifizierung"] = erg
    audit.anhaengen(a["audit"], nutzer=nutzer, rolle=rolle, objekt="vorqualifizierung", aktion="berechnet",
                    alt={"score": (alt or {}).get("score"), "ko": (alt or {}).get("ko")},
                    neu={"score": erg["score"], "ko": erg["ko"], "abdeckung": erg["abdeckung"]})
    st = {p["pruefung"]: p for p in erg["pruefungen"]}

    def setze(fid, teile):
        stati = [st[t]["status"] for t in teile if t in st]
        if any(s == "verletzt" for s in stati):
            wo = W.wert(False, herkunft="berechnet", sicherheit="hoch", von=nutzer)
        elif stati and all(s == "ok" for s in stati):
            wo = W.wert(True, herkunft="berechnet", sicherheit="hoch", von=nutzer)
        else:
            gruende = "; ".join(st[t]["text"] for t in teile if t in st and st[t]["status"] == "unklar")
            wo = W.wert(status="unbekannt", herkunft="berechnet", begruendung=gruende or "nicht berechenbar", von=nutzer)
        P.antwort_setzen(a, fid, wo, nutzer=nutzer, rolle=rolle)

    setze("VQ-01", ["Gewerk"])
    setze("VQ-03", ["Umsatz", "Mitarbeiter"])
    P._beruehrt(a, 2, nutzer, rolle, "Vorqualifizierung")
