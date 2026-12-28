from datetime import date, timedelta
from flask import Blueprint, g, jsonify, request
from . import db, storage
from .auth import require
from .catalog import DEPARTMENTS
from .util import ApiError, arg_date, audit, body, clean, is_uuid, notify, paged

bp = Blueprint("hr", __name__, url_prefix="/api/staff/hr")
TYPES = ("medical", "annual_leave", "family", "unpaid_leave", "administrative", "other")
# An absent day is justified only when an approved, justified absence record covers it.
JUSTIFIED = """exists(select 1 from absence_records x where x.employee_id = a.employee_id and x.approval = 'approved' and x.justified
               and a.day >= x.start_date and a.day < x.return_date)"""

@bp.get("/day")
@require("hr.manage")
def day_sheet():
    day = arg_date("day", db.today())
    return jsonify(day=day, rows=db.q("""select e.id employee_id, e.code, e.full_name, e.position, e.department, e.photo_id,
        a.status, a.check_in, a.check_out, coalesce(a.late, false) late, coalesce(a.left_early, false) left_early, a.note,
        (select x.type from absence_records x where x.employee_id = e.id and x.approval = 'approved' and %s >= x.start_date and %s < x.return_date limit 1) covered_by
        from employees e left join attendance a on a.employee_id = e.id and a.day = %s
        where e.status <> 'inactive' or a.id is not null order by e.department, e.full_name""", [day, day, day]))

ROW = {"employee_id": {"type": "uuid", "required": True}, "status": {"type": "enum", "options": ["present", "absent", "leave"], "required": True},
       "check_in": {"type": "time"}, "check_out": {"type": "time"}, "late": {"type": "bool", "default": False},
       "left_early": {"type": "bool", "default": False}, "note": {"type": "str", "max": 300}}

@bp.put("/day")
@require("hr.manage")
def save_day():
    d = body()
    day = clean(d, {"day": {"type": "date", "required": True}})["day"]
    if day > db.today():
        raise ApiError("Attendance cannot be recorded for a future date.", 422)
    rows = d.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > 500:
        raise ApiError("Nothing to save.", 422)
    for raw in rows:
        r = clean(raw if isinstance(raw, dict) else {}, ROW)
        emp = db.one("select id, full_name from employees where id = %s", [r["employee_id"]])
        if not emp:
            raise ApiError("Employee not found.", 404)
        if r["status"] != "present":
            r |= {"check_in": None, "check_out": None, "late": False, "left_early": False}
        elif r["check_in"] and r["check_out"] and r["check_out"] <= r["check_in"] and r["check_in"] < "18:00":
            raise ApiError(f"{emp['full_name']}: departure must be after arrival.", 422)
        old = db.one("select status, check_in, check_out, late, left_early, note from attendance where employee_id = %s and day = %s", [emp["id"], day])
        vals = {k: v for k, v in r.items() if k != "employee_id"}
        db.run("""insert into attendance(employee_id, day, status, check_in, check_out, late, left_early, note, recorded_by) values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                  on conflict (employee_id, day) do update set status = excluded.status, check_in = excluded.check_in, check_out = excluded.check_out,
                  late = excluded.late, left_early = excluded.left_early, note = excluded.note, recorded_by = excluded.recorded_by, absence_id = null, updated_at = now()""",
               [emp["id"], day, *vals.values(), g.user["id"]])
        audit("record_attendance", "attendance", emp["id"], f"{emp['full_name']}, {day}", old or {}, vals)
        if r["status"] == "absent" and (not old or old["status"] != "absent"):
            notify("absence", f"{emp['full_name']} marked absent", f"{day:%d %b %Y}", "/staff/absences", permission="hr.manage", dedupe=f"absent:{emp['id']}:{day}")
    return day_sheet_json(day)

def day_sheet_json(day):
    return jsonify(ok=True, day=day)

@bp.get("/history")
@require("hr.manage")
def history():
    a, where, params = request.args, [], []
    for k, col in (("employee_id", "a.employee_id::text"), ("department", "e.department"), ("status", "a.status")):
        if a.get(k):
            where.append(f"{col} = %s"); params.append(a[k])
    if a.get("late") == "1":
        where.append("a.late")
    for k, op in (("from", ">="), ("to", "<=")):
        if arg_date(k):
            where.append(f"a.day {op} %s"); params.append(arg_date(k))
    return jsonify(paged(f"a.id, a.day, a.status, a.check_in, a.check_out, a.late, a.left_early, a.note, e.full_name, e.code, e.department, (a.status = 'absent' and {JUSTIFIED}) justified",
                         "attendance a join employees e on e.id = a.employee_id", where, params, "a.day desc, e.full_name", 25))

def month_range(value):
    try:
        start = date.fromisoformat((value or db.today().isoformat())[:7] + "-01")
    except ValueError:
        raise ApiError("Invalid month.")
    return start, (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)

def stats(start, end, department=None, employee=None):
    return db.q(f"""select e.id, e.code, e.full_name, e.position, e.department,
        count(a.id)::int working_days, count(*) filter (where a.status = 'present')::int present, count(*) filter (where a.status = 'absent')::int absent,
        count(*) filter (where a.status = 'absent' and {JUSTIFIED})::int justified, count(*) filter (where a.status = 'absent' and not {JUSTIFIED})::int unjustified,
        count(*) filter (where a.late)::int late, count(*) filter (where a.left_early)::int left_early, count(*) filter (where a.status = 'leave')::int leave_days,
        round(100.0 * count(*) filter (where a.status = 'present') / nullif(count(*) filter (where a.status in ('present','absent')), 0), 1) rate
        from employees e left join attendance a on a.employee_id = e.id and a.day between %s and %s
        where (e.status <> 'inactive' or a.id is not null) and (%s::text is null or e.department = %s) and (%s::text is null or e.id::text = %s)
        group by e.id order by e.full_name""", [start, end, department, department, employee, employee])

@bp.get("/stats")
@require("hr.manage")
def monthly():
    start, end = month_range(request.args.get("month"))
    dep = request.args.get("department") or None
    if dep and dep not in DEPARTMENTS:
        raise ApiError("Unknown department.")
    return jsonify(start=start, end=end, rows=stats(start, end, dep), days=db.q("""select a.day, count(*) filter (where a.status='present')::int present,
        count(*) filter (where a.status='absent')::int absent, count(*) filter (where a.status='leave')::int leave from attendance a join employees e on e.id = a.employee_id
        where a.day between %s and %s and (%s::text is null or e.department = %s) group by 1 order by 1""", [start, end, dep, dep]))

# ---------- absences ----------
ABS = {"employee_id": {"type": "uuid", "required": True}, "type": {"type": "enum", "options": list(TYPES), "required": True}, "start_date": {"type": "date", "required": True},
       "return_date": {"type": "date", "required": True}, "reason": {"type": "text", "max": 1000}, "notes": {"type": "text", "max": 2000}, "document_deadline": {"type": "date"}}

def check_dates(d):
    if d["return_date"] <= d["start_date"]:
        raise ApiError("The return date must be after the start date.", 422, {"return_date": "Must be after the start date."})
    if (d["return_date"] - d["start_date"]).days > 366:
        raise ApiError("The absence is too long.", 422)

def get_absence(id_, lock=False):
    r = db.one("select x.*, e.full_name from absence_records x join employees e on e.id = x.employee_id where x.id = %s" + (" for update of x" if lock else ""), [id_]) if is_uuid(id_) else None
    if not r:
        raise ApiError("Absence record not found.", 404)
    return r

@bp.get("/absences")
@require("hr.manage")
def absences():
    a, where, params = request.args, [], []
    for k, col in (("employee_id", "x.employee_id::text"), ("department", "e.department"), ("approval", "x.approval"), ("type", "x.type")):
        if a.get(k):
            where.append(f"{col} = %s"); params.append(a[k])
    if a.get("q"):
        where.append("e.full_name ilike %s"); params.append(f"%{a['q']}%")
    return jsonify(paged("""x.*, e.full_name, e.code, e.department, u.full_name decided_by_name, (x.return_date - x.start_date) days,
        (select count(*)::int from employee_documents d where d.absence_id = x.id) documents""",
        "absence_records x join employees e on e.id = x.employee_id left join users u on u.id = x.decided_by", where, params, "x.start_date desc, x.created_at desc"))

@bp.post("/absences")
@require("hr.manage")
def create_absence():
    d = clean(body(), ABS)
    check_dates(d)
    e = db.one("select full_name from employees where id = %s", [d["employee_id"]])
    if not e:
        raise ApiError("Employee not found.", 404)
    r = db.insert("absence_records", d | {"created_by": g.user["id"]})
    audit("create", "absence_records", r["id"], e["full_name"], after={k: d[k] for k in ("type", "start_date", "return_date")})
    notify("absence", f"Absence to review: {e['full_name']}", f"{d['start_date']:%d %b} to {d['return_date']:%d %b}", "/staff/absences", permission="hr.manage", dedupe=f"absence:{r['id']}")
    return jsonify(r), 201

@bp.patch("/absences/<id_>")
@require("hr.manage")
def edit_absence(id_):
    old = get_absence(id_, True)
    d = clean(body(), {k: v for k, v in ABS.items() if k != "employee_id"}, partial=True)
    check_dates(old | d)
    # Changing the dates or type of a decided absence reopens it: approval only covers what was approved.
    if old["approval"] != "pending" and any(k in d and d[k] != old[k] for k in ("type", "start_date", "return_date")):
        d |= {"approval": "pending", "justified": False, "decided_by": None, "decided_at": None}
        release_attendance(id_)
    row = db.update("absence_records", id_, d)
    audit("update", "absence_records", id_, old["full_name"], old, {k: row[k] for k in d if k not in ("reason", "notes")})
    return jsonify(row)

def release_attendance(id_):
    db.run("delete from attendance where absence_id = %s", [id_])

@bp.post("/absences/<id_>/decision")
@require("hr.manage")
def decide(id_):
    old = get_absence(id_, True)
    d = clean(body(), {"approval": {"type": "enum", "options": ["approved", "rejected"], "required": True}, "justified": {"type": "bool", "default": False}})
    if d["approval"] == "rejected":
        d["justified"] = False
    row = db.update("absence_records", id_, d | {"decided_by": g.user["id"]})
    db.run("update absence_records set decided_at = now() where id = %s", [id_])
    release_attendance(id_)
    if d["approval"] == "approved":
        # Planned leave counts as leave; other absences stay absences. Existing records are never overwritten.
        status = "leave" if row["type"] in ("annual_leave", "family", "unpaid_leave") else "absent"
        db.run("""insert into attendance(employee_id, day, status, absence_id, recorded_by)
                  select %s, d::date, %s, %s, %s from generate_series(%s::date, %s::date - 1, interval '1 day') d
                  where extract(isodow from d) < 7 on conflict (employee_id, day) do nothing""",
               [row["employee_id"], status, id_, g.user["id"], row["start_date"], row["return_date"]])
    audit("decide_absence", "absence_records", id_, old["full_name"], old, d)
    return jsonify(row)

# ---------- documents: private, permission-gated, every view is logged ----------

@bp.get("/documents")
@require("hr.documents")
def documents():
    a = request.args
    return jsonify(rows=db.q("""select d.id, d.type, d.expires_on, d.notes, d.created_at, d.file_id, d.absence_id, d.employee_id, f.original_name, f.mime, f.size, e.full_name, u.full_name uploaded_by
        from employee_documents d join files f on f.id = d.file_id join employees e on e.id = d.employee_id left join users u on u.id = d.uploaded_by
        where (%s::text is null or d.employee_id::text = %s) and (%s::text is null or d.absence_id::text = %s) order by d.created_at desc limit 200""",
        [a.get("employee_id"), a.get("employee_id"), a.get("absence_id"), a.get("absence_id")]))

@bp.post("/documents")
@require("hr.documents")
def add_document():
    d = clean(request.form.to_dict(), {"employee_id": {"type": "uuid", "required": True}, "absence_id": {"type": "uuid"}, "expires_on": {"type": "date"}, "notes": {"type": "str", "max": 500},
              "type": {"type": "enum", "options": ["medical_certificate", "doctor_document", "administrative", "other"], "required": True}})
    e = db.one("select full_name from employees where id = %s", [d["employee_id"]])
    if not e or (d["absence_id"] and not db.one("select 1 from absence_records where id = %s and employee_id = %s", [d["absence_id"], d["employee_id"]])):
        raise ApiError("Employee or absence record not found.", 404)
    f = storage.save_upload("employee_document", request.files.get("file"))
    row = db.insert("employee_documents", d | {"file_id": f["id"], "uploaded_by": g.user["id"]})
    audit("upload_document", "employee_document", row["id"], e["full_name"], after={"type": d["type"], "expires_on": d["expires_on"]})
    return jsonify(row), 201

@bp.delete("/documents/<id_>")
@require("hr.documents")
def delete_document(id_):
    d = db.one("select d.*, e.full_name from employee_documents d join employees e on e.id = d.employee_id where d.id = %s", [id_]) if is_uuid(id_) else None
    if not d:
        raise ApiError("Document not found.", 404)
    storage.delete_file(d["file_id"])   # cascades to the document row
    audit("delete_document", "employee_document", id_, d["full_name"], before={"type": d["type"]})
    return jsonify(ok=True)
