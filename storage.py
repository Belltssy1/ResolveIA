"""Adaptador de persistência: SQLite local ou PostgreSQL no Supabase."""
import os
import sqlite3
from contextlib import contextmanager

def cloud():
    return os.getenv("VERCEL") == "1"

def postgres():
    return bool(os.getenv("DATABASE_URL", "").strip())

class Record(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

class Cursor:
    def __init__(self, raw):
        self.raw = raw
    @property
    def rowcount(self):
        return self.raw.rowcount
    def fetchone(self):
        row = self.raw.fetchone()
        return Record(row) if row is not None else None
    def fetchall(self):
        return [Record(r) for r in self.raw.fetchall()]
    def __iter__(self):
        return (Record(r) for r in self.raw)

class PGConnection:
    def __init__(self, raw):
        self.raw = raw
    def execute(self, sql, params=()):
        if sql.strip() == "BEGIN IMMEDIATE":
            # Serializa transações de alteração e arquivamento, inclusive entre instâncias.
            return Cursor(self.raw.execute("SELECT pg_advisory_xact_lock(382746231)"))
        return Cursor(self.raw.execute(sql.replace("?", "%s"), params))
    def executescript(self, sql):
        for statement in sql.split(";"):
            if statement.strip():
                self.execute(statement)
    def commit(self):
        self.raw.commit()
    def rollback(self):
        self.raw.rollback()
    def close(self):
        self.raw.close()

@contextmanager
def connection(path):
    if cloud() and not postgres():
        raise RuntimeError("Configure DATABASE_URL no Vercel. SQLite não é persistente na nuvem.")
    if postgres():
        import psycopg
        from psycopg.rows import dict_row
        raw = psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row,
            prepare_threshold=None, connect_timeout=10,
            sslmode="require" if cloud() else os.getenv("PGSSLMODE", "require"))
        c = PGConnection(raw)
        c.execute("SET LOCAL search_path TO resolve_app")
    else:
        c = sqlite3.connect(path, timeout=12)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()
