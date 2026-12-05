"""End-to-end API tests on a temporary database (set up in tests/__init__.py)."""
import os
import unittest

from fastapi.testclient import TestClient

from app.main import app
from app.routes.intelligence import explain_limit, reset_limit


class ApiTests(unittest.TestCase):
    def setUp(self):
        explain_limit.calls.clear()
        reset_limit.calls.clear()
        self.client = TestClient(app)
        self.client.post("/api/demo/reset")

    def proposal(self):
        transfers = self.client.get("/api/dashboard").json()["transfers"]
        return next(t for t in transfers if t["medicine"] == "Medicine X")

    def decision(self, **changes):
        p = self.proposal()
        body = {k: p[k] for k in ("medicine_id", "from_id", "to_id", "quantity")}
        return body | {"decided_by": "Tester"} | changes

    def stock(self):
        rows = self.client.get("/api/inventory").json()
        return {r["facility"]: r["stock"] for r in rows if r["medicine"] == "Medicine X"}

    def test_demo_scenario_is_proposed(self):
        p = self.proposal()
        self.assertEqual((p["from"], p["to"], p["quantity"]), ("Facility B", "Facility A", 13))
        self.assertEqual(p["waste_avoided"], 10)

    def test_approval_moves_stock_once(self):
        body = self.decision()
        self.assertEqual(self.client.post("/api/transfers/approve", json=body).status_code, 200)
        self.assertEqual(self.client.post("/api/transfers/approve", json=body).status_code, 409)
        self.assertEqual((self.stock()["Facility A"], self.stock()["Facility B"]), (18, 87))

    def test_rejection_leaves_stock(self):
        self.client.post("/api/transfers/reject", json=self.decision())
        self.assertEqual(self.stock()["Facility A"], 5)

    def test_tampered_quantity_is_refused(self):
        response = self.client.post("/api/transfers/approve", json=self.decision(quantity=99))
        self.assertEqual(response.status_code, 409)

    def test_blank_approver_is_refused(self):
        response = self.client.post("/api/transfers/approve", json=self.decision(decided_by="   "))
        self.assertEqual(response.status_code, 422)

    def test_explanation_without_ai_key(self):
        p = self.proposal()
        data = self.client.get(f"/api/explain/{p['to_id']}/{p['medicine_id']}").json()
        self.assertEqual(data["source"], "rules")
        self.assertIn("5 units", data["text"])

    def test_reset_blocked_outside_demo_mode(self):
        os.environ["DEMO_MODE"] = "false"
        try:
            self.assertEqual(self.client.post("/api/demo/reset").status_code, 403)
        finally:
            os.environ["DEMO_MODE"] = "true"

    def test_security_headers_and_compression(self):
        response = self.client.get("/api/dashboard")
        self.assertIn("default-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["content-encoding"], "gzip")

    def test_unknown_field_is_refused(self):
        response = self.client.post("/api/transfers/approve", json=self.decision(admin=True))
        self.assertEqual(response.status_code, 422)

    def test_explanation_is_rate_limited(self):
        codes = [self.client.get("/api/explain/1/1").status_code for _ in range(31)]
        self.assertEqual(codes[-1], 429)

    def test_missing_shortage_is_404(self):
        self.assertEqual(self.client.get("/api/explain/999/999").status_code, 404)

    def test_purchase_plan_shrinks_after_transfer(self):
        def order():
            rows = self.client.get("/api/dashboard").json()["procurement"]
            return [r["order_quantity"] for r in rows
                    if (r["facility"], r["medicine"]) == ("Facility A", "Medicine X")]

        self.assertEqual(order(), [30])
        self.client.post("/api/transfers/approve", json=self.decision())
        self.assertEqual(order(), [])


if __name__ == "__main__":
    unittest.main()
