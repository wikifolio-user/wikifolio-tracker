"""Trading Intelligence - Kalibrierung des Opportunity Scores (Score v2) ausschliesslich auf dem Lernzeitraum.

Vorgehen (vorab festgelegt, nicht am Testzeitraum ausgerichtet):
  1. Je Richtung eine Ridge-Regression (lineares Modell mit fester Daempfung RIDGE) auf den Signalfaellen des
     Lernzeitraums: Merkmale = ti_score.score_merkmale, Ziel = Ergebnis der Handelssimulation in R (auf
     [R_MIN, R_MAX] begrenzt, damit einzelne Ausreisser das Modell nicht bestimmen). Faelle ohne ausgeloesten Trade
     zaehlen mit 0 R (kein Gewinn, kein Verlust).
  2. Score = Rang der Modellvorhersage unter allen Vorhersagen des Lernzeitraums (0-100). Ein Score von 85 heisst
     also: besser bewertet als 85 % der Signalfaelle im Lernzeitraum - KEINE Erfolgswahrscheinlichkeit.
  3. Pruefung im Testzeitraum (ti_backtest.validierung): Nur wenn hoehere Scores dort tatsaechlich bessere
     Ergebnisse bringen, gilt die Richtung als validiert. Sonst bleiben Einstiegsalarme fuer sie gesperrt.
Ein Modell ist eine versionierte JSON-Datei (ti_modelle/<version>.json) mit Lernzeitraum, Merkmalen, Gewichten und
Pruefergebnis. Aktiv ist nur die Version in ti_score.AKTIVES_MODELL - eine Aenderung geht ueber einen Pull Request
(nachvollziehbar, freigegeben, rueckgaengig machbar).
"""
import bisect
import json
import os

import numpy as np

RIDGE = 25.0
R_MIN, R_MAX = -2.0, 5.0
ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ti_modelle")


def _matrix(faelle, namen):
    return np.array([[float(f["x"].get(n, 0.0)) for n in namen] for f in faelle], float)


def _ziel(f):
    if not f.get("sim"):
        return 0.0
    return float(min(R_MAX, max(R_MIN, f["sim"]["r"])))


def anpassen(faelle_lern, richtung):
    """Ridge-Regression auf den Lernfaellen einer Richtung -> Modellteil (dict) oder None (zu wenige Faelle)."""
    fl = [f for f in faelle_lern if f["richtung"] == richtung and f.get("x")]
    if len(fl) < 200:
        return None
    namen = sorted(fl[0]["x"])
    X = _matrix(fl, namen)
    y = np.array([_ziel(f) for f in fl])
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    A = Z.T @ Z + RIDGE * np.eye(len(namen))
    w = np.linalg.solve(A, Z.T @ (y - y.mean()))
    pred = Z @ w + y.mean()
    raster = [float(np.percentile(pred, p)) for p in range(101)]
    return {"merkmale": namen, "mittel": mu.tolist(), "streuung": sd.tolist(), "gewichte": w.tolist(),
            "achse": float(y.mean()), "raster": raster, "faelle": len(fl),
            "korrelation_lern": float(np.corrcoef(pred, y)[0, 1]) if len(set(y)) > 1 else None}


def vorhersage(teil, x):
    z = (np.array([float(x.get(n, 0.0)) for n in teil["merkmale"]]) - np.array(teil["mittel"])) / np.array(teil["streuung"])
    return float(z @ np.array(teil["gewichte"]) + teil["achse"])


def score(teil, x):
    """Rang der Vorhersage im Raster des Lernzeitraums -> 0..100."""
    if not teil:
        return 0
    p = vorhersage(teil, x)
    return int(max(0, min(100, bisect.bisect_left(teil["raster"], p) - 1 if p < teil["raster"][-1] else 100)))


def kalibrieren(faelle, teilung, version, beschreibung=""):
    lern = [f for f in faelle if f["datum"] < teilung]
    return {"version": version, "lern_bis": teilung, "beschreibung": beschreibung, "ridge": RIDGE,
            "ziel": f"Trade-Ergebnis in R, begrenzt auf [{R_MIN}, {R_MAX}]",
            "long": anpassen(lern, "long"), "short": anpassen(lern, "short"), "validiert": None}


def neu_bewerten(faelle, modell):
    """Score v2 fuer alle Faelle (der Score v1 bleibt als score_v1 erhalten)."""
    import ti_score as S
    for f in faelle:
        f.setdefault("score_v1", f["score"])
        teil = modell.get(f["richtung"])
        f["score"] = score(teil, f["x"]) if teil else 0
        b = {"score": f["score"], "crv": f["crv"], "bestaetigungen": f["bestaetigungen"],
             "hist_validiert": f["hist_validiert"]}
        f["alarm"], f["fehlt"] = S.alarm_pruefen(b, f.get("liquide", True), True)
    return faelle


def speichern(modell, ordner=ORDNER):
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, f"{modell['version']}.json")
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(modell, f, ensure_ascii=False, indent=1)
    return pfad


_GELADEN = {}


def laden(version, ordner=ORDNER):
    schl = (version, ordner)
    if schl not in _GELADEN:
        _GELADEN[schl] = _laden(version, ordner)
    return _GELADEN[schl]


def _laden(version, ordner):
    try:
        with open(os.path.join(ordner, f"{version}.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
