# 1 · Anforderungsspezifikation

IDs: **FA** = fachliche Anforderung, **NF** = nicht-funktionale Anforderung. Die Spalte „Abschn.“ verweist auf
den Auftragstext (Abschnitte 1–50). „Etappe“ verweist auf den [Implementierungsplan](10_implementierungsplan.md).

## 1.1 Zweck und Entscheidungsfragen

Das System ist die Entscheidungsgrundlage, um Handwerksbetriebe aufzunehmen, zu beteiligen, zu übernehmen,
finanziell zu unterstützen oder als Kooperationspartner einzubinden. Es muss die 17 Leitfragen aus Abschnitt 50
beantworten. Jede Leitfrage hat in der Unternehmensakte einen festen Ort:

| Leitfrage | Wo beantwortet | Hauptgrößen |
|---|---|---|
| Was kaufen wir tatsächlich? | Management-Zusammenfassung, Substanz, Personal, Kunden | Vermögensliste, Schlüsselpersonen, gesicherter Umsatz |
| Welche Risiken übernehmen wir? | Risikoregister, Red Flags, Gewährleistungskataster | Erwartungswert und maximal plausibler Schaden je Risiko |
| Was funktioniert ohne den bisherigen Inhaber? | Inhaberabhängigkeit, Führungsebene | Index 0–100, Ausfallsimulation, Ersatzführungskosten |
| Welche Mitarbeiter und Kunden bleiben voraussichtlich? | Personal, Kunden | Erwartete Haltequote, Umsatz und DB nach Abwanderung |
| Was müssen wir zusätzlich investieren? | Anlagen, Investitionsstau, IT | Ersatzbedarf 12/24/36 Monate und 5 Jahre |
| Wie viel Kapital benötigen wir insgesamt? | Kapitalbedarf | Bedarf bei Aufnahme, Verlauf über 36 Monate, Spitzenbedarf im Krisenszenario |
| Wie hoch ist der nachhaltige Gewinn? | Normalisierung | Überleitung E1–E6 |
| Was ist das Unternehmen heute wert? | Bewertung | Spanne niedrig/mittel/hoch je Verfahren, Eigenkapitalwert |
| Was ist es nach unserer Integration möglicherweise wert? | Bewertung, Wertsteigerung | Wert nach Integration, getrennt vom heutigen Wert |
| Welche Synergien sind tatsächlich realisierbar? | Synergien | Netto, gewichtet mit Wahrscheinlichkeit, inklusive negativer Synergien |
| Wie viel Managementaufwand entsteht? | Integration, Verbund-Dashboard | Personentage je Phase gegen freie Integrationskapazität |
| Passt der Betrieb zu unserer Gruppe? | Strategic Fit | Strategic Fit Score, Zielprofil-Abgleich |
| Welche Alternativen zur vollständigen Übernahme gibt es? | Beteiligungsmodelle | Modellvergleich mit Kapitalbedarf, Kontrolle, Risiko |
| Welche Bedingungen müssen vor Aufnahme erfüllt sein? | Maßnahmenplan | Zwingende Bedingungen mit Nachweis und Freigabe |
| Was kann schlimmstenfalls passieren? | Szenarien | Worst Case, Krisenszenario, Belastungsgrenze |
| Können wir den Betrieb weiterentwickeln? | Zukunftsfähigkeit, Wertsteigerung | Perspektive 1/3/5/10 Jahre, Hebel mit Wahrscheinlichkeit |
| Soll der Betrieb aufgenommen werden? | Entscheidungsvorlage | Status, Begründung, Auflagen, Freigaben |

## 1.2 Fachliche Anforderungen

| ID | Abschn. | Anforderung | Etappe |
|---|---|---|---|
| FA-01 | 1 | Aufnahmeformen: vollständige Übernahme, Mehrheits- und Minderheitsbeteiligung, Kapitalzuführung, Nachfolge, Kooperation ohne Kapital. Die Form steuert Gewichte, Pflichtunterlagen und Bewertungsgrößen. | 1 |
| FA-02 | 1 | Betrachtung als Gesamtsystem: wirtschaftlich, personell, technisch, organisatorisch, rechtlich, strategisch. Für jeden Bereich gibt es eine Akte und Kriterien. | 1–5 |
| FA-03 | 1, 36 | Risiken außerhalb des Jahresabschlusses erkennen: Gewährleistung, Projekte, Inhaber, Schlüsselpersonen, Steuern, Sozialversicherung, Verträge. | 3–4 |
| FA-04 | 2 | Gewerke-Katalog mit 37 Gewerken in 8 Geschäftsmodell-Clustern. Je Gewerk: Kennzahlen, Risiken, Prüfanforderungen, Gewichtungsanpassung (siehe Dokument 4). Mischbetriebe über Umsatzanteile je Geschäftsmodell. | 1 |
| FA-05 | 3 | Zehn Aufnahmestufen mit Status, Verantwortlichen, Pflichtfeldern, Freigabekriterien (Dokument 7). | 1 |
| FA-06 | 3 | Stufe 1: Erfassung aller Stammdaten aus Abschnitt 3 (Fragen STA-*). | 1 |
| FA-07 | 3, 4 | Stufe 2: automatische Vorqualifizierung gegen das Zielprofil mit vorläufigem Aufnahme-Score und Ausschlussprüfung. | 1 |
| FA-08 | 3, 5 | Stufe 3: NDA-Status, Dokumentenanforderung mit Fristen, Rückfragen, Dokumentenprüfung. Datenraum = verschlüsselte Akte; Export der Anforderungsliste für den Inhaber. | 2 |
| FA-09 | 3 | Stufen 4–10: Prüfmodule, Besichtigung, Bewertung, Entscheidung, Vertrag, Integration, laufende Bewertung. | 2–6 |
| FA-10 | 4 | Zielprofil des Verbunds mit allen Grenzwerten aus Abschnitt 4. Alle Werte einstellbar, versioniert im Verbundprofil. | 1 |
| FA-11 | 4 | Getrennte Einstufung je Betrieb: wirtschaftlich attraktiv, strategisch passend, integrationsfähig, sanierungsbedürftig, besonderes Entwicklungspotenzial, ungeeignet. Mehrfachzuordnung ist möglich und wird aus Teilscores abgeleitet. | 3 |
| FA-12 | 5 | Dokumentenkatalog (`dokumente.csv`) mit 10 Statuswerten. Pflicht abhängig von Größe, Gewerk, Rechtsform, Stufe. Fehlende Pflichtunterlagen senken automatisch die Bewertungssicherheit. | 2 |
| FA-13 | 5, 11 | Personenbezogene Daten nur anonymisiert oder aggregiert. Keine Namen von Mitarbeitern, keine Gesundheitsdaten einzelner Personen, Alter nur in Bändern. | 1 |
| FA-14 | 6 | Inhaberabhängigkeit: Aufgabenmatrix (17 Aufgaben + 11 Zusatzpunkte), Index 0–100, Ausfallsimulation 1 Woche bis dauerhaft. Bewertung nur auf Basis dokumentierter Aufgaben, Aussagen und beobachtbarer Sachverhalte. | 3 |
| FA-15 | 7 | Zweite Führungsebene: Rollenliste, Prüfmerkmale, Lückenanalyse, zusätzlich benötigte Führungskräfte mit Vollkosten, Übernahme in die Normalisierung (Stufe E4). | 3 |
| FA-16 | 8 | Finanzanalyse über 3–5 Jahre und laufendes Jahr. Alle Kennzahlen aus Abschnitt 8, Vergleiche mit Vorjahr, Mehrjahresdurchschnitt, Plan, Vergleichsbetrieben (nur mit Quellenangabe), Verbundunternehmen. Erkennung „profitabel, aber illiquide“. | 2 |
| FA-17 | 9 | Normalisierung mit allen Bereinigungsarten aus Abschnitt 9 und Überleitung E1–E6. Jede Bereinigung mit Beleg, Begründung und genau einer Wirkungsstufe. | 2 |
| FA-18 | 10 | Handwerkskennzahlen (Produktivität, Stundenkalkulation, Projekte, Vertrieb, Service) mit eindeutiger Definition. Vergleich nur mit vergleichbaren Betrieben (Cluster, Größenklasse, Region). | 2 |
| FA-19 | 11 | Personalbewertung mit Struktur, Schlüsselpersonen, Abwanderungsrisiko, Ruhestandsabgängen, Verlustsimulation, Haltewahrscheinlichkeit. Keine Bewertung nach geschützten Merkmalen. | 3 |
| FA-20 | 12 | Kulturbewertung mit 19 Merkmalen. Jede Aussage getrennt nach Fakt, Inhaberaussage, Mitarbeiteraussage, Prüfereinschätzung. Prüfereinschätzungen gehen mit geringerer Sicherheit ein. | 3 |
| FA-21 | 13 | Kundenanalyse: Struktur, Konzentration (größter, Top 5, Top 10), Qualität, Inhabergebundenheit, Halteprognose, Simulation Verlust des größten Kunden und mehrerer Großkunden. | 3 |
| FA-22 | 14 | Auftragsbestand nach sechs Verbindlichkeitsklassen. Machbarkeit gegen Kapazität, Reichweite, verlustbringende Aufträge. Ein hoher Bestand wird nicht automatisch positiv bewertet. | 3 |
| FA-23 | 15 | Projekt-Due-Diligence je wesentlichem Projekt: Endumsatz, Gesamtkosten, Endmarge, Finanzierungsbedarf, Verlustrisiko. Hinweis auf nicht bilanzierte Drohverluste. | 3 |
| FA-24 | 16 | Gewährleistungs- und Haftungskataster mit Schadensvolumen, Eintrittszeitraum, Absicherung. | 3 |
| FA-25 | 17 | Lieferantenanalyse und realistische Netto-Einkaufssynergien (nach Bindungen, Logistik, Mindestmengen, Umstellungskosten). | 4 |
| FA-26 | 18 | Anlagenverzeichnis mit Zustand und Restnutzung. Investitionsstau und Ersatzbedarf für 12, 24, 36 Monate und 5 Jahre, getrennt von Wachstumsinvestitionen. | 2 |
| FA-27 | 19 | Immobilien und Standorte inklusive Inhaber-Immobilien, Mietsicherung nach Eigentümerwechsel, getrennte Bewertung. | 3 |
| FA-28 | 20 | Lager und Working Capital: betriebsnotwendiges WC, saisonale und projektbezogene Spitzen, zusätzliches Betriebskapital. | 2 |
| FA-29 | 21 | Prozesslandkarte mit 25 Prozessen × 8 Reifedimensionen. Kopfmonopole erkennen („nur Person X weiß …“). | 3 |
| FA-30 | 22 | Digitalisierungsreifegrad 0–100 und Integrationsaufwand (Migration, Schulung, Lizenzen). | 3 |
| FA-31 | 23 | Recht und Handwerksrecht als Checkliste mit gewerkeabhängigen Pflichtpunkten, Wirkung eines Gesellschafterwechsels, fachliche Freigabe. | 4 |
| FA-32 | 24 | Steuerliche Risiken und Vergleich der Erwerbsformen (Share Deal, Asset Deal, Kapitalerhöhung) als Prüfpunkte mit Steuerberater-Freigabe. Es wird keine Steuer berechnet. | 4 |
| FA-33 | 25 | Versicherungsprüfung mit Deckungen, Ausschlüssen, Nachhaftung, Wirkung eines Eigentümerwechsels. | 4 |
| FA-34 | 26 | Markt und Standort mit Einordnung des Geschäftsmodells und Krisenresistenz. Marktdaten nur mit Quellenangabe (manuell erfasst). | 4 |
| FA-35 | 27 | Zukunftsfähigkeit für 1, 3, 5 und 10 Jahre mit Treibern und nötigen Investitionen. | 4 |
| FA-36 | 28 | Bewertungsverfahren: AWH-orientiert, Ertragswert, DCF, EBITDA- und EBIT-Multiplikator (nur mit erfassten Vergleichsdaten), Substanzwert, Liquidationswert, Vergleichstransaktionen, Beteiligungswert. Werte: operativ, Eigenkapital, Beteiligung, Substanz, nicht betriebsnotwendig, nach Inhaberausscheiden, nach Investitionen, strategisch, nach Integration, maximal vertretbarer Kaufpreis. Jeweils niedrig/mittel/hoch. | 3 |
| FA-37 | 29 | Kapitalbedarf bei Aufnahme und monatlich über 36 Monate, einmalig gegen laufend, Spitzenbedarf in Krisenszenarien. | 3 |
| FA-38 | 30 | 14 Beteiligungs- und Kooperationsmodelle mit 14 Prüfmerkmalen und Eignungsempfehlung. | 5 |
| FA-39 | 31 | Synergieregister mit positiven und negativen Synergien, Wahrscheinlichkeit und Umsetzungskosten. Hypothetische Synergien sind nie im heutigen Wert enthalten. | 4 |
| FA-40 | 32 | Strategic Fit Score inklusive Überschneidung mit Beteiligungen und Ressourcenprüfung des Verbunds. | 4 |
| FA-41 | 33 | Besichtigungs-Checkliste (Betrieb) und separater Baustellenbogen mit Fotos, Notizen, Mängeln, Kosten, Priorität. Getrennt: dokumentierter Mangel gegen subjektiven Eindruck. | 2 |
| FA-42 | 34 | Inhaberinterview mit dynamischen Rückfragen und Widerspruchsprüfung gegen Unterlagen (Regeln W-*). | 3 |
| FA-43 | 35 | Risikoregister mit 18 Kategorien und allen Feldern aus Abschnitt 35. Maximal plausibler Schaden; existenzbedrohende Einzelrisiken werden nie vom Gesamtscore verdeckt. | 3 |
| FA-44 | 36 | Red-Flag-Engine mit Klassen 1–5 und Status Verdacht/bestätigt/ausgeräumt. Ein Verdacht wird nie als Tatsache dargestellt. | 3 |
| FA-45 | 37 | Szenarien (8 Standardszenarien plus 17 Einzelschocks) mit Umsatz, Ergebnis, Cashflow, Liquidität, Kapitalbedarf, Verschuldung, Wert, Rendite und Finanzierungsbedarf. Ermittlung der Belastungsgrenze. | 4 |
| FA-46 | 38 | Scoring 0–100 mit 14 Bereichen und Einzelkriterien 0–5, Nachweis, Begründung, Sicherheit, getrennt unbekannt/n.a., dazu 10 Teilscores. Bei Kooperationen ersetzte Gewichte. | 3 |
| FA-47 | 39 | Klassifizierung (konfigurierbar), Entscheidungsstatus (9 Werte), „NICHT ABSCHLIESSEND BEWERTBAR“ bei unzureichender Datenlage, Entscheidung nur durch berechtigte Personen. | 3 |
| FA-48 | 40 | Maßnahmenplan mit Priorität, Verantwortlichem, Frist, Kosten, Abhängigkeiten, Wirkung, Freigabe, Nachweis. Sperre der Aufnahme bei offenen zwingenden Bedingungen. | 3 |
| FA-49 | 41 | Integrationsplan Tag 1, 30 Tage, 100 Tage, 12 Monate mit Festlegung zentral/eigenständig je Prozess. | 5 |
| FA-50 | 42 | Wertsteigerungshebel mit Wirkung, Kosten, Dauer, Wahrscheinlichkeit, Wertänderung; getrennt vom heutigen Wert. | 5 |
| FA-51 | 43 | Vergleich und Rangliste mehrerer Akten mit Anzeige von Datenqualität und Stichtag. | 5 |
| FA-52 | 44 | Unternehmensakte (Dashboard) mit allen Feldern aus Abschnitt 44 und Navigation über 17 Bereiche. | 1–5 |
| FA-53 | 45 | Verbund-Dashboard aus mehreren Akten: Pipeline, Gruppenkennzahlen ohne Innenumsätze, Kapital, Synergien geplant/realisiert, Integrationskapazität, Aufnahmespielraum. | 5 |
| FA-54 | 46 | Monitoring nach Aufnahme: Monatsdaten, Plan-Ist-Vergleich, Warnmeldungen bei Abweichungen, Nachprüfung der Aufnahmeentscheidung. | 6 |
| FA-55 | 47 | Regelbasierte Prüfassistenz ohne KI (siehe 1.4). | 2–4 |
| FA-56 | 48 | Importe: Excel, CSV, Text-PDF (Jahresabschluss), DATEV-SuSa (vorhanden in `bilanz_import.py`), BWA (Etappe 2). Exporte: PDF, Excel, Präsentation (PDF im Folienformat). | 2–5 |
| FA-57 | 49 | Abschlussbericht mit 40 Kapiteln als PDF, Excel und Managementpräsentation. | 5 |
| FA-58 | 50 | Fehlende Schnittstellen, Demodaten und nicht umgesetzte Funktionen sind in der Oberfläche sichtbar gekennzeichnet (Kennzeichen „Demo“ bzw. „noch nicht umgesetzt“). | alle |

## 1.3 Ergänzte Aspekte (über den Auftragstext hinaus)

| ID | Aspekt | Warum relevant |
|---|---|---|
| FA-E1 | **Kaufpreismechanik**: Cash-free/Debt-free, Normal-Working-Capital, Locked Box gegen Closing Accounts, Kaufpreiseinbehalt, Treuhandkonto (Escrow) | Bestimmt, welche Schulden und welches WC vom Wert abgehen. Ohne diese Festlegung droht Doppelzählung. |
| FA-E2 | **Garantien und Freistellungen** des Verkäufers (Steuern, Gewährleistung, Altlasten), W&I-Versicherung | Übersetzt Risiken aus dem Register in Vertragsbedingungen (Klasse 3 „vertraglich beherrschbar“). |
| FA-E3 | **Change-of-Control-Klauseln** in Miet-, Leasing-, Rahmen-, Lieferanten-, Franchise- und Herstellerverträgen | Ein Gesellschafterwechsel kann Kündigungsrechte auslösen. |
| FA-E4 | **Wettbewerbsverbot und Abwerbeverbot** des Verkäufers; Beratervertrag in der Übergangsphase | Sichert Kunden und Mitarbeiter. |
| FA-E5 | **Betriebsrat und Mitbestimmung**, Informationspflichten nach § 613a Abs. 5 BGB | Ablauf und Fristen der Kommunikation. |
| FA-E6 | **Fördermittel und Nachfolgefinanzierung** (z. B. Programme der Förderbanken), Bankfinanzierung mit Auflagen (Covenants) | Kapitalstruktur und Schuldendienstfähigkeit im Szenario. Konditionen werden nur mit Quellenangabe manuell erfasst. |
| FA-E7 | **Klumpenrisiko im Verbund**: Gewerk, Region, Großkunde, Lieferant über mehrere Beteiligungen | Ein Verbund kann durch mehrere ähnliche Zukäufe riskanter werden. |
| FA-E8 | **Nachhaltigkeit und Energie**: Fuhrpark (Elektrifizierung), Gebäudeenergie, Entsorgung, Gefahrstoffe | Kosten der Transformation und Anforderungen großer Auftraggeber. |
| FA-E9 | **Reputation**: Bewertungsportale, Beschwerden, Presse (manuell erfasst) | Kundenbindung nach Übernahme. |
| FA-E10 | **Notfallhandbuch und Vollmachten**: Bankvollmachten, Zugänge, Passwörter, Schlüsselverwaltung | Ausfallsimulation des Inhabers, Tag-1-Fähigkeit. |
| FA-E11 | **Interessenkonflikte der Prüfer** (Erklärung je Akte) | Belastbarkeit der Prüfereinschätzungen. |
| FA-E12 | **Bewertungsstichtag und Gültigkeit**: jede Akte hat einen Stichtag. Werte älter als ein konfigurierbarer Zeitraum werden als veraltet markiert. | Vergleichbarkeit über Akten hinweg (Abschnitt 43). |

## 1.4 Prüfassistenz ohne KI (Abschnitt 47, regelbasiert)

| Funktion aus Abschnitt 47 | Umsetzung ohne KI |
|---|---|
| Dokumente analysieren, Bilanzen und BWA auswerten | Vorhandene Erkennung für Excel, CSV, Text-PDF und DATEV-SuSa (`bilanz_import`), BWA-Import nach Spaltenmuster; Bestätigung durch den Prüfer vor jeder Rechnung. |
| Auffälligkeiten und Widersprüche erkennen | Regelkatalog W-01 … (Dokument 6, Abschnitt 6.6), zum Beispiel Summe der Mitarbeiterkosten gegen GuV-Personalaufwand, Umsatz laut BWA gegen Jahresabschluss, Inhaberaussage gegen Aufgabenmatrix. |
| Fehlende Dokumente erkennen | Dokumentenkatalog mit Pflichtlogik je Stufe, Größe, Gewerk und Rechtsform. |
| Individuelle Rückfragen erstellen | Jede ausgelöste Regel erzeugt eine Rückfrage aus einem Textbaustein mit den konkreten Zahlen. |
| Risiken erkennen, Frühwarnungen | Red-Flag-Regeln R-01 … und Monitoring-Schwellen. |
| Verträge zusammenfassen | **Nicht automatisch.** Strukturierte Vertragsmaske (Laufzeit, Kündigung, Change of Control, Haftung, Preisgleitung), vom Prüfer ausgefüllt. |
| Bewertung erläutern, Berichte und Maßnahmenpläne erstellen | Erläuterungstexte aus Bausteinen mit Formel, Eingangswerten und Herkunft; Maßnahmen aus Regeln vorgeschlagen und vom Prüfer übernommen. |
| Unternehmen vergleichen | Vergleichsansicht mit Datenqualität und Stichtag. |
| Fragen beantworten | Frage-Bot nach dem Muster von `bilanz_bot.py`, erweitert um Akteninhalte. |

**Nicht umgesetzt (ehrliche Abgrenzung):** freie Textanalyse von Verträgen, Gutachten oder gescannten
Dokumenten, sinngemäße Zusammenfassung beliebiger Texte und Erkennung von Bildinhalten. Diese Funktionen stehen in
der Oberfläche als „nicht umgesetzt – manuelle Erfassung“.

## 1.5 Nicht-funktionale Anforderungen

| ID | Anforderung |
|---|---|
| NF-01 | Kein Netzwerkaufruf und keine KI-Bibliothek in den Modulen `handwerk/*` (automatischer Test wie in `test_firmenwert.Datenschutz`). |
| NF-02 | Aktendatei: AES-256-GCM, Schlüssel aus Passwort per scrypt, Integritätsschutz, Versionskennung des Schemas, Migration älterer Versionen. |
| NF-03 | Kein Speichern von Firmendaten auf dem Server, keine Fehlermeldung mit Firmendaten nach außen (kein Discord-Fehlerbericht für diese Ansicht). |
| NF-04 | Rechenfunktionen ohne Streamlit, ohne Zufall, mit Tests. Rundung erst in der Anzeige. |
| NF-05 | Bedienbar am Desktop und am Smartphone (Erfassung bei der Besichtigung). |
| NF-06 | Antwortzeit unter 2 Sekunden für Neuberechnung einer Akte mit 5 Jahren, 50 Projekten, 200 Anlagegütern. |
| NF-07 | Alle Grenzwerte, Gewichte und Schwellen konfigurierbar im Verbundprofil. Jede Änderung wird im Audit Trail protokolliert. |
| NF-08 | Deutsche Zahlen- und Datumsformate, Beträge in Euro. |
| NF-09 | Erweiterbar: neue Gewerke, Fragen, Kriterien und Regeln über Katalogdateien (CSV), nicht über Codeänderung. |
| NF-10 | Größe einer Akte inklusive angehängter Dateien bis 50 MB. Größere Dateien werden nur mit Prüfsumme referenziert. |
