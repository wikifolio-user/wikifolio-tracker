"""Besichtigung und Baustellenbogen (Etappe 2b): Beobachtungen, Fotos ohne EXIF, Unterschrift, Kriterien Stufe 5.
Fototests brauchen Pillow (kommt mit Streamlit, CI-Schritt 2); der Rest nur die Standardbibliothek."""
import io
import unittest

from handwerk import akte as A
from handwerk import besichtigung as BS
from handwerk import demo as DEMO
from handwerk import prozess as P
from handwerk import werte as W

try:
    from PIL import Image
    PIL = True
except ImportError:                                  # CI-Schritt 1
    PIL = False


def _akte(gewerk="G02"):
    return A.neue_akte("Test GmbH", gewerk, nutzer="t")


def _obs(**kw):
    return dict(dict(ort="Betrieb", bereich="Lager", art="subjektiver_eindruck", prioritaet="mittel", text="Ordnung"), **kw)


def _bild(groesse=(3000, 2000)):
    img = Image.new("RGB", groesse, (200, 50, 50))
    exif = Image.Exif()
    exif[0x010F] = "Kamerahersteller"                # Make
    exif[0x0131] = "Testsoftware"                    # Software
    aus = io.BytesIO()
    img.save(aus, "JPEG", exif=exif.tobytes())
    return aus.getvalue()


class Beobachtungen(unittest.TestCase):
    def test_mangel_braucht_foto_oder_beleg(self):
        a = _akte()
        with self.assertRaises(BS.BesichtigungFehler) as cm:
            BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel"), nutzer="t")
        self.assertIn("subjektiven Eindruck", str(cm.exception))
        o = BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel", beleg="Prüfbuch fehlt", kosten_schaetzung="1.500"),
                                   nutzer="t")
        self.assertEqual((o["id"], o["herkunft"], o["kosten_schaetzung"]), ("O-001", "beobachtung_pruefer", 1_500))
        e = BS.beobachtung_anlegen(a, _obs(), nutzer="t")
        self.assertEqual(e["herkunft"], "einschaetzung_pruefer")             # Eindruck getrennt vom Mangel
        self.assertEqual(a["stufen"]["5"]["status"], "in_bearbeitung")

    def test_validierung(self):
        a = _akte()
        for falsch in (_obs(art="gefuehl"), _obs(text=" "), _obs(prioritaet="dringend"), _obs(ort="Baustelle 9"),
                       _obs(kosten_schaetzung="viel"), _obs(kosten_schaetzung=-5)):
            with self.assertRaises(BS.BesichtigungFehler):
                BS.beobachtung_anlegen(a, falsch, nutzer="t")
        self.assertEqual(BS.daten(a)["beobachtungen"], [])

    def test_loeschen_braucht_begruendung(self):
        a = _akte()
        BS.beobachtung_anlegen(a, _obs(), nutzer="t")
        with self.assertRaises(BS.BesichtigungFehler):
            BS.beobachtung_entfernen(a, "O-001", nutzer="t")
        self.assertTrue(BS.beobachtung_entfernen(a, "O-001", nutzer="t", begruendung="doppelt"))
        self.assertTrue(A.audit_ok(a)[0])

    def test_zusammenfassung(self):
        a = _akte()
        BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel", beleg="x", prioritaet="hoch", kosten_schaetzung=2000),
                               nutzer="t")
        BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel", beleg="y", prioritaet="hoch"), nutzer="t")
        z = BS.zusammenfassung(a)
        self.assertEqual(z["maengel_kosten"]["hoch"], 2000)
        self.assertEqual(z["maengel_ohne_kosten"], 1)


@unittest.skipUnless(PIL, "Pillow nicht installiert")
class Fotos(unittest.TestCase):
    def test_verkleinert_ohne_exif(self):
        roh = _bild()
        self.assertIn(b"Kamerahersteller", roh)
        jpg = BS.foto_vorbereiten(roh)
        self.assertNotIn(b"Kamerahersteller", jpg)
        bild = Image.open(io.BytesIO(jpg))
        self.assertEqual(max(bild.size), BS.FOTO_MAX_PIXEL)
        self.assertEqual(len(bild.getexif()), 0)

    def test_foto_in_akte_und_aufraeumen(self):
        a = _akte()
        o = BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel"), [("IMG_1.jpg", _bild((800, 600)))], nutzer="t")
        h = o["foto_ids"][0]
        self.assertEqual(a["dateien"][h]["art"], "foto")
        self.assertEqual(Image.open(io.BytesIO(BS.foto_inhalt(a, h))).size, (800, 600))
        BS.beobachtung_entfernen(a, o["id"], nutzer="t", begruendung="Test")
        self.assertNotIn(h, a["dateien"])

    def test_kaputtes_bild_speichert_nichts(self):
        a = _akte()
        with self.assertRaises(BS.BesichtigungFehler):
            BS.beobachtung_anlegen(a, _obs(), [("a.jpg", _bild((50, 50))), ("b.jpg", b"kein bild")], nutzer="t")
        self.assertEqual(a["dateien"], {})
        self.assertEqual(BS.daten(a)["beobachtungen"], [])


class Baustellen(unittest.TestCase):
    def test_nur_fuer_passende_gewerke(self):
        self.assertTrue(BS.baustellen_fragen(_akte("G02")))
        self.assertEqual(BS.baustellen_fragen(_akte("G30")), [])
        self.assertFalse(any("Baustellenbogen" in k for k in BS.offene_kriterien(_akte("G30"))))

    def test_bogen_antworten_unterschrift_kriterien(self):
        a = _akte()
        krit = BS.offene_kriterien(a)
        self.assertTrue(any("nicht unterschrieben" in k for k in krit))
        self.assertTrue(any("Baustellenbogen" in k for k in krit))
        nr = BS.baustelle_anlegen(a, nutzer="t")
        with self.assertRaises(BS.BesichtigungFehler):
            BS.baustelle_antwort_setzen(a, nr, "BES-01", W.wert(3, herkunft="beobachtung_pruefer"), nutzer="t")
        for f in BS.baustelle_offen(a, nr):
            BS.baustelle_antwort_setzen(a, nr, f["id"], W.wert("ok", herkunft="beobachtung_pruefer"), nutzer="t")
        self.assertEqual(BS.baustelle_offen(a, nr), [])
        self.assertTrue(any("Baustellenbogen" in k for k in BS.offene_kriterien(a)))     # noch nicht unterschrieben
        with self.assertRaises(BS.BesichtigungFehler):
            BS.unterschreiben(a, nr, " ", "2025-03-01", nutzer="t")
        BS.unterschreiben(a, nr, "Prüfer A", "2025-03-01", nutzer="t")
        BS.unterschreiben(a, "Betrieb", "Prüfer A", "2025-03-01", nutzer="t")
        self.assertEqual(BS.offene_kriterien(a), [])
        BS.beobachtung_anlegen(a, _obs(art="dokumentierter_mangel", beleg="x", prioritaet="hoch"), nutzer="t")
        self.assertTrue(any("ohne Kostenschätzung" in k for k in BS.offene_kriterien(a)))
        self.assertTrue(A.audit_ok(a)[0])

    def test_baustelle_mit_beobachtung_nicht_loeschbar(self):
        a = _akte()
        nr = BS.baustelle_anlegen(a, nutzer="t")
        BS.beobachtung_anlegen(a, _obs(ort=f"Baustelle {nr}"), nutzer="t")
        with self.assertRaises(BS.BesichtigungFehler):
            BS.baustelle_entfernen(a, nr, nutzer="t", begruendung="x")
        BS.beobachtung_entfernen(a, "O-001", nutzer="t", begruendung="x")
        BS.baustelle_entfernen(a, nr, nutzer="t", begruendung="x")
        self.assertEqual(BS.daten(a)["baustellen"], [])


class Stufe5(unittest.TestCase):
    def test_bau_fragen_nicht_in_pflichtfragen_der_akte(self):
        a = DEMO.demo_akte()
        self.assertFalse(any(f["id"].startswith("BAU-") for f in P.offene_pflichtfragen(a, 5)))
        self.assertGreaterEqual(P.UMGESETZT_BIS, 5)
        krit = P.offene_kriterien(a, 5)
        self.assertTrue(any("nicht unterschrieben" in k for k in krit))     # Demo bewusst nicht abgeschlossen

    def test_migration_alter_akten(self):
        a = _akte()
        for k in ("bereinigungen", "anlagen", "besichtigung"):
            a.pop(k)
        A.migrieren(a)
        self.assertEqual((a["bereinigungen"], a["anlagen"]), ([], []))
        self.assertEqual(BS.daten(a)["baustellen"], [])


if __name__ == "__main__":
    unittest.main()
