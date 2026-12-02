"""Üzleti logika: validáció, alkatrész- és készletkezelés, riportok.

A függvények egy nyitott sqlite3 kapcsolatot kapnak, így a webes
felülettől függetlenül is tesztelhetők.
"""
import csv
import io
import re
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

CIKKSZAM_MINTA = re.compile(r"^[A-Z0-9][A-Z0-9\-]{2,19}$")
EMAIL_MINTA = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOZGAS_TIPUSOK = {"BE": "Bevételezés", "KI": "Kiadás", "KORR": "Leltárkorrekció"}


class ValidationError(Exception):
    """Egy vagy több, felhasználónak szóló hibaüzenet."""

    def __init__(self, hibak):
        if isinstance(hibak, str):
            hibak = [hibak]
        self.hibak = list(hibak)
        super().__init__("; ".join(self.hibak))


def most():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _egesz(ertek, mezo, hibak, minimum=0, kotelezo=True):
    """Szövegből egész számot képez; hiba esetén üzenetet tesz a listába."""
    if ertek is None or str(ertek).strip() == "":
        if kotelezo:
            hibak.append(f"A(z) {mezo} megadása kötelező.")
        return None
    try:
        szam = int(str(ertek).strip())
    except ValueError:
        hibak.append(f"A(z) {mezo} csak egész szám lehet.")
        return None
    if szam < minimum:
        hibak.append(f"A(z) {mezo} nem lehet kisebb, mint {minimum}.")
        return None
    return szam


# ---------------------------------------------------------------- felhasználók

def felhasznalo_letrehoz(conn, felhasznalonev, jelszo, teljes_nev, szerepkor):
    conn.execute(
        "INSERT INTO felhasznalo (felhasznalonev, jelszo_hash, teljes_nev, szerepkor)"
        " VALUES (?, ?, ?, ?)",
        (felhasznalonev, generate_password_hash(jelszo, method="pbkdf2:sha256"), teljes_nev, szerepkor),
    )
    conn.commit()


def bejelentkezes(conn, felhasznalonev, jelszo):
    """Visszaadja a felhasználó sorát, vagy ValidationError-t dob."""
    if not felhasznalonev or not jelszo:
        raise ValidationError("A felhasználónév és a jelszó megadása kötelező.")
    sor = conn.execute(
        "SELECT * FROM felhasznalo WHERE felhasznalonev = ?", (felhasznalonev.strip(),)
    ).fetchone()
    if sor is None or not check_password_hash(sor["jelszo_hash"], jelszo):
        raise ValidationError("Hibás felhasználónév vagy jelszó.")
    return sor


# ------------------------------------------------------------------ alkatrész

def alkatresz_validal(conn, adat, alkatresz_id=None):
    """Ellenőrzi az alkatrész-űrlap adatait, és tisztított szótárat ad vissza."""
    hibak = []
    cikkszam = (adat.get("cikkszam") or "").strip().upper()
    nev = (adat.get("nev") or "").strip()

    if not cikkszam:
        hibak.append("A cikkszám megadása kötelező.")
    elif not CIKKSZAM_MINTA.match(cikkszam):
        hibak.append(
            "A cikkszám 3–20 karakter lehet, és csak betűt, számot, kötőjelet tartalmazhat."
        )
    else:
        letezo = conn.execute(
            "SELECT id FROM alkatresz WHERE cikkszam = ?", (cikkszam,)
        ).fetchone()
        if letezo and letezo["id"] != alkatresz_id:
            hibak.append(f"A(z) {cikkszam} cikkszám már szerepel a nyilvántartásban.")

    if not nev:
        hibak.append("A megnevezés megadása kötelező.")
    elif len(nev) > 100:
        hibak.append("A megnevezés legfeljebb 100 karakter lehet.")

    kategoria_id = _egesz(adat.get("kategoria_id"), "kategória", hibak, minimum=1)
    if kategoria_id and not conn.execute(
        "SELECT 1 FROM kategoria WHERE id = ?", (kategoria_id,)
    ).fetchone():
        hibak.append("A kiválasztott kategória nem létezik.")

    beszallito_id = _egesz(adat.get("beszallito_id"), "beszállító", hibak, 1, kotelezo=False)
    beszerzesi = _egesz(adat.get("beszerzesi_ar"), "beszerzési ár", hibak)
    eladasi = _egesz(adat.get("eladasi_ar"), "eladási ár", hibak)
    min_keszlet = _egesz(adat.get("min_keszlet", 0), "minimális készlet", hibak)

    if beszerzesi is not None and eladasi is not None and eladasi < beszerzesi:
        hibak.append("Az eladási ár nem lehet kisebb a beszerzési árnál.")

    if hibak:
        raise ValidationError(hibak)

    modell_idk = [int(m) for m in adat.get("modellek", []) if str(m).isdigit()]
    return {
        "cikkszam": cikkszam,
        "nev": nev,
        "kategoria_id": kategoria_id,
        "beszallito_id": beszallito_id,
        "gyarto": (adat.get("gyarto") or "").strip() or None,
        "beszerzesi_ar": beszerzesi,
        "eladasi_ar": eladasi,
        "min_keszlet": min_keszlet,
        "polchely": (adat.get("polchely") or "").strip().upper() or None,
        "modellek": modell_idk,
    }


def _kompatibilitas_ment(conn, alkatresz_id, modell_idk):
    conn.execute("DELETE FROM kompatibilitas WHERE alkatresz_id = ?", (alkatresz_id,))
    conn.executemany(
        "INSERT INTO kompatibilitas (alkatresz_id, jarmumodell_id) VALUES (?, ?)",
        [(alkatresz_id, m) for m in set(modell_idk)],
    )


def alkatresz_letrehoz(conn, adat, felhasznalo_id, nyito_keszlet=0):
    """Új alkatrész felvétele; a nyitókészletet bevételezésként naplózza."""
    tiszta = alkatresz_validal(conn, adat)
    hibak = []
    nyito = _egesz(nyito_keszlet, "nyitókészlet", hibak)
    if hibak:
        raise ValidationError(hibak)
    cur = conn.execute(
        """INSERT INTO alkatresz (cikkszam, nev, kategoria_id, beszallito_id, gyarto,
               beszerzesi_ar, eladasi_ar, keszlet, min_keszlet, polchely)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
        (tiszta["cikkszam"], tiszta["nev"], tiszta["kategoria_id"], tiszta["beszallito_id"],
         tiszta["gyarto"], tiszta["beszerzesi_ar"], tiszta["eladasi_ar"],
         tiszta["min_keszlet"], tiszta["polchely"]),
    )
    uj_id = cur.lastrowid
    _kompatibilitas_ment(conn, uj_id, tiszta["modellek"])
    conn.commit()
    if nyito:
        keszletmozgas_rogzit(conn, uj_id, "BE", nyito, felhasznalo_id, "Nyitókészlet")
    return uj_id


def alkatresz_modosit(conn, alkatresz_id, adat):
    tiszta = alkatresz_validal(conn, adat, alkatresz_id)
    conn.execute(
        """UPDATE alkatresz SET cikkszam=?, nev=?, kategoria_id=?, beszallito_id=?, gyarto=?,
               beszerzesi_ar=?, eladasi_ar=?, min_keszlet=?, polchely=? WHERE id=?""",
        (tiszta["cikkszam"], tiszta["nev"], tiszta["kategoria_id"], tiszta["beszallito_id"],
         tiszta["gyarto"], tiszta["beszerzesi_ar"], tiszta["eladasi_ar"],
         tiszta["min_keszlet"], tiszta["polchely"], alkatresz_id),
    )
    _kompatibilitas_ment(conn, alkatresz_id, tiszta["modellek"])
    conn.commit()


def alkatresz_torol(conn, alkatresz_id):
    """Ha van mozgása, csak inaktiválja (a napló megmarad); különben törli.

    Visszatérési érték: 'torolve' vagy 'inaktivalva'.
    """
    van_mozgas = conn.execute(
        "SELECT 1 FROM keszletmozgas WHERE alkatresz_id = ? LIMIT 1", (alkatresz_id,)
    ).fetchone()
    if van_mozgas:
        conn.execute("UPDATE alkatresz SET aktiv = 0 WHERE id = ?", (alkatresz_id,))
        conn.commit()
        return "inaktivalva"
    conn.execute("DELETE FROM alkatresz WHERE id = ?", (alkatresz_id,))
    conn.commit()
    return "torolve"


def alkatresz_aktival(conn, alkatresz_id):
    conn.execute("UPDATE alkatresz SET aktiv = 1 WHERE id = ?", (alkatresz_id,))
    conn.commit()


def alkatresz_lekerd(conn, alkatresz_id):
    return conn.execute(
        """SELECT a.*, k.nev AS kategoria_nev, b.nev AS beszallito_nev
           FROM alkatresz a
           JOIN kategoria k ON k.id = a.kategoria_id
           LEFT JOIN beszallito b ON b.id = a.beszallito_id
           WHERE a.id = ?""",
        (alkatresz_id,),
    ).fetchone()


def alkatresz_modellek(conn, alkatresz_id):
    return conn.execute(
        """SELECT m.* FROM jarmumodell m
           JOIN kompatibilitas k ON k.jarmumodell_id = m.id
           WHERE k.alkatresz_id = ? ORDER BY m.marka, m.modell, m.evjarat_tol""",
        (alkatresz_id,),
    ).fetchall()


def alkatresz_keres(conn, szoveg="", kategoria_id=None, modell_id=None,
                    csak_alacsony=False, inaktiv_is=False):
    """Keresés cikkszámra, névre, gyártóra; szűrés kategóriára és járműmodellre."""
    sql = [
        """SELECT a.*, k.nev AS kategoria_nev, b.nev AS beszallito_nev
           FROM alkatresz a
           JOIN kategoria k ON k.id = a.kategoria_id
           LEFT JOIN beszallito b ON b.id = a.beszallito_id
           WHERE 1=1"""
    ]
    param = []
    if not inaktiv_is:
        sql.append("AND a.aktiv = 1")
    szoveg = (szoveg or "").strip()
    if szoveg:
        minta = f"%{szoveg.lower()}%"
        sql.append("AND (lower(a.cikkszam) LIKE ? OR lower(a.nev) LIKE ? OR lower(a.gyarto) LIKE ?)")
        param += [minta, minta, minta]
    if kategoria_id:
        sql.append("AND a.kategoria_id = ?")
        param.append(int(kategoria_id))
    if modell_id:
        sql.append(
            "AND EXISTS (SELECT 1 FROM kompatibilitas c WHERE c.alkatresz_id = a.id"
            " AND c.jarmumodell_id = ?)"
        )
        param.append(int(modell_id))
    if csak_alacsony:
        sql.append("AND a.min_keszlet > 0 AND a.keszlet <= a.min_keszlet")
    sql.append("ORDER BY a.nev COLLATE HU")
    return conn.execute(" ".join(sql), param).fetchall()


# --------------------------------------------------------------- készletmozgás

def keszletmozgas_rogzit(conn, alkatresz_id, tipus, mennyiseg, felhasznalo_id,
                         megjegyzes=None, datum=None):
    """Bevételezés (BE), kiadás (KI) vagy leltárkorrekció (KORR) rögzítése.

    KORR esetén a `mennyiseg` a leltárban megszámolt új készlet.
    Visszaadja az új készletet.
    """
    hibak = []
    if tipus not in MOZGAS_TIPUSOK:
        hibak.append("Ismeretlen mozgástípus.")
    minimum = 0 if tipus == "KORR" else 1
    menny = _egesz(mennyiseg, "mennyiség", hibak, minimum=minimum)
    if hibak:
        raise ValidationError(hibak)

    alk = conn.execute("SELECT * FROM alkatresz WHERE id = ?", (alkatresz_id,)).fetchone()
    if alk is None:
        raise ValidationError("A megadott alkatrész nem létezik.")
    if not alk["aktiv"]:
        raise ValidationError("Inaktív alkatrészre nem rögzíthető készletmozgás.")

    regi = alk["keszlet"]
    if tipus == "BE":
        uj, valtozas = regi + menny, menny
    elif tipus == "KI":
        if menny > regi:
            raise ValidationError(
                f"Nincs elegendő készlet: {regi} db érhető el, {menny} db kiadását kérték."
            )
        uj, valtozas = regi - menny, -menny
    else:  # KORR
        if menny == regi:
            raise ValidationError("A megszámolt készlet megegyezik a nyilvántartottal.")
        if not (megjegyzes or "").strip():
            raise ValidationError("Leltárkorrekciónál az indoklás megadása kötelező.")
        uj, valtozas = menny, menny - regi

    conn.execute("UPDATE alkatresz SET keszlet = ? WHERE id = ?", (uj, alkatresz_id))
    conn.execute(
        """INSERT INTO keszletmozgas (alkatresz_id, tipus, mennyiseg, uj_keszlet, datum,
               felhasznalo_id, megjegyzes) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (alkatresz_id, tipus, valtozas, uj, datum or most(), felhasznalo_id,
         (megjegyzes or "").strip() or None),
    )
    conn.commit()
    return uj


def mozgasnaplo(conn, alkatresz_id=None, tipus=None, datum_tol=None, datum_ig=None, limit=500):
    sql = [
        """SELECT m.*, a.cikkszam, a.nev AS alkatresz_nev, f.teljes_nev AS felhasznalo_nev
           FROM keszletmozgas m
           JOIN alkatresz a ON a.id = m.alkatresz_id
           JOIN felhasznalo f ON f.id = m.felhasznalo_id WHERE 1=1"""
    ]
    param = []
    if alkatresz_id:
        sql.append("AND m.alkatresz_id = ?")
        param.append(int(alkatresz_id))
    if tipus in MOZGAS_TIPUSOK:
        sql.append("AND m.tipus = ?")
        param.append(tipus)
    if datum_tol:
        sql.append("AND m.datum >= ?")
        param.append(datum_tol)
    if datum_ig:
        sql.append("AND m.datum <= ?")
        param.append(datum_ig + " 23:59")
    sql.append("ORDER BY m.datum DESC, m.id DESC LIMIT ?")
    param.append(limit)
    return conn.execute(" ".join(sql), param).fetchall()


# ----------------------------------------------------------------- törzsadatok

def kategoria_ment(conn, nev, leiras="", kategoria_id=None):
    nev = (nev or "").strip()
    if not nev:
        raise ValidationError("A kategória neve kötelező.")
    letezo = conn.execute("SELECT id FROM kategoria WHERE lower(nev) = lower(?)", (nev,)).fetchone()
    if letezo and letezo["id"] != kategoria_id:
        raise ValidationError(f"Már létezik „{nev}” nevű kategória.")
    if kategoria_id:
        conn.execute("UPDATE kategoria SET nev=?, leiras=? WHERE id=?", (nev, leiras, kategoria_id))
    else:
        conn.execute("INSERT INTO kategoria (nev, leiras) VALUES (?, ?)", (nev, leiras))
    conn.commit()


def kategoria_torol(conn, kategoria_id):
    db = conn.execute(
        "SELECT COUNT(*) FROM alkatresz WHERE kategoria_id = ?", (kategoria_id,)
    ).fetchone()[0]
    if db:
        raise ValidationError(
            f"A kategória nem törölhető, mert {db} alkatrész tartozik hozzá."
        )
    conn.execute("DELETE FROM kategoria WHERE id = ?", (kategoria_id,))
    conn.commit()


def beszallito_ment(conn, adat, beszallito_id=None):
    hibak = []
    nev = (adat.get("nev") or "").strip()
    email = (adat.get("email") or "").strip()
    if not nev:
        hibak.append("A beszállító neve kötelező.")
    if email and not EMAIL_MINTA.match(email):
        hibak.append("Az e-mail cím formátuma hibás.")
    letezo = conn.execute("SELECT id FROM beszallito WHERE lower(nev)=lower(?)", (nev,)).fetchone()
    if nev and letezo and letezo["id"] != beszallito_id:
        hibak.append(f"Már létezik „{nev}” nevű beszállító.")
    if hibak:
        raise ValidationError(hibak)
    ertekek = (nev, (adat.get("telefon") or "").strip(), email, (adat.get("cim") or "").strip())
    if beszallito_id:
        conn.execute("UPDATE beszallito SET nev=?, telefon=?, email=?, cim=? WHERE id=?",
                     ertekek + (beszallito_id,))
    else:
        conn.execute("INSERT INTO beszallito (nev, telefon, email, cim) VALUES (?,?,?,?)", ertekek)
    conn.commit()


def beszallito_torol(conn, beszallito_id):
    db = conn.execute(
        "SELECT COUNT(*) FROM alkatresz WHERE beszallito_id = ?", (beszallito_id,)
    ).fetchone()[0]
    if db:
        raise ValidationError(f"A beszállító nem törölhető, mert {db} alkatrész hivatkozik rá.")
    conn.execute("DELETE FROM beszallito WHERE id = ?", (beszallito_id,))
    conn.commit()


def jarmumodell_ment(conn, adat):
    hibak = []
    marka = (adat.get("marka") or "").strip()
    modell = (adat.get("modell") or "").strip()
    if not marka:
        hibak.append("A márka megadása kötelező.")
    if not modell:
        hibak.append("A modell megadása kötelező.")
    tol = _egesz(adat.get("evjarat_tol"), "évjárat (tól)", hibak, minimum=1900)
    ig = _egesz(adat.get("evjarat_ig"), "évjárat (ig)", hibak, minimum=1900, kotelezo=False)
    if tol and ig and ig < tol:
        hibak.append("Az évjárat vége nem lehet korábbi a kezdeténél.")
    if hibak:
        raise ValidationError(hibak)
    try:
        conn.execute(
            "INSERT INTO jarmumodell (marka, modell, evjarat_tol, evjarat_ig, motor)"
            " VALUES (?, ?, ?, ?, ?)",
            (marka, modell, tol, ig, (adat.get("motor") or "").strip() or None),
        )
    except Exception as exc:  # UNIQUE megsértése
        raise ValidationError("Ez a járműmodell már szerepel a listában.") from exc
    conn.commit()


def jarmumodell_torol(conn, modell_id):
    conn.execute("DELETE FROM jarmumodell WHERE id = ?", (modell_id,))
    conn.commit()


# --------------------------------------------------------------------- riport

def osszesito(conn):
    sor = conn.execute(
        """SELECT COUNT(*) AS tetelek,
                  COALESCE(SUM(keszlet), 0) AS darab,
                  COALESCE(SUM(keszlet * beszerzesi_ar), 0) AS beszerzesi_ertek,
                  COALESCE(SUM(keszlet * eladasi_ar), 0) AS eladasi_ertek,
                  COALESCE(SUM(CASE WHEN min_keszlet > 0 AND keszlet <= min_keszlet THEN 1 ELSE 0 END), 0) AS alacsony
           FROM alkatresz WHERE aktiv = 1"""
    ).fetchone()
    return dict(sor)


def keszletertek_kategoriankent(conn):
    return conn.execute(
        """SELECT k.nev, COUNT(a.id) AS tetelek, COALESCE(SUM(a.keszlet), 0) AS darab,
                  COALESCE(SUM(a.keszlet * a.beszerzesi_ar), 0) AS ertek
           FROM kategoria k LEFT JOIN alkatresz a ON a.kategoria_id = k.id AND a.aktiv = 1
           GROUP BY k.id ORDER BY ertek DESC"""
    ).fetchall()


def rendelesi_javaslat(conn):
    """Alacsony készletű tételek és a minimum kétszereséig javasolt rendelési mennyiség."""
    return conn.execute(
        """SELECT a.*, b.nev AS beszallito_nev,
                  (a.min_keszlet * 2 - a.keszlet) AS javasolt
           FROM alkatresz a LEFT JOIN beszallito b ON b.id = a.beszallito_id
           WHERE a.aktiv = 1 AND a.min_keszlet > 0 AND a.keszlet <= a.min_keszlet
           ORDER BY b.nev COLLATE HU, a.nev COLLATE HU"""
    ).fetchall()


def keszlet_csv(conn):
    kimenet = io.StringIO()
    iro = csv.writer(kimenet, delimiter=";")
    iro.writerow(["Cikkszám", "Megnevezés", "Kategória", "Gyártó", "Készlet",
                  "Min. készlet", "Beszerzési ár", "Eladási ár", "Készletérték", "Polchely"])
    for a in alkatresz_keres(conn):
        iro.writerow([a["cikkszam"], a["nev"], a["kategoria_nev"], a["gyarto"] or "",
                      a["keszlet"], a["min_keszlet"], a["beszerzesi_ar"], a["eladasi_ar"],
                      a["keszlet"] * a["beszerzesi_ar"], a["polchely"] or ""])
    return "﻿" + kimenet.getvalue()  # BOM, hogy az Excel jól olvassa az ékezeteket
