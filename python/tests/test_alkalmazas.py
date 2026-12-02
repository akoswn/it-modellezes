"""Automata tesztek. Futtatás a projekt gyökeréből:  python -m unittest -v

A T01–T10 tesztek a dokumentáció 5. fejezetében leírt teszteseteket
valósítják meg, ugyanazokkal a tesztadatokkal. Az E-kezdetűek kiegészítő tesztek.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
import seed  # noqa: E402
import services as s  # noqa: E402
from app import create_app  # noqa: E402


class Alap(unittest.TestCase):
    def setUp(self):
        fd, self.utvonal = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        seed.feltolt(self.utvonal)
        self.app = create_app({"TESTING": True, "DATABASE": self.utvonal})
        self.kliens = self.app.test_client()
        self.conn = db.connect(self.utvonal)

    def tearDown(self):
        self.conn.close()
        os.remove(self.utvonal)

    # segédfüggvények
    def belep(self, nev="admin", jelszo="admin123"):
        return self.kliens.post("/login", data={"felhasznalonev": nev, "jelszo": jelszo})

    def alk(self, cikkszam):
        return self.conn.execute("SELECT * FROM alkatresz WHERE cikkszam=?", (cikkszam,)).fetchone()

    def mozgasok_szama(self, alkatresz_id):
        return self.conn.execute(
            "SELECT COUNT(*) FROM keszletmozgas WHERE alkatresz_id=?", (alkatresz_id,)).fetchone()[0]

    def uj_alkatresz_urlap(self, **felulir):
        adat = {"cikkszam": "FK-1005", "nev": "Hátsó féktárcsa (pár)", "kategoria_id": "1",
                "beszallito_id": "1", "gyarto": "Brembo", "beszerzesi_ar": "12400",
                "eladasi_ar": "18900", "min_keszlet": "2", "polchely": "A-01-4",
                "nyito_keszlet": "4", "modellek": ["3", "4"]}
        adat.update(felulir)
        return adat


class Tesztesetek(Alap):
    def test_T01_bejelentkezes_helyes_adatokkal(self):
        v = self.belep("admin", "admin123")
        self.assertEqual(v.status_code, 302)
        self.assertTrue(v.location.endswith("/"))
        self.assertIn("Irányítópult", self.kliens.get("/").get_data(as_text=True))

    def test_T02_bejelentkezes_hibas_jelszoval(self):
        v = self.belep("admin", "rossz123")
        self.assertEqual(v.status_code, 401)
        self.assertIn("Hibás felhasználónév vagy jelszó.", v.get_data(as_text=True))
        # védett oldal továbbra is a belépésre irányít
        self.assertIn("/login", self.kliens.get("/alkatreszek").location)

    def test_T03_uj_alkatresz_ervenyes_adatokkal(self):
        self.belep()
        v = self.kliens.post("/alkatreszek/uj", data=self.uj_alkatresz_urlap())
        self.assertEqual(v.status_code, 302)
        a = self.alk("FK-1005")
        self.assertIsNotNone(a)
        self.assertEqual(a["keszlet"], 4)
        self.assertEqual(self.mozgasok_szama(a["id"]), 1)
        self.assertEqual(len(s.alkatresz_modellek(self.conn, a["id"])), 2)

    def test_T04_duplikalt_cikkszam_kisbetuvel(self):
        self.belep()
        elotte = self.conn.execute("SELECT COUNT(*) FROM alkatresz").fetchone()[0]
        v = self.kliens.post("/alkatreszek/uj", data=self.uj_alkatresz_urlap(cikkszam="sz-2001"))
        self.assertEqual(v.status_code, 400)
        self.assertIn("SZ-2001 cikkszám már szerepel", v.get_data(as_text=True))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM alkatresz").fetchone()[0], elotte)

    def test_T05_eladasi_ar_kisebb_mint_beszerzesi(self):
        self.belep()
        v = self.kliens.post("/alkatreszek/uj",
                             data=self.uj_alkatresz_urlap(beszerzesi_ar="5000", eladasi_ar="4000"))
        self.assertEqual(v.status_code, 400)
        self.assertIn("Az eladási ár nem lehet kisebb a beszerzési árnál.", v.get_data(as_text=True))
        self.assertIsNone(self.alk("FK-1005"))

    def test_T06_hibas_formatumu_cikkszam(self):
        self.belep()
        v = self.kliens.post("/alkatreszek/uj", data=self.uj_alkatresz_urlap(cikkszam="A#"))
        self.assertEqual(v.status_code, 400)
        self.assertIn("A cikkszám 3–20 karakter lehet", v.get_data(as_text=True))

    def test_T07_bevetelezes(self):
        self.belep("raktar", "raktar123")
        a = self.alk("SZ-2002")
        self.assertEqual(a["keszlet"], 3)
        v = self.kliens.post("/mozgas/uj", data={"alkatresz_id": a["id"], "tipus": "BE",
                                                  "mennyiseg": "12", "megjegyzes": "Szállítólevél DA-90114"})
        self.assertEqual(v.status_code, 302)
        self.assertEqual(self.alk("SZ-2002")["keszlet"], 15)
        utolso = s.mozgasnaplo(self.conn, alkatresz_id=a["id"], limit=1)[0]
        self.assertEqual((utolso["tipus"], utolso["mennyiseg"], utolso["uj_keszlet"]), ("BE", 12, 15))
        self.assertEqual(utolso["felhasznalo_nev"], "Nagy Anna")

    def test_T08_kiadas_tobb_mint_a_keszlet(self):
        self.belep("raktar", "raktar123")
        a = self.alk("SZ-2002")
        elotte = self.mozgasok_szama(a["id"])
        v = self.kliens.post("/mozgas/uj", data={"alkatresz_id": a["id"], "tipus": "KI",
                                                  "mennyiseg": "10", "megjegyzes": "Munkalap #2026-0470"})
        self.assertEqual(v.status_code, 400)
        self.assertIn("Nincs elegendő készlet: 3 db érhető el, 10 db kiadását kérték.",
                      v.get_data(as_text=True))
        self.assertEqual(self.alk("SZ-2002")["keszlet"], 3)
        self.assertEqual(self.mozgasok_szama(a["id"]), elotte)

    def test_T09_kiadas_a_teljes_keszletre(self):
        self.belep("raktar", "raktar123")
        a = self.alk("MG-3002")
        self.assertEqual(a["keszlet"], 2)
        v = self.kliens.post("/mozgas/uj", data={"alkatresz_id": a["id"], "tipus": "KI",
                                                  "mennyiseg": "2", "megjegyzes": "Munkalap #2026-0471"})
        self.assertEqual(v.status_code, 302)
        self.assertEqual(self.alk("MG-3002")["keszlet"], 0)
        alacsonyak = [x["cikkszam"] for x in s.alkatresz_keres(self.conn, csak_alacsony=True)]
        self.assertIn("MG-3002", alacsonyak)

    def test_T10_leltarkorrekcio_indoklassal_es_anelkul(self):
        self.belep()
        a = self.alk("EL-5002")
        self.assertEqual(a["keszlet"], 5)
        v = self.kliens.post("/mozgas/uj", data={"alkatresz_id": a["id"], "tipus": "KORR",
                                                  "mennyiseg": "4", "megjegyzes": ""})
        self.assertEqual(v.status_code, 400)
        self.assertIn("indoklás megadása kötelező", v.get_data(as_text=True))
        self.assertEqual(self.alk("EL-5002")["keszlet"], 5)
        v = self.kliens.post("/mozgas/uj", data={"alkatresz_id": a["id"], "tipus": "KORR",
                                                  "mennyiseg": "4", "megjegyzes": "1 db törött, selejtezve"})
        self.assertEqual(v.status_code, 302)
        self.assertEqual(self.alk("EL-5002")["keszlet"], 4)
        utolso = s.mozgasnaplo(self.conn, alkatresz_id=a["id"], limit=1)[0]
        self.assertEqual((utolso["tipus"], utolso["mennyiseg"]), ("KORR", -1))


class Kiegeszito(Alap):
    def test_E01_raktaros_nem_torolhet(self):
        self.belep("raktar", "raktar123")
        a = self.alk("FK-1001")
        self.assertEqual(self.kliens.post(f"/alkatreszek/{a['id']}/torol").status_code, 403)
        self.assertEqual(self.alk("FK-1001")["aktiv"], 1)

    def test_E02_torles_mozgassal_inaktival(self):
        self.belep()
        a = self.alk("FK-1001")
        self.kliens.post(f"/alkatreszek/{a['id']}/torol")
        self.assertEqual(self.alk("FK-1001")["aktiv"], 0)
        self.assertNotIn("FK-1001", [x["cikkszam"] for x in s.alkatresz_keres(self.conn)])
        with self.assertRaises(s.ValidationError):
            s.keszletmozgas_rogzit(self.conn, a["id"], "BE", 1, 1)

    def test_E03_kereses_jarmumodellre_es_szovegre(self):
        golf = self.conn.execute("SELECT id FROM jarmumodell WHERE modell='Golf VII'").fetchone()[0]
        talalat = {x["cikkszam"] for x in s.alkatresz_keres(self.conn, "szűrő", modell_id=golf)}
        self.assertEqual(talalat, {"SZ-2001", "SZ-2002", "SZ-2003"})

    def test_E04_kategoria_hasznalatban_nem_torolheto(self):
        with self.assertRaises(s.ValidationError):
            s.kategoria_torol(self.conn, 1)

    def test_E05_csv_export(self):
        self.belep()
        v = self.kliens.get("/riport/keszlet.csv")
        szoveg = v.get_data(as_text=True)
        self.assertEqual(v.status_code, 200)
        self.assertIn("Cikkszám;Megnevezés", szoveg)
        self.assertEqual(len(szoveg.strip().splitlines()), 17)  # fejléc + 16 tétel


if __name__ == "__main__":
    unittest.main(verbosity=2)
