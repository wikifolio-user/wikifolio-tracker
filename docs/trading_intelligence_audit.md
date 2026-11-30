# Trading Intelligence – Systemaudit (Stufe 1: Bestandsaufnahme und Tiefenprüfung)

Stand: 2026-11-30 · Prüfgegenstand: Code-Stand `main` nach PR #185 · Prüfer: Claude Code (automatisiert)

**Status dieses Berichts:** Bestandsaufnahme, Messungen und Bewertung sind abgeschlossen. **Es wurde noch nichts am
System verändert.** Jede Maßnahme unten ist ein Vorschlag, der vor der Umsetzung freigegeben werden muss. Deshalb ist
der Score „nach Optimierung“ noch offen.

Kennzeichnung im Bericht:

- ✅ **geprüft**: Code gelesen oder Ausgabe nachgesehen.
- 🧪 **getestet**: selbst nachgerechnet, mit Angabe des Verfahrens.
- 🛠 **umgesetzt**: im System geändert. Das trifft in dieser Stufe auf nichts zu.
- 💡 **empfohlen**.
- ❔ **nicht überprüfbar**.
- ⏳ **offen**.

---

## 1. Management-Zusammenfassung

1. **Technik, Transparenz und Automatisierung sind solide.** Das System läuft alle 15 Minuten über GitHub Actions. Die Signal-Datenbank ist manipulationssicher (append-only mit Hash-Kette). Die Backtests sind walk-forward ohne Repainting, es werden keine Orders ausgeführt, und Zugangsdaten liegen nur in GitHub-Secrets.
2. **Die Signalqualität ist der kritische Schwachpunkt.**
   - Nach Handelskosten haben **18 der 20 Kombinationen aus Ebene und Richtung keinen positiven Erwartungswert**. 🧪
   - Vier davon sind sogar **signifikant negativ**: NDX 5m Short, NDX 15m Short, DAX 5m Short und NDX 1d Short (t ≈ −2,0 bis −2,6).
   - Der einzige Kandidat mit positivem Erwartungswert ist **DAX 1d Long**: Ø +1,43 % je Trade nach Kosten, 90-%-KI +0,25 % bis +2,57 %, t = 2,0. Nach Korrektur für 20 parallele Tests ist auch das **nicht statistisch gesichert**.
3. **Der Opportunity-Score ist nicht kalibriert.**
   - v2 ist im Testzeitraum durchgefallen, v3 hat ihn nur für Long knapp bestanden und ist nicht aktiv.
   - Trotzdem steht er groß in den Mails, z. B. „Score 89 – Starkes Setup“. Das vermittelt eine Sicherheit, die nicht belegt ist (**P0**).
4. **Die Einzelsignale sind zu häufig, um allein brauchbar zu sein.** 🧪 In den letzten 3 Jahren gab es beim NDX an **45 % aller Handelstage** ein Long-Setup und an **39 %** ein Short-Setup, an **14 %** sogar beides gleichzeitig (DAX ähnlich). Ohne strengen Evidenzfilter ist das Rauschen, kein Signal.
5. **Belastbar ist bisher nur ein Signal.** Die Kombi „Extrem unter Mittelwert + RSI < 35 + > 10 % unter EMA 200“ hat Lern- und Testzeitraum getrennt bestanden: Test ab 2019 110 Fälle, Ø +6,4 % in 20 Tagen nach Kosten, 66 % positiv gegenüber 59 % Basis. Je Index sind das aber nur 17 bzw. 18 Fälle.
6. **Ein Risiko-Modul fehlt fast ganz.** Es gibt keine Positionsgrößen, kein Risikobudget und keine Pause nach Verlustserien. Weil das System nicht handelt, ist das Kapital nicht direkt gefährdet. Wer den Mails folgt, ist aber ungeschützt.

**Gesamtscore vorher: 52 / 100** (gewichtet, Herleitung in Abschnitt 9).
**Kernempfehlung:** Erst die Alarme an Evidenz koppeln (P0), dann Dashboard und Risiko. Neue Indikatoren bringen erst
etwas, wenn das Prüfverfahren für Signale steht.

---

## 2. Bestandsaufnahme ✅

### 2.1 Module

Insgesamt rund 7.000 Zeilen in 14 Modulen plus 4 Testdateien (60 TI-Tests, 85 mit Oberflächen-Rauchtest).

| Modul | Zeilen | Aufgabe |
|---|---|---|
| ti_daten.py | 355 | Universum, Yahoo-Tageskerzen ab 1990, Datenprüfung (Lücken, Alter), Liquidität |
| ti_intraday.py | 213 | HistData-Minutendaten (CFD, ab 11/2010, ~2 Wochen Verzug) + Yahoo Intraday → 5/15/30/60-min-Kerzen |
| ti_technik.py | 673 | Indikatoren (SMA/EMA, RSI, ATR, MACD, Bollinger, OBV, Swings, Unterstützung/Widerstand) und 42 Setups (Long/Short) |
| ti_historie.py | 214 | Ähnliche historische Lagen, Statistik mit Wilson-KI und effektivem n |
| ti_score.py | 155 | Opportunity-Score 0–100, Klassen, Widerspruchsprüfung, Alarmregeln |
| ti_kalibrierung.py | 113 | Ridge-Kalibrierung des Scores (Modelle v2/v3) |
| ti_backtest.py | 427 | Backtest der Setups (Stop/Ziel/Zeit, nach Kosten), Berichte |
| ti_kombi.py | 351 | Kombi-Suche: 8.124 Kombinationen, Lern-/Testzeitraum getrennt |
| ti_trigger.py | 516 | BUY/SHORT-Trigger auf 5/15/30/60 min und 1 Tag, monatliche Walk-Forward-Gewichte, Wächter, Konfluenz |
| ti_signale.py | 201 | Signal-Datenbank (append-only, Hash-Kette), Papier-Verfolgung |
| ti_agenten.py | 462 | 8 Agenten (Scanner, Technik, Historie, Makro, Risiko, Auditor, Chief, Supervisor) |
| ti_agent.py | 464 | Hintergrundlauf, Mailplanung und -versand, Trigger-Lauf, Test-Mail |
| ti_mail.py | 672 | Gmail-SMTP, HTML-Karte, PDF-Bericht, Detail-Chart, Duplikatsperre |
| ti_ui.py | 821 | Streamlit-Ansicht mit 14 Bereichen (nur Admin) |
| trading-intelligence.yml | 97 | Alle 15 min werktags 5–21 Uhr UTC, alle 3 h am Wochenende, Cache |

### 2.2 Datenquellen

| Quelle | Inhalt | Prüfbefund |
|---|---|---|
| Yahoo Finance (inoffizielle API) | Tageskerzen ab 1990, Intraday 60 Tage / 730 Tage | Einzige Quelle für Tagesdaten (Single Point of Failure). Kein Vertrag, Format kann sich jederzeit ändern. ❔ Latenz nicht messbar. |
| HistData.com | 1-min-CFD-Daten NDX/DAX ab 2010 | Abweichung zum Index im Median 0,01 %, 90 % der Tage innerhalb ±0,35 % (2024 gemessen). ~2 Wochen Verzug, Lücke wird mit Yahoo gefüllt. |
| CNN Fear & Greed | Stimmungsindex | Nur Tagesebene, belastbar ab 2021. |
| VIX (Yahoo) | Volatilität | Für Indizes (Angst-Wende, Sorglosigkeits-Ende). |
| Gmail SMTP | Versand | Funktioniert (Test-Mail am 2026-11-30 angekommen). |

**Nicht vorhanden:**
- Wirtschaftskalender: im Signal selbst als „nicht angebunden“ gekennzeichnet.
- Nachrichten, Fundamentaldaten, Orderbuch/Orderflow, Optionsdaten, Marktbreite, Positionierung (COT).

### 2.3 Funktionen der Oberfläche

Die Bereiche heißen Trigger, Übersicht, Super-Chancen, Indizes, Historie, Scanner, Long, Short, Watchlist, Signale,
Performance, Agenten, E-Mails und Einstellungen. Einstellbar sind das Universum (nur Indizes oder alle), die
Index-Auswahl und das Einfrieren der Gewichte.

---

## 3. Signalqualität und Zuverlässigkeit 🧪

### 3.1 Trigger je Ebene nach Kosten

**Verfahren:**
- **Daten:** die gespeicherten Walk-Forward-Trigger aus `ti_modelle/trigger_modell.json`. Je Ebene sind nur die letzten 200 Trigger gespeichert, deshalb gilt der Intraday-Zeitraum hier ab etwa 2019.
- **Kosten:** 0,1 % je Trade auf Tagesebene, 0,05 % intraday. Das ist eine Annahme für Index-CFD oder ETF inklusive Spread.
- **Tagesebene:** nur nicht überlappende Trades, mindestens 28 Kalendertage Abstand.
- **Unsicherheit:** 90-%-Bootstrap-KI mit 2.000 Ziehungen.

| Index | Ebene | Richtung | n | Treffer | Ø je Trade | 90-%-KI | t | Profit Factor | Max. DD (Summe) | Verlustserie |
|---|---|---|---|---|---|---|---|---|---|---|
| NDX | 5m | Short | 198 | 40 % | −0,08 % | −0,15 … −0,02 | −2,0 | 0,66 | −17 % | 7 |
| NDX | 15m | Long | 127 | 46 % | −0,08 % | −0,21 … +0,05 | −1,0 | 0,77 | −12 % | 8 |
| NDX | 15m | Short | 73 | 45 % | −0,17 % | −0,30 … −0,05 | −2,3 | 0,49 | −15 % | 9 |
| NDX | 30m | Long | 91 | 57 % | +0,13 % | −0,11 … +0,38 | 0,9 | 1,31 | −17 % | 6 |
| NDX | 30m | Short | 109 | 41 % | −0,04 % | −0,19 … +0,11 | −0,4 | 0,89 | −12 % | 8 |
| NDX | 60m | Long | 69 | 51 % | +0,08 % | −0,22 … +0,40 | 0,4 | 1,15 | −11 % | 6 |
| NDX | 60m | Short | 131 | 38 % | −0,15 % | −0,32 … +0,03 | −1,4 | 0,72 | −24 % | 7 |
| NDX | 1d | Long | 35 | 60 % | +0,85 % | −1,28 … +2,89 | 0,7 | 1,35 | −36 % | 2 |
| NDX | 1d | Short | 54 | 35 % | −1,75 % | −2,86 … −0,67 | −2,6 | 0,35 | −100 % | 7 |
| DAX | 5m | Short | 200 | 40 % | −0,10 % | −0,16 … −0,04 | −2,5 | 0,54 | −23 % | 10 |
| DAX | 15m | Long | 160 | 47 % | −0,02 % | −0,09 … +0,05 | −0,5 | 0,90 | −11 % | 6 |
| DAX | 15m | Short | 40 | 30 % | −0,10 % | −0,32 … +0,14 | −0,7 | 0,72 | −8 % | 7 |
| DAX | 30m | Long | 99 | 52 % | +0,07 % | −0,12 … +0,24 | 0,6 | 1,21 | −7 % | 4 |
| DAX | 30m | Short | 101 | 40 % | −0,06 % | −0,21 … +0,09 | −0,7 | 0,81 | −12 % | 6 |
| DAX | 60m | Long | 129 | 46 % | −0,36 % | −0,68 … −0,08 | −2,0 | 0,55 | −59 % | 7 |
| DAX | 60m | Short | 71 | 38 % | −0,11 % | −0,31 … +0,10 | −0,9 | 0,73 | −16 % | 9 |
| **DAX** | **1d** | **Long** | **43** | **67 %** | **+1,43 %** | **+0,25 … +2,57** | **2,0** | **2,27** | **−12 %** | 2 |
| DAX | 1d | Short | 46 | 30 % | −0,68 % | −2,43 … +1,24 | −0,6 | 0,76 | −74 % | 10 |

Zur Tabelle:
- **Fehlende Zeilen:** NDX 5m Long hat nur 2 Trigger, DAX 5m Long keinen. Beide sind nicht bewertbar.
- **Max. DD:** Er ist als Summe der Trade-Ergebnisse gerechnet, nicht als Depotkurve mit Positionsgröße.
- **Nicht ermittelt:** Sharpe, Sortino, Calmar und Recovery Factor. Sie setzen eine Depotkurve mit Positionsgröße und Haltezeiten voraus, die es noch nicht gibt (siehe P1-4). ⏳

**Befunde:**
- **Short-Trigger sind durchweg schwach oder negativ.** Ursache: Beide Indizes waren seit 1990 bzw. 2011 überwiegend im Aufwärtstrend, deshalb verlieren Short-Wetten gegen den Trend strukturell. Die Basisquote der Short-Seite liegt bei 37–48 %.
- **Intraday hat praktisch keinen Vorteil.** Die Brutto-Ergebnisse liegen bei ±0,1 % und damit in der Größenordnung der Handelskosten.
- **Der Wächter misst falsch.** Er rechnet über die letzten 30 Trigger brutto und ohne Signifikanzprüfung. Deshalb markiert er z. B. NDX 1d Long als „zuverlässig“, obwohl diese Kombination ab 2019 bei 9 Trades im Minus liegt (Ø −0,84 %), und DAX 1d Short als „zuverlässig“ mit nur 8 Trades ab 2019. Weil eine Tages-Trigger-Mail an „zuverlässig“ hängt, können so Mails ohne belastbare Grundlage entstehen.

### 3.2 Opportunity-Score ✅

- **Kalibrierung:** v2 (aktiv) ist im Testzeitraum für Long und Short **nicht validiert** (`ti_modelle/v2.json`). v3 ist nur für Long validiert und deshalb absichtlich nicht aktiviert.
- **Darstellung:** In Mail und PDF wird „Score 89 – Starkes Setup“ prominent gezeigt. Der Hinweis „nicht validiert“ steht zwar dabei, aber Zahl und Klasse wirken stärker als der Hinweis. Das ist **Scheingenauigkeit**.
- **Schwellenwerte:** Die vorgeschlagenen Klassen (0–19 unbrauchbar … 90–100 außergewöhnlich) lassen sich **nicht empirisch bestätigen**, solange der Score selbst nicht kalibriert ist. ❔

### 3.3 Häufigkeit der Einzelsignale 🧪

Gezählt über die letzten 756 Handelstage, Stand 2026-11-27:

| Index | Tage mit Long-Setup | Tage mit Short-Setup | Beides am selben Tag | Tage mit mind. einem bestätigten Setup |
|---|---|---|---|---|
| NDX | 338 (45 %) | 296 (39 %) | 103 (14 %) | 200 (26 %) |
| DAX | 320 (42 %) | 324 (43 %) | 95 (13 %) | 226 (30 %) |

Einzelne Setups sind damit kein Handelssignal, sondern Kontext. Die Detail-Charts der Mails zeigen alle Setups als
Pfeile. Das ist als Information korrekt, darf aber nicht als „Signal“ verstanden werden (siehe P1-6).

### 3.4 Was belastbar ist ✅

- **Kombi-Signal** „Extrem unter Mittelwert + RSI < 35 + > 10 % unter EMA 200“.
  - Werte: Lernzeitraum 183 Fälle mit Ø +4,8 %, Testzeitraum 110 Fälle mit Ø +6,4 %, jeweils 20 Tage nach Kosten.
  - Einschränkungen: Bei 8.124 geprüften Kombinationen ist ein Zufallstreffer möglich, die strenge Schwelle (t ≥ 3 im Lernzeitraum) begrenzt das aber. Je Index sind es nur 17 bzw. 18 Fälle, und das Signal tritt selten auf.
- **Einzelsetups über das ganze Universum** (Testzeitraum ab 2019, Stop/Ziel, nach Kosten):
  - L_rueckeroberung: 121 Trades, +0,31 R.
  - L_bollinger: 49 Trades, +0,45 R.
  - L_insel: 116 Trades, +0,27 R.
  - Auf die beiden Indizes allein entfallen nur 0–11 Trades je Setup, das ist nicht aussagekräftig.

### 3.5 Repainting, Look-Ahead, Datenlecks ✅

- **Kein Repainting:** Es zählen nur abgeschlossene Kerzen (`zusammenfassen`, `yahoo_intraday`), die laufende Kerze wird verworfen.
- **Kein Look-Ahead:** Die Trigger-Gewichte werden monatlich nur aus Daten vor dem Monat berechnet.
- **Kein Datenleck in der Kombi-Suche:** Lern- und Testzeitraum sind getrennt. Allerdings wurde auf demselben Testzeitraum ab 2019 schon mehrfach entwickelt (Score v1–v3, Kombis, Trigger). Er ist damit **nicht mehr unberührt**. ⚠️
- **Survivorship Bias:** Für die beiden Indizes nicht relevant. Für das Aktien-Universum aus wikifolio-Ordnern besteht er (nur heute existierende Werte). Das ist aktuell nicht im Einsatz.

---

## 4. Informationsqualität ✅

| Kriterium | Befund | Bewertung |
|---|---|---|
| Aktualität | Datenprüfung je Wert (Alter, Lücken der letzten 3 Jahre). Bei veralteten Daten gibt es keine neuen Einstiegssignale (Supervisor). | gut |
| Herkunft / Zeitstempel | Quelle und Zeit stehen in Scan, Mail und Signal-DB. | gut |
| Redundanz | Keine zweite Quelle für Tageskerzen. Ein Yahoo-Ausfall bedeutet keine Signale (sicherer Zustand). | schwach |
| Abgleich | HistData gegen Index einmalig gemessen, kein laufender Abgleich. | ⏳ |
| Kalender / Nachrichten | Fehlen. Signale vor Zinsentscheiden oder Daten (NFP, CPI) laufen ungeprüft. | Lücke |
| Kennzeichnung | „nicht validiert“, „früh“, „vorläufig, Tageskerze offen“ sind vorhanden. | gut |

---

## 5. Benutzerfreundlichkeit und Dashboard ✅ (Code-Prüfung, kein Nutzertest ❔)

- **Zu viele Bereiche:** 14 Bereiche ohne Startseite, die in wenigen Sekunden sagt, was heute wichtig ist. Die
  Informationen sind über Trigger, Übersicht, Super-Chancen und Indizes verteilt.
- **Keine Trennung nach Dringlichkeit:** Handelsmöglichkeit, beobachtungswürdig, Hintergrund und Warnung stehen nicht
  getrennt.
- **Mails:** Seit PR #184/#185 gibt es eine klare Karte (Farbe, „Was tun?“, Kennzahlen) plus PDF. Der Score steht dort
  aber zu prominent (P0-2).
- **Einstellungen:** Es gibt keine Einsteiger-/Expertenmodi und keine gespeicherten Filterprofile. Persönliche
  Einstellungen werden pro Nutzer im State-Repo gespeichert (vorhanden).
- **Mobil:** Die Streamlit-Ansicht ist nutzbar, aber die Tabellen sind breit. ❔ Nicht auf Geräten getestet.

---

## 6. Risiko und Kapitalschutz ✅

| Mechanismus | Vorhanden? |
|---|---|
| Stop-Loss, 3 Ziele, CRV je Signal | ja |
| Invalidierung und Ziel-Erreichen als Mail | ja |
| Keine Signale bei veralteten Daten | ja |
| Keine Orderausführung (harte Grenze) | ja |
| Positionsgröße / Risikobudget je Trade | **nein** |
| Tages- und Wochenverlustgrenze, Pause nach Verlustserie | **nein** |
| Regime-/Volatilitätsfilter (z. B. VIX-Extrem → nur beobachten) | **nein** |
| Korrelation NDX/DAX (gleichzeitige Signale = ein Risiko) | **nein** |
| Begrenzung der Alarmanzahl | ja (max. 10 je Lauf, Duplikatsperre) |

Kapitalschutz im engeren Sinn ist **N/A**, weil das System kein Kapital bewegt. Das Risiko liegt in der Umsetzung der
Mails durch den Nutzer.

---

## 7. Technik, Sicherheit, Wiederherstellung ✅

| Bereich | Befund |
|---|---|
| Zugangsdaten | Nur GitHub-Secrets, werden nie protokolliert, Mail-Fehlertexte ohne Zugangsdaten (Test vorhanden). |
| Zugriff | Ansicht nur für Admin. |
| Audit-Log | Signal-DB append-only mit SHA-256-Hash-Kette, Mail-Verlauf. |
| Backups / Versionierung | Der gesamte Zustand liegt im privaten State-Repo (Git): jede Änderung ist versioniert und rückholbar. Code über PRs. **Wiederherstellung nie geprobt.** ⏳ |
| Ausfallsicherheit | GitHub Actions; Fehllauf führt zu einer GitHub-Mail. Supervisor-Systemmail höchstens alle 6 h. |
| Abhängigkeiten | Yahoo (inoffiziell), HistData (Formular-Download), CNN, Gmail. Fällt Yahoo aus, entstehen keine Signale (sicher). |
| Tests | 60 TI-Tests, Rauchtest der Oberfläche; CI grün. |
| Doppelte Orders | N/A (keine Orders). Doppelte Mails per Schlüssel gesperrt (Test vorhanden). |
| 2FA / Verschlüsselung | ❔ Liegt bei den GitHub- und Google-Konten des Nutzers, aus dem Code nicht prüfbar. |

---

## 8. Red-Team: Wo das System täuschen kann

| Schwäche | Folge | Gegenmaßnahme |
|---|---|---|
| Hoher Score ohne Kalibrierung | Nutzer hält „89“ für eine hohe Gewinnchance. | P0-2 Evidenzstufe statt Score |
| Wächter „zuverlässig“ auf brutto/n=30 | Mail für eine Kombination mit negativem Erwartungswert | P0-1 Evidenz-Gate |
| Short-Trigger im Aufwärtstrend | Wiederholte Verluste | P0-1 (sperren, solange der Erwartungswert nicht positiv ist) |
| Testzeitraum ab 2019 mehrfach genutzt | Überschätzte Ergebnisse | P1-4 Holdout ab 2025 nur einmalig auswerten, Forward-Papierhandel |
| Viele Setups/Pfeile im Chart | Bestätigungsfehler („überall Signale“) | P1-6 Pfeile filtern, Evidenzmarke |
| Ein-Quellen-Daten | Falscher Kurs → falscher Trigger | P2-2 Plausibilitätsabgleich |
| Kein Kalender | Einstieg direkt vor einer Notenbank-Entscheidung | P2-4 Termin-Warnung |
| Alle Modelle falsch | Verluste bei Nutzer-Trades | Risikobudget, Verlustserien-Pause, Hinweis „kein Signal = kein Trade“ |

---

## 9. Bewertung (vorher)

Gewicht 2 für Sicherheit, Datenqualität, Risiko und Signalzuverlässigkeit, sonst 1.

| Bereich | Score | Gewicht | Begründung (Befund) |
|---|---|---|---|
| Benutzerfreundlichkeit | 55 | 1 | 14 Bereiche, keine Startübersicht, keine Modi |
| Handling | 55 | 1 | Links aus Mails springen direkt zum Chart; viele Klicks bis zur Gesamtlage |
| Übersichtlichkeit | 50 | 1 | Gute Mailkarte, Dashboard ohne Dringlichkeitstrennung |
| Funktionsumfang | 65 | 1 | Breit: Scanner, Trigger, Kombis, Historie, Papierhandel, Mail, PDF |
| Signalqualität | 30 | 2 | 18/20 Trigger-Kombinationen ohne positiven Erwartungswert nach Kosten |
| Signalzuverlässigkeit | 25 | 2 | Score nicht kalibriert, Wächter ohne Signifikanz |
| Informationsqualität | 55 | 2 | Gute Kennzeichnung und Prüfung, aber eine Quelle, kein Kalender |
| Strategien | 40 | 1 | Nur Umkehr-/Swing-Setups auf 2 Indizes, keine Regime-Auswahl, kein Trendfolge-Baustein |
| Methoden | 55 | 1 | Viele Indikatoren mit Familien gegen Doppelzählung; ADX/VWAP fehlen |
| Filter | 35 | 1 | Nur Universum/Index; keine Nutzerfilter, keine Ausschlussanzeige |
| Backtesting | 60 | 1 | Walk-Forward, OOS, KI; Trigger-Bericht ohne Kosten, keine Depotkurve/Monte-Carlo |
| Risikomanagement | 35 | 2 | Stop/Ziele ja, Positionsgröße/Budget/Pausen nein |
| Kapitalschutz | N/A | – | Keine Orderausführung |
| Techn. Sicherheit | 70 | 2 | Secrets, Admin-Zugriff, Hash-Kette, keine Orders |
| Datensicherheit | 70 | 2 | Git-versionierter Zustand; Wiederherstellung ungeprobt |
| Performance | 65 | 1 | 15-min-Takt, Cache; Monatsneuberechnung bis zu 8 Downloads/Lauf |
| KI-Intelligenz | 40 | 1 | Kalibrierung gescheitert; adaptive Gewichte ohne Mehrwert nach Kosten |
| Automatisierung | 75 | 1 | Vollautomatisch inkl. Mail/PDF |
| Transparenz | 75 | 1 | Begründungen, Gegenargumente, „nicht validiert“-Hinweise, Berichte |
| Zukunftsfähigkeit | 60 | 1 | Modular, getestet; abhängig von inoffiziellen Quellen |
| **Gesamt (gewichtet)** | **52** | | Summe(Score × Gewicht) / Summe(Gewichte), ohne N/A |

**Nach Optimierung:** ⏳ offen, wird nach Umsetzung der freigegebenen Maßnahmen neu gemessen.

---

## 10. Maßnahmen

### P0-1 Evidenz-Gate für Einstiegs- und Trigger-Mails

| Feld | Inhalt |
|---|---|
| Problem | Mails können für Ebene/Richtung entstehen, deren Erwartungswert nach Kosten ≤ 0 ist. |
| Zustand | Tages-Trigger-Mail bei Wächter „zuverlässig“ (letzte 30, brutto, ohne Signifikanz). |
| Ursache | Wächter prüft Trefferquote ≥ Basis und Ø > 0 brutto, ohne Unsicherheit. |
| Vorschlag | Mail nur, wenn (a) validiertes Kombi-Signal, oder (b) Ebene/Richtung nach Kosten mit unterer 90-%-KI-Grenze > 0 im Walk-Forward. Alles andere wird als „Info“ nur im Dashboard gezeigt, ohne Mail. Short-Trigger damit faktisch aus, bis sie sich bewähren. |
| Nutzen | Keine Mails ohne Beleg; weniger Alarmmüdigkeit. |
| Aufwand | Klein (Wächter-Funktion + Mailregel + Tests). |
| Risiken | Sehr wenige Mails (heute nur DAX 1d Long knapp und die Kombi). Gewollt. |
| Abhängigkeiten | Keine. |
| Test | Unit-Tests mit konstruierten Trigger-Reihen; Nachrechnen der Tabelle 3.1. |
| Abnahme | Für jede Kombination mit KI-Untergrenze ≤ 0 entsteht keine Mail (Test). |
| Rollback | PR zurücknehmen (Revert); Einstellung „Evidenz-Gate aus“. |

### P0-2 Score nicht mehr als Hauptaussage – Evidenzstufe

| Feld | Inhalt |
|---|---|
| Problem | „Score 89 – Starkes Setup“ suggeriert Qualität ohne Kalibrierung. |
| Vorschlag | Statt des Scores steht im Kopf eine **Evidenzstufe**: **A** = validiert (Kombi oder Ebene mit KI > 0), **B** = Hinweis (positiver Ø, aber unsicher), **C** = unbelegt (nur Setup). Der Score bleibt als Detail im PDF. |
| Aufwand | Klein. |
| Test / Abnahme | Mail-Test: Kopf zeigt Stufe; Score nur in den Details. |
| Rollback | Revert. |

### P1-3 Trigger-Backtest mit Kosten und vollständigen Kennzahlen

Ergänzt Kosten, Profit Factor, Ø Gewinn/Verlust, Verlustserie, Bootstrap-KI und Mehrfachtest-Korrektur
(Benjamini-Hochberg) im Bericht. Abnahme: Tabelle 3.1 wird automatisch erzeugt und reproduziert die Zahlen oben.
Aufwand mittel. Rollback: Revert.

### P1-4 Depotkurve, Monte-Carlo, echtes Holdout

- **Depotkurve:** Simulation mit festem Risiko je Trade, z. B. 1 %. Daraus ergeben sich Sharpe, Sortino, Calmar, Recovery Factor und Max. DD.
- **Monte-Carlo:** Reihenfolge der Trades 5.000-mal mischen, um die Verteilung des Drawdowns zu bestimmen.
- **Holdout:** Ab sofort wird der Zeitraum ab 2025-01-01 für Modellentwicklung gesperrt und nur einmal je Version ausgewertet.
- **Forward-Prüfung:** Papierhandel aller Mails seit dem Start, monatlich ausgewertet.

Aufwand mittel.

### P1-5 „Heute“-Ansicht (Command Center) als Startseite

- **Aufbau in vier Kästen:**
  1. Handelsmöglichkeiten: nur Evidenzstufe A.
  2. Beobachten: Stufe B und frühe Setups.
  3. Warnungen: Daten, Termine, Widersprüche, VIX-Extrem.
  4. Hintergrund: Trigger aller Ebenen als Ampelreihe, Marktphase.
- **Darunter** ein Link zu den bisherigen 14 Bereichen (ausgeblendet im Einsteigermodus).
- **Aufwand:** mittel.
- **Abnahme:** Gesamtlage ohne Scrollen auf dem Handy lesbar (Screenshot-Test bei 390 px Breite).

### P1-6 Signal-Rauschen in Charts und Listen begrenzen

- **Chart:** Pfeile standardmäßig nur für bestätigte Setups mit positiver Historie (R > 0 im Testzeitraum). Ein Umschalter „alle Setups“ zeigt den Rest.
- **Liste im PDF:** Jedes Signal bekommt eine Evidenzspalte.

Aufwand klein.

### P2 (hohe Priorität)

- **P2-1 Risiko-Rechner je Signal:**
  - Positionsgröße aus Kontogröße × Risiko % (Eingabe in den Einstellungen, ohne Depot-Anbindung).
  - Hinweis auf eine Verlustserien-Pause nach 3 Stopps in Folge (aus dem Papierhandel).
  - Gleichzeitige NDX- und DAX-Signale zählen als ein Risiko.
- **P2-2 Plausibilitätsabgleich der Daten:**
  - Tagesschluss Yahoo gegen HistData bzw. Vortages-Intraday. Ab > 1 % Abweichung keine Signale und eine Warnung.
  - Ausreißerprüfung (Sprung > 5 × ATR ohne Volumen).
- **P2-3 Wiederherstellungsprobe:**
  - Zustand aus dem State-Repo in einen Testordner zurückspielen.
  - Hash-Kette prüfen.
  - Ein dokumentierter Disaster-Recovery-Ablauf (eine Seite).
- **P2-4 Termin-Warnungen:**
  - Feste, öffentlich bekannte Termine (Fed/EZB-Sitzungen, US-CPI, NFP) als gepflegte Liste im Repo.
  - Am Termintag und am Vortag bekommt das Signal eine Warnung.
  - Ohne kostenpflichtige API.
- **P2-5 Regime-Kennzeichnung:**
  - Trend/Seitwärts über ADX und Lage zu SMA 200, Volatilität über VIX-Perzentil.
  - Statistiken je Regime.
  - Einstiegssignale nur in Regimen mit belegtem Vorteil, sonst „kein geeignetes Setup“.

### P3 (sinnvoll)

- Filterprofile (UND/ODER, speicherbar, mit Anzeige ausgeschlossener Signale) – erst nach P0, sonst filtert man Rauschen.
- Ablationstest je Indikatorfamilie für die Trigger. Familien ohne Beitrag nach Kosten werden entfernt.
- VWAP/Anchored VWAP für die Intraday-Ebenen prüfen. Belegbarer Mehrwert unklar, nur mit Ablationstest.
- Einsteiger-/Expertenmodus, Tooltips je Kennzahl.

### P4 (optional, mit Kosten oder Schlüsseln)

Nachrichten- und Sentimentdaten, Optionsdaten (Put/Call, Open Interest), Marktbreite, COT-Positionierung,
Orderbuch/Orderflow. Dafür bräuchte es meist kostenpflichtige Datenquellen oder API-Schlüssel. Für Indizes ist
Orderflow ohne Börsendaten nicht sinnvoll umsetzbar.

**Bewusst nicht empfohlen:**
- Scalping und Tick-Strategien: Mit den verfügbaren Daten (1-min-CFD, 15-min-Takt) sind sie nicht umsetzbar, und nach Kosten zeigt schon die 5-min-Ebene einen negativen Erwartungswert.
- Machine-Learning-Ensembles: Solange einfache Modelle keinen kostenbereinigten Vorteil zeigen, erhöhen komplexere Modelle vor allem das Überanpassungsrisiko.

---

## 11. Nicht durchgeführte Tests ❔

- Tick-by-Tick-Replay, Orderbuch- und Orderflow-Tests: keine Daten.
- Realistische Slippage und Latenz: Ich habe nur eine pauschale Kostenannahme verwendet, keine Ausführungsdaten.
- Funding- und Leihkosten für Short: keine Daten. Short-Ergebnisse sind daher eher zu günstig gerechnet.
- Depotkurve, Sharpe, Sortino, Calmar, Recovery Factor und Monte-Carlo: noch nicht gebaut (P1-4).
- Szenarien als Ereignisstudie (Flash Crash 2010, Covid 2020, Zinsschock 2022): nicht getrennt ausgewertet (⏳ Teil von P1-4).
- Forward-Test und Papierhandel: Der Zeitraum seit Start (Ende November 2026) ist zu kurz.
- Wiederherstellung aus Backup: noch nicht geprobt (P2-3).
- Nutzertest der Oberfläche auf Smartphone und Tablet: nicht durchgeführt.
- 2FA und Kontosicherheit bei GitHub und Google: nicht aus dem Code prüfbar.

## 12. Durchgeführte Änderungen

In dieser Stufe keine. Neu ist nur dieser Bericht.

Keine Anlageberatung. Es werden keine Orders ausgeführt.
