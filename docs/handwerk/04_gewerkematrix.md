# 04 – Gewerkespezifische Bewertungsmatrix

Daten: [`handwerk/katalog/gewerke.csv`](../../handwerk/katalog/gewerke.csv)
(37 Gewerke). Für jedes Gewerk enthält die Datei die Cluster-Zuordnung, einen
**Vorschlag** zur Zuordnung nach Handwerksordnung, Kennzahlen-Schwerpunkte,
das Risikoprofil und die Prüfanforderungen.

> **Fachlich zu bestätigen:** Die Spalte `hwo_zuordnung_vorschlag` ist aus
> allgemeinem Wissen zusammengestellt und **nicht** gegen die aktuelle Fassung
> der Anlagen A/B der Handwerksordnung geprüft. Sie wird in der Anwendung als
> „Vorschlag“ angezeigt. Maßgeblich ist der Eintrag in der Handwerksrolle
> (Prüfpunkt RE-03) und die Freigabe durch eine fachkundige Person.

## 4.1 Warum Cluster

Die Aufgabe verlangt, dass z. B. ein projektorientierter Bauhauptbetrieb anders
bewertet wird als ein wartungsorientierter SHK-Betrieb. Die Unterschiede liegen
vor allem im **Geschäftsmodell**, weniger im Gewerk selbst. Darum wirkt die
Gewerkespezifik in drei Ebenen:

1. **Cluster** (8 Geschäftsmodelle, siehe [03 · 3.4](03_fragenkatalog.md))
   bestimmen Gewichtsfaktoren, Schwellen und welche Fragen erscheinen.
2. **Gewerk** ergänzt Kennzahlen-Schwerpunkte, Risiken und Prüfpunkte.
3. **Umsatzmix** (STA-13): Ein Betrieb mit z. B. 60 % Wartung und 40 % Projekt
   bekommt die Gewichtsfaktoren **anteilig gemischt** aus den Clustern.

## 4.2 Gewichtsfaktoren je Cluster

Basisgewichte der 14 Bereiche siehe [06](06_scoring.md). Der Faktor wird
multipliziert, danach werden alle Gewichte wieder auf 100 normiert. Alle Werte
sind **Vorgaben, konfigurierbar im Verbundprofil, ohne Branchenquelle**.

| Bereich | BH | AB | TGA | WS | WF | DL | KFZ | LM |
|---|---|---|---|---|---|---|---|---|
| ERT Ertragskraft | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| LIQ Finanzen/Liquidität | 1,2 | 1,0 | 1,0 | 0,9 | 1,0 | 0,9 | 1,0 | 1,0 |
| INH Inhaberabhängigkeit | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 0,9 | 1,0 | 1,0 |
| MIT Mitarbeiter | 1,0 | 1,1 | 1,1 | 1,1 | 1,0 | 1,2 | 1,0 | 1,2 |
| FUE Führung | 1,1 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| KUN Kunden | 0,9 | 1,0 | 1,0 | 1,2 | 1,1 | 1,2 | 1,0 | 0,8 |
| AUF Auftragsqualität | 1,4 | 1,1 | 1,0 | 0,7 | 1,0 | 0,7 | 0,6 | 0,4 |
| PRZ Prozesse | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| ANL Anlagen/Fahrzeuge | 1,2 | 0,8 | 1,0 | 0,9 | 1,4 | 0,8 | 1,3 | 1,3 |
| REC Recht/Haftung | 1,2 | 1,0 | 1,0 | 1,2 | 1,0 | 1,0 | 1,0 | 1,1 |
| MAR Markt | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| KUL Kultur | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| STR Strategie | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |
| PRE Preis | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 |

## 4.3 Clusterabhängige Schwellen (Auszug, konfigurierbar)

| Kennzahl | BH | AB | TGA | WS | WF | DL | KFZ | LM | Quelle |
|---|---|---|---|---|---|---|---|---|---|
| Wiederkehrender Umsatz für Note 5 | ≥ 20 % | ≥ 25 % | ≥ 40 % | ≥ 60 % | ≥ 25 % | ≥ 70 % | ≥ 40 % | n. a. | Vorgabe, keine Branchenquelle |
| Auftragsreichweite für Note 5 (Monate) | ≥ 6 | ≥ 4 | ≥ 4 | ≥ 2 | ≥ 3 | ≥ 2 | n. a. | n. a. | Vorgabe |
| Ø Fahrzeugalter, ab dem Investitionsstau vermutet wird (Jahre) | 8 | 8 | 8 | 8 | 8 | 7 | 8 | 8 | Vorgabe |
| Projekt-DD Wesentlichkeit (Auftragswert in % Jahresumsatz) | 3 % | 5 % | 5 % | 10 % | 5 % | 10 % | n. a. | n. a. | Vorgabe |
| Festpreis > 6 Monate ohne Preisgleitung: Warnschwelle (% Auftragsbestand) | 30 % | 40 % | 40 % | 50 % | 40 % | 50 % | n. a. | n. a. | Vorgabe |

**Branchenbenchmarks** (z. B. übliche Rohertrags- oder Personalquoten) sind
**nicht** hinterlegt. Kriterien, die einen Benchmark brauchen (z. B. ERT-04
Rohertrag), bleiben `unbekannt`, bis im Verbundprofil Vergleichsdaten **mit
Quelle** erfasst sind (Grundsatz „Nichts erfinden“).

## 4.4 Clusterspezifische Prüfschwerpunkte

| Cluster | Was besonders geprüft wird | Typische K.-o.-Risiken |
|---|---|---|
| BH | Projekt-DD, Nachträge, Vertragsstrafen, Bürgschaften, Witterung, Gerätepark, SOKA-BAU, Unfallgeschehen | Verlustprojekt > 10 % Umsatz, Bürgschaftslinie gekündigt |
| AB | Subunternehmer, Scheinselbstständigkeit, Abdichtungs-/Feuchteschäden, Preisdruck GU | Systematische Subunternehmerkonstruktion |
| TGA | Wartungsbestand und Kündigungen, Installateurverzeichnis, Förderabhängigkeit, Qualifikation an Person | Konzession nur über ausscheidenden Inhaber |
| WS | Wartungsvertragsbestand, Zertifizierungen, Haftung, Ersatzteilzugang | Zertifizierung nicht übertragbar |
| WF | Maschinenpark, Auslastung, Kundenkonzentration Industrie, Know-how an Person | Größter Kunde > 35 % ohne Vertrag |
| DL | Objektverträge, Indexklauseln, Lohnkosten, Fluktuation, Tarif | Verträge ohne Preisanpassung bei steigendem Mindestlohn |
| KFZ | Herstellerbindung, E-Mobilität, Umweltauflagen, Werkstattdurchlauf | Händler-/Servicevertrag kündbar bei Eigentümerwechsel |
| LM | Filialen, Mietverträge, Hygiene, Energie, Personal Verkauf | Behördliche Beanstandung offen |

## 4.5 Gewerkespezifische Kennzahlen

Die Kennzahlen je Gewerk (Spalte `kennzahlen_schwerpunkt`) werden im Dashboard
hervorgehoben. Ihre Berechnung ist in [05 · 5.2](05_berechnungsmodell.md)
definiert. Die Spalte ändert **keine** Formeln, sondern nur die Auswahl und
Reihenfolge der angezeigten Kennzahlen.

## 4.6 Erweiterung

Neues Gewerk: Zeile in `gewerke.csv` mit Cluster ergänzen. Neue Kennzahl oder
neues Kriterium: in `kriterien.csv` ergänzen **und** eine getestete
Berechnungsfunktion im Code anlegen; ohne Funktion wird das Kriterium als
„noch nicht umgesetzt“ angezeigt und nicht gewertet.
