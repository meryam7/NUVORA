import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from openpyxl import load_workbook
from PIL import Image
from conftest import Client

T = date.today()
D = lambda n: (T + timedelta(days=n)).isoformat()
# A clean stretch with no seeded stays, inside the 365-day window, starting on a Monday
FAR = next(n for n in range(100, 110) if (T + timedelta(days=n)).isoweekday() == 1)

def cat(site, slug): return next(c for c in site["categories"] if c["slug"] == slug)
def plan(site, code): return next(m for m in site["meal_plans"] if m["code"] == code)
def svc(site, name): return next(s for s in site["services"] if s["name"] == name)
def item(site, slug="standard-room", a=FAR, n=3, adults=2, children=0, qty=1, meal="RO", services=()):
    return {"category_id": cat(site, slug)["id"], "check_in": D(a), "check_out": D(a + n), "adults": adults, "children": children, "quantity": qty,
            "meal_plan_id": plan(site, meal)["id"], "services": [{"service_id": svc(site, s)["id"], "quantity": q} for s, q in services]}
CONTACT = {"full_name": "Test Guest", "email": "guest@test.example", "phone": "+216 20 123 456", "country": "Tunisia"}
def submit(c, items, status=201, **kw): return c.post("/api/public/reservations", {**CONTACT, "items": items, **kw}, status)
def staff_id(m, ref): return m.get(f"/api/staff/reservations?q={ref}")["rows"][0]["id"]
def tok(r): return {"headers": {"X-Booking-Token": r["token"], "X-Requested-With": "nuvora"}}

# ---------- prices ----------
def test_price_example_from_brief(anon, site):
    # 120 × 3 = 360, half board 35 × 2 × 3 = 210, spa 40, transfer 30 → 640
    q = anon.post("/api/public/quote", {"items": [item(site, meal="HB", services=[("Spa and massage", 1), ("Airport transfer", 1)])]})
    assert (q["room_total"], q["meal_total"], q["service_total"], q["subtotal"]) == (360, 210, 70, 640)
    assert sorted(t["amount"] for t in q["tax_lines"]) == [18, 44.8] and q["total"] == 702.8

def test_fixed_discount_and_minimum(anon, site):
    it = item(site, meal="HB", services=[("Spa and massage", 1), ("Airport transfer", 1)])
    q = anon.post("/api/public/quote", {"items": [it], "promo_code": "welcome40"})
    assert q["discount"] == 40 and q["total"] == 660   # 600 + 7% + city tax 18
    q = anon.post("/api/public/quote", {"items": [item(site, n=1)], "promo_code": "WELCOME40"})
    assert q["discount"] == 0 and "minimum" in q["promo_error"]

def test_weekend_and_priority(anon, site, admin):
    q = anon.post("/api/public/quote", {"items": [item(site, a=FAR, n=7)]})
    assert q["room_total"] == 5 * 120 + 2 * 132
    r = admin.post("/api/staff/crud/seasonal-rates", {"name": "Fixed", "kind": "special", "adjust_type": "override", "value": 99, "priority": 50, "start_date": D(FAR), "end_date": D(FAR)}, 201)
    assert anon.post("/api/public/quote", {"items": [item(site, n=2)]})["room_total"] == 99 + 120
    admin.delete(f"/api/staff/crud/seasonal-rates/{r['id']}")

def test_rejects_bad_selections(anon, site):
    q = lambda **k: anon.post("/api/public/quote", {"items": [item(site, **k)]}, 422)["error"]
    assert "past" in q(a=-2); assert "after" in q(n=0); assert "guests" in q(adults=3); assert "adult" in q(adults=1, qty=2)
    assert "maximum" in q(services=[("Spa and massage", 7)]); assert "maximum stay" in q(n=31)
    anon.post("/api/public/quote", {"items": []}, 422); anon.post("/api/public/quote", {"items": ["x"]}, 422)

def test_price_is_recomputed_on_server(anon, site):
    assert submit(anon, [item(site)], 409, expected_total=1)["price_changed"]

# ---------- access ----------
def test_roles_are_isolated(anon, manager, admin):
    staff = ["/api/staff/reservations", "/api/staff/overview", "/api/staff/crud/employees", "/api/staff/hr/day", "/api/staff/reviews"]
    money = ["/api/staff/finance/summary", "/api/staff/finance/payments", "/api/staff/crud/expenses", "/api/staff/reports/profit", "/api/staff/reports/revenue"]
    top = ["/api/staff/admin/users", "/api/staff/admin/audit", "/api/staff/admin/settings", "/api/staff/admin/clients", "/api/staff/finance/dashboard"]
    for u in staff + money + top:
        anon.get(u, 401); admin.get(u)
    for u in money + top + ["/api/staff/crud/rooms", "/api/staff/reviews"]:
        manager.get(u, 403)
    for u in staff[:4]: manager.get(u)

def test_login_portals_and_csrf(anon):
    body = {"email": "admin@nuvora.example", "password": "Nuvora-Admin-2026"}
    assert "Choose Administrator" in anon.post("/api/auth/login", {**body, "portal": "manager"}, 401)["error"]
    assert "Incorrect" in anon.post("/api/auth/login", {**body, "password": "x", "portal": "manager"}, 401)["error"]; anon.post("/api/auth/login", {**body, "portal": "client"}, 422)
    assert anon.c.post("/api/auth/login", json={**body, "portal": "admin"}).status_code == 403   # header missing
    for _ in range(7): anon.post("/api/auth/login", {**body, "password": "x", "portal": "admin"}, 401)
    anon.post("/api/auth/login", {**body, "portal": "admin"}, 429)

def test_login_limit_counts_failures_only(app):
    from conftest import Client
    for _ in range(12):
        Client(app).login("manager")
    bad = {"email": "manager@nuvora.example", "password": "wrong-password", "portal": "manager"}
    for _ in range(10):
        Client(app).post("/api/auth/login", bad, 401)
    Client(app).post("/api/auth/login", bad, 429)

def test_neon_pooler_address_and_visitor_ip(monkeypatch):
    from app import config, create_app, db
    seen = {}
    def fake(**kw):
        seen.update(kw); raise RuntimeError("stop")
    monkeypatch.setattr(db.pg8000.dbapi, "connect", fake)
    try: db.connect("postgresql://u:p%40x@ep-a-b-1-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require")
    except RuntimeError: pass
    assert seen["host"] == "ep-a-b-1.eu-central-1.aws.neon.tech" and seen["password"] == "p@x" and seen["ssl_context"].check_hostname
    monkeypatch.setattr(config, "CLIENT_IP_HEADER", "CF-Connecting-IP")
    a = create_app()
    a.add_url_rule("/api/ip", view_func=lambda: __import__("flask").request.remote_addr)
    assert a.test_client().get("/api/ip", headers={"CF-Connecting-IP": "203.0.113.9"}).text == "203.0.113.9"

def test_email_provider(monkeypatch):
    from app import config, mailer
    sent = []
    monkeypatch.setattr(mailer.requests, "post", lambda url, **k: sent.append((url, k)))
    monkeypatch.setattr(config, "EMAIL_FROM", "NUVORA <hotel@test.example>")
    monkeypatch.setattr(config, "RESEND_API_KEY", "r"); mailer._post("a@b.example", "S", "<p>h</p>", "t")
    monkeypatch.setattr(config, "BREVO_API_KEY", "b"); mailer._post("a@b.example", "S", "<p>h</p>", "t")
    assert "resend" in sent[0][0] and sent[0][1]["json"]["from"] == "NUVORA <hotel@test.example>"
    assert "brevo" in sent[1][0] and sent[1][1]["headers"] == {"api-key": "b"}
    assert sent[1][1]["json"]["sender"] == {"name": "NUVORA", "email": "hotel@test.example"} and sent[1][1]["json"]["to"] == [{"email": "a@b.example"}]
    assert not mailer.live()
    monkeypatch.setattr(config, "EMAIL_ENABLED", True); assert mailer.live()

def test_permission_grant_and_suspension(app, admin):
    r = admin.post("/api/staff/admin/users", {"full_name": "New Manager", "email": "m2@nuvora.example", "permissions": ["reservations.manage"]}, 201)
    token = r["link"].split("token=")[1]
    m = Client(app)
    m.post("/api/auth/reset", {"token": token, "password": "a-good-password"}); m.post("/api/auth/reset", {"token": token, "password": "a-good-password"}, 400)
    m.post("/api/auth/login", {"email": "m2@nuvora.example", "password": "a-good-password", "portal": "manager"})
    m.get("/api/staff/finance/summary", 403)
    admin.patch(f"/api/staff/admin/users/{r['id']}", {"permissions": ["finance.view"]})
    m.get("/api/staff/finance/summary"); m.get("/api/staff/reservations", 403)
    admin.patch(f"/api/staff/admin/users/{r['id']}", {"status": "suspended"}); m.get("/api/staff/finance/summary", 401)
    admin.patch(f"/api/staff/admin/users/{r['id']}", {"permissions": ["*"]}, 422)

def test_booking_access_needs_proof(app, anon, site):
    r = submit(anon, [item(site, a=FAR + 14)])
    ref = r["reference"]
    anon.get(f"/api/client/reservations/{ref}", 404)
    anon.post("/api/public/track", {"email": "other@test.example", "reference": ref}, 404)
    t = anon.post("/api/public/track", {"email": CONTACT["email"], "reference": ref.lower()})
    assert anon.get(f"/api/client/reservations/{ref}", **tok(t))["status"] == "pending"
    r2 = submit(anon, [item(site, a=FAR + 14)]); anon.get(f"/api/client/reservations/{r2['reference']}", 404, **tok(t))

def test_there_are_no_guest_accounts(app, anon, admin):
    from werkzeug.security import generate_password_hash
    from app import auth, db
    anon.post("/api/auth/register", {"full_name": "X", "email": "x@test.example", "password": "password-1"}, 405)
    anon.get("/api/client/reservations", 404); anon.post("/api/client/claim", {}, 405)
    assert all(u["role"] != "client" for u in admin.get("/api/staff/admin/users?role=client,manager,admin")["rows"])
    # an account left from before can neither keep a session nor block a manager with the same email
    with app.app_context():
        u = db.insert("users", {"email": "old@test.example", "full_name": "Old", "role": "client", "password_hash": generate_password_hash("password-1")})
        db.run("insert into sessions(token_hash, user_id, expires_at) values (%s, %s, now() + interval '1 day')", [auth.sha("tok"), u["id"]]); db.finish(True)
    anon.c.set_cookie(auth.COOKIE, "tok"); assert anon.get("/api/auth/me")["user"] is None
    admin.post(f"/api/staff/admin/users/{u['id']}/reset", {}, 404)
    admin.post("/api/staff/admin/users", {"full_name": "New", "email": "old@test.example", "permissions": []}, 201)

# ---------- workflow ----------
def test_double_booking_is_impossible(app, site, manager):
    anon, a = Client(app), FAR + 21
    slug = "presidential-suite"   # one room only
    ids = [staff_id(manager, submit(anon, [item(site, slug, a=a + k)])["reference"]) for k in range(3)]
    ms = [Client(app).login("manager") for _ in ids]
    with ThreadPoolExecutor(3) as ex:
        codes = list(ex.map(lambda x: x[0].c.post(f"/api/staff/reservations/{x[1]}/confirm", json={}, headers={"X-Requested-With": "nuvora"}).status_code, zip(ms, ids)))
    assert sorted(codes) == [200, 409, 409]
    submit(anon, [item(site, slug, a=a + 1)], 409)
    av = anon.get(f"/api/public/availability?check_in={D(a + 1)}&check_out={D(a + 2)}")["categories"][cat(site, slug)["id"]]
    assert av["free"] == 0

def test_cart_counts_all_items_together(anon, site):
    submit(anon, [item(site, "junior-suite", a=FAR + 28, qty=1), item(site, "junior-suite", a=FAR + 29, qty=2)], 409)

def test_proposal_accept_and_original_kept(anon, site, manager):
    r = submit(anon, [item(site, a=FAR + 35)]); rid, ref = staff_id(manager, r["reference"]), r["reference"]
    url = f"/api/staff/reservations/{rid}"
    p = manager.post(url + "/propose", {"items": [item(site, "deluxe-room", a=FAR + 36)], "message": "Standard is full, deluxe at a reduced price", "adjustment": -100, "adjustment_reason": "Upgrade"})
    assert p["status"] == "awaiting_customer" and p["items"][0]["category_slug"] == "standard-room"
    manager.post(url + "/confirm", {}, 409)
    d = anon.post(f"/api/client/reservations/{ref}/respond", {"accept": True}, **tok(r))
    prop = p["changes"][0]["proposed"]
    assert d["status"] == "confirmed" and d["items"][0]["category_slug"] == "deluxe-room" and d["total"] == prop["total"] and d["adjustment"] == -100
    s = manager.get(url)
    assert s["original_request"]["items"][0]["category_slug"] == "standard-room" and s["changes"][0]["status"] == "approved"

def test_confirmed_stay_keeps_rooms_during_proposal(anon, site, manager):
    a = FAR + 42; slug = "presidential-suite"
    r = submit(anon, [item(site, slug, a=a)]); rid = staff_id(manager, r["reference"]); url = f"/api/staff/reservations/{rid}"
    manager.post(url + "/confirm")
    manager.post(url + "/propose", {"items": [item(site, slug, a=a + 7)], "message": "Works on these dates"})
    submit(anon, [item(site, slug, a=a)], 409)     # still held
    d = anon.post(f"/api/client/reservations/{r['reference']}/respond", {"accept": False}, **tok(r))
    assert d["status"] == "confirmed" and d["arrival"] == D(a)

def test_correction_keeps_agreed_price(anon, site, manager, admin):
    r = submit(anon, [item(site, a=FAR + 49)]); url = f"/api/staff/reservations/{staff_id(manager, r['reference'])}"
    cid = cat(site, "standard-room")["id"]
    admin.patch(f"/api/staff/crud/room-categories/{cid}", {"base_price": 500})
    try:
        d = manager.post(url + "/propose", {"items": [item(site, a=FAR + 49)], "arrival_time": "19:00"})
        assert d["status"] == "pending" and d["total"] == r["total"] and d["arrival_time"] == "19:00"
    finally:
        admin.patch(f"/api/staff/crud/room-categories/{cid}", {"base_price": 120})

def test_client_change_request(anon, site, manager):
    r = submit(anon, [item(site, a=FAR + 56)]); url, ref = f"/api/staff/reservations/{staff_id(manager, r['reference'])}", r["reference"]
    manager.post(url + "/confirm")
    c = anon.post(f"/api/client/reservations/{ref}/modify", {"items": [item(site, a=FAR + 56, n=5)], "message": "Two more nights"}, 201, **tok(r))
    assert c["reservation"]["items"][0]["nights"] == 3
    anon.post(f"/api/client/reservations/{ref}/modify", {"items": [item(site, a=FAR + 56, n=6)]}, 409, **tok(r))
    d = manager.post(url + "/change-request", {"approve": True})
    assert d["status"] == "confirmed" and d["items"][0]["nights"] == 5 and d["total"] > r["total"]

def test_price_permission(app, admin, anon, site):
    u = admin.post("/api/staff/admin/users", {"full_name": "No Price", "email": "np@nuvora.example", "permissions": ["reservations.manage"]}, 201)
    m = Client(app); m.post("/api/auth/reset", {"token": u["link"].split("token=")[1], "password": "a-good-password"})
    m.post("/api/auth/login", {"email": "np@nuvora.example", "password": "a-good-password", "portal": "manager"})
    r = submit(anon, [item(site, a=FAR + 63)]); rid = staff_id(m, r["reference"])
    m.post(f"/api/staff/reservations/{rid}/propose", {"items": [item(site, a=FAR + 63)], "adjustment": -50, "adjustment_reason": "x"}, 403)
    m.post(f"/api/staff/reservations/{rid}/payments", {"kind": "payment", "method": "cash", "amount": 5}, 403)

def test_payments_revenue_and_cancellation(anon, site, manager, admin):
    fin = lambda: admin.get("/api/staff/finance/summary?period=today&demo=0")["totals"]
    before = fin()
    r = submit(anon, [item(site, a=FAR + 70)]); rid, ref = staff_id(manager, r["reference"]), r["reference"]; url = f"/api/staff/reservations/{rid}"
    pay = lambda s=201, **k: manager.post(url + "/payments", {"method": "cash", **k}, s)
    pay(409, kind="payment", amount=10)
    manager.post(url + "/confirm"); assert fin() == before               # confirmed is not received
    assert pay(kind="deposit", amount=100)["payment_status"] == "partial"
    pay(422, kind="payment", amount=r["total"]); pay(422, kind="refund", amount=101); pay(422, kind="payment", amount=-5)
    assert pay(kind="payment", amount=round(r["total"] - 100, 2))["payment_status"] == "paid"
    now = fin(); assert round(now["revenue"] - before["revenue"], 2) == r["total"]
    e = admin.post("/api/staff/crud/expenses", {"category": "utilities", "amount": 50, "spent_on": D(0), "description": "=1+1"}, 201)
    assert round(fin()["profit"], 2) == round(now["profit"] - 50, 2)
    s = admin.get("/api/staff/finance/summary?period=today&demo=0"); assert round(sum(x["amount"] for x in s["by_source"]), 2) == s["totals"]["revenue"]
    assert round(sum(x["revenue"] for x in s["series"]), 2) == s["totals"]["revenue"]
    d = anon.post(f"/api/client/reservations/{ref}/cancel", {"reason": "Plans changed"}, **tok(r)); assert d["status"] == "cancelled" and d["cancellation_fee"] == 0
    assert pay(kind="refund", amount=r["total"])["payment_status"] == "refunded"
    assert fin()["revenue"] == before["revenue"]
    wb = load_workbook(io.BytesIO(admin.get("/api/staff/reports/expenses.xlsx?period=today&demo=0").data)); cell = next(c for row in wb.active.iter_rows() for c in row if c.value == "=1+1"); assert cell.data_type == "s"
    admin.delete(f"/api/staff/crud/expenses/{e['id']}")

def test_checkin_rooms_checkout_review(anon, site, manager, admin):
    r = submit(anon, [item(site, "family-room", a=0, n=1)], 201) if anon.get(f"/api/public/availability?check_in={D(0)}&check_out={D(1)}")["categories"][cat(site, "family-room")["id"]]["free"] else None
    if r is None: r = submit(anon, [item(site, "standard-room", a=0, n=1)])
    url = f"/api/staff/reservations/{staff_id(manager, r['reference'])}"
    manager.post(url + "/confirm"); manager.post(url + "/check-in", {}, 409)
    opt = manager.get(url + "/rooms")["items"][0]
    taken = [x for x in opt["rooms"] if x["taken"]]; free = [x for x in opt["rooms"] if not x["taken"]]
    if taken: manager.post(url + "/rooms", {"assignments": {opt["item_id"]: [taken[0]["id"]]}}, 409)
    manager.post(url + "/rooms", {"assignments": {opt["item_id"]: [free[0]["id"]]}})
    manager.post(url + "/check-in"); ru = f"/api/client/reservations/{r['reference']}/review"
    anon.post(ru, {"rating": 5, "body": "A lovely stay"}, 409, **tok(r))
    assert manager.post(url + "/check-out")["status"] == "completed"
    anon.post(ru, {"rating": 5, "body": "A lovely stay indeed"}, 201, **tok(r))
    bodies = lambda: [v["body"] for v in anon.get("/api/public/site")["reviews"]]
    assert "A lovely stay indeed" not in bodies()
    v = next(x for x in admin.get("/api/staff/reviews?status=pending")["rows"] if x["reference"] == r["reference"])
    admin.patch(f"/api/staff/reviews/{v['id']}", {"status": "approved"}); assert "A lovely stay indeed" in bodies()
    assert anon.get(f"/api/client/reservations/{r['reference']}/invoice.pdf", **tok(r)).data[:5] == b"%PDF-"

def test_promo_limit(anon, site):
    it = [item(site, "superior-room", a=20, n=3)]
    code = {"promo_code": "WINTER20", "email": "once@test.example"}
    submit(anon, it, **code); assert "already used" in submit(anon, it, 422, **code)["error"]

# ---------- HR ----------
def test_absence_documents_and_stats(app, manager, admin, anon):
    emp = manager.post("/api/staff/crud/employees", {"code": "T-1", "full_name": "Test Person", "position": "Porter", "department": "reception"}, 201)["id"]
    monday = T - timedelta(days=T.weekday() + 7); iso = lambda n: (monday + timedelta(days=n)).isoformat()
    manager.put("/api/staff/hr/day", {"day": iso(3), "rows": [{"employee_id": emp, "status": "present", "check_in": "08:40", "check_out": "16:00", "late": True}]})
    manager.put("/api/staff/hr/day", {"day": iso(4), "rows": [{"employee_id": emp, "status": "absent"}]})
    manager.put("/api/staff/hr/day", {"day": D(1), "rows": [{"employee_id": emp, "status": "absent"}]}, 422)
    a = manager.post("/api/staff/hr/absences", {"employee_id": emp, "type": "medical", "start_date": iso(0), "return_date": iso(2)}, 201)
    assert a["approval"] == "pending" and not a["justified"]
    stat = lambda: next(r for r in manager.get(f"/api/staff/reports/attendance?period=custom&from={iso(0)}&to={iso(6)}")["rows"] if r["code"] == "T-1")
    assert (stat()["absent"], stat()["justified"]) == (1, 0)
    img = io.BytesIO(); Image.new("RGB", (10, 10)).save(img, "PNG")
    up = lambda data, name, s: manager.post("/api/staff/hr/documents", status=s, data={"employee_id": emp, "absence_id": a["id"], "type": "medical_certificate", "expires_on": D(5), "file": (io.BytesIO(data), name)})
    up(b"<html><script>", "certificate.pdf", 415)
    doc = up(img.getvalue(), "certificate.png", 201)
    f = f"/api/files/{doc['file_id']}"
    assert manager.get(f).data == img.getvalue(); anon.get(f, 404)
    assert any(x["action"] == "view_document" for x in admin.get("/api/staff/admin/audit?entity=employee_document")["rows"])
    manager.post(f"/api/staff/hr/absences/{a['id']}/decision", {"approval": "approved", "justified": True})
    s = stat(); assert (s["absent"], s["justified"], s["unjustified"], s["late"], s["working_days"], s["rate"]) == (3, 2, 1, 1, 4, 25)
    assert manager.patch(f"/api/staff/hr/absences/{a['id']}", {"return_date": iso(3)})["approval"] == "pending"
    manager.delete(f"/api/staff/crud/employees/{emp}", 409)
    manager.delete(f"/api/staff/hr/documents/{doc['id']}"); manager.get(f, 404)

# ---------- admin, content, reports ----------
def test_all_crud(admin, site):
    c = cat(site, "deluxe-room")["id"]
    cases = {"room-categories": ({"name": "Garden Room", "beds": "1 bed", "base_price": 100}, {"base_price": 110}), "rooms": ({"number": "T99", "category_id": c, "status": "inactive"}, {"notes": "x"}),
             "meal-plans": ({"code": "XX", "name": "X", "price_adult": 1, "price_child": 1}, {"price_adult": 2}), "services": ({"name": "Yoga", "price": 10, "unit": "unit"}, {"price": 12}),
             "taxes": ({"name": "T", "type": "stay", "value": 1, "active": False}, {"value": 2}), "promo-codes": ({"code": "abc", "type": "fixed", "value": 5}, {"value": 6}),
             "promotions": ({"kind": "popup", "title": "Hi", "cta_url": "/rooms"}, {"active": True}), "inventory": ({"name": "Soap", "category": "cleaning"}, {"min_quantity": 3})}
    for name, (new, change) in cases.items():
        r = admin.post(f"/api/staff/crud/{name}", new, 201); u = f"/api/staff/crud/{name}/{r['id']}"
        k, v = next(iter(change.items())); assert admin.patch(u, change)[k] == v
        assert any(x["id"] == r["id"] for x in admin.get(f"/api/staff/crud/{name}?size=200")["rows"]); admin.delete(u); admin.patch(u, change, 404)
    admin.delete(f"/api/staff/crud/room-categories/{c}", 409)
    admin.post("/api/staff/crud/promotions", {"kind": "popup", "title": "x", "cta_url": "javascript:alert(1)"}, 422); admin.post("/api/staff/crud/promotions", {"kind": "popup", "title": "x", "cta_url": "//evil"}, 422)
    log = admin.get("/api/staff/admin/audit?entity=room_categories&action=update")["rows"][0]; assert (log["before"], log["after"]) == ({"base_price": 100}, {"base_price": 110})

def test_promotion_dates(anon, admin):
    ids = lambda c: {p["title"] for p in c.get("/api/public/site")["promotions"]}
    base = {"kind": "banner", "active": True, "cta_url": "/book"}
    made = [admin.post("/api/staff/crud/promotions", {**base, **p}, 201)["id"] for p in ({"title": "vis"}, {"title": "old", "ends_on": D(-1)}, {"title": "soon", "starts_on": D(1)})]
    assert "vis" in ids(anon); assert not {"old", "soon"} & ids(anon)
    for i in made: admin.delete(f"/api/staff/crud/promotions/{i}")

def test_reports_export(admin):
    for n in ("reservations", "revenue", "expenses", "profit", "occupancy", "employees", "attendance", "customers"):
        assert admin.get(f"/api/staff/reports/{n}?period=month")["columns"]
        assert admin.get(f"/api/staff/reports/{n}.pdf?period=month").data[:5] == b"%PDF-"
        load_workbook(io.BytesIO(admin.get(f"/api/staff/reports/{n}.xlsx?period=month").data))
    admin.get("/api/staff/reports/profit?period=custom&from=x&to=y", 400)

def test_settings_and_inventory(admin, manager, anon):
    s = admin.get("/api/staff/admin/settings")
    admin.put("/api/staff/admin/settings/hotel", {**s["hotel"], "map_url": "javascript:x"}, 422)
    admin.put("/api/staff/admin/settings/hotel", {**s["hotel"], "phone": "+216 1"}); assert anon.get("/api/public/site")["hotel"]["phone"] == "+216 1"
    admin.put("/api/staff/admin/settings/content", s["content"])
    it = manager.get("/api/staff/crud/inventory")["rows"][0]; u = f"/api/staff/inventory/{it['id']}/movement"
    manager.post(u, {"delta": -99999}, 422); assert manager.post(u, {"delta": 2})["quantity"] == it["quantity"] + 2

def test_notifications_and_lists(manager, anon, admin):
    n = manager.get("/api/notifications"); assert n["unread"] > 0
    manager.post("/api/notifications/read"); assert manager.get("/api/notifications")["unread"] == 0
    anon.get("/api/notifications", 401); manager.get("/api/staff/calendar"); admin.get("/api/staff/admin/clients?q=Claire"); manager.get("/api/staff/hr/stats"); manager.get("/api/staff/hr/history?late=1&department=kitchen"); manager.get("/api/staff/options")
    manager.get("/api/staff/reservations?status=confirmed,pending&payment_status=paid&sort=arrival&page=1"); manager.get("/api/staff/hr/absences?approval=pending"); admin.get("/api/staff/admin/emails")

def test_rls_blocks_supabase_public_api(app):
    from app import db
    with app.app_context():
        assert db.val("select count(*) from pg_tables where schemaname = 'public' and not rowsecurity") == 0
        assert db.val("select count(*) from pg_policies where schemaname = 'public'") == 0
        db.finish(False)
