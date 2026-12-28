import io
from datetime import timedelta
from flask import Blueprint, Response, jsonify, request
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from . import db, finance, hr, pdfs, pricing
from .auth import can, require
from .util import ApiError, audit, to_plain

bp = Blueprint("reports", __name__, url_prefix="/api/staff/reports")
C = lambda key, label, type="text", **k: {"key": key, "label": label, "type": type, **k}
DEMO = "(%s or not {}.is_demo)"
nice = lambda s: str(s).replace("_", " ").capitalize()

def reservations(a, b, w):
    rows = db.q(f"""select r.reference, r.contact_name, r.arrival, r.departure, r.status, r.payment_status, r.total,
        (select sum(adults + children)::int from reservation_items i where i.reservation_id = r.id) guests,
        (select string_agg(i.quantity || ' × ' || c.name, ', ') from reservation_items i join room_categories c on c.id = i.category_id where i.reservation_id = r.id) rooms
        from reservations r where r.arrival between %s and %s and {DEMO.format('r')} order by r.arrival""", [a, b, w])
    for r in rows:
        r["status"], r["payment_status"] = nice(r["status"]), nice(r["payment_status"])
    return [C("reference", "Reference"), C("contact_name", "Guest", weight=1.6), C("rooms", "Rooms", weight=2), C("guests", "Guests", "int", weight=.6), C("arrival", "Arrival", "date"), C("departure", "Departure", "date"),
            C("status", "Status"), C("payment_status", "Payment"), C("total", "Total", "money", weight=1)], rows, [("Reservations", len(rows)), ("Confirmed or completed", sum(r["status"] in ("Confirmed", "Completed") for r in rows)),
            ("Value of confirmed stays", pdfs.fmt(sum(r["total"] for r in rows if r["status"] in ("Confirmed", "Completed"))))]

def revenue(a, b, w):
    rows = db.q(f"""select p.paid_on, coalesce(r.reference, 'Other activity') reference, coalesce(r.contact_name, p.note) payer, p.kind, p.method, case when p.kind = 'refund' then -p.amount else p.amount end amount, p.is_demo
        from payments p left join reservations r on r.id = p.reservation_id where p.paid_on between %s and %s and {DEMO.format('p')} order by p.paid_on, p.created_at""", [a, b, w])
    for r in rows:
        r["kind"], r["method"] = nice(r["kind"]), nice(r["method"])
    t = finance.totals(a, b, w)
    return [C("paid_on", "Date", "date"), C("reference", "Reference"), C("payer", "Guest or activity", weight=2), C("kind", "Type"), C("method", "Method"), C("is_demo", "Demo"), C("amount", "Amount", "money")], rows, \
           [("Payments recorded", pdfs.fmt(t["received"])), ("Refunds", pdfs.fmt(t["refunded"])), ("Gross revenue", pdfs.fmt(t["revenue"])),
            *[(f"From {x['source']}", pdfs.fmt(x["amount"])) for x in finance.by_source(a, b, w)]]

def expenses(a, b, w):
    rows = db.q(f"select spent_on, category, description, vendor, is_demo, amount from expenses x where spent_on between %s and %s and {DEMO.format('x')} order by spent_on", [a, b, w])
    for r in rows:
        r["category"] = nice(r["category"])
    return [C("spent_on", "Date", "date"), C("category", "Category"), C("description", "Description", weight=2.4), C("vendor", "Supplier"), C("is_demo", "Demo", weight=.6), C("amount", "Amount", "money")], rows, \
           [("Expenses", len(rows)), ("Total", pdfs.fmt(sum(r["amount"] for r in rows)))]

def profit(a, b, w):
    unit, rows = finance.series(a, b, w, request.args.get("unit"))
    t = finance.totals(a, b, w)
    return [C("bucket", f"{unit.capitalize()} starting", "date"), C("revenue", "Revenue", "money"), C("expenses", "Expenses", "money"), C("profit", "Net operating profit", "money")], rows, \
           [("Gross revenue", pdfs.fmt(t["revenue"])), ("Operating expenses", pdfs.fmt(t["expenses"])), ("Net operating profit", pdfs.fmt(t["profit"]))]

def occupancy(a, b, w):
    if (b - a).days > 370:
        raise ApiError("Choose at most one year for the occupancy report.", 422)
    occ, inv = pricing.occupancy(a, b + timedelta(days=1)), sum(pricing.inventory().values())
    rows = []
    for i in range((b - a).days + 1):
        d = a + timedelta(days=i)
        n = sum(m.get(d, 0) for m in occ.values())
        rows.append({"day": d, "taken": n, "free": max(0, inv - n), "rate": 100 * n / inv if inv else 0})
    return [C("day", "Date", "date"), C("taken", "Rooms occupied", "int"), C("free", "Rooms free", "int"), C("rate", "Occupancy", "percent")], rows, \
           [("Rooms", inv), ("Average occupancy", f"{sum(r['rate'] for r in rows) / len(rows):.1f}%"), ("Room nights sold", sum(r["taken"] for r in rows))]

def employees(a, b, w):
    rows = db.q("select code, full_name, position, department, phone, email, status, hired_on from employees order by department, full_name")
    for r in rows:
        r["department"], r["status"] = nice(r["department"]), nice(r["status"])
    return [C("code", "ID", weight=.8), C("full_name", "Name", weight=1.6), C("position", "Position", weight=1.5), C("department", "Department"), C("phone", "Phone"), C("email", "Email", weight=2), C("status", "Status", weight=.8), C("hired_on", "Hired", "date")], rows, [("Employees", len(rows))]

def attendance(a, b, w):
    rows = hr.stats(a, b, request.args.get("department") or None, request.args.get("employee_id") or None)
    for r in rows:
        r["department"] = nice(r["department"])
    return [C("code", "ID", weight=.8), C("full_name", "Employee", weight=2), C("department", "Department"), C("working_days", "Recorded days", "int"), C("present", "Present", "int"), C("absent", "Absent", "int"), C("justified", "Justified", "int"),
            C("unjustified", "Unjustified", "int"), C("late", "Late", "int"), C("leave_days", "Leave", "int"), C("rate", "Attendance", "percent")], rows, \
           [("Employees", len(rows)), ("Absences", sum(r["absent"] for r in rows)), ("Unjustified", sum(r["unjustified"] for r in rows)), ("Late arrivals", sum(r["late"] for r in rows))]

def customers(a, b, w):
    rows = db.q(f"""select c.full_name, c.email, c.country, count(r.id)::int bookings, count(*) filter (where r.status in ('confirmed','completed'))::int stays, count(*) filter (where r.status = 'cancelled')::int cancelled,
        coalesce(sum(r.total) filter (where r.status in ('confirmed','completed')), 0) value, max(r.created_at)::date last_booking
        from clients c join reservations r on r.client_id = c.id where r.created_at::date between %s and %s and {DEMO.format('r')} group by c.id order by value desc""", [a, b, w])
    return [C("full_name", "Customer", weight=1.6), C("email", "Email", weight=2), C("country", "Country"), C("bookings", "Bookings", "int"), C("stays", "Confirmed", "int"), C("cancelled", "Cancelled", "int"), C("value", "Value", "money"), C("last_booking", "Last booking", "date")], rows, \
           [("Active customers", len(rows)), ("Bookings", sum(r["bookings"] for r in rows))]

REPORTS = {"reservations": (reservations, "reservations.manage"), "revenue": (revenue, "finance.view"), "expenses": (expenses, "finance.view"), "profit": (profit, "finance.view"),
           "occupancy": (occupancy, "reservations.manage"), "employees": (employees, "hr.manage"), "attendance": (attendance, "hr.manage"), "customers": (customers, "finance.view")}

def xlsx(title, subtitle, cols, rows, summary):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    def put(r, c, v):
        cell = ws.cell(r, c, v)
        if isinstance(v, str):
            cell.data_type = "s"   # text starting with "=" must never run as a formula
        return cell
    put(1, 1, title).font = Font(size=15, bold=True, color="202D3A")
    put(2, 1, subtitle).font = Font(color="5B6166")
    for i, (k, v) in enumerate(summary):
        put(4, i + 1, k).font = Font(bold=True, color="5B6166"); put(5, i + 1, str(v))
    head = 7
    for i, c in enumerate(cols, 1):
        h = put(head, i, c["label"]); h.font = Font(bold=True, color="F8F6F0"); h.fill = PatternFill("solid", fgColor="202D3A")
        fmt = {"money": "#,##0.00", "percent": '0.0"%"', "date": "dd mmm yyyy", "int": "0"}.get(c["type"])
        width = len(c["label"])
        for j, r in enumerate(rows, head + 1):
            v = r.get(c["key"])
            v = "Yes" if v is True else "No" if v is False else v
            cell = put(j, i, v if v is None or isinstance(v, (int, float, str)) or hasattr(v, "year") else float(v))
            if fmt: cell.number_format = fmt
            if fmt is None: cell.alignment = Alignment(vertical="top")
            width = max(width, 12 if c["type"] in ("money", "date") else len(str(v or "")))
        ws.column_dimensions[get_column_letter(i)].width = min(48, max(width + 3, 14))
    ws.freeze_panes = ws.cell(head + 1, 1)
    if rows:
        ws.auto_filter.ref = f"A{head}:{get_column_letter(len(cols))}{head + len(rows)}"
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()

@bp.get("/<name>")
@bp.get("/<name>.<any(pdf,xlsx):ext>")
@require()
def report(name, ext=None):
    if name not in REPORTS:
        raise ApiError("Unknown report.", 404)
    fn, perm = REPORTS[name]
    if not can(perm):
        raise ApiError("You do not have permission for this report.", 403)
    if request.args.get("month"):
        a, b = hr.month_range(request.args["month"])
    else:
        a, b = finance.period()
    w = finance.demo()
    cols, rows, summary = fn(a, b, w)
    title = f"{name.capitalize()} report"
    sub = f"{a:%d %b %Y} to {b:%d %b %Y}" + (". Includes demo data." if w else "")
    if not ext:
        return jsonify(title=title, start=a, end=b, columns=cols, total=len(rows), rows=rows[:200], summary=[{"label": k, "value": to_plain(v)} for k, v in summary], includes_demo=w)
    data = pdfs.report_pdf(title, sub, cols, rows, summary) if ext == "pdf" else xlsx(title, sub, cols, rows, summary)
    audit("export", "report", None, f"{title} ({ext.upper()}), {sub}")
    r = Response(data, mimetype="application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r.headers.set("Content-Disposition", "attachment", filename=f"nuvora-{name}-{a}-{b}.{ext}")
    r.headers["Cache-Control"] = "private, no-store"
    return r
