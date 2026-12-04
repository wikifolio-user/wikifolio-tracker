"""Momentum-Systeme, Etappe 1: Quellenregister und Regelwerke (Qullamaggie = System A, Martin Luk = System B).

Kategorien je Regel (nie vermischt):
  A  durch Originalquelle eindeutig bestaetigt (woertliches Kurz-Zitat + Quelle)
  B  durch mehrere dokumentierte Trades nachvollziehbar (folgt in Etappe 5 - Originaltrades)
  C  plausible Interpretation (Quelle nennt es, aber ohne Zahl / mehrdeutig; oder Sekundaerquelle)
  D  experimentelle Annahme (keine Quelle eingesehen; nur Testparameter, muss verifiziert werden)
"programmierbar": "ja" (eindeutige Formel), "teilweise" (Naeherung noetig), "nein" (diskretionaer).

Stand der Recherche siehe QUELLEN[...]["zugriff"]. Videos/Livestreams werden nach Vorgabe nicht heruntergeladen und
keine fremden Untertitel gelesen - deren Inhalt ist daher NICHT ausgewertet (nur Titel/Datum erfasst).
Zitate sind kurze woertliche Auszuege (Belegstellen), Rechte bei den Autoren."""

VERSION = "regelwerk-1 (2026-12-04)"
KATEGORIEN = {"A": "Originalquelle eindeutig", "B": "durch dokumentierte Trades nachvollziehbar",
              "C": "plausible Interpretation", "D": "experimentelle Annahme"}
BEREICHE = ["Auswahl", "Chart", "Einstieg", "Ausstieg", "Risiko", "Markt", "Ablauf"]

# ------------------------------------------------------------------------------------------------ Quellenregister
# zugriff: "gelesen" (Volltext ausgewertet) | "nur Titel" | "nicht zugänglich" | "nicht ausgewertet"
QUELLEN = [
    {"id": "Q-SETUPS", "trader": "Qullamaggie", "art": "primär", "titel": "3 TIMELESS setups that have made me TENS OF MILLIONS!",
     "datum": "2021-01-08 (aktualisiert 2021-04-28)", "url": "https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/",
     "zugriff": "gelesen", "inhalt": "Breakout, Episodic Pivot, Parabolic Short/Long; Scan, Entry, Stop, Teilverkauf, Trailing, Risiko.",
     "status": "ausgewertet"},
    {"id": "Q-FAQ", "trader": "Qullamaggie", "art": "primär", "titel": "Frequently Asked Questions", "datum": "ohne Datum (Kontostände bis 03/2021)",
     "url": "https://qullamaggie.com/faq/", "zugriff": "gelesen",
     "inhalt": "ADR-Formel, Software (TC2000, eSignal, Sterling), Tagesablauf, Risiko je Trade, Positionsgröße, Trefferquote, Drawdowns, Stops.",
     "status": "ausgewertet"},
    {"id": "Q-EP", "trader": "Qullamaggie", "art": "primär", "titel": "How to master a setup: Episodic Pivots", "datum": "2021-11-02",
     "url": "https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/", "zugriff": "gelesen",
     "inhalt": "EP-Definition, Volumen, Entry 1/5/60-min ORH, Stop ≤1–1,5× ADR/ATR, EP-Arten, Suche, Fehlerquote bei 2. EP.",
     "status": "ausgewertet"},
    {"id": "Q-HOME", "trader": "Qullamaggie", "art": "primär", "titel": "Home – Qullamaggie", "datum": "ohne Datum",
     "url": "https://qullamaggie.com/", "zugriff": "gelesen", "inhalt": "Linkliste (Momentum-Scan, EP-Scan, Swing Trading School, Methodology).",
     "status": "ausgewertet (nur Verweise)"},
    {"id": "Q-TWEETS", "trader": "Qullamaggie", "art": "primär", "titel": "Some good Tweetstorms", "datum": "2021-05-18",
     "url": "https://qullamaggie.com/some-good-tweetstorms/", "zugriff": "gelesen",
     "inhalt": "Verweise auf Threads (Trades 2020, Drawdowns). Threads selbst auf X – nicht zugänglich.", "status": "teilweise"},
    {"id": "Q-ABOUT", "trader": "Qullamaggie", "art": "primär", "titel": "About", "datum": "ohne Datum", "url": "https://qullamaggie.com/about/",
     "zugriff": "gelesen", "inhalt": "Werdegang: ab 2011 Daytrading, ab 2013 profitabel und Wechsel zu Swing Trading.", "status": "ausgewertet"},
    {"id": "Q-SCAN-CLIP", "trader": "Qullamaggie", "art": "primär", "titel": "Momentum Scan (Twitch-Clip)", "datum": "unbekannt",
     "url": "https://www.twitch.tv/qullamaggie/clip/BumblingNiceCobraBloodTrail-Vn7f9ZUtm_upkthy", "zugriff": "nicht ausgewertet",
     "inhalt": "Scanner-Einstellungen – nur als Video. Nach Vorgabe nicht heruntergeladen/transkribiert.", "status": "offen – Inhalt nötig"},
    {"id": "Q-SCHOOL", "trader": "Qullamaggie", "art": "sekundär (Moderator-Kanal)", "titel": "Swing Trading School (Playlist)",
     "datum": "unbekannt", "url": "https://www.youtube.com/playlist?list=PLV4rgdMPi5CgtRwngmf79U2G5LA066LNa", "zugriff": "nicht ausgewertet",
     "inhalt": "Lehrvideos zum Breakout – nur Video.", "status": "offen – Inhalt nötig"},
    {"id": "Q-METHOD", "trader": "Qullamaggie", "art": "primär", "titel": "Methodology (YouTube)", "datum": "unbekannt",
     "url": "https://youtu.be/KciAjkEFA6s", "zugriff": "nicht ausgewertet", "inhalt": "nur Video.", "status": "offen – Inhalt nötig"},
    {"id": "Q-X", "trader": "Qullamaggie", "art": "primär", "titel": "X/Twitter @Qullamaggie", "datum": "laufend", "url": "https://x.com/Qullamaggie",
     "zugriff": "nicht zugänglich", "inhalt": "X erfordert Anmeldung; aus dieser Umgebung nicht erreichbar.", "status": "offen"},
    {"id": "Q-YT", "trader": "Qullamaggie", "art": "primär", "titel": "YouTube @Qullamaggie (Stream-Aufzeichnungen)", "datum": "laufend",
     "url": "https://www.youtube.com/@Qullamaggie", "zugriff": "nicht ausgewertet", "inhalt": "Livestreams – nur Video.", "status": "offen"},
    {"id": "M-TL-969", "trader": "Martin Luk", "art": "sekundär (Interview TraderLion)",
     "titel": "+969% Return in 1 Year: The Pullback Strategy of a Trading Champion", "datum": "unbekannt",
     "url": "https://www.youtube.com/watch?v=VKNEJA5r8zw", "zugriff": "nur Titel",
     "inhalt": "Interview – Inhalt nur als Video; nicht ausgewertet. Titel nennt „Pullback Strategy“.", "status": "offen – Inhalt nötig"},
    {"id": "M-TL-283", "trader": "Martin Luk", "art": "sekundär (Interview TraderLion)",
     "titel": "283% Gain in 1 Year - The Story of the 22-Year-Old Swing Trader", "datum": "unbekannt",
     "url": "https://www.youtube.com/watch?v=lS9zbnLi1Gg", "zugriff": "nur Titel", "inhalt": "Interview – nur Video; nicht ausgewertet.",
     "status": "offen – Inhalt nötig"},
    {"id": "M-YT", "trader": "Martin Luk", "art": "primär", "titel": "YouTube @martinlukkt (Livestreams)", "datum": "laufend (zuletzt 2026-11-30)",
     "url": "https://www.youtube.com/@martinlukkt", "zugriff": "nur Titel",
     "inhalt": "RSS: 15 jüngste Streams; Beschreibungen ohne Regeln. Titel nennen Trades (z. B. „SOXX short“ 28.10.2026, „USO Long“ "
               "13.10.2026) – Kandidaten für die Originaltrade-Datenbank (Etappe 5), Inhalt nicht ausgewertet.",
     "status": "Titel erfasst"},
    {"id": "M-X", "trader": "Martin Luk", "art": "primär", "titel": "X/Twitter @martinlukkt", "datum": "laufend", "url": "https://x.com/martinlukkt",
     "zugriff": "nicht zugänglich", "inhalt": "X erfordert Anmeldung; aus dieser Umgebung nicht erreichbar.", "status": "offen"},
]

# ------------------------------------------------------------------------------------------------ Regeln
def _r(id_, system, setup, bereich, text, kat, quelle=None, zitat=None, prog="ja", param=None, hinweis=None):
    return {"id": id_, "system": system, "setup": setup, "bereich": bereich, "text": text, "kategorie": kat,
            "quelle": quelle, "zitat": zitat, "programmierbar": prog, "parameter": param or {}, "hinweis": hinweis}


QM = "Qullamaggie"
ML = "Martin Luk"
REGELN = [
    # ---------------- Qullamaggie: allgemein / Auswahl
    _r("QA-01", QM, "alle", "Auswahl", "Momentum-Universum: die 1–2 % Aktien mit der größten Kurssteigerung über 1, 3 und 6 Monate.",
       "A", "Q-SETUPS", "Scan for the 1 or 2% of stocks that are up the most over these 3 timeframes", "ja",
       {"fenster_tage": [21, 63, 126], "top_prozent": 2},
       "Handelstage-Umrechnung (21/63/126) ist unsere Annahme; ob die Rangliste je Zeitraum oder kombiniert gilt, ist offen."),
    _r("QA-02", QM, "alle", "Auswahl", "ADR % = 100 × (Mittel der 20 letzten Hoch/Tief-Verhältnisse − 1).", "A", "Q-FAQ",
       "It’s the average daily range in % over the past 20 sessions.", "ja", {"adr_tage": 20}),
    _r("QA-03", QM, "alle", "Auswahl", "Mindestkurs, Mindestvolumen, Dollar-Volumen, Mindest-ADR, Marktkapitalisierung und Float: in den "
       "gelesenen Texten NICHT genannt (vermutlich im Momentum-Scan-Clip). Testwerte bis zur Verifikation.", "D", None, None, "ja",
       {"min_kurs": 5.0, "min_dollar_volumen": 5_000_000, "min_adr_prozent": 4.0},
       "Experimentelle Liquiditätsfilter – keine Originalregel."),
    _r("QA-04", QM, "alle", "Ablauf", "Watchlist, Alarme und Stückzahl stehen VOR Handelsbeginn fest.", "A", "Q-SETUPS",
       "You need to have a watchlist ready before the market open.", "ja"),
    _r("QA-05", QM, "alle", "Chart", "Einziger Intraday-Indikator: VWAP. Charting TC2000, Intraday eSignal (nur zur Eröffnung).", "A",
       "Q-SETUPS", "VWAP (the only intraday indicator I really use)", "ja"),
    _r("QA-06", QM, "alle", "Chart", "Gleitende Durchschnitte 10, 20 (teils 50) Tage. SMA oder EMA wird nicht gesagt.", "C", "Q-SETUPS",
       "“surfs” the rising 10- and 20-day. and sometimes toe 50-day moving average", "teilweise", {"ma": [10, 20, 50]},
       "MA-Typ offen → Backtest prüft SMA und EMA getrennt."),
    _r("QA-07", QM, "alle", "Markt", "Marktfilter (z. B. Nasdaq über steigendem 10/20-Tage-MA): in den gelesenen Texten NICHT genannt; "
       "nur Hinweis, dass Erfolg stark vom Bullenmarkt abhängt.", "D", "Q-SETUPS",
       "In a bullish market it is very common to get moves that are 10-20x+ your initial risk", "teilweise",
       {"index": "QQQ", "ma": 20}, "Experimenteller Filter; Backtest mit und ohne."),
    # ---------------- Breakout
    _r("QB-01", QM, "Breakout", "Chart", "Vorlauf: großer Anstieg von 30–100 %+ in den letzten 1–3 Monaten (über Tage bis Wochen).", "A",
       "Q-SETUPS", "A big move higher sometime in the past 1-3 months. This move can be anywhere from 30-100%+", "ja",
       {"min_anstieg": 0.30, "fenster_tage": 63}),
    _r("QB-02", QM, "Breakout", "Chart", "Geordneter Pullback/Konsolidierung mit höheren Tiefs und enger werdender Spanne.", "A", "Q-SETUPS",
       "An orderly pullback and consolidation with higher lows and tightening range", "teilweise",
       {"enger_faktor": 0.7}, "„Geordnet“ und „enger werdend“ sind diskretionär; Näherung: Spanne 2. Hälfte < 70 % der 1. Hälfte (D)."),
    _r("QB-03", QM, "Breakout", "Chart", "Konsolidierung dauert meist 2 Wochen bis 2 Monate.", "A", "Q-SETUPS",
       "The consolidation phase is usually 2 weeks to 2 months.", "ja", {"min_tage": 10, "max_tage": 42}),
    _r("QB-04", QM, "Breakout", "Chart", "Während der Konsolidierung „surft“ der Kurs auf dem steigenden 10-/20-Tage-MA.", "A", "Q-SETUPS",
       "the stock price “surfs” the rising 10- and 20-day", "teilweise", {"ma": [10, 20]}),
    _r("QB-05", QM, "Breakout", "Einstieg", "Entry am Opening-Range-High (erste 1-, 5- oder 60-Minuten-Kerze; 60-min-Kerze = 9:30–10:00) "
       "oder einfach beim Ausbruch im Tageschart.", "A", "Q-SETUPS", "Enter on the opening range highs.", "ja",
       {"orh_minuten": [1, 5, 60]}, "Tagesdaten-Backtest: Ausbruch über Konsolidierungshoch (Näherung, C)."),
    _r("QB-06", QM, "Breakout", "Einstieg", "Antizipierter Einstieg vor dem Ausbruch möglich, aber weniger effektiv.", "A", "Q-SETUPS",
       "can also be traded by anticipating the breakout but I don’t find it as effective", "nein"),
    _r("QB-07", QM, "Breakout", "Risiko", "Stop immer am Tagestief; Stop nicht weiter als ADR bzw. ATR.", "A", "Q-SETUPS",
       "Stop is always lows of the day and stop should not be wider than the ATR or ADR", "ja", {"max_stop_adr": 1.0},
       "Widerspruch zu QE-06 (dort bis 1,5×)."),
    _r("QB-08", QM, "Breakout", "Ausstieg", "Nach 3–5 Tagen 1/3 bis 1/2 verkaufen, Stop auf Einstand.", "A", "Q-SETUPS",
       "You should sell 1/3 to 1/2 of the position after 3-5 days, and then move the stop to break even.", "ja",
       {"teil_tage": [3, 5], "teil_anteil": [0.33, 0.5]}),
    _r("QB-09", QM, "Breakout", "Ausstieg", "Rest mit 10- oder 20-Tage-MA nachziehen: Ausstieg beim ersten SCHLUSSKURS unter dem MA "
       "(Anfänger: 10-Tage).", "A", "Q-SETUPS", "You wait for the first CLOSE below the 10- day.", "ja", {"trail_ma": [10, 20]}),
    _r("QB-10", QM, "Breakout", "Chart", "Muster: High-Tight-Flags, flache Kanäle, symmetrische/fallende Dreiecke; funktioniert auch im "
       "Wochen- und 1/5-min-Chart.", "A", "Q-SETUPS", "It’s pretty much flat channels, symmertrical and descending triangles.", "nein"),
    # ---------------- Episodic Pivot
    _r("QE-01", QM, "Episodic Pivot", "Auswahl", "Gap up von mindestens 10 %.", "A", "Q-SETUPS", "An EP needs to be a gap of 10%+", "ja",
       {"min_gap": 0.10}),
    _r("QE-02", QM, "Episodic Pivot", "Auswahl", "Großes Volumen vorbörslich oder in den ersten 5–10 Minuten; ideal: durchschnittliches "
       "Tagesvolumen in den ersten 15–30 Minuten.", "A", "Q-SETUPS",
       "Many times the best ones have traded their average daily volume in the first 15-30 minutes", "teilweise",
       {"vol_faktor_tag": 3.0}, "Ohne Intraday-Historie: Tagesvolumen ≥ 3× Durchschnitt als Näherung (D). Artikel 2021 nennt 15–20 min."),
    _r("QE-03", QM, "Episodic Pivot", "Auswahl", "Bei Earnings-EP: hohes Wachstum (ideal dreistellig YoY bei EPS und Umsatz), deutlicher "
       "Beat der Analystenschätzung, Anhebung der Guidance.", "A", "Q-EP",
       "Ideally triple digit year over year (YoY) earnings and sales growth", "teilweise", {},
       "Braucht historische Earnings-Daten (fehlen kostenlos)."),
    _r("QE-04", QM, "Episodic Pivot", "Auswahl", "Am besten nach 3–6+ Monaten Seitwärtsphase; nach großem Vorlauf/zweitem EP höhere "
       "Fehlerquote.", "A", "Q-EP", "The best EPs are on stocks ones that have gone sideways for 3-6 months or more.", "teilweise",
       {"seitwaerts_tage": 63, "max_vorlauf": 0.5}, "„Seitwärts“ als max. 50 % Anstieg in 63 Tagen vor dem Gap ist Näherung (D)."),
    _r("QE-05", QM, "Episodic Pivot", "Einstieg", "Entry am 1-min-Opening-Range-High, Aufstocken am 5-min-High; alternativ 5-/60-min-High.",
       "A", "Q-EP", "if i bought the 1-minute highs I may add on the 5-minute highs", "ja", {"orh_minuten": [1, 5, 60]}),
    _r("QE-06", QM, "Episodic Pivot", "Risiko", "Stop am Tagestief, höchstens 1× (max. 1,5×) ADR bzw. ATR.", "A", "Q-EP",
       "Make sure your stop is no more than 1x, or maximum 1.5x the average daily range", "ja", {"max_stop_adr": 1.5}),
    _r("QE-07", QM, "Episodic Pivot", "Ausstieg", "Nachziehen mit 10-/20-Tage-MA, sobald der MA den Initial-Stop übersteigt; 2021 auch "
       "„20- oder 50-Tage oder was am besten funktioniert“.", "A", "Q-SETUPS",
       "Trail your stop with the 10- or 20-day moving average once they surpass your initial stop.", "ja",
       {"trail_ma": [10, 20, 50]}, "Zwei Aussagen im selben Text – Backtest vergleicht 10/20/50."),
    _r("QE-08", QM, "Episodic Pivot", "Auswahl", "EP-Arten: Earnings/Guidance, Regulierung/Politik, FDA/Biotech, Verträge/Partnerschaften, "
       "Sektor-EP.", "A", "Q-EP", "sector EP (when you have a sector that is red hot", "nein"),
    # ---------------- Parabolic Short / Long
    _r("QP-01", QM, "Parabolic Short", "Auswahl", "Anstieg 50–100 %+ in wenigen Tagen/Wochen (Large Caps) bzw. 300–1000 %+ (Small Caps).",
       "A", "Q-SETUPS", "A stock up 50-100%+ in a few days or weeks (if larger cap) or 300-1000%+ (if smaller cap).", "ja",
       {"min_anstieg_gross": 0.5, "min_anstieg_klein": 3.0, "fenster_tage": 15},
       "Grenze Large/Small Cap nicht genannt; Fensterlänge 15 Tage ist Näherung (D)."),
    _r("QP-02", QM, "Parabolic Short", "Auswahl", "Mindestens 3–5 Tage in Folge gestiegen.", "A", "Q-SETUPS",
       "The stock should be up 3-5+ days in a row.", "ja", {"min_tage_folge": 3}),
    _r("QP-03", QM, "Parabolic Short", "Einstieg", "Short am Opening-Range-Low (1/5 min), an der ersten roten 5-min-Kerze oder beim "
       "gescheiterten VWAP-Rücklauf.", "A", "Q-SETUPS", "you can short on the opening range lows (1-minute, 5-minute candles)", "ja"),
    _r("QP-04", QM, "Parabolic Short", "Risiko", "Stop am Tageshoch bzw. bei Rückeroberung des VWAP.", "A", "Q-SETUPS",
       "The stop is highs of the day or if VWAP fail, a reclaim of the VWAP.", "ja"),
    _r("QP-05", QM, "Parabolic Short", "Ausstieg", "Kursziel: 10- und 20-Tage-MA.", "A", "Q-SETUPS",
       "The target area is the 10- and 20-day moving averages", "ja", {"ziel_ma": [10, 20]}),
    _r("QP-06", QM, "Parabolic Short", "Risiko", "Riskantestes Setup; Chance/Risiko eher 5–10×, dafür höhere Trefferquote. Nicht zu früh.",
       "A", "Q-SETUPS", "This setup is more like 5-10x risk reward", "nein"),
    _r("QL-01", QM, "Parabolic Long", "Einstieg", "Nach Absturz von 50–60 %+ in wenigen Tagen: Long am ORH, an der ersten grünen 5-min-Kerze "
       "oder beim Ausbruch nach oben. Selten.", "A", "Q-SETUPS",
       "any time a successful parabolic short goes down 50-60%+ in a few days, that’s the premise for the long setup", "ja",
       {"min_fall": 0.5, "fenster_tage": 5}),
    # ---------------- Risiko allgemein
    _r("QR-01", QM, "alle", "Risiko", "Risiko je Trade meist 0,25–1 %, selten über 1 % (FAQ: meist 0,3–0,5 %).", "A", "Q-SETUPS",
       "My risk on most trades is usually 0.25-1%. I rarely risk more than 1%", "ja", {"risiko": [0.0025, 0.01]},
       "Unsere Testparameter (0,25 %) sind davon getrennt."),
    _r("QR-02", QM, "alle", "Risiko", "Positionsgröße meist 10–20 % des Kontos (FAQ: 5–25 %, meist 10–15 %).", "A", "Q-FAQ",
       "Generally 5%-25% with most being around 10-15%.", "ja", {"position": [0.05, 0.25]}),
    _r("QR-03", QM, "alle", "Risiko", "Nie mehr als 30 % des Kontos über Nacht in einer Aktie/ETF.", "A", "Q-SETUPS",
       "I don’t believe you should ever have more than 30% of your account over night in any stock or ETF.", "ja",
       {"max_position_nacht": 0.30}),
    _r("QR-04", QM, "alle", "Risiko", "Mentale und harte Stops; immer Market-Stops, nie Limit-Stops.", "A", "Q-FAQ",
       "I always use market stops, never limit stops.", "ja"),
    _r("QR-05", QM, "alle", "Risiko", "Kennzahlen (Info, keine Regel): Trefferquote 25 % (2019), CAGR 268 % (2013–2019), größter Drawdown "
       "50 % (2014), sonst 15–20 % angestrebt.", "A", "Q-FAQ", "I try to contain them at 15-20%, which happen a few times per year.", "nein"),
    _r("QR-06", QM, "alle", "Ablauf", "Tagesablauf: ab 13 Uhr (Stockholm) Premarket-Mover, in der Earnings-Saison ab 14–14:30 Uhr "
       "Gap-Ups prüfen, ab 15 Uhr Gapper und Nachrichten.", "A", "Q-FAQ", "During earnings season only: 14/14:30 start checking for earnings winners",
       "teilweise"),
    # ---------------- Martin Luk (keine Originalquelle ausgewertet!)
    _r("ML-01", ML, "Pullback", "Einstieg", "Kernstrategie: Pullback-Trading in starken Aktien.", "C", "M-TL-969",
       "The Pullback Strategy of a Trading Champion", "teilweise", {},
       "Nur aus dem Videotitel eines Interviews (Sekundärquelle) – Inhalt nicht ausgewertet."),
    _r("ML-02", ML, "EMA-Pullback", "Chart", "EMA-Perioden für Pullbacks (Testwerte 9/21/50 EMA).", "D", None, None, "ja",
       {"ema": [9, 21, 50]}, "ANNAHME ohne eingesehene Quelle – muss aus den Interviews/Streams verifiziert werden."),
    _r("ML-03", ML, "AVWAP-Reclaim", "Chart", "Anchored VWAP ab markanten Punkten (Testwerte: Earnings-Gap, letztes Swing-Tief, "
       "Jahreshoch/-tief) – Rückeroberung als Einstieg.", "D", None, None, "teilweise", {"anker": ["gap", "swing_tief", "hoch_52w"]},
       "ANNAHME – Ankerwahl in der Quelle zu prüfen."),
    _r("ML-04", ML, "Pullback", "Risiko", "Stop unter Tagestief bzw. letztem höheren Tief (Testregel).", "D", None, None, "ja", {},
       "ANNAHME – zu verifizieren."),
    _r("ML-05", ML, "alle", "Auswahl", "Universum: Momentum-Leader mit hoher relativer Stärke (Testwerte wie QA-01/QA-03).", "D", None,
       None, "ja", {"fenster_tage": [21, 63, 126]}, "ANNAHME – zu verifizieren."),
    _r("ML-06", ML, "Short", "Einstieg", "Handelt auch Short-Seite und ETFs (Streamtitel: „SOXX short“, „EWZ crash“, „USO Long“, "
       "„Firing shorts“).", "C", "M-YT", "SOXX short | 28 Oct 2026", "nein", {},
       "Aus Streamtiteln abgeleitet (Primärkanal, nur Titel) – Regeln dazu unbekannt."),
]

# ------------------------------------------------------------------------------------------------ Widersprueche / offene Punkte
WIDERSPRUECHE = [
    {"regeln": ["QB-07", "QE-06"], "text": "Max. Stop-Weite: „nicht weiter als ADR/ATR“ (Breakout, 2021-01) vs. „1×, maximal 1,5×“ "
     "(EP, 2021-11).", "umgang": "Je Setup die eigene Aussage verwenden; Sensitivität 1,0/1,5 testen."},
    {"regeln": ["QE-07"], "text": "EP-Trailing: „10- oder 20-Tage“ vs. „20- oder 50-Tage oder was am besten funktioniert“ (gleicher "
     "Artikel).", "umgang": "10/20/50 im Backtest getrennt; keine Auswahl nach bester Rendite ohne Out-of-Sample."},
    {"regeln": ["QE-02"], "text": "Volumen-Zeitfenster: 15–30 min (2021-01) vs. 15–20 min (2021-11).", "umgang": "Intraday-Daten nötig."},
    {"regeln": ["QR-01"], "text": "Risiko je Trade: 0,25–1 % (Setups) vs. meist 0,3–0,5 % (FAQ); früher 0,5–1,5 %.",
     "umgang": "Zeitliche Entwicklung; für unsere Tests gelten eigene Parameter."},
    {"regeln": ["QR-02"], "text": "Positionsgröße: 10–20 % (Setups) vs. 5–25 %, meist 10–15 % (FAQ).", "umgang": "Info."},
]

OFFEN = [
    "Qullamaggie: exakte Scanner-Filter (Momentum-Scan, EP-Scan) – nur als Twitch-Clip/Video vorhanden.",
    "Qullamaggie: SMA oder EMA? Farben/Layout in TC2000 – nicht schriftlich dokumentiert.",
    "Qullamaggie: Marktfilter und Verhalten vor Quartalszahlen – nicht schriftlich dokumentiert.",
    "Martin Luk: praktisch alle Regeln – Inhalte nur in Videos/Interviews/X. Vorschlag: Du siehst die zwei TraderLion-Interviews "
    "und erfasst Aussagen mit Zeitstempel im Formular; ich ordne sie dann ein.",
    "Originaltrades (Etappe 5): Streamtitel von Martin Luk nennen Ticker/Richtung, aber keine Kurse.",
]

DATENBEDARF = [
    ("Tageskurse US-Aktien inkl. delisteter Werte (gegen Survivorship Bias)", "fehlt",
     "Bezahlquelle nötig, z. B. Norgate Data, EODHD (mit delisted), Polygon/Massive. Kostenlos: Yahoo nur heutige Listings."),
    ("Intraday-Historie ab 2015 (1/5/60 min) für ORH/ORL-Einstiege", "fehlt", "Polygon/Massive, Alpaca (ab 2016, IEX/SIP je Plan)."),
    ("Premarket-Daten und -Volumen", "fehlt", "Polygon/Massive; Alpaca."),
    ("Historische Earnings (EPS/Umsatz, Schätzungen, Überraschung)", "fehlt", "z. B. Financial Modeling Prep, Zacks, EODHD."),
    ("Leihkosten/Verfügbarkeit für Shorts", "fehlt", "Nur über Broker (IBKR), historisch kaum verfügbar."),
    ("Tageskurse heute gelisteter Aktien, Indizes, SPY/QQQ", "vorhanden", "Yahoo (bereits in Trading Intelligence genutzt)."),
    ("Echtzeitkurse für Paper-Trading", "nach Einrichtung", "Alpaca Paper (IEX-Feed), Schlüssel über sicheres Formular."),
]

ETAPPEN = [
    ("1", "Quellenregister + Regelwerke A/B", "in Arbeit – dieser Stand"),
    ("2", "Scanner (Python) + Watchlist + Pine-Script v6", "offen"),
    ("3", "Backtest ab 2015 (Tagesbasis, Kosten, IS/Val/OOS, Walk-Forward, Monte Carlo)", "offen"),
    ("4", "Paper-Portfolios A/B (Alpaca), Handelsplan, Tagesbericht, Mail + Discord, 3 Betriebsmodi", "offen"),
    ("5", "Originaltrades + Copy-Trading (Schnell-Eintrag), Setup-Score 0–100, danach C/D", "offen"),
    ("6", "Ausbildung + Chart-Replay", "offen"),
]


# ------------------------------------------------------------------------------------------------ Hilfen
def regeln(system=None, setup=None, kategorie=None):
    return [r for r in REGELN if (system is None or r["system"] == system) and (setup is None or r["setup"] == setup)
            and (kategorie is None or r["kategorie"] == kategorie)]


def setups(system):
    aus = []
    for r in REGELN:
        if r["system"] == system and r["setup"] not in aus:
            aus.append(r["setup"])
    return aus


def playbook(system, setup):
    """Regeln eines Setups (+ allgemeine 'alle') nach Bereich geordnet -> {bereich: [regel]}."""
    aus = {b: [] for b in BEREICHE}
    for r in REGELN:
        if r["system"] == system and r["setup"] in (setup, "alle"):
            aus[r["bereich"]].append(r)
    return {b: v for b, v in aus.items() if v}


def statistik():
    """Zaehlungen je System und Kategorie."""
    aus = {}
    for r in REGELN:
        aus.setdefault(r["system"], {k: 0 for k in KATEGORIEN})[r["kategorie"]] += 1
    return aus


def pruefen():
    """Konsistenzpruefung -> Liste von Fehlertexten (leer = ok)."""
    fehler = []
    ids = {q["id"] for q in QUELLEN}
    gesehen = set()
    for r in REGELN:
        if r["id"] in gesehen:
            fehler.append(f"{r['id']}: doppelte ID")
        gesehen.add(r["id"])
        if r["kategorie"] not in KATEGORIEN:
            fehler.append(f"{r['id']}: Kategorie {r['kategorie']}")
        if r["bereich"] not in BEREICHE:
            fehler.append(f"{r['id']}: Bereich {r['bereich']}")
        if r["quelle"] and r["quelle"] not in ids:
            fehler.append(f"{r['id']}: Quelle {r['quelle']} fehlt im Register")
        if r["kategorie"] == "A":
            q = next((x for x in QUELLEN if x["id"] == r["quelle"]), None)
            if not q or q["zugriff"] != "gelesen" or not r["zitat"]:
                fehler.append(f"{r['id']}: Kategorie A braucht gelesene Quelle + Zitat")
            elif len(r["zitat"].split()) > 30:
                fehler.append(f"{r['id']}: Zitat zu lang")
        if r["kategorie"] == "D" and not r["hinweis"]:
            fehler.append(f"{r['id']}: Kategorie D braucht Hinweis")
    for w in WIDERSPRUECHE:
        for rid in w["regeln"]:
            if rid not in gesehen:
                fehler.append(f"Widerspruch verweist auf unbekannte Regel {rid}")
    return fehler
