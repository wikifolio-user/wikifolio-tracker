"""Demo-Akte mit ERFUNDENEN Daten (Kennzeichen demo=True). Dient zum Ausprobieren und fuer Tests.
Die Oberflaeche zeigt auf jeder Seite und in jedem Export "DEMO-DATEN - nicht real"."""
import datetime

from handwerk import akte as A
from handwerk import dokumente as D
from handwerk import prozess as P
from handwerk import werte as W

NAME = "Muster Haustechnik GmbH (DEMO)"


def demo_akte(nutzer="demo"):
    a = A.neue_akte(NAME, "G02", aufnahmeform="mehrheit", nutzer=nutzer, rolle="bm", demo=True)
    P.kopf_setzen(a, "cluster_anteile", {"TGA": 100}, nutzer=nutzer)
    inhaber = "aussage_inhaber"
    doku = "dokument"
    angaben = {
        "STA-01": (NAME, doku), "STA-02": ("Geschäftsführender Gesellschafter", inhaber),
        "STA-03": ("Kontakt nur intern hinterlegt (Demo)", inhaber), "STA-04": ("GmbH", doku),
        "STA-05": ("HRB 00000 (Demo)", doku), "STA-06": (1994, doku), "STA-07": ("00000 Musterstadt", doku),
        "STA-09": ("Radius 40 km um Musterstadt", inhaber), "STA-10": ("G02", inhaber),
        "STA-13": ([{"Geschäftsmodell": "Sanierung", "Umsatzanteil %": "55"},
                    {"Geschäftsmodell": "Wartung", "Umsatzanteil %": "30"},
                    {"Geschäftsmodell": "Neubau", "Umsatzanteil %": "15"}], inhaber),
        "STA-14": (28, inhaber), "STA-15": ("2,5–5 Mio.", inhaber), "STA-16": (2, doku),
        "STA-17": ([{"Gesellschafter-Kennung": "G-1", "Anteil %": "70"},
                    {"Gesellschafter-Kennung": "G-2", "Anteil %": "30"}], doku),
        "STA-18": ("Keine Holding; Betriebsimmobilie im Privatvermögen von G-1", doku),
        "STA-19": ("Nachfolge", inhaber), "STA-20": ("Kein familieninterner Nachfolger", inhaber),
        "STA-21": ("Mehrheitsverkauf", inhaber), "STA-25": ("2027-07-01", inhaber),
        "STA-26": ("Übergangsphase 1–3 Jahre", inhaber), "STA-27": ("Mehrheit", "einschaetzung_pruefer"),
        "STA-29": (False, "einschaetzung_pruefer"),
        "VQ-02": (18, "einschaetzung_pruefer"),
        "VQ-04": (4, "einschaetzung_pruefer"), "VQ-05": (3, "einschaetzung_pruefer"),
        "VQ-06": (4, "einschaetzung_pruefer"), "VQ-08": (True, inhaber),
        "VQ-09": ([{"Jahr": "2023", "Umsatz €": "3.650.000", "EBITDA €": "390.000", "EBIT €": "250.000",
                    "Eigenkapitalquote %": "31", "Nettofinanzverschuldung €": "420.000"},
                   {"Jahr": "2024", "Umsatz €": "3.900.000", "EBITDA €": "430.000", "EBIT €": "285.000",
                    "Eigenkapitalquote %": "33", "Nettofinanzverschuldung €": "380.000"}], doku),
    }
    for fid, (w, h) in angaben.items():
        begr = "Prüfereinschätzung nach Erstgespräch (Demo)" if h == "einschaetzung_pruefer" else ""
        P.antwort_setzen(a, fid, W.wert(w, herkunft=h, begruendung=begr, von=nutzer), nutzer=nutzer, rolle="bm")
    P.antwort_setzen(a, "STA-23", W.wert(status="unbekannt", herkunft=inhaber,
                                         begruendung="Inhaber nennt noch keinen Preis (Demo)"), nutzer=nutzer)
    frist = (datetime.date.today() + datetime.timedelta(days=21)).isoformat()
    D.anfordern(a, ["D-F01", "D-F02", "D-P01", "D-R04"], frist, nutzer=nutzer, rolle="bm")
    P.dokument_setzen(a, "D-F01", status="Eingegangen", nutzer=nutzer, rolle="bm")
    P.rueckfrage_anlegen(a, "Bitte die Wartungsverträge mit Laufzeiten als Liste nachreichen.", an="inhaber",
                         frage_id="KUN-05", nutzer=nutzer, rolle="bm")
    return a
