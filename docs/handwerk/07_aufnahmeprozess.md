# 07 – Digitaler Aufnahmeprozess

Zehn Stufen laut Aufgabe. Jede Stufe hat einen **Bearbeitungsstatus**,
**Verantwortliche**, **Pflichtfelder** (Fragen mit `pflicht_fuer_freigabe = Sn`
in `fragen.csv` plus die hier genannten Objekte) und **Freigabekriterien**.

## 7.1 Status einer Stufe

`offen` → `in_bearbeitung` → `zur_freigabe` → `freigegeben`, dazu
`zurueckgestellt` (Akte ruht) und `abgebrochen` (Prüfung beendet; Akte bleibt
lesbar). Eine Zurückweisung setzt die Stufe mit Begründung auf
`in_bearbeitung` zurück (Werte wie in [02](02_datenmodell.md)).

- „zur Freigabe“ ist nur möglich, wenn alle Pflichtfelder erfasst **oder**
  begründet als `unbekannt`/`n.a.` markiert sind.
- Freigeben darf nur die genannte Freigaberolle, und nicht dieselbe Person,
  die die Stufe eingereicht hat (Vier-Augen-Prinzip; im Einzelbetrieb
  abschaltbar, die Abschaltung wird im Bericht vermerkt).
- Eine spätere Stufe kann schon bearbeitet werden. Freigegeben werden kann sie
  erst, wenn die vorherige Stufe freigegeben ist.
- Wird nach der Freigabe ein Pflichtwert geändert, fällt die Stufe auf
  „in Bearbeitung“ zurück (Audit-Eintrag).

## 7.2 Die Stufen

| # | Stufe | Verantwortlich (Rolle) | Freigabe | Pflichtfelder | Freigabekriterien |
|---|---|---|---|---|---|
| 1 | Erstkontakt und Unternehmensanlage | Beteiligungsmanager | Beteiligungsmanager | S1 (22 Fragen) | Stammdaten vollständig; Interessenkonflikt geprüft (STA-29) |
| 2 | Automatische Vorqualifizierung | Beteiligungsmanager | Geschäftsführung Gruppe | S2; Abgleich Zielprofil; vorläufiger Score | Kein K.-o. aus dem Zielprofil **oder** bewusste Ausnahme mit Begründung; vorläufiger Score dokumentiert (ausdrücklich „vorläufig“) |
| 3 | Vertraulichkeit und Datenanforderung | Beteiligungsmanager | Beteiligungsmanager | S3; NDA unterzeichnet; Anforderungsliste versendet; Zweck der Datenverarbeitung dokumentiert | NDA beidseitig unterzeichnet; Fristen gesetzt |
| 4 | Detaillierte Unternehmensprüfung | Unternehmensprüfer, Finanzanalyst, Steuerberater, Technischer Prüfer, Personalverantwortlicher | Unternehmensprüfer (Gesamt) + Fachfreigaben je Modul | S4 (96 Fragen); Pflichtdokumente ab Stufe 4 im Status geprüft/auffällig/nicht verfügbar | Jedes Modul fachlich freigegeben; alle Red Flags klassifiziert; Rechts-/Steuer-Prüfpunkte mit Fachfreigabe |
| 5 | Besichtigung und Interviews | Unternehmensprüfer, Technischer Prüfer | Unternehmensprüfer | S5; Besichtigungsprotokoll; ggf. ≥ 1 Baustellenbogen (BH/AB/TGA); Inhaberinterview | Protokoll unterschrieben (Name + Datum); Rückfragen aus W-Regeln beantwortet oder offen dokumentiert |
| 6 | Unternehmensbewertung | Finanzanalyst | Beteiligungsmanager + Finanzanalyst (zwei Personen) | S6; Überleitung E1–E6; ≥ 2 Bewertungsverfahren; Szenarien; Kapitalbedarf; Grenzpreis | Jede Bereinigung belegt; keine Doppelzählung (Prüfung 05 · 5.3); AWH-Parameter verifiziert **oder** als nicht verifiziert gekennzeichnet |
| 7 | Aufnahmeentscheidung | Geschäftsführung Gruppe | Geschäftsführung Gruppe | Entscheidungsvorlage; Score; Klassifizierung; Status mit Begründung | Entscheidung durch berechtigte Person(en) mit Begründung; Sperren aus 06 · 6.8 beachtet |
| 8 | Vertragsgestaltung und Umsetzung | Beteiligungsmanager | Geschäftsführung Gruppe | S8; Bedingungen; Auflagen; Kaufpreismechanik; Garantien; zwingende Maßnahmen erledigt | Alle Klasse-2-Maßnahmen mit Nachweis erledigt; Verträge durch Fachleute freigegeben (außerhalb der Anwendung, Vermerk mit Datum) |
| 9 | Integration | Integrationsmanager | Geschäftsführung Gruppe | Integrationsplan Tag 1 / 30 / 100 Tage / 12 Monate; Zentralisierungsentscheidungen | Tag-1-Checkliste vollständig; Verantwortliche je Schritt |
| 10 | Laufende Bewertung | Beteiligungsmanager, Finanzanalyst | Geschäftsführung Gruppe (jährlich) | Monatswerte Monitoring; Abweichungen Plan/Ist | Jahresreview; Frühwarnungen bearbeitet |

**Umsetzung Stufe 5 (Etappe 2b):** Freigabe erst, wenn alle Pflichtfragen S5 (ohne BAU-*) erledigt sind, das
Besichtigungsprotokoll Betrieb mit Name und Datum unterschrieben ist, bei Bau-, Ausbau- und TGA-Gewerken mindestens
ein vollständiger und unterschriebener Baustellenbogen vorliegt (BAU-Fragen werden je Bogen beantwortet) und jeder
dokumentierte Mangel mit Priorität „hoch“ eine Kostenschätzung hat. Dokumentierte Mängel brauchen ein Foto oder einen
Beleg; subjektive Eindrücke werden getrennt geführt.

**Umsetzung Stufe 6 (Etappe 3b):** Freigabe erst, wenn alle Pflichtfragen S6 erledigt sind, der Bewertungsteil
berechnet ist (Status im Prüfteil, ohne Beträge), mindestens zwei Bewertungsverfahren ein Ergebnis haben, der
Kapitalbedarf mit mindestens einer Kaufpreiszahlung erfasst ist, ein Grenzpreis vorliegt und die Bereinigungen keine
Doppelzählung enthalten. Die AWH-Struktur trägt den Hinweis „nicht verifiziert“, bis sie mit Quelle bestätigt ist.
Szenarien sind erst ab Etappe 4 Kriterium. Freigabe durch Beteiligungsmanager und Finanzanalyst im
Vier-Augen-Prinzip (einreichende und freigebende Person verschieden).

**Umsetzung Stufen 7 und 8 (Etappe 5b):** Stufe 7 ist freigabefähig, wenn ein Entscheidungsstatus gesetzt und von
einer zweiten Person bestätigt ist (endgültig) und keine Sperre aus 06 · 6.8 besteht. Stufe 8 setzt eine endgültige
Aufnahmeempfehlung voraus („empfohlen“ oder „unter Auflagen“), alle Pflichtfragen S8 (Kaufpreismechanik, Garantien,
Wettbewerbsverbot), keine offene zwingende Maßnahme oder Klasse-2-Red-Flag und einen Vermerk über die fachliche
Vertragsfreigabe mit Datum (die Verträge selbst entstehen außerhalb der Anwendung).

**Umsetzung Stufe 9 (Etappe 5c):** Checklisten Tag 1 / 30 Tage / 100 Tage / 12 Monate (Vorschlag dieser Anwendung,
6–8 Punkte je Phase, im Verbundprofil änderbar; die Akte behält ihre Liste ab dem ersten Eintrag) mit Verantwortlichem,
Frist, Status (offen, in Arbeit, erledigt, entfällt) und Nachweis („erledigt“ braucht einen Nachweis, „entfällt“ eine
Begründung). Je Prozess P-01 … P-25 „zentralisieren“ oder „bewusst eigenständig“ mit Begründung. Freigabe, wenn die
Tag-1-Checkliste erledigt ist, jeder Punkt einen Verantwortlichen hat (außer „entfällt“) und jeder Prozess festgelegt ist.

**Umsetzung Stufe 10 (Etappe 6, `handwerk/monitoring.py`):** 16 Monatskennzahlen (Vorschlag dieser Anwendung): Umsatz,
Material-, Personalaufwand, sonstige Kosten, Ergebnis (EBIT), liquide Mittel, Kontokorrent-Inanspruchnahme, Forderungen,
Verbindlichkeiten L+L, Auftragsbestand, Auftragseingang, Mitarbeitende, Abgänge, Krankenquote,
Reklamationen/Gewährleistungsfälle, realisierte Synergien – je Monat Ist und Plan, manuell erfasst (keine Schnittstelle).
Ohne Plan kein Plan-Ist-Alarm, nur der Vorjahresvergleich. Frühwarnregeln (Schwellen ohne Branchenquelle, im
Verbundprofil unter „Monitoring: Frühwarnschwellen“ änderbar):

| Regel | Bedingung | Stufe |
|---|---|---|
| M-01 | liquide Mittel < 1 × Monatskosten (Material + Personal + Sonstige des Monats) | rot |
| M-02 | Umsatz kumuliert im Kalenderjahr > 15 % unter Plan (> 25 % rot) | gelb/rot |
| M-03 | Ergebnis 3 Monate in Folge negativ | rot |
| M-04 | Auftragsbestand < 2 × Ø-Monatsumsatz (bis zu 3 Monate) | gelb |
| M-05 | Personalaufwand kumuliert > 15 % über Plan | gelb |
| M-06 | Synergien kumuliert > 25 % unter Plan | gelb |

Kumuliert wird nur über Monate mit Ist und Plan. Fehlen Werte, ist die Regel „nicht prüfbar“ (kein Alarm, Hinweis in
der Oberfläche). Eine Warnung wird mit Begründung bzw. Maßnahme als bearbeitet markiert. Nachprüfung der
Aufnahmeentscheidung: fällig 12 Monate nach der Aufnahme (Freigabe Stufe 8) bzw. nach der letzten bestätigten
Nachprüfung und sofort, wenn eine rote Warnung seit 3 Monaten unbearbeitet ist. Ergebnis (Entscheidung bestätigt /
Maßnahmen erforderlich / Neubewertung erforderlich) setzt die Geschäftsführung mit Begründung, eine zweite Person
(GF/BM) bestätigt. Die Aufnahmeentscheidung selbst ändert die Nachprüfung nicht. Freigabe Stufe 10 (Jahresreview):
Monatswerte erfasst, keine unbearbeitete rote Warnung, bestätigte und nicht fällige Nachprüfung. Neue Monatswerte setzen
eine erteilte Freigabe nicht zurück (laufende Stufe), eine neue Nachprüfung schon.

## 7.3 Zielprofil und Vorqualifizierung (Stufe 2)

Das Zielprofil liegt in der Verbundprofil-Datei (siehe [02](02_datenmodell.md)).
Alle Grenzwerte sind einstellbar: Gewerke (Kern / ergänzend / ausgeschlossen),
Zielregionen und maximale Entfernung, Umsatz- und Mitarbeiterspanne,
Mindest-EBIT-Marge, maximale Verschuldung (Netto/EBITDA), bevorzugte
Beteiligungsformen, maximales Investitionsvolumen, erforderliche Führungsebene,
gewünschte Kundenstruktur, Kompetenzen, Wachstumsziele, Integrationskapazität
(Personentage je Jahr), Risikobereitschaft (konservativ/ausgewogen/offensiv:
verschiebt Schwellen um eine Note), Mindestanforderungen Kultur und
Digitalisierung, Ausschlusskriterien.

Der **vorläufige Score** in Stufe 2 nutzt nur Kriterien, die schon ableitbar sind
(STR-01/02, ERT-01 aus Abschluss, LIQ-01/02). Er wird mit seiner Abdeckung
angezeigt und ist **nie** Grundlage einer Entscheidung.

**Profil-Kategorien** (Mehrfachzuordnung möglich, regelbasiert, laut Aufgabe):

| Kategorie | Regel (Vorgabe) |
|---|---|
| Wirtschaftlich attraktiv | Teilscore Wirtschaftlichkeit ≥ 70 |
| Strategisch passend | Strategischer Fit ≥ 70 |
| Integrationsfähig | Integrationsfähigkeit ≥ 60 und keine R-21 |
| Sanierungsbedürftig | R-01 oder R-20 bestätigt oder ERT-01 ≤ 1 |
| Besonderes Entwicklungspotenzial | Wertsteigerung (E6 − E4) ≥ 30 % von E4 bei Wahrscheinlichkeit ≥ 50 % |
| Für den Verbund ungeeignet | K.-o. aus Zielprofil oder bestätigte Klasse 1 |

## 7.4 Dokumentenmanagement

Katalog: [`handwerk/katalog/dokumente.csv`](../../handwerk/katalog/dokumente.csv),
85 Unterlagen in 5 Kategorien. Je Unterlage: ab welcher Stufe sie angefordert
wird, Relevanz (alle / Cluster / Rechtsform / bilanzierend), betroffene
Kriterien, Personenbezug.

Status laut Aufgabe (10): Nicht angefordert · Angefordert · Eingegangen ·
Unvollständig · In Prüfung · Geprüft · Auffällig · Veraltet · Nicht verfügbar ·
Nicht erforderlich.

**Wirkung auf die Bewertungssicherheit**: Ist eine Unterlage nicht „Geprüft“,
wird die Herkunft aller daraus abgeleiteten Werte höchstens als
`aussage_inhaber` gezählt (q = 0,4 statt 1,0 in 06 · 6.6). „Nicht verfügbar“
setzt die betroffenen Kriterien auf `unbekannt`, sofern keine andere Quelle
vorliegt. „Auffällig“ erzeugt automatisch eine Risikoposition (Klasse durch Prüfer).
„Veraltet“ (Vorgabe: Stand > 12 Monate bzw. BWA > 3 Monate) wirkt wie „Unvollständig“.

**Dateien**: Hochgeladene Dokumente werden **in der verschlüsselten Akte**
gespeichert (Größenbudget beachten, NF-10). Eine automatische Dokumenterkennung
gibt es nur für Formate, die bereits importiert werden können
(Jahresabschluss-PDF, Excel/CSV, DATEV-Summen- und Saldenliste aus dem Modul
Bilanzauswertung). Für alle anderen Unterlagen ordnet der Prüfer die Kategorie
manuell zu; die Anwendung **behauptet keine** Erkennung, die sie nicht hat.

**Fristen**: Je Anforderung ein Fälligkeitsdatum; überfällige Unterlagen
erscheinen in der Aufgabenliste der verantwortlichen Rolle.

## 7.5 Maßnahmen, Integration, Monitoring (Stufen 7–10)

- **Maßnahmenplan** (Abschnitt 40): automatisch aus Red Flags Klasse 2–4,
  offenen Pflichtpunkten und Szenarien erzeugt; je Maßnahme Priorität,
  Verantwortlicher, Frist, Kosten, Abhängigkeiten, erwartete Auswirkung,
  Freigabestatus, erforderlicher Nachweis. Vorlagen für die 15 Beispiele der
  Aufgabe sind hinterlegt.
- **Integrationsplan** (Abschnitt 41): Checklisten-Vorlagen für Tag 1, 30 Tage,
  100 Tage, 12 Monate mit den Punkten der Aufgabe. Je Prozess wird festgelegt:
  „zentralisieren“ oder „bewusst eigenständig“ (mit Begründung).
- **Monitoring** (Stufe 10): monatliche Erfassung von Umsatz, Ergebnis,
  Liquidität, Auftragsbestand, Personal und Synergien gegen den Plan;
  Frühwarnregeln (z. B. Liquidität < 1 Monatskosten, Abweichung Umsatz > 15 %).

**Umgesetzt in Etappe 3c:** Die Freigabe von Stufe 4 setzt zusätzlich voraus, dass jede ausgelöste Red Flag
R-01 … R-23 im Register klassifiziert ist (Klasse, Status, Begründung; Bereich „Risiken & Scoring“).

**Umgesetzt in Etappe 4a:** Für Stufe 4 müssen außerdem alle Pflicht-Prüfpunkte (S4) klassifiziert, nicht offen und
fachlich freigegeben sein (Recht: Rolle Rechtsberatung, Steuern: Steuerberater, Vier-Augen-Prinzip). Jeder weitere
klassifizierte Prüfpunkt ohne spätere Pflichtstufe braucht ebenfalls die Fachfreigabe.
