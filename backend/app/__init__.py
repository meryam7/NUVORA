import logging
from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from . import admin, auth, catalog, config, db, finance, hr, public, reports, reservations, storage
from .util import ApiError, Json

DIST = config.ROOT / "frontend" / "dist"

def create_app():
    app = Flask(__name__, static_folder=None)
    app.json = Json(app)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD + 512 * 1024
    if config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    if config.CLIENT_IP_HEADER:
        inner, key = app.wsgi_app, "HTTP_" + config.CLIENT_IP_HEADER.upper().replace("-", "_")
        def client_ip(environ, start_response):
            if environ.get(key):
                environ["REMOTE_ADDR"] = environ[key].strip()
            return inner(environ, start_response)
        app.wsgi_app = client_ip
    for b in (auth.bp, public.bp, reservations.bp, catalog.bp, hr.bp, finance.bp, reports.bp, admin.bp, admin.reviews_bp, storage.bp):
        app.register_blueprint(b)

    @app.before_request
    def before():
        g.user = None
        if not request.path.startswith("/api/"):
            return
        # Browsers cannot send this header cross-site without a CORS preflight, which is never granted.
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "nuvora":
            raise ApiError("Request blocked.", 403)
        auth.load_user()

    @app.after_request
    def after(resp):
        db.finish(resp.status_code < 400)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
                                                   "object-src 'none'; frame-src 'self' blob:; base-uri 'self'; frame-ancestors 'self'")
        if config.COOKIE_SECURE:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path.startswith("/api/") and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.teardown_request
    def teardown(_):
        db.finish(False)   # no-op unless the request died before after_request

    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify(error=e.message, fields=e.fields, **e.extra), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        return jsonify(error="The file is larger than 8 MB." if e.code == 413 else e.description), e.code

    @app.errorhandler(Exception)
    def crash(e):
        logging.exception("Unhandled error on %s %s", request.method, request.path)
        return jsonify(error="Something went wrong on our side. Please try again."), 500

    @app.get("/api/live")
    def alive():   # for the host's frequent checks: no query, so the database can sleep when idle
        return jsonify(ok=True)

    @app.get("/api/health")
    def health():
        db.val("select 1")
        return jsonify(ok=True)

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def spa(path):
        if path.startswith("api/"):
            return jsonify(error="Not found."), 404
        if path and (DIST / path).is_file():
            r = send_from_directory(DIST, path)
            if path.startswith("assets/"):
                r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return r
        if not (DIST / "index.html").is_file():
            return "The website is not built yet. Run: npm run build", 503
        return send_from_directory(DIST, "index.html", max_age=0)
    return app
