"""Private file storage in the database, so uploads survive restarts on hosts without a permanent disk.
Files are only ever served through permission-checked routes, never by direct URL."""
import io
import uuid
from flask import Blueprint, Response, g, jsonify, request
from PIL import Image
from . import config, db
from .auth import can, require
from .util import ApiError, audit, is_uuid

bp = Blueprint("files", __name__, url_prefix="/api/files")
EXT = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
UPLOAD_PERM = {"public_image": ("rooms.manage", "promotions.manage"), "employee_photo": ("hr.manage",),
               "employee_document": ("hr.documents",), "expense_document": ("finance.view",)}
VIEW_PERM = {"employee_photo": "hr.manage", "employee_document": "hr.documents", "expense_document": "finance.view"}

def sniff(data):
    """Decide the type from the content itself; the client's filename and MIME type are not trusted."""
    if data[:5] == b"%PDF-":
        return "application/pdf"
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
            return {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(im.format)
    except Exception:
        return None

def save_upload(kind, upload):
    if not upload:
        raise ApiError("Choose a file to upload.", 422)
    data = upload.read(config.MAX_UPLOAD + 1)
    if len(data) > config.MAX_UPLOAD:
        raise ApiError("The file is larger than 8 MB.", 413)
    mime = sniff(data)
    images_only = kind in ("public_image", "employee_photo")
    if not mime or (images_only and mime == "application/pdf"):
        raise ApiError("Only JPG, PNG or WebP images are accepted." if images_only else "Only PDF, JPG, PNG or WebP files are accepted.", 415)
    path = f"{kind}/{uuid.uuid4().hex}.{EXT[mime]}"
    row = db.insert("files", {"kind": kind, "path": path, "mime": mime, "size": len(data),
                              "original_name": (upload.filename or "file")[-150:], "uploaded_by": g.user["id"]})
    db.run("insert into file_data(file_id, data) values (%s, %s)", [row["id"], data])
    return row

def delete_file(file_id):
    db.run("delete from files where id = %s", [file_id])   # the content goes with it

@bp.post("")
@require()
def upload():
    kind = request.form.get("kind")
    if kind not in UPLOAD_PERM or kind == "employee_document":
        raise ApiError("Unknown file type.")
    if not any(map(can, UPLOAD_PERM[kind])):
        raise ApiError("You do not have permission for this action.", 403)
    f = save_upload(kind, request.files.get("file"))
    return jsonify(id=f["id"], url=f"/api/files/{f['id']}", name=f["original_name"]), 201

@bp.get("/<fid>")
def serve(fid):
    f = db.one("select * from files where id = %s", [fid]) if is_uuid(fid) else None
    if not f:
        raise ApiError("File not found.", 404)
    public = f["kind"] == "public_image"
    if not public and not can(VIEW_PERM[f["kind"]]):
        raise ApiError("File not found.", 404)
    if f["kind"] == "employee_document":
        audit("view_document", "employee_document", f["id"], f["original_name"])
    data = db.val("select data from file_data where file_id = %s", [fid])
    if data is None:
        raise ApiError("File not found.", 404)
    r = Response(bytes(data), mimetype=f["mime"])
    r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if public else "private, no-store"
    disp = "attachment" if request.args.get("download") else "inline"
    r.headers.set("Content-Disposition", disp, filename=f["original_name"])
    return r
