# 2 · Datenmodell („Datenbankstruktur“)

Es gibt keine Serverdatenbank (Entscheidung: verschlüsselte Aktendatei). Die „Datenbank“ besteht aus zwei
Dokumenttypen:

| Datei | Endung | Inhalt | Anzahl |
|---|---|---|---|
| **Unternehmensakte** | `.hwakte` | Alles zu genau einem Zielbetrieb: Stammdaten, Stufen, Unterlagen, Antworten, Zahlen, Bewertungen, Risiken, Maßnahmen, Integration, Monitoring, Audit Trail | eine je Betrieb |
| **Verbundprofil** | `.hwverbund` | Zielprofil, Gewichte, Schwellen, Gewerke-Anpassungen, Vergleichsdaten mit Quelle, Rollen, Verbundgesellschaften, Kapazitäten | eine je Verbund |

Das Modell ist relational gedacht (Entitäten mit IDs und Fremdschlüsseln). Damit lässt es sich später ohne Umbau
in eine echte Datenbank (z. B. PostgreSQL) übertragen. Die Tabellen unten sind deshalb als Entitäten mit
Feldern beschrieben.

## 2.1 Dateiformat

```
Byte 0–7     Magic   "HWAKTE01" bzw. "HWVERB01"
Byte 8–23    Salt    16 Byte, zufällig je Speicherung
Byte 24–35   Nonce   12 Byte, zufällig je Speicherung
Byte 36–…    AES-256-GCM(zlib(JSON, UTF-8)), Schlüssel = scrypt(Passwort, Salt, n=2^15, r=8, p=1, 32 Byte)
             Associated Data = Magic + Schema-Version
```

* Die Akte enthält zwei Teile: den **Prüfteil** (alles außer Preisgrenzen) und den
  **Bewertungsteil** (Grenzpreis, Kaufpreisszenarien, Verhandlungsstrategie,
  Entscheidungsvorlage). Der Bewertungsteil ist ein eigener, mit einem zweiten
  Passwort verschlüsselter Block (gleiches Verfahren, eigenes Salt/Nonce) innerhalb
  des Prüfteils. Siehe [09](09_sicherheit.md).
* Ein falsches Passwort oder eine veränderte Datei erzeugt einen Fehler (GCM-Tag), aber nie halbe Daten.
* Das Passwort wird nicht gespeichert. Es gibt keine Wiederherstellung; darauf weist die Oberfläche hin.
* Benötigte Bibliothek: `cryptography` (neu in `requirements.txt`, Etappe 1).
* `schema_version` im JSON. Beim Laden migrieren Funktionen `migriere_v1_v2 …` ältere Akten. Ein Test pro Migration.

## 2.2 Gemeinsame Feldkonventionen

Jeder fachliche Wert (Antwort, Zahl, Note) wird als **Wert-Objekt** gespeichert:

| Feld | Typ | Bedeutung |
|---|---|---|
| `wert` | Zahl, Text, Liste, Bool oder `null` | Der Wert. `null` bedeutet unbekannt. |
| `status` | `erfasst` · `unbekannt` · `nicht_anwendbar` | Unbekannt und nicht anwendbar sind getrennt (Abschnitt 38). |
| `herkunft` | Aufzählung H | Siehe 2.3 |
| `beleg` | Liste von `dokument_id` oder `beobachtung_id` | Nachweis |
| `sicherheit` | `hoch` · `mittel` · `gering` | Bewertungssicherheit |
| `begruendung` | Text | Pflicht bei Noten und Bereinigungen |
| `erfasst_von`, `erfasst_am` | Text, Zeitstempel | Aus dem App-Login |
| `fachlich_bestaetigt_von` | Text, optional | Für Rechts-, Steuer- und Bewertungsfragen |

## 2.3 Herkunft (Aufzählung H)

`dokument` · `aussage_inhaber` · `aussage_mitarbeiter` · `aussage_dritter` · `beobachtung_pruefer` ·
`einschaetzung_pruefer` · `berechnet` · `annahme` · `prognose` · `verdacht` · `nicht_pruefbar`

Regeln: `berechnet` nur durch Rechenfunktionen. `verdacht` darf nie in Fakten-Felder fließen, nur in Red Flags und
Risiken. `annahme` und `prognose` sind in Berichten kursiv und mit „Annahme“ bzw. „Prognose“ markiert.

## 2.4 Entitäten der Unternehmensakte

### Kopf und Prozess

| Entität | Schlüsselfelder |
|---|---|
| **akte** | `akte_id` (UUID), `schema_version`, `bewertungsstichtag`, `aufnahmeform` (uebernahme_100, mehrheit, minderheit, stufenweise, kapitalerhoehung, nachfolge, kooperation), `gewerk_haupt`, `gewerke_neben[]`, `geschaeftsmodell_anteile{cluster: %}`, `demo` (Bool), `erstellt_am`, `geaendert_am` |
| **stammdaten** | alle Felder STA-* (Name, Ansprechpartner, Kontakt, Rechtsform, HRB, Gründung, Standorte, Tätigkeitsgebiet, Spezialisierungen, MA-Zahl, Umsatzklasse, Inhaber, Beteiligungen, Gesellschaftsstruktur, Anlass, Motivation, Verkaufsabsicht, Beteiligungsbereitschaft, Kaufpreisvorstellung, Zeitpunkt, künftige Inhaberrolle) |
| **stufe** | `nr` (1–10), `status` (offen, in_bearbeitung, zur_freigabe, freigegeben, zurueckgestellt, abgebrochen), `verantwortlich`, `frist`, `pflichtfelder_offen[]` (berechnet), `freigabe{von, rolle, am, begruendung}` |
| **nda** | `status` (nicht_versendet, versendet, unterzeichnet, abgelaufen), `datum`, `gueltig_bis`, `dokument_id` |
| **rueckfrage** | `id`, `frage`, `ausloeser` (regel_id oder manuell), `an` (Inhaber, Steuerberater …), `gestellt_am`, `frist`, `antwort`, `status` (offen, beantwortet, unzureichend, erledigt) |
| **aufgabe** | `id`, `titel`, `bereich`, `verantwortlich`, `frist`, `status` |

### Unterlagen

| Entität | Schlüsselfelder |
|---|---|
| **dokument** | `id`, `katalog_id` (aus `dokumente.csv`), `titel`, `status` (nicht_angefordert, angefordert, eingegangen, unvollstaendig, in_pruefung, geprueft, auffaellig, veraltet, nicht_verfuegbar, nicht_erforderlich), `angefordert_am`, `frist`, `eingang_am`, `stand` (Datum des Inhalts), `pruefer`, `befund`, `datei{name, groesse, sha256, inhalt_verschluesselt?}`, `personenbezug` (keiner, anonymisiert, personenbezogen) |

### Antworten und Beobachtungen

| Entität | Schlüsselfelder |
|---|---|
| **antwort** | `frage_id` (aus `fragen.csv`) → Wert-Objekt |
| **beobachtung** | `id`, `ort` (Betrieb, Baustelle n), `bereich`, `text`, `art` (dokumentierter_mangel, subjektiver_eindruck, positiv), `foto_ids[]`, `kosten_schaetzung`, `prioritaet`, `verantwortlich` |
| **foto** | `id`, `datei{…}`, `aufgenommen_am`, `beobachtung_id`; keine Personen erkennbar (Hinweis bei Upload) |
| **interview** | `id`, `datum`, `gespraechspartner_rolle` (Inhaber, Betriebsleiter, Mitarbeiter-Kennung), `fragen{frage_id: antwort}`, `widersprueche[]` (berechnet) |

### Finanzen

| Entität | Schlüsselfelder |
|---|---|
| **jahresabschluss** | `jahr`, `art` (Bilanz+GuV, EÜR), `positionen{key: Wert-Objekt}` (Schlüssel aus `bilanz_import.NAMEN` plus Erweiterungen: materialaufwand, fremdleistungen, fahrzeugkosten, raumkosten, sonstige_betriebliche_aufwendungen, bestandsveraenderung, unfertige_leistungen, erhaltene_anzahlungen, pensionsrueckstellungen, gesellschafterdarlehen, privatentnahmen) |
| **bwa_monat** | `jahr`, `monat`, `positionen{key: wert}`, `quelle_dokument_id` |
| **plan** | `jahr`, `positionen{…}`, `herkunft` (`prognose`) |
| **darlehen** | `id`, `glaeubiger_art`, `betrag`, `rest`, `zins`, `tilgung_monat`, `laufzeit_bis`, `sicherheiten`, `change_of_control` (ja/nein/unbekannt) |
| **leasing** | `id`, `gegenstand`, `rate`, `laufzeit_bis`, `restwert`, `anlage_id` |
| **eventualverbindlichkeit** | `id`, `art` (Bürgschaft, Patronat, Rechtsstreit …), `betrag`, `wahrscheinlichkeit` |
| **bereinigung** | `id`, `art` (Katalog B-01 … B-30, Dokument 5), `jahr` oder `nachhaltig`, `betrag` (+ erhöht das Ergebnis), `stufe` (E2–E6, genau eine), `wirkt_auf` (ergebnis, bruecke, kapitalbedarf), `begruendung`, `beleg[]`, `herkunft` |

### Personal und Führung

| Entität | Schlüsselfelder |
|---|---|
| **mitarbeiter** | `kennung` (MA-01 …, **kein Name**), `funktion`, `qualifikation` (Meister, Techniker, Geselle, Azubi, Helfer, kaufmännisch …), `vollzeitanteil`, `produktiv` (Bool), `eintrittsjahr`, `altersband` (<25, 25–34, 35–44, 45–54, 55–59, 60+), `arbeitgeberkosten_jahr`, `schluesselrolle` (Bool), `abwanderungsrisiko` (gering, mittel, hoch, unbekannt) mit Herkunft, `ruhestand_bis_jahr` (geschätzt aus Band, nur als Annahme), `ueberstunden_saldo`, `resturlaub` |
| **leiharbeit_sub** | `art` (Leiharbeit, Subunternehmer), `anzahl`, `volumen_jahr`, `freistellungsbescheinigung` (Status) |
| **personal_aggregat** | `jahr`, `krankenquote`, `fluktuation`, `offene_stellen`, `weiterbildungstage` (nur aggregiert) |
| **aufgabenzuordnung** | `aufgabe_id` (INH-A01 … A17 und FUE-Rollen), `ausfuehrend` (inhaber, MA-Kennung, extern, niemand), `vertretung` (MA-Kennung oder keine), `dokumentiert` (Bool), `zeitanteil_inhaber` |
| **fuehrungsrolle** | `rolle` (13 Rollen aus Abschnitt 7), `besetzt_durch`, 10 Prüfmerkmale als Noten 0–5 mit Herkunft |
| **fuehrungsbedarf** | `rolle`, `fte`, `vollkosten_jahr`, `einstellung_bis`, `herkunft` (`annahme` mit Quelle der Gehaltsannahme) |

### Kunden, Aufträge, Projekte

| Entität | Schlüsselfelder |
|---|---|
| **kunde** | `kennung` (KD-01 …, Klarnamen optional und nur intern), `segment` (privat, gewerbe, industrie, oeffentlich, bautraeger, gu, hausverwaltung, versicherung), `umsatz{jahr}`, `vertrag` (keiner, rahmen, wartung, service), `laufzeit_bis`, `inhabergebunden` (ja, teilweise, nein, unbekannt), `zahlungsverhalten`, `bonitaet`, `region` |
| **auftrag** | `id`, `kunde`, `klasse` (verbindlich, rahmen_ohne_abruf, muendlich, angebot_offen, erwartet, anfrage), `volumen`, `db_erwartet`, `stunden`, `material`, `start`, `ende`, `zahlungsbedingungen`, `storno_risiko`, `vertragsstrafe`, `preisgleitung` (Bool) |
| **projekt** | `id`, `bezeichnung`, `status` (laufend, abgeschlossen), `auftragswert`, `nachtraege_genehmigt`, `nachtraege_offen`, `kosten_bisher`, `kosten_rest_erwartet`, `abgerechnet`, `abschlaege_erhalten`, `fertigstellungsgrad`, `kalk_stunden`, `ist_stunden`, `kalk_material`, `ist_material`, `abnahme` (Datum/offen), `sicherheitseinbehalt`, `buergschaft`, `vertragsstrafe_risiko`, `terminverzug_tage`, `rechtsstreit` (Bool) |
| **gewaehrleistung** | `id`, `projekt_id`, `art` (Mangel, Schaden, Reklamation, Haftung), `beschreibung`, `frist_bis`, `schaden_min`, `schaden_wahrscheinlich`, `schaden_max`, `wahrscheinlichkeit`, `eintritt_zeitraum`, `versichert` (ja, teilweise, nein, unbekannt), `selbstbeteiligung`, `absicherung` (Maßnahme) |

### Vermögen, Standort, Einkauf

| Entität | Schlüsselfelder |
|---|---|
| **anlage** | `id`, `kategorie` (Fahrzeug, Anhänger, Maschine, Spezialwerkzeug, Messgerät, Gerüst, Hebebühne, Werkstatt, Lager, IT, Sicherheit, Sonstiges), `bezeichnung`, `baujahr`, `anschaffungskosten`, `buchwert`, `marktwert`, `wiederbeschaffungswert`, `zustand` (0–5), `wartung` (0–5), `nutzungsdauer_typisch`, `restnutzung_jahre`, `eigentum` (eigen, leasing, miete, inhaber_privat), `finanzierung_id`, `pruefpflicht_faellig`, `reparaturbedarf`, `auslastung`, `ersatz_jahr` (berechnet oder gesetzt), `notwendig` (Bool; sonst Wachstum) |
| **immobilie** | `id`, `nutzung`, `eigentum` (betrieb, inhaber_privat, schwestergesellschaft, fremd), `miete_ist`, `miete_markt` (mit Quelle), `laufzeit_bis`, `optionen`, `kuendigungsrechte`, `instandhaltungsbedarf`, `altlastenverdacht`, `genehmigung_nutzung`, `flaechen{werkstatt, lager, buero, park}`, `standortnoten` |
| **lager** | `stichtag`, `buchbestand`, `zaehlbestand`, `davon_veraltet`, `davon_beschaedigt`, `eigentumsvorbehalt`, `konsignation` |
| **lieferant** | `kennung`, `kategorie`, `volumen_jahr`, `rabatt`, `bonus`, `skonto`, `zahlungsziel`, `exklusiv` (Bool), `mindestmenge`, `uebertragbar` (ja, nein, unbekannt), `zuverlaessigkeit` |

### Organisation, IT, Recht

| Entität | Schlüsselfelder |
|---|---|
| **prozess** | `prozess_id` (P-01 … P-25), 8 Dimensionen je 0–5 (Dokumentation, Standardisierung, Effizienz, Fehleranfälligkeit (invers), Digitalisierung, Verantwortlichkeit, Vertretbarkeit, Skalierbarkeit), `kopfmonopol` (MA-Kennung oder Inhaber), `verbesserung`, `aufwand` |
| **it_system** | `kategorie` (26 aus Abschnitt 22), `produkt`, `anbieter`, `lizenzmodell`, `uebertragbar`, `datenexport` (ja/nein), `kompatibel_verbund`, `migrationsaufwand_pt`, `kosten_jahr` |
| **pruefpunkt** | `bereich` (recht, handwerksrecht, steuer, versicherung, arbeitsschutz, datenschutz), `punkt_id`, `status` (offen, ok, mangel, kritisch, nicht_anwendbar), `befund`, `wirkung_gesellschafterwechsel`, `fachlich_bestaetigt_von`, `beleg[]` |
| **versicherung** | `art` (13), `deckung`, `selbstbeteiligung`, `ausschluesse`, `schadenquote`, `nachhaftung`, `change_of_control` |

### Bewertung, Risiko, Entscheidung

| Entität | Schlüsselfelder |
|---|---|
| **kriterium_note** | `kriterium_id` (aus `kriterien.csv`) → Wert-Objekt mit `wert` 0–5 |
| **risiko** | `id`, `kategorie` (18), `beschreibung`, `ursache`, `quelle`, `wahrscheinlichkeit` (%), `schaden_erwartet`, `schaden_max_plausibel`, `zeitraum`, `erkennbarkeit`, `gegenmassnahme`, `kosten_gegenmassnahme`, `verantwortlich`, `restrisiko`, `in_wert_beruecksichtigt` (ergebnis, bruecke, kapitalbedarf, nein) |
| **red_flag** | `regel_id` oder manuell, `klasse` (1–5), `status` (verdacht, bestaetigt, ausgeraeumt), `fundstelle`, `begruendung` |
| **bewertungslauf** | `id`, `am`, `parameter` (niedrig/mittel/hoch), `ergebnisse{verfahren: wert}`, `eingaben_hash` (Nachvollziehbarkeit) |
| **synergie** | `id`, `bereich` (6 + negativ), `beschreibung`, `einsparung_jahr`, `umsatz_zusatz`, `ergebnis_zusatz`, `umsetzungskosten`, `dauer_monate`, `wahrscheinlichkeit`, `verantwortlich`, `abhaengigkeiten`, `risiken`, `status` (hypothese, geplant, vertraglich_gesichert, realisiert) |
| **modell_bewertung** | `modell` (14), 14 Merkmale mit Note und Text, `geeignet` (Bool), `voraussetzungen[]` |
| **szenario** | `id`, `typ` (8 Standards, eigene), `schocks{…}`, `ergebnisse_je_jahr` (berechnet) |
| **massnahme** | `id`, `titel`, `prioritaet` (zwingend, hoch, mittel, niedrig), `verantwortlich`, `frist`, `kosten`, `abhaengig_von[]`, `wirkung`, `freigabe` (offen, erfüllt, freigegeben), `nachweis` (dokument_id), `vor_aufnahme` (Bool) |
| **entscheidung** | `status` (9 Werte aus Abschnitt 39), `klassifizierung`, `score`, `begruendung`, `auflagen[]`, `freigaben[{rolle, person, am, votum}]` |
| **integrationsschritt** | `phase` (tag1, d30, d100, m12), `thema`, `verantwortlich`, `frist`, `status`, `zentral_oder_eigenstaendig` |
| **wertsteigerung** | `hebel` (20), `umsatz`, `kosten`, `ergebnis`, `liquiditaet`, `invest`, `dauer`, `wahrscheinlichkeit`, `wertaenderung` (berechnet) |
| **monitoring_monat** | `jahr`, `monat`, Ist-Kennzahlen (16 aus Abschnitt 46), `plan_referenz` |

### Audit Trail

| Feld | Bedeutung |
|---|---|
| `nr` | laufende Nummer |
| `am`, `nutzer`, `rolle` | Zeitpunkt, App-Benutzer, Rolle laut Verbundprofil |
| `aktion` | anlegen, aendern, loeschen, freigeben, entscheiden, import, export |
| `pfad` | betroffenes Feld (z. B. `bereinigung/B-07`) |
| `alt`, `neu` | Werte (bei Dateiinhalten nur Prüfsumme) |
| `kommentar` | Pflicht bei Freigabe, Entscheidung und Änderung von Gewichten |
| `vorher_hash`, `hash` | SHA-256-Kette. Eine nachträgliche Änderung an älteren Einträgen ist beim Laden erkennbar. |

## 2.5 Entitäten des Verbundprofils

| Entität | Schlüsselfelder |
|---|---|
| **zielprofil** | alle Grenzwerte aus Abschnitt 4: gewerke[], zielregionen[], max_entfernung_km, umsatz_min/max, ma_min/max, ebitda_marge_min, nettoverschuldung_max_x_ebitda, beteiligungsformen[], invest_max, fuehrungsebene_min, kundenstruktur, kompetenzen[], wachstumsziele, integrationskapazitaet_pt_jahr, risikobereitschaft (gering/mittel/hoch), kultur_min, digital_min, ausschlusskriterien[] |
| **gewichte** | 14 Bereiche (Standard aus Abschnitt 38), Varianten je Aufnahmeform (Kooperation), Anpassungen je Cluster |
| **schwellen** | Klassifizierung (Abschnitt 39), Datenqualitäts-Mindestwerte, Red-Flag-Grenzen, Monitoring-Abweichungen |
| **parameter** | Bewertungsparameter niedrig/mittel/hoch (Basiszins, Risikozuschläge, Wachstum, Steuersatz typisiert, Unternehmerlohn-Ansätze je Gewerk) – jeweils mit Quelle und Stand |
| **vergleichsdaten** | Benchmarks und Transaktionen: `kennzahl`, `cluster`, `groessenklasse`, `region`, `wert`/`quartile`, `n`, `quelle`, `stand`. **Ohne Quelle nicht verwendbar.** |
| **rollen** | App-Benutzername → Rollen (Abschnitt 48) |
| **gesellschaft** | bestehende Verbundunternehmen: Gewerk, Region, Umsatz, Ergebnis, MA, Kunden-Segmente, Lieferanten, Software, freie Kapazität, Innenumsätze |
| **kapazitaet** | Integrationsteam in Personentagen je Quartal, Kapitalrahmen, Liquiditätsreserve |
| **historie** | Erkenntnisse aus abgeschlossenen Aufnahmen (Plan-Ist-Abweichungen) zur Kalibrierung |
| **audit** | wie in der Akte |

## 2.6 Beziehungen (vereinfacht)

```
Verbundprofil 1 ──< Akte (nur über Upload verknüpft, Akte speichert verbund_id und Profilversion)
Akte 1 ──< Dokument ──< Beleg-Verweise aus Antwort, Bereinigung, Kriterium, Risiko, Massnahme
Akte 1 ──< Mitarbeiter ──< Aufgabenzuordnung >── Aufgabe (Katalog)
Akte 1 ──< Kunde ──< Auftrag ;  Akte 1 ──< Projekt ──< Gewährleistung
Akte 1 ──< Risiko >── Red Flag (optional) ;  Risiko ──< Massnahme
Akte 1 ──< Bewertungslauf ;  Akte 1 ──< Szenario ;  Akte 1 ──< Synergie
Akte 1 ──< Audit-Eintrag (Hash-Kette)
```
