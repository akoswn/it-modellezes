# Autóalkatrész-nyilvántartó

IT modellezés és alkalmazásfejlesztés – gyakorlati beadandó.
Webes alkalmazás egy autószerviz / alkatrész-kereskedés raktárkészletének nyilvántartására.

**Technológia:** Python 3.10+, Flask, SQLite (beépített), Jinja2 sablonok, saját CSS – külső CDN nélkül.

## Indítás

```bash
pip install -r requirements.txt
python seed.py        # adatbázis létrehozása mintaadatokkal (alkatresz.db)
python app.py         # http://127.0.0.1:5000
```

Ha az `alkatresz.db` nem létezik, az `app.py` első indításkor automatikusan feltölti.

## Belépési adatok (mintaadatok)

| Felhasználó | Jelszó     | Szerepkör       |
|-------------|------------|-----------------|
| admin       | admin123   | adminisztrátor  |
| raktar      | raktar123  | raktáros        |

## Tesztek

```bash
python -m unittest -v
```

A `tests/test_alkalmazas.py` T01–T10 tesztjei a dokumentáció tesztelési tervének
10 tesztesetét futtatják ugyanazokkal a tesztadatokkal; az E01–E05 kiegészítő tesztek.

## Felépítés

| Fájl               | Szerep                                                        |
|--------------------|---------------------------------------------------------------|
| `app.py`           | Flask útvonalak, jogosultságkezelés (nézet/vezérlő réteg)     |
| `services.py`      | Üzleti logika és validáció (a webes felülettől független)     |
| `db.py`            | Adatbázis-kapcsolat                                           |
| `schema.sql`       | Táblák, kulcsok, megszorítások                                |
| `seed.py`          | Mintaadatok                                                   |
| `templates/`       | 10 képernyő HTML-sablonja                                     |
| `static/style.css` | Megjelenés                                                    |
| `tests/`           | Automata tesztek                                              |
