import secrets
from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash
from . import config, db, mailer, storage
from .auth import PERMISSIONS, admin_only, require, reset_link
from .util import ApiError, arg_date, audit, body, clean, is_uuid, like, paged

bp = Blueprint("admin", __name__, url_prefix="/api/staff/admin")

@bp.get("/users")
@admin_only
def users():
    a, where, params = request.args, ["u.role = any(%s)"], [(request.args.get("role") or "manager,admin").split(",")]
    if a.get("status"):
        where.append("u.status = %s"); params.append(a["status"])
    if a.get("q"):
        where.append("(u.full_name ilike %s or u.email ilike %s)"); params += [like(a["q"])] * 2
    return jsonify(paged("""u.id, u.email, u.full_name, u.phone, u.role, u.status, u.last_login_at, u.created_at, m.job_title, coalesce(u.permissions, r.permissions) permissions""",
                         "users u join roles r on r.key = u.role left join managers m on m.user_id = u.id", where, params, "u.full_name") | {"all_permissions": PERMISSIONS})

@bp.get("/clients")
@admin_only
def clients():
    a, where, params = request.args, [], []
    if a.get("q"):
        where.append("(c.full_name ilike %s or c.email ilike %s or c.phone ilike %s)"); params += [like(a["q"])] * 3
    return jsonify(paged("""c.id, c.full_name, c.email, c.phone, c.country, c.created_at,
        (select count(*)::int from reservations r where r.client_id = c.id) bookings,
        (select coalesce(sum(r.total),0) from reservations r where r.client_id = c.id and r.status in ('confirmed','completed')) value""",
        "clients c", where, params, "c.created_at desc, c.id"))

FIELDS = {"full_name": {"type": "str", "required": True, "max": 120}, "phone": {"type": "str", "max": 40}, "job_title": {"type": "str", "max": 80},
          "permissions": {"type": "list", "default": []}}

def check_perms(p):
    if any(x not in PERMISSIONS for x in p):
        raise ApiError("Unknown permission.", 422)

def deliver_link(u, invite):
    link = reset_link(u["id"], 48 if invite else 2)
    mailer.send(u["email"], "Your NUVORA manager account" if invite else "Reset your NUVORA password", f"Hello {u['full_name']},",
                ["An account was created for you. Choose your password to get started." if invite else "An administrator started a password reset for your account."], ("Choose your password", link))
    # Only while email is off does the administrator get the link to pass on in person.
    return None if mailer.live() else link

@bp.post("/users")
@admin_only
def create_manager():
    d = clean(body(), FIELDS | {"email": {"type": "email", "required": True}})
    check_perms(d["permissions"])
    db.run("delete from users where role = 'client' and lower(email) = %s", [d["email"]])   # a closed guest account must not block a manager
    if db.one("select 1 from users where lower(email) = %s", [d["email"]]):
        raise ApiError("An account already exists for this email.", 409, {"email": "Already in use."})
    title = d.pop("job_title")
    u = db.insert("users", d | {"role": "manager", "password_hash": generate_password_hash(secrets.token_urlsafe(32))})
    db.insert("managers", {"user_id": u["id"], "job_title": title, "created_by": g.user["id"]})
    audit("create", "manager", u["id"], u["full_name"], after={"email": u["email"], "permissions": d["permissions"]})
    return jsonify(id=u["id"], link=deliver_link(u, True)), 201

def target(uid):
    u = db.one("select * from users where id = %s and role <> 'client' for update", [uid]) if is_uuid(uid) else None
    if not u:
        raise ApiError("Account not found.", 404)
    return u

@bp.patch("/users/<uid>")
@admin_only
def edit_user(uid):
    u = target(uid)
    d = clean(body(), FIELDS | {"status": {"type": "enum", "options": ["active", "suspended"], "required": True}}, partial=True)
    if d.get("status") == "suspended" and str(u["id"]) == str(g.user["id"]):
        raise ApiError("You cannot suspend your own account.", 409)
    if "permissions" in d:
        if u["role"] != "manager":
            raise ApiError("Only manager permissions can be changed.", 409)
        check_perms(d["permissions"])
    if "job_title" in d:
        title = d.pop("job_title")
        if u["role"] == "manager":
            db.run("insert into managers(user_id, job_title) values (%s,%s) on conflict (user_id) do update set job_title = excluded.job_title", [uid, title])
    row = db.update("users", uid, d)
    if d.get("status") == "suspended":
        db.run("delete from sessions where user_id = %s", [uid])   # signs the person out everywhere
    audit("update", u["role"], uid, u["full_name"], u, {k: row[k] for k in d})
    return jsonify(ok=True)

@bp.post("/users/<uid>/reset")
@admin_only
def reset_user(uid):
    u = target(uid)
    link = deliver_link(u, False)
    db.run("delete from sessions where user_id = %s", [uid])
    audit("reset_password", u["role"], uid, u["full_name"])
    return jsonify(link=link)

@bp.get("/audit")
@admin_only
def audit_list():
    a, where, params = request.args, [], []
    for k in ("entity", "action", "role"):
        if a.get(k):
            where.append(f"{k} = %s"); params.append(a[k])
    if a.get("q"):
        where.append("(user_label ilike %s or entity_label ilike %s)"); params += [like(a["q"])] * 2
    for k, op in (("from", ">="), ("to", "<=")):
        if arg_date(k):
            where.append(f"created_at::date {op} %s"); params.append(arg_date(k))
    return jsonify(paged("*", "audit_logs", where, params, "id desc", 25) | {"entities": [r["entity"] for r in db.q("select distinct entity from audit_logs order by 1")],
                                                                          "actions": [r["action"] for r in db.q("select distinct action from audit_logs order by 1")]})

SETTINGS = {
    "hotel": {"name": {"type": "str", "required": True, "max": 80}, "address": {"type": "str", "max": 200, "notnull": True}, "phone": {"type": "str", "max": 40, "notnull": True},
              "email": {"type": "email", "required": True}, "currency": {"type": "str", "required": True, "pattern": "[A-Z]{3}", "hint": "Use a 3-letter code such as TND."},
              "tax_id": {"type": "str", "max": 60, "notnull": True}, "map_url": {"type": "str", "max": 500, "notnull": True, "pattern": r"https://\S+", "hint": "Must start with https://"},
              "check_in_time": {"type": "time", "required": True}, "check_out_time": {"type": "time", "required": True}},
    "booking_rules": {"min_nights": {"type": "int", "required": True, "min": 1, "max": 30}, "max_nights": {"type": "int", "required": True, "min": 1, "max": 365}, "max_advance_days": {"type": "int", "required": True, "min": 1, "max": 730}},
    "cancellation_policy": {"free_days": {"type": "int", "required": True, "min": 0, "max": 90}, "late_fee_percent": {"type": "int", "required": True, "min": 0, "max": 100}},
}

@bp.get("/settings")
@admin_only
def get_settings():
    return jsonify({k: db.setting(k, {}) for k in (*SETTINGS, "content")} | {"demo_mode": db.setting("demo_mode", False), "integrations": {
        "email": mailer.live(), "email_key": bool(config.BREVO_API_KEY or config.RESEND_API_KEY), "email_from": config.EMAIL_FROM, 
        "hosted_database": not any(h in config.DATABASE_URL for h in ("@localhost", "@127.0.0.1")), "card_gateway": False}})

@bp.put("/settings/<key>")
@admin_only
def put_setting(key):
    if key == "demo_mode":
        value = bool(body().get("value"))
    elif key == "content":
        value = clean_content(body())
    elif key in SETTINGS:
        value = clean(body(), SETTINGS[key])
        value = {k: str(v) if hasattr(v, "isoformat") else v for k, v in value.items()}
    else:
        raise ApiError("Unknown setting.", 404)
    old = db.setting(key)
    db.run("insert into settings(key, value) values (%s,%s) on conflict (key) do update set value = excluded.value", [key, db.Jsonb(value)])
    wrap = lambda v: v if isinstance(v, dict) else {key: v}
    audit("update", "website_content" if key == "content" else "settings", None, key.replace("_", " "), wrap(old or {}), wrap(value))
    return jsonify(value=value)

TRI = lambda n: {"type": "json", "default": {}, "len": n}

def tri(v, limit):
    """{en, fr, ar} text."""
    if not isinstance(v, dict) or not str(v.get("en") or "").strip():
        raise ApiError("The English text is required.", 422)
    return {l: str(v.get(l) or "").strip()[:limit] for l in ("en", "fr", "ar")}

def clean_content(d):
    faqs = d.get("faqs") or []
    if not isinstance(faqs, list) or len(faqs) > 30:
        raise ApiError("Invalid questions.", 422)
    return {"hero_title": tri(d.get("hero_title"), 120), "hero_text": tri(d.get("hero_text"), 400), "intro_title": tri(d.get("intro_title"), 160), "intro_text": tri(d.get("intro_text"), 2000),
            "faqs": [{"q": tri(f.get("q"), 300), "a": tri(f.get("a"), 2000)} for f in faqs if isinstance(f, dict)]}

@bp.get("/emails")
@admin_only
def emails():
    return jsonify(paged("*", "email_log", [], [], "created_at desc"))

# Review moderation can be delegated to managers.
reviews_bp = Blueprint("reviews", __name__, url_prefix="/api/staff/reviews")

@reviews_bp.get("")
@require("reviews.moderate")
def reviews():
    st = request.args.get("status")
    return jsonify(paged("v.*, r.reference, r.departure", "reviews v join reservations r on r.id = v.reservation_id", ["v.status = %s"] if st else [], [st] if st else [], "v.created_at desc"))

@reviews_bp.patch("/<id_>")
@require("reviews.moderate")
def moderate(id_):
    d = clean(body(), {"status": {"type": "enum", "options": ["pending", "approved", "rejected"], "required": True}})
    old = db.one("select * from reviews where id = %s", [id_]) if is_uuid(id_) else None
    if not old:
        raise ApiError("Review not found.", 404)
    row = db.update("reviews", id_, d)
    audit("moderate", "review", id_, old["author_name"], {"status": old["status"]}, d)
    return jsonify(row)
