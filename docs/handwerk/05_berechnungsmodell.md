# 05 – Berechnungsmodell

Alle Berechnungen sind reine, deterministische Funktionen ohne Netzwerk und ohne
Zufall. Jede Funktion bekommt Wert-Objekte und gibt ein Ergebnis-Objekt zurück:
`wert`, `status` (`berechnet` / `unbekannt`), `fehlende_eingaben`, `formel`
(Klartext für den Bericht) und `herkunft = berechnet`. Fehlt eine Eingabe, wird
**nicht** mit 0 gerechnet, sondern das Ergebnis ist `unbekannt`. Davon gibt es
eine Ausnahme: In der Szenario- bzw. Bandbreitenrechnung darf der Prüfer eine
Annahme setzen, die dann mit Herkunft `annahme` sichtbar bleibt.

Vorhandene Funktionen in `bilanz.py`/`firmenwert.py` (Kennzahlen, Ertragswert,
DCF, Multiplikatoren, Substanzwert) werden **wiederverwendet**, wo sie fachlich
passen; neue Module liegen unter `handwerk/`.

## 5.1 Begriffe und Vorzeichen

- Beträge in €, Jahresbasis, Geschäftsjahr laut Abschluss.
- Aufwand positiv, Ertrag positiv; Bereinigungen tragen ein Vorzeichen
  (+ erhöht das Ergebnis).
- `Ø3J` = Mittelwert der letzten drei Jahre; mit Gewichtung 1/2/3
  (neuestes Jahr = 3), wenn im Verbundprofil eingestellt.

## 5.2 Kennzahlen (Abschnitt 10)

| Kennzahl | Formel | Rohdaten |
|---|---|---|
| Umsatz je Mitarbeiter | Umsatz ÷ Köpfe | FIN, STA-14 |
| Umsatz je produktivem Mitarbeiter | Umsatz ÷ produktive FTE | KPI-01 |
| Rohertrag | Umsatz ± Bestandsveränderung − Material − Fremdleistungen | Abschluss |
| Rohertrag je produktiver Stunde | Rohertrag ÷ verrechenbare Stunden | KPI-03 |
| Personalkostenquote | Personalaufwand ÷ Gesamtleistung | Abschluss |
| Materialquote | Materialaufwand ÷ Gesamtleistung | Abschluss |
| Fremdleistungsquote | Fremdleistungen ÷ Gesamtleistung | Abschluss |
| Produktivitätsquote | verrechenbare Stunden ÷ Anwesenheitsstunden produktiv | KPI-02/03 |
| Abrechnungsquote | abgerechnete Stunden ÷ verrechenbare Stunden | KPI-03/04 |
| Realisierter Stundenverrechnungssatz | Lohnerlöse ÷ abgerechnete Stunden | KPI-04, Erlöse |
| Deckungsbeitrag je Stunde | (Erlös − Material − Fremdleistung − Lohneinzelkosten) ÷ abgerechnete Stunden | PRJ-08 |
| Nachtragsquote | genehmigte Nachträge ÷ Hauptauftragswert | PRJ-04 |
| Reklamationsquote | Reklamationskosten ÷ Umsatz | KUN-07 |
| Angebots-Erfolgsquote | Aufträge (Anzahl bzw. Wert) ÷ Angebote | KPI-08 |
| Auftragsreichweite (Monate) | gewichteter Auftragsbestand ÷ (Umsatz Ø3J ÷ 12) | AUF-01 |
| Wiederkehrender Umsatz | Umsatz aus Wartungs-, Service-, Rahmen- und Objektverträgen ÷ Umsatz | KUN-05, KPI-11 |
| Wartungsvertrags-Kündigungsquote | Kündigungen ÷ Bestand Jahresanfang | KPI-11 |
| DSO | Forderungen aLuL ÷ Umsatz × 365 | Abschluss |
| DPO | Verbindlichkeiten aLuL ÷ Material+Fremdleistung × 365 | Abschluss |
| DIO | Vorräte ÷ Material × 365 | Abschluss |
| Cash Conversion | operativer Cashflow ÷ EBITDA | Abschluss |
| Fahrzeugkosten je Fahrzeug | Kfz-Aufwand ÷ Anzahl Fahrzeuge | ANL-03 |
| Ø Fahrzeugalter | Mittel (Stichtag − Baujahr) | ANL-03 |
| Investitionsquote | Investitionen ÷ Abschreibungen | Abschluss |
| Ausbildungsquote | Azubis ÷ Beschäftigte | PER-10 |
| Fluktuation | Abgänge ÷ Ø Belegschaft | PER-03 |

Eine **Bewertung** dieser Kennzahlen gegen „branchenüblich“ erfolgt nur, wenn
Vergleichsdaten mit Quelle hinterlegt sind (siehe 04 · 4.3).

### 5.2.1 Festlegungen der Umsetzung (Etappe 2a, `handwerk/kennzahlen.py`)

Diese Definitionen sind Vorgaben ohne Branchenquelle und im Code getestet (`test_hw_finanzen.py`).

| Begriff | Festlegung |
|---|---|
| Gesamtleistung | Umsatz + Bestandsveränderung + aktivierte Eigenleistungen. Die Bestandsveränderung muss erfasst sein (0 eintragen, wenn keine). Aktivierte Eigenleistungen zählen nur, wenn ausgewiesen – das HGB zeigt Nullposten nicht. |
| EBITDA / EBIT | Fehlt einer der beiden Werte, wird er aus dem anderen ± Abschreibungen berechnet (Herkunft „berechnet“). |
| Köpfe, produktive FTE, erhaltene Anzahlungen | Für das **letzte** Geschäftsjahr ersatzweise aus STA-14, KPI-01 bzw. WC-05 (mit Hinweis); für Vorjahre nie. |
| Ø Fahrzeugalter | Mittel (Geschäftsjahr − Baujahr) aus ANL-03, nur letztes Jahr, nur wenn jedes Fahrzeug ein Baujahr hat. |
| Ø3J | Alle drei Jahre müssen vorliegen; Gewichtung 1/2/3 über `gewichtung_3j` im Verbundprofil. |
| Working Capital | Vorräte + Forderungen aLuL + noch nicht abgerechnete Leistungen (WC-04, nur letztes Jahr) − Verbindlichkeiten aLuL − erhaltene Anzahlungen. Mehrbedarf bei Wachstum = WC-Quote × geplanter Umsatzzuwachs. |
| Saisonaler Liquiditätsabschlag | Ø der Monatsendstände (BWA, 12 Monate) − niedrigster Monatsendstand. |
| Profitabel, aber illiquide | EBIT > 0 **und** mindestens eines: operativer Cashflow < 0; Liquidität 2. Grades (liquide Mittel + Forderungen aLuL) ÷ Verbindlichkeiten bis 1 Jahr < 100 %; negativer Monatsendstand in den letzten 12 BWA-Monaten. Fehlende Daten werden als „nicht geprüft“ genannt. |
| Nettofinanzverschuldung | Verbindlichkeiten ggü. Kreditinstituten − liquide Mittel (Abschluss, letztes Jahr). |
| Kapitaldienstdeckung | EBITDA ÷ (Zins + Tilgung laut FIN-05 + Leasingraten p. a. laut FIN-06). Nur mit vollständiger Darlehensliste. |
| Fälligkeiten | Restschuld der Darlehen mit Laufzeitende in 12/24/36 Monaten ab Bewertungsstichtag (sonst heute). |

## 5.3 Bereinigungskatalog und Ergebnisstufen E1–E6 (Abschnitt 9)

Jede Bereinigung `B` hat genau **eine** Stufe und genau **ein** Ziel `wirkt_auf`:
`ergebnis` (verändert EBIT), `bruecke` (verändert nur die Brücke EV → EK-Wert)
oder `kapitalbedarf` (nur einmaliger Bedarf). Eine Position darf nicht in
zwei Zielen zugleich stehen. Der Code prüft das (Testfall T-NOR-04).

| Stufe | Bezeichnung | Inhalt |
|---|---|---|
| E1 | ausgewiesen | EBIT laut Abschluss |
| E2 | historisch bereinigt | E1 ± private Aufwendungen, Einmaleffekte, außergewöhnliche Projektgewinne/-verluste, nicht marktgerechte Angehörigen-Gehälter und Mieten, Subventionen (nicht wiederkehrend), verbundene Unternehmen (NOR-03…NOR-19 außer 15/16/17) |
| E3 | nachhaltig eigenständig | E2 − kalkulatorischer Unternehmerlohn (NOR-01/02) − normalisierte Instandhaltung (NOR-15) − Rückstellungs-Nachholbedarf (NOR-16/17, wenn wiederkehrend) − fehlende Verwaltung (NOR-20); Abschreibung ersetzt durch nachhaltigen Reinvestitionsbedarf (NOR-27) |
| E4 | nach Inhaberausscheiden | E3 − (Vollkosten der nötigen Führungskräfte NOR-21…23 − bereits in E3 abgezogener Unternehmerlohn) − DB-Verlust aus Kundenabwanderung (KUN-11 × DB-Quote) − weitere Mehrkosten (NOR-24…26) |
| E5 | nach Aufnahme | E4 − Verbundkosten (NOR-28) + vertraglich gesicherte Synergien (NOR-29) |
| E6 | nach Integration | E5 + Σ(erwartete Synergie × Wahrscheinlichkeit) − Σ(negative Synergien) − laufende Integrationskosten (NOR-30, SYN-01/02) |

Die Überleitung wird als Wasserfall E1 → E6 angezeigt; jede Position verlinkt
auf Beleg und Begründung. **Für die Bewertung „Kaufpreis“ gilt E4.** E5/E6
fließen nur in den Grenzpreis bzw. die Wertsteigerung ein (5.7, 5.11).

### Doppelzählungs-Regeln

- Unternehmerlohn: E3 zieht ihn ab, E4 ersetzt ihn – es zählt nur die Differenz.
- Investitionsstau: als nachhaltige Instandhaltung im Ergebnis **oder** als
  einmaliger Nachholbedarf in Kapitalbedarf/Brücke, nie beides für denselben Posten.
- Gewährleistungsrisiko: fehlende Rückstellung einmalig in der Brücke;
  wiederkehrende Reklamationskosten im Ergebnis.
- Synergien: in E5/E6, nie zusätzlich im Multiplikator oder Kapitalisierungszins.

### 5.3.1 Festlegungen der Umsetzung (Etappe 2b, `handwerk/normalisierung.py`, `handwerk/anlagen.py`)

- **Eingabe:** Art (NOR-01…NOR-30, KUN-11, SYN-NEG, INT-LFD), Jahr (Geschäftsjahr oder „nachhaltig“), Betrag mit
  Wirkung auf das Ergebnis (+ erhöht, − senkt), genau eine Stufe, genau ein Ziel, Herkunft, Beleg (Pflicht bei
  Herkunft „Dokument“), Begründung (Pflicht). Das Vorzeichen wird je Art geprüft (z. B. NOR-06 nur +, NOR-21 nur −).
  Ziele Brücke/Kapitalbedarf sind nur für NOR-15/16/17 zulässig.
- **Wasserfall je Jahr:** E1 = EBIT des Jahres (fehlt es, bleibt alles leer – kein Ersatzwert). Es wirken die
  Bereinigungen des Jahres und die „nachhaltigen“; Brücke/Kapitalbedarf erscheinen getrennt und nie im Ergebnis.
  Fehlt ein Eingangswert einer Stufe, ist diese und jede folgende Stufe „nicht berechenbar“.
- **NOR-27:** Eingetragen wird der jährliche Reinvestitionsbedarf (positiv); die Wirkung ist
  Abschreibungen des Jahres − Bedarf. Ohne Abschreibungen ist E3 nicht berechenbar.
- **Unternehmerlohn-Ersatz:** Sind Führungskosten NOR-21…23 erfasst, rechnet E4 den in E3 abgezogenen
  Unternehmerlohn (NOR-01/02, nur negative Beträge) automatisch wieder hinzu (Position „UL-ERSATZ“) – es wirkt nur die
  Differenz (T-NOR-01).
- **Doppelzählung:** Gleicher Posten (Freitext, ohne Groß-/Kleinschreibung) in zwei Zielen oder Unternehmerlohn
  mehrfach für dasselbe Jahr → Erfassung wird abgelehnt. Ohne Postenangabe ist die Prüfung nicht möglich; die
  Übernahme aus dem Anlagenverzeichnis setzt den Posten „Investitionsstau Anlagen“ automatisch.
- **Investitionsstau (Anlagen):** Monate bis Ersatz = (Ersatzjahr − Stichtagsjahr) × 12 + (12 − Stichtagsmonat),
  sonst Restnutzung × 12. Horizonte 12/24/36/60 kumuliert mit Wiederbeschaffungswert; Restnutzung ≤ 0 =
  überfällig; Reparaturbedarf zählt in allen Horizonten (sofort fällig). Nicht notwendige Anlagen sind
  Wachstumsinvestitionen und zählen nie im Ersatzbedarf. Anlagen ohne Wiederbeschaffungswert oder ohne
  Restnutzung/Ersatzjahr werden als „unvollständig“ gelistet und nicht geschätzt. Stichtag = Bewertungsstichtag,
  sonst heute.

## 5.4 Bewertungsverfahren (Abschnitt 28)

Für jedes Verfahren werden **niedrig / mittel / hoch** berechnet. Die Spanne
entsteht aus den hinterlegten Parameter-Spannen (Zins, Wachstum, Multiplikator,
Kundenhaltequote), nicht aus pauschalen ±-Prozenten.

| Verfahren | Formel | Status |
|---|---|---|
| **Ertragswert (vereinfacht)** | EV = E4-Ergebnis nach Steuern ÷ (i − g); i = Basiszins + Marktrisikoprämie × Beta + Zuschläge (Größe, Inhaberabhängigkeit, Fungibilität) | Parameter konfigurierbar |
| **AWH-Standard** | Ertragswert auf Basis des nachhaltigen Überschusses nach kalkulatorischem Unternehmerlohn und individuellen Risikozuschlägen | **Struktur umgesetzt, Parameter gegen Handbuch V5.3 zu verifizieren** (siehe 5.4.1) |
| **DCF** | EV = Σ FCF_t ÷ (1+WACC)^t + TV; FCF = EBIT·(1−s) + AfA − Invest − ΔNWC; TV = FCF_{n+1} ÷ (WACC − g) | Planung aus FIN-04 oder Szenario |
| **Multiplikatoren** | EV = E4-EBIT bzw. E4-EBITDA × Multiplikator | **Nur mit erfasster Vergleichstransaktion inkl. Quelle**; sonst gesperrt |
| **Substanzwert** | Zeitwerte betriebsnotwendiger Anlagen + Vorräte + Forderungen − Schulden | Zeitwerte mit Herkunft (Gutachten / Prüfer) |
| **Liquidationswert** | Σ Veräußerungswerte − Schulden − Sozialplan/Abwicklungskosten | Untergrenze |

Ist der Liquidationswert höher als der Ertragswert, erscheint ein Hinweis
(Fortführung wirtschaftlich nicht begründet).

### 5.4.1 AWH-Standard – Verifizierungsstand

Bekannt aus öffentlichen Quellen: Der ZDH veröffentlicht das AWH-Handbuch,
aktuell **Version 5.3 (Stand 22.10.2025)**. Das Verfahren ist ein
Ertragswertverfahren auf Basis eines bereinigten, nachhaltigen Ergebnisses mit
kalkulatorischem Unternehmerlohn und individuellen Zu- und Abschlägen
(u. a. für Inhaberabhängigkeit). Die **genauen Parameter** (Basiszins-Quelle,
Zuschläge, Gewichtung der Vergangenheitsjahre, Ableitung des Unternehmerlohns)
konnten in dieser Umgebung **nicht** aus dem Handbuch gelesen werden, weil die
Seite des ZDH nicht erreichbar war. Deshalb:

- Alle AWH-Parameter liegen im Verbundprofil und sind mit
  `quelle = "zu verifizieren gegen AWH-Handbuch V5.3"` vorbelegt.
- Das Ergebnis trägt den Hinweis „AWH-Parameter nicht verifiziert“, bis eine
  berechtigte Person die Parameter mit Quelle bestätigt.

## 5.5 Brücke Unternehmenswert → Eigenkapitalwert

```
Eigenkapitalwert = Enterprise Value
                 − Nettofinanzverschuldung (Darlehen + Kontokorrent + Leasing nach Einstufung − freie Liquidität)
                 − Pensionsrückstellungen (Barwert laut Gutachten, nicht Buchwert, sofern vorhanden)
                 − Gewährleistungs-Nachholbedarf (Kataster, wahrscheinlicher Wert)
                 − Investitionsstau (nur Anteil, der nicht im Ergebnis normalisiert ist)
                 − Steuer- und SV-Risiken (wahrscheinlicher Wert)
                 − Gesellschafterdarlehen (ohne Rangrücktritt)
                 ± Abweichung Working Capital vom Normalniveau (Ø 12 Monate)
                 + nicht betriebsnotwendiges Vermögen (Verkehrswert)
```

Jede Position trägt min / wahrscheinlich / max. Daraus entsteht die
Eigenkapitalwert-Spanne.

## 5.6 Kapitalbedarf 36 Monate (Abschnitt 29)

Monatsraster 1–36 mit:
Kaufpreis (Raten, Earn-out nach Bedingung) · Transaktionskosten (Beratung, Notar,
Steuern) · Ablösung Darlehen bei Change of Control · Investitionsstau 12/24/36 ·
Ersatzinvestitionen · Wachstumsinvestitionen · Führungskräfte (Recruiting,
Einarbeitung, Überlappung) · Bindungsprämien · IT-Migration · Integrationskosten ·
Working-Capital-Aufbau · Liquiditätsreserve (konfigurierbar, z. B. 2 Monatskosten) ·
Verlustausgleich im Bear-Szenario − operativer Cashflow (szenarioabhängig).

Ergebnis: Kapitalbedarf je Monat, kumuliert, **Spitzenbedarf** und Monat der
Spitze; je Szenario.

## 5.7 Grenzpreis (maximal vertretbarer Kaufpreis)

```
Grenzpreis = Eigenkapitalwert (Base, auf Basis E4)
           + Anteil gesicherter Synergien (Parameter, Vorgabe 0 %)
           − einmalige Aufnahmekosten (Transaktion, Integration, Führungsaufbau)
```

Zusätzlich muss die **Finanzierungsprüfung** bestehen: Schuldendienstdeckung
(DSCR = (EBITDA − Steuern − Erhaltungsinvest) ÷ Zins+Tilgung) ≥ 1,3 im
Bear-Szenario (konfigurierbar). Sonst wird der Grenzpreis so weit gesenkt, bis
die Bedingung erfüllt ist (Bisektion, deterministisch).

Kaufpreisvorstellung (STA-23) > Grenzpreis → Hinweis „Preis über Grenzpreis“ und
Kriterium PRE-01 = 0.

### 5.7.1 Festlegungen der Umsetzung (Etappe 3b, `handwerk/bewertung.py`, `handwerk_bewertung_ui.py`)

- **Ablage:** Parameter, Planung, Vergleichstransaktionen, Zeit- und Liquidationswerte, Brückenpositionen und
  Zahlungsplan liegen im Bewertungsteil (zweites Passwort, 09). Der Prüfteil erhält nur einen Status ohne Beträge
  (berechnete Verfahren, Kapitalbedarf erfasst, Grenzpreis berechnet, Ergebnis der Finanzierungsprüfung).
- **Keine erfundenen Parameter:** Basiszins, Marktrisikoprämie, Beta, Zuschläge, Wachstum, Steuersatz, WACC,
  AWH-Parameter, Bear-Abschlag und Finanzierungsbedingungen haben keine Vorgabe; jede Zahl braucht eine Quelle.
  Fehlt ein Parameter, zeigt das Verfahren „nicht berechenbar“ mit der Liste der fehlenden Angaben. Vorgaben gibt
  es nur, wo die Spezifikation sie nennt: DSCR-Minimum 1,3, Synergieanteil 0 %, Liquiditätsreserve 2 Monatskosten.
  Abweichend von 5.4.1 liegen die AWH-Parameter daher nicht vorbelegt im Verbundprofil, sondern leer im
  Bewertungsteil; „nicht verifiziert“ gilt, bis Beteiligungsmanager oder Finanzanalyst sie mit Quelle bestätigt.
- **Spanne:** Jeder Spannen-Parameter hat die Spalten niedrig / mittel / hoch (= Wert für den niedrigen, mittleren,
  hohen Unternehmenswert); leere Spalten nehmen „mittel“. Steuersatz und Finanzierungsparameter haben keine Spanne.
- **Ertragswert:** E4 des Bezugsjahrs (Vorgabe: letztes Jahr) × (1 − s) ÷ (i − g); i ≤ g ist ein Fehler.
- **AWH-Struktur:** Ø E3 der bis zu drei letzten Jahre mit E3, gleich gewichtet, × (1 − s) ÷ (Basiszins +
  Risikozuschlag + individuelle Zu-/Abschläge), ohne Wachstum. Gewichtung gegen das Handbuch zu prüfen.
- **DCF:** nur mit eigener Planung (Jahr, EBIT, AfA, Investitionen, ΔNWC); TV = FCF des letzten Planjahres × (1 + g).
- **Multiplikator:** min / Median / max der erfassten Vergleichstransaktionen je Basis; EBITDA = E4 + in E4
  abgezogene Abschreibung (NOR-27-Bedarf, sonst AfA).
- **Substanzwert / Liquidation:** Schulden = Bilanzsumme − Eigenkapital des letzten Abschlusses; Substanz ohne
  Spanne. Liquidationswert über einem Fortführungswert → Hinweis.
- **Brücke:** automatisch Nettofinanzverschuldung (Bankverbindlichkeiten − liquide Mittel), Gesellschafterdarlehen
  ohne Rangrücktritt (FIN-08), Gewährleistungskataster (−max / −wahrscheinlich / −min; entfällt, wenn NOR-17 schon in
  der Brücke steht) und Bereinigungen mit Ziel Brücke; dazu manuelle Positionen mit Quelle. Investitionsstau steht
  nicht in der Brücke, sondern im Kapitalbedarf (keine Doppelzählung). Fehlt die Nettofinanzverschuldung, gibt es
  keinen Eigenkapitalwert.
- **Kapitalbedarf:** nur Base-Fall (je Szenario noch nicht umgesetzt, siehe 5.10). Zahlungen je Monat (Earn-out nur mit Bedingung,
  ein-/ausblendbar), Darlehensablösung in Monat 1 (wählbar), Kapitalbedarf-Bereinigungen in Monat 1,
  Investitionsstau aus dem Anlagenverzeichnis (überfällig + Reparatur in Monat 1, Rest gleichmäßig je
  12-Monats-Band; entfällt bei einer NOR-15-Bereinigung mit Ziel Kapitalbedarf), einmalige Führungskosten (5.9.1) in
  Monat 1, Reserve × Monatskosten ((Umsatz − EBIT) ÷ 12) in Monat 1, abzüglich operativem Cashflow ÷ 12 je Monat
  (fehlt er, Hinweis „Bedarf eher zu hoch“). Spitze = höchster kumulierter Bedarf.
- **Grenzpreis:** EK-Wert des Leitverfahrens (wählbar, Vorgabe Ertragswert; mittlerer Fall) + Synergieanteil ×
  (Ertragswert E5 − Ertragswert E4) − Aufnahmekosten (Transaktionskosten, Bindungsprämien, IT-Migration,
  Integration aus dem Zahlungsplan + einmalige Führungskosten). DSCR im Bear-Fall = ((E4 + Abschreibung in E4) ×
  (1 − Bear-Abschlag) − Steuern auf (EBITDA − AfA) − Erhaltungsinvest (NOR-27, sonst AfA)) ÷ (bestehender
  Kapitaldienst FIN-05/06, außer bei Ablösung, + Annuität des Akquisitionsdarlehens = Preis × FK-Anteil). Unter dem
  Minimum wird per Bisektion bis auf 1 € gesenkt; reicht auch ein Preis von 0 nicht, heißt das Ergebnis „nicht
  tragfähig“. Fehlen Finanzierungsparameter: „nicht geprüft“, kein Grenzpreis.
- **NOR-Pflichtfragen:** Die Fragen NOR-01 … NOR-30 (Stufe 6) zeigen die Summe der nachhaltigen (sonst jüngsten)
  Bereinigungen gleicher Art mit Herkunft „berechnet“; eine eigene Antwort wird nicht überschrieben.

## 5.8 Inhaberabhängigkeitsindex 0–100 (Abschnitt 6)

```
Index = 100 × Σ_k (g_k × a_k) ÷ Σ_k g_k        (nur bekannte Komponenten)
```

| Komponente k | Gewicht g_k | a_k (0 = unabhängig, 1 = voll abhängig) |
|---|---|---|
| Aufgabenmatrix (17 Aufgaben) | 35 | Anteil Aufgaben „nur Inhaber, keine Vertretung“ (gewichtet: undokumentiert 1,0; teilweise 0,7; dokumentiert 0,4) |
| Inhabergebundener Kundenumsatz (INH-13) | 20 | INH-13 ÷ 100 |
| Fachliche Qualifikation nur beim Inhaber (INH-A14, RE-04) | 15 | 1, wenn die Betriebsleitung nur über den Inhaber gesichert ist; 0,5 bei Ersatz in Aussicht; 0 sonst |
| Operativer Anteil (INH-02) | 10 | INH-02 ÷ 100 |
| Fehlende Vertretung (FUE-04, bestes Teammitglied) | 10 | 1 − Note ÷ 5 |
| Kein Notfallhandbuch/Vollmachten (INH-14/15) | 10 | 1 / 0,5 / 0 |

Gewichte sind Vorgaben ohne Quelle und konfigurierbar. Ist weniger als 70 % des
Gewichts bekannt, wird der Index als „vorläufig“ gekennzeichnet.

Einstufung: 0–20 gering · 21–40 mäßig · 41–60 erheblich · 61–80 hoch ·
81–100 kritisch.

### Ausfallsimulation

Für jede Ausfalldauer (1 Woche, 1 Monat, 3 Monate, 6 Monate, 12 Monate, dauerhaft)
wird je Aufgabe geprüft, ob eine Vertretung existiert. Ergebnis je Dauer:

- Aufgaben ohne Vertretung (Liste)
- Umsatz-Risiko = inhabergebundener Kundenumsatz × Abwanderungsfaktor(Dauer)
- Kosten-Risiko = Interimsmanagement bzw. externe Leistung × Dauer
- Liquiditätsrisiko, wenn Rechnungsstellung oder Mahnwesen ohne Vertretung
  (verzögerter Zahlungseingang = DSO + Ausfalldauer)

Die Abwanderungsfaktoren je Dauer (Vorgabe 0 / 5 / 15 / 30 / 50 / 70 % des
inhabergebundenen Umsatzes) sind **Annahmen** und im Verbundprofil änderbar.

## 5.9 Zweite Führungsebene

Abdeckungsgrad = Anteil der Inhaberaufgaben, die einer Person mit FUE-04 ≥ 3
zugeordnet werden können. Fehlende Rollen → Führungsbedarf (FUE-11): Rolle × FTE
× Vollkosten (Gehalt + 25 % Lohnnebenkosten, konfigurierbar) + Recruiting
(Vorgabe 25 % Jahresgehalt) + Einarbeitung (Überlappungsmonate × Monatskosten).
Laufende Kosten gehen nach E4, einmalige in den Kapitalbedarf.

### 5.9.1 Festlegungen der Umsetzung (Etappe 3a, `handwerk/organisation.py`, `handwerk/geschaeft.py`)

- **Aufgabenmatrix:** je INH-A01 … A17: wer führt aus (Inhaber / Inhaber und Team / Team), Vertretung
  (Kennung) mit Dauer, bis zu der sie trägt (1 Woche … dauerhaft; ohne Angabe dauerhaft), dokumentiert
  (ja / teilweise / nein), Zeitanteil Inhaber. „Nur Inhaber“ = Inhaber führt allein aus, keine Vertretung.
- **Index-Komponenten:** Aufgaben = Σ Dokumentationsfaktor der „nur Inhaber“-Aufgaben ÷ Zahl der
  strukturiert erfassten Aufgaben (n. a. zählt nicht mit); bekannt ab 12 erfassten Aufgaben.
  Qualifikation aus INH-A14 (nur Inhaber ohne Vertretung 1, mit Vertretung 0,5, sonst 0). Vertretung:
  FUE-04 = n. a. bedeutet keine Führungsrolle und zählt als 1. Notfall: INH-14 = ja und INH-15
  nennt eine Person/Vollmacht (nicht „keine“) → 0; eines davon → 0,5; keines → 1.
- **Ausfallsimulation:** Eine Aufgabe ist für eine Dauer abgedeckt, wenn das Team sie ausführt oder
  die Vertretung mindestens so lange trägt. Umsatz-Risiko = INH-13 × Umsatz des letzten Jahres ×
  Abwanderungsfaktor (Jahresumsatz, der abwandert). Kosten-Risiko = Interimskosten je Monat ×
  Monate (1 Woche = 0,25; dauerhaft = 12 je Jahr); ohne hinterlegte Interimskosten „nicht
  berechenbar“. Liquidität: nur wenn die Rechnungsstellung INH-A11 ohne Vertretung ist,
  verzögert sich der Zahlungseingang um die Ausfalldauer: Umsatz ÷ 365 × Tage. Ist nur das
  Mahnwesen INH-A12 ohne Vertretung, gibt es einen Hinweis ohne Betrag.
- **Führungsrollen:** je Rolle Kennung, Noten 0–5 (FUE-02 … 06, 08), dokumentiert (FUE-07), Bindung,
  Abwanderungsrisiko und übernehmbare Inhaberaufgaben. Die Fragen FUE-01 … FUE-10 werden daraus
  berechnet: beste Note je Frage, FUE-07 nur „ja“, wenn alle Rollen dokumentiert sind, FUE-10 das
  höchste Risiko. Abdeckungsgrad = Inhaberaufgaben (Inhaber oder Inhaber und Team), die einer Rolle
  mit Vertretungsnote ≥ 3 zugeordnet sind ÷ alle Inhaberaufgaben.
- **Führungsbedarf (FUE-11):** Art NOR-21/22/23, FTE, Jahresgehalt **nur mit Quelle**, Überlappung in
  Monaten. Laufend = FTE × Gehalt × (1 + Lohnnebenkosten); einmalig = FTE × Gehalt × Recruiting +
  Überlappung × laufend ÷ 12. Die laufenden Kosten lassen sich je Art als nachhaltige E4-Bereinigung
  übernehmen (Posten „Führungsbedarf …“, nur einmal); die einmaligen gehen in den Kapitalbedarf (3b).
- **Kunden:** Top-1/3/10-Anteil = Umsatz der größten Kunden laut KUN-04 ÷ Umsatz laut Abschluss des
  letzten Jahres (fehlt ein Kundenumsatz, keine Quote). **Auftragsbestand:** Summe je
  Verbindlichkeitsklasse (AUF-01); Reichweite = verbindlicher Bestand ÷ (Jahresumsatz ÷ 12).
  **Projekte:** erwartetes Ergebnis = Auftragswert + genehmigte Nachträge − bisherige Kosten −
  erwartete Restkosten (Zuordnung über die Spalte „Projekt“, ohne Groß-/Kleinschreibung); offene
  Nachträge zählen nicht. **Gewährleistung:** Summe min / wahrscheinlich / max aus GEW-02; Zeilen ohne
  vollständige Schätzung und Zeilen mit min > wahrscheinlich > max werden gelistet.

## 5.10 Szenarien und Schocks (Abschnitt 37)

8 Szenarien laut Aufgabe: **Worst Case, Krisenszenario, Bear, Base, Bull,
Integrationsszenario, Wachstumsszenario, Sanierungsszenario**. Jedes Szenario
ist ein benannter Satz von Parameterabweichungen auf die Base-Planung (Umsatz,
Marge, Personal, DSO, Investitionen, Synergien, Zins). Die Vorgabewerte sind
Annahmen ohne Quelle und im Verbundprofil änderbar.

17 Einzelschocks laut Aufgabe (Stärke je Schock einstellbar):
S-01 Ausscheiden des Inhabers (Ausfallsimulation „dauerhaft“, 5.8) ·
S-02 Verlust des Betriebsleiters · S-03 Verlust mehrerer Monteure (Anzahl) ·
S-04 Verlust des größten Kunden · S-05 Umsatzrückgang (%) ·
S-06 Materialpreissteigerung (%) · S-07 Lohnsteigerung (%) ·
S-08 Forderungsausfälle (% Forderungen) · S-09 Gewährleistungsschäden
(Kataster max.) · S-10 verzögerte Baustellen (DSO + Tage, Vertragsstrafen) ·
S-11 Investitionsbedarf (vorgezogen) · S-12 Ausfall wichtiger Fahrzeuge ·
S-13 Rückgang der Bautätigkeit (Umsatz Neubau-Anteil %) · S-14 Verlust von
Aufträgen (Anteil Auftragsbestand) · S-15 verzögerte Integration (Monate) ·
S-16 nicht realisierte Synergien (%) · S-17 zusätzlich notwendige
Geschäftsführung (Vollkosten).

Ausgabe je Szenario bzw. Schock: Umsatz, Ergebnis, Cashflow, Liquidität,
Kapitalbedarf, Verschuldung, Unternehmenswert, Beteiligungsrendite,
zusätzliche Finanzierungsnotwendigkeit, DSCR.

**Belastungsgrenze**: Für jeden Schock wird per Bisektion die Stärke ermittelt,
bei der DSCR < 1,0 oder die Liquidität negativ wird („der Betrieb hält einen
Umsatzrückgang bis −23 % aus“).

### Festlegungen der Umsetzung (Etappe 4c-2, `handwerk/szenarien.py`)

- **Keine Vorgabewerte** (Entscheidung des Auftraggebers): Alle 8 Szenarien sind
  anfangs leer und gelten als „nicht definiert“. Der Prüfer trägt Abweichungen
  ein; sobald ein Wert steht, ist eine Begründung bzw. Quelle Pflicht. Base ohne
  Eintrag = Ausgangslage (Bezugsjahr der Bewertung).
- Ort: Bewertungsteil (zweites Passwort), Teil „Szenarien & Schocks“.
- Rechenmodell für Jahr 1 nach Aufnahme: Umsatz = U × (1 + Δ %);
  Ergebnis = E4 + ΔUmsatz × (1 − Materialquote) + Δ Marge × Umsatz − Mehrkosten
  Personal + Synergien (Anteil × Netto-Synergieregister 5.11) − einmalige Belastung.
  Variabel ist nur Material- und Fremdleistungsaufwand, alles andere fix.
  EBITDA = Ergebnis + in E4 abgezogene Abschreibung; Steuern = max(EBITDA − AfA, 0) ×
  Steuersatz; Kapitaldienst = bestehender Kapitaldienst (sofern nicht abgelöst) +
  Annuität des Akquisitionsdarlehens (Kaufpreis STA-23, sonst Kaufpreiszahlungen;
  Zins + Δ Zins); DSCR = (EBITDA − Steuern − Erhaltungsinvest) ÷ Kapitaldienst;
  Cashflow = Zähler − Zusatzinvest − Umsatz ÷ 365 × Δ DSO − Kapitaldienst;
  Liquidität = liquide Mittel + Cashflow; Finanzierungsbedarf = max(0, −Liquidität);
  Wert = Ertragswert (mittlerer Fall) des laufenden Ergebnisses.
- Schocks wirken auf das Base-Szenario; Datengrundlage je Schock aus der Akte
  (Ausfallsimulation, FTE, Top-Kunde, Material-/Personalaufwand, Forderungen,
  Gewährleistungskataster max., Investitionsstau 36 Monate, STA-13 Neubau-Anteil,
  verbindlicher Auftragsbestand). Fehlt sie, wird der Schock mit Grund ausgewiesen
  statt geschätzt. S-15/S-16 kürzen die im Base angesetzten Synergien
  (S-15: Monate ÷ 12).
- Belastungsgrenze: Bisektion über [0, Obergrenze]; „bereits ohne Schock kritisch“
  bzw. „hält auch die Obergrenze aus“ werden ausdrücklich angezeigt.
- **Noch nicht umgesetzt**: Kapitalbedarf und Verschuldungsverlauf je Szenario
  (der Kapitalbedarf 5.6 rechnet weiter auf Base). Die Beteiligungsrendite je
  Szenario ist seit Etappe 5a umgesetzt (5.11).

## 5.11 Synergien und Rendite

- Synergiewert = Σ(Zusatzgewinn × Wahrscheinlichkeit) − Umsetzungskosten,
  getrennt nach Status (Idee, geprüft, geplant, vertraglich gesichert, realisiert).
- Negative Synergien werden immer mit Wahrscheinlichkeit 100 % angesetzt, wenn
  nicht begründet anders erfasst.
- Rendite: IRR und Amortisationsdauer aus Kapitalbedarf (5.6) und Cashflows je
  Szenario; Wertsteigerung = EK-Wert (E6) − EK-Wert (E4).

**Festlegungen der Umsetzung (Etappe 4b, `handwerk/strategie.py`):** Wirkung je Jahr = Einsparung + Zusatzgewinn
(Zusatzumsatz nur zur Information, damit nichts doppelt zählt). In die Bereinigung gehen nur NOR-29 (E5: vertraglich
gesichert, ungewichtet), NOR-30 (E6: geprüft und geplant × Wahrscheinlichkeit) und SYN-NEG (E6: negative Synergien);
Ideen gehen nirgends ein, realisierte stecken schon im Ist-Ergebnis. Eine negative Synergie mit Wahrscheinlichkeit
unter 100 % ohne Begründung wird mit 100 % gerechnet und als Hinweis gezeigt. Die Übernahme legt jede Art nur
einmal an.

**Festlegungen der Umsetzung (Etappe 5a, `handwerk/szenarien.py`, Rendite):**
- Haltedauer in Jahren = Parameter im Bewertungsteil **ohne Vorgabewert** (mit Quelle/Begründung). Ohne Haltedauer
  wird keine Rendite gerechnet.
- Eigenkapitaleinsatz (Jahr 0) = Kaufpreis (STA-23, sonst Kaufpreiszahlungen) − Akquisitionsdarlehen (Kaufpreis ×
  Fremdfinanzierungsanteil) + übrige Zahlungen des Kapitalbedarfs (Transaktionskosten, Integration …) + abgelöste
  Darlehen. Zahlungsmonate werden für die Rendite vereinfacht in Jahr 0 gelegt.
- Jahre 1 … H: Cashflow des Szenarios nach Kapitaldienst (5.10), gleichbleibend (Ein-Jahres-Modell).
- Endwert in Jahr H = Ertragswert des Szenarios − Restschuld Akquisitionsdarlehen nach H Jahren − Restschuld
  fortgeführter Darlehen (heutiger Stand, vorsichtig, ohne Tilgung).
- IRR per Bisektion (−99 % … 1000 %); ohne Vorzeichenwechsel „kein interner Zinsfuß“. Amortisation = Jahr, in dem
  die kumulierten Cashflows (ohne Endwert) den Einsatz decken, linear im Jahr; sonst „nicht in der Haltedauer“.
- Wertsteigerung = Ertragswert auf E6 − Ertragswert auf E4 (mittlerer Fall; die Brücke hebt sich auf).

## 5.12 Rundung und Anzeige

Gerechnet wird ungerundet (float, Beträge in Cent nur in Exporten gerundet).
Anzeige: Beträge auf volle 1.000 € bei Werten > 100.000 €, Prozent mit einer
Nachkommastelle, Indizes ganzzahlig.

## 5.13 Beteiligungs- und Kooperationsmodelle (Abschnitt 30, Etappe 5a)

- 14 Modelle wie MOD-01 (Vollständige Übernahme … Kooperation ohne Kapital) und 14 Prüfmerkmale (Vorschlag, im
  Verbundprofil änderbar): Kapitalbedarf, Kontrolle und Stimmrechte, Risikoübernahme, Haftung und Altlasten,
  Inhaberbindung, Mitarbeiterbindung, Integrationsfähigkeit, Synergiefähigkeit, Finanzierbarkeit, steuerliche
  Wirkung, Umsetzungsaufwand, Zeit bis zur Kontrolle, Ausstiegsmöglichkeit, Akzeptanz des Verkäufers.
- Der Prüfer vergibt je Modell und Merkmal eine ganze Note 0–5 (5 = günstig für den Verbund) mit Begründung
  (Pflicht). Keine automatisch erzeugten Noten.
- Empfehlung erst bei vollständiger Benotung: gleich gewichteter Durchschnitt ≥ 3,5 geeignet, ≥ 2,5 bedingt
  geeignet, sonst ungeeignet (Schwellen: Vorgabe ohne Quelle, gleichmäßig). Harte Regel: Ist MOD-01 erfasst und das
  Modell nicht ausgewählt → „nicht empfohlen“. Rangfolge der geeigneten/bedingt geeigneten Modelle nach Durchschnitt.
- Die Empfehlung ist keine Entscheidung; die Aufnahmeentscheidung treffen autorisierte Personen (Etappe 5b).

## 5.14 Wertsteigerungsplan (Abschnitt 42, Etappe 5c, `handwerk/wertsteigerung.py`)

- 20 Hebel (Vorschlag dieser Anwendung, im Verbundprofil änderbar): Preisanpassung, Nachkalkulation und
  Angebotsdisziplin, Wartungs- und Serviceverträge, Ausbau Serviceanteil, Zusatzgewerke und Cross-Selling im Verbund,
  neue Kundengruppen, Einkaufsbündelung, Lagerbestand reduzieren, Auslastung und Disposition, Fuhrparkmanagement,
  Forderungsmanagement, Abschlagsrechnungen, Digitalisierung der Auftragsabwicklung, mobile Zeiterfassung, Ausbildung
  und Nachwuchs, Mitarbeiterbindung, gemeinsame Verwaltung (Shared Service), Energie- und Gemeinkosten, Fördermittel,
  Gewährleistungsquote senken.
- Liegt im Bewertungsteil (zweites Passwort). Keine Vorgabewerte: Je Hebel trägt der Prüfer Δ Umsatz, Δ Ergebnis,
  Δ Liquidität, einmalige Kosten, Investition, Dauer und Wahrscheinlichkeit ein; Ergebnis-Wirkung, Wahrscheinlichkeit
  und Begründung sind Pflicht, sobald ein Wert steht.
- Wertänderung = Δ Ergebnis × Wahrscheinlichkeit × (1 − Steuersatz) ÷ (i − g) − einmalige Kosten − Investition
  (i, g, Steuersatz aus den Parametern des Ertragswerts, mittlerer Fall). Die Dauer wird angezeigt, aber nicht
  abgezinst (vereinfachend).
- Die Summe wird getrennt vom heutigen Ertragswert gezeigt (Potenzial, nicht Teil des Kaufpreises).
