-- Autóalkatrész-nyilvántartó rendszer – adatbázis séma (SQLite)

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS keszletmozgas;
DROP TABLE IF EXISTS kompatibilitas;
DROP TABLE IF EXISTS alkatresz;
DROP TABLE IF EXISTS jarmumodell;
DROP TABLE IF EXISTS beszallito;
DROP TABLE IF EXISTS kategoria;
DROP TABLE IF EXISTS felhasznalo;

CREATE TABLE felhasznalo (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    felhasznalonev  TEXT    NOT NULL UNIQUE,
    jelszo_hash     TEXT    NOT NULL,
    teljes_nev      TEXT    NOT NULL,
    szerepkor       TEXT    NOT NULL CHECK (szerepkor IN ('admin', 'raktaros'))
);

CREATE TABLE kategoria (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nev     TEXT NOT NULL UNIQUE,
    leiras  TEXT
);

CREATE TABLE beszallito (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nev     TEXT NOT NULL UNIQUE,
    telefon TEXT,
    email   TEXT,
    cim     TEXT
);

CREATE TABLE jarmumodell (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    marka        TEXT    NOT NULL,
    modell       TEXT    NOT NULL,
    evjarat_tol  INTEGER NOT NULL,
    evjarat_ig   INTEGER,
    motor        TEXT,
    UNIQUE (marka, modell, evjarat_tol, motor)
);

CREATE TABLE alkatresz (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cikkszam        TEXT    NOT NULL UNIQUE,
    nev             TEXT    NOT NULL,
    kategoria_id    INTEGER NOT NULL REFERENCES kategoria(id),
    beszallito_id   INTEGER REFERENCES beszallito(id),
    gyarto          TEXT,
    beszerzesi_ar   INTEGER NOT NULL CHECK (beszerzesi_ar >= 0),
    eladasi_ar      INTEGER NOT NULL CHECK (eladasi_ar >= 0),
    keszlet         INTEGER NOT NULL DEFAULT 0 CHECK (keszlet >= 0),
    min_keszlet     INTEGER NOT NULL DEFAULT 0 CHECK (min_keszlet >= 0),
    polchely        TEXT,
    aktiv           INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE kompatibilitas (
    alkatresz_id    INTEGER NOT NULL REFERENCES alkatresz(id) ON DELETE CASCADE,
    jarmumodell_id  INTEGER NOT NULL REFERENCES jarmumodell(id) ON DELETE CASCADE,
    PRIMARY KEY (alkatresz_id, jarmumodell_id)
);

CREATE TABLE keszletmozgas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    alkatresz_id    INTEGER NOT NULL REFERENCES alkatresz(id),
    tipus           TEXT    NOT NULL CHECK (tipus IN ('BE', 'KI', 'KORR')),
    mennyiseg       INTEGER NOT NULL,
    uj_keszlet      INTEGER NOT NULL,
    datum           TEXT    NOT NULL,
    felhasznalo_id  INTEGER NOT NULL REFERENCES felhasznalo(id),
    megjegyzes      TEXT
);

CREATE INDEX idx_alkatresz_nev ON alkatresz(nev);
CREATE INDEX idx_mozgas_alkatresz ON keszletmozgas(alkatresz_id);
CREATE INDEX idx_mozgas_datum ON keszletmozgas(datum);
