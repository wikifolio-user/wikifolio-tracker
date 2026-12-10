# 11 – Test- und Validierungsplan

Tests laufen mit `unittest` in der bestehenden CI (Schritt 1: Minimal-Pakete,
Schritt 2: `test_ui_rauch`). Der CI-Workflow wird nicht geändert. Berechnungen
werden mit **handgerechneten Erwartungswerten** geprüft; jeder Testfall nennt die
Rechnung im Kommentar.

## 11.1 Testebenen

| Ebene | Was | Werkzeug |
|---|---|---|
| Einheit | jede Berechnungs-, Scoring- und Regelfunktion | `unittest`, Datei je Modul (`test_hw_*.py`) |
| Katalog | CSV-Dateien: eindeutige IDs, gültige Typen, Verweise auf vorhandene Kriterien, Gewichte > 0, Stufen 1–10, Cluster-Codes gültig | `test_hw_kataloge.py` |
| Datei | Akte speichern/öffnen, falsches Passwort, manipulierte Datei, Schema-Migration, Hash-Kette | `test_hw_akte.py` |
| Datenschutz | keine Netzwerk-/KI-Importe oder URLs in `handwerk/*`, `handwerk_ui.py`; Inhaber-Export enthält keine internen Felder | `test_hw_datenschutz.py` |
| Oberfläche | Ansicht lädt ohne Fehler, Demo-Akte durchklickbar (Streamlit `AppTest`) | in `test_ui_rauch` aufgenommen |
| Sichtprüfung | Desktop und Handy (360 px), PDF-Seiten gerendert | Playwright-Screenshots, manuell bewertet |
| Fachliche Validierung | Nachrechnen von 2 Beispielfällen durch eine Fachperson | außerhalb der CI, Protokoll im PR |

## 11.2 Pflichttestfälle (Auswahl, je Etappe erweitert)

| ID | Fall | Erwartung |
|---|---|---|
| T-AKT-01 | Speichern und Öffnen mit richtigem Passwort | identische Daten |
| T-AKT-02 | falsches Passwort | Fehler, keine Teildaten |
| T-AKT-03 | ein Byte der Datei verändert | Fehler (GCM-Tag) |
| T-AKT-04 | Bewertungsteil ohne zweites Passwort | Prüfteil lesbar, Bewertungsteil nicht |
| T-AUD-01 | Audit-Eintrag nachträglich geändert | Kette als gebrochen gemeldet |
| T-KAT-01 | alle Kriterien aus `fragen.csv` existieren in `kriterien.csv` | ja |
| T-KAT-02 | 37 Gewerke, jedes mit gültigem Cluster | ja |
| T-WRT-01 | Kennzahl mit fehlender Eingabe | `unbekannt`, nicht 0 |
| T-NOR-01 | Unternehmerlohn in E3 und Führungskosten in E4 | nur Differenz wirkt in E4 |
| T-NOR-04 | dieselbe Bereinigung mit zwei Zielen | Validierungsfehler |
| T-NOR-05 | Investitionsstau im Ergebnis und in der Brücke | Validierungsfehler |
| T-INH-01 | alle 17 Aufgaben nur Inhaber, undokumentiert, INH-13 = 100 % | Index 100 (bei voller Abdeckung) |
| T-INH-02 | Komponenten < 70 % bekannt | Index „vorläufig“ |
| T-INH-03 | Ausfallsimulation 1 Woche vs. dauerhaft | Lückenliste wächst monoton |
| T-BEW-01 | Ertragswert 100.000 € ÷ (10 % − 1 %) | 1.111.111 € |
| T-BEW-02 | Multiplikator ohne Vergleichsdaten | Verfahren gesperrt |
| T-BEW-03 | Brücke mit Pensionen, Investitionsstau, Gesellschafterdarlehen | handgerechneter EK-Wert |
| T-BEW-04 | Grenzpreis mit DSCR-Bedingung im Bear-Fall | Preis wird gesenkt, bis DSCR ≥ 1,3 |
| T-SCO-01 | alle Kriterien Note 5 | Score 100 |
| T-SCO-02 | ein Bereich < 60 % Abdeckung | Bereich nicht bewertbar, nicht im Score |
| T-SCO-03 | unbekannte Kriterien | Bandbreite mit 0 und 5 korrekt |
| T-SCO-04 | Klasse-1-Flag bestätigt, Score 92 | Klassifizierung „Nicht geeignet“ |
| T-SCO-05 | Klasse-1-Flag Verdacht | „NICHT ABSCHLIESSEND BEWERTBAR“, Score unverändert |
| T-SCO-06 | n.a. auf REC-Kriterium ohne zweite Freigabe | abgelehnt |
| T-SCO-07 | Kooperation | PRE ersetzt durch KOO |
| T-SCO-08 | Cluster-Mischung 60 % WS / 40 % BH | Gewichte anteilig, Summe 100 |
| T-KLA-01 | Grenzen 90/80/70/60/50/40 | richtige Klasse an jeder Grenze (89,99 / 90,00) |
| T-ENT-01 | Status „Aufnahme empfohlen“ endgültig bei offener Klasse-2-Maßnahme | gesperrt |
| T-REG-01…08 | je Widerspruchsregel ein auslösender und ein nicht auslösender Fall | Rückfrage ja/nein |
| T-SZE-01 | Belastungsgrenze Umsatzrückgang | Bisektion trifft DSCR = 1,0 auf ±0,1 Pp. |
| T-KAP-01 | Kapitalbedarf 36 Monate mit Earn-out | Spitze und Monat korrekt |
| T-EXP-01 | Inhaber-Export | enthält keine Noten, Scores, Preise, Red Flags, Notizen |
| T-DSG-01 | Quelltext-Scan | keine verbotenen Muster |
| T-UI-01 | Ansicht ohne Akte und mit Demo-Akte | keine Ausnahme |

## 11.3 Fachliche Validierung

1. **Zwei Referenzfälle** als Demo-Akten (deutlich gekennzeichnet, erfundene
   Daten): ein projektorientierter Bauhauptbetrieb und ein wartungsorientierter
   SHK-Betrieb mit ähnlichem Umsatz. Erwartung: unterschiedliche Gewichtung und
   Schwerpunkte; beide Rechenwege im Bericht nachvollziehbar.
2. **Nachrechnung** der Referenzfälle durch eine Fachperson (Steuerberater bzw.
   Bewerter) mit eigener Tabelle; Abweichungen > 1 % werden erklärt oder behoben.
3. **AWH-Abgleich**: sobald das Handbuch V5.3 vorliegt, ein Beispiel aus dem
   Handbuch nachrechnen.
4. **Kalibrierung der Schwellen** nach den ersten realen Aufnahmen: Score und
   tatsächlicher Verlauf (Monitoring) vergleichen; Änderungen nur über das
   Verbundprofil mit Versionsvermerk.

## 11.4 Abnahme je Etappe

- Alle neuen Tests grün, bestehende Tests unverändert grün (lokal und CI).
- Screenshots Desktop und Handy geprüft.
- Keine neuen Netzwerkpfade (T-DSG-01).
- PR-Beschreibung nennt, was **nicht** umgesetzt ist und wie es gekennzeichnet ist.
