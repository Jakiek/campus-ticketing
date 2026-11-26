"""
Local tests for ticket-service (no AWS needed).
Run from ticket-service/:  pip install fastapi uvicorn httpx && python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(TMP, "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402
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

    def test_update_rules(self):
        tid = self.client.post("/tickets", json=SAMPLE).json()["ticketId"]
        self.assertEqual(self.client.put(f"/tickets/{tid}", json={}).status_code, 400)
        self.assertEqual(self.client.put(f"/tickets/{tid}", json={"status": "DONE"}).status_code, 422)

    def test_missing_ticket_404(self):
        self.assertEqual(self.client.get("/tickets/99999").status_code, 404)
        self.assertEqual(self.client.put("/tickets/99999", json={"status": "CLOSED"}).status_code, 404)
        self.assertEqual(self.client.delete("/tickets/99999").status_code, 404)


if __name__ == "__main__":
    unittest.main()
