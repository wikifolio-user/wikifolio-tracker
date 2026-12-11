# 06 – Scoringmodell mit Ausschlusskriterien

Daten: [`handwerk/katalog/kriterien.csv`](../../handwerk/katalog/kriterien.csv)
(95 Kriterien in 14 Bereichen + 5 Kooperationskriterien). Für jedes Kriterium
enthält die Datei Ableitung (automatisch mit Stufen oder manuell), Ankertexte für
0 / 3 / 5 und das Gewicht im Bereich. Alle Schwellen sind
**Vorgaben ohne Branchenquelle**, konfigurierbar und laut Aufgabe „anhand
tatsächlicher Aufnahmeerfahrungen zu validieren“.

## 6.1 Reihenfolge der Auswertung

Die Reihenfolge ist fest und wird im Bericht genau so dargestellt:

1. **Ausschlussprüfung**: Red Flags Klasse 1 (6.5)
2. **Datenlage**: Datenqualitätsscore und Abdeckung (6.6). Ist sie unzureichend,
   lautet das Ergebnis **NICHT ABSCHLIESSEND BEWERTBAR**.
3. **Score** 0–100 mit Bandbreite (6.3)
4. **Klassifizierung** (6.7), gedeckelt durch Schritt 1
5. **Vorschlag** eines Entscheidungsstatus (6.8). Die Entscheidung treffen Menschen.

Ein guter Score hebt ein zwingendes Aufnahmehindernis nie auf.

## 6.2 Kriterienbewertung

Skala laut Aufgabe: 0 kritisch/nicht erfüllt · 1 sehr schwach ·
2 unterdurchschnittlich · 3 ausreichend · 4 gut · 5 sehr gut.

Jede Kriteriumsnote speichert: Note, Status (`bewertet` / `unbekannt` / `n.a.`),
Nachweis (Verweis auf Antwort/Dokument), Begründung, Bewertungssicherheit
(hoch/mittel/gering), Bewerter, Zeitpunkt, bei automatischer Ableitung die
Formel und die Eingangswerte.

- **Automatische Noten** sind Vorschläge. Der Prüfer darf sie mit Begründung
  übersteuern; Original und Übersteuerung bleiben im Audit sichtbar.
- **Unbekannt** heißt: relevant, aber nicht belegt. Es wird **nicht** mit einer
  Note ersetzt.
- **n.a.** heißt: für diesen Betrieb nicht einschlägig (z. B. AUF-05 für eine
  Bäckerei). n.a. braucht eine Begründung. Für Kriterien mit Gewicht ≥ 2 und für
  alle REC-, LIQ- und INH-Kriterien braucht n.a. zusätzlich die Freigabe einer
  zweiten Person (Vier-Augen-Prinzip). So kann ein kritischer Prüfpunkt nicht
  einfach „wegmarkiert“ werden.

## 6.3 Berechnung

Bereichsgewichte laut Aufgabe (Basis, vor Cluster-Faktor aus [04](04_gewerkematrix.md)):

| Bereich | Gewicht |
|---|---|
| ERT Wirtschaftliche Ertragskraft | 15 |
| LIQ Liquidität und Verschuldung | 10 |
| INH Inhaberunabhängigkeit | 10 |
| MIT Mitarbeiter und Qualifikationen | 10 |
| FUE Führung und Organisation | 8 |
| KUN Kundenstruktur | 7 |
| AUF Auftragsqualität und Projektprofitabilität | 7 |
| PRZ Prozesse und Digitalisierung | 6 |
| ANL Maschinen und Betriebsausstattung | 4 |
| REC Recht, Haftung und Compliance | 5 |
| MAR Marktposition und Zukunftsfähigkeit | 5 |
| KUL Unternehmenskultur | 3 |
| STR Strategische Eignung und Synergien | 5 |
| PRE Kaufpreis und Kapitalbedarf | 5 |

```
Bereichsnote_b   = Σ_k(w_k × note_k) ÷ Σ_k(w_k)         über bewertete Kriterien
Abdeckung_b      = Σ w_k(bewertet) ÷ Σ w_k(bewertet + unbekannt)   (n.a. zählt nicht)
Bereichspunkte_b = Bereichsnote_b ÷ 5 × 100
Score            = Σ_b(G_b × Bereichspunkte_b) ÷ Σ_b(G_b)   über bewertbare Bereiche
```

- Ein Bereich mit Abdeckung < 60 % ist **nicht bewertbar** und geht nicht in den
  Score ein. Er erscheint im Bericht ausdrücklich als Lücke.
- **Bandbreite**: Zusätzlich werden zwei Scores gerechnet, in denen alle
  unbekannten Kriterien mit 0 bzw. mit 5 angesetzt sind. Die Spanne zeigt, wie
  stark das Ergebnis von fehlenden Informationen abhängt.
- **Kooperation ohne Kapital** (MOD-01 = Kooperation): Bereich PRE entfällt und
  wird durch KOO (Gewicht 5) ersetzt.

## 6.4 Teilscores

Die zehn Teilscores laut Aufgabe werden aus Bereichen bzw. Kriterien gebildet
(gleiche Formel, eigene Teilmenge):

| Teilscore | Grundlage |
|---|---|
| Unternehmensqualität | MIT, FUE, PRZ, ANL, KUL, KUN |
| Wirtschaftlichkeit | ERT, LIQ, AUF |
| Inhaberabhängigkeitsindex | 0–100 nach [05 · 5.8](05_berechnungsmodell.md) (hoch = abhängig; nicht invertiert) |
| Personalqualität | MIT, FUE-01/03 |
| Integrationsfähigkeit | KUL-01/04/05, PRZ-03/05, STR-05, FUE-06 |
| Strategischer Fit | STR-01/02/04/06, MAR |
| Synergiepotenzial | STR-03 sowie Synergieregister nach Status |
| Kaufpreisattraktivität | PRE (bzw. KOO) |
| Risikoscore | 100 − (Σ Risikopunkte aus Register, 6.5, normiert); nicht mit dem Gesamtscore verrechnet |
| Datenqualität | 6.6 |

## 6.5 Red Flags, Risiken und Klassen

Laut Aufgabe gibt es fünf Klassen:

| Klasse | Bedeutung | Wirkung |
|---|---|---|
| 1 | Zwingendes Aufnahmehindernis | Klassifizierung höchstens „Nicht geeignet“, solange offen. Entscheidungsstatus „Aufnahme empfohlen“ und „unter Auflagen“ sind gesperrt. |
| 2 | Vor Aufnahme zu klären | Wird automatisch zur zwingenden Maßnahme. Eine endgültige Aufnahme ist gesperrt, bis die Maßnahme nachgewiesen erledigt ist. |
| 3 | Durch Vertrag absicherbar | Maßnahme „vertragliche Absicherung“ (Garantie, Freistellung, Einbehalt) |
| 4 | Durch Investition behebbar | fließt in Kapitalbedarf |
| 5 | Nach Aufnahme optimierbar | Integrations- bzw. Wertsteigerungsplan |

Jede Red Flag hat zusätzlich einen **Status**: `verdacht` (ungeprüft),
`bestätigt` oder `ausgeräumt`. **Ein Verdacht wird nie als Tatsache dargestellt**:
Im Bericht steht „Verdacht, ungeprüft“. Ein Verdacht der Klasse 1 sperrt die
Aufnahme bis zur Klärung, senkt aber den Score nicht.

### Automatische Regeln R-* (Vorschläge, Prüfer bestätigt die Klasse)

| Regel | Auslöser (deterministisch) | Vorschlag Klasse |
|---|---|---|
| R-01 Zahlungsunfähigkeit/Überschuldung | EK bilanziell negativ ohne Rangrücktritt, **oder** Liquiditätstiefpunkt < 0 und Kontokorrent ausgeschöpft | 1 |
| R-02 Steuerschulden | ST-01 Status kritisch | 1 (mit Vollstreckung), sonst 2 |
| R-03 SV-Rückstände | RE-10 / LIQ-08 kritisch | 1 |
| R-04 Fehlende Zulassung | RE-03 oder RE-06 kritisch | 1 |
| R-05 Technische Betriebsleitung nicht gesichert | INH-03 = 0 bzw. RE-05 kritisch | 2 (1, wenn kein Ersatz bis Übergabe möglich) |
| R-06 Eigentumsverhältnisse ungeklärt | STA-17 Summe ≠ 100 % oder RE-02 kritisch | 2 |
| R-07 Fehlende Finanzunterlagen | < 3 Jahresabschlüsse oder keine BWA aktuelles Jahr | 2 (sperrt zugleich die Datenlage) |
| R-08 Widersprüchliche Zahlen | W-10/W-11 angeschlagen (Abweichung > 5 %) | 2 |
| R-09 Hinweise auf Manipulation | W-12 (z. B. Umsatz laut BWA ≠ Umsatzsteuer-Voranmeldung, Bargeldquote auffällig) | **Verdacht** Klasse 1, nur durch Fachmann bestätigen |
| R-10 Nicht offengelegte Verbindlichkeiten | Bankauskunft/Darlehensliste ≠ Bilanz | 2 |
| R-11 Existenzbedrohender Rechtsstreit | REC-03 = 0 | 1 |
| R-12 Massive Gewährleistungsrisiken | REC-02 ≤ 1 | 2 |
| R-13 Schwarzarbeit | RE-12 oder ST-04 kritisch | Verdacht 1 |
| R-14 Arbeitsschutzmängel | REC-05 = 0 | 2 |
| R-15 Extreme Inhaberabhängigkeit | Index > 80 und Übergabe < 6 Monate | 2 |
| R-16 Schlüsselmitarbeiter ungesichert | MIT-05 ≤ 1 | 3 |
| R-17 Verlustbringendes Großprojekt | AUF-03 = 0 | 2 |
| R-18 Extreme Kundenabhängigkeit | KUN-01 = 0 | 3 (2, wenn ohne Vertrag) |
| R-19 Massiver Investitionsstau | ANL-01 = 0 | 4 |
| R-20 Fehlende Liquidität | LIQ-07 = 0 | 2 |
| R-21 Unvereinbare Vorstellungen | KUL-04 = 0 | 1 |
| R-22 Liquidationswert > Ertragswert | 05 · 5.4 | 3 |
| R-23 Kaufpreis über Grenzpreis | PRE-01 ≤ 1 | 3 |

### Widerspruchsregeln W-*

W-01 bis W-08 (Rückfragen) stehen in [03 · 3.6](03_fragenkatalog.md). Ergänzend:

| Regel | Prüfung |
|---|---|
| W-10 | Umsatz Jahresabschluss vs. Summe 12 BWA-Monate (Abweichung > 5 %) |
| W-11 | Personalaufwand Abschluss vs. Σ Arbeitgeberkosten Mitarbeiterliste (> 10 %) |
| W-12 | Umsatz BWA vs. Umsatzsteuer-Voranmeldungen (FIN-20) |
| W-13 | Mitarbeiterzahl STA-14 vs. Mitarbeiterliste PER-01 |
| W-14 | Aufgabenmatrix sagt „Vertretung vorhanden“, FUE-04 dieser Person ≤ 1 |
| W-15 | Inhaberaussage vs. Mitarbeiteraussage zum gleichen Kulturmerkmal (Differenz ≥ 2 Noten) |
| W-16 | Auftragsbestand verbindlich > verfügbare Kapazität × 1,5 |

Regeln erzeugen nur **Hinweise und Rückfragen**. Sie ändern keine Werte.

Umgesetzt in Etappe 2a (`handwerk/regeln.py`): W-10 (Schwelle 5 %, je Geschäftsjahr mit
allen 12 BWA-Monaten), W-11 (10 %, Personalaufwand des letzten Jahres gegen die aktuelle
Mitarbeiterliste), W-12 (5 % je Kalenderjahr gegen die BWA-Spalte „Umsatz laut
USt-Voranmeldung“; außerdem Treffer bei FIN-20 = nein), W-13 (Köpfe STA-14 ≠ Zeilen PER-01).
Abweichung = |Vergleichswert − Bezugswert| ÷ Bezugswert; genau auf der Schwelle ist kein
Treffer. Fehlen Daten, wird die Regel als „nicht prüfbar“ mit Grund gelistet. Freigabe von
Stufe 4 setzt voraus, dass zu jeder ausgelösten Regel eine Rückfrage angelegt ist.

Umgesetzt in Etappe 3a: W-01 … W-08 (Stufe 5). Sie werden erst geprüft, wenn das Inhaberinterview
begonnen hat (mindestens eine INT-Antwort); vorher sind sie „nicht prüfbar“. „Leer“ heißt: nicht
als Wert erfasst. Abweichungen von 03 · 3.6, weil Vergleichsdaten fehlen:
W-01 löst aus, wenn INH-12 leer ist oder die beste Vertretungsnote FUE-04 < 3 ist (die genannte
Person wird nicht per Name abgeglichen). W-05 nutzt statt einer Gewerkeschwelle für das
Fahrzeugalter (nicht hinterlegt) BES-13 oder überfällige Anlagen aus dem Anlagenverzeichnis.
W-08 vergleicht die Materialquote des letzten Jahres mit dem Mittel der eigenen Vorjahre
(> 5 Prozentpunkte, mindestens 3 Jahre); Branchenwerte und Bargeldquote liegen nicht vor. W-08
erzeugt nur einen internen Prüfhinweis (Empfänger „intern“), nie eine Frage an den Inhaber.
Freigabe von Stufe 5 setzt voraus, dass zu jeder ausgelösten Regel W-01 … W-08 eine Rückfrage
angelegt ist.

Umgesetzt in Etappe 3c: W-14 (Vertretung laut Aufgabenmatrix ist die Kennung einer Führungsrolle mit
Vertretungsnote ≤ 1; Stufe 4), W-15 (Kulturmerkmale KUL-* mit Note 0–5 von Inhaber und Mitarbeitern im
Bereich „Personal & Kultur“ (ab 4a); Mitarbeiter nur aggregiert ohne Namen; Differenz ≥ 2; Stufe 5),
W-16 (verbindlicher Auftragsbestand AUF-01 > 1,5 × Umsatz des letzten Jahres; der Jahresumsatz dient als
Näherung der Kapazität 12 Monate, weil keine Kapazitätsplanung vorliegt; Stufe 4).

## 6.6 Datenqualität und „NICHT ABSCHLIESSEND BEWERTBAR“

```
Datenqualität = 100 × Σ_k(w_k × q_k) ÷ Σ_k(w_k)        über relevante Kriterien (nicht n.a.)
q_k = 0 (unbekannt) | 0,4 (nur Inhaberaussage/Annahme) | 0,7 (Prüferbeobachtung/-einschätzung)
      | 1,0 (Dokument bzw. aus Dokumenten berechnet)
```

Das Ergebnis lautet **NICHT ABSCHLIESSEND BEWERTBAR**, wenn mindestens eine
Bedingung zutrifft (Schwellen konfigurierbar):

- Datenqualität < 60
- einer der Bereiche ERT, LIQ, INH oder REC ist nicht bewertbar
- R-07 (fehlende Finanzunterlagen) offen
- Bandbreite (unbekannt = 0 vs. 5) überschreitet 2 Klassengrenzen
- eine Klasse-1-Red-Flag hat Status `verdacht`

Der Score wird trotzdem angezeigt, aber deutlich als vorläufig markiert.

## 6.7 Klassifizierung

| Punkte | Klassifizierung |
|---|---|
| 90–100 | Hervorragend geeignet |
| 80 bis < 90 | Sehr gut geeignet |
| 70 bis < 80 | Gut geeignet |
| 60 bis < 70 | Aufnahme unter Auflagen prüfen |
| 50 bis < 60 | Nur bei besonderem strategischem Nutzen prüfen |
| 40 bis < 50 | Erhebliche Risiken |
| < 40 | Nicht geeignet |

Deckel: bestätigte Klasse 1 → „Nicht geeignet“; offene Klasse 2 → höchstens
„Aufnahme unter Auflagen prüfen“.

## Umgesetzt in Etappe 3c

Code: [`handwerk/scoring.py`](../../handwerk/scoring.py), [`handwerk/redflags.py`](../../handwerk/redflags.py),
Oberfläche [`handwerk_scoring_ui.py`](../../handwerk_scoring_ui.py) (Bereich „Risiken & Scoring“).

- **Kriteriennoten:** 31 Kriterien haben eine deterministische Ableitung (ERT-01/02/03/05/06/07/08,
  LIQ-01…05/07, INH-01/02/06, MIT-01/03, FUE-02/04, KUN-01/02, AUF-01/03, ANL-01/03, REC-02, STR-01/02 aus der
  Vorqualifizierung, PRE-01/02/05). Die Formel und die Eingangswerte stehen beim Vorschlag. Fehlen Daten, bleibt
  das Kriterium **unbekannt mit Grund** – es wird nie eine Note erfunden. Für weitere Kriterien
  (`OFFEN_GRUND`) ist die Ableitung derzeit nicht möglich (Grund wird angezeigt); alle übrigen sind manuell.
- **Eintrag des Prüfers:** bewertet (Note 0–5, Grundlage = Herkunft, Nachweis, Sicherheit), unbekannt oder
  n. a.; Begründung immer Pflicht. Weicht die Note vom Vorschlag ab, heißt sie „übersteuert“; das Audit hält
  alte, neue und automatische Note fest. **n. a.** braucht bei Kriteriengewicht ≥ 2 und in REC, LIQ, INH die
  Freigabe einer zweiten Person; bis dahin zählt das Kriterium als unbekannt.
- **PRE-01/02/05** kommen nur als Noten aus dem Bewertungsteil 🔒 (Preis ÷ Grenzpreis, Preis ÷ EK-Wert, DSCR beim
  angesetzten Preis); Beträge bleiben verschlüsselt. Bei Kooperation ohne Kapital entfällt
  PRE, KOO zählt mit Gewicht 5.
- **Gewichte:** Basisgewicht × Clusterfaktor (04 · 4.2), bei Mischbetrieben anteilig nach Umsatzanteilen.
- **Datenqualität:** w_k ist der Anteil des Kriteriums am Score (Bereichsgewicht × Kriteriengewicht ÷ Summe der
  Kriteriengewichte im Bereich); q aus der Herkunft der Eingangswerte (bei Ableitungen die schwächste).
- **Red Flags:** R-01 … R-23 sind Vorschläge; erst mit Klasse, Status und Begründung stehen sie im Register.
  Klasse 2 braucht eine Maßnahme und gilt erst mit Nachweis als erledigt. R-09/R-13 lassen sich nur mit Nennung
  eines Fachmanns (Steuerberater, Anwalt) bestätigen. Regelteile, die auf Prüfpunkt-Status (RE-*, ST-*) beruhen
  (R-02, R-04, R-13, Teile von R-03), sind bis Etappe 4 „nicht prüfbar“; manuelle Erfassung ist jederzeit möglich.
  R-18 schlägt Klasse 2 vor, wenn der größte Kunde ohne Vertrag ist, sonst Klasse 3.
- **Teilscores:** Der Risikoscore folgt mit dem Risikoregister in Etappe 4. Der Inhaberabhängigkeitsindex wird
  nicht invertiert (hoch = abhängig).
- **Entscheidungsstatus 6.8** ist seit Etappe 5b umgesetzt (siehe 6.8, Festlegungen).
- Alle Schwellen sind Vorgaben ohne Branchenquelle.

## Umgesetzt in Etappe 4a

Code: [`handwerk/pruefpunkte.py`](../../handwerk/pruefpunkte.py), [`handwerk/personal.py`](../../handwerk/personal.py),
Oberflächen [`handwerk_recht_ui.py`](../../handwerk_recht_ui.py) („Recht & Steuern“) und
[`handwerk_personal_ui.py`](../../handwerk_personal_ui.py) („Personal & Kultur“).

- **Prüfpunkte RE-01 … RE-20, ST-01 … ST-07:** Status unauffällig, offen, auffällig, kritisch oder n. a.; Befund
  Pflicht außer bei „unauffällig“. Fachliche Freigabe für RE-* durch die Rolle Rechtsberatung (neu), für ST-*
  durch Steuerberater, im Vier-Augen-Prinzip; jede Änderung hebt die Freigabe auf. Freitext (z. B. aus dem
  Inhaber-Fragebogen) gilt als „nicht klassifiziert“.
- **REC-01/03/04/05/07/08** aus den zugeordneten Prüfpunkten: ein kritischer → 0; sonst auffällig → 3; alle
  unauffällig bzw. n. a. → 5. Fehlt ein Pflicht-Prüfpunkt (S4) oder ist einer offen bzw. nicht klassifiziert, bleibt
  das Kriterium unbekannt. REC-03 folgt damit dem Fachurteil zu RE-17, nicht einem Streitwert-Verhältnis.
- **Red Flags:** R-02 (ST-01 kritisch), R-03 (LIQ-08 = 0 oder RE-09/RE-10 kritisch), R-04 (RE-03 oder RE-06
  kritisch), R-13 (RE-12 oder ST-04 kritisch, nur als Verdacht) sind jetzt prüfbar.
- **MIT-02** Ruhestand in 5 Jahren: PER-13 (Annahme) geht vor; sonst Spanne aus den Altersbändern (60+ sicher,
  55–59 und ohne Band möglich). Ergeben beide Enden verschiedene Noten, bleibt das Kriterium unbekannt mit Grund.
  Das Altersband wird nur dafür genutzt.
- **MIT-05** Schlüsselpersonen (PER-11 und Führungsrollen, über die Kennung vereinigt; PER-11 geht beim Risiko
  vor): ≥ 2 mit hohem Abwanderungsrisiko → 0, eine → 3, nur mittel → 4, keine → 5; ein unbekanntes Risiko →
  unbekannt. Haltewahrscheinlichkeit je Risiko (gering 95 %, mittel 75 %, hoch 40 %) ist eine **Vorgabe ohne
  Quelle im Verbundprofil**; daraus erwartete Haltequote und erwartete Lücke (Ersetzbarkeit × Abgangswahrscheinlichkeit).
- **MIT-06** Krankenquote PER-04: > 10 → 0, > 8,25 → 1, > 6,5 → 2, > 5 → 3, > 3,5 → 4, sonst 5.
  **MIT-07** Überstunden je Mitarbeiter (PER-05 ÷ Köpfe PER-01): > 160 h → 0, > 120 → 1, > 80 → 2, > 40 → 3,
  > 20 → 4, sonst 5. Zwischenstufen gleichmäßig zwischen den Ankern (Vorgabe ohne Quelle).
- **Kultur:** 19 Merkmale mit bis zu vier Noten je Quelle (Fakt/Dokument, Inhaber, Mitarbeiter zusammengefasst,
  Prüfer). Je Merkmal nach Datenqualität gewichtetes Mittel (1,0 / 0,4 / 0,4 / 0,7). KUL-01 ← Merkmale 12–14,
  KUL-02 ← 1–6, KUL-03 ← 7–11 und 15, KUL-05 ← 16–19; Vorschlag nur, wenn mindestens die Hälfte der Merkmale eine
  Note hat (Mittel gerundet). KUL-04 bleibt manuell (Interview).

## Umgesetzt in Etappe 4b

Code: [`handwerk/strategie.py`](../../handwerk/strategie.py), Oberfläche
[`handwerk_strategie_ui.py`](../../handwerk_strategie_ui.py) („Markt & Strategie“). Alle Schwellen sind die des
Kriterienkatalogs (Vorgaben ohne Branchenquelle).

- **MAR-03** Förderanteil MAR-04 (% Umsatz): > 50 → 0, > 35 → 1, > 20 → 2, > 10 → 3, > 3 → 4, sonst 5.
- **MAR-04** Zukunftsmatrix ZUK-01 (15 Treiber × 1/3/5/10 Jahre, Wirkung −2 … +2, Prüfereinschätzung): Note =
  2,5 + 1,25 × Ø aller Einträge, kaufmännisch gerundet (−2 → 0, 0 → 3, +2 → 5). Vorschlag erst ab 8 von 15 Treibern.
- **MAR-01 und MAR-05** bleiben manuell und lassen sich nur mit Quelle (Feld Nachweis) bewerten; Marktdaten werden
  nie automatisch geholt.
- **STR-03** Netto-Synergien je Jahr ÷ E4: < 0 → 0, = 0 → 1, < 5 % → 2, < 10 % → 3, < 20 % → 4, sonst 5. Netto =
  vertraglich gesichert (ungewichtet) + geprüft/geplant × Wahrscheinlichkeit + realisiert − negative Synergien;
  Ideen zählen nie.
- **STR-05** Integrationsbedarf (SYN-04, sonst Σ Migrationsaufwand IT-07) ÷ freie Kapazität des Verbunds
  (Verbundprofil, **ohne Vorgabe**): > 1,5 → 0, > 1,2 → 1, > 1,0 → 2, > 0,7 → 3, > 0,4 → 4, sonst 5. Ohne
  Profilwert bleibt das Kriterium unbekannt.
- **STR-06** Ø der Noten des strategischen Beitrags SYN-05 (10 Dimensionen), gerundet; ab 5 Dimensionen.
- **STR-04** bleibt manuell (braucht die Beteiligungsdaten aus Etappe 5).
- **Lieferanten:** Konzentration Top 1/Top 3 nach Volumen (sonst Anteil %), Bindungen aus LIE-03, Übertragbarkeit
  aus LIE-04. Der **Einkaufsvergleich** mit Verbund-Konditionen (Vorteil %, Umstellungskosten, Quelle Pflicht) ist
  intern und geht nie in den Inhaber-Fragebogen. Gebundene Lieferanten (Exklusiv, Mindestabnahme,
  Herstellerbindung) zählen nicht mit. Der Vorteil kann als Synergie mit Status „Idee“ ins Register übernommen
  werden.

## Umgesetzt: Prozessreife und IT

Code: [`handwerk/prozesse.py`](../../handwerk/prozesse.py), Oberfläche
[`handwerk_prozesse_ui.py`](../../handwerk_prozesse_ui.py) („Prozesse & IT“).

- **Prozessraster PRZ-01:** 25 Prozesse × 8 Dimensionen, Note 0–5 (höher = reifer; Fehleranfälligkeit 5 = kaum
  Fehler), Prozess als n. a. markierbar, je Prozess „nur im Kopf von“. **PRZ-01** = Ø aller Noten der zutreffenden
  Prozesse, kaufmännisch gerundet; Vorschlag erst, wenn mindestens die Hälfte der zutreffenden Prozesse bewertet ist.
- **PRZ-02** Kopfmonopole: Vereinigung aus PRZ-02 und der Raster-Spalte, je Prozess einmal (Prozessname oder
  P-Kennung). > 8 → 0, > 5 → 1, > 3 → 2, > 1 → 3, 1 → 4, 0 → 5. „0“ gilt nur, wenn PRZ-02 erfasst oder das Raster
  ausreichend bewertet ist.
- **PRZ-03** IT-Reifegrad 0–100 aus einer Checkliste mit 10 gleich gewichteten Punkten (Vorgabe ohne Quelle):
  Branchensoftware, Zeiterfassung, mobile Auftragsabwicklung, Baustellenakte/DMS, Einsatzplanung, digitale
  Buchhaltung, vollständiger Export, getestete Datensicherung, Mehrfaktor-Anmeldung, Updates/Virenschutz/Rechte.
  Reifegrad = Anteil „ja“; Note = Reifegrad ÷ 20, kaufmännisch gerundet. Unbekannte Punkte ergeben eine Spanne
  (unbekannt = nein bzw. ja); liegen beide Enden in verschiedenen Noten, bleibt PRZ-03 unbekannt mit Grund.
- **PRZ-04, PRZ-05, PRZ-06** bleiben manuell; die Seite zeigt dazu Software- und Lizenzkosten, nicht übertragbare
  Lizenzen (IT-05) und Systeme ohne vollständigen Export (IT-02).

## Umgesetzt in Etappe 4c-1: Risikoregister und Maßnahmenplan

Code: [`handwerk/risiken.py`](../../handwerk/risiken.py), Oberfläche
[`handwerk_risiko_ui.py`](../../handwerk_risiko_ui.py) („Risiken & Maßnahmen“).

- **18 Kategorien** (Vorgabe dieser Umsetzung, die Aufgabe nennt nur die Zahl; im Verbundprofil änderbar):
  Inhaber, Führung, Personal, Kunden, Aufträge/Projekte, Gewährleistung, Lieferanten, Markt, Finanzen/Liquidität,
  Steuern, Recht/Haftung, Zulassungen, Arbeitssicherheit/Umwelt, Anlagen/Fahrzeuge, Immobilien, IT/Daten,
  Integration/Kultur, Reputation.
- **Felder** laut Datenmodell; Pflicht sind Kategorie, Beschreibung, Quelle, Wahrscheinlichkeit und Schaden bei
  Eintritt. Maximal plausibler Schaden ≥ Schaden bei Eintritt.
- **Erwartungswert** = Wahrscheinlichkeit × Schaden bei Eintritt. **Risikoscore** = 100 − 100 × Σ Erwartungswerte
  der nicht im Wert berücksichtigten Risiken ÷ E4 des letzten Jahres, begrenzt auf 0 … 100 (Normierung ohne
  Quelle). Er erscheint als Teilscore und wird nicht mit dem Gesamtscore verrechnet.
- **Existenzbedrohend:** maximal plausibler Schaden ≥ Eigenkapital des letzten Abschlusses oder Prüferurteil.
  Solche Risiken stehen immer einzeln und rot im Bereich Risiken & Scoring – unabhängig vom Score.
- **Maßnahmenplan:** Vorschläge aus Red Flags Klasse 2 (zwingend, vor Aufnahme), 3 (vertragliche Absicherung),
  4 (Investition) und aus Risiken mit Gegenmaßnahme; Übernahme durch den Prüfer. Ablauf offen → erfüllt (Nachweis
  Pflicht, Abhängigkeiten zuerst) → freigegeben (Beteiligungsmanager oder Geschäftsführung, Vier-Augen-Prinzip).
  Jede inhaltliche Änderung hebt Erfüllung und Freigabe auf. Die Freigabe einer Maßnahme zu einer Red Flag setzt
  diese auf „erledigt“ (mit Nachweis).
- **Sperre:** Solange eine zwingende Maßnahme vor Aufnahme nicht freigegeben oder eine Red Flag Klasse 2 offen ist,
  zeigt der Maßnahmenplan die Sperre; die endgültige Aufnahmeempfehlung (Etappe 5) prüft sie.
- Die 15 Maßnahmen-Vorlagen der Aufgabe liegen nicht vor und sind nicht hinterlegt.

## 6.8 Entscheidungsstatus

Die Anwendung **schlägt** einen Status vor und begründet ihn. Den Status setzen
nur berechtigte Personen mit schriftlicher Begründung (Audit). Neun Status laut
Aufgabe:

Aufnahme empfohlen · Aufnahme unter Auflagen empfohlen · Weitere Prüfung
erforderlich · Kaufpreis nachverhandeln · Alternative Beteiligungsstruktur prüfen ·
Strategische Kooperation prüfen · Aufnahme zurückstellen · Sanierung vor Aufnahme
erforderlich · Aufnahme abgelehnt

Vorschlagslogik (erste zutreffende Zeile):

| Bedingung | Vorschlag |
|---|---|
| bestätigte Klasse 1 | Aufnahme abgelehnt |
| NICHT ABSCHLIESSEND BEWERTBAR | Weitere Prüfung erforderlich |
| R-01/R-20 bestätigt, Klasse 2 | Sanierung vor Aufnahme erforderlich |
| PRE-01 ≤ 1 und Score ≥ 60 | Kaufpreis nachverhandeln |
| Score ≥ 60, Kapitalbedarf > Budget im Zielprofil | Alternative Beteiligungsstruktur prüfen |
| Score ≥ 50, STR hoch, PRE/LIQ schwach | Strategische Kooperation prüfen |
| Score ≥ 70, keine offene Klasse 2 | Aufnahme empfohlen |
| Score ≥ 60 | Aufnahme unter Auflagen empfohlen |
| Score ≥ 40 | Aufnahme zurückstellen |
| sonst | Aufnahme abgelehnt |

**Sperre**: Status „Aufnahme empfohlen“/„unter Auflagen“ kann erst auf
„endgültig“ gesetzt werden, wenn alle zwingenden Maßnahmen (Klasse 2) erledigt
und nachgewiesen sind (Abschnitt 40 der Aufgabe).

**Festlegungen der Umsetzung (Etappe 5b, `handwerk/entscheidung.py`):**
- Der Vorschlag wird bei jedem Aufruf neu berechnet und mit allen zehn Zeilen angezeigt (trifft zu / nein /
  nicht prüfbar). „STR hoch“ = Bereich STR ≥ 70 Punkte, „PRE/LIQ schwach“ = Bereich PRE oder LIQ < 50 Punkte oder
  nicht bewertbar (Vorgabe ohne Quelle). Die Budgetregel vergleicht die Spitze des Kapitalbedarfs (5.6) mit
  „Investition max.“ im Zielprofil und ist nur bei entsperrtem Bewertungsteil prüfbar; sonst „nicht prüfbar“.
- Status setzen: nur Rolle Geschäftsführung Gruppe, Begründung Pflicht, Auflagen Pflicht bei „unter Auflagen“.
  Der Vorschlag zum Zeitpunkt der Entscheidung wird mitgespeichert (Audit).
- Endgültig erst durch Bestätigung einer zweiten Person (Geschäftsführung oder Beteiligungsmanager, Vier-Augen,
  im Einzelbetrieb abschaltbar, wird vermerkt). Ein neu gesetzter Status muss neu bestätigt werden.
- Sperre bei „empfohlen“/„unter Auflagen“: offene zwingende Maßnahmen (nicht freigegeben) und offene Red Flags
  Klasse 2 (`risiken.sperre`).
