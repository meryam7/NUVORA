import secrets
from datetime import timedelta
from flask import Blueprint, g, jsonify, request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from . import config, db, mailer, pdfs, pricing
from .auth import can, client_only, rate_limit, require
from .util import ApiError, arg_date, audit, body, clean, is_uuid, like, money, notify, paged, to_plain

bp = Blueprint("reservations", __name__, url_prefix="/api")
OPEN = ("pending", "under_review")
STATUS_LABEL = {"pending": "Pending", "under_review": "Under review", "awaiting_customer": "Awaiting your approval",
                "confirmed": "Confirmed", "rejected": "Rejected", "cancelled": "Cancelled", "completed": "Completed"}
signer = URLSafeTimedSerializer(config.SECRET_KEY or secrets.token_hex(32), salt="booking")

# ---------- shared logic ----------

def new_reference():
    while True:
        ref = "NUV-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(7))
        if not db.one("select 1 from reservations where reference = %s", [ref]):
            return ref

def store_items(rid, items):
    db.run("delete from reservation_items where reservation_id = %s", [rid])   # cascades to services and room assignments
    for n, it in enumerate(items):
        row = db.insert("reservation_items", {k: it[k] for k in ("category_id", "check_in", "check_out", "adults", "children", "quantity",
                        "meal_plan_id", "room_total", "meal_total", "service_total", "total")} |
                        {"reservation_id": rid, "lines": to_plain(it["lines"]), "sort": n})
        for s in it["services"]:
            db.insert("reservation_item_services", {"item_id": row["id"]} | {k: s[k] for k in ("service_id", "quantity", "unit_price", "total")})

TOTALS = ("room_total", "meal_total", "service_total", "subtotal", "discount", "adjustment", "tax_total", "total",
          "tax_lines", "promo_code", "promo_code_id", "arrival", "departure")

def totals(quote):
    return {k: to_plain(quote[k]) if k == "tax_lines" else quote[k] for k in TOTALS}

def apply_quote(res, quote, reason=None):
    store_items(res["id"], quote["items"])
    row = db.update("reservations", res["id"], totals(quote) | {"adjustment_reason": reason})
    db.run("update reservations set updated_at = now() where id = %s", [res["id"]])
    refresh_payment_status(res["id"])
    return row

def paid_net(rid):
    return db.val("select coalesce(sum(case when kind = 'refund' then -amount else amount end), 0) from payments where reservation_id = %s", [rid])

def refresh_payment_status(rid):
    db.run("""update reservations r set payment_status = case
                when p.refunded > 0 and p.net <= 0 then 'refunded'
                when p.net <= 0 then 'unpaid'
                when p.net >= r.total then 'paid' else 'partial' end
              from (select coalesce(sum(case when kind='refund' then -amount else amount end),0) net,
                           coalesce(sum(amount) filter (where kind='refund'),0) refunded
                    from payments where reservation_id = %s) p where r.id = %s""", [rid, rid])

def detail(rid, staff=False):
    r = db.one("select r.*, c.created_at as client_since from reservations r join clients c on c.id = r.client_id where r.id = %s", [rid])
    if not r:
        raise ApiError("Reservation not found.", 404)
    items = db.q("""select i.*, c.name category_name, c.slug category_slug, c.images->>0 image, m.name meal_plan_name, (i.check_out - i.check_in) nights
                    from reservation_items i join room_categories c on c.id = i.category_id join meal_plans m on m.id = i.meal_plan_id
                    where i.reservation_id = %s order by i.sort""", [rid])
    svc = db.q("""select x.*, s.name, s.unit from reservation_item_services x join services s on s.id = x.service_id
                  join reservation_items i on i.id = x.item_id where i.reservation_id = %s""", [rid])
    rooms = db.q("""select a.item_id, a.room_id, m.number from room_assignments a join rooms m on m.id = a.room_id
                    join reservation_items i on i.id = a.item_id where i.reservation_id = %s order by m.number""", [rid])
    for i in items:
        i["services"] = [s for s in svc if s["item_id"] == i["id"]]
        i["rooms"] = [x for x in rooms if x["item_id"] == i["id"]]
    net = paid_net(rid)
    r |= {"items": items, "paid": net, "balance": max(money(0), r["total"] - net) if r["status"] not in ("cancelled", "rejected") else money(0),
          "changes": db.q("select * from reservation_changes where reservation_id = %s order by created_at desc", [rid]),
          "messages": db.q("select id, author, author_label, body, created_at from reservation_messages where reservation_id = %s order by created_at", [rid]),
          "payments": db.q("""select p.id, p.kind, p.method, p.amount, p.paid_on, p.is_demo, p.external_ref, p.note, u.full_name recorded_by
                              from payments p left join users u on u.id = p.recorded_by where p.reservation_id = %s order by p.paid_on, p.created_at""", [rid]),
          "review": db.one("select rating, title, body, status from reviews where reservation_id = %s", [rid]),
          "cancellation": cancellation_terms(r)}
    if staff:
        r["conflicts"] = pricing.conflicts(items, rid) if r["status"] in ("pending", "under_review", "awaiting_customer") and items else []
        r["history"] = db.q("""select id, user_label, role, action, before, after, created_at from audit_logs
                               where entity = 'reservation' and entity_id = %s order by id desc limit 100""", [str(rid)])
    else:
        for k in ("client_id", "user_id", "promo_code_id"):
            r.pop(k)
        for c in r["changes"]:
            c.pop("created_by")
            c["created_by_label"] = "You" if c["kind"] == "client_request" else "NUVORA"
        for p in r["payments"]:
            p.pop("recorded_by"), p.pop("note")
    return r

def cancellation_terms(r):
    p = db.setting("cancellation_policy", {})
    days = (r["arrival"] - db.today()).days
    free = r["status"] != "confirmed" or days >= p.get("free_days", 3)
    fee = money(0) if free else money(r["total"] * int(p.get("late_fee_percent", 50)) / 100)
    allowed = r["status"] in ("pending", "under_review", "awaiting_customer", "confirmed") and not r["checked_in_at"] and days >= 0
    return {"allowed": allowed, "fee": fee, "free_days": p.get("free_days", 3), "late_fee_percent": p.get("late_fee_percent", 50)}

def ensure_free(items, exclude=None, lock=True):
    c = pricing.conflicts(items, exclude, lock)
    if c:
        x = c[0]
        raise ApiError(f"Not enough rooms: {x['category']} has {x['free']} free on {x['day'].strftime('%d %b %Y')} and {x['requested']} requested.",
                       409, conflicts=to_plain(c))

def locked(rid):
    r = db.one("select * from reservations where id = %s for update", [rid]) if is_uuid(rid) else None
    if not r:
        raise ApiError("Reservation not found.", 404)
    return r

def tell_client(r, title, text, email_paragraphs=None):
    if r["user_id"]:
        notify("reservation", title, text, f"/account/bookings/{r['reference']}", user_id=r["user_id"])
    link = f"{config.APP_URL}/track?ref={r['reference']}"
    mailer.send(r["contact_email"], f"{title} · {r['reference']}", f"Dear {r['contact_name']},",
                email_paragraphs or [text], ("View your booking", link))

def tell_staff(type_, title, text, r):
    notify(type_, title, text, f"/staff/reservations/{r['id']}", permission="reservations.manage")

def pending_change(rid, kind=None):
    return db.one("select * from reservation_changes where reservation_id = %s and status = 'pending' and (%s::text is null or kind = %s)", [rid, kind, kind])

def close_change(cid, status, response=None):
    db.run("update reservation_changes set status = %s, response = %s, decided_at = now() where id = %s", [status, response, cid])

def snapshot(rid):
    d = detail(rid)
    return to_plain({k: d[k] for k in ("items", *TOTALS, "special_requests", "arrival_time") if k in d})

def selection(items):
    return [[str(i[k]) for k in ("category_id", "check_in", "check_out", "adults", "children", "quantity", "meal_plan_id")] +
            [sorted((str(s["service_id"]), s["quantity"]) for s in i["services"])] for i in items]

def requote(r, raw_items, adjustment, strict=False):
    """(quote, selection_changed). An unchanged selection keeps the prices already agreed, even if the catalogue moved."""
    quote = pricing.quote(raw_items, promo_id=r["promo_code_id"], adjustment=adjustment, strict=strict)
    before = snapshot(r["id"])
    if selection(before["items"]) != selection(to_plain(quote["items"])):
        return quote, True
    net = r["subtotal"] - r["discount"] + adjustment
    lines = [t | {"amount": money(net * money(t["value"]) / 100) if t["type"] == "percent" else money(t["amount"])} for t in r["tax_lines"]]
    tax = sum((t["amount"] for t in lines), money(0))
    return {k: r[k] for k in TOTALS} | {"items": before["items"], "adjustment": adjustment, "tax_lines": lines, "tax_total": tax, "total": net + tax}, False

def set_status(r, status, action, **extra):
    if status != "awaiting_customer":
        extra["holds_rooms"] = False
    row = db.update("reservations", r["id"], {"status": status, **extra})
    db.run("update reservations set updated_at = now() where id = %s", [r["id"]])
    if status in ("cancelled", "rejected"):
        db.run("delete from room_assignments where item_id in (select id from reservation_items where reservation_id = %s)", [r["id"]])
        db.run("update reservation_changes set status = 'superseded', decided_at = now() where reservation_id = %s and status = 'pending'", [r["id"]])
    audit(action, "reservation", r["id"], r["reference"], {"status": r["status"]}, {"status": status} | {k: v for k, v in extra.items() if v is not None and k != "holds_rooms"},
          actor=None if g.user else f"{r['contact_name']} (guest)")
    return row

# ---------- public ----------

@bp.post("/public/quote")
def public_quote():
    rate_limit("quote", 240, 60)
    d = body()
    try:
        quote = pricing.quote(d.get("items"), d.get("promo_code") or None)
        promo_error = None
    except ApiError as e:
        if not (e.fields and "promo_code" in e.fields):
            raise
        quote, promo_error = pricing.quote(d.get("items")), e.message
    return jsonify(quote | {"promo_error": promo_error, "conflicts": pricing.conflicts(quote["items"])})

CONTACT = {"full_name": {"type": "str", "required": True, "min": 2, "max": 120}, "email": {"type": "email", "required": True},
           "phone": {"type": "str", "required": True, "max": 40, "pattern": r"[+()\d][\d\s().-]{5,}", "hint": "Enter a valid phone number."},
           "country": {"type": "str", "required": True, "max": 80}, "special_requests": {"type": "text", "max": 2000},
           "arrival_time": {"type": "time"}, "locale": {"type": "enum", "options": ["en", "fr", "ar"], "default": "en"}}

@bp.post("/public/reservations")
def submit():
    rate_limit("submit", 12, 3600)
    d = body()
    c = clean(d, CONTACT)
    quote = pricing.quote(d.get("items"), d.get("promo_code") or None, client_email=c["email"])
    ensure_free(quote["items"], lock=False)
    if d.get("expected_total") is not None and money(d["expected_total"]) != quote["total"]:
        raise ApiError("Prices changed while you were booking. Please review the updated total.", 409, price_changed=True)
    if quote["promo_code_id"]:   # serialise use of limited codes, then re-check
        db.q("select id from promo_codes where id = %s for update", [quote["promo_code_id"]])
        pricing.find_promo(quote["promo_code"], today=db.today(), client_email=c["email"], total=quote["subtotal"],
                           max_nights=max(i["nights"] for i in quote["items"]))
    client = db.one("select * from clients where lower(email) = %s", [c["email"]]) or \
        db.insert("clients", {k: c[k] for k in ("full_name", "email", "phone", "country")})
    is_client = g.user and g.user["role"] == "client"
    r = db.insert("reservations", totals(quote) | {
        "reference": new_reference(), "client_id": client["id"], "user_id": g.user["id"] if is_client else None,
        "contact_name": c["full_name"], "contact_email": c["email"], "contact_phone": c["phone"], "contact_country": c["country"],
        "special_requests": c["special_requests"], "arrival_time": c["arrival_time"], "locale": c["locale"],
        "original_request": to_plain(quote | {"contact": c})})
    store_items(r["id"], quote["items"])
    audit("create", "reservation", r["id"], r["reference"], after={"total": r["total"], "arrival": r["arrival"], "departure": r["departure"]},
          actor=None if g.user else f"{c['full_name']} (guest)")
    tell_staff("new_reservation", f"New reservation {r['reference']}", f"{c['full_name']}, {r['arrival']:%d %b} to {r['departure']:%d %b}", r)
    tell_client(r, "We received your booking request", "Your request is with our reservations team.",
                [f"Thank you for choosing NUVORA. Your request {r['reference']} is with our reservations team, and we will confirm it shortly.",
                 f"Stay: {r['arrival']:%d %B %Y} to {r['departure']:%d %B %Y}. Total: {r['total']:,.2f} {db.setting('hotel', {}).get('currency', 'TND')}.",
                 "Keep your reference: with your email address, it lets you follow and change your booking."])
    return jsonify(reference=r["reference"], status=r["status"], total=r["total"], token=signer.dumps(str(r["id"])), email_live=mailer.live()), 201

@bp.post("/public/track")
def track():
    rate_limit("track", 15, 300)
    d = clean(body(), {"email": {"type": "email", "required": True}, "reference": {"type": "str", "required": True, "max": 20}})
    r = db.one("select id, reference from reservations where reference = upper(%s) and lower(contact_email) = %s", [d["reference"], d["email"]])
    if not r:
        raise ApiError("No booking matches this email and reference.", 404)
    return jsonify(reference=r["reference"], token=signer.dumps(str(r["id"])))

# ---------- client (account owner, or guest holding a booking token) ----------

def own(ref, lock=False):
    r = db.one("select * from reservations where reference = %s" + (" for update" if lock else ""), [ref])
    if r:
        if g.user and g.user["role"] == "client" and r["user_id"] == g.user["id"]:
            return r
        token = request.headers.get("X-Booking-Token")
        if token:
            try:
                if signer.loads(token, max_age=6 * 3600) == str(r["id"]):
                    return r
            except BadSignature:
                pass
    raise ApiError("Booking not found. Please enter your email and reference again.", 404)

@bp.get("/client/reservations")
@client_only
def my_reservations():
    return jsonify(rows=db.q("""select r.reference, r.status, r.payment_status, r.arrival, r.departure, r.total, r.created_at,
        (select string_agg(distinct c.name, ', ') from reservation_items i join room_categories c on c.id=i.category_id where i.reservation_id=r.id) rooms,
        (select c.images->>0 from reservation_items i join room_categories c on c.id=i.category_id where i.reservation_id=r.id order by i.sort limit 1) image,
        exists(select 1 from reservation_changes x where x.reservation_id=r.id and x.status='pending') has_pending_change
        from reservations r where r.user_id = %s order by r.arrival desc""", [g.user["id"]]))

@bp.post("/client/claim")
@client_only
def claim():
    rate_limit("track", 15, 300)
    d = clean(body(), {"email": {"type": "email", "required": True}, "reference": {"type": "str", "required": True, "max": 20}})
    r = db.one("""update reservations set user_id = %s where reference = upper(%s) and lower(contact_email) = %s and user_id is null
                  returning id, reference""", [g.user["id"], d["reference"], d["email"]])
    if not r:
        raise ApiError("No unclaimed booking matches this email and reference.", 404)
    audit("claim", "reservation", r["id"], r["reference"])
    return jsonify(reference=r["reference"])

@bp.get("/client/reservations/<ref>")
def client_detail(ref):
    return jsonify(detail(own(ref)["id"]))

@bp.post("/client/reservations/<ref>/cancel")
def client_cancel(ref):
    r = own(ref, True)
    t = cancellation_terms(r)
    if not t["allowed"]:
        raise ApiError("This booking can no longer be cancelled online. Please contact the hotel.", 409)
    reason = clean(body(), {"reason": {"type": "text", "max": 1000}})["reason"]
    row = set_status(r, "cancelled", "cancel", decision_reason=reason, cancellation_fee=t["fee"], cancelled_by="client")
    tell_staff("cancellation", f"{ref} cancelled by the guest", reason or "No reason given", r)
    tell_client(row, "Your booking is cancelled", "Your booking has been cancelled as you asked." +
                (f" A late cancellation fee of {t['fee']:,.2f} applies under our policy." if t["fee"] else ""))
    return jsonify(detail(r["id"]))

@bp.post("/client/reservations/<ref>/modify")
def client_modify(ref):
    r = own(ref, True)
    if r["status"] not in (*OPEN, "confirmed") or r["checked_in_at"] or r["arrival"] < db.today():
        raise ApiError("This booking can no longer be changed online. Please contact the hotel.", 409)
    if pending_change(r["id"]):
        raise ApiError("A change request is already waiting for an answer.", 409)
    d = body()
    message = clean(d, {"message": {"type": "text", "max": 2000}})["message"]
    # Staff price adjustments belong to the old selection, so a new selection is priced from the catalogue.
    quote, changed = requote(r, d.get("items"), money(0), strict=True)
    if not changed:
        raise ApiError("Your selection is the same as your current booking.", 422)
    ch = db.insert("reservation_changes", {"reservation_id": r["id"], "kind": "client_request", "before": snapshot(r["id"]),
                   "proposed": to_plain(quote), "message": message, "created_by": g.user["id"] if g.user else None, "created_by_label": r["contact_name"]})
    audit("request_change", "reservation", r["id"], ref, {"total": r["total"]}, {"total": quote["total"]}, actor=None if g.user else f"{r['contact_name']} (guest)")
    tell_staff("modification_request", f"Change requested on {ref}", message or f"{r['contact_name']} proposed new booking details", r)
    return jsonify(change_id=ch["id"], reservation=detail(r["id"])), 201

@bp.post("/client/reservations/<ref>/respond")
def client_respond(ref):
    r = own(ref, True)
    d = clean(body(), {"accept": {"type": "bool", "required": True}, "message": {"type": "text", "max": 1000}})
    ch = pending_change(r["id"], "manager_proposal")
    if not ch or r["status"] != "awaiting_customer":
        raise ApiError("There is no proposal waiting for your answer.", 409)
    if d["accept"]:
        proposed = ch["proposed"]
        ensure_free(proposed["items"], r["id"])
        apply_stored(r, proposed)
        close_change(ch["id"], "approved", d["message"])
        set_status(r, "confirmed", "accept_proposal")
        tell_staff("proposal_answer", f"{ref}: proposal accepted", f"{r['contact_name']} accepted. The booking is confirmed.", r)
        tell_client(r, "Your booking is confirmed", "Thank you. Your updated booking is confirmed and we look forward to welcoming you.")
    else:
        close_change(ch["id"], "declined", d["message"])
        set_status(r, "confirmed" if r["holds_rooms"] else "under_review", "decline_proposal")
        tell_staff("proposal_answer", f"{ref}: proposal declined", d["message"] or f"{r['contact_name']} declined the proposed changes.", r)
    return jsonify(detail(r["id"]))

def apply_stored(r, proposed):
    """Apply a stored quote exactly as it was shown, so the approved price is the price charged."""
    row = apply_quote(r, {**proposed, "tax_lines": proposed["tax_lines"]}, proposed.get("adjustment_reason"))
    for k in ("special_requests", "arrival_time"):
        if k in proposed:
            db.update("reservations", r["id"], {k: proposed[k]})
    return row

@bp.post("/client/reservations/<ref>/messages")
def client_message(ref):
    r = own(ref)
    rate_limit("message", 20, 600)
    text = clean(body(), {"body": {"type": "text", "required": True, "max": 2000}})["body"]
    db.insert("reservation_messages", {"reservation_id": r["id"], "author": "client", "author_label": r["contact_name"], "body": text})
    tell_staff("message", f"Message about {ref}", text[:160], r)
    return jsonify(detail(r["id"])), 201

@bp.post("/client/reservations/<ref>/review")
def client_review(ref):
    r = own(ref)
    if r["status"] != "completed":
        raise ApiError("You can leave a review after your stay.", 409)
    if db.one("select 1 from reviews where reservation_id = %s", [r["id"]]):
        raise ApiError("You have already reviewed this stay.", 409)
    d = clean(body(), {"rating": {"type": "int", "required": True, "min": 1, "max": 5}, "title": {"type": "str", "max": 120, "notnull": True},
                       "body": {"type": "text", "required": True, "min": 10, "max": 2000}})
    db.insert("reviews", d | {"reservation_id": r["id"], "author_name": r["contact_name"]})
    notify("review", "New review to moderate", f"{r['contact_name']}: {d['rating']}/5", "/staff/reviews", permission="reviews.moderate")
    return jsonify(detail(r["id"])), 201

def pdf_response(rid, kind):
    d = detail(rid)
    if kind == "invoice" and d["status"] not in ("confirmed", "completed"):
        raise ApiError("The invoice is available once the booking is confirmed.", 409)
    data = pdfs.reservation_pdf(d, kind, db.setting("hotel", {}))
    r = Response(data, mimetype="application/pdf")
    r.headers.set("Content-Disposition", "attachment", filename=f"{d['reference']}-{kind}.pdf")
    r.headers["Cache-Control"] = "private, no-store"
    return r

@bp.get("/client/reservations/<ref>/<any(invoice,confirmation):kind>.pdf")
def client_pdf(ref, kind):
    return pdf_response(own(ref)["id"], kind)

# ---------- staff ----------

@bp.get("/staff/reservations")
@require("reservations.manage")
def staff_list():
    a, where, params = request.args, [], []
    if a.get("status"):
        where.append("r.status = any(%s)"); params.append(a["status"].split(","))
    if a.get("payment_status"):
        where.append("r.payment_status = %s"); params.append(a["payment_status"])
    if a.get("q"):
        where.append("(r.reference ilike %s or r.contact_name ilike %s or r.contact_email ilike %s or r.contact_phone ilike %s)"); params += [like(a["q"])] * 4
    if arg_date("from"):
        where.append("r.departure >= %s"); params.append(arg_date("from"))
    if arg_date("to"):
        where.append("r.arrival <= %s"); params.append(arg_date("to"))
    if a.get("changes") == "1":
        where.append("exists(select 1 from reservation_changes x where x.reservation_id = r.id and x.status = 'pending' and x.kind = 'client_request')")
    order = {"arrival": "r.arrival, r.id", "total": "r.total desc, r.id", "newest": "r.created_at desc, r.id"}.get(a.get("sort"), "r.created_at desc, r.id")
    return jsonify(paged("""r.id, r.reference, r.contact_name, r.contact_email, r.status, r.payment_status, r.arrival, r.departure, r.total, r.created_at,
        r.special_requests is not null has_requests, r.is_demo,
        (select sum(adults + children)::int from reservation_items i where i.reservation_id = r.id) guests,
        (select string_agg(i.quantity || ' × ' || c.name, ', ' order by i.sort) from reservation_items i join room_categories c on c.id = i.category_id where i.reservation_id = r.id) rooms,
        (select string_agg(distinct m.name, ', ') from reservation_items i join meal_plans m on m.id = i.meal_plan_id where i.reservation_id = r.id) meal_plans,
        exists(select 1 from reservation_changes x where x.reservation_id = r.id and x.status = 'pending' and x.kind = 'client_request') change_requested""",
        "reservations r", where, params, order))

@bp.get("/staff/reservations/<rid>")
@require("reservations.manage")
def staff_detail(rid):
    if not is_uuid(rid):
        raise ApiError("Reservation not found.", 404)
    return jsonify(detail(rid, True))

@bp.get("/staff/reservations/<rid>/<any(invoice,confirmation):kind>.pdf")
@require("reservations.manage")
def staff_pdf(rid, kind):
    return pdf_response(locked(rid)["id"], kind)

@bp.post("/staff/quote")
@require("reservations.manage")
def staff_quote():
    d = body()
    r = locked(d.get("reservation_id"))
    adj = adjustment_from(d, r)[0]
    q, _ = requote(r, d.get("items"), adj)
    return jsonify(q | {"conflicts": pricing.conflicts(q["items"], r["id"])})

def adjustment_from(d, r):
    a = clean(d, {"adjustment": {"type": "num", "default": r["adjustment"]}, "adjustment_reason": {"type": "str", "max": 300, "default": r["adjustment_reason"]}})
    if a["adjustment"] != r["adjustment"]:
        if not can("reservations.price"):
            raise ApiError("You are not authorised to adjust prices.", 403)
        if a["adjustment"] and not d.get("adjustment_reason") and "message" in d:
            raise ApiError("Explain the price adjustment.", 422, {"adjustment_reason": "Required."})
    return a["adjustment"], a["adjustment_reason"]

@bp.post("/staff/reservations/<rid>/review")
@require("reservations.manage")
def start_review(rid):
    r = locked(rid)
    if r["status"] != "pending":
        raise ApiError("Only pending reservations can be moved to review.", 409)
    set_status(r, "under_review", "start_review")
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/confirm")
@require("reservations.manage")
def confirm(rid):
    r = locked(rid)
    if r["status"] not in OPEN:
        raise ApiError("Only pending or under-review reservations can be confirmed.", 409)
    if pending_change(rid):
        raise ApiError("Answer the guest's change request before confirming.", 409)
    items = db.q("select i.*, c.name category_name from reservation_items i join room_categories c on c.id = i.category_id where reservation_id = %s", [rid])
    ensure_free(items, rid)
    row = set_status(r, "confirmed", "confirm")
    tell_client(row, "Your booking is confirmed", f"Your stay from {r['arrival']:%d %B %Y} to {r['departure']:%d %B %Y} is confirmed. We look forward to welcoming you.")
    return jsonify(detail(rid, True))

REASON = {"reason": {"type": "text", "required": True, "min": 3, "max": 1000}}

@bp.post("/staff/reservations/<rid>/reject")
@require("reservations.manage")
def reject(rid):
    r, d = locked(rid), clean(body(), REASON)
    if r["status"] not in (*OPEN, "awaiting_customer"):
        raise ApiError("This reservation can no longer be rejected.", 409)
    row = set_status(r, "rejected", "reject", decision_reason=d["reason"])
    tell_client(row, "We could not accept your booking", f"We are sorry, we could not accept your request. {d['reason']}")
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/cancel")
@require("reservations.manage")
def staff_cancel(rid):
    r, d = locked(rid), clean(body(), REASON)
    if r["status"] not in (*OPEN, "awaiting_customer", "confirmed") or r["checked_in_at"]:
        raise ApiError("This reservation can no longer be cancelled.", 409)
    row = set_status(r, "cancelled", "cancel", decision_reason=d["reason"], cancelled_by="hotel", cancellation_fee=money(0))
    tell_client(row, "Your booking was cancelled by the hotel", f"We had to cancel your booking. {d['reason']}")
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/propose")
@require("reservations.manage")
def propose(rid):
    """Change a reservation. Anything that alters stay, guests or price goes to the guest for approval first."""
    r, d = locked(rid), body()
    if r["status"] not in (*OPEN, "awaiting_customer", "confirmed") or r["checked_in_at"]:
        raise ApiError("This reservation can no longer be changed.", 409)
    if pending_change(rid, "client_request"):
        raise ApiError("Answer the guest's change request first.", 409)
    extra = clean(d, {"message": {"type": "text", "max": 2000}, "special_requests": {"type": "text", "max": 2000, "default": r["special_requests"]},
                      "arrival_time": {"type": "time", "default": r["arrival_time"]}})
    adj, reason = adjustment_from(d | {"message": extra["message"]}, r)
    quote, selection_changed = requote(r, d.get("items"), adj)
    if quote["arrival"] < db.today():
        raise ApiError("The new arrival date is in the past.", 422)
    before = snapshot(rid)
    needs_approval = selection_changed or quote["total"] > r["total"]
    proposed = to_plain(quote) | {"adjustment_reason": reason, "special_requests": extra["special_requests"], "arrival_time": extra["arrival_time"]}
    if not needs_approval and quote["total"] == r["total"] and extra["special_requests"] == r["special_requests"] and extra["arrival_time"] == r["arrival_time"]:
        raise ApiError("Nothing was changed.", 422)
    if selection_changed:
        ensure_free(quote["items"], rid, lock=False)
    old = pending_change(rid)
    if old:
        close_change(old["id"], "superseded")
    base = {"reservation_id": rid, "before": before, "proposed": proposed, "message": extra["message"], "created_by": g.user["id"], "created_by_label": g.user["full_name"]}
    if needs_approval:
        db.insert("reservation_changes", base | {"kind": "manager_proposal"})
        set_status(r, "awaiting_customer", "propose_changes", holds_rooms=r["status"] == "confirmed" or r["holds_rooms"])
        tell_client(r, "Please review a change to your booking", extra["message"] or "Our team proposes a change to your booking and needs your approval.",
                    ["Our reservations team proposes a change to your booking. It is only confirmed once you approve it.",
                     *([extra["message"]] if extra["message"] else []), f"Previous total: {r['total']:,.2f}. New total: {quote['total']:,.2f}."])
    else:
        ch = db.insert("reservation_changes", base | {"kind": "manager_correction", "status": "applied"})
        db.run("update reservation_changes set decided_at = now() where id = %s", [ch["id"]])
        db.update("reservations", rid, {k: quote[k] for k in ("adjustment", "tax_total", "total")} |
                  {"tax_lines": to_plain(quote["tax_lines"]), "adjustment_reason": reason, "special_requests": extra["special_requests"], "arrival_time": extra["arrival_time"]})
        refresh_payment_status(rid)
        if old and r["status"] == "awaiting_customer":
            set_status(r, "confirmed" if r["holds_rooms"] else "under_review", "withdraw_proposal")
        audit("correct", "reservation", rid, r["reference"], {"total": r["total"], "special_requests": r["special_requests"], "arrival_time": r["arrival_time"]},
              {"total": quote["total"], "special_requests": extra["special_requests"], "arrival_time": extra["arrival_time"]})
        tell_client(r, "Your booking was updated", extra["message"] or f"We updated your booking details. Total: {quote['total']:,.2f}.")
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/change-request")
@require("reservations.manage")
def decide_change(rid):
    r = locked(rid)
    d = clean(body(), {"approve": {"type": "bool", "required": True}, "message": {"type": "text", "max": 1000}})
    ch = pending_change(rid, "client_request")
    if not ch:
        raise ApiError("There is no change request to answer.", 409)
    if d["approve"]:
        if r["status"] == "confirmed":
            ensure_free(ch["proposed"]["items"], rid)
        apply_stored(r, ch["proposed"])
        close_change(ch["id"], "approved", d["message"])
        audit("approve_change", "reservation", rid, r["reference"], {"total": r["total"], "arrival": r["arrival"], "departure": r["departure"]},
              {k: ch["proposed"][k] for k in ("total", "arrival", "departure")})
        tell_client(r, "Your change request was approved", d["message"] or "Your booking has been updated as you asked.")
    else:
        if not d["message"]:
            raise ApiError("Tell the guest why the change is declined.", 422, {"message": "Required."})
        close_change(ch["id"], "declined", d["message"])
        audit("decline_change", "reservation", rid, r["reference"], after={"reason": d["message"]})
        tell_client(r, "Your change request was declined", d["message"])
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/messages")
@require("reservations.manage")
def staff_message(rid):
    r = locked(rid)
    text = clean(body(), {"body": {"type": "text", "required": True, "max": 2000}})["body"]
    db.insert("reservation_messages", {"reservation_id": rid, "author": "staff", "author_label": g.user["full_name"], "body": text})
    if r["status"] == "pending":
        set_status(r, "under_review", "request_information")
    tell_client(r, "A message about your booking", text)
    return jsonify(detail(rid, True)), 201

@bp.get("/staff/reservations/<rid>/rooms")
@require("reservations.manage")
def assignable(rid):
    return jsonify(items=[{"item_id": i["id"], "quantity": i["quantity"], "category": i["name"], "rooms": db.q("""
        select m.id, m.number, m.floor, exists(select 1 from room_assignments a where a.room_id = m.id and a.item_id = %s) assigned,
          exists(select 1 from room_assignments a where a.room_id = m.id and a.item_id <> %s and a.stay && daterange(%s, %s)) taken
        from rooms m where m.category_id = %s and m.status = 'active' order by m.number""", [i["id"], i["id"], i["check_in"], i["check_out"], i["category_id"]])}
        for i in db.q("select i.*, c.name from reservation_items i join room_categories c on c.id = i.category_id where reservation_id = %s order by sort", [rid])])

@bp.post("/staff/reservations/<rid>/rooms")
@require("reservations.manage")
def assign(rid):
    r, d = locked(rid), body()
    if r["status"] != "confirmed":
        raise ApiError("Rooms are assigned to confirmed reservations only.", 409)
    chosen = d.get("assignments")
    if not isinstance(chosen, dict):
        raise ApiError("Invalid room selection.", 422)
    names = []
    for i in db.q("select i.*, c.name from reservation_items i join room_categories c on c.id = i.category_id where reservation_id = %s", [rid]):
        ids = chosen.get(str(i["id"])) or []
        if not isinstance(ids, list) or not all(map(is_uuid, ids)) or len(set(ids)) > i["quantity"]:
            raise ApiError(f"Choose at most {i['quantity']} room(s) for {i['name']}.", 422)
        db.run("delete from room_assignments where item_id = %s", [i["id"]])
        for room in set(ids):
            m = db.one("select number from rooms where id = %s and category_id = %s and status = 'active'", [room, i["category_id"]])
            if not m:
                raise ApiError("This room is not available in the booked category.", 422)
            try:
                db.run("insert into room_assignments(item_id, room_id, stay) values (%s, %s, daterange(%s, %s))", [i["id"], room, i["check_in"], i["check_out"]])
            except db.ExclusionViolation:
                raise ApiError(f"Room {m['number']} is already assigned to another stay on these dates.", 409)
            names.append(m["number"])
    audit("assign_rooms", "reservation", rid, r["reference"], after={"rooms": sorted(names)})
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/check-in")
@require("reservations.manage")
def check_in(rid):
    r = locked(rid)
    if r["status"] != "confirmed" or r["checked_in_at"]:
        raise ApiError("Only confirmed reservations can be checked in.", 409)
    if r["arrival"] > db.today():
        raise ApiError("Check-in opens on the arrival date.", 409)
    missing = db.val("""select count(*) from reservation_items i where i.reservation_id = %s and i.quantity >
                        (select count(*) from room_assignments a where a.item_id = i.id)""", [rid])
    if missing:
        raise ApiError("Assign rooms before checking the guest in.", 409)
    db.run("update reservations set checked_in_at = now() where id = %s", [rid])
    audit("check_in", "reservation", rid, r["reference"])
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/check-out")
@require("reservations.manage")
def check_out(rid):
    r = locked(rid)
    if r["status"] != "confirmed" or not r["checked_in_at"]:
        raise ApiError("The guest has not checked in.", 409)
    db.run("update reservations set checked_out_at = now() where id = %s", [rid])
    row = set_status(r, "completed", "check_out")
    tell_client(row, "Thank you for staying with us", "We hope you enjoyed your stay. We would love to read your review.")
    return jsonify(detail(rid, True))

@bp.post("/staff/reservations/<rid>/payments")
@require("payments.record")
def add_payment(rid):
    r = locked(rid)
    d = clean(body(), {"kind": {"type": "enum", "options": ["payment", "deposit", "refund"], "required": True},
                       "method": {"type": "enum", "options": ["cash", "bank_transfer", "card"], "required": True},
                       "amount": {"type": "num", "required": True, "min": money("0.01")}, "paid_on": {"type": "date", "default": db.today()},
                       "external_ref": {"type": "str", "max": 120}, "note": {"type": "str", "max": 300}, "is_demo": {"type": "bool", "default": False}})
    if d["paid_on"] > db.today():
        raise ApiError("The payment date cannot be in the future.", 422, {"paid_on": "Cannot be in the future."})
    net = paid_net(rid)
    if d["kind"] == "refund":
        if d["amount"] > net:
            raise ApiError(f"Only {net:,.2f} can be refunded.", 422, {"amount": "Larger than the amount received."})
    else:
        if r["status"] not in ("confirmed", "completed", "awaiting_customer"):
            raise ApiError("Confirm the reservation before recording a payment.", 409)
        if d["amount"] > r["total"] - net:
            raise ApiError(f"The remaining balance is {max(money(0), r['total'] - net):,.2f}.", 422, {"amount": "Larger than the balance."})
    p = db.insert("payments", d | {"reservation_id": rid, "recorded_by": g.user["id"]})
    refresh_payment_status(rid)
    audit("record_refund" if d["kind"] == "refund" else "record_payment", "payment", p["id"], r["reference"],
          after={k: d[k] for k in ("kind", "method", "amount", "paid_on", "is_demo")})
    if r["user_id"]:
        notify("payment", "Refund recorded" if d["kind"] == "refund" else "Payment received", f"{d['amount']:,.2f} on booking {r['reference']}",
               f"/account/bookings/{r['reference']}", user_id=r["user_id"])
    return jsonify(detail(rid, True)), 201

@bp.get("/staff/overview")
@require("reservations.manage")
def overview():
    t = db.today()
    counts = {r["status"]: r["n"] for r in db.q("select status, count(*)::int n from reservations group by 1")}
    inv, occ = pricing.inventory(), pricing.occupancy(t - timedelta(days=0), t + timedelta(days=30))
    total = sum(inv.values())
    taken = lambda d: sum(m.get(d, 0) for m in occ.values())
    stay = "r.id, r.reference, r.contact_name, r.arrival, r.departure, r.arrival_time, r.payment_status, r.checked_in_at, (select string_agg(c.name, ', ') from reservation_items i join room_categories c on c.id=i.category_id where i.reservation_id=r.id) rooms"
    return jsonify(
        counts=counts, total=sum(counts.values()), rooms_total=total, rooms_free=max(0, total - taken(t)),
        occupancy=round(100 * taken(t) / total) if total else 0,
        occupancy_days=[{"day": t + timedelta(days=i), "taken": taken(t + timedelta(days=i)), "rate": round(100 * taken(t + timedelta(days=i)) / total) if total else 0} for i in range(30)],
        by_category=db.q("""select c.name, count(*)::int n from reservation_items i join room_categories c on c.id = i.category_id
                            join reservations r on r.id = i.reservation_id where r.status in ('confirmed','completed') and r.arrival >= %s group by 1 order by 2 desc""", [t - timedelta(days=90)]),
        check_ins=db.q(f"select {stay} from reservations r where r.status = 'confirmed' and r.checked_in_at is null and r.arrival between %s and %s order by r.arrival limit 8", [t - timedelta(days=1), t + timedelta(days=7)]),
        check_outs=db.q(f"select {stay} from reservations r where r.status = 'confirmed' and r.checked_in_at is not null and r.departure <= %s order by r.departure limit 8", [t + timedelta(days=7)]),
        requests=db.q("""select r.id, r.reference, r.contact_name, r.arrival, r.departure, r.total, r.status, r.created_at from reservations r
                         where r.status in ('pending','under_review') order by r.created_at desc limit 6"""),
        change_requests=db.q("""select r.id, r.reference, r.contact_name, x.message, x.created_at from reservation_changes x join reservations r on r.id = x.reservation_id
                                where x.status = 'pending' and x.kind = 'client_request' order by x.created_at limit 6"""))

@bp.get("/staff/calendar")
@require("reservations.manage")
def calendar():
    start = arg_date("start", db.today())
    days = min(42, max(7, request.args.get("days", 14, int)))
    end = start + timedelta(days=days)
    occ = pricing.occupancy(start, end)
    return jsonify(start=start, days=[start + timedelta(days=i) for i in range(days)],
        categories=[c | {"taken": [occ.get(str(c["id"]), {}).get(start + timedelta(days=i), 0) for i in range(days)]} for c in
            db.q("select c.id, c.name, (select count(*)::int from rooms m where m.category_id = c.id and m.status = 'active') total from room_categories c order by c.sort, c.name")],
        rooms=db.q("select id, number, floor, category_id, status from rooms order by number"),
        stays=db.q("""select r.id, r.reference, r.contact_name, r.status, r.checked_in_at, i.id item_id, i.category_id, i.check_in, i.check_out, i.quantity,
                        coalesce((select jsonb_agg(a.room_id) from room_assignments a where a.item_id = i.id), '[]') room_ids
                      from reservation_items i join reservations r on r.id = i.reservation_id
                      where (r.status = any(%s) or r.holds_rooms) and i.check_in < %s and i.check_out > %s order by i.check_in""", [list(pricing.BLOCKING), end, start]))
