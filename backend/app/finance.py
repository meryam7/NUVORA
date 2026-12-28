from datetime import date, timedelta
from flask import Blueprint, g, jsonify, request
from . import db, pricing
from .auth import admin_only, require
from .util import ApiError, arg_date, audit, body, clean, money, paged

bp = Blueprint("finance", __name__, url_prefix="/api/staff/finance")
SIGNED = "case when p.kind = 'refund' then -p.amount else p.amount end"

def period():
    t, name = db.today(), request.args.get("period", "month")
    if name == "custom":
        a, b = arg_date("from"), arg_date("to")
        if not a or not b or b < a:
            raise ApiError("Choose a valid date range.", 422)
        if (b - a).days > 3700:
            raise ApiError("The date range is too long.", 422)
        return a, b
    start = {"today": t, "week": t - timedelta(days=t.weekday()), "month": t.replace(day=1), "year": t.replace(month=1, day=1)}.get(name)
    if not start:
        raise ApiError("Unknown period.")
    return start, t

def demo():
    """Whether demo records are included. Defaults to the demo_mode setting; always reported back to the screen."""
    v = request.args.get("demo")
    return bool(db.setting("demo_mode", False)) if v is None else v == "1"

def totals(a, b, with_demo):
    p = db.one(f"""select coalesce(sum(p.amount) filter (where p.kind <> 'refund'), 0) received, coalesce(sum(p.amount) filter (where p.kind = 'refund'), 0) refunded,
                   coalesce(sum({SIGNED}), 0) revenue from payments p where p.paid_on between %s and %s and (%s or not p.is_demo)""", [a, b, with_demo])
    e = db.val("select coalesce(sum(amount), 0) from expenses where spent_on between %s and %s and (%s or not is_demo)", [a, b, with_demo])
    return p | {"expenses": e, "profit": p["revenue"] - e}

def by_source(a, b, with_demo):
    """Split each payment across rooms, meals and services in proportion to what was booked."""
    r = db.one(f"""select coalesce(sum({SIGNED} * coalesce(r.room_total / nullif(r.subtotal, 0), 1)) filter (where r.id is not null), 0) rooms,
        coalesce(sum({SIGNED} * r.meal_total / nullif(r.subtotal, 0)), 0) meals, coalesce(sum({SIGNED} * r.service_total / nullif(r.subtotal, 0)), 0) services,
        coalesce(sum({SIGNED}) filter (where r.id is null), 0) other
        from payments p left join reservations r on r.id = p.reservation_id where p.paid_on between %s and %s and (%s or not p.is_demo)""", [a, b, with_demo])
    out = {k: money(v) for k, v in r.items()}
    total = totals(a, b, with_demo)["revenue"]
    out["rooms"] += total - sum(out.values())   # rounding remainder, so the parts always add up
    return [{"source": k, "amount": v} for k, v in out.items()]

def series(a, b, with_demo, unit=None):
    days = (b - a).days + 1
    unit = unit if unit in ("day", "week", "month", "year") else "day" if days <= 31 else "week" if days <= 120 else "month" if days <= 1100 else "year"
    if unit == "day" and days > 400:
        unit = "month"
    rows = db.q(f"""select d::date bucket, coalesce(p.v, 0) revenue, coalesce(e.v, 0) expenses, coalesce(p.v, 0) - coalesce(e.v, 0) profit
        from generate_series(date_trunc(%s, %s::date::timestamp), %s::date::timestamp, ('1 ' || %s)::interval) d
        left join (select date_trunc(%s, paid_on::timestamp) k, sum({SIGNED}) v from payments p where paid_on between %s and %s and (%s or not is_demo) group by 1) p on p.k = d
        left join (select date_trunc(%s, spent_on::timestamp) k, sum(amount) v from expenses where spent_on between %s and %s and (%s or not is_demo) group by 1) e on e.k = d order by 1""",
        [unit, a, b, unit, unit, a, b, with_demo, unit, a, b, with_demo])
    return unit, rows

@bp.get("/summary")
@require("finance.view")
def summary():
    a, b = period()
    w = demo()
    unit, s = series(a, b, w, request.args.get("unit"))
    length = (b - a).days + 1
    est = db.one("""select coalesce(sum(total) filter (where status in ('confirmed','completed')), 0) confirmed, coalesce(sum(total) filter (where status in ('pending','under_review','awaiting_customer')), 0) pipeline
                    from reservations where arrival between %s and %s and (%s or not is_demo)""", [a, b if request.args.get("period") == "custom" else end_of(a, request.args.get("period", "month")), w])
    due = db.q(f"""select r.payment_status status, count(*)::int n, sum(r.total) total, sum(greatest(r.total - coalesce(x.net, 0), 0)) balance from reservations r
        left join (select reservation_id, sum({SIGNED}) net from payments p group by 1) x on x.reservation_id = r.id
        where (r.status in ('confirmed','completed') or r.payment_status = 'refunded') and (%s or not r.is_demo) group by 1""", [w])
    return jsonify(start=a, end=b, unit=unit, series=s, includes_demo=w, totals=totals(a, b, w), previous=totals(a - timedelta(days=length), a - timedelta(days=1), w),
        by_source=by_source(a, b, w), estimated=est, payment_status=due,
        by_method=db.q(f"select method, sum({SIGNED}) amount from payments p where paid_on between %s and %s and (%s or not is_demo) group by 1 order by 2 desc", [a, b, w]),
        by_category=db.q("select category, sum(amount) amount, count(*)::int n from expenses where spent_on between %s and %s and (%s or not is_demo) group by 1 order by 2 desc", [a, b, w]))

def end_of(a, name):
    return {"today": a, "week": a + timedelta(days=6), "month": (a + timedelta(days=32)).replace(day=1) - timedelta(days=1), "year": date(a.year, 12, 31)}[name]

@bp.get("/payments")
@require("finance.view")
def payments():
    where, params, a = [], [], request.args
    for k, op in (("from", ">="), ("to", "<=")):
        if arg_date(k):
            where.append(f"p.paid_on {op} %s"); params.append(arg_date(k))
    for k in ("kind", "method"):
        if a.get(k):
            where.append(f"p.{k} = %s"); params.append(a[k])
    if a.get("q"):
        where.append("(r.reference ilike %s or r.contact_name ilike %s or p.external_ref ilike %s)"); params += [f"%{a['q']}%"] * 3
    return jsonify(paged("p.*, r.reference, r.contact_name, u.full_name recorded_by_name", "payments p left join reservations r on r.id = p.reservation_id left join users u on u.id = p.recorded_by",
                         where, params, "p.paid_on desc, p.created_at desc"))

@bp.post("/other-revenue")
@require("finance.view")
def other_revenue():
    d = clean(body(), {"amount": {"type": "num", "required": True, "min": money("0.01")}, "method": {"type": "enum", "options": ["cash", "bank_transfer", "card"], "required": True},
                       "paid_on": {"type": "date", "required": True}, "note": {"type": "str", "max": 300, "required": True}, "is_demo": {"type": "bool", "default": False}})
    if d["paid_on"] > db.today():
        raise ApiError("The date cannot be in the future.", 422, {"paid_on": "Cannot be in the future."})
    r = db.insert("payments", d | {"kind": "payment", "source": "other", "recorded_by": g.user["id"]})
    audit("record_payment", "payment", r["id"], d["note"], after=d)
    return jsonify(r), 201

@bp.get("/dashboard")
@admin_only
def dashboard():
    t, w = db.today(), demo()
    status = {r["status"]: r["n"] for r in db.q("select status, count(*)::int n from reservations where (%s or not is_demo) group by 1", [w])}
    inv = sum(pricing.inventory().values())
    occ = pricing.occupancy(t - timedelta(days=29), t + timedelta(days=1))
    rate = lambda d: round(100 * sum(m.get(d, 0) for m in occ.values()) / inv) if inv else 0
    first = (t.replace(day=1) - timedelta(days=335)).replace(day=1)
    _, s = series(first, t, w, "month")
    starts = {"today": t, "week": t - timedelta(days=t.weekday()), "month": t.replace(day=1), "year": t.replace(month=1, day=1)}
    return jsonify(includes_demo=w, reservations=status, total_reservations=sum(status.values()),
        clients=db.val("select count(*) from clients"), managers=db.val("select count(*) from users where role = 'manager'"),
        employees=db.val("select count(*) from employees where status <> 'inactive'"),
        money={k: totals(a, t, w) for k, a in starts.items()}, series=s, occupancy=rate(t),
        occupancy_days=[{"day": t - timedelta(days=29 - i), "rate": rate(t - timedelta(days=29 - i))} for i in range(30)],
        top_categories=db.q("""select c.name, sum(i.total) amount, count(*)::int n from reservation_items i join reservations r on r.id = i.reservation_id join room_categories c on c.id = i.category_id
            where r.status in ('confirmed','completed') and r.arrival >= %s and (%s or not r.is_demo) group by 1 order by 2 desc""", [t.replace(month=1, day=1), w]),
        activity=db.q("select id, user_label, role, action, entity, entity_label, created_at from audit_logs order by id desc limit 8"))
