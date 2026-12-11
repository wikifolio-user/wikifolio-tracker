"""Datenschutzhinweis der App (fuer alle sichtbar: Anmeldeseite und Menue "Hilfe").

Beschreibt nur, was der Code tatsaechlich tut (Stand: siehe STAND). Name und Kontakt des Verantwortlichen stehen
NICHT im Code, sondern in den Streamlit-Secrets:

    [datenschutz]
    verantwortlicher = "Vorname Nachname"
    kontakt = "E-Mail-Adresse"

Fehlen sie, zeigt der Hinweis einen deutlich markierten Platzhalter. Keine Rechtsberatung - bei geschaeftlicher
Nutzung pruefen lassen. Wer neue Dienste anbindet (Netzwerkaufrufe, Speicherorte), passt diesen Text mit an.
"""

STAND = "Dezember 2026"
PLATZHALTER = "⚠️ noch nicht eingetragen (Secrets: [datenschutz])"


def angaben(st):
    """(verantwortlicher, kontakt) aus den Secrets; leere Werte -> Platzhalter."""
    try:
        d = st.secrets.get("datenschutz", {}) or {}
        v, k = str(d.get("verantwortlicher", "") or "").strip(), str(d.get("kontakt", "") or "").strip()
    except Exception:  # noqa: BLE001 - ohne Secrets-Datei laeuft die App lokal weiter
        v = k = ""
    return v or PLATZHALTER, k or PLATZHALTER


ABSCHNITTE = [
    ("Wer ist verantwortlich?", """
Verantwortlich für diese private Anwendung ist: **{verantwortlicher}** – Kontakt: **{kontakt}**.
Die App ist nicht öffentlich: Inhalte sieht nur, wer vom Betreiber ein Benutzerkonto erhalten hat.
"""),
    ("Hosting und Server-Protokolle", """
Die App läuft auf **Streamlit Community Cloud** (Snowflake Inc., USA). Beim Aufruf verarbeitet der Hoster technisch
notwendige Verbindungsdaten wie IP-Adresse, Zeitpunkt und Browserangaben in eigenen Protokollen. Darauf hat der
Betreiber keinen Einfluss; es gilt ergänzend die Datenschutzerklärung von Snowflake/Streamlit.
"""),
    ("Anmeldung und Benutzerkonto", """
- Gespeichert werden je Konto: **Benutzername, Passwort nur als Hash** (PBKDF2, nie im Klartext), freigegebene
  Ansichten, aktiv/gesperrt und das **Datum der letzten Anmeldung** (ohne Uhrzeit). Die Chronik erhält höchstens einen
  Eintrag „Anmeldung“ je Benutzer und Tag.
- **Fehlversuche** werden zum Schutz vor Passwort-Raten je Benutzername und je IP-Adresse gezählt – nur im
  Arbeitsspeicher des Servers, nie gespeichert; nach einem Neustart sind sie weg.
- **„Angemeldet bleiben“**: Nur wenn du den Haken setzt, legt die App ein signiertes Cookie mit Benutzername,
  Ablaufdatum und einem Passwort-Fingerabdruck ab. Abmelden, Passwortwechsel oder Ablauf machen es ungültig.
  Darüber hinaus nutzt Streamlit technisch notwendige Cookies für die Sitzung. Es gibt **kein Tracking und keine
  Werbe-Cookies** durch den Betreiber.
"""),
    ("Deine Eingaben und wo sie liegen", """
Was du in der App speicherst (z. B. Depotpositionen, Beobachtungsliste, Rechner-Eingaben, Pyramiden, Notizen),
liegt in einem eigenen Ordner je Benutzer in einem **privaten GitHub-Repository** (GitHub Inc., USA) des Betreibers.
Der Betreiber kann technisch darauf zugreifen. Gelöschte Daten bleiben noch eine Zeit in der Versionsgeschichte
und in den monatlichen Sicherungen – nach spätestens rund **3 Monaten** sind sie auch dort entfernt.

Ausnahmen, die **nicht** auf dem Server gespeichert werden:
- **Handwerksbewertung**: Akten werden im Browser-Sitzungsspeicher bearbeitet und nur als **verschlüsselte Datei**
  bei dir heruntergeladen; es gibt dort keine KI- und keine Netzwerkaufrufe.
- **Bilanzauswertung**: hochgeladene Abschlüsse werden nur für die laufende Sitzung verarbeitet.
"""),
    ("Weitere Dienste", """
- **Kurs- und Marktdaten** (z. B. Yahoo Finance, Lang & Schwarz, Fear-&-Greed-Index) ruft der Server ab. Dabei
  werden nur Wertpapierkennungen übertragen, keine Angaben zu dir.
- **Discord**: Kursalarme und technische Fehlermeldungen gehen an einen Discord-Kanal des Betreibers
  (Discord Inc., USA). Fehlermeldungen werden vorher um Zugangsdaten bereinigt.
- **KI-Auswertungen** (Google Gemini bzw. Groq, USA) laufen nur auf ausdrücklichen Knopfdruck und nur in einzelnen
  Bereichen, überwiegend für den Betreiber selbst. Gesendet wird, was der jeweilige Bereich anzeigt (z. B.
  öffentliche Unternehmensdaten). Die Handwerksbewertung nutzt keine KI.
- **Schriften und App-Symbol**: Dein Browser lädt die Schriftarten von **Google Fonts** (Google, USA) und das
  App-Symbol von GitHub. Dabei erhalten diese Anbieter deine IP-Adresse.
- In Bereichen **nur für den Betreiber** (z. B. YouTube, Gesundheit) kommen weitere Dienste hinzu, etwa die
  YouTube-API, Open Food Facts und Openverse. Andere Benutzer haben auf diese Bereiche keinen Zugriff.

Bei Anbietern in den USA können Daten in ein Drittland übermittelt werden; maßgeblich sind die Datenschutzbestimmungen
des jeweiligen Anbieters.
"""),
    ("Zweck und Rechtsgrundlage", """
Die Daten werden verarbeitet, um dir die App bereitzustellen (Art. 6 Abs. 1 lit. b DSGVO) und sie sicher zu
betreiben – etwa Schutz vor Passwort-Raten und Fehlersuche (Art. 6 Abs. 1 lit. f DSGVO). Eine Weitergabe zu Werbe-
oder anderen Zwecken findet nicht statt.
"""),
    ("Deine Rechte", """
Du kannst **Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit** verlangen und der Verarbeitung
**widersprechen** (Art. 15–21 DSGVO). Wende dich dafür an den oben genannten Kontakt; dein Konto und deine Daten
werden auf Wunsch gelöscht. Außerdem kannst du dich bei einer **Datenschutz-Aufsichtsbehörde** beschweren.
"""),
]


def markdown(verantwortlicher=PLATZHALTER, kontakt=PLATZHALTER):
    teile = [f"### {t}\n{x.strip().format(verantwortlicher=verantwortlicher, kontakt=kontakt)}" for t, x in ABSCHNITTE]
    return "\n\n".join(teile) + f"\n\n*Stand: {STAND}. Keine Rechtsberatung.*"


def seite(st, ueberschrift=True):
    v, k = angaben(st)
    if ueberschrift:
        st.markdown("## 🔒 Datenschutzhinweis")
    if PLATZHALTER in (v, k):
        st.warning("Name und Kontakt des Verantwortlichen sind noch nicht eingetragen – in den Streamlit-Secrets "
                   "unter `[datenschutz]` die Werte `verantwortlicher` und `kontakt` setzen.")
    st.markdown(markdown(v, k))
