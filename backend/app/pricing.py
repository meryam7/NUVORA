"""The single source of truth for prices and availability. The website never computes a price itself."""
from datetime import date, timedelta
from decimal import Decimal
from . import db
from .util import ApiError, clean, money

BLOCKING = ("confirmed", "completed")   # statuses that occupy rooms
ZERO = Decimal("0.00")
ITEM = {
    "category_id": {"type": "uuid", "required": True},
    "check_in": {"type": "date", "required": True}, "check_out": {"type": "date", "required": True},
    "adults": {"type": "int", "required": True, "min": 1, "max": 60},
    "children": {"type": "int", "default": 0, "min": 0, "max": 60},
    "quantity": {"type": "int", "default": 1, "min": 1, "max": 20},
    "meal_plan_id": {"type": "uuid", "required": True},
}

def nights(ci, co):
    return [ci + timedelta(days=i) for i in range((co - ci).days)]

def nightly_price(base, category_id, day, rates):
    """Highest-priority matching rule wins; rules never stack. `rates` is sorted by priority."""
    for r in rates:
        if r["category_id"] and str(r["category_id"]) != str(category_id):
            continue
        if (r["start_date"] and day < r["start_date"]) or (r["end_date"] and day > r["end_date"]):
            continue
        if r["weekdays"] and day.isoweekday() not in r["weekdays"]:
            continue
        v = r["value"]
        p = v if r["adjust_type"] == "override" else base + v if r["adjust_type"] == "fixed" else base * (1 + v / 100)
        return max(ZERO, money(p)), r["name"]
    return money(base), None

def load_rates():
    return db.q("select * from seasonal_rates where active order by priority desc, created_at desc")

def find_promo(code, *, today, client_email=None, total=None, max_nights=0):
    p = db.one("select * from promo_codes where upper(code) = upper(%s) and active", [code.strip()])
    if not p or (p["starts_on"] and today < p["starts_on"]) or (p["ends_on"] and today > p["ends_on"]):
        raise ApiError("This promo code is not valid.", 422, {"promo_code": "Not valid."})
    used = "from reservations where promo_code_id = %s and status not in ('cancelled','rejected')"
    if p["max_uses"] and db.val(f"select count(*) {used}", [p["id"]]) >= p["max_uses"]:
        raise ApiError("This promo code has reached its usage limit.", 422, {"promo_code": "Usage limit reached."})
    if p["per_client_limit"] and client_email and \
       db.val(f"select count(*) {used} and lower(contact_email) = lower(%s)", [p["id"], client_email]) >= p["per_client_limit"]:
        raise ApiError("You have already used this promo code.", 422, {"promo_code": "Already used."})
    if max_nights < p["min_nights"]:
        raise ApiError(f"This promo code requires a stay of at least {p['min_nights']} nights.", 422, {"promo_code": "Stay too short."})
    if total is not None and total < p["min_total"]:
        raise ApiError(f"This promo code requires a minimum amount of {p['min_total']:g}.", 422, {"promo_code": "Amount too low."})
    return p

def quote(raw_items, promo_code=None, promo_id=None, adjustment=ZERO, client_email=None, strict=True):
    """Price a list of stays. strict=False is for staff: booking-window rules are skipped, capacity rules are not.
    promo_id keeps a promotion that was already granted, without re-checking its dates."""
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError("Add at least one room to continue.", 422)
    if len(raw_items) > 10:
        raise ApiError("A booking can contain at most 10 selections.", 422)
    today, rules = db.today(), db.setting("booking_rules", {})
    rates = load_rates()
    cats = {str(c["id"]): c for c in db.q("select * from room_categories")}
    plans = {str(m["id"]): m for m in db.q("select * from meal_plans")}
    svcs = {str(s["id"]): s for s in db.q("select * from services")}
    items, room_sum, meal_sum, svc_sum = [], ZERO, ZERO, ZERO
    for raw in raw_items:
        if not isinstance(raw, dict):
            raise ApiError("Invalid selection.", 422)
        it = clean(raw, ITEM)
        cat, plan = cats.get(it["category_id"]), plans.get(it["meal_plan_id"])
        if not cat or (strict and not cat["active"]):
            raise ApiError("This room category is no longer available.", 422)
        if not plan or (strict and not plan["active"]):
            raise ApiError("This meal plan is no longer available.", 422)
        ci, co, qty = it["check_in"], it["check_out"], it["quantity"]
        n = (co - ci).days
        if n < 1:
            raise ApiError("Check-out must be after check-in.", 422, {"check_out": "Must be after check-in."})
        if n > 365:
            raise ApiError("The stay is too long.", 422)
        if strict:
            if ci < today:
                raise ApiError("Check-in cannot be in the past.", 422, {"check_in": "Cannot be in the past."})
            if n < rules.get("min_nights", 1):
                raise ApiError(f"The minimum stay is {rules['min_nights']} nights.", 422)
            if n > rules.get("max_nights", 30):
                raise ApiError(f"The maximum stay is {rules['max_nights']} nights.", 422)
            if (ci - today).days > rules.get("max_advance_days", 365):
                raise ApiError(f"Bookings open {rules['max_advance_days']} days in advance.", 422)
        guests = it["adults"] + it["children"]
        if it["adults"] < qty:
            raise ApiError("Each room needs at least one adult.", 422, {"adults": "One adult per room."})
        if guests > cat["max_occupancy"] * qty:
            raise ApiError(f"{cat['name']} hosts up to {cat['max_occupancy']} guests per room. Add a room or choose a larger category.",
                           422, {"adults": "Too many guests."})
        # Rooms: group consecutive identical nightly prices into one line
        lines, room = [], ZERO
        for d in nights(ci, co):
            p, rule = nightly_price(cat["base_price"], cat["id"], d, rates)
            room += p * qty
            if lines and lines[-1]["unit_price"] == p and lines[-1]["note"] == rule:
                lines[-1]["nights"] += 1
            else:
                lines.append({"kind": "room", "label": cat["name"], "unit_price": p, "nights": 1, "quantity": qty, "note": rule})
        for l in lines:
            l["amount"] = l["unit_price"] * l["nights"] * qty
        meal = ZERO
        for count, price, who in ((it["adults"], plan["price_adult"], "adults"), (it["children"], plan["price_child"], "children")):
            if count and price:
                amt = price * count * n
                meal += amt
                lines.append({"kind": "meal", "label": plan["name"], "unit_price": price, "nights": n, "quantity": count, "who": who, "amount": amt})
        svc_total, chosen, seen = ZERO, [], set()
        for s_raw in raw.get("services") or []:
            s_in = clean(s_raw if isinstance(s_raw, dict) else {}, {"service_id": {"type": "uuid", "required": True},
                                                                   "quantity": {"type": "int", "default": 1, "min": 1, "max": 99}})
            s = svcs.get(s_in["service_id"])
            if not s or (strict and not s["active"]):
                raise ApiError("One of the selected services is no longer available.", 422)
            if s_in["service_id"] in seen:
                raise ApiError(f"{s['name']} is selected twice.", 422)
            seen.add(s_in["service_id"])
            k = s_in["quantity"]
            if k > s["max_quantity"]:
                raise ApiError(f"{s['name']}: the maximum quantity is {s['max_quantity']}.", 422)
            if strict and (ci - today).days < s["min_notice_days"]:
                raise ApiError(f"{s['name']} must be booked at least {s['min_notice_days']} days before arrival.", 422)
            if (s["available_from"] and co <= s["available_from"]) or (s["available_to"] and ci > s["available_to"]):
                raise ApiError(f"{s['name']} is not available on these dates.", 422)
            factor = {"stay": 1, "night": n, "person": guests, "person_night": guests * n, "unit": 1}[s["unit"]]
            amt = s["price"] * factor * k
            svc_total += amt
            chosen.append({"service_id": s["id"], "name": s["name"], "quantity": k, "unit_price": s["price"], "unit": s["unit"], "total": amt})
            lines.append({"kind": "service", "label": s["name"], "unit_price": s["price"], "quantity": k, "unit": s["unit"],
                          "nights": n, "guests": guests, "amount": amt})
        items.append(it | {"nights": n, "category_name": cat["name"], "category_slug": cat["slug"], "image": (cat["images"] or [None])[0],
                           "meal_plan_name": plan["name"], "services": chosen, "lines": lines, "room_total": room,
                           "meal_total": meal, "service_total": svc_total, "total": room + meal + svc_total})
        room_sum, meal_sum, svc_sum = room_sum + room, meal_sum + meal, svc_sum + svc_total
    subtotal = room_sum + meal_sum + svc_sum
    promo = None
    if promo_id:
        promo = db.one("select * from promo_codes where id = %s", [promo_id])
    elif promo_code:
        promo = find_promo(promo_code, today=today, client_email=client_email, total=subtotal, max_nights=max(i["nights"] for i in items))
    discount = ZERO
    if promo:
        discount = min(subtotal, money(subtotal * promo["value"] / 100) if promo["type"] == "percent" else promo["value"])
    net = subtotal - discount + money(adjustment)
    if net < 0:
        raise ApiError("The price adjustment is larger than the amount due.", 422)
    tax_lines, tax_total = [], ZERO
    for t in db.q("select * from taxes where active order by created_at, name"):
        base = {"percent": lambda: net * t["value"] / 100,
                "person_night": lambda: t["value"] * sum(i["adults"] * i["nights"] for i in items),
                "stay": lambda: t["value"]}[t["type"]]()
        tax_lines.append({"name": t["name"], "type": t["type"], "value": t["value"], "amount": money(base)})
        tax_total += money(base)
    return {"items": items, "room_total": room_sum, "meal_total": meal_sum, "service_total": svc_sum, "subtotal": subtotal,
            "discount": discount, "promo_code": promo["code"] if promo else None, "promo_code_id": promo["id"] if promo else None,
            "adjustment": money(adjustment), "tax_lines": tax_lines, "tax_total": tax_total, "total": net + tax_total,
            "arrival": min(i["check_in"] for i in items), "departure": max(i["check_out"] for i in items)}

def occupancy(first, last, exclude=None):
    """{category_id: {day: rooms taken}} for first <= day < last."""
    rows = db.q("""select i.category_id, d::date as day, sum(i.quantity)::int as taken
                   from generate_series(%s::date, %s::date - 1, interval '1 day') d
                   join reservation_items i on i.check_in <= d and i.check_out > d
                   join reservations r on r.id = i.reservation_id
                   where (r.status = any(%s) or r.holds_rooms) and (%s::uuid is null or r.id <> %s::uuid)
                   group by 1, 2""", [first, last, list(BLOCKING), exclude, exclude])
    out = {}
    for r in rows:
        out.setdefault(str(r["category_id"]), {})[r["day"]] = r["taken"]
    return out

def inventory():
    return {str(r["category_id"]): r["n"] for r in
            db.q("select category_id, count(*)::int as n from rooms where status = 'active' group by 1")}

def conflicts(items, exclude=None, lock=False):
    """Nights where these stays, taken together, exceed the rooms the hotel has. Empty list = all clear."""
    if lock:   # serialises confirmations that touch the same categories
        db.q("select id from room_categories where id = any(%s::uuid[]) order by id for update",
             [sorted({str(i["category_id"]) for i in items})])
    as_date = lambda v: v if isinstance(v, date) else date.fromisoformat(v)
    stays = [(str(i["category_id"]), as_date(i["check_in"]), as_date(i["check_out"]), i["quantity"], i.get("category_name")) for i in items]
    taken, inv = occupancy(min(s[1] for s in stays), max(s[2] for s in stays), exclude), inventory()
    want, names = {}, {}
    for cid, ci, co, qty, name in stays:
        names[cid] = name
        for d in nights(ci, co):
            want[cid, d] = want.get((cid, d), 0) + qty
    return [{"category_id": cid, "category": names[cid], "day": d, "requested": n,
             "free": max(0, inv.get(cid, 0) - taken.get(cid, {}).get(d, 0))}
            for (cid, d), n in sorted(want.items()) if n + taken.get(cid, {}).get(d, 0) > inv.get(cid, 0)]

def free_rooms(ci, co):
    taken, inv = occupancy(ci, co), inventory()
    return {c: max(0, n - max([taken.get(c, {}).get(d, 0) for d in nights(ci, co)], default=0)) for c, n in inv.items()}
