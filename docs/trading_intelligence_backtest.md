# Trading Intelligence – BUY/SHORT-Trigger (5/15/30/60 Minuten, Tag)

Erstellt am 2026-11-28. Walk-Forward: Gewichte und Schwellen monatlich nur aus der Vergangenheit; jeder Trigger ist damit „out of sample“. Ab 2019-01-01 zusätzlich getrennt. Intraday-Historie: HistData.com (Minutendaten, CFD/Indikation, ab 11/2010) + Yahoo für die jüngsten Tage; Tag: Yahoo (Index) ab 1990. Ergebnis je Trigger: Rendite ab der nächsten Kerze bis zum Schluss nach dem Horizont, ohne Kosten.

## ^NDX

| Ebene | Horizont | Daten ab | Trigger | Long: n / Treffer / Ø (Basis) | Short: n / Treffer / Ø (Basis) | ab 2019 Long | ab 2019 Short | Wächter L/S |
|---|---|---|---|---|---|---|---|---|
| 5m | 1 Stunde | 2011-01-03 | 1288 | 495 / 49 % / -0.02 % (53 %, +0.01 %) | 793 / 50 % / +0.01 % (46 %, -0.01 %) | 44 / 57 % / -0.01 % (54 %, +0.01 %) | 393 / 52 % / +0.02 % (46 %, -0.01 %) | unzuverlässig / zuverlässig |
| 15m | 2 Stunden | 2011-01-03 | 890 | 513 / 56 % / +0.05 % (55 %, +0.02 %) | 377 / 47 % / -0.02 % (45 %, -0.02 %) | 250 / 56 % / +0.06 % (55 %, +0.02 %) | 150 / 47 % / -0.06 % (45 %, -0.02 %) | unzuverlässig / unzuverlässig |
| 30m | 4 Stunden | 2011-01-03 | 458 | 180 / 53 % / +0.01 % (55 %, +0.04 %) | 278 / 41 % / -0.03 % (44 %, -0.04 %) | 112 / 57 % / +0.11 % (55 %, +0.05 %) | 132 / 39 % / +0.00 % (45 %, -0.05 %) | unzuverlässig / unzuverlässig |
| 60m | ca. 1 Handelstag | 2011-01-03 | 305 | 110 / 60 % / +0.28 % (56 %, +0.06 %) | 195 / 47 % / +0.01 % (44 %, -0.06 %) | 48 / 46 % / -0.02 % (55 %, +0.07 %) | 103 / 47 % / -0.10 % (45 %, -0.07 %) | unzuverlässig / unzuverlässig |
| 1d | 20 Handelstage | 1990-01-02 | 123 | 50 / 60 % / +0.75 % (63 %, +1.21 %) | 73 / 30 % / -1.61 % (37 %, -1.21 %) | 10 / 50 % / -0.33 % (67 %, +1.59 %) | 22 / 23 % / -1.67 % (33 %, -1.59 %) | zuverlässig / unzuverlässig |

**Gesamt-Trigger (mind. 3 Ebenen gleichgerichtet, ab 2011-01-03):** 4 Trigger · Long nach 1 Std.: 3 / 67 % / +0.14 %; bis Schluss nächster Tag: 33 % / -0.93 % · Short nach 1 Std.: 1 / 100 % / +0.56 %; nächster Tag: 100 % / +1.37 %

## ^GDAXI

| Ebene | Horizont | Daten ab | Trigger | Long: n / Treffer / Ø (Basis) | Short: n / Treffer / Ø (Basis) | ab 2019 Long | ab 2019 Short | Wächter L/S |
|---|---|---|---|---|---|---|---|---|
| 5m | 1 Stunde | 2011-01-03 | 1164 | 391 / 44 % / -0.04 % (51 %, +0.01 %) | 773 / 46 % / -0.02 % (48 %, -0.01 %) | 10 / 40 % / -0.07 % (52 %, +0.02 %) | 257 / 44 % / -0.05 % (48 %, -0.02 %) | unzuverlässig / unzuverlässig |
| 15m | 2 Stunden | 2011-01-03 | 752 | 351 / 52 % / +0.03 % (52 %, +0.02 %) | 401 / 47 % / -0.04 % (48 %, -0.02 %) | 197 / 53 % / +0.05 % (53 %, +0.03 %) | 93 / 42 % / -0.07 % (47 %, -0.03 %) | zuverlässig / unzuverlässig |
| 30m | 4 Stunden | 2011-01-03 | 506 | 216 / 56 % / +0.12 % (53 %, +0.04 %) | 290 / 46 % / -0.00 % (47 %, -0.04 %) | 100 / 55 % / +0.12 % (54 %, +0.06 %) | 106 / 46 % / -0.02 % (46 %, -0.06 %) | zuverlässig / unzuverlässig |
| 60m | ca. 1 Handelstag | 2011-01-03 | 313 | 185 / 50 % / -0.25 % (53 %, +0.07 %) | 128 / 40 % / -0.14 % (46 %, -0.07 %) | 83 / 51 % / -0.39 % (54 %, +0.10 %) | 28 / 32 % / -0.44 % (45 %, -0.10 %) | zuverlässig / unzuverlässig |
| 1d | 20 Handelstage | 1990-01-02 | 116 | 55 / 73 % / +1.82 % (60 %, +0.75 %) | 60 / 37 % / -0.65 % (40 %, -0.75 %) | 19 / 63 % / +1.61 % (62 %, +0.98 %) | 12 / 58 % / +3.21 % (38 %, -0.98 %) | zuverlässig / zuverlässig |

**Gesamt-Trigger (mind. 3 Ebenen gleichgerichtet, ab 2011-01-03):** 3 Trigger · Long nach 1 Std.: 1 / 100 % / +0.02 %; bis Schluss nächster Tag: 0 % / -1.87 % · Short nach 1 Std.: 2 / 0 % / -0.49 %; nächster Tag: 50 % / +0.77 %

Trefferquote = Anteil der Trigger mit positivem Ergebnis in Signalrichtung; Basis = jede Kerze derselben Zeit in derselben Richtung. Keine Anlageberatung.


# Trading Intelligence – Kombi-Signale (Vergangenheitsprüfung)

Erstellt am 2026-11-28. Geprüft: 8124 Kombinationen (Signal allein, Signal + 1–2 Marktzustände, zwei Signale innerhalb von 3 Tagen) über 43 Werte. Lernzeitraum bis 2019-01-01, Test ab 2019-01-01. Ergebnis je Fall: Rendite nach 20 Handelstagen nach Kosten, je Wert höchstens ein Fall alle 20 Tage.

- Lernzeitraum bestanden (mind. 40 Fälle, t ≥ 3.0, im Plus): **4**
- Zusätzlich im Testzeitraum bestätigt (mind. 15 Fälle, t ≥ 1.65, im Plus): **1** → automatische Kombi-Signale

| Richtung | Kombination | Lern: Fälle | Lern: Ø | Test: Fälle | Test: Ø | Test: positiv | Basis | NDX | DAX |
|---|---|---|---|---|---|---|---|---|---|
| long | Extrem unter Mittelwert + RSI < 35 + mehr als 10 % unter EMA 200 | 183 | +4.8 % | 110 | +6.4 % | 66 % | 59 % | 17 / +4.6 % | 18 / +2.9 % |
| short (nur Lern) | Bollinger M-Top (bestätigt) + MACD > 0 | 271 | +0.2 % | 207 | -1.2 % | 35 % | 39 % | 17 / -0.1 % | 20 / +0.3 % |
| long (nur Lern) | Rücksetzer im Trend + RSI < 35 + über EMA 200 | 386 | +2.2 % | 302 | +2.2 % | 64 % | 59 % | 42 / +2.1 % | 34 / +1.8 % |
| long (nur Lern) | Doppelboden + MACD > 0 + mehr als 10 % über EMA 200 | 295 | +2.6 % | 300 | +1.7 % | 55 % | 59 % | 35 / +2.5 % | 15 / -0.3 % |

Bei so vielen geprüften Kombinationen besteht auch Zufall manchmal den Lernzeitraum – deshalb die strenge Schwelle und die getrennte Prüfung. Keine Anlageberatung.


# Trading Intelligence – Umkehrsignale je Index

Testzeitraum ab 2019-01-01 (Out-of-Sample), bestätigte Stufe; Trades mit Stop/Ziel 2/60 Tage nach Kosten. „alle Werte“ = gesamtes Untersuchungsuniversum zum Vergleich (mehr Fälle). Wenige Trades sind nicht aussagekräftig.

## Nasdaq 100

| Signal | Trades | Trefferquote | Ø R | alle Werte: Trades | alle Werte: Ø R |
|---|---|---|---|---|---|
| L_bollinger | 1 | 100 % | +1.01 R | 49 | +0.45 R |
| S_bollinger | 1 | 0 % | -1.01 R | 50 | -0.42 R |
| L_bollinger_w | 0 | – | – | 31 | +0.43 R |
| S_bollinger_m | 1 | 0 % | -1.01 R | 45 | -0.42 R |
| S_ausbruch | 0 | – | – | 5 | -0.35 R |
| L_umkehrkerze | 0 | – | – | 45 | -0.04 R |
| S_umkehrkerze | 8 | 12 % | -0.63 R | 155 | -0.08 R |
| L_doppel | 2 | 50 % | +0.63 R | 52 | +0.18 R |
| S_doppel | 0 | – | – | 57 | -0.09 R |
| S_macd | 0 | – | – | 10 | -0.66 R |
| L_insel | 0 | – | – | 116 | +0.27 R |
| S_insel | 0 | – | – | 73 | -0.12 R |
| L_vix | 7 | 57 % | +0.88 R | 21 | -0.14 R |
| S_vix | 4 | 75 % | +0.62 R | 19 | +0.11 R |
| L_kapitulation | 0 | – | – | 1 | -1.15 R |
| L_divergenz | 0 | – | – | 15 | +0.70 R |
| L_spring | 3 | 67 % | +0.55 R | 78 | +0.14 R |
| L_rueckeroberung | 2 | 100 % | +1.62 R | 121 | +0.31 R |
| L_struktur | 3 | 33 % | -0.22 R | 305 | +0.27 R |
| L_kaufdruck | 0 | – | – | 83 | +0.42 R |
| L_ausbruch | 0 | – | – | 38 | +0.59 R |
| L_ruecksetzer | 11 | 45 % | +0.11 R | 400 | +0.14 R |
| L_mittelwert | 1 | 0 % | -1.49 R | 33 | +0.21 R |
| S_uebertreibung | 0 | – | – | 12 | -0.37 R |
| S_divergenz | 0 | – | – | 27 | -0.57 R |
| S_volumenschwaeche | 0 | – | – | 5 | +0.22 R |
| S_upthrust | 2 | 50 % | +0.19 R | 72 | -0.02 R |
| S_ablehnung | 1 | 0 % | -1.01 R | 83 | -0.28 R |
| S_bruch | 1 | 100 % | +0.93 R | 91 | -0.08 R |
| S_struktur | 5 | 40 % | -0.14 R | 220 | -0.18 R |
| S_erholung | 3 | 33 % | -0.52 R | 109 | -0.21 R |
| S_mittelwert | 0 | – | – | 12 | -0.22 R |

## DAX 40

| Signal | Trades | Trefferquote | Ø R | alle Werte: Trades | alle Werte: Ø R |
|---|---|---|---|---|---|
| L_bollinger | 2 | 0 % | -1.05 R | 49 | +0.45 R |
| S_bollinger | 2 | 50 % | +0.17 R | 50 | -0.42 R |
| L_bollinger_w | 1 | 100 % | +1.30 R | 31 | +0.43 R |
| S_bollinger_m | 3 | 33 % | -0.63 R | 45 | -0.42 R |
| S_ausbruch | 0 | – | – | 5 | -0.35 R |
| L_umkehrkerze | 2 | 50 % | +0.50 R | 45 | -0.04 R |
| S_umkehrkerze | 2 | 100 % | +1.68 R | 155 | -0.08 R |
| L_doppel | 0 | – | – | 52 | +0.18 R |
| S_doppel | 1 | 100 % | +0.39 R | 57 | -0.09 R |
| S_macd | 0 | – | – | 10 | -0.66 R |
| L_insel | 1 | 100 % | +0.95 R | 116 | +0.27 R |
| S_insel | 0 | – | – | 73 | -0.12 R |
| L_vix | 4 | 0 % | -0.88 R | 21 | -0.14 R |
| S_vix | 4 | 50 % | -0.03 R | 19 | +0.11 R |
| L_kapitulation | 0 | – | – | 1 | -1.15 R |
| L_divergenz | 0 | – | – | 15 | +0.70 R |
| L_spring | 0 | – | – | 78 | +0.14 R |
| L_rueckeroberung | 1 | 100 % | +0.67 R | 121 | +0.31 R |
| L_struktur | 6 | 67 % | +0.47 R | 305 | +0.27 R |
| L_kaufdruck | 0 | – | – | 83 | +0.42 R |
| L_ausbruch | 0 | – | – | 38 | +0.59 R |
| L_ruecksetzer | 11 | 55 % | +0.37 R | 400 | +0.14 R |
| L_mittelwert | 0 | – | – | 33 | +0.21 R |
| S_uebertreibung | 1 | 0 % | -0.86 R | 12 | -0.37 R |
| S_divergenz | 1 | 100 % | +0.38 R | 27 | -0.57 R |
| S_volumenschwaeche | 0 | – | – | 5 | +0.22 R |
| S_upthrust | 2 | 0 % | -1.05 R | 72 | -0.02 R |
| S_ablehnung | 2 | 50 % | +0.65 R | 83 | -0.28 R |
| S_bruch | 2 | 50 % | -0.27 R | 91 | -0.08 R |
| S_struktur | 4 | 25 % | -0.51 R | 220 | -0.18 R |
| S_erholung | 4 | 0 % | -1.01 R | 109 | -0.21 R |
| S_mittelwert | 0 | – | – | 12 | -0.22 R |

## S&P 500

| Signal | Trades | Trefferquote | Ø R | alle Werte: Trades | alle Werte: Ø R |
|---|---|---|---|---|---|
| L_bollinger | 1 | 100 % | +3.27 R | 49 | +0.45 R |
| S_bollinger | 1 | 0 % | -0.97 R | 50 | -0.42 R |
| L_bollinger_w | 0 | – | – | 31 | +0.43 R |
| S_bollinger_m | 3 | 67 % | +0.48 R | 45 | -0.42 R |
| S_ausbruch | 0 | – | – | 5 | -0.35 R |
| L_umkehrkerze | 2 | 0 % | -1.04 R | 45 | -0.04 R |
| S_umkehrkerze | 3 | 33 % | -0.35 R | 155 | -0.08 R |
| L_doppel | 3 | 67 % | +0.12 R | 52 | +0.18 R |
| S_doppel | 1 | 0 % | -1.00 R | 57 | -0.09 R |
| S_macd | 1 | 0 % | -0.97 R | 10 | -0.66 R |
| L_insel | 0 | – | – | 116 | +0.27 R |
| S_insel | 1 | 0 % | -0.97 R | 73 | -0.12 R |
| L_vix | 6 | 33 % | -0.25 R | 21 | -0.14 R |
| S_vix | 4 | 50 % | -0.02 R | 19 | +0.11 R |
| L_kapitulation | 0 | – | – | 1 | -1.15 R |
| L_divergenz | 0 | – | – | 15 | +0.70 R |
| L_spring | 2 | 50 % | +0.27 R | 78 | +0.14 R |
| L_rueckeroberung | 3 | 100 % | +1.30 R | 121 | +0.31 R |
| L_struktur | 6 | 83 % | +0.82 R | 305 | +0.27 R |
| L_kaufdruck | 0 | – | – | 83 | +0.42 R |
| L_ausbruch | 1 | 100 % | +1.85 R | 38 | +0.59 R |
| L_ruecksetzer | 11 | 45 % | +0.46 R | 400 | +0.14 R |
| L_mittelwert | 4 | 25 % | -0.64 R | 33 | +0.21 R |
| S_uebertreibung | 0 | – | – | 12 | -0.37 R |
| S_divergenz | 2 | 50 % | +0.04 R | 27 | -0.57 R |
| S_volumenschwaeche | 0 | – | – | 5 | +0.22 R |
| S_upthrust | 4 | 25 % | -0.01 R | 72 | -0.02 R |
| S_ablehnung | 1 | 0 % | -1.11 R | 83 | -0.28 R |
| S_bruch | 1 | 100 % | +0.41 R | 91 | -0.08 R |
| S_struktur | 2 | 100 % | +1.07 R | 220 | -0.18 R |
| S_erholung | 2 | 0 % | -0.99 R | 109 | -0.21 R |
| S_mittelwert | 0 | – | – | 12 | -0.22 R |

## Dow Jones

| Signal | Trades | Trefferquote | Ø R | alle Werte: Trades | alle Werte: Ø R |
|---|---|---|---|---|---|
| L_bollinger | 0 | – | – | 49 | +0.45 R |
| S_bollinger | 1 | 0 % | -1.10 R | 50 | -0.42 R |
| L_bollinger_w | 2 | 50 % | +1.48 R | 31 | +0.43 R |
| S_bollinger_m | 0 | – | – | 45 | -0.42 R |
| S_ausbruch | 0 | – | – | 5 | -0.35 R |
| L_umkehrkerze | 1 | 0 % | -1.03 R | 45 | -0.04 R |
| S_umkehrkerze | 5 | 60 % | +0.20 R | 155 | -0.08 R |
| L_doppel | 2 | 100 % | +2.71 R | 52 | +0.18 R |
| S_doppel | 1 | 100 % | +1.59 R | 57 | -0.09 R |
| S_macd | 0 | – | – | 10 | -0.66 R |
| L_insel | 0 | – | – | 116 | +0.27 R |
| S_insel | 0 | – | – | 73 | -0.12 R |
| L_vix | 4 | 0 % | -1.03 R | 21 | -0.14 R |
| S_vix | 7 | 43 % | -0.02 R | 19 | +0.11 R |
| L_kapitulation | 0 | – | – | 1 | -1.15 R |
| L_divergenz | 2 | 50 % | +0.20 R | 15 | +0.70 R |
| L_spring | 1 | 0 % | -1.03 R | 78 | +0.14 R |
| L_rueckeroberung | 1 | 100 % | +0.80 R | 121 | +0.31 R |
| L_struktur | 7 | 86 % | +1.38 R | 305 | +0.27 R |
| L_kaufdruck | 0 | – | – | 83 | +0.42 R |
| L_ausbruch | 0 | – | – | 38 | +0.59 R |
| L_ruecksetzer | 7 | 29 % | -0.54 R | 400 | +0.14 R |
| L_mittelwert | 2 | 100 % | +0.36 R | 33 | +0.21 R |
| S_uebertreibung | 0 | – | – | 12 | -0.37 R |
| S_divergenz | 0 | – | – | 27 | -0.57 R |
| S_volumenschwaeche | 0 | – | – | 5 | +0.22 R |
| S_upthrust | 2 | 100 % | +1.47 R | 72 | -0.02 R |
| S_ablehnung | 2 | 100 % | +1.91 R | 83 | -0.28 R |
| S_bruch | 1 | 100 % | +0.65 R | 91 | -0.08 R |
| S_struktur | 8 | 75 % | +0.53 R | 220 | -0.18 R |
| S_erholung | 4 | 25 % | -0.47 R | 109 | -0.21 R |
| S_mittelwert | 0 | – | – | 12 | -0.22 R |



# Trading Intelligence – Score v1 (feste Gewichte)

Erstellt am 2026-11-28. Lernzeitraum bis 2019-01-01, Testzeitraum ab 2019-01-01 (Out-of-Sample). Gewichte und Schwellen wurden vorab festgelegt und nicht an diese Ergebnisse angepasst.

Untersucht: 43 Werte (10 aktie, 2 devisen, 22 etf, 4 index, 2 krypto, 3 rohstoff), Tageskerzen von Yahoo Finance ab 1990-01-02. Nicht analysierbar: 54 Dashboard-Werte (Wikifolios/Derivate ohne Börsenhistorie oder ohne Yahoo-Symbol); zu kurze oder fehlende Historie: 5 Werte.

## Ergebnis der Validierung

- long: zu wenige Testfälle mit Score ≥ 75 (10 < 30)
- short: zu wenige Testfälle mit Score ≥ 75 (0 < 30)

Solange eine Richtung nicht validiert ist, werden für sie in Etappe 3 keine Einstiegsalarme versendet.

## Alarm-Mindestanforderungen (Score ≥ 85, CRV ≥ 3, ≥ 2 unabhängige Bestätigungen, historisch validiert, liquide, Daten aktuell)

| Zeitraum | Fälle | pro Jahr | Trades | Trefferquote | Ø R | Median R |
|---|---|---|---|---|---|---|
| lern | 4 | 0.1 | 4 | 25 % | +0.20 R | -1.03 R |
| test | 2 | 0.3 | 2 | 50 % | -0.02 R | -0.02 R |

## Score-Klassen (Trades mit Stop/Ziel 2/60 Tage)

| Richtung | Score | Lern: Trades | Lern: Ø R | Test: Trades | Test: Trefferquote | Test: Ø R | Test: Median 20-T.-Rendite |
|---|---|---|---|---|---|---|---|
| long | 85–100 | 5 | -0.38 R | 3 | 67 % | +0.20 R | 9.9 % |
| long | 75–84 | 11 | -0.09 R | 7 | 43 % | -0.09 R | -2.9 % |
| long | 60–74 | 118 | +0.01 R | 69 | 46 % | +0.21 R | 0.6 % |
| long | unter 60 | 4750 | +0.09 R | 3322 | 50 % | +0.13 R | 1.0 % |
| short | 85–100 | 1 | +3.93 R | 0 | – | – | – |
| short | 75–84 | 8 | +0.75 R | 0 | – | – | -14.2 % |
| short | 60–74 | 71 | +0.10 R | 36 | 22 % | -0.80 R | -1.5 % |
| short | unter 60 | 5138 | -0.09 R | 3601 | 35 % | -0.19 R | -1.7 % |

## Setups (nur bestätigte Stufe)

| Setup | Lern: Trades | Lern: Ø R | Test: Trades | Test: Trefferquote | Test: Ø R |
|---|---|---|---|---|---|
| L_kapitulation | 4 | +0.96 R | 1 | 0 % | -1.15 R |
| L_divergenz | 39 | +0.21 R | 15 | 60 % | +0.70 R |
| L_spring | 99 | +0.13 R | 78 | 49 % | +0.14 R |
| L_rueckeroberung | 158 | -0.02 R | 121 | 57 % | +0.31 R |
| L_struktur | 375 | -0.05 R | 305 | 56 % | +0.27 R |
| L_kaufdruck | 109 | +0.22 R | 83 | 70 % | +0.42 R |
| L_ausbruch | 31 | +0.17 R | 38 | 68 % | +0.59 R |
| L_bollinger | 62 | -0.03 R | 49 | 57 % | +0.45 R |
| L_bollinger_w | 74 | +0.15 R | 31 | 55 % | +0.43 R |
| L_umkehrkerze | 98 | +0.05 R | 45 | 42 % | -0.04 R |
| L_doppel | 95 | +0.09 R | 52 | 50 % | +0.18 R |
| L_macd | 3 | +0.74 R | 0 | – | – |
| L_insel | 296 | +0.12 R | 116 | 59 % | +0.27 R |
| L_vix | 84 | +0.02 R | 21 | 29 % | -0.14 R |
| L_ruecksetzer | 510 | +0.18 R | 400 | 48 % | +0.14 R |
| L_mittelwert | 36 | +0.07 R | 33 | 67 % | +0.21 R |
| S_bollinger | 68 | -0.27 R | 50 | 28 % | -0.42 R |
| S_bollinger_m | 76 | +0.04 R | 45 | 29 % | -0.42 R |
| S_ausbruch | 5 | -0.20 R | 5 | 20 % | -0.35 R |
| S_umkehrkerze | 194 | -0.09 R | 155 | 37 % | -0.08 R |
| S_doppel | 96 | -0.03 R | 57 | 47 % | -0.09 R |
| S_macd | 6 | -0.55 R | 10 | 10 % | -0.66 R |
| S_klimax | 0 | – | 0 | – | – |
| S_insel | 253 | -0.20 R | 73 | 45 % | -0.12 R |
| S_vix | 70 | -0.20 R | 19 | 53 % | +0.11 R |
| S_uebertreibung | 18 | +0.75 R | 12 | 33 % | -0.37 R |
| S_divergenz | 62 | -0.18 R | 27 | 22 % | -0.57 R |
| S_volumenschwaeche | 10 | +1.68 R | 5 | 40 % | +0.22 R |
| S_upthrust | 109 | -0.02 R | 72 | 36 % | -0.02 R |
| S_ablehnung | 119 | -0.18 R | 83 | 22 % | -0.28 R |
| S_bruch | 124 | -0.03 R | 91 | 51 % | -0.08 R |
| S_struktur | 327 | -0.13 R | 220 | 41 % | -0.18 R |
| S_erholung | 239 | +0.04 R | 109 | 35 % | -0.21 R |
| S_mittelwert | 12 | +0.33 R | 12 | 33 % | -0.22 R |

## Vergleich: alle Signale je Richtung

| Richtung | Zeitraum | Trades | Trefferquote | Ø R | Median 20-T.-Rendite | Anteil 20-T. positiv |
|---|---|---|---|---|---|---|
| long | lern | 4884 | 47 % | +0.09 R | 0.9 % | 57 % |
| long | test | 3401 | 50 % | +0.13 R | 1.0 % | 58 % |
| short | lern | 5218 | 38 % | -0.08 R | -1.0 % | 42 % |
| short | test | 3637 | 35 % | -0.19 R | -1.7 % | 39 % |
| long | lern: jeder Tag (ohne Signal) | – | – | – | 0.8 % | 56 % |
| long | test: jeder Tag (ohne Signal) | – | – | – | 1.2 % | 59 % |
| short | lern: jeder Tag (ohne Signal) | – | – | – | -1.1 % | 42 % |
| short | test: jeder Tag (ohne Signal) | – | – | – | -1.5 % | 39 % |

## Verteilung des Opportunity Scores (alle Signalfälle)

- long: Median 28, 90. Perzentil 48, 99. Perzentil 65, Maximum 92
- short: Median 25, 90. Perzentil 44, 99. Perzentil 60, Maximum 86

R = Ergebnis in Vielfachen des anfänglichen Risikos (Einstieg bis Stop), nach Kosten. Trefferquote = Anteil der Trades mit positivem Ergebnis. Der Opportunity Score ist keine Erfolgswahrscheinlichkeit. Short-Ergebnisse ohne Leihgebühren und Finanzierungskosten (dafür liegen keine Daten vor). Keine Anlageberatung.


# Trading Intelligence – Score v3 (auf dem Lernzeitraum geeicht)

Erstellt am 2026-11-28. Lernzeitraum bis 2019-01-01, Testzeitraum ab 2019-01-01 (Out-of-Sample). Gewichte und Rangskala wurden nur aus dem Lernzeitraum geschätzt; der Testzeitraum blieb dabei unberührt.

## Ergebnis der Validierung

- long: Score ≥ 75 im Testzeitraum Ø +0.19 R bei 799 Trades – besser als 60–74
- short: Score ≥ 75 im Testzeitraum ohne positives Ergebnis (Ø -0.12 R)

Solange eine Richtung nicht validiert ist, werden für sie in Etappe 3 keine Einstiegsalarme versendet.

## Alarm-Mindestanforderungen (Score ≥ 85, CRV ≥ 3, ≥ 2 unabhängige Bestätigungen, historisch validiert, liquide, Daten aktuell)

| Zeitraum | Fälle | pro Jahr | Trades | Trefferquote | Ø R | Median R |
|---|---|---|---|---|---|---|
| lern | 5 | 0.2 | 4 | 25 % | +0.31 R | -1.03 R |
| test | 3 | 0.4 | 3 | 0 % | -1.20 R | -1.07 R |

## Score-Klassen (Trades mit Stop/Ziel 2/60 Tage)

| Richtung | Score | Lern: Trades | Lern: Ø R | Test: Trades | Test: Trefferquote | Test: Ø R | Test: Median 20-T.-Rendite |
|---|---|---|---|---|---|---|---|
| long | 85–100 | 743 | +0.27 R | 472 | 44 % | +0.16 R | 1.3 % |
| long | 75–84 | 498 | +0.16 R | 327 | 49 % | +0.23 R | 1.2 % |
| long | 60–74 | 708 | +0.15 R | 499 | 48 % | +0.18 R | 1.3 % |
| long | unter 60 | 2935 | +0.01 R | 2103 | 51 % | +0.10 R | 0.9 % |
| short | 85–100 | 839 | +0.05 R | 481 | 41 % | -0.11 R | -2.2 % |
| short | 75–84 | 504 | +0.03 R | 342 | 42 % | -0.13 R | -1.9 % |
| short | 60–74 | 777 | +0.01 R | 494 | 38 % | -0.16 R | -1.6 % |
| short | unter 60 | 3098 | -0.16 R | 2320 | 32 % | -0.22 R | -1.5 % |

## Setups (nur bestätigte Stufe)

| Setup | Lern: Trades | Lern: Ø R | Test: Trades | Test: Trefferquote | Test: Ø R |
|---|---|---|---|---|---|
| L_kapitulation | 4 | +0.96 R | 1 | 0 % | -1.15 R |
| L_divergenz | 39 | +0.21 R | 15 | 60 % | +0.70 R |
| L_spring | 99 | +0.13 R | 78 | 49 % | +0.14 R |
| L_rueckeroberung | 158 | -0.02 R | 121 | 57 % | +0.31 R |
| L_struktur | 375 | -0.05 R | 305 | 56 % | +0.27 R |
| L_kaufdruck | 109 | +0.22 R | 83 | 70 % | +0.42 R |
| L_ausbruch | 31 | +0.17 R | 38 | 68 % | +0.59 R |
| L_bollinger | 62 | -0.03 R | 49 | 57 % | +0.45 R |
| L_bollinger_w | 74 | +0.15 R | 31 | 55 % | +0.43 R |
| L_umkehrkerze | 98 | +0.05 R | 45 | 42 % | -0.04 R |
| L_doppel | 95 | +0.09 R | 52 | 50 % | +0.18 R |
| L_macd | 3 | +0.74 R | 0 | – | – |
| L_insel | 296 | +0.12 R | 116 | 59 % | +0.27 R |
| L_vix | 84 | +0.02 R | 21 | 29 % | -0.14 R |
| L_ruecksetzer | 510 | +0.18 R | 400 | 48 % | +0.14 R |
| L_mittelwert | 36 | +0.07 R | 33 | 67 % | +0.21 R |
| S_bollinger | 68 | -0.27 R | 50 | 28 % | -0.42 R |
| S_bollinger_m | 76 | +0.04 R | 45 | 29 % | -0.42 R |
| S_ausbruch | 5 | -0.20 R | 5 | 20 % | -0.35 R |
| S_umkehrkerze | 194 | -0.09 R | 155 | 37 % | -0.08 R |
| S_doppel | 96 | -0.03 R | 57 | 47 % | -0.09 R |
| S_macd | 6 | -0.55 R | 10 | 10 % | -0.66 R |
| S_klimax | 0 | – | 0 | – | – |
| S_insel | 253 | -0.20 R | 73 | 45 % | -0.12 R |
| S_vix | 70 | -0.20 R | 19 | 53 % | +0.11 R |
| S_uebertreibung | 18 | +0.75 R | 12 | 33 % | -0.37 R |
| S_divergenz | 62 | -0.18 R | 27 | 22 % | -0.57 R |
| S_volumenschwaeche | 10 | +1.68 R | 5 | 40 % | +0.22 R |
| S_upthrust | 109 | -0.02 R | 72 | 36 % | -0.02 R |
| S_ablehnung | 119 | -0.18 R | 83 | 22 % | -0.28 R |
| S_bruch | 124 | -0.03 R | 91 | 51 % | -0.08 R |
| S_struktur | 327 | -0.13 R | 220 | 41 % | -0.18 R |
| S_erholung | 239 | +0.04 R | 109 | 35 % | -0.21 R |
| S_mittelwert | 12 | +0.33 R | 12 | 33 % | -0.22 R |

## Vergleich: alle Signale je Richtung

| Richtung | Zeitraum | Trades | Trefferquote | Ø R | Median 20-T.-Rendite | Anteil 20-T. positiv |
|---|---|---|---|---|---|---|
| long | lern | 4884 | 47 % | +0.09 R | 0.9 % | 57 % |
| long | test | 3401 | 50 % | +0.13 R | 1.0 % | 58 % |
| short | lern | 5218 | 38 % | -0.08 R | -1.0 % | 42 % |
| short | test | 3637 | 35 % | -0.19 R | -1.7 % | 39 % |
| long | lern: jeder Tag (ohne Signal) | – | – | – | 0.8 % | 56 % |
| long | test: jeder Tag (ohne Signal) | – | – | – | 1.2 % | 59 % |
| short | lern: jeder Tag (ohne Signal) | – | – | – | -1.1 % | 42 % |
| short | test: jeder Tag (ohne Signal) | – | – | – | -1.5 % | 39 % |

## Verteilung des Opportunity Scores (alle Signalfälle)

- long: Median 49, 90. Perzentil 89, 99. Perzentil 98, Maximum 100
- short: Median 49, 90. Perzentil 89, 99. Perzentil 99, Maximum 99

R = Ergebnis in Vielfachen des anfänglichen Risikos (Einstieg bis Stop), nach Kosten. Trefferquote = Anteil der Trades mit positivem Ergebnis. Der Opportunity Score ist keine Erfolgswahrscheinlichkeit. Short-Ergebnisse ohne Leihgebühren und Finanzierungskosten (dafür liegen keine Daten vor). Keine Anlageberatung.
