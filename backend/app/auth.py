import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from functools import wraps
from threading import Lock
from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from . import config, db, mailer
from .util import ApiError, audit, body, clean

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
COOKIE = "nuvora_session"
SESSION_DAYS = 7
PERMISSIONS = {
    "reservations.manage": "Manage reservations",
    "reservations.price": "Adjust reservation prices",
    "payments.record": "Record payments and refunds",
    "rooms.manage": "Manage rooms, prices and services",
    "hr.manage": "Manage employees and attendance",
    "hr.documents": "Access private employee documents",
    "inventory.manage": "Manage stock",
    "finance.view": "View and manage finances",
    "promotions.manage": "Manage promotions",
    "reviews.moderate": "Moderate reviews",
}
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
_DUMMY = generate_password_hash(secrets.token_hex(8))
_hits, _lock = defaultdict(deque), Lock()

def rate_limit(bucket, limit, seconds):
    key, now = f"{bucket}:{request.remote_addr}", time.monotonic()
    with _lock:
        d = _hits[key]
        while d and d[0] < now - seconds:
            d.popleft()
        if len(d) >= limit:
            raise ApiError("Too many attempts. Please wait a few minutes and try again.", 429)
        d.append(now)
        return key, now

def forgive(hit):
    """Uncount a successful attempt: staff often share one hotel connection."""
    with _lock:
        if hit[1] in _hits[hit[0]]:
            _hits[hit[0]].remove(hit[1])

def load_user():
    g.user = None
    token = request.cookies.get(COOKIE)
    if not token:
        return
    u = db.one("""select u.id, u.email, u.full_name, u.phone, u.role, u.locale, u.status,
                         coalesce(u.permissions, r.permissions) as permissions
                  from sessions s join users u on u.id = s.user_id join roles r on r.key = u.role
                  where s.token_hash = %s and s.expires_at > now()""", [sha(token)])
    if u and u["status"] == "active":
        g.user = u

def can(perm, user=None):
    u = user or g.user
    return bool(u) and (u["role"] == "admin" or (u["role"] == "manager" and perm in (u["permissions"] or [])))

def require(*perms, any_of=False):
    """Staff route guard: signed in as staff and holding the listed permissions."""
    def deco(fn):
        @wraps(fn)
        def inner(*a, **k):
            if not g.user:
                raise ApiError("Please sign in.", 401)
            if g.user["role"] not in ("manager", "admin"):
                raise ApiError("You do not have access to this area.", 403)
            ok = any(map(can, perms)) if any_of else all(map(can, perms))
            if perms and not ok:
                raise ApiError("You do not have permission for this action.", 403)
            return fn(*a, **k)
        return inner
    return deco

def admin_only(fn):
    @wraps(fn)
    def inner(*a, **k):
        if not g.user:
            raise ApiError("Please sign in.", 401)
        if g.user["role"] != "admin":
            raise ApiError("Administrator access only.", 403)
        return fn(*a, **k)
    return inner

def client_only(fn):
    @wraps(fn)
    def inner(*a, **k):
        if not g.user or g.user["role"] != "client":
            raise ApiError("Please sign in to your guest account.", 401)
        return fn(*a, **k)
    return inner

def public_user(u):
    if not u:
        return None
    perms = list(PERMISSIONS) if u["role"] == "admin" else (u["permissions"] or [])
    return {k: u[k] for k in ("id", "email", "full_name", "phone", "role", "locale")} | {"permissions": perms}

def start_session(user_id):
    token = secrets.token_urlsafe(32)
    db.run("delete from sessions where expires_at < now()")
    db.run("insert into sessions(token_hash, user_id, expires_at) values (%s,%s, now() + %s)",
           [sha(token), user_id, timedelta(days=SESSION_DAYS)])
    db.run("update users set last_login_at = now() where id = %s", [user_id])
    user = db.one("""select u.*, coalesce(u.permissions, r.permissions) as permissions from users u
                     join roles r on r.key = u.role where u.id = %s""", [user_id])
    g.user = user
    resp = jsonify(user=public_user(user))
    resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="Lax",
                    secure=config.COOKIE_SECURE, path="/")
    return resp

@bp.get("/me")
def me():
    return jsonify(user=public_user(g.user))

@bp.post("/login")
def login():
    hit = rate_limit("login", 10, 300)
    d = clean(body(), {"email": {"type": "email", "required": True},
                       "password": {"type": "password", "required": True},
                       "portal": {"type": "enum", "options": ["client", "manager", "admin"], "required": True}})
    u = db.one("select id, password_hash, role, status from users where lower(email) = %s", [d["email"]])
    ok = check_password_hash(u["password_hash"] if u else _DUMMY, d["password"])
    if not (u and ok and u["role"] == d["portal"]):
        raise ApiError("Incorrect email or password.", 401)
    if u["status"] != "active":
        raise ApiError("This account is suspended. Please contact the hotel.", 403)
    forgive(hit)
    resp = start_session(u["id"])
    if u["role"] != "client":
        audit("login", "session", u["id"], g.user["full_name"])
    return resp

PASSWORD = {"type": "password", "required": True, "min": 8, "max": 128}

@bp.post("/register")
def register():
    rate_limit("register", 10, 3600)
    d = clean(body(), {"full_name": {"type": "str", "required": True, "max": 120}, "email": {"type": "email", "required": True},
                       "phone": {"type": "str", "max": 40}, "country": {"type": "str", "max": 80}, "password": PASSWORD,
                       "locale": {"type": "enum", "options": ["en", "fr", "ar"], "default": "en"}})
    if db.one("select 1 from users where lower(email) = %s", [d["email"]]):
        raise ApiError("An account already exists for this email.", 409, {"email": "Already registered."})
    u = db.insert("users", {"email": d["email"], "password_hash": generate_password_hash(d["password"]),
                            "full_name": d["full_name"], "phone": d["phone"], "role": "client", "locale": d["locale"]})
    # Earlier guest bookings with this email are NOT attached: the address is unverified.
    # The customer adds them with their booking reference instead.
    db.run("""insert into clients(user_id, full_name, email, phone, country) values (%s,%s,%s,%s,%s)
              on conflict (lower(email)) do update set user_id = excluded.user_id""",
           [u["id"], d["full_name"], d["email"], d["phone"], d["country"]])
    resp = start_session(u["id"])
    audit("register", "client", u["id"], d["full_name"])
    return resp

@bp.post("/logout")
def logout():
    token = request.cookies.get(COOKIE)
    if token:
        db.run("delete from sessions where token_hash = %s", [sha(token)])
    resp = jsonify(ok=True)
    resp.delete_cookie(COOKIE, path="/")
    return resp

@bp.patch("/me")
def update_me():
    if not g.user:
        raise ApiError("Please sign in.", 401)
    d = clean(body(), {"full_name": {"type": "str", "required": True, "max": 120}, "phone": {"type": "str", "max": 40},
                       "locale": {"type": "enum", "options": ["en", "fr", "ar"], "default": "en"}}, partial=True)
    return jsonify(user=public_user(g.user | db.update("users", g.user["id"], d) | {"permissions": g.user["permissions"]}))

@bp.post("/password")
def change_password():
    if not g.user:
        raise ApiError("Please sign in.", 401)
    rate_limit("password", 10, 600)
    d = clean(body(), {"current": {"type": "password", "required": True}, "password": PASSWORD})
    if not check_password_hash(db.val("select password_hash from users where id = %s", [g.user["id"]]), d["current"]):
        raise ApiError("Your current password is incorrect.", 422, {"current": "Incorrect password."})
    db.update("users", g.user["id"], {"password_hash": generate_password_hash(d["password"])})
    db.run("delete from sessions where user_id = %s and token_hash <> %s", [g.user["id"], sha(request.cookies[COOKIE])])
    return jsonify(ok=True)

def reset_link(user_id, hours=2):
    token = secrets.token_urlsafe(32)
    db.run("delete from password_resets where user_id = %s", [user_id])
    db.run("insert into password_resets(token_hash, user_id, expires_at) values (%s,%s, now() + %s)",
           [sha(token), user_id, timedelta(hours=hours)])
    return f"{config.APP_URL}/reset-password?token={token}"

@bp.post("/forgot")
def forgot():
    rate_limit("forgot", 5, 900)
    d = clean(body(), {"email": {"type": "email", "required": True}})
    u = db.one("select id, full_name, email from users where lower(email) = %s and status = 'active'", [d["email"]])
    if u:
        mailer.send(u["email"], "Reset your NUVORA password", f"Hello {u['full_name']},",
                    ["Use the button below to choose a new password. The link works once and expires in 2 hours.",
                     "If you did not ask for this, you can ignore this email."],
                    ("Choose a new password", reset_link(u["id"])))
    return jsonify(ok=True, email=mailer.live())   # same answer whether or not the account exists

@bp.post("/reset")
def reset():
    rate_limit("reset", 10, 900)
    d = clean(body(), {"token": {"type": "str", "required": True}, "password": PASSWORD})
    r = db.one("""update password_resets set used_at = now() where token_hash = %s and used_at is null
                  and expires_at > now() returning user_id""", [sha(d["token"])])
    if not r:
        raise ApiError("This link has expired or was already used. Request a new one.", 400)
    u = db.update("users", r["user_id"], {"password_hash": generate_password_hash(d["password"])})
    db.run("delete from sessions where user_id = %s", [r["user_id"]])
    return jsonify(role=u["role"])
