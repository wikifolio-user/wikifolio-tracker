"""Index- & Futures-Systeme, Phase 0: Quellenregister, Machbarkeitsanalyse, erste bestaetigte Regeln, Wettbewerbe,
Maerkte und Plattformen. Gleiche Kategorien wie momentum_regeln (A/B/C/D), gleiche Regelstruktur.

Es werden keine Orders ausgefuehrt. Videos/Livestreams/Telegram werden nach Vorgabe nicht heruntergeladen bzw. keine
fremden Untertitel gelesen; Bezahlinhalte werden nicht umgangen - deren Inhalt ist NICHT ausgewertet.
Zitate sind kurze woertliche Auszuege (Belegstellen, " … " trennt Fragmente aus mehrspaltigem PDF-Satz)."""
from momentum_regeln import BEREICHE, KATEGORIEN, _r

VERSION = "index-phase0 + Henrik Thomas (2026-12-04)"

# ------------------------------------------------------------------------------------------------ Trader + Machbarkeit
# Bewertung 0-3: quellen (frei lesbare Regeltexte), regeln (Konkretheit), automatisierbar, daten (kostenlos testbar)
TRADER = [
    {"id": "A", "name": "David Trullás", "maerkte": "NQ, ES (Futures, intraday)",
     "quellen": 1, "regeln": 0, "automatisierbar": 1, "daten": 2, "copy": "nicht umsetzbar",
     "fazit": "Eigene Methoden (Método Trullás, HLIT mit Fibonacci-Retracements, Cyborg Techs) nur im Bezahl-Campus; YouTube "
              "überwiegend Interviews/Markt-Talk (spanisch). Wettbewerbsrenditen extrem hoch (Quartale bis 2.222 %) → hoher Hebel.",
     "naechster_schritt": "Nur Rahmen (Fibonacci-Retracements intraday) als Hypothese; ohne Kursinhalte keine Originalregeln."},
    {"id": "B", "name": "Gerard Garcia", "maerkte": "NQ (Scalping, Prop-Firm)",
     "quellen": 0, "regeln": 0, "automatisierbar": 1, "daten": 2, "copy": "nicht umsetzbar",
     "fazit": "Keine Website mit Regeln; YouTube (spanisch) zu Prop-Firm-Konten, Verlusttagen, Margin. Smart-Money-Begriffe sind "
              "Forschungshypothese, nicht belegt.", "naechster_schritt": "Erfassung über dich (Video-Aussagen) oder zurückstellen."},
    {"id": "C", "name": "Fabio Valentini", "maerkte": "NQ (Order-Flow-Scalping, NY-Session)",
     "quellen": 1, "regeln": 1, "automatisierbar": 0, "daten": 0, "copy": "nicht umsetzbar",
     "fazit": "Kostenlose Masterclass (Video, Chart Academy) – nur Beschreibung gelesen: Direction/Location/Aggression, Footprint, "
              "CVD, Volume Profile, 0,25 % Risiko, Stopp nach 3 Verlusten. Order Flow braucht Tickdaten mit Aggressor-Seite (kostenpflichtig).",
     "naechster_schritt": "Risiko-Regeln übernehmbar; Order-Flow-Teil erst mit Bezahldaten (Databento/Rithmic) – sonst nur dokumentierter Ersatz."},
    {"id": "D", "name": "Tom Hougaard", "maerkte": "DAX, FTSE, Dow, Nasdaq (CFD/Spreadbet, intraday)",
     "quellen": 1, "regeln": 0, "automatisierbar": 1, "daten": 2, "copy": "teilweise",
     "fazit": "4 kostenlose Telegram-Kanäle mit Live-Calls; Track Record nur für 2021 (Punkte, ungeprüft). Tägliche Live-Videos. "
              "Schriftliche Setup-Regeln auf der Website nicht vorhanden (Bücher kostenpflichtig).",
     "naechster_schritt": "Copy-Trading-Test nur möglich, wenn du den Kanälen beitrittst und Calls (manuell/Schnell-Eintrag) erfasst."},
    {"id": "E", "name": "Robin Kömel / Suricate Trading", "maerkte": "Futures, v. a. Rohstoffe (CoT, Terminkurven, Saisonalität)",
     "quellen": 1, "regeln": 1, "automatisierbar": 2, "daten": 2, "copy": "nicht umsetzbar",
     "fazit": "Regelwerk-Bausteine öffentlich genannt (CoT-Daten, Terminkurven, Saisonalität, Volume Profile); Details nur im Seminar. "
              "Schwerpunkt Rohstoffe, nicht Index-Intraday. CoT-Daten sind frei (CFTC).",
     "naechster_schritt": "CoT/Saisonalität als Marktphasen-/Filterbaustein testen (Kategorie C/D)."},
    {"id": "F", "name": "Kevin Davey", "maerkte": "Futures, algorithmisch",
     "quellen": 2, "regeln": 1, "automatisierbar": 3, "daten": 2, "copy": "nicht umsetzbar",
     "fazit": "Liefert v. a. den VALIDIERUNGSSTANDARD (Strategy Factory: Out-of-Sample, Walk-Forward, Monte Carlo). Eine Mini-S&P-"
              "Strategie ist laut Website vollständig offengelegt (Zugang über Anmeldung – nicht ausgewertet).",
     "naechster_schritt": "Validierungsablauf für alle Strategien übernehmen; offengelegte Strategie nur mit deiner Anmeldung."},
    {"id": "G", "name": "Adam Mancini", "maerkte": "ES/SPX (intraday)",
     "quellen": 1, "regeln": 1, "automatisierbar": 1, "daten": 2, "copy": "nicht umsetzbar",
     "fazit": "Hauptsetup Failed Breakdown, Level-zu-Level-Management (eigene Website). Tägliche Levels im (teils kostenpflichtigen) "
              "Substack/X – diskretionär gesetzt, keine Live-Entries.",
     "naechster_schritt": "Methodik-Artikel auf Substack lesen (Freigabe tradecompanion.substack.com nötig); Failed Breakdown "
                          "mit eigenen Levels (Vortageshoch/-tief, Overnight) testen (C)."},
    {"id": "H", "name": "Linda Bradford Raschke", "maerkte": "Futures (S&P, Bonds, Rohstoffe), Tages- und Intraday",
     "quellen": 3, "regeln": 3, "automatisierbar": 3, "daten": 3, "copy": "nicht umsetzbar",
     "fazit": "Beste Quellenlage: freie Interview-Artikel mit exakten Regeln (Holy Grail, ADX-Filter, 3-10-Oszillator, Keltner). "
              "Turtle Soup steht im Buch „Street Smarts“ (nicht frei).", "naechster_schritt": "Erste Einzelstrategie (Phase 1)."},
    {"id": "I", "name": "Al Brooks", "maerkte": "E-mini S&P (5-min), Forex",
     "quellen": 2, "regeln": 2, "automatisierbar": 2, "daten": 3, "copy": "nicht umsetzbar",
     "fazit": "Freies Glossar mit präzisen Definitionen (High 2/Low 2, Signal Bar, Wedge) und sein Chart-Setup (5-min, 20-EMA). "
              "Kurs kostenpflichtig; viel Kontext-Diskretion.", "naechster_schritt": "High-2/Low-2 als zweite Einzelstrategie (Phase 1)."},
    {"id": "J", "name": "Henrik Thomas", "maerkte": "ES/S&P 500 (Beispiel), intraday-swing; Profil: Swing, Aktien, Optionen",
     "quellen": 1, "regeln": 2, "automatisierbar": 2, "daten": 1, "copy": "nicht umsetzbar",
     "fazit": "TradeTheTraders / World Class Edge (Junior Trader laut Teamseite). Setup „zweiter Test einer Business Zone“ ist nur "
              "über zwei Sekundär-Zusammenfassungen (copyorders) lesbar; das Originalvideo ist nicht ausgewertet. CVD/Value Area "
              "brauchen Volumen- bzw. Tickdaten.",
     "naechster_schritt": "Originalaussagen über „Erfassen“ bestätigen; danach Variante HT-01 (ohne Delta) auf CFD-Basis testen."},
    {"id": "K", "name": "Tom Vorwald", "maerkte": "unbekannt (nur Videotitel erfasst)",
     "quellen": 0, "regeln": 0, "automatisierbar": 0, "daten": 1, "copy": "nicht umsetzbar",
     "fazit": "Eigener YouTube-Kanal; Video qlfGTyoZ9Kk („Dieser 20-Jährige riskiert nur 0,3 % pro Trade“) nicht angesehen. "
              "Getrennt von Henrik Thomas geführt.", "naechster_schritt": "Nur über deine Erfassung aus dem Video."},
    {"id": "L", "name": "Patrick Nill", "maerkte": "unbekannt (nur Videotitel erfasst)",
     "quellen": 0, "regeln": 0, "automatisierbar": 0, "daten": 1, "copy": "nicht umsetzbar",
     "fazit": "TTT-Video „Trading-Weltmeister Patrick Nill zeigt seine 200 % Strategie“ (2026-01-14) nicht angesehen; "
              "Weltmeister-Titel nicht gegen Wettbewerbslisten geprüft.", "naechster_schritt": "Nur über deine Erfassung aus dem Video."},
]

# ------------------------------------------------------------------------------------------------ Quellenregister
QUELLEN = [
    {"id": "I-RASCHKE-AIQ", "trader": "Linda Bradford Raschke", "art": "primär (Interview)",
     "titel": "AIQ Opening Bell: Interview with „Street Smarts“ Author Linda Bradford Raschke", "datum": "1997-08",
     "url": "https://lindaraschke.net/wp-content/uploads/2026/01/august1997.pdf", "zugriff": "gelesen",
     "inhalt": "Holy-Grail-Regeln (ADX 14 > 30, Rücklauf an 20-EMA, Buy-Stop über Vorkerze, Stop am Swing-Tief).", "status": "ausgewertet"},
    {"id": "I-RASCHKE-SC93", "trader": "Linda Bradford Raschke", "art": "primär (Interview)",
     "titel": "Stocks & Commodities: The Discerning Trader", "datum": "1993-09",
     "url": "https://lindaraschke.net/wp-content/uploads/2026/01/Discerning-trader.pdf", "zugriff": "gelesen",
     "inhalt": "ADX-Regeln (kein Trading bei ADX < 20 fallend; nie gegen ADX > 32 steigend).", "status": "ausgewertet"},
    {"id": "I-RASCHKE-AT04", "trader": "Linda Bradford Raschke", "art": "primär (Interview)",
     "titel": "Active Trader Interview Teil 2 (Indikator-Checkliste)", "datum": "2004-03",
     "url": "https://lindaraschke.net/wp-content/uploads/2026/03/raschke_pt2_0304.pdf", "zugriff": "gelesen",
     "inhalt": "3-10-Oszillator (3/10 SMA, 16er Signallinie), ADX 14, Keltner 2,5 ATR um 20-EMA, Holy-Grail-Beispiel S&P 2003.",
     "status": "ausgewertet"},
    {"id": "I-RASCHKE-ART", "trader": "Linda Bradford Raschke", "art": "primär", "titel": "Articles (Übersicht, 11 PDFs)", "datum": "1993–2004",
     "url": "https://lindaraschke.net/articles/", "zugriff": "gelesen",
     "inhalt": "8 PDFs mit Text gelesen, 3 PDFs ohne Textebene (Bild-Scans: Omega, ftrader, upstairs) – nicht ausgewertet.",
     "status": "teilweise"},
    {"id": "I-BROOKS-GLOSSAR", "trader": "Al Brooks", "art": "primär", "titel": "Price Action Trading Glossary", "datum": "ohne Datum",
     "url": "https://www.brookstradingcourse.com/price-action-trading-terms-glossary/", "zugriff": "gelesen",
     "inhalt": "Definitionen High 1–4, Low 1–4, Signal Bar, Second Entry, Wedge, Measured Move.", "status": "ausgewertet"},
    {"id": "I-BROOKS-SETUP", "trader": "Al Brooks", "art": "primär", "titel": "My day trading setup", "datum": "2020-12-20",
     "url": "https://www.brookstradingcourse.com/how-to-trade-manual/day-trading-setup/", "zugriff": "gelesen",
     "inhalt": "5-min-Emini, 20-Bar-EMA plus 20-EMA des 60-min-Charts.", "status": "ausgewertet"},
    {"id": "I-BROOKS-KURS", "trader": "Al Brooks", "art": "primär", "titel": "Brooks Trading Course (100+ h Video)", "datum": "laufend",
     "url": "https://www.brookstradingcourse.com/", "zugriff": "nicht ausgewertet", "inhalt": "Kostenpflichtig (399 $).",
     "status": "offen"},
    {"id": "I-VALENTINI-MC", "trader": "Fabio Valentini", "art": "sekundär (Kursplattform-Beschreibung)",
     "titel": "Complete Order Flow Trading System (Masterclass)", "datum": "ohne Datum",
     "url": "https://www.chartacademy.com/masterclass/complete-order-flow-trading-system", "zugriff": "gelesen",
     "inhalt": "Beschreibung gelesen; die 5 Video-Lektionen (1,4 h, kostenloses Konto) NICHT ausgewertet.", "status": "teilweise"},
    {"id": "I-TRULLAS-WEB", "trader": "David Trullás", "art": "primär (Werbeseite)", "titel": "Live in Trading by David Trullás",
     "datum": "ohne Datum", "url": "https://liveintrading.com/", "zugriff": "gelesen",
     "inhalt": "Methodennamen, keine Regeln; Kurs kostenpflichtig.", "status": "ausgewertet (kaum Regeln)"},
    {"id": "I-TRULLAS-YT", "trader": "David Trullás", "art": "primär", "titel": "YouTube @davidtrullas", "datum": "laufend",
     "url": "https://www.youtube.com/@davidtrullas", "zugriff": "nur Titel", "inhalt": "Interviews, Bitcoin-/Markt-Talk.", "status": "Titel erfasst"},
    {"id": "I-GARCIA-YT", "trader": "Gerard Garcia", "art": "primär", "titel": "YouTube @GerardGarciafx", "datum": "laufend",
     "url": "https://www.youtube.com/@GerardGarciafx", "zugriff": "nur Titel", "inhalt": "Prop-Firm-Konten, Verlusttage, Margin.",
     "status": "Titel erfasst"},
    {"id": "I-TOM-LIVE", "trader": "Tom Hougaard", "art": "primär", "titel": "Live Trading (Telegram-Kanäle)", "datum": "ohne Datum",
     "url": "https://tradertom.com/live-trading/", "zugriff": "gelesen", "inhalt": "4 kostenlose Telegram-Kanäle (Day, Swing, Resource, "
     "TradeFromChart).", "status": "ausgewertet"},
    {"id": "I-TOM-TR", "trader": "Tom Hougaard", "art": "primär", "titel": "Telegram Live Track Record", "datum": "2021-11-22",
     "url": "https://tradertom.com/resource/telegram-live-track-record/", "zugriff": "gelesen",
     "inhalt": "Punkte je Markt 2021 (z. B. DAX +1.369,3, Nasdaq −301,2), Hinweis auf Prüfung seit 07/2018; Tabellen nicht verlinkt "
               "abrufbar. Seitdem nicht aktualisiert.", "status": "ausgewertet"},
    {"id": "I-TOM-YT", "trader": "Tom Hougaard", "art": "primär", "titel": "YouTube @TraderTom (tägliche Live-Sessions)", "datum": "laufend",
     "url": "https://www.youtube.com/@TraderTom", "zugriff": "nur Titel", "inhalt": "Live DAX/FTSE und Dow/Nasdaq Trading.",
     "status": "Titel erfasst"},
    {"id": "I-SURICATE", "trader": "Robin Kömel / Suricate Trading", "art": "primär", "titel": "Suricate Trading – Start / Suri App",
     "datum": "ohne Datum", "url": "https://suricate-trading.de/", "zugriff": "gelesen",
     "inhalt": "Regelwerk-Bausteine CoT, Terminkurven, Saisonalität, Volume Profile; Seminare kostenpflichtig.", "status": "ausgewertet"},
    {"id": "I-DAVEY", "trader": "Kevin Davey", "art": "primär", "titel": "KJ Trading Systems – Startseite", "datum": "ohne Datum",
     "url": "https://kjtradingsystems.com/", "zugriff": "gelesen",
     "inhalt": "Strategy Factory (Validierung), offengelegte Mini-S&P-Strategie (hinter Anmeldung).", "status": "ausgewertet"},
    {"id": "I-MANCINI", "trader": "Adam Mancini", "art": "primär", "titel": "Mancini Trading", "datum": "© 2025",
     "url": "https://www.mancini-trading.com/", "zugriff": "gelesen",
     "inhalt": "Failed Breakdown als Hauptsetup, Level-zu-Level-Management; Methodik auf Substack verlinkt.", "status": "ausgewertet"},
    {"id": "I-MANCINI-METH", "trader": "Adam Mancini", "art": "primär", "titel": "My Trade Methodology (Substack)", "datum": "unbekannt",
     "url": "https://tradecompanion.substack.com/p/my-trade-methodology-fundamentals", "zugriff": "nicht zugänglich",
     "inhalt": "Host nicht freigegeben (nächster Schritt).", "status": "offen"},
    {"id": "I-WCC", "trader": "Wettbewerbe", "art": "sekundär (Veranstalter)", "titel": "World Cup Trading Championship Standings + Historie",
     "datum": "Stand 2026-12-03", "url": "https://www.worldcupchampionships.com/world-cup-trading-championship-historical-standings",
     "zugriff": "gelesen", "inhalt": "Ranglisten 2021–2026 (Futures, Quartals-Day-Trading).", "status": "ausgewertet"},
    {"id": "I-X", "trader": "diverse", "art": "primär", "titel": "X/Twitter (Mancini, Hougaard u. a.)", "datum": "laufend",
     "url": "https://x.com/AdamMancini4", "zugriff": "nicht zugänglich", "inhalt": "Anmeldung nötig.", "status": "offen"},
    {"id": "I-HT-TEAM", "trader": "Henrik Thomas", "art": "primär (Anbieterseite)", "titel": "TradeTheTraders – Team",
     "datum": "Stand 2026-12-04", "url": "https://tradethetraders.com/team", "zugriff": "gelesen",
     "inhalt": "Profil: Swing Trader / Junior Trader, >2 J. bei TTT, >9 J. an den Märkten; Swing, langfristige Aktien, Optionen; "
               "Discord-Support, Live-Marktplanung und Live-Trading-Webinare für WCE. Keine Regeln.", "status": "ausgewertet"},
    {"id": "I-HT-CO-PROP", "trader": "Henrik Thomas", "art": "sekundär (Interview-Zusammenfassung)",
     "titel": "copyorders: How to pass a prop firm challenge", "datum": "ohne Datum",
     "url": "https://copyorders.com/research/how-to-pass-a-prop-firm-challenge/", "zugriff": "gelesen",
     "inhalt": "Zusammenfassung eines Interviews mit vier Tradern (u. a. Henrik Thomas): Business Zones = Value Area High/Low, "
               "zweiter Ausbruch, CVD, 1-min Equal Highs, Ziel nächste Zone. Quelle des Interviews nicht verlinkt.", "status": "ausgewertet"},
    {"id": "I-HT-CO-FOUR", "trader": "Henrik Thomas", "art": "sekundär (Interview-Zusammenfassung)",
     "titel": "copyorders: What four funded traders use to clear a test", "datum": "ohne Datum",
     "url": "https://copyorders.com/research/what-four-funded-traders-use-to-clear-a-test/", "zugriff": "gelesen",
     "inhalt": "Zweite Fassung desselben Interviews (gleicher Herausgeber → keine unabhängige Bestätigung).", "status": "ausgewertet"},
    {"id": "I-HT-TTT-PROP", "trader": "Henrik Thomas", "art": "primär (Video)",
     "titel": "TTT: So bestehst du JEDE Prop Challenge – KLAU dir diese EXAKTE Strategie!", "datum": "2026-03-22",
     "url": "https://www.youtube.com/watch?v=9sKfRt6lDVw", "zugriff": "nur Titel (RSS)",
     "inhalt": "Vermutlich das zusammengefasste Interview (vier Trader, Prop Challenge) – Zuordnung NICHT bestätigt; nicht angesehen.",
     "status": "offen"},
    {"id": "I-VORWALD-03", "trader": "Tom Vorwald", "art": "primär (Video)",
     "titel": "Dieser 20-Jährige riskiert nur 0,3 % pro Trade (Komplette Strategie)", "datum": "unbekannt",
     "url": "https://youtu.be/qlfGTyoZ9Kk", "zugriff": "nur Titel (oEmbed)",
     "inhalt": "Kanal @TomVorwald (nicht TTT). Ob es um Henrik Thomas geht und worauf sich 0,3 % beziehen, ist nicht geprüft.",
     "status": "offen"},
    {"id": "I-NILL-TTT", "trader": "Patrick Nill", "art": "primär (Video)",
     "titel": "Erstmalig: Trading-Weltmeister Patrick Nill zeigt seine 200 % Strategie!", "datum": "2026-01-14",
     "url": "https://www.youtube.com/watch?v=rERZtTAY7hY", "zugriff": "nur Titel (RSS)", "inhalt": "Nicht angesehen.", "status": "offen"},
]

LR = "Linda Bradford Raschke"
HT = "Henrik Thomas"
AB = "Al Brooks"
REGELN = [
    _r("LR-01", LR, "Holy Grail", "Auswahl", "Trendstärke: 14-Perioden-ADX zuerst über 30 und steigend.", "A", "I-RASCHKE-AIQ",
       "The 14-period ADX must initially be greater than 30 and rising.", "ja", {"adx": 14, "adx_min": 30}),
    _r("LR-02", LR, "Holy Grail", "Einstieg", "Rücklauf an die 20-Perioden-EMA (ADX dreht dabei meist nach unten); bei Berührung "
       "Buy-Stop über dem Hoch der Vorkerze (Short spiegelbildlich).", "A", "I-RASCHKE-AIQ",
       "When the price touches the 20 period moving average, put a buy … stop above the high of the previous bar.", "ja", {"ema": 20}),
    _r("LR-03", LR, "Holy Grail", "Ausstieg", "Nach Ausführung Schutz-Stop am neu gebildeten Swing-Tief, Stop mit wachsendem Gewinn "
       "nachziehen.", "A", "I-RASCHKE-AIQ",
       "Once filled, enter a protective sell stop at the newly formed swing … low. Trail stops as profits grow.", "teilweise", {},
       "Art des Nachziehens nicht spezifiziert → Varianten im Backtest (D)."),
    _r("LR-04", LR, "alle", "Markt", "Keine Trades, wenn ADX unter 20 und fallend; nie gegen einen Markt mit ADX über 32 und steigend.",
       "A", "I-RASCHKE-SC93", "I will not try to trade against a market where the ADX is above 32 and rising.", "ja",
       {"adx_min_aktiv": 20, "adx_kein_fade": 32}),
    _r("LR-05", LR, "alle", "Chart", "3-10-Oszillator: Differenz aus 3- und 10-Tage-SMA, Signallinie = 16er SMA davon (als MACD-"
       "Einstellung 3/10/16).", "A", "I-RASCHKE-AT04",
       "It’s the difference between a three-day simple moving average and a 10-day simple moving average.", "ja",
       {"schnell": 3, "langsam": 10, "signal": 16}),
    _r("LR-06", LR, "alle", "Chart", "Keltner-Kanäle: 2,5 ATR um eine 20-Perioden-EMA.", "A", "I-RASCHKE-AT04",
       "lines placed 2.5 average true ranges on either side of a 20-period exponential moving average.", "ja", {"ema": 20, "atr_mult": 2.5}),
    _r("LR-07", LR, "Turtle Soup", "Einstieg", "Turtle Soup (Fehlausbruch unter 20-Tage-Tief) – Regeln stehen im Buch „Street Smarts“, "
       "nicht in den freien Artikeln.", "D", None, None, "ja", {"tief_tage": 20},
       "ANNAHME – exakte Regeln nicht aus eingesehener Quelle; Buch nötig."),
    _r("AB-01", AB, "High 2 / Low 2", "Einstieg", "High 2: nach einem High 1 und einem tieferen Hoch ist die nächste Kerze der Korrektur, "
       "deren Hoch über dem Vorkerzen-Hoch liegt, ein High 2 (Low 2 spiegelbildlich).", "A", "I-BROOKS-GLOSSAR",
       "the next bar in this correction whose high is above the prior bar’s high is a high 2.", "teilweise", {},
       "„Korrektur“/„Bull Flag“ braucht eine Trenddefinition (D: z. B. über 20-EMA)."),
    _r("AB-02", AB, "High 2 / Low 2", "Einstieg", "Signal Bar = Kerze unmittelbar vor der Einstiegskerze.", "A", "I-BROOKS-GLOSSAR",
       "The bar immediately before the bar in which an entry order is filled (the entry bar).", "ja"),
    _r("AB-03", AB, "alle", "Chart", "5-Minuten-Emini-Chart mit 20-Bar-EMA und der 20-EMA des 60-Minuten-Charts.", "A", "I-BROOKS-SETUP",
       "My chart for day trading the 5-minute Emini has two exponential moving averages (EMAs), each based on 20 bars.", "ja",
       {"zeiteinheit_min": 5, "ema": 20, "htf_min": 60}),
    _r("AB-04", AB, "Wedge", "Chart", "Wedge/High 3 = Drei-Schub-Pullback im Trend; mit dem Trend beim ersten Signal einsteigen.", "A",
       "I-BROOKS-GLOSSAR", "Since it is a with-trend setup, enter on the first signal.", "teilweise"),
    _r("FV-01", "Fabio Valentini", "alle", "Risiko", "0,25 % Risiko je Trade, Handelsstopp nach drei Verlusten am Tag.", "C",
       "I-VALENTINI-MC", "the risk framework (0.25 percent per trade, stop after three losses)", "ja",
       {"risiko": 0.0025, "max_verluste_tag": 3}, "Sekundärquelle (Kursplattform beschreibt ihn); Videos nicht ausgewertet."),
    _r("FV-02", "Fabio Valentini", "alle", "Einstieg", "Dreistufiges Modell Direction – Location – Aggression; Markt als Balance oder "
       "Imbalance lesen (Auction Market Theory).", "C", "I-VALENTINI-MC", "his three-step framework (Direction, Location, Aggression)",
       "nein", {}, "Inhalt der Stufen nur im Video; Aggression = Order Flow (Tickdaten nötig)."),
    _r("AM-01", "Adam Mancini", "Failed Breakdown", "Einstieg", "Hauptsetup Failed Breakdown, ergänzt durch wenige Nebensetups; "
       "Trigger wird vor dem Trade definiert.", "A", "I-MANCINI",
       "Failed Breakdowns are my primary setup, supported by a small number of secondary setups.", "teilweise", {},
       "Genaue Definition (Level, Rückeroberung, Zeit) steht in der Methodik auf Substack – noch nicht gelesen."),
    _r("AM-02", "Adam Mancini", "alle", "Ausstieg", "Standardisiertes Level-zu-Level-Management für Teilgewinne, Exit-Größen und "
       "Stop-Nachzug.", "A", "I-MANCINI", "I use a standardized, level-to-level process for taking profits, sizing exits, and moving stops.",
       "teilweise"),
    _r("DT-01", "David Trullás", "HLIT", "Einstieg", "Intraday-Technik mit Retracements mit und gegen den Markt sowie psychologischen "
       "Levels aus Fibonacci-Zahlen/-Verhältnissen.", "C", "I-TRULLAS-WEB",
       "Técnica intradiaria basada en retrocesos a favor y en contra de Mercado", "nein", {},
       "Nur Methodenbeschreibung (Werbeseite), keine Parameter."),
    _r("DT-02", "David Trullás", "Cyborg Techs", "Risiko", "Wendepunkt-Technik mit Chance/Risiko über 1:3.", "C", "I-TRULLAS-WEB",
       "con relaciones Beneficio/Pérdida superiores a 1:3", "teilweise", {"crv_min": 3}),
    _r("SU-01", "Robin Kömel / Suricate Trading", "alle", "Markt", "Regelwerk aus CoT-Daten, Terminkurven, Saisonalitäten und Volume Profile.",
       "A", "I-SURICATE", "Das Regelwerk basiert auf CoT-Daten (Commitment of Traders), Terminkurven, Saisonalitäten und dem Volume Profile.",
       "teilweise", {}, "Gewichtung/Schwellen nur im Seminar."),
    _r("KD-01", "Kevin Davey", "alle", "Ablauf", "Strategien entstehen durch disziplinierte Validierung, nicht in der Ideenphase "
       "(Out-of-Sample, Walk-Forward, Monte Carlo) – gilt bei uns für ALLE Strategien.", "A", "I-DAVEY",
       "Performance emerges after disciplined validation — not during idea generation", "ja"),
    _r("TH-01", "Tom Hougaard", "alle", "Ablauf", "Live-Calls kostenlos in vier Telegram-Kanälen (Day, Swing, Research, TradeFromChart).",
       "A", "I-TOM-LIVE", "I run four (4) Telegram channels. They are all free.", "teilweise", {},
       "Grundlage für Copy-Trading-Test (Modus A), Regeln selbst nicht schriftlich."),
    # Henrik Thomas: alles aus Sekundaerquellen (C) bzw. eigene Annahmen (D) – bis Originalaussagen erfasst sind
    _r("HTR-01", HT, "Business Zone Long", "Chart", "Business Zones = Value Area High und Low aus dem Market Profile (im Beispiel: "
       "zwei Zonen vom Vortag); Profil-Theorie muss man dafür nicht beherrschen.", "C", "I-HT-CO-PROP",
       "he draws business zones, which are value-area highs and lows from the market profile", "teilweise", {"va_prozent": 70},
       "70 % Value Area ist Standard, nicht von ihm genannt; Volumen-Profil braucht Volumendaten (CFD nur Tick-Volumen)."),
    _r("HTR-02", HT, "Business Zone Long", "Markt", "Intraday-Swing auf dem S&P 500 (Beispiel); Trade muss laufen dürfen – deshalb "
       "nutzt er ihn in Prüfungen (Evaluation), nicht auf Funded- oder Eigenkapital-Konten.", "C", "I-HT-CO-PROP",
       "An evaluation has the time. Funded accounts and his own capital he would rather not tie up in the hold.", "ja", {}),
    _r("HTR-03", HT, "Business Zone Long", "Einstieg", "Struktur + erster Ausbruch: Markt fällt, konsolidiert unter einer Zone, dreht, "
       "schiebt kurz darüber und findet keine Akzeptanz (fällt zurück) – erst dann wird es interessant.", "C", "I-HT-CO-PROP",
       "pushed briefly above it, and did not find acceptance. That is where he gets interested.", "teilweise", {},
       "„Akzeptanz“ ist nicht definiert → Varianten (D), z. B. keine 2 Schlusskurse über der Zone."),
    _r("HTR-04", HT, "Business Zone Long", "Einstieg", "Kaufdruck: kumuliertes Delta (CVD) des Tages zeigt zunehmend aggressive Käufer "
       "als stützendes Signal für Long.", "C", "I-HT-CO-PROP",
       "Cumulative delta for the day showed buyers getting more aggressive as the session went on", "teilweise", {},
       "Braucht Tickdaten mit Aggressor-Seite (bzw. request.footprint() in TradingView, Bezahlplan)."),
    _r("HTR-05", HT, "Business Zone Long", "Einstieg", "Einstieg erst beim ZWEITEN Ausbruch über die Zone, nicht beim ersten.", "C",
       "I-HT-CO-PROP", "Price goes above, comes back under, and the second time it goes above is the trade.", "ja", {}),
    _r("HTR-06", HT, "Business Zone Long", "Einstieg", "Feinentry im 1-Minuten-Chart: zweiter Schub bricht Equal Highs (dort sauberer "
       "als im 5-Minuten-Chart).", "C", "I-HT-CO-PROP",
       "On the one-minute chart that second push was a breakout through equal highs, cleaner than on the five-minute.", "teilweise",
       {"zeiteinheit_min": 1}, "„Equal Highs“ braucht Toleranz (D, z. B. 2 Ticks)."),
    _r("HTR-07", HT, "Business Zone Long", "Ausstieg", "Ziel ist die nächste Business Zone (Halten von Zone zu Zone).", "C",
       "I-HT-CO-PROP", "the target is the next business zone", "ja", {}),
    _r("HTR-08", HT, "alle", "Risiko", "Risikohöhe ist laut Aussage Sache des Traders – keine feste Prozentzahl im gelesenen Text.", "C",
       "I-HT-CO-PROP", "Risk size, he says, is the trader's choice.", "ja", {}),
    _r("HTR-09", HT, "alle", "Risiko", "0,3 % Risiko je Trade (Testparameter, Vergleich mit 0,25 % aus dem Gesamtrahmen).", "D",
       "I-VORWALD-03", None, "ja", {"risiko": 0.003},
       "ANNAHME – 0,3 % steht nur im Videotitel; ob Henrik gemeint ist und ob Konto-, Challenge- oder Drawdown-Basis, ist offen."),
    _r("HTR-10", HT, "Business Zone Long", "Ausstieg", "Stop unter dem Tief des Rücklaufs zwischen erstem und zweitem Ausbruch.", "D",
       None, None, "ja", {}, "ANNAHME – Stop-Platzierung steht in keiner gelesenen Quelle."),
    _r("HTR-11", HT, "Business Zone Short", "Einstieg", "Short spiegelbildlich (erster Bruch unter VAL ohne Akzeptanz, CVD fallend, "
       "zweiter Bruch, 1-min Equal Lows, Ziel nächste Zone darunter).", "D", None, None, "teilweise", {},
       "EXPERIMENTELL – nur das Long-Beispiel ist beschrieben."),
]

WETTBEWERB = [
    # (Jahr/Zeitraum, Wettbewerb, Platz, Name, Netto %)
    ("2026 (bis 03.12.)", "World Cup Futures", 1, "David Trullas Vila", 309.2),
    ("2026 (bis 03.12.)", "World Cup Futures", 2, "Gerard Garcia", 287.2),
    ("2026 (bis 03.12.)", "World Cup Futures", 4, "Suricate Trading GmbH", 183.7),
    ("2026-27 (bis 03.12.)", "Global Cup Futures", 1, "Suricate Trading GmbH", 72.7),
    ("2026-27 (bis 03.12.)", "Global Cup Futures", 2, "Gerard Garcia", 59.4),
    ("2026 Q3", "Futures Day Trading", 1, "David Trullas Vila", 1350.8),
    ("2026 Q3", "Futures Day Trading", 2, "Gerard Garcia", 684.4),
    ("2026 Q2", "Futures Day Trading", 1, "David Trullas Vila", 2222.6),
    ("2026 Q1", "Futures Day Trading", 1, "David Trullas Vila", 585.4),
    ("2025", "World Cup Futures", 1, "Tirutrade AG", 324.7),
    ("2025 Q4", "Futures Day Trading", 1, "David Trullas Vila", 930.7),
    ("2025 Q3", "Futures Day Trading", 1, "David Trullas Vila", 800.6),
    ("2025 Q2", "Futures Day Trading", 1, "David Trullas Vila", 712.1),
    ("2025 Q1", "Futures Day Trading", 2, "David Trullas Vila", 291.0),
    ("2025 Q1", "Futures Day Trading", 3, "Fabio Valentini", 169.7),
    ("2024", "World Cup Futures", 1, "Brent Carlile", 532.3),
    ("2024 Q4", "Futures Day Trading", 2, "Fabio Valentini", 218.3),
    ("2024 Q1", "Futures Day Trading", 3, "Fabio Valentini", 89.5),
    ("2024 Q1–Q4", "Futures Day Trading", 1, "DDNK Nazri Khan (4 Quartale Platz 1)", 357.2),
    ("2023", "World Cup Futures", 1, "Ivan Scherman", 491.4),
    ("2023 Q4", "Futures Day Trading", 2, "Fabio Valentini", 68.6),
    ("2022", "World Cup Futures", 1, "Stefan Seibert", 262.3),
    ("2021", "World Cup Futures", 1, "Kevin McCormick", 253.8),
    ("2005–2007", "World Cup Trading", 1, "Kevin Davey (2006: 1., 2005/2007: 2.)", 106.7),
]
WETTBEWERB_HINWEISE = [
    "Quartalsrenditen von mehreren hundert bis über 2.000 % sind nur mit sehr hohem Hebel auf kleinen Konten möglich – "
    "sie sagen wenig über reproduzierbare Regeln aus. Kein Trader wird allein wegen der Rendite übernommen.",
    "Datenfehler beim Veranstalter: 2025 Q1 Platz 1 (Sergio Fernandez Borja) steht auf der aktuellen Seite mit 317,5 %, in der "
    "Historie mit 31,75 %.",
    "Kandidaten mit wiederholten Erfolgen: DDNK Nazri Khan (2024 viermal Quartals-Platz 1), Patrick Pomer (Global Cup 2025-26: "
    "704,6 %), Fu-Chieh Hsieh – Quellenlage noch nicht geprüft.",
]

MAERKTE = [
    # Symbol, Name, Boerse, Punktwert, Tick, Daten kostenlos
    ("NQ / MNQ", "Nasdaq 100 (E-mini / Micro)", "CME", "20 $ / 2 $ je Punkt", "0,25 Pkt", "Yahoo NQ=F täglich; 1-min CFD-Historie (HistData/Dukascopy)"),
    ("ES / MES", "S&P 500 (E-mini / Micro)", "CME", "50 $ / 5 $ je Punkt", "0,25 Pkt", "Yahoo ES=F täglich; 1-min CFD-Historie"),
    ("FDAX / FDXM / FDXS", "DAX 40 (Standard / Mini / Micro)", "Eurex", "25 € / 5 € / 1 € je Punkt", "0,5 / 1 / 1 Pkt",
     "kein Futures-Feed kostenlos; Kassa ^GDAXI (Yahoo), 1-min CFD-Historie"),
    ("YM / MYM", "Dow Jones (E-mini / Micro)", "CBOT", "5 $ / 0,50 $ je Punkt", "1 Pkt", "Yahoo YM=F täglich"),
    ("RTY / M2K", "Russell 2000 (E-mini / Micro)", "CME", "50 $ / 5 $ je Punkt", "0,1 Pkt", "Yahoo RTY=F täglich"),
    ("FESX / FSXE", "Euro Stoxx 50 (Standard / Micro)", "Eurex", "10 € / 1 € je Punkt", "1 Pkt", "kein Futures-Feed kostenlos"),
]
MAERKTE_HINWEIS = ("Kontraktdaten nach Börsenspezifikation (Stand Wissen, vor Verwendung in der Risiko-Engine gegen CME/Eurex prüfen). "
                   "Signale werden NICHT ungeprüft zwischen Kassa, Future, Micro, ETF und CFD übertragen (andere Kurse, Zeiten, Kosten).")

PLATTFORMEN = [
    ("Interactive Brokers", "Broker + Daten + API", "Futures CME/Eurex, Paper-Konto, API (TWS/IB Gateway muss laufen)", "ja",
     "Empfohlen für spätere Futures-Paper-Anbindung"),
    ("Tradovate", "Broker + Plattform", "US-Futures, Web-API", "eingeschränkt (Eurex fehlt, EU-Kunden prüfen)", "Prop-Firm-Standard"),
    ("NinjaTrader", "Plattform (+ US-Broker)", "Strategien in C#, Backtest", "Plattform ja, Brokerage für EU eingeschränkt", "Brooks nutzt sie"),
    ("Sierra Chart", "Plattform + Datenfeed", "Order Flow/Footprint, Denali-Feed, ACSIL (C++)", "ja", "Order-Flow-Daten mit Aggressor"),
    ("Quantower", "Plattform", "Footprint, Mehrbroker (Rithmic, CQG, IB)", "ja", "Order Flow"),
    ("ATAS", "Plattform", "Footprint/Cluster, Rithmic/CQG", "ja", "Order Flow (Valentini-Umfeld)"),
    ("Bookmap", "Visualisierung", "Orderbuch-Heatmap, API", "ja", "kein Broker"),
    ("Databento / Rithmic / CQG", "Datenanbieter", "Tick-/Orderbuchdaten mit Aggressor-Seite, historisch", "ja (kostenpflichtig)",
     "Voraussetzung für Order-Flow-Backtests"),
    ("TradingView (kostenlos)", "Charting", "Pine v6; keine Webhooks, kein Pine Screener", "ja", "Indikatoren zum Ansehen"),
]

ETAPPEN = [
    ("0", "Quellenregister + Machbarkeit (dieser Stand)", "in Arbeit"),
    ("1", "Einzelstrategien Raschke (Holy Grail, ADX-Filter) + Brooks (High 2/Low 2) auf NQ/ES/DAX, Validierung nach Davey", "offen"),
    ("2", "Gemeinsame Risiko-/Paper-Engine mit Momentum-Projekt (Kontraktgrößen, Limits, Kill Switch, Journal), Pine v6", "offen"),
    ("3", "Weitere Trader je Quellenlage, Copy-Test Hougaard (falls du Calls erfasst), Marktphasen-Engine", "offen"),
    ("4", "Order Flow + Futures-genaue Tests (nur mit Bezahldaten), Hybrid erst nach Einzelvalidierung, Ausbildung", "offen"),
]

# ------------------------------------------------------------------------------------------------ Henrik Thomas: Ablauf + Varianten
# Ablauf laut deiner (sekundaeren) Interview-Zusammenfassung, abgeglichen mit copyorders: (Schritt, Regel, Stand)
HT_ABLAUF = [
    ("1 Business Zones markieren (VAH/VAL)", "HTR-01", "in 2. Sekundärquelle enthalten"),
    ("2 Struktur: Abverkauf, Konsolidierung unter der Zone", "HTR-03", "in 2. Sekundärquelle enthalten (nur als Beispiel)"),
    ("3 Erster Ausbruch über die Zone", "HTR-03", "in 2. Sekundärquelle enthalten"),
    ("4 Keine Akzeptanz / Rückfall unter die Zone", "HTR-03", "enthalten, aber nicht definiert"),
    ("5 CVD zeigt Kaufdruck", "HTR-04", "in 2. Sekundärquelle enthalten"),
    ("6 Zweiter Ausbruch = Trade", "HTR-05", "in 2. Sekundärquelle enthalten"),
    ("7 Einstieg über 1-min-Struktur (Equal Highs)", "HTR-06", "in 2. Sekundärquelle enthalten"),
    ("8 Ziel: nächste Business Zone", "HTR-07", "in 2. Sekundärquelle enthalten"),
    ("Stop", "HTR-10", "nirgends genannt → Annahme"),
    ("Short-Setup", "HTR-11", "nirgends beschrieben → experimentell"),
]
HT_HINWEIS = ("Alle acht Schritte stehen auch bei copyorders – das ist aber ebenfalls eine Zusammenfassung (ohne Link zum Video). "
              "Eine Bestätigung durch Originalaussagen von Henrik Thomas fehlt; deshalb bleibt alles Kategorie C/D.")

# (ID, Name, Abweichung, Daten, testbar mit kostenlosen Daten)
HT_VARIANTEN = [
    ("HT-01", "Basis ohne Delta", "VAH/VAL Vortag, Rückfall, 2. Ausbruch, 1-min Equal Highs, Ziel nächste Zone, Stop HTR-10",
     "1-min-Kurse + Volumen", "teilweise (CFD-Tickvolumen als Näherung)"),
    ("HT-02", "Basis + CVD-Filter", "HT-01 nur wenn CVD seit Sessionbeginn steigt (HTR-04)", "Tickdaten mit Aggressor",
     "nein"),
    ("HT-03", "5-min-Bestätigung", "Einstieg auf 5-min-Struktur statt 1-min", "5-min-Kurse + Volumen", "teilweise"),
    ("HT-04", "Mehrtages-Zonen", "Value Area aus mehreren Tagen (Composite) statt nur Vortag", "1-min-Kurse + Volumen", "teilweise"),
    ("HT-05", "Short spiegelbildlich", "HTR-11 – experimentell, getrennt ausgewertet", "wie HT-01/02", "teilweise"),
]
HT_TESTPLAN = [
    "Märkte: zuerst NQ und ES, danach FDAX und YM nur experimentell (getrennt ausgewiesen).",
    "Risiko je Trade: 0,25 % (Gesamtrahmen) gegen 0,3 % (HTR-09) – Basis Kontostand der Simulation; 0,3 %-Bezug im Original offen.",
    "Zielkennzahlen nur aus echten Testläufen; bis dahin keine Trefferquoten oder Renditen.",
    "Pine v6: request.footprint() liefert Footprint/Delta nur mit TradingView-Bezahlplan – im kostenlosen Plan nicht nutzbar.",
]


# ------------------------------------------------------------------------------------------------ Hilfen
def regeln(trader=None, kategorie=None):
    return [r for r in REGELN if (trader is None or r["system"] == trader) and (kategorie is None or r["kategorie"] == kategorie)]


def machbarkeit(t):
    """Summe der vier 0-3-Bewertungen -> (punkte von 12, einstufung)."""
    p = t["quellen"] + t["regeln"] + t["automatisierbar"] + t["daten"]
    return p, ("hoch" if p >= 9 else "mittel" if p >= 6 else "gering")


def rangfolge():
    return sorted(TRADER, key=lambda t: -machbarkeit(t)[0])


def pruefen():
    fehler = []
    ids = {q["id"] for q in QUELLEN}
    namen = {t["name"] for t in TRADER}
    gesehen = set()
    for r in REGELN:
        if r["id"] in gesehen:
            fehler.append(f"{r['id']}: doppelte ID")
        gesehen.add(r["id"])
        if r["system"] not in namen:
            fehler.append(f"{r['id']}: Trader {r['system']} unbekannt")
        if r["kategorie"] not in KATEGORIEN or r["bereich"] not in BEREICHE:
            fehler.append(f"{r['id']}: Kategorie/Bereich")
        if r["quelle"] and r["quelle"] not in ids:
            fehler.append(f"{r['id']}: Quelle fehlt")
        if r["kategorie"] == "A":
            q = next((x for x in QUELLEN if x["id"] == r["quelle"]), None)
            if not q or q["zugriff"] != "gelesen" or not r["zitat"] or not q["art"].startswith("primär"):
                fehler.append(f"{r['id']}: A braucht gelesene Primärquelle + Zitat")
        if r["kategorie"] == "D" and not r["hinweis"]:
            fehler.append(f"{r['id']}: D braucht Hinweis")
    alle = {r["id"] for r in REGELN}
    for schritt, rid, _ in HT_ABLAUF:
        if rid not in alle:
            fehler.append(f"Ablauf {schritt}: Regel {rid} fehlt")
    for t in TRADER:
        for k in ("quellen", "regeln", "automatisierbar", "daten"):
            if not 0 <= t[k] <= 3:
                fehler.append(f"{t['name']}: {k} außerhalb 0-3")
    return fehler
