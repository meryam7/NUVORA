"""NUVORA command line: migrate | seed-demo | purge-demo | create-admin | serve | start"""
import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import config

def migrate():
    from app import db
    c = db.connect()
    try:
        db.execute(c, "create table if not exists app_migrations (name text primary key, applied_at timestamptz default now())")
        db.execute(c, "alter table app_migrations enable row level security")
        done = {r["name"] for r in db.fetch(db.execute(c, "select name from app_migrations"))}
        for f in sorted((config.ROOT / "backend" / "migrations").glob("*.sql")):
            if f.name not in done:
                db.execute(c, f.read_text(encoding="utf8"))
                db.execute(c, "insert into app_migrations(name) values (%s)", [f.name])
                print("Applied", f.name)
        c.commit()
    finally:
        c.close()
    print("Database is up to date.")

def with_app(fn):
    from app import create_app, db
    with create_app().app_context():
        try:
            fn()
        except BaseException:
            db.finish(False)
            raise
        db.finish(True)

def create_admin(email, name):
    from werkzeug.security import generate_password_hash
    from app import db
    pw = getpass.getpass("Password (at least 12 characters): ")
    if len(pw) < 12 or pw != getpass.getpass("Repeat password: "):
        sys.exit("Passwords must match and have at least 12 characters.")
    db.insert("users", {"email": email.strip().lower(), "full_name": name, "role": "admin", "password_hash": generate_password_hash(pw)})
    print("Administrator created.")

def first_run():
    """Hosted start without a shell: add the catalogue and the first administrator if they are missing."""
    from werkzeug.security import generate_password_hash
    from app import db, seed
    if not db.val("select count(*) from room_categories") and not db.val("select count(*) from settings"):
        seed.run(demo=False)
    if db.val("select count(*) from users where role = 'admin'"):
        return
    email, pw = os.getenv("ADMIN_EMAIL", "").strip().lower(), os.getenv("ADMIN_PASSWORD", "")
    if "@" not in email or len(pw) < 12:
        sys.exit("Set ADMIN_EMAIL and ADMIN_PASSWORD (at least 12 characters) to create the first administrator.")
    db.insert("users", {"email": email, "full_name": os.getenv("ADMIN_NAME") or "Administrator", "role": "admin", "password_hash": generate_password_hash(pw)})
    print("Administrator created.")

def start():
    if not os.getenv("DATABASE_URL"):
        sys.exit("Set DATABASE_URL to your Neon connection string.")
    migrate(); with_app(first_run); serve()

def serve():
    from waitress import serve as run
    from app import create_app
    logging.basicConfig(level=logging.INFO)
    if not config.SECRET_KEY:
        logging.warning("SECRET_KEY is not set: guest booking links stop working whenever the server restarts.")
    print(f"NUVORA API on http://localhost:{config.PORT}")
    run(create_app(), host="0.0.0.0" if config.flag("LISTEN_ALL") else "127.0.0.1", port=config.PORT, threads=8,
        clear_untrusted_proxy_headers=not config.TRUST_PROXY)   # waitress would otherwise drop the proxy headers we rely on

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("migrate", "seed-demo", "purge-demo", "serve", "start"):
        sub.add_parser(n)
    a = sub.add_parser("create-admin"); a.add_argument("email"); a.add_argument("name")
    args = ap.parse_args()
    if args.cmd == "migrate": migrate()
    elif args.cmd == "serve": serve()
    elif args.cmd == "start": start()
    elif args.cmd == "create-admin": with_app(lambda: create_admin(args.email, args.name))
    else:
        from app import seed
        with_app(seed.run if args.cmd == "seed-demo" else seed.purge)
