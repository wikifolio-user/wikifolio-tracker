# 08 – Benutzeroberfläche

Die Handwerksbewertung wird als neue Ansicht **„🔧 Handwerksbewertung“** in das
bestehende Finanzdashboard (Streamlit, `app.py`) eingebaut. Sie steht in der
Navigationsgruppe „Geschäftsideen“ neben „📑 Bilanzauswertung“ und ist wie diese
nur für Admins oder per Freigabe sichtbar (`login.darf`).

## 8.1 Grundaufbau

```
┌ Kopfzeile: Akte öffnen (Datei + Passwort) · Neue Akte · Speichern (Download) · Verbundprofil ┐
│ Hinweisleiste: DEMO-AKTE / nicht gespeicherte Änderungen / AWH-Parameter nicht verifiziert  │
├ Seitennavigation (17 Bereiche) ┬ Arbeitsbereich ─────────────────────────────────────────────┤
│ 0  Übersicht (Dashboard)       │ Kopf: Betrieb · Gewerk · Stufe · Score/Bandbreite ·          │
│ 1  Stammdaten & Stufen         │       Datenqualität · Entscheidungsstatus                    │
│ 2  Unterlagen                  │                                                              │
│ 3  Finanzen & Normalisierung   │ Inhalt des Bereichs (Tabs je Modul)                          │
│ 4  Inhaber & Führung           │                                                              │
│ 5  Personal & Kultur           │                                                              │
│ 6  Kunden & Aufträge           │                                                              │
│ 7  Projekte & Gewährleistung   │                                                              │
│ 8  Anlagen, Immobilien, Lager  │                                                              │
│ 9  Prozesse & IT               │                                                              │
│ 10 Recht, Steuern, Versicherung│                                                              │
│ 11 Markt & Zukunft             │                                                              │
│ 12 Besichtigung & Interviews   │                                                              │
│ 13 Bewertung & Kapitalbedarf   │                                                              │
│ 14 Synergien, Modelle, Szenarien│                                                             │
│ 15 Risiken & Scoring           │                                                              │
│ 16 Entscheidung, Maßnahmen,    │                                                              │
│    Integration, Monitoring     │                                                              │
│ ── Verbund: Vergleich · Holding-Dashboard                                                     │
└────────────────────────────────┴──────────────────────────────────────────────────────────────┘
```

Auf dem Handy wird die Seitennavigation zu einem Auswahlfeld oben; Tabellen
werden zu Karten. Mindestbreite 360 px, keine waagrechte Seitenscroll.

## 8.2 Gestaltungsregeln

- **Herkunft immer sichtbar**: Jeder Wert hat ein kleines Herkunftszeichen
  (📄 Dokument · 🗣 Inhaber · 👥 Mitarbeiter · 👁 Prüferbeobachtung ·
  ✍ Prüfereinschätzung · ∑ berechnet · ≈ Annahme · ↗ Prognose · ⚠ Verdacht).
  Hover/Tippen zeigt Beleg, Erfasser, Datum.
- **Unbekannt ≠ 0**: Unbekannte Werte werden grau mit „unbekannt“ angezeigt,
  nie als 0 oder Strich. n.a. wird als „n. a.“ mit Begründung gezeigt.
- **Ampeln** nur, wo eine Schwelle hinterlegt ist; daneben steht die Schwelle
  und ihre Quelle („Vorgabe, ohne Branchenquelle“).
- **Verdacht** wird gestrichelt umrandet und mit „Verdacht, ungeprüft“
  beschriftet, nie in der Farbe bestätigter Befunde.
- **Nicht umgesetzt / Demo**: Funktionen, die es noch nicht gibt, erscheinen als
  graue Karte „In Etappe n geplant“ ohne Bedienelemente. Demo-Akten tragen ein
  festes Band „DEMO-DATEN – nicht real“ auf jeder Seite und in jedem Export.
- Bestehende Bausteine werden wiederverwendet: Board-Kacheln und Korridor
  (Football-Field) aus `bilanz_board.py`/`bilanz_ui.py`, PDF-Grundgerüst aus
  `bilanz_pdf.py`, Speicherleiste für „ungesicherte Änderungen“.

## 8.3 Wichtige Ansichten

**Übersicht (Unternehmensdashboard, Abschnitt 44)**: Kopfkacheln (Score mit
Bandbreite, Klassifizierung, Datenqualität, Inhaberindex, EK-Wert-Spanne,
Grenzpreis, Kapitalbedarf-Spitze, offene Klasse-1/2-Flags); darunter
Bereichsprofil (14 Balken mit Abdeckung), Stufenfortschritt 1–10, Top-Risiken,
offene Pflichtpunkte, nächste Maßnahmen. Existenzbedrohende Risiken stehen
**über** dem Score.

**Stammdaten & Stufen**: Stufenleiste mit Status je Stufe; Klick zeigt
Pflichtfelder (offen/erledigt), Freigabekriterien, Freigabeknopf (nur für die
berechtigte Rolle), Verlauf.

**Fragebogen-Seiten**: Fragen aus `fragen.csv`, gefiltert nach Gewerk und Stufe;
je Frage Antwortfeld passend zum Typ, Herkunft-Auswahl, Beleg-Verknüpfung,
Buttons „unbekannt“ / „n. a.“ (Begründung Pflicht). Oben: Fortschritt der
Pflichtfragen dieser Stufe. Offene Rückfragen (W-Regeln) erscheinen direkt an der
Frage.

**Unterlagen**: Tabelle der Unterlagen aus `dokumente.csv` (gefiltert), Status
als Auswahl, Frist, Upload, Verknüpfung zu Kriterien. Filter „überfällig“,
„auffällig“.

**Finanzen & Normalisierung**: Import (bestehender Importer der
Bilanzauswertung), Mehrjahrestabelle, Kennzahlen (05 · 5.2), Bereinigungsliste
mit Stufe und Ziel, **Wasserfall E1 → E6**.

**Inhaber & Führung**: Aufgabenmatrix 17 × (ausführend, Vertretung, dokumentiert,
Zeitanteil) als editierbare Tabelle; Index-Tacho mit Komponenten;
Ausfallsimulation als Zeitstrahl (1 Woche … dauerhaft) mit Lücken je Dauer;
Führungsrollen und Bedarf mit Kosten.

**Bewertung & Kapitalbedarf**: Verfahren nebeneinander (niedrig/mittel/hoch) als
Korridor; Brücke EV → EK-Wert als Wasserfall; Grenzpreis gegen Kaufpreisvorstellung;
Kapitalbedarf 36 Monate als Fläche (kumuliert) je Szenario.

**Szenarien**: Szenarioauswahl, Schock-Regler, Ergebnistabelle; Belastungsgrenzen
als Liste („hält Umsatzrückgang bis −x % aus“).

**Risiken & Scoring**: Red Flags nach Klasse, Risikoregister (Matrix
Wahrscheinlichkeit × Auswirkung), Kriterientabelle mit Note, Status, Herkunft,
Begründung, Übersteuerung; Teilscores; Datenqualität mit den größten Lücken
(„diese 5 Unterlagen heben die Datenqualität am meisten“).

**Entscheidung**: Vorschlag mit Begründungskette (welche Regel hat gegriffen),
Eingabe Status + Begründung, Freigaben; Maßnahmenplan; Integrationsplan;
Monitoring.

**Verbund**: Vergleich mehrerer geöffneter Akten (Rangliste mit Datenqualität
und Stichtag; Abschnitt 43) und Holding-Dashboard (Abschnitt 45). Weil Akten
einzeln verschlüsselt sind, werden für den Vergleich mehrere Akten in derselben
Sitzung geöffnet; gespeichert wird nur eine Vergleichs-Momentaufnahme ohne
Detaildaten.

## 8.4 Exporte

| Export | Inhalt | Empfänger |
|---|---|---|
| Fragebogen Excel/PDF | nur Inhaber-Fragen und Rückfragen (03 · 3.7) | Inhaber |
| Unterlagen-Anforderung PDF | Liste mit Fristen | Inhaber |
| Abschlussbericht PDF | 40 Kapitel (Abschnitt 49) | intern |
| Abschlussbericht Excel | alle Tabellen, Formeln als Werte mit Formeltext | intern |
| Managementpräsentation | PDF im Folienformat 16:9 (kein PowerPoint-Export in Etappe 5; ggf. später) | intern |

Interne Exporte tragen auf jeder Seite „Vertraulich – intern“ und den Stichtag.
Der Inhaber-Export wird gegen eine Positivliste von Feldern gebaut (nicht gegen
eine Sperrliste), damit neue interne Felder nie versehentlich nach außen gehen.

**Umsetzung Etappe 5d** (Bereich „Abschlussbericht & Verbund“):

- Abschlussbericht: Die 40 Kapiteltitel sind ein Vorschlag dieser Anwendung (die Vorgabe nennt
  nur die Zahl). Jedes Kapitel enthält nur erfasste Antworten bzw. deterministisch berechnete
  Werte; fehlt etwas, steht dort ausdrücklich „nicht erfasst“ bzw. der Grund. Kapitel 35–38
  (Bewertung, Kapitalbedarf/Grenzpreis, Szenarien, Wertsteigerung/Rendite) enthalten Beträge nur
  mit entsperrtem Bewertungsteil und nur für GF, Beteiligungsmanager und Finanzanalyst.
- Excel: ein Blatt je Kapitel, Werte wie im PDF; Formeln stehen als Definition (Spalte bei den
  Kennzahlen), nicht als lebende Excel-Formel.
- Präsentation: PDF 16:9 mit acht Kernkapiteln (2, 3, 10, 12, 33, 34, 36, 39).
- Die Dateien sind nicht verschlüsselt; der Hinweis steht an den Download-Knöpfen.
- Vergleich: Akten werden einzeln mit Passwort geöffnet, in der Sitzung bleibt nur die
  Momentaufnahme (`handwerk/verbund.py`). Rang nach Gesamtscore; Hinweise bei nicht
  abschließender Bewertung, Stichtag älter als 12 Monate (Vorgabe ohne Quelle,
  `gueltigkeit_monate` im Verbundprofil) und Demo-Daten. Der Rang ist keine Entscheidung.
- Holding-Dashboard: Pipeline je Stufe, aufgenommene Betriebe (Stufen 1–8 freigegeben) mit
  einfachen Summen – Innenumsätze werden nicht erfasst und nicht herausgerechnet –,
  Kapitalbedarf der Pipeline gegen `invest_max`, Synergien geplant/realisiert,
  Integrationskapazität.
