"""Adatbázis-kapcsolat kezelése (SQLite)."""
import os
import sqlite3
import unicodedata

from flask import current_app, g

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def connect(path):
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.create_collation("HU", _magyar_rendezes)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _alap(szoveg):
    return "".join(c for c in unicodedata.normalize("NFD", (szoveg or "").lower())
                   if not unicodedata.combining(c))


def _magyar_rendezes(a, b):
    """Egyszerűsített magyar rendezés: ékezetes betű az alapbetűje mellé kerül."""
    ka, kb = (_alap(a), a), (_alap(b), b)
    return (ka > kb) - (ka < kb)


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_schema(conn):
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
