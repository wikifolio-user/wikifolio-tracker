"""Rechenkern fuer die Ansicht "📅 Indizes & Jahre": Jahres- und Monatsrenditen, laufendes Jahr, 1 Jahr, Abstand zum
Hoch, Rendite p. a. - aus echten Tagesschlusskursen. Keine erfundenen Werte: fehlt eine Basis, bleibt der Wert None.

Reihe: [(datetime.date, schlusskurs)] aufsteigend.
"""
import datetime
import math

MONATE = ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")


def _datum(x):
    if isinstance(x, datetime.datetime):
        return x.date()
    if isinstance(x, datetime.date):
        return x
    if isinstance(x, (int, float)):          # Millisekunden seit 1970 (Kursdienst)
        return datetime.datetime.fromtimestamp(x / 1000, datetime.timezone.utc).date()
    try:
        return datetime.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def reihe(punkte):
    """[(datum|iso|ts_ms, kurs)] -> [(date, kurs)] sortiert, je Tag der letzte Kurs, ungueltige Werte raus."""
    tage = {}
    for d, k in punkte or []:
        d = _datum(d)
        try:
            k = float(k)
        except (TypeError, ValueError):
            continue
        if d and k > 0 and math.isfinite(k):
            tage[d] = k
    return sorted(tage.items())


def aus_kerzen(kerzen):
    """ohlc.json-Kerzen [[iso, o, h, l, c]] -> Reihe."""
    return reihe((k[0], k[4]) for k in kerzen or [] if isinstance(k, (list, tuple)) and len(k) >= 5)


def mit_live(r, kurs, zeit=None):
    """Aktuellen Stand (Kurs-Agent) anhaengen, wenn er juenger ist als der letzte Schlusskurs."""
    if not r or not kurs:
        return r
    d = _datum(zeit) if zeit else None
    d = d or r[-1][0]
    if d > r[-1][0]:
        return r + [(d, float(kurs))]
    if d == r[-1][0]:
        return r[:-1] + [(d, float(kurs))]
    return r


def _letzter_vor(r, stichtag):
    """Letzter Kurs VOR dem Stichtag oder None."""
    wert = None
    for d, k in r:
        if d >= stichtag:
            break
        wert = k
    return wert


def _pz(neu, alt):
    return round((neu / alt - 1) * 100, 2) if neu and alt else None


def jahresrenditen(r):
    """-> {jahr: (rendite %, voll)} - voll=False fuer das erste Jahr (ab erstem Kurs) und das laufende Jahr."""
    if not r:
        return {}
    ende = {}
    for d, k in r:
        ende[d.year] = k
    jahre = sorted(ende)
    aus = {}
    for j in jahre:
        basis = ende.get(j - 1)
        voll = basis is not None and j != r[-1][0].year
        if basis is None:
            erster = next(k for d, k in r if d.year == j)
            aus[j] = (_pz(ende[j], erster), False)
        else:
            aus[j] = (_pz(ende[j], basis), voll)
    return aus


def monatsrenditen(r, jahr):
    """-> [rendite % oder None] x 12 fuer ein Kalenderjahr (Basis: letzter Kurs des Vormonats)."""
    aus = []
    for m in range(1, 13):
        start = datetime.date(jahr, m, 1)
        ende = datetime.date(jahr + (m == 12), m % 12 + 1, 1)
        im = [k for d, k in r if start <= d < ende]
        basis = _letzter_vor(r, start)
        aus.append(_pz(im[-1], basis) if im and basis else None)
    return aus


def kennzahlen(r, heute=None):
    """Kompakte Kennzahlen einer Reihe -> dict (Werte None, wenn die Basis fehlt)."""
    if not r:
        return {}
    heute = heute or r[-1][0]
    d_letzt, letzt = r[-1]
    vortag = r[-2][1] if len(r) > 1 else None
    hoch = max(k for _, k in r)
    jahr_basis = _letzter_vor(r, datetime.date(d_letzt.year, 1, 1))
    vor_1j = _letzter_vor(r, d_letzt - datetime.timedelta(days=364))
    vor_3j = _letzter_vor(r, d_letzt - datetime.timedelta(days=3 * 365))
    jr = jahresrenditen(r)
    voll = {j: w for j, (w, v) in jr.items() if v and w is not None}
    tage = (d_letzt - r[0][0]).days
    return {
        "stand": d_letzt, "kurs": letzt, "tag": _pz(letzt, vortag),
        "ytd": _pz(letzt, jahr_basis), "j1": _pz(letzt, vor_1j),
        "j3_pa": round(((letzt / vor_3j) ** (1 / 3) - 1) * 100, 2) if vor_3j else None,
        "pa": round(((letzt / r[0][1]) ** (365.25 / tage) - 1) * 100, 2) if tage >= 365 else None,
        "seit": r[0][0], "hoch": hoch, "vom_hoch": _pz(letzt, hoch),
        "bestes": max(voll.items(), key=lambda x: x[1]) if voll else None,
        "schlechtestes": min(voll.items(), key=lambda x: x[1]) if voll else None,
        "positiv": sum(1 for w in voll.values() if w > 0), "jahre": len(voll),
        "veraltet": (heute - d_letzt).days > 5,
    }


def ytd_kurve(r, jahr=None):
    """-> [(date, % seit Jahresbeginn)] fuer das (laufende) Jahr."""
    if not r:
        return []
    jahr = jahr or r[-1][0].year
    basis = _letzter_vor(r, datetime.date(jahr, 1, 1))
    if not basis:
        return []
    return [(d, round((k / basis - 1) * 100, 2)) for d, k in r if d.year == jahr]
