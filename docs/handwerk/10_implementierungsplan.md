# 10 – Priorisierter Implementierungsplan

Jede Etappe ist ein eigener Branch und Pull Request, für sich lauffähig und
getestet. Was noch nicht umgesetzt ist, erscheint in der Oberfläche als graue
Karte „In Etappe n geplant“ ohne Bedienelemente. Platzhalter ohne Funktion gibt
es nicht. Reihenfolge nach fachlicher Priorität: zuerst die Grundlagen, die alles
Weitere trägt (Akte, Herkunft, Kataloge), dann die wichtigsten Wert- und
Risikotreiber (Finanzen, Inhaber, Bewertung, Red Flags).

| Etappe | Inhalt | Anforderungen | Abhängigkeit |
|---|---|---|---|
| **0** | Diese Spezifikation und die Kataloge (`fragen.csv`, `gewerke.csv`, `kriterien.csv`, `dokumente.csv`) | – | – |
| **1** Grundgerüst | Ansicht „🔧 Handwerksbewertung“ (Admin/Freigabe); Aktendatei (Verschlüsselung, Schema, Hash-Kette, Prüf-/Bewertungsteil); Verbundprofil mit Zielprofil, Gewichten, Schwellen, Rollen; Katalog-Loader mit Validierung; Wert-Objekt und Herkunft; Stufen 1–3 mit Status, Pflichtfeldern, Freigabe; Vorqualifizierung mit vorläufigem Score; Dokumentenkatalog mit Status und Fristen; Fragebogen-Export für den Inhaber (Excel/PDF) und Re-Import; Demo-Akte (gekennzeichnet) | FA-01, 04–07, 10, 13, 52 (Teil); NF-01…10 | 0 |
| **2** Zahlen (2a: Finanzimport, BWA, Darlehen/Leasing, Kennzahlen, Working Capital, W-10…W-13, Stufe 4 · 2b: Bereinigung E1–E6, Anlagen/Investitionsstau, Besichtigung, Stufe 5) | Finanzimport (Wiederverwendung `bilanz_import`), BWA-Monatswerte, Darlehen/Leasing; Kennzahlen 05 · 5.2; Bereinigungskatalog E1–E6 mit Doppelzählungsprüfung; Working Capital; Anlagen und Investitionsstau 12/24/36/60; Besichtigungs- und Baustellenbogen mit Fotos; Regeln W-10…W-13 | FA-08, 12, 16–18, 26, 28, 41, 55 (Teil), 56 | 1 |
| **3** Prüfung und Bewertung (3a: Inhaber und Organisation · 3b: Bewertung, Brücke, Grenzpreis, Kapitalbedarf, Stufe 6 · 3c: Scoring, Datenqualität, Red Flags) | Inhabermatrix, Index, Ausfallsimulation; Führungsebene und Führungskosten; Personal, Kultur, Kunden, Auftragsbestand, Projekt-DD, Gewährleistungskataster, Immobilien, Prozesse, IT; Inhaberinterview mit Rückfragen W-01…W-08; Bewertung (Ertragswert, AWH-Struktur, DCF, Substanz, Liquidation, Multiplikator nur mit Vergleichsdaten); Brücke, Grenzpreis, Kapitalbedarf 36 Monate; Scoring, Teilscores, Datenqualität, NICHT ABSCHLIESSEND BEWERTBAR; Red Flags R-*, Klassen 1–5 | FA-11, 14, 15, 19–24, 27, 29, 30, 36, 37, 42–44, 46, 47 | 2 |
| **4** Recht, Markt, Strategie, Szenarien (4a: Prüfpunkte Recht/Steuern mit Fachfreigabe, Personal und Kultur · 4b: Lieferanten, Markt, Synergien, Strategic Fit · 4c: Risikoregister, Szenarien, Maßnahmenplan) | Prüfpunkte Recht/Steuern/Versicherung mit Fachfreigabe; Lieferanten; Markt und Zukunft (Quellenpflicht); Synergieregister positiv/negativ; Strategic Fit; Risikoregister 18 Kategorien; 8 Szenarien, 17 Schocks, Belastungsgrenzen; Maßnahmenplan mit Sperre | FA-25, 31–35, 39, 40, 45, 48 | 3 |
| **5** Entscheidung, Bericht, Verbund | Beteiligungsmodelle (14) mit Eignung; Entscheidungsvorlage und Freigaben; Integrationsplan; Wertsteigerungsplan; Vergleich/Rangliste; Holding-Dashboard; Abschlussbericht 40 Kapitel als PDF, Excel und Folien-PDF | FA-38, 49–51, 53, 57 | 4 |
| **6** Monitoring | Monatsdaten, Plan/Ist, Frühwarnungen, Nachprüfung der Aufnahmeentscheidung | FA-54 | 5 |

## 10.1 Neue Dateien (Planung)

| Datei | Inhalt | Etappe |
|---|---|---|
| `handwerk/akte.py` | Datei-Format, Ver-/Entschlüsselung, Schema, Migration | 1 |
| `handwerk/audit.py` | Hash-Kette | 1 |
| `handwerk/kataloge.py` | Laden und Prüfen der CSV-Kataloge | 1 |
| `handwerk/werte.py` | Wert-Objekt, Herkunft, Status | 1 |
| `handwerk/prozess.py` | Stufen, Pflichtfelder, Freigaben | 1 |
| `handwerk/export_inhaber.py` | Fragebogen Excel/PDF, Positivliste | 1 |
| `handwerk/finanzen.py`, `kennzahlen.py`, `regeln.py`, `handwerk_finanzen_ui.py` | Finanzen, Kennzahlen, W-10…W-13 (umgesetzt) | 2a |
| `handwerk/normalisierung.py`, `anlagen.py`, `besichtigung.py`, `handwerk_pruefung_ui.py` | Bereinigung E1–E6, Anlagen/Investitionsstau, Besichtigung und Baustellenbogen (umgesetzt) | 2b |
| `handwerk/organisation.py`, `geschaeft.py`, `handwerk_organisation_ui.py` | Aufgabenmatrix, Index, Ausfallsimulation, Führungsebene, Kunden/Aufträge/Projekte/Gewährleistung, W-01 … W-08 (umgesetzt) | 3a |
| `handwerk/bewertung.py`, `handwerk_bewertung_ui.py` | Bewertungsverfahren mit Spanne, Brücke, Kapitalbedarf 36 Monate (Base), Grenzpreis mit DSCR, Stufe 6 (umgesetzt) | 3b |
| `handwerk/scoring.py`, `redflags.py`, `regeln.py` | Scoring, Datenqualität, Red Flags, W-14 … W-16; Oberfläche `handwerk_scoring_ui.py` (umgesetzt) | 3c |
| `handwerk/pruefpunkte.py`, `personal.py`, `handwerk_recht_ui.py`, `handwerk_personal_ui.py` | Prüfpunkte mit Fachfreigabe, Personal, Kultur (umgesetzt) | 4a |
| `handwerk/strategie.py`, `handwerk_strategie_ui.py` | Lieferanten, Einkaufsvergleich, Markt und Zukunft, Synergieregister, Strategic Fit (umgesetzt) | 4b |
| `handwerk/prozesse.py`, `handwerk_prozesse_ui.py` | Prozessraster, Kopfmonopole, IT-Checkliste mit Reifegrad (umgesetzt) | 4b+ |
| `handwerk/risiken.py`, `handwerk_risiko_ui.py` | Risikoregister (18 Kategorien), Risikoscore, Maßnahmenplan mit Freigabe und Sperre (umgesetzt) | 4c-1 |
| `handwerk/szenarien.py` | Szenarien (ohne Vorgabewerte), 17 Einzelschocks, Belastungsgrenzen im Bewertungsteil (umgesetzt); Rendite IRR/Amortisation je Szenario, Wertsteigerung E6 − E4 (umgesetzt) | 4c-2, 5a |
| `handwerk/beteiligung.py`, `handwerk_beteiligung_ui.py` | 14 Beteiligungsmodelle × 14 Prüfmerkmale, Eignungsempfehlung mit MOD-01-Regel (umgesetzt) | 5a |
| `handwerk/entscheidung.py`, `handwerk_entscheidung_ui.py` | Entscheidungsvorlage, Statusvorschlag 6.8, Status mit Vier-Augen-Bestätigung und Sperre, Stufen 7 und 8 (umgesetzt) | 5b |
| `handwerk/integration.py`, `wertsteigerung.py`, `handwerk_integration_ui.py` | Integrationsplan mit Stufe 9, Prozessfestlegung zentral/eigenständig, Wertsteigerungsplan mit 20 Hebeln im Bewertungsteil (umgesetzt) | 5c |
| `handwerk/bericht.py`, `verbund.py`, `handwerk_verbund_ui.py` | Vergleich/Rangliste, Holding-Dashboard, Abschlussbericht 40 Kapitel als PDF, Excel und Präsentations-PDF (umgesetzt) | 5d |
| `handwerk/monitoring.py`, `handwerk_monitoring_ui.py` | Monatswerte Ist/Plan, Frühwarnregeln M-01…M-06, Nachprüfung mit Vier-Augen-Prinzip, Stufe 10 (umgesetzt) | 6 |
| `handwerk_ui.py` | Streamlit-Oberfläche (wächst je Etappe) | 1–6 |

`requirements.txt`: `cryptography` ergänzen (Etappe 1). CI-Workflow bleibt
unverändert; neue Tests laufen über das vorhandene `unittest discover`.

## 10.2 Offene Punkte vor bzw. während der Umsetzung

| Punkt | Wer | Wirkung bis zur Klärung |
|---|---|---|
| AWH-Handbuch V5.3: Parameter prüfen | Nutzer stellt PDF bereit oder gibt den Host frei | AWH-Ergebnis mit Hinweis „Parameter nicht verifiziert“ |
| Zuordnung der Gewerke zu HwO Anlage A/B | Fachperson (Kammer) | Spalte als „Vorschlag“ |
| Alle Schwellen und Gewichte | Verbund, nach ersten Aufnahmen | Vorgaben ohne Branchenquelle, gekennzeichnet |
| Vergleichsdaten (Branchenbenchmarks, Multiplikatoren) | Verbund mit Quelle | Kriterien bleiben `unbekannt`, Multiplikatorverfahren gesperrt |
| Schnittstellen zu ERP-/Handwerkersoftware | – | **Nicht geplant**; nur Datei-Importe (Excel/CSV/PDF/DATEV-SuSa). In der Oberfläche als „Schnittstelle nicht vorhanden“ gekennzeichnet. |
| Automatische Dokumenterkennung über die vorhandenen Importer hinaus | – | Nicht geplant; manuelle Zuordnung |
| PowerPoint-Export | – | Folien als PDF; `.pptx` erst auf Wunsch |
