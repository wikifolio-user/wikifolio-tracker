# Handwerk Business Assessment System – Spezifikation

Aufnahme-, Prüf-, Bewertungs- und Beteiligungssystem für Handwerksbetriebe. Es wird als Ansicht
**„🔨 Handwerksbewertung“** in die bestehende Finanz-App (Streamlit) eingebaut.

**Status:** Etappe 1 (Grundgerüst) umgesetzt: Ansicht „🔧 Handwerksbewertung“, verschlüsselte Akte mit getrenntem
Bewertungsteil, Audit-Hashkette, Verbundprofil, Stufen 1–3 mit Freigaben, Vorqualifizierung mit vorläufigem Score,
Unterlagen, Rückfragen, Inhaber-Fragebogen (Excel/PDF, Re-Import) und eine als DEMO gekennzeichnete Muster-Akte.
Etappe 2a (Finanzen) umgesetzt: Jahresabschluss-Import über `bilanz_import`, BWA-Monatswerte, Finanzierung,
Kennzahlen 5.2, Working Capital, „profitabel, aber illiquide“, Prüfregeln W-10…W-13, Stufe 4 bearbeitbar.
Etappe 2b umgesetzt: Bereinigung E1–E6 mit Wasserfall und Doppelzählungsprüfung, Anlagenverzeichnis mit
Investitionsstau 12/24/36/60 Monate, Besichtigungs- und Baustellenbogen mit Fotos (ohne EXIF, verschlüsselt in der
Akte), Stufe 5 bearbeitbar. Etappe 3a umgesetzt: Aufgabenmatrix, Inhaberabhängigkeitsindex, Ausfallsimulation,
zweite Führungsebene mit Führungsbedarf, Kunden, Auftragsbestand, Projekte, Gewährleistungskataster,
Rückfrage-Regeln W-01 … W-08. Etappe 3b umgesetzt: Bewertungsteil mit Ertragswert, AWH-Struktur (nicht
verifiziert), DCF, Multiplikator (nur mit Vergleichsdaten), Substanz- und Liquidationswert je niedrig/mittel/hoch,
Brücke zum Eigenkapitalwert, Kapitalbedarf 36 Monate, Grenzpreis mit DSCR-Prüfung, Stufe 6 bearbeitbar; Parameter
ohne Vorgaben (nur mit Quelle). Etappe 3c umgesetzt: Kriteriennoten (automatische Vorschläge, Übersteuerung mit
Begründung, n. a. im Vier-Augen-Prinzip), Score mit Bandbreite und Abdeckung, Datenqualität, NICHT ABSCHLIESSEND
BEWERTBAR, Klassifizierung mit Deckel, Red-Flag-Register R-01 … R-23 mit Klassen 1–5, Regeln W-14 … W-16. Etappe 4a umgesetzt: Prüfpunkte Recht/Steuern mit Status und
fachlicher Freigabe, Personal (Struktur, Ruhestand als Spanne, Schlüsselpersonen, Haltequote) und Kultur (19 Merkmale
je Quelle). Etappe 4b umgesetzt: Lieferanten mit internem Einkaufsvergleich, Markt und Zukunftsmatrix
(Quellenpflicht MAR-01/05), Synergieregister mit Übernahme nach E5/E6, Strategic Fit. Prozessreife und IT umgesetzt: Prozessraster 25 × 8,
Kopfmonopole, IT-Reifegrad aus Checkliste. Etappe 4c-1 umgesetzt: Risikoregister mit Risikoscore und
existenzbedrohenden Einzelrisiken, Maßnahmenplan mit Vier-Augen-Freigabe und Sperre. Etappe 4c-2 umgesetzt: 8 Szenarien
ohne Vorgabewerte (Begründungspflicht), 17 Einzelschocks und Belastungsgrenzen im Bewertungsteil. Etappe 5a umgesetzt: 14 Beteiligungsmodelle mit
Prüfer-Noten und Eignungsempfehlung, Rendite (IRR, Amortisation) je Szenario. Etappe 5b umgesetzt: Entscheidungsvorlage,
Statusvorschlag 6.8, Entscheidung mit Vier-Augen-Bestätigung und Sperre, Stufen 7 und 8. Etappe 5c umgesetzt:
Integrationsplan (Stufe 9) und Wertsteigerungsplan. Etappe 5d umgesetzt: Abschlussbericht (40 Kapitel als PDF,
Excel und Präsentations-PDF 16:9), Vergleich/Rangliste und Holding-Dashboard. Etappe 6 umgesetzt: Monitoring (Stufe 10)
mit Monatswerten, Frühwarnregeln und Nachprüfung der Aufnahmeentscheidung. Code: [`handwerk/`](../../handwerk), [`handwerk_ui.py`](../../handwerk_ui.py),
[`handwerk_finanzen_ui.py`](../../handwerk_finanzen_ui.py), [`handwerk_pruefung_ui.py`](../../handwerk_pruefung_ui.py) und
[`handwerk_organisation_ui.py`](../../handwerk_organisation_ui.py), [`handwerk_bewertung_ui.py`](../../handwerk_bewertung_ui.py), [`handwerk_scoring_ui.py`](../../handwerk_scoring_ui.py), [`handwerk_personal_ui.py`](../../handwerk_personal_ui.py), [`handwerk_recht_ui.py`](../../handwerk_recht_ui.py), [`handwerk_strategie_ui.py`](../../handwerk_strategie_ui.py), [`handwerk_prozesse_ui.py`](../../handwerk_prozesse_ui.py), [`handwerk_risiko_ui.py`](../../handwerk_risiko_ui.py), [`handwerk_beteiligung_ui.py`](../../handwerk_beteiligung_ui.py), [`handwerk_entscheidung_ui.py`](../../handwerk_entscheidung_ui.py), [`handwerk_integration_ui.py`](../../handwerk_integration_ui.py), [`handwerk_verbund_ui.py`](../../handwerk_verbund_ui.py), [`handwerk_monitoring_ui.py`](../../handwerk_monitoring_ui.py). Was in welcher Etappe folgt, steht
in [10 Implementierungsplan](10_implementierungsplan.md).

## Festgelegte Rahmenbedingungen (Entscheidung des Auftraggebers, 10.12.2026)

| Thema | Entscheidung | Folge |
|---|---|---|
| Plattform | Eigene Ansicht in der bestehenden App | Login, Benutzerverwaltung, Freigaben, PDF-Bausteine und die Bilanzauswertung werden weiterverwendet. Sichtbar für Admin oder per Freigabe. |
| Speicherung | **Verschlüsselte Aktendatei** je Unternehmen | Auf keinem Server liegen Firmendaten. Die Akte wird mit Passwort verschlüsselt heruntergeladen und zum Weiterarbeiten wieder hochgeladen. Das Verbundprofil ist eine eigene verschlüsselte Datei. |
| KI | **Keine KI.** Nur Regeln, deterministisch und lokal | Abschnitt 47 wird regelbasiert umgesetzt: Widersprüche, Lücken, Red Flags, Rückfragen, Berichte aus Textbausteinen. Kein Netzwerkaufruf in den Modulen (wird per Test erzwungen). |
| Inhaber | **Nur intern** | Kein Inhaber-Login. Fragebögen und Unterlagenlisten werden als Excel oder PDF exportiert und ausgefüllt wieder importiert. Der Export enthält nie interne Bewertungen. |

## Dokumente

| Nr. | Dokument | Inhalt |
|---|---|---|
| 1 | [Anforderungsspezifikation](01_anforderungen.md) | Ziele, Funktionsumfang je Abschnitt 1–50, Grundsätze, Abgrenzung, ergänzte Aspekte |
| 2 | [Datenmodell](02_datenmodell.md) | Aktendatei, Verbundprofil, Entitäten, Felder, Herkunftskennzeichnung, Audit Trail |
| 3 | [Fragenkatalog](03_fragenkatalog.md) + [`katalog/fragen.csv`](../../handwerk/katalog/fragen.csv) | Alle Fragen mit Typ, Stufe, Pflicht, Gewerkefilter und Kriterium |
| 4 | [Gewerke-Bewertungsmatrix](04_gewerkematrix.md) + [`katalog/gewerke.csv`](../../handwerk/katalog/gewerke.csv) | Geschäftsmodell-Cluster, Gewerke, Kennzahlen, Risiken, Prüfanforderungen, Gewichte |
| 5 | [Berechnungsmodell](05_berechnungsmodell.md) | Formeln: Kennzahlen, Normalisierung (6 Stufen), Bewertung, Kapitalbedarf, Szenarien, Indizes |
| 6 | [Scoringmodell](06_scoring.md) + [`katalog/kriterien.csv`](../../handwerk/katalog/kriterien.csv) | 14 Bereiche, Einzelkriterien 0–5, Unbekannt/n.a., Ausschlusskriterien, Klassifizierung |
| 7 | [Aufnahmeprozess](07_aufnahmeprozess.md) + [`katalog/dokumente.csv`](../../handwerk/katalog/dokumente.csv) | 10 Stufen mit Status, Verantwortlichen, Pflichtfeldern, Freigabekriterien; Dokumentenanforderung |
| 8 | [Benutzeroberfläche](08_oberflaeche.md) | Navigation, Unternehmensakte, Holding-Dashboard, Vergleich, Berichte |
| 9 | [Berechtigungen und Sicherheit](09_sicherheit.md) | Rollen, Verschlüsselung, Datenschutz, Audit Trail, Grenzen der Lösung |
| 10 | [Implementierungsplan](10_implementierungsplan.md) | Etappen mit Umfang, Abhängigkeiten, Kennzeichnung offener Funktionen |
| 11 | [Test- und Validierungsplan](11_testplan.md) | Rechentests, Golden Cases, Plausibilität, Sicherheit, Oberfläche, fachliche Validierung |

## Grundsätze (gelten für alle Teile)

1. **Herkunft vor Ergebnis.** Jeder Wert trägt eine Herkunft: Dokument, Aussage des Inhabers, Aussage von
   Mitarbeitern oder Dritten, Beobachtung des Prüfers, Berechnung, Annahme, Prognose oder Verdacht.
2. **Nichts erfinden.** Fehlende Zahlen, Benchmarks, Multiplikatoren und Quellen werden nicht ergänzt.
   „Unbekannt“ bleibt unbekannt und senkt die Datenqualität, nie die Strenge.
3. **Deterministisch rechnen.** Alle finanziellen Berechnungen sind getestete, reine Python-Funktionen ohne
   Zufall und ohne Netzwerk.
4. **Ausschlusskriterien schlagen den Score.** Zwingende Aufnahmehindernisse und existenzbedrohende Einzelrisiken
   werden über dem Score angezeigt und begrenzen das Ergebnis.
5. **Keine Doppelzählung.** Jede Bereinigung, Verbindlichkeit und Investition wird genau einmal berücksichtigt:
   entweder im Ergebnis, in der Wertbrücke oder im Kapitalbedarf. Das wird je Posten gekennzeichnet und geprüft.
6. **Der Mensch entscheidet.** Das System bereitet die Entscheidung vor. Freigaben und Aufnahmeentscheidungen
   treffen berechtigte Personen, und das wird protokolliert.
7. **Rechtliche Aussagen sind Prüfhinweise.** Handwerks-, Arbeits-, Steuer- und Gesellschaftsrecht werden als
   Checklisten geführt. Kritische Punkte verlangen eine Freigabe durch Fachleute (Feld „fachlich bestätigt von“).
