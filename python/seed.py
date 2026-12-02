"""Mintaadatok betöltése. Futtatás: python seed.py  (felülírja az adatbázist!)"""
import os
import sys

import db
import services as s

KATEGORIAK = [
    ("Fékrendszer", "Fékbetétek, féktárcsák, fékfolyadék"),
    ("Szűrők", "Olaj-, levegő-, pollen- és üzemanyagszűrők"),
    ("Motor és gyújtás", "Gyújtógyertyák, szíjak, tömítések"),
    ("Futómű", "Lengéscsillapítók, gömbfejek, szilentblokkok"),
    ("Elektromos rendszer", "Akkumulátorok, izzók, generátorok"),
    ("Kipufogó", "Dobok, csövek, bilincsek"),
]

BESZALLITOK = [
    ("Alkatrész Centrum Kft.", "+36 1 555 0101", "rendeles@alkatreszcentrum.example", "1097 Budapest, Gyáli út 10."),
    ("Duna Autóalkatrész Zrt.", "+36 96 555 202", "info@dunaauto.example", "9027 Győr, Ipar u. 4."),
    ("Motorex Kereskedelmi Kft.", "+36 52 555 303", "beszerzes@motorex.example", "4030 Debrecen, Mikepércsi út 7."),
]

MODELLEK = [
    ("Suzuki", "Swift", 2010, 2017, "1.2 benzin"),
    ("Opel", "Astra J", 2009, 2015, "1.6 benzin"),
    ("Volkswagen", "Golf VII", 2012, 2020, "1.4 TSI"),
    ("Skoda", "Octavia III", 2013, 2020, "1.6 TDI"),
    ("Ford", "Focus III", 2011, 2018, "1.0 EcoBoost"),
]

# cikkszám, név, kat, besz, gyártó, beszerzési, eladási, min, polc, modell indexek, nyitókészlet
ALKATRESZEK = [
    ("FK-1001", "Első fékbetét készlet", 1, 1, "Brembo", 9800, 14900, 4, "A-01-1", [3, 4], 12),
    ("FK-1002", "Első féktárcsa (pár)", 1, 1, "Brembo", 18500, 27900, 2, "A-01-2", [3, 4], 5),
    ("FK-1003", "Hátsó fékbetét készlet", 1, 2, "TRW", 7200, 10900, 4, "A-01-3", [1, 2], 3),
    ("FK-1004", "Fékfolyadék DOT4 1 l", 1, 3, "ATE", 2600, 3990, 10, "A-02-1", [], 24),
    ("SZ-2001", "Olajszűrő", 2, 2, "Mann-Filter", 2100, 3490, 10, "B-01-1", [3, 4], 30),
    ("SZ-2002", "Levegőszűrő", 2, 2, "Mann-Filter", 3400, 5290, 6, "B-01-2", [3], 4),
    ("SZ-2003", "Pollenszűrő aktívszenes", 2, 2, "Bosch", 4100, 6490, 5, "B-01-3", [1, 2, 3], 9),
    ("SZ-2004", "Üzemanyagszűrő (dízel)", 2, 1, "Bosch", 6900, 10490, 3, "B-02-1", [4], 6),
    ("MG-3001", "Gyújtógyertya iridium", 3, 3, "NGK", 3900, 5990, 16, "C-01-1", [1, 2, 3, 5], 40),
    ("MG-3002", "Vezérműszíj készlet vízpumpával", 3, 1, "Contitech", 38500, 54900, 1, "C-02-1", [4], 2),
    ("MG-3003", "Hosszbordás szíj", 3, 3, "Gates", 4600, 6990, 3, "C-01-2", [2, 5], 1),
    ("FU-4001", "Első lengéscsillapító", 4, 1, "Sachs", 16800, 24900, 2, "D-01-1", [3, 4], 4),
    ("FU-4002", "Stabilizátor pálcika", 4, 2, "Lemförder", 4300, 6590, 4, "D-01-2", [1, 3, 4, 5], 8),
    ("EL-5001", "Akkumulátor 12V 60Ah", 5, 3, "Varta", 26500, 36900, 3, "E-01-1", [1, 2, 3, 4, 5], 5),
    ("EL-5002", "H7 izzó (pár)", 5, 3, "Osram", 2900, 4490, 10, "E-02-1", [2, 3, 4, 5], 7),
    ("KI-6001", "Kipufogó hátsó dob", 6, 1, "Walker", 21900, 31900, 1, "F-01-1", [2], 1),
]

# (cikkszám, típus, mennyiség, dátum, felhasználó index, megjegyzés)
MOZGASOK = [
    ("FK-1001", "KI", 2, "2026-09-02 09:14", 2, "Munkalap #2026-0412"),
    ("SZ-2001", "KI", 4, "2026-09-03 10:40", 2, "Munkalap #2026-0415"),
    ("MG-3001", "KI", 8, "2026-09-05 14:05", 2, "Munkalap #2026-0421"),
    ("SZ-2002", "BE", 6, "2026-09-08 08:30", 2, "Szállítólevél DA-88213"),
    ("SZ-2002", "KI", 7, "2026-09-10 11:20", 2, "Munkalap #2026-0433"),
    ("FK-1003", "KI", 2, "2026-09-12 15:45", 2, "Munkalap #2026-0440"),
    ("EL-5002", "KORR", 5, "2026-09-15 17:00", 1, "Havi leltár: 2 db sérült, selejtezve"),
    ("MG-3003", "KI", 1, "2026-09-18 09:05", 2, "Munkalap #2026-0452"),
    ("FU-4001", "KI", 2, "2026-09-21 13:30", 2, "Munkalap #2026-0460"),
    ("FK-1004", "KI", 3, "2026-09-22 10:10", 2, "Munkalap #2026-0463"),
]


def feltolt(utvonal):
    conn = db.connect(utvonal)
    db.init_schema(conn)
    s.felhasznalo_letrehoz(conn, "admin", "admin123", "Kovács Péter", "admin")
    s.felhasznalo_letrehoz(conn, "raktar", "raktar123", "Nagy Anna", "raktaros")
    for nev, leiras in KATEGORIAK:
        s.kategoria_ment(conn, nev, leiras)
    for nev, tel, email, cim in BESZALLITOK:
        s.beszallito_ment(conn, {"nev": nev, "telefon": tel, "email": email, "cim": cim})
    for marka, modell, tol, ig, motor in MODELLEK:
        s.jarmumodell_ment(conn, {"marka": marka, "modell": modell, "evjarat_tol": tol,
                                  "evjarat_ig": ig, "motor": motor})
    for (csz, nev, kat, besz, gyarto, bar, ear, mink, polc, modl, nyito) in ALKATRESZEK:
        uj = s.alkatresz_letrehoz(conn, {
            "cikkszam": csz, "nev": nev, "kategoria_id": kat, "beszallito_id": besz,
            "gyarto": gyarto, "beszerzesi_ar": bar, "eladasi_ar": ear, "min_keszlet": mink,
            "polchely": polc, "modellek": [str(m) for m in modl]}, 1)
        # nyitókészlet fix dátummal
        s.keszletmozgas_rogzit(conn, uj, "BE", nyito, 1, "Nyitókészlet", "2026-09-01 08:00")
    for csz, tipus, menny, datum, fid, megj in MOZGASOK:
        aid = conn.execute("SELECT id FROM alkatresz WHERE cikkszam=?", (csz,)).fetchone()[0]
        s.keszletmozgas_rogzit(conn, aid, tipus, menny, fid, megj, datum)
    conn.close()


if __name__ == "__main__":
    cel = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "alkatresz.db")
    feltolt(cel)
    print(f"Mintaadatok betöltve: {cel}")
