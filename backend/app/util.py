import re
import uuid
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from flask import g, request
from flask.json.provider import DefaultJSONProvider
from . import db

class ApiError(Exception):
    def __init__(self, message, status=400, fields=None, **extra):
        super().__init__(message)
        self.message, self.status, self.fields, self.extra = message, status, fields, extra

class Json(DefaultJSONProvider):
    sort_keys = False
    @staticmethod
    def default(o):
        return to_plain(o)

def to_plain(o):
    if isinstance(o, dict):
        return {k: to_plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [to_plain(v) for v in o]
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, time):
        return o.strftime("%H:%M")
    if isinstance(o, uuid.UUID):
        return str(o)
    return o

def money(v):
    return Decimal(str(v)).quantize(Decimal("0.01"), ROUND_HALF_UP)

def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Invalid request body.")
    return data

EMAIL_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]{2,}$")

def is_uuid(v):
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False

def parse(value, spec):
    """Validate one value. spec = {type, required, max, min, options}. Raises ValueError with a readable message."""
    t = spec["type"]
    if isinstance(value, str) and t != "password":
        value = value.strip()
    if value is None or value == "":
        if spec.get("required"):
            raise ValueError("This field is required.")
        return spec.get("empty", "" if t in ("str", "text") and spec.get("notnull") else None)
    if t in ("str", "text", "password"):
        if not isinstance(value, str):
            raise ValueError("Must be text.")
        limit = spec.get("max", 5000 if t == "text" else 200)
        if len(value) > limit:
            raise ValueError(f"Must be at most {limit} characters.")
        if len(value) < spec.get("min", 0):
            raise ValueError(f"Must be at least {spec['min']} characters.")
        if spec.get("pattern") and not re.fullmatch(spec["pattern"], value):
            raise ValueError(spec.get("hint", "Invalid format."))
        return value
    if t == "email":
        if not isinstance(value, str) or len(value) > 200 or not EMAIL_RE.match(value):
            raise ValueError("Enter a valid email address.")
        return value.lower()
    if t == "int":
        try:
            if isinstance(value, (bool, float)) and value != int(value):
                raise ValueError
            value = int(value)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Must be a whole number.")
    elif t == "num":
        try:
            value = money(value)
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError("Must be a number.")
        if not value.is_finite() or abs(value) > 9_999_999:
            raise ValueError("Number out of range.")
    elif t == "bool":
        return value in (True, "true", 1, "1")
    elif t == "date":
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            raise ValueError("Enter a valid date.")
    elif t == "time":
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d(:\d\d)?", str(value)):
            raise ValueError("Enter a valid time (HH:MM).")
        return str(value)[:5]
    elif t == "uuid":
        if not is_uuid(value):
            raise ValueError("Invalid selection.")
        return str(value)
    elif t == "enum":
        if value not in spec["options"]:
            raise ValueError("Choose one of the listed options.")
        return value
    elif t == "list":
        if not isinstance(value, list) or len(value) > 50:
            raise ValueError("Must be a list.")
        kind = spec.get("of", str)
        if not all(isinstance(v, kind) for v in value):
            raise ValueError("Invalid list.")
        return [v.strip()[:500] if isinstance(v, str) else v for v in value if v != ""]
    elif t == "json":
        if not isinstance(value, dict) or len(str(value)) > 60000:
            raise ValueError("Invalid data.")
        return value
    if spec.get("min") is not None and value < spec["min"]:
        raise ValueError(f"Must be at least {spec['min']}.")
    if spec.get("max") is not None and value > spec["max"]:
        raise ValueError(f"Must be at most {spec['max']}.")
    return value

def clean(data, fields, partial=False):
    out, errors = {}, {}
    for name, spec in fields.items():
        if partial and name not in data:
            continue
        if name not in data and "default" in spec:
            out[name] = spec["default"]
            continue
        try:
            v = parse(data.get(name), spec)
            if v is None and "default" in spec:
                v = spec["default"]
            out[name] = v
        except ValueError as e:
            errors[name] = str(e)
    if errors:
        first = next(iter(errors.items()))
        raise ApiError(f"{first[0].replace('_', ' ').capitalize()}: {first[1]}", 422, errors)
    return out

def paging(default=20):
    page = max(1, request.args.get("page", 1, int) or 1)
    size = min(200, max(1, request.args.get("size", default, int) or default))
    return page, size

def paged(select, frm, where, params, order, default=20):
    page, size = paging(default)
    w = (" where " + " and ".join(where)) if where else ""
    total = db.val(f"select count(*) from {frm}{w}", params)
    rows = db.q(f"select {select} from {frm}{w} order by {order} limit %s offset %s", [*params, size, (page - 1) * size])
    return {"rows": rows, "total": total, "page": page, "size": size}

def like(s):
    return "%" + s.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"

def arg_date(name, default=None):
    v = request.args.get(name)
    if not v:
        return default
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise ApiError(f"Invalid date: {name}")

HIDDEN = {"password_hash", "i18n", "created_at", "updated_at"}

def audit(action, entity, row_id=None, label=None, before=None, after=None, actor=None):
    """Append to the activity log. With both before and after, only changed fields are kept."""
    u = g.get("user")
    if before is not None and after is not None:
        b, a = to_plain(before), to_plain(after)
        keys = [k for k in a if k not in HIDDEN and b.get(k) != a.get(k)]
        before, after = {k: b.get(k) for k in keys}, {k: a[k] for k in keys}
        if not keys:
            return
    else:
        strip = lambda d: {k: v for k, v in to_plain(d).items() if k not in HIDDEN} if d else None
        before, after = strip(before), strip(after)
    db.insert("audit_logs", {
        "user_id": u["id"] if u else None,
        "user_label": actor or (f"{u['full_name']} ({u['email']})" if u else "System"),
        "role": u["role"] if u else ("guest" if actor else "system"),
        "action": action, "entity": entity, "entity_id": str(row_id) if row_id else None,
        "entity_label": label, "before": before, "after": after})

def notify(type_, title, body_="", link=None, user_id=None, permission=None, dedupe=None):
    db.run("""insert into notifications(user_id, permission, type, title, body, link, dedupe_key)
              values (%s,%s,%s,%s,%s,%s,%s) on conflict (dedupe_key) do nothing""",
           [user_id, permission, type_, title, body_, link, dedupe])
