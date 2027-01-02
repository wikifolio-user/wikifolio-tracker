"""KI_Invest_System - Aktiensplits direkt von Yahoo (ohne Streamlit).

Die Kursgrenze in wiki_idee.split_verdacht (Kurs unter 55 % bzw. ueber 180 % des gespeicherten) erkennt einen
Split 3:2 (Faktor 0,67) oder 5:4 (0,8) nicht. Deshalb fragt "Liste jetzt erstellen" fuer jede gehaltene Aktie
die Splits seit dem letzten gespeicherten Stand bei Yahoo ab (events=splits) und meldet sie wie einen
Split-Verdacht - mit der vermutlich richtigen Stueckzahl. Netzfehler melden nichts (die Kursgrenze bleibt).
"""
import datetime
import math

YAHOO = "https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36"}


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _zeit(d):
    return str(int(datetime.datetime.combine(d, datetime.time(), datetime.timezone.utc).timestamp()))


def abrufen(symbol, von, bis, get):
    """Splits mit Datum von < tag <= bis. -> [(tag, faktor)] (faktor = neue Stueck je alte, 1.5 bei 3:2);
    bei Fehlern []."""
    params = {"interval": "1d", "period1": _zeit(von - datetime.timedelta(days=3)),
              "period2": _zeit(bis + datetime.timedelta(days=2)), "events": "splits"}
    for host in ("query1", "query2"):
        try:
            r = get(YAHOO.format(host=host, symbol=symbol), params=params, headers=HEADERS, timeout=20)
            if getattr(r, "status_code", 200) != 200:
                continue
            res = r.json()["chart"]["result"][0]
        except Exception:                                # Netz, JSON, Format
            continue
        tz = datetime.timezone(datetime.timedelta(seconds=int((res.get("meta") or {}).get("gmtoffset") or 0)))
        aus = []
        for s in ((res.get("events") or {}).get("splits") or {}).values():
            try:
                z, n, t = float(s["numerator"]), float(s["denominator"]), int(s["date"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (math.isfinite(z) and math.isfinite(n)) or z <= 0 or n <= 0 or z == n:
                continue
            tag = datetime.datetime.fromtimestamp(t, tz).date()
            if von < tag <= bis:
                aus.append((tag, z / n))
        return sorted(aus)
    return []


def _verhaeltnis(faktor):
    """1.5 -> "3:2", 10 -> "10:1", 0.1 -> "1:10" """
    for nenner in range(1, 21):
        z = faktor * nenner
        if abs(z - round(z)) < 1e-6:
            return f"{int(round(z))}:{nenner}"
    return f"{faktor:.3g}:1"


def meldungen(depot, gemeldet):
    """gemeldet: {id: [(tag, faktor)]} -> Eintraege wie wiki_idee.split_verdacht, zusaetzlich
    {quelle: "yahoo", tag, verhaeltnis, stueck, stueck_neu}."""
    pos = (depot or {}).get("positionen") or {}
    aus = []
    for i, liste in (gemeldet or {}).items():
        p = pos.get(i)
        if not p or not liste:
            continue
        faktor = math.prod(f for _, f in liste)
        stueck = int(p.get("stueck") or 0)
        aus.append({"id": i, "name": p.get("name"), "vorher": p.get("kurs"), "jetzt": None, "faktor": round(faktor, 4),
                    "richtung": "fall" if faktor > 1 else "anstieg", "quelle": "yahoo", "tag": liste[-1][0].isoformat(),
                    "verhaeltnis": " und ".join(_verhaeltnis(f) for _, f in liste),
                    "stueck": stueck, "stueck_neu": int(math.floor(stueck * faktor + 1e-9))})
    return aus


def zusammenfuehren(verdacht, yahoo):
    """Kursgrenze + Yahoo: je Wert ein Eintrag, die Yahoo-Meldung hat Vorrang."""
    ids = {x["id"] for x in yahoo}
    return list(yahoo) + [x for x in verdacht or [] if x["id"] not in ids]


def seit(depot):
    """Ab wann Splits zaehlen: letzter gespeicherter Stand (Umschichtung oder Korrektur) - danach wurde die
    Stueckzahl nicht mehr angepasst."""
    return _datum((depot or {}).get("stand")) or _datum((depot or {}).get("start"))
