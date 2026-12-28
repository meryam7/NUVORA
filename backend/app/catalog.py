"""Validated, permission-checked, audited CRUD for every simple entity."""
import re
import secrets
from flask import Blueprint, g, jsonify, request
from . import db, storage
from .auth import can, require
from .util import ApiError, arg_date, audit, body, clean, is_uuid, like, money, paged

bp = Blueprint("catalog", __name__, url_prefix="/api/staff")
S = lambda max=200, **k: {"type": "str", "max": max, **k}
REQ = {"required": True}
MONEY = {"type": "num", "min": 0, "required": True}
BOOL = lambda d: {"type": "bool", "default": d}
INT = lambda d, lo=0, hi=100000: {"type": "int", "default": d, "min": lo, "max": hi}
TEXT = {"type": "text", "notnull": True, "max": 3000}
DATE = {"type": "date"}
LIST = {"type": "list", "default": []}
I18N = {"type": "json", "default": {}}
URL = S(500, pattern=r"(/(?!/)|https://)[^\s]*", hint="Use a path starting with / or an https:// address.")
ENUM = lambda *o, **k: {"type": "enum", "options": list(o), **k}
DEPARTMENTS = ("reception", "housekeeping", "restaurant", "kitchen", "maintenance", "security", "management")
EXPENSES = ("food_supplies", "pool_maintenance", "cleaning_products", "salaries", "utilities", "maintenance", "laundry", "transportation", "marketing", "other")

RES = {
    "room-categories": dict(table="room_categories", label="name", perm="rooms.manage", search=["name", "description"], order="t.sort, t.name",
        extra="(select count(*)::int from rooms r where r.category_id = t.id and r.status = 'active') rooms_active",
        fields=dict(name=S(80, **REQ), description=TEXT, images=LIST, amenities=LIST, max_occupancy=INT(2, 1, 20), beds=S(80, **REQ), bed_count=INT(1, 1, 10),
                    size_m2=INT(20, 5, 2000), base_price=MONEY, featured=BOOL(False), active=BOOL(True), sort=INT(0), i18n=I18N)),
    "rooms": dict(table="rooms", label="number", perm="rooms.manage", search=["number", "notes"], order="t.number", filters=["category_id", "status"],
        extra="(select c.name from room_categories c where c.id = t.category_id) category_name",
        fields=dict(number=S(12, **REQ), floor=INT(0, -5, 200), category_id={"type": "uuid", **REQ}, status=ENUM("active", "maintenance", "inactive", default="active"), notes=S(300))),
    "meal-plans": dict(table="meal_plans", label="name", perm="rooms.manage", search=["name", "code"], order="t.sort, t.name",
        fields=dict(code=S(20, **REQ), name=S(80, **REQ), description=TEXT, includes=LIST, price_adult=MONEY, price_child=MONEY, active=BOOL(True), sort=INT(0), i18n=I18N)),
    "services": dict(table="services", label="name", perm="rooms.manage", search=["name", "description"], order="t.sort, t.name",
        fields=dict(name=S(80, **REQ), description=TEXT, icon=S(40, default="Sparkles"), price=MONEY, unit=ENUM("stay", "night", "person", "person_night", "unit", **REQ),
                    max_quantity=INT(1, 1, 99), min_notice_days=INT(0, 0, 60), available_from=DATE, available_to=DATE, active=BOOL(True), sort=INT(0), i18n=I18N)),
    "seasonal-rates": dict(table="seasonal_rates", label="name", perm="rooms.manage", search=["name"], order="t.priority desc, t.start_date nulls last",
        extra="(select c.name from room_categories c where c.id = t.category_id) category_name",
        fields=dict(name=S(80, **REQ), category_id={"type": "uuid"}, kind=ENUM("high_season", "low_season", "season", "weekend", "holiday", "special", **REQ), start_date=DATE, end_date=DATE,
                    weekdays={"type": "list", "of": int, "default": []}, adjust_type=ENUM("percent", "fixed", "override", **REQ), value={"type": "num", "required": True}, priority=INT(0), active=BOOL(True))),
    "taxes": dict(table="taxes", label="name", perm="rooms.manage", search=["name"], order="t.created_at",
        fields=dict(name=S(80, **REQ), type=ENUM("percent", "person_night", "stay", **REQ), value=MONEY, active=BOOL(True))),
    "promo-codes": dict(table="promo_codes", label="code", perm="promotions.manage", search=["code"], order="t.created_at desc",
        extra="(select count(*)::int from reservations r where r.promo_code_id = t.id and r.status not in ('cancelled','rejected')) used",
        fields=dict(code=S(30, pattern=r"[A-Za-z0-9_-]{3,30}", hint="Use 3 to 30 letters, digits, - or _.", **REQ), type=ENUM("percent", "fixed", **REQ), value={"type": "num", "min": money("0.01"), **REQ},
                    starts_on=DATE, ends_on=DATE, max_uses={"type": "int", "min": 1}, per_client_limit={"type": "int", "min": 1}, min_nights=INT(0), min_total={"type": "num", "min": 0, "default": 0}, active=BOOL(True))),
    "promotions": dict(table="promotions", label="title", perm="promotions.manage", search=["title", "description"], order="t.created_at desc",
        extra="(select p.code from promo_codes p where p.id = t.promo_code_id) promo_code",
        fields=dict(kind=ENUM("popup", "banner", **REQ), template=ENUM("classic", "split", "midnight", "coastal", default="classic"), title=S(120, **REQ), description=TEXT, image=URL,
                    discount_percent={"type": "int", "min": 1, "max": 100}, promo_code_id={"type": "uuid"}, cta_label=S(40), cta_url=URL, placement=ENUM("home", "rooms", "all", default="home"),
                    audience=ENUM("all", "visitors", "clients", "returning", default="all"), starts_on=DATE, ends_on=DATE, active=BOOL(False), i18n=I18N)),
    "expenses": dict(table="expenses", label="description", perm="finance.view", search=["description", "vendor", "category"], order="t.spent_on desc, t.created_at desc", filters=["category"], date="spent_on",
        extra="(select f.original_name from files f where f.id = t.file_id) file_name", owner="created_by",
        fields=dict(category=ENUM(*EXPENSES, **REQ), amount={"type": "num", "min": money("0.01"), **REQ}, spent_on={"type": "date", **REQ}, description=TEXT, vendor=S(120), file_id={"type": "uuid"}, is_demo=BOOL(False))),
    "employees": dict(table="employees", label="full_name", perm="hr.manage", search=["full_name", "code", "position", "email"], order="t.full_name", filters=["department", "status"],
        fields=dict(code=S(20, **REQ), full_name=S(120, **REQ), position=S(80, **REQ), department=ENUM(*DEPARTMENTS, **REQ), email={"type": "email"}, phone=S(40),
                    status=ENUM("active", "on_leave", "inactive", default="active"), hired_on=DATE, photo_id={"type": "uuid"})),
    "inventory": dict(table="inventory_items", label="name", perm="inventory.manage", search=["name"], order="t.name", filters=["category"],
        fields=dict(name=S(120, **REQ), category=ENUM("restaurant", "cleaning", "amenities", "maintenance", "other", **REQ), unit=S(20, default="pcs"), min_quantity={"type": "num", "min": 0, "default": 0})),
}

def resource(name):
    r = RES.get(name)
    if not r:
        raise ApiError("Not found.", 404)
    if not can(r["perm"]):
        raise ApiError("You do not have permission for this action.", 403)
    return r

def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "item"

def guarded(fn):
    """Turn database constraint failures into readable messages."""
    try:
        return fn()
    except db.UniqueViolation:
        raise ApiError("This code, name or number is already in use.", 409)
    except db.ForeignKeyViolation:
        raise ApiError("This record is used elsewhere. Deactivate it instead of deleting it.", 409)
    except db.CheckViolation:
        raise ApiError("These values do not fit together. Check the dates and amounts.", 422)

def check_file(r, d):
    kind = {"expenses": ("file_id", "expense_document"), "employees": ("photo_id", "employee_photo")}.get(r["table"])
    if kind and d.get(kind[0]) and not db.one("select 1 from files where id = %s and kind = %s", [d[kind[0]], kind[1]]):
        raise ApiError("The attached file was not found.", 422)

@bp.get("/crud/<name>")
@require()
def list_(name):
    r = resource(name)
    where, params, a = [], [], request.args
    if a.get("q"):
        where.append("(" + " or ".join(f"t.{c} ilike %s" for c in r["search"]) + ")"); params += [like(a["q"])] * len(r["search"])
    for f in r.get("filters", []):
        if a.get(f):
            where.append(f"t.{f}::text = %s"); params.append(a[f])
    if r.get("date"):
        for k, op in (("from", ">="), ("to", "<=")):
            if arg_date(k):
                where.append(f"t.{r['date']} {op} %s"); params.append(arg_date(k))
    out = paged("t.*" + (", " + r["extra"] if r.get("extra") else ""), f"{r['table']} t", where, params, r["order"])
    if name == "expenses":
        out["sum"] = db.val(f"select coalesce(sum(amount),0) from expenses t{' where ' + ' and '.join(where) if where else ''}", params)
    return jsonify(out)

@bp.post("/crud/<name>")
@require()
def create(name):
    r = resource(name)
    d = clean(body(), r["fields"])
    check_file(r, d)
    if name == "room-categories":
        d["slug"] = slugify(d["name"])
        if db.one("select 1 from room_categories where slug = %s", [d["slug"]]):
            d["slug"] += "-" + secrets.token_hex(2)
    if name == "services":
        d["code"] = slugify(d["name"]) + "-" + secrets.token_hex(2)
    if name == "promo-codes":
        d["code"] = d["code"].upper()
    if r.get("owner"):
        d[r["owner"]] = g.user["id"]
    row = guarded(lambda: db.insert(r["table"], d))
    audit("create", r["table"], row["id"], str(row[r["label"]] or ""), after=d)
    return jsonify(row), 201

@bp.patch("/crud/<name>/<id_>")
@require()
def patch(name, id_):
    r = resource(name)
    old = db.one(f"select * from {r['table']} where id = %s for update", [id_]) if is_uuid(id_) else None
    if not old:
        raise ApiError("Record not found.", 404)
    d = clean(body(), r["fields"], partial=True)
    check_file(r, d)
    if name == "promo-codes" and d.get("code"):
        d["code"] = d["code"].upper()
    row = guarded(lambda: db.update(r["table"], id_, d))
    audit("update", r["table"], id_, str(row[r["label"]] or ""), old, {k: row[k] for k in d})
    col = {"expenses": "file_id", "employees": "photo_id"}.get(name)
    if col and old[col] and old[col] != row[col]:
        storage.delete_file(old[col])
    return jsonify(row)

@bp.delete("/crud/<name>/<id_>")
@require()
def delete(name, id_):
    r = resource(name)
    old = db.one(f"select * from {r['table']} where id = %s", [id_]) if is_uuid(id_) else None
    if not old:
        raise ApiError("Record not found.", 404)
    if name == "employees" and db.one("select 1 from attendance where employee_id = %s union all select 1 from absence_records where employee_id = %s limit 1", [id_, id_]):
        raise ApiError("This employee has attendance history, which must be kept. Set the status to inactive instead.", 409)
    guarded(lambda: db.run(f"delete from {r['table']} where id = %s", [id_]))
    fid = old.get("file_id") or old.get("photo_id")
    if fid:
        storage.delete_file(fid)
    audit("delete", r["table"], id_, str(old[r["label"]] or ""), before=old)
    return jsonify(ok=True)

@bp.post("/inventory/<id_>/movement")
@require("inventory.manage")
def movement(id_):
    d = clean(body(), {"delta": {"type": "num", "required": True}, "reason": {"type": "str", "max": 200, "notnull": True}})
    old = db.one("select * from inventory_items where id = %s for update", [id_]) if is_uuid(id_) else None
    if not old:
        raise ApiError("Record not found.", 404)
    if old["quantity"] + d["delta"] < 0:
        raise ApiError(f"Only {old['quantity']:g} {old['unit']} in stock.", 422, {"delta": "Larger than the stock."})
    if not d["delta"]:
        raise ApiError("Enter a quantity.", 422, {"delta": "Required."})
    row = db.one("update inventory_items set quantity = quantity + %s where id = %s returning *", [d["delta"], id_])
    db.insert("inventory_movements", d | {"item_id": id_, "created_by": g.user["id"]})
    audit("stock_movement", "inventory_items", id_, old["name"], {"quantity": old["quantity"]}, {"quantity": row["quantity"]})
    return jsonify(row)

@bp.get("/inventory/<id_>/movements")
@require("inventory.manage")
def movements(id_):
    return jsonify(rows=db.q("""select m.*, u.full_name from inventory_movements m left join users u on u.id = m.created_by
                                where item_id::text = %s order by m.created_at desc limit 50""", [id_]))

@bp.get("/options")
@require()
def options():
    return jsonify(categories=db.q("select id, name, max_occupancy, base_price, active from room_categories order by sort, name"),
                   meal_plans=db.q("select id, name, price_adult, price_child, active from meal_plans order by sort"),
                   services=db.q("select id, name, price, unit, max_quantity, active from services order by sort, name"),
                   promo_codes=db.q("select id, code, active from promo_codes order by code") if can("promotions.manage") else [])
