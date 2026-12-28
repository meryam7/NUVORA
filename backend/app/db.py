"""One connection and one transaction per request: commit on success, roll back on any error.

Uses pg8000, a pure-Python driver: it needs no native library, so it also runs on locked-down Windows machines."""
import json
import logging
import re
import ssl
import time
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from queue import Empty, LifoQueue
from threading import BoundedSemaphore
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo
import pg8000.dbapi
from flask import g
from . import config

TZ = ZoneInfo("Africa/Tunis")
MAX_CONNECTIONS, IDLE_CHECK = 10, 30

class DbError(Exception): pass
class UniqueViolation(DbError): pass
class ForeignKeyViolation(DbError): pass
class CheckViolation(DbError): pass
class ExclusionViolation(DbError): pass
_ERRORS = {"23505": UniqueViolation, "23503": ForeignKeyViolation, "23514": CheckViolation, "23P01": ExclusionViolation}

class Jsonb:
    """Marks a value to be stored as JSON rather than as a Postgres array."""
    def __init__(self, value):
        self.value = value
    def __str__(self):
        return json.dumps(self.value, ensure_ascii=False, default=str)

def connect(url=None):
    u = urlparse(url or config.DATABASE_URL)
    # Neon's pooled address drops session settings such as the time zone, so use the direct one. We pool here anyway.
    host = re.sub(r"^([^.]+)-pooler\.(.+\.neon\.tech)$", r"\1.\2", u.hostname or "localhost")
    mode = parse_qs(u.query).get("sslmode", [None])[0]
    ctx = None
    if host not in ("localhost", "127.0.0.1", "::1") and mode != "disable":
        ctx = ssl.create_default_context()
        if config.DATABASE_CA_FILE:
            ctx.load_verify_locations(config.DATABASE_CA_FILE)
    c = pg8000.dbapi.connect(user=unquote(u.username or "postgres"), password=unquote(u.password or ""), host=host, port=u.port or 5432,
                             database=(u.path or "/postgres").lstrip("/") or "postgres", ssl_context=ctx, timeout=30, tcp_keepalive=True)
    c.register_out_adapter(Jsonb, str)
    c.register_in_adapter(1082, date.fromisoformat)
    c.register_in_adapter(2950, uuid.UUID)
    c.register_in_adapter(1184, lambda s: _timestamptz(s))
    cur = c.cursor()
    cur.execute("set timezone to 'Africa/Tunis'")
    c.commit()
    return c

def _timestamptz(s):
    if len(s) > 3 and s[-3] in "+-":
        s += ":00"
    return datetime.fromisoformat(s)

class Pool:
    def __init__(self):
        self.idle, self.slots = LifoQueue(), BoundedSemaphore(MAX_CONNECTIONS)
    def get(self):
        if not self.slots.acquire(timeout=15):
            raise RuntimeError("Database is busy")
        try:
            while True:
                try:
                    c, used = self.idle.get_nowait()
                except Empty:
                    return connect()
                if time.monotonic() - used < IDLE_CHECK:
                    return c
                try:
                    c.cursor().execute("select 1"); c.rollback()
                    return c
                except Exception:
                    _close(c)
        except BaseException:
            self.slots.release()
            raise
    def put(self, c, healthy=True):
        if healthy:
            self.idle.put((c, time.monotonic()))
        else:
            _close(c)
        self.slots.release()

def _close(c):
    try:
        c.close()
    except Exception:
        pass

pool = Pool()

def execute(c, sql, params=None):
    cur = c.cursor()
    try:
        # Without parameters pg8000 sends the text as is, so %% must only be used together with parameters.
        cur.execute(sql, tuple(params)) if params else cur.execute(sql)
    except pg8000.dbapi.DatabaseError as e:
        info = e.args[0] if e.args and isinstance(e.args[0], dict) else {}
        raise _ERRORS.get(info.get("C"), DbError)(f"{info.get('M', e)} [{info.get('C')}]") from e
    return cur

def fetch(cur):
    if not cur.description:
        return []
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]

def standalone(sql, params):
    """Run one statement in its own transaction, outside any request."""
    c, ok = pool.get(), False
    try:
        execute(c, sql, params); c.commit(); ok = True
    finally:
        pool.put(c, ok)

def today() -> date:
    return datetime.now(TZ).date()

def conn():
    if "db" not in g:
        g.db = pool.get()
    return g.db

def q(sql, params=None):
    return fetch(execute(conn(), sql, params))

def one(sql, params=None):
    rows = q(sql, params)
    return rows[0] if rows else None

def val(sql, params=None):
    r = one(sql, params)
    return next(iter(r.values())) if r else None

def run(sql, params=None):
    return execute(conn(), sql, params).rowcount

def adapt(v):
    return Jsonb(v) if isinstance(v, (dict, list)) else v

def insert(table, data):
    return one(f"insert into {table} ({', '.join(data)}) values ({', '.join(['%s'] * len(data))}) returning *", [adapt(v) for v in data.values()])

def insert_many(table, rows, chunk=200):
    for i in range(0, len(rows), chunk):
        part, cols = rows[i:i + chunk], list(rows[0])
        marks = ", ".join(["(" + ", ".join(["%s"] * len(cols)) + ")"] * len(part))
        run(f"insert into {table} ({', '.join(cols)}) values {marks}", [adapt(r[k]) for r in part for k in cols])

def update(table, id_, data, key="id"):
    if not data:
        return one(f"select * from {table} where {key} = %s", [id_])
    return one(f"update {table} set {', '.join(f'{k} = %s' for k in data)} where {key} = %s returning *", [adapt(v) for v in data.values()] + [id_])

def after_commit(fn):
    g.setdefault("after_commit", []).append(fn)

def finish(ok):
    db, hooks = g.pop("db", None), g.pop("after_commit", [])
    if db is not None:
        healthy = False
        try:
            db.commit() if ok else db.rollback()
            healthy = True
        except Exception:
            if ok:
                raise
        finally:
            pool.put(db, healthy)
    if ok:
        for fn in hooks:
            try:
                fn()
            except Exception:
                logging.exception("after-commit hook failed")

def setting(key, default=None):
    v = val("select value from settings where key = %s", [key])
    return default if v is None else v
