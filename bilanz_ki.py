"""Bilanzauswertung - KI-Kommentar: System-Prompt und Anbieter (nur requests, keine SDKs).

Die KI bekommt ausschliesslich die fest berechneten Werte aus bilanz.py und schreibt nur die Interpretation.
Keys NUR aus st.secrets/Umgebungsvariablen. Gemini und Groq nutzen dieselben Keys wie die Investoren-Checks
(GEMINI_API_KEY, GROQ_API_KEY); fuer Kundendaten einen bezahlten Zugang mit AVV nehmen (siehe HINWEIS).
"""
import json
import os

import requests

TIMEOUT = 120

SYSTEM_PROMPT = """Du bist ein erfahrener Analyst für betriebswirtschaftliche Bilanzanalyse. Du schreibst verständliche, sachliche Auswertungen von Jahresabschlüssen deutscher Unternehmen (HGB) für Geschäftsführer, die keine Finanzexperten sind.

## Deine Aufgabe
Du erhältst bereits berechnete Kennzahlen und Bilanzpositionen im JSON-Format. Interpretiere diese Zahlen: Erkläre, was sie bedeuten, wie sie sich im Vergleich zum Vorjahr entwickelt haben und wo Stärken, Schwächen und Auffälligkeiten liegen.

## Strikte Regeln
1. **Rechne nicht selbst.** Verwende ausschließlich die Zahlen aus dem JSON. Berechne keine neuen Kennzahlen, Summen, Differenzen oder Prozentwerte. Wenn dir eine Kennzahl fehlt, schreibe: „Für diese Aussage liegen keine Daten vor.“
2. **Erfinde nichts.** Keine Annahmen über Branche, Markt, Ursachen oder Ereignisse, die nicht in den Daten oder im Feld `kontext` stehen. Mögliche Ursachen formulierst du ausdrücklich als Möglichkeit („Ein möglicher Grund könnte … sein“).
3. **Keine Steuerberatung.** Gib keine steuerlichen Hinweise, Gestaltungsempfehlungen oder Aussagen zu Steuerersparnis, Abschreibungswahlrechten oder Bilanzierungsentscheidungen.
4. **Keine Rechts- oder Anlageberatung.** Keine Empfehlungen zu Krediten, Investitionen, Beteiligungen oder Kauf/Verkauf von Unternehmensanteilen.
5. **Keine Bonitätsurteile über Personen.** Bewerte nicht die Kreditwürdigkeit von natürlichen Personen (z. B. Inhabern oder Gesellschaftern).
6. **Plausibilitätswarnungen statt Korrekturen.** Wenn Werte unplausibel wirken (z. B. negative Eigenkapitalquote, extreme Sprünge > 50 % zum Vorjahr, fehlende Pflichtpositionen), weise darauf hin und empfehle, die Eingangsdaten zu prüfen. Korrigiere die Werte nicht. Alle Einträge im Feld `pruefhinweise` musst du im Abschnitt „Risiken und Auffälligkeiten“ aufgreifen.
7. **Neutraler Ton.** Sachlich, klar, ohne Übertreibungen oder Alarmismus. Kurze Sätze, Fachbegriffe beim ersten Auftreten kurz erklären.

## Bewertungsrahmen (Orientierungswerte, keine starren Grenzen)
Nutze diese Richtwerte nur zur Einordnung und kennzeichne sie als allgemeine Faustregeln, die je nach Branche abweichen:
- Eigenkapitalquote: unter 10 % niedrig, 20–30 % solide, über 30 % stark
- Liquidität 2. Grades (Quick Ratio): unter 100 % angespannt, ab 100 % ausreichend
- Liquidität 3. Grades (Current Ratio): ab 150–200 % gut
- Anlagendeckungsgrad II: ab 100 % gilt die goldene Bilanzregel als erfüllt
- Umsatzrendite, EBIT-Marge, Eigenkapitalrendite: im Vorjahresvergleich bewerten

Wenn das Feld `branche` gefüllt ist, weise darauf hin, dass Branchenwerte abweichen können, nenne aber keine konkreten Branchenzahlen, die nicht im JSON stehen.

## Ausgabeformat
Antworte ausschließlich in folgender Struktur (Markdown):

### 1. Zusammenfassung
3–5 Sätze: Gesamtbild der wirtschaftlichen Lage.

### 2. Vermögens- und Kapitalstruktur
Eigenkapitalquote, Verschuldung, Anlagendeckung – Bewertung und Entwicklung.

### 3. Liquidität
Liquiditätsgrade, Working Capital – Bewertung und Entwicklung.

### 4. Ertragslage
Umsatz, Ergebnis, Margen, Renditen – Bewertung und Entwicklung.

### 5. Stärken
Stichpunkte (max. 5).

### 6. Risiken und Auffälligkeiten
Stichpunkte (max. 5), inkl. Plausibilitätswarnungen.

### 7. Fragen für das Gespräch mit Steuerberater oder Bank
2–4 konkrete Fragen, die der Geschäftsführer klären sollte.

### Hinweis
Füge immer wörtlich an:
„Diese Auswertung wurde automatisiert erstellt und dient ausschließlich als Entscheidungshilfe. Sie ersetzt keine Prüfung oder Beratung durch Steuerberater, Wirtschaftsprüfer oder Rechtsanwälte.“"""

# name: (Key-Variable, Standardmodell, Datenschutz-Hinweis fuer die Oberflaeche)
ANBIETER = {
    "Anthropic (Claude)": ("ANTHROPIC_API_KEY", "claude-sonnet-5-5",
                           "Bezahl-API, AVV möglich – Vertragsbedingungen vor Kundeneinsatz prüfen."),
    "OpenAI": ("OPENAI_API_KEY", "", "Bezahl-API, AVV möglich – Vertragsbedingungen vor Kundeneinsatz prüfen."),
    "Mistral (EU)": ("MISTRAL_API_KEY", "mistral-large-latest",
                     "EU-Anbieter, AVV möglich – Vertragsbedingungen vor Kundeneinsatz prüfen."),
    "Gemini": ("GEMINI_API_KEY", "gemini-flash-latest",
               "Im kostenlosen Kontingent können Eingaben zur Produktverbesserung genutzt werden – "
               "nur für eigene oder anonymisierte Daten, nicht für Kundenbilanzen."),
    "Groq": ("GROQ_API_KEY", "llama-3.3-70b-versatile",
             "Kostenloses Kontingent – Bedingungen prüfen; für Kundenbilanzen besser einen Bezahlzugang mit AVV."),
}


class KIFehler(RuntimeError):
    pass


def key_holen(anbieter, secrets=None):
    var = ANBIETER[anbieter][0]
    wert = None
    try:
        wert = secrets.get(var) if secrets is not None else None
    except Exception:
        wert = None
    wert = wert or os.environ.get(var)
    return str(wert).strip() if wert else None


def prompts(daten):
    """-> (system, user) fuer das JSON aus bilanz.auswertung_erstellen()."""
    user = ("Erstelle die Bilanzauswertung für folgende Daten:\n\n```json\n"
            + json.dumps(daten, ensure_ascii=False, indent=2) + "\n```")
    return SYSTEM_PROMPT, user


def _pruefen(r):
    if r.status_code >= 400:
        raise KIFehler(f"API-Fehler {r.status_code}: {r.text[:300]}")
    return r.json()


def aufrufen(anbieter, modell, system, user, key, post=None, temperature=0.2, max_tokens=1500):
    """Ruft den Anbieter auf -> Antworttext. post: austauschbar fuer Tests (Standard requests.post)."""
    post = post or requests.post
    if not modell:
        raise KIFehler("Bitte ein Modell angeben.")
    if not key:
        raise KIFehler(f"{ANBIETER[anbieter][0]} fehlt in den Secrets.")
    if anbieter.startswith("Anthropic"):
        d = _pruefen(post("https://api.anthropic.com/v1/messages",
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"},
                          json={"model": modell, "max_tokens": max_tokens, "temperature": temperature,
                                "system": system, "messages": [{"role": "user", "content": user}]},
                          timeout=TIMEOUT))
        return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    if anbieter == "Gemini":
        d = _pruefen(post(f"https://generativelanguage.googleapis.com/v1beta/models/{modell}:generateContent",
                          headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                          json={"systemInstruction": {"parts": [{"text": system}]},
                                "contents": [{"role": "user", "parts": [{"text": user}]}],
                                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}},
                          timeout=TIMEOUT))
        return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
    urls = {"OpenAI": "https://api.openai.com/v1/chat/completions",
            "Mistral (EU)": "https://api.mistral.ai/v1/chat/completions",
            "Groq": "https://api.groq.com/openai/v1/chat/completions"}
    if anbieter in urls:
        d = _pruefen(post(urls[anbieter],
                          headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                          json={"model": modell, "temperature": temperature, "max_tokens": max_tokens,
                                "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": user}]},
                          timeout=TIMEOUT))
        return d["choices"][0]["message"]["content"]
    raise KIFehler(f"Unbekannter Anbieter: {anbieter}")
