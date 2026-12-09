"""
Local tests for ticket-service (no AWS needed).
Run from ticket-service/:  pip install -r requirements.txt httpx && python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["DB_HOST"] = ""
os.environ["DB_PATH"] = os.path.join(TMP, "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402
from app import db as database  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE = {
    "title": "AC ruang 2.3 tidak dingin",
    "description": "AC menyala tapi hanya keluar angin biasa sejak pagi.",
    "category": "AC",
    "location": "Gedung SGLC, Ruang 2.3",
    "reporterName": "Naufal Dzaky",
    "reporterEmail": "naufal@mail.ugm.ac.id",
    "priority": "HIGH",
}


class TestTicketService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = TestClient(app)
        cls.client = cls.ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertEqual(r.json()["database"], "sqlite")
        self.assertNotIn("db_tls_cipher", r.json())

    def test_health_degraded_returns_503(self):
        class Broken:
            def connect(self):
                raise RuntimeError("db down")

        original = app.state.engine
        app.state.engine = Broken()
        try:
            r = self.client.get("/health")
        finally:
            app.state.engine = original
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["status"], "degraded")
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_full_crud_flow(self):
        r = self.client.post("/tickets", json=SAMPLE)
        self.assertEqual(r.status_code, 201)
        t = r.json()
        self.assertEqual(t["status"], "OPEN")
        tid = t["ticketId"]

        r = self.client.get("/tickets")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(r.json()["count"], 1)

        r = self.client.get(f"/tickets/{tid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["title"], SAMPLE["title"])

        r = self.client.put(f"/tickets/{tid}", json={"status": "IN_PROGRESS", "assignee": "Pak Budi"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "IN_PROGRESS")
        self.assertEqual(r.json()["assignee"], "Pak Budi")

        r = self.client.get("/tickets", params={"status": "IN_PROGRESS"})
        self.assertTrue(all(i["status"] == "IN_PROGRESS" for i in r.json()["items"]))

        self.assertEqual(self.client.delete(f"/tickets/{tid}").status_code, 204)
        self.assertEqual(self.client.get(f"/tickets/{tid}").status_code, 404)

    def test_validation_errors(self):
        self.assertEqual(self.client.post("/tickets", json={"title": "x"}).status_code, 422)
        bad = {**SAMPLE, "category": "PLUMBING"}
        self.assertEqual(self.client.post("/tickets", json=bad).status_code, 422)
        bad = {**SAMPLE, "reporterEmail": "bukan-email"}
        self.assertEqual(self.client.post("/tickets", json=bad).status_code, 422)

    def test_more_validation_errors_422(self):
        cases = {
            "title too short": {**SAMPLE, "title": "ab"},
            "bad priority": {**SAMPLE, "priority": "URGENT"},
            "missing location": {k: v for k, v in SAMPLE.items() if k != "location"},
            "email without domain": {**SAMPLE, "reporterEmail": "a@b"},
        }
        for name, body in cases.items():
            with self.subTest(name):
                self.assertEqual(self.client.post("/tickets", json=body).status_code, 422)
        r = self.client.post("/tickets", content="{not json", headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.client.get("/tickets/abc").status_code, 422)
        self.assertEqual(self.client.get("/tickets", params={"status": "DONE"}).status_code, 422)

    def test_sql_injection_payload_is_stored_literally(self):
        payload = "x'); DROP TABLE tickets;--"
        r = self.client.post("/tickets", json={**SAMPLE, "title": payload})
        self.assertEqual(r.status_code, 201)
        tid = r.json()["ticketId"]
        self.assertEqual(self.client.get(f"/tickets/{tid}").json()["title"], payload)
        self.assertEqual(self.client.put(f"/tickets/{tid}", json={"description": "' OR 1=1 --"}).status_code, 200)
        self.assertEqual(self.client.get("/tickets").status_code, 200)  # table still exists
        self.assertEqual(self.client.delete(f"/tickets/{tid}").status_code, 204)

    def test_list_filters(self):
        a = self.client.post("/tickets", json={**SAMPLE, "category": "LISTRIK"}).json()["ticketId"]
        items = self.client.get("/tickets", params={"category": "LISTRIK"}).json()["items"]
        self.assertTrue(items and all(i["category"] == "LISTRIK" for i in items))
        self.client.delete(f"/tickets/{a}")

    def test_update_rules(self):
        tid = self.client.post("/tickets", json=SAMPLE).json()["ticketId"]
        self.assertEqual(self.client.put(f"/tickets/{tid}", json={}).status_code, 400)
        self.assertEqual(self.client.put(f"/tickets/{tid}", json={"status": "DONE"}).status_code, 422)

    def test_missing_ticket_404(self):
        self.assertEqual(self.client.get("/tickets/99999").status_code, 404)
        self.assertEqual(self.client.put("/tickets/99999", json={"status": "CLOSED"}).status_code, 404)
        self.assertEqual(self.client.delete("/tickets/99999").status_code, 404)


class TestConfig(unittest.TestCase):
    CA = os.path.join(TMP, "ca.pem")

    def setUp(self):
        open(self.CA, "w").write("not a real cert")

    def test_sqlite_when_no_host(self):
        self.assertEqual(database.backend_name({"DB_HOST": ""}), "sqlite")
        self.assertEqual(database.backend_name({}), "sqlite")

    def test_mysql_requires_password(self):
        env = {"DB_HOST": "db.example", "DB_PASSWORD": "", "DB_SSL_CA": self.CA}
        with self.assertRaisesRegex(database.ConfigError, "DB_PASSWORD"):
            database.build_engine(env)

    def test_mysql_requires_ca_file(self):
        env = {"DB_HOST": "db.example", "DB_PASSWORD": "pw"}
        with self.assertRaisesRegex(database.ConfigError, "DB_SSL_CA"):
            database.build_engine(env)
        env["DB_SSL_CA"] = os.path.join(TMP, "missing.pem")
        with self.assertRaisesRegex(database.ConfigError, "not found"):
            database.build_engine(env)

    def test_startup_fails_fast_without_ca(self):
        env = {"DB_HOST": "db.example", "DB_PASSWORD": "pw", "DB_SSL_CA": "/nonexistent/ca.pem"}
        with mock.patch.dict(os.environ, env):
            with self.assertRaises(database.ConfigError):
                with TestClient(app):
                    pass

    def test_mysql_url_escapes_special_chars_and_sets_tls(self):
        env = {"DB_HOST": "db.example", "DB_PORT": "3307", "DB_NAME": "n", "DB_USER": "u",
               "DB_PASSWORD": "p@ss:w/rd#1", "DB_SSL_CA": self.CA}
        engine = database.build_engine(env)
        self.assertEqual(engine.url.password, "p@ss:w/rd#1")
        self.assertEqual((engine.url.host, engine.url.port, engine.url.drivername),
                         ("db.example", 3307, "mysql+pymysql"))
        self.assertNotIn("p@ss", engine.url.render_as_string())  # password is masked
        engine.dispose()

    def test_init_db_retries_then_gives_up(self):
        env = {"DB_PATH": "/nonexistent-dir/x.db", "DB_CONNECT_RETRIES": "3", "DB_CONNECT_DELAY": "0"}
        sleeps = []
        with mock.patch.object(database, "build_engine") as be:
            be.return_value.connect.side_effect = RuntimeError("down")
            with self.assertRaises(RuntimeError):
                database.init_db(env, sleep=sleeps.append)
        self.assertEqual(be.return_value.connect.call_count, 3)
        self.assertEqual(len(sleeps), 2)


if __name__ == "__main__":
    unittest.main()
