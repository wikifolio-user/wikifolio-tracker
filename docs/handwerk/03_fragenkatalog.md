# 03 – Fragenkatalog

Der vollständige Katalog liegt maschinenlesbar in
[`handwerk/katalog/fragen.csv`](../../handwerk/katalog/fragen.csv)
(Semikolon, UTF-8 mit BOM, direkt in Excel öffnbar). Die Anwendung liest ihn beim
Start ein. Neue Fragen werden **nur dort** ergänzt, nicht im Code.

Umfang: **365 Fragen in 31 Modulen**.

## 3.1 Spalten

| Spalte | Bedeutung |
|---|---|
| `id` | Stabile Kennung (`MODUL-nn`). Wird nie umnummeriert; gestrichene Fragen bleiben mit Vermerk stehen, damit alte Akten lesbar bleiben. |
| `modul` | Fachmodul, entspricht den Abschnitten der Aufgabenstellung |
| `stufe` | Aufnahmestufe (1–10, siehe [07](07_aufnahmeprozess.md)), in der die Frage erstmals gestellt wird |
| `frage` | Fragetext |
| `antworttyp` | siehe 3.2 |
| `optionen` | Auswahlwerte (mit `|` getrennt, weil Werte wie „2,5–5 Mio.“ Kommas enthalten) oder Verweis auf einen Katalog |
| `pflicht_fuer_freigabe` | `S1`…`S10`: Die Frage muss beantwortet **oder** begründet als `unbekannt`/`n.a.` markiert sein, bevor die Stufe freigegeben werden kann. `-` heißt optional. |
| `erwartete_herkunft` | Herkunft, die für die Antwort normalerweise erwartet wird (siehe [02 · Herkunft](02_datenmodell.md)). Weicht die tatsächliche Herkunft ab (z. B. nur Inhaberaussage statt Dokument), sinkt die Datenqualität. |
| `gewerkefilter` | `alle` oder Cluster-Codes (siehe 3.4). Fragen außerhalb des Filters werden nicht angezeigt und zählen nicht zur Pflicht. |
| `kriterium` | Scoring-Kriterium aus [`kriterien.csv`](../../handwerk/katalog/kriterien.csv), in das die Antwort einfließt (leer = nur Dokumentation bzw. Berechnung) |

## 3.2 Antworttypen

| Typ | Erfassung | Hinweis |
|---|---|---|
| `text` | Freitext | Wird **nicht** automatisch interpretiert (keine KI). Fließt nur über Prüfernoten ein. |
| `zahl`, `betrag`, `prozent`, `jahr`, `datum` | Zahl mit Einheit | Deutsches Format; Beträge in €; Prozent 0–100 |
| `janein` | Ja / Nein | |
| `auswahl`, `mehrfach` | Auswahl aus `optionen` | |
| `note05` | Note 0–5 mit **Pflicht-Begründung** | Ankertexte je Kriterium aus `kriterien.csv` |
| `liste` | Tabelle (Zeilen) | Spalten im Fragetext; die Tabellen entsprechen den Entitäten in [02](02_datenmodell.md) |
| `aufgabe` | Aufgabenzeile der Inhabermatrix | ausführend (Inhaber / MA-Kennung / extern), Vertretung (MA-Kennung / keine), dokumentiert (ja/teilweise/nein), Zeitanteil % |
| `matrix` | Bewertungsraster | Prozesse (3.5), Zukunftstreiber, strategischer Beitrag |
| `pruefpunkt` | Rechts-/Steuerprüfpunkt | Status (unauffällig, offen, auffällig, kritisch, n.a.), Beleg, **fachliche Freigabe durch** (Rolle) |

Jede Antwort ist ein Wert-Objekt: Neben dem Wert werden immer Status
(`erfasst` / `unbekannt` / `nicht_anwendbar`), Herkunft, Beleg, Sicherheit,
Erfasser und Zeitpunkt gespeichert. `unbekannt` und `n.a.` brauchen eine Begründung.

## 3.3 Module

| Präfix | Modul | Fragen | Abschnitt der Aufgabe |
|---|---|---|---|
| STA | Stammdaten | 29 | 3 |
| VQ | Vorqualifizierung | 9 | 2, 4 |
| NDA | Vertraulichkeit | 6 | 2, 49 |
| INH | Inhaberabhängigkeit (17 Aufgaben + 17 Zusatzpunkte) | 34 | 6 |
| FUE | Führungsebene | 12 | 7 |
| FIN | Finanzen | 20 | 8 |
| NOR | Normalisierung | 30 | 9 |
| KPI | Handwerkskennzahlen (Rohdaten) | 16 | 10 |
| PER | Personal | 16 | 11 |
| KUL | Kultur | 19 | 12 |
| KUN | Kunden | 11 | 13 |
| AUF | Auftragsbestand | 5 | 14 |
| PRJ | Projekte | 9 | 15 |
| GEW | Gewährleistung/Haftung | 7 | 16 |
| LIE | Lieferanten/Einkauf | 5 | 17 |
| ANL | Anlagen | 7 | 18 |
| IMM | Immobilien/Standort | 7 | 19 |
| WC | Lager/Working Capital | 6 | 20 |
| PRZ | Prozesse | 3 (+ Raster 25 × 8) | 21 |
| IT | Digitalisierung/IT | 8 | 22 |
| RE | Recht/Handwerksrecht | 20 | 23 |
| ST | Steuern | 7 | 24 |
| VER | Versicherungen | 4 | 25 |
| MAR | Markt/Standort | 5 | 26 |
| ZUK | Zukunftsfähigkeit (15 Treiber × 4 Horizonte) | 2 | 27 |
| SYN | Synergien/Strategie | 5 | 31, 32 |
| MOD | Beteiligungsmodell | 4 | 30 |
| BES | Besichtigung Betrieb | 16 | 33 |
| BAU | Besichtigung Baustelle | 9 | 33 |
| INT | Inhaberinterview (26 Pflichtfragen + 2 Ergänzungen) | 28 | 34 |
| MIT | Mitarbeitergespräch Führungskräfte | 6 | 7, 12 |

Die Kennzahlen selbst (Abschnitt 10) werden **nicht abgefragt**, sondern aus den
Rohdaten berechnet ([05](05_berechnungsmodell.md)). Fehlen Rohdaten, bleibt die
Kennzahl `unbekannt`.

## 3.4 Gewerkefilter (Geschäftsmodell-Cluster)

| Code | Cluster | Typische Gewerke |
|---|---|---|
| BH | Bauhaupt, projektorientiert | Maurer/Betonbau, Straßenbau, Tiefbau, Zimmerer, Dachdecker, Stahlbau |
| AB | Ausbau, projektorientiert | Maler, Stuckateur, Trockenbau, Fliesen, Bodenleger, Fenster/Türen, Rollladen |
| TGA | Technische Gebäudeausrüstung, Projekt + Service | Elektro, SHK, Klima, Lüftung, Kälte, PV, Gebäudetechnik |
| WS | Wartung/Service mit Prüfpflichten | Aufzugsbau, Brandschutz, Sicherheitstechnik |
| WF | Werkstatt/Fertigung | Metallbau, Schlosser, Feinwerkmechanik, Tischlerei, Industrieinstandhaltung |
| DL | Wiederkehrende Dienstleistung | Gebäudereinigung, Facility Management, GaLaBau (Pflege) |
| KFZ | Kfz-Werkstatt | Kfz-Technik, Karosserie |
| LM | Lebensmittelhandwerk mit Filialen | Bäcker, Konditor, Fleischer |

Zuordnung aller 37 Gewerke: [04](04_gewerkematrix.md).

## 3.5 Prozessraster (PRZ-01)

25 Prozesse × 8 Dimensionen (Dokumentation, Standardisierung, Effizienz,
Fehleranfälligkeit [invers], Digitalisierung, Verantwortlichkeit, Vertretbarkeit,
Skalierbarkeit), je 0–5. Zusätzlich je Prozess: „nur im Kopf von“ (Kennung).

P-01 Angebot · P-02 Kalkulation · P-03 Auftragsannahme · P-04 Arbeitsvorbereitung ·
P-05 Materialdisposition · P-06 Einkauf · P-07 Lager · P-08 Personaleinsatzplanung ·
P-09 Baustellenkoordination · P-10 Zeiterfassung · P-11 Dokumentation ·
P-12 Qualitätskontrolle · P-13 Abnahme · P-14 Rechnungsstellung · P-15 Mahnwesen ·
P-16 Reklamationsmanagement · P-17 Kundendienst · P-18 Wartung · P-19 Notdienst ·
P-20 Personalgewinnung · P-21 Einarbeitung · P-22 Ausbildung · P-23 Controlling ·
P-24 Liquiditätsplanung · P-25 Berichtswesen

Prozesse, die im Gewerk nicht vorkommen (z. B. Notdienst bei Malern), werden mit
`n.a.` markiert und zählen nicht in den Durchschnitt.

## 3.6 Dynamische Rückfragen (regelbasiert, ohne KI)

Rückfragen entstehen aus **festen Regeln** (Kennung `W-*`, vollständig in
[06](06_scoring.md)). Eine Regel vergleicht zwei oder mehr erfasste Werte; schlägt
sie an, wird eine Rückfrage mit Verweis auf beide Quellen erzeugt und der
betroffenen Stufe als offener Punkt zugeordnet. Freitexte werden **nicht** gelesen.

Beispiele:

| Regel | Auslöser | Rückfrage |
|---|---|---|
| W-01 | INT-25 nennt Nachfolger, aber INH-12 leer oder FUE-04 dieser Person < 3 | „Sie nennen eine Person als Nachfolge. Welche Inhaberaufgaben hat sie bereits nachweislich übernommen?“ |
| W-02 | INT-24 < INH-10 | „Die zugesagte Übergangsphase (INH-10) ist länger als die gewünschte Mitarbeitsdauer (INT-24). Welcher Wert gilt?“ |
| W-03 | INH-13 ≤ 10 %, aber ≥ 3 Top-10-Kunden als „inhabergebunden“ | „Der inhabergebundene Umsatzanteil wirkt zu niedrig. Bitte für die Top-10-Kunden einzeln bestätigen.“ |
| W-04 | Aufgabenmatrix: ≥ 12 von 17 Aufgaben „nur Inhaber“, aber INT-26 nicht ausgefüllt | „Was passiert konkret in Woche 1, wenn Sie ausfallen? Wer zeichnet, wer bestellt, wer stellt Rechnungen?“ |
| W-05 | INT-12 leer, aber Ø Fahrzeugalter > Gewerkeschwelle oder BES-13 nicht leer | „Bei der Besichtigung wurde Investitionsbedarf festgestellt. Welche Investitionen wurden aufgeschoben?“ |
| W-06 | INT-14 leer, aber FIN-16 oder NOR-11 enthalten Einmaleffekte | „Laut Unterlagen gab es Einmaleffekte. Welche Umsätze sind nicht wiederholbar?“ |
| W-07 | INT-15 leer und KPI-06 unbekannt | „Bitte ein reales Angebot mit Kalkulation vorlegen.“ |
| W-08 | INT-27 = „nein“ und Bargeldquote laut BWA auffällig hoch bzw. Materialquote untypisch | Prüfhinweis an Steuerprüfung, **keine** Frage an den Inhaber (Formulierung durch Fachmann) |

Rückfragen an den Inhaber werden in den Fragebogen-Export übernommen.
Prüfhinweise an Fachleute (Recht, Steuern) gehen **nicht** in den Export.

## 3.7 Fragebogen-Export für den Inhaber

Weil der Inhaber keinen eigenen Zugang hat, erzeugt die Anwendung je Stufe einen
Excel-Fragebogen (eine Zeile je Frage, Spalten für Antwort, Beleg, Bemerkung)
und eine PDF-Druckfassung. Regeln:

- Enthalten sind nur Fragen mit erwarteter Herkunft `dokument` oder
  `aussage_inhaber` sowie offene Rückfragen an den Inhaber.
- **Nie** enthalten sind Noten, Prüfereinschätzungen, Scores, Bewertungen,
  Red Flags, interne Notizen oder Prüfhinweise.
- Beim Re-Import wird jede Antwort mit Herkunft `aussage_inhaber` bzw.
  `dokument` (nur wenn ein Beleg verknüpft wird) gespeichert und
  muss vom Prüfer übernommen werden. Bereits erfasste Werte werden nicht still
  überschrieben; Abweichungen erscheinen als Konflikt.

## 3.8 Schutz personenbezogener Daten in den Fragen

- Mitarbeiter werden nur mit Kennung (`MA-01` …) und **Altersband** erfasst,
  nicht mit Namen oder Geburtsdatum.
- Krankenquoten nur aggregiert, keine Einzeldaten.
- Gesundheitliche Gründe des Inhabers nur, wenn er sie freiwillig nennt.
- Mitarbeitergespräche nur mit Einverständnis; die Auswertung ist anonymisiert
  (keine Zuordnung von Aussagen zu Kennungen im Bericht).
