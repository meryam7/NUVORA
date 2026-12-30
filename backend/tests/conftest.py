import os
import sys
from pathlib import Path

# Tests wipe their database, so they only ever touch one whose name ends in _test.
URL = os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:54329/nuvora_test")
assert URL.split("?")[0].endswith("_test"), "Refusing to run tests on a database not named *_test"
os.environ.update(EMAIL_ENABLED="false", BREVO_API_KEY="", SECRET_KEY="test")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import manage
from app import auth, config, create_app, db, seed

class Client:
    def __init__(self, app):
        self.c = app.test_client()
    def req(self, method, url, status=None, **kw):
        kw.setdefault("headers", {}).setdefault("X-Requested-With", "nuvora")
        r = self.c.open(url, method=method, **kw)
        if status:
            assert r.status_code == status, (r.status_code, r.get_data(as_text=True)[:500])
        return r.get_json() if r.is_json else r
    def get(self, u, status=200, **k): return self.req("GET", u, status, **k)
    def post(self, u, json=None, status=200, **k): return self.req("POST", u, status, **({"json": json or {}} if "data" not in k else {}), **k)
    def patch(self, u, json, status=200): return self.req("PATCH", u, status, json=json)
    def put(self, u, json, status=200): return self.req("PUT", u, status, json=json)
    def delete(self, u, status=200): return self.req("DELETE", u, status)
    def login(self, role):
        self.post("/api/auth/login", {"email": f"{role}@nuvora.example", "password": f"Nuvora-{role.capitalize()}-2026", "portal": role})
        return self

@pytest.fixture(scope="session")
def app():
    c = db.connect()
    db.execute(c, "drop schema public cascade; create schema public"); c.commit(); c.close()
    manage.migrate(); manage.with_app(seed.run)
    # Keep price tests independent of the date they run on: only the weekend rule stays.
    manage.with_app(lambda: db.run("delete from seasonal_rates where kind <> 'weekend'"))
    return create_app()

@pytest.fixture(autouse=True)
def no_limits():
    auth._hits.clear()

@pytest.fixture
def anon(app): return Client(app)
@pytest.fixture
def client(app): return Client(app).login("client")
@pytest.fixture
def manager(app): return Client(app).login("manager")
@pytest.fixture
def admin(app): return Client(app).login("admin")
@pytest.fixture(scope="session")
def site(app): return Client(app).get("/api/public/site")
