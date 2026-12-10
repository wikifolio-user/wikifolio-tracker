# 09 – Berechtigungs- und Sicherheitskonzept

## 9.1 Schutzziele

Die Akten enthalten vertrauliche Daten eines Betriebs, der gekauft werden soll,
sowie interne Kaufpreisgrenzen und Verhandlungsstrategien. Daraus folgen:

1. Kein Abfluss nach außen: **keine KI-Dienste, keine Netzwerkaufrufe** in den
   Handwerk-Modulen; keine Fehlermeldungen mit Inhalten an externe Dienste.
2. Keine Speicherung auf dem Server: Daten existieren nur in der verschlüsselten
   Datei beim Nutzer und während der Sitzung im Arbeitsspeicher.
3. Trennung intern/extern: Der Inhaber sieht nur, was für ihn exportiert wird.
4. Nachvollziehbarkeit: Jede relevante Änderung und Freigabe ist protokolliert.

## 9.2 Technische Maßnahmen

| Maßnahme | Umsetzung |
|---|---|
| Verschlüsselung | AES-256-GCM, Schlüssel aus Passwort über scrypt (n = 2^15, r = 8, p = 1), Salt und Nonce zufällig je Speichern, AAD = Magic + Schemaversion (02). Bibliothek `cryptography` (neu in `requirements.txt`). |
| Zwei Schutzebenen | Die Akte hat einen **Prüfteil** und einen **Bewertungsteil**. Grenzpreis, Verhandlungsstrategie, Kaufpreisszenarien und Entscheidungsvorlage liegen im Bewertungsteil, der mit einem **zweiten Passwort** verschlüsselt ist. Wer nur das erste Passwort hat (z. B. technischer Prüfer), kann prüfen, aber keine Preisgrenzen sehen. |
| Passwortregeln | Mindestens 12 Zeichen; Warnung bei schwachen Passwörtern; kein Speichern, keine Wiederherstellung (Hinweis in der Oberfläche). |
| Kein Server-Speicher | Kein Schreiben in Repo, Datenbank, Cache oder Logdateien. `st.session_state` nur für die laufende Sitzung; Knopf „Akte schließen“ leert den Zustand. |
| Kein Netzwerk | Automatischer Test (wie `test_firmenwert.py`): Die Module `handwerk/*.py` und `handwerk_ui.py` dürfen weder `requests`, `urllib`, `httpx`, `socket` noch URLs oder KI-Anbieter enthalten. |
| Keine Fehlerberichte nach außen | Die Ansicht wird von `notify_app_error` ausgenommen (wie die Bilanzauswertung). Fehler werden nur lokal angezeigt, ohne Daten. |
| Integrität | GCM-Tag gegen Manipulation der Datei; Audit Trail als SHA-256-Hash-Kette (jeder Eintrag enthält den Hash des vorigen). Eine gebrochene Kette wird beim Öffnen gemeldet. |
| Uploads | Nur erlaubte Dateitypen (PDF, Excel, CSV, Bilder); Größenlimit; keine Ausführung, keine Makros; Parsing mit den vorhandenen Importern. |
| Exporte | Inhaber-Export über **Positivliste**; interne Exporte mit Vermerk „Vertraulich – intern“. Optional Passwortschutz für PDF (pypdf). |

## 9.3 Rollen

Rollen laut Aufgabe; Zuordnung App-Benutzer → Rolle im Verbundprofil.

| Rolle | Prüfteil lesen | Prüfteil ändern | Bewertungsteil | Freigaben | Verbundprofil |
|---|---|---|---|---|---|
| Geschäftsführung Gruppe | ja | ja | ja | Stufen 2, 7, 8, 9, 10; Entscheidung | lesen |
| Beteiligungsmanager | ja | ja | ja | Stufen 1, 3, 6 | lesen |
| Unternehmensprüfer | ja | ja | nein (Ergebnis-Score ja) | Stufen 4, 5 | – |
| Finanzanalyst | ja | Finanzen, Bewertung | ja | Stufe 6, Modul Finanzen | – |
| Steuerberater | Steuern, Finanzen | Prüfpunkte ST-* | nein | Prüfpunkte Steuern | – |
| Technischer Prüfer | Anlagen, Besichtigung, Prozesse | diese Module | nein | Modul Technik | – |
| Personalverantwortlicher | Personal, Kultur, Führung | diese Module | nein | Modul Personal | – |
| Integrationsmanager | ja | Integration, Maßnahmen | nein | Integrationsschritte | – |
| Unternehmensinhaber | **kein Zugang zur Anwendung**; erhält nur Exporte (Fragebogen, Anforderungsliste) | – | – | – | – |
| Administrator | nein (ohne Passwort) | – | – | – | ändern |

### Ehrliche Grenzen der Rollentrennung

- Die Rollen in der Anwendung steuern Sicht und Freigabeknöpfe. **Kryptografisch
  getrennt** sind nur der Prüfteil und der Bewertungsteil (zwei Passwörter).
  Wer beide Passwörter und die Datei hat, kann technisch alles lesen.
- Ein Admin des Dashboards kann den Code ändern. Schutz der Akteninhalte ergibt
  sich nur aus der Verschlüsselung, nicht aus Rollen.
- Für eine echte Mandantentrennung mit Serverdatenbank wäre ein anderes System
  nötig; das wurde bewusst nicht gewählt (Entscheidung „verschlüsselte Aktendatei“).

## 9.4 Datenschutz (personenbezogene Daten)

- **Zweckbindung**: Zweck und Rechtsgrundlage je Akte erfassen (NDA-05);
  ohne diesen Eintrag lässt sich Stufe 3 nicht freigeben.
- **Datenminimierung**: Mitarbeiter nur als Kennung mit Altersband; Krankenstand
  nur aggregiert; Kundennamen optional; Gesundheitsangaben zum Inhaber nur
  freiwillig. Gespräche nur mit Einverständnis, anonym ausgewertet.
- **Löschung**: Knopf „Personenbezogene Daten entfernen“ ersetzt nach Abschluss
  (Absage oder 12 Monate nach Integration, konfigurierbar) alle Kennungsdetails
  durch Aggregate. Der Audit Trail vermerkt die Löschung, nicht die Inhalte.
- **Auskunft**: Export aller Daten zu einer Kennung ist möglich.
- Hinweis: Diese Maßnahmen ersetzen keine Prüfung durch Datenschutzbeauftragte
  oder Rechtsberatung.

## 9.5 Audit Trail

Protokolliert werden: Anlegen/Ändern/Löschen von Werten (alt → neu), Status- und
Herkunftsänderungen, Übersteuerungen von Noten, Stufen- und Modulfreigaben,
Entscheidungen, Exporte (Art, Empfänger-Rolle), Öffnen mit gebrochener Kette.
Je Eintrag: Zeitpunkt, App-Benutzer, Rolle, Objekt, Änderung, Begründung, Hash.
Das Protokoll lässt sich nicht bearbeiten, nur exportieren.

## 9.6 Restrisiken

| Risiko | Behandlung |
|---|---|
| Passwort vergessen | Daten unwiederbringlich; Hinweis beim Anlegen; Empfehlung Passwortmanager |
| Datei geht verloren | Nutzer verantwortet Ablage; Hinweis „nicht gespeicherte Änderungen“ |
| Mehrere Bearbeiter gleichzeitig | Keine Zusammenführung in Etappe 1–5; „Version“ und „zuletzt geändert von“ in der Akte; beim Öffnen einer älteren Version Warnung |
| Streamlit-Server sieht Daten im Speicher | unvermeidbar bei Server-App; kein Logging, kein Persistieren; Betreiber des Hostings ist zu berücksichtigen |
