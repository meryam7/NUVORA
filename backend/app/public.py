import time
from datetime import timedelta
from flask import Blueprint, g, jsonify, request
from . import db, pricing
from .auth import PERMISSIONS, can
from .util import ApiError, arg_date, is_uuid, notify

bp = Blueprint("public", __name__, url_prefix="/api")

@bp.get("/public/site")
def site():
    client = g.user and g.user["role"] == "client"
    audiences = ["all", "clients" if client else "visitors"]
    if client and db.one("select 1 from reservations where user_id = %s and status = 'completed'", [g.user["id"]]):
        audiences.append("returning")
    t = db.today()
    return jsonify(
        hotel=db.setting("hotel", {}), content=db.setting("content", {}), rules=db.setting("booking_rules", {}), cancellation=db.setting("cancellation_policy", {}), today=t,
        categories=db.q("""select id, slug, name, description, images, amenities, max_occupancy, beds, bed_count, size_m2, base_price, featured, i18n from room_categories c
                           where active and exists(select 1 from rooms r where r.category_id = c.id and r.status <> 'inactive') order by sort, name"""),
        meal_plans=db.q("select id, code, name, description, includes, price_adult, price_child, i18n from meal_plans where active order by sort"),
        services=db.q("""select id, name, description, icon, price, unit, max_quantity, min_notice_days, available_from, available_to, i18n from services
                         where active and (available_to is null or available_to >= %s) order by sort, name""", [t]),
        promotions=db.q("""select p.id, p.kind, p.template, p.title, p.description, p.image, p.discount_percent, p.cta_label, p.cta_url, p.placement, p.starts_on, p.ends_on, p.i18n, c.code promo_code
            from promotions p left join promo_codes c on c.id = p.promo_code_id and c.active where p.active and (p.starts_on is null or p.starts_on <= %s) and (p.ends_on is null or p.ends_on >= %s)
            and p.audience = any(%s) order by p.created_at desc""", [t, t, audiences]),
        reviews=db.q("""select v.author_name, v.rating, v.title, v.body, v.created_at from reviews v where v.status = 'approved' order by v.created_at desc limit 9"""),
        rating=db.one("select round(avg(rating), 1) average, count(*)::int n from reviews where status = 'approved'"))

@bp.get("/public/availability")
def availability():
    ci, co = arg_date("check_in"), arg_date("check_out")
    if not ci or not co or co <= ci or ci < db.today() or (co - ci).days > 90:
        raise ApiError("Choose a valid check-in and check-out date.", 422)
    free, rates, out = pricing.free_rooms(ci, co), pricing.load_rates(), {}
    for c in db.q("select id, base_price from room_categories where active"):
        prices = [pricing.nightly_price(c["base_price"], c["id"], d, rates)[0] for d in pricing.nights(ci, co)]
        out[str(c["id"])] = {"free": free.get(str(c["id"]), 0), "from": min(prices), "total": sum(prices), "average": sum(prices) / len(prices)}
    return jsonify(nights=(co - ci).days, categories=out)

# ---------- notifications ----------
_last_check = 0.0

def daily_checks():
    """Date-driven reminders. Deduplicated by key, so running often is harmless."""
    global _last_check
    if time.monotonic() - _last_check < 300 and _last_check:
        return
    _last_check = time.monotonic()
    t = db.today()
    for r in db.q("select id, reference, contact_name, arrival from reservations where status = 'confirmed' and checked_in_at is null and arrival between %s and %s", [t, t + timedelta(days=1)]):
        notify("check_in", f"Check-in {'today' if r['arrival'] == t else 'tomorrow'}: {r['contact_name']}", r["reference"], f"/staff/reservations/{r['id']}", permission="reservations.manage", dedupe=f"in:{r['id']}:{r['arrival']}")
    for r in db.q("select id, reference, contact_name, departure from reservations where status = 'confirmed' and checked_in_at is not null and departure <= %s", [t + timedelta(days=1)]):
        notify("check_out", f"Check-out due {r['departure']:%d %b}: {r['contact_name']}", r["reference"], f"/staff/reservations/{r['id']}", permission="reservations.manage", dedupe=f"out:{r['id']}:{r['departure']}")
    for r in db.q("select d.id, d.expires_on, e.full_name from employee_documents d join employees e on e.id = d.employee_id where d.expires_on between %s and %s", [t, t + timedelta(days=14)]):
        notify("document_expiry", f"Document expires {r['expires_on']:%d %b}: {r['full_name']}", "", "/staff/absences", permission="hr.manage", dedupe=f"doc:{r['id']}:{r['expires_on']}")
    for r in db.q("""select x.id, x.document_deadline, e.full_name from absence_records x join employees e on e.id = x.employee_id where x.document_deadline <= %s and x.approval = 'pending'
                     and not exists(select 1 from employee_documents d where d.absence_id = x.id)""", [t + timedelta(days=3)]):
        notify("document_deadline", f"Supporting document due {r['document_deadline']:%d %b}: {r['full_name']}", "No document received yet", "/staff/absences", permission="hr.manage", dedupe=f"due:{r['id']}:{r['document_deadline']}")
    for r in db.q("select id, name, quantity, unit from inventory_items where quantity <= min_quantity"):
        notify("low_stock", f"Low stock: {r['name']}", f"{r['quantity']:g} {r['unit']} left", "/staff/inventory", permission="inventory.manage", dedupe=f"stock:{r['id']}:{t}")

def mine():
    """SQL filter for notifications this user may see."""
    if g.user["role"] == "client":
        return "n.user_id = %s and %s::text[] is not null", [g.user["id"], []]
    return "(n.user_id = %s or n.permission = any(%s))", [g.user["id"], [p for p in PERMISSIONS if can(p)]]

@bp.get("/notifications")
def notifications():
    if not g.user:
        raise ApiError("Please sign in.", 401)
    if g.user["role"] != "client":
        daily_checks()
    w, p = mine()
    base = f"from notifications n left join notification_reads x on x.notification_id = n.id and x.user_id = %s where {w} and n.created_at > now() - interval '60 days'"
    size = min(100, request.args.get("size", 30, int))
    return jsonify(unread=db.val(f"select count(*) {base} and x.user_id is null", [g.user["id"], *p]),
                   rows=db.q(f"select n.id, n.type, n.title, n.body, n.link, n.created_at, x.user_id is not null as read {base} order by n.created_at desc limit %s", [g.user["id"], *p, size]))

@bp.post("/notifications/read")
def read():
    if not g.user:
        raise ApiError("Please sign in.", 401)
    w, p = mine()
    nid = (request.get_json(silent=True) or {}).get("id")
    if nid and not is_uuid(nid):
        raise ApiError("Invalid notification.")
    db.run(f"insert into notification_reads select n.id, %s from notifications n where {w}" + (" and n.id = %s" if nid else "") + " on conflict do nothing", [g.user["id"], *p, *([nid] if nid else [])])
    return jsonify(ok=True)
