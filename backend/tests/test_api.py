"""End-to-end API, RBAC, security, in-transit, PO, and concurrency tests."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.main import app
from app.routes.auth import login_limit
from app.routes.intelligence import dashboard_limit, explain_limit, reset_limit, write_limit
from app.routes.inventory import inventory_limit
from app.services.explain import clear_cache

CSRF = {"X-Requested-With": "fetch"}
RESET_HEADERS = CSRF | {"X-Demo-Reset-Token": "test-reset-token"}


class ApiTests(unittest.TestCase):
    def setUp(self):
        for limiter in (
            login_limit,
            dashboard_limit,
            explain_limit,
            write_limit,
            reset_limit,
            inventory_limit,
        ):
            limiter.clear()
        clear_cache()

        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        res = self.client.post("/api/demo/reset", headers=RESET_HEADERS)
        self.assertEqual(res.status_code, 200)

    def sign_in(self, username: str = "asha", password: str = "pharmacist123"):
        res = self.client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def proposal(self):
        transfers = self.client.get("/api/dashboard").json()["transfers"]
        return next(t for t in transfers if t["medicine"] == "Medicine X")

    def decision(self, **changes):
        p = self.proposal()
        body = {k: p[k] for k in ("medicine_id", "from_id", "to_id", "quantity")}
        return body | changes

    def stock_map(self):
        rows = self.client.get("/api/inventory").json()
        return {r["facility"]: r for r in rows if r["medicine"] == "Medicine X"}

    def test_health_and_security_headers(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
        response = self.client.get("/api/dashboard")
        self.assertIn("default-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["content-encoding"], "gzip")
        # HSTS header emitted when behind a trusted HTTPS proxy.
        os.environ["TRUST_PROXY"] = "true"
        try:
            https_res = self.client.get(
                "/api/health", headers={"X-Forwarded-Proto": "https"}
            )
            self.assertIn("max-age=31536000", https_res.headers["strict-transport-security"])
        finally:
            os.environ.pop("TRUST_PROXY", None)

    def test_demo_scenario_exposes_lots_without_internal_batch_ids(self):
        p = self.proposal()
        self.assertEqual((p["from"], p["to"]), ("Facility B", "Facility A"))
        self.assertGreaterEqual(p["quantity"], 12)
        self.assertEqual(p["waste_avoided"], 10)
        self.assertIn("lots", p)
        self.assertNotIn("batches", p)

    def test_rbac_csrf_and_session_lifecycle(self):
        # Unauthenticated call fails CSRF (403) or auth (401).
        body = self.decision()
        self.assertEqual(self.client.post("/api/transfers/approve", json=body).status_code, 403)
        self.assertEqual(
            self.client.post("/api/transfers/approve", json=body, headers=CSRF).status_code, 401
        )
        # Viewer cannot approve transfers or reset demo.
        self.sign_in("viewer", "viewer123")
        self.assertEqual(
            self.client.post("/api/transfers/approve", json=body, headers=CSRF).status_code, 403
        )
        self.assertEqual(self.client.post("/api/demo/reset", headers=CSRF).status_code, 403)
        # Bad login fails cleanly.
        bad_login = self.client.post(
            "/api/auth/login", json={"username": "asha", "password": "wrong"}
        )
        self.assertEqual(bad_login.status_code, 401)
        # Sign out clears session.
        self.assertEqual(self.client.post("/api/auth/logout", headers=CSRF).status_code, 200)
        self.assertFalse(self.client.get("/api/auth/me").json()["authenticated"])

    def test_approval_creates_in_transit_stock_and_receive_completes_delivery(self):
        self.sign_in("asha", "pharmacist123")
        body = self.decision(reason="Urgent ward cover")
        qty = body["quantity"]

        res = self.client.post("/api/transfers/approve", json=body, headers=CSRF)
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertEqual(payload["status"], "in_transit")
        self.assertIsNotNone(payload["arrival_date"])

        # Duplicate submission is rejected with 409.
        self.assertEqual(
            self.client.post("/api/transfers/approve", json=body, headers=CSRF).status_code, 409
        )

        # Inventory reflects on-hand vs in-transit accurately.
        inv = self.stock_map()
        self.assertEqual(inv["Facility A"]["on_hand"], 5)
        self.assertEqual(inv["Facility A"]["in_transit"], qty)
        self.assertEqual(inv["Facility B"]["on_hand"], 100 - qty)

        # History records server-verified approver name, date, and note.
        history = self.client.get("/api/dashboard").json()["history"]
        self.assertEqual(history[0]["decided_by"], "Dr. Asha Mehta")
        self.assertEqual(history[0]["reason"], "Urgent ward cover")
        self.assertIsNotNone(history[0]["decided_on"])

        # Mark transfer received moves stock to on-hand.
        recv = self.client.post(f"/api/transfers/{payload['id']}/receive", headers=CSRF)
        self.assertEqual(recv.status_code, 200)
        self.assertEqual(recv.json()["status"], "received")
        # Receiving a second time returns 409.
        self.assertEqual(
            self.client.post(f"/api/transfers/{payload['id']}/receive", headers=CSRF).status_code,
            409,
        )
        inv_after = self.stock_map()
        self.assertEqual(inv_after["Facility A"]["on_hand"], 5 + qty)
        self.assertEqual(inv_after["Facility A"]["in_transit"], 0)

    def test_rejection_leaves_stock_and_records_reason(self):
        self.sign_in("asha", "pharmacist123")
        res = self.client.post(
            "/api/transfers/reject",
            json=self.decision(reason="Route closed"),
            headers=CSRF,
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "rejected")
        self.assertEqual(self.stock_map()["Facility A"]["on_hand"], 5)

    def test_tampered_quantity_and_unknown_field_are_refused(self):
        self.sign_in("asha", "pharmacist123")
        self.assertEqual(
            self.client.post(
                "/api/transfers/approve", json=self.decision(quantity=99), headers=CSRF
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                "/api/transfers/approve", json=self.decision(admin=True), headers=CSRF
            ).status_code,
            422,
        )

    def test_closed_loop_purchase_order_clears_duplicate_recommendation(self):
        self.sign_in("asha", "pharmacist123")
        before = self.client.get("/api/dashboard").json()["procurement"]
        target = next(
            r for r in before if (r["facility"], r["medicine"]) == ("Facility A", "Medicine X")
        )
        order_body = {
            "facility_id": target["facility_id"],
            "medicine_id": target["medicine_id"],
            "quantity": target["order_quantity"],
        }
        res = self.client.post("/api/procurement/order", json=order_body, headers=CSRF)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ordered")
        # Placing the same order again returns 409 because open PO covers the gap.
        self.assertEqual(
            self.client.post("/api/procurement/order", json=order_body, headers=CSRF).status_code,
            409,
        )
        after = self.client.get("/api/dashboard").json()
        self.assertEqual(len(after["open_orders"]), 1)
        self.assertFalse(
            any(
                (r["facility"], r["medicine"]) == ("Facility A", "Medicine X")
                for r in after["procurement"]
            )
        )

    def test_explanation_and_404_and_per_ip_rate_limit(self):
        p = self.proposal()
        data = self.client.get(f"/api/explain/{p['to_id']}/{p['medicine_id']}").json()
        self.assertEqual(data["source"], "rules")
        self.assertIn("5 units on hand", data["text"])
        self.assertEqual(self.client.get("/api/explain/999/999").status_code, 404)

        # Per-IP rate limit blocks IP A after 30 calls without blocking IP B.
        os.environ["TRUST_PROXY"] = "true"
        try:
            explain_limit.clear()
            codes_a = [
                self.client.get(
                    f"/api/explain/{p['to_id']}/{p['medicine_id']}",
                    headers={"X-Forwarded-For": "10.0.0.1"},
                ).status_code
                for _ in range(31)
            ]
            self.assertEqual(codes_a[-1], 429)
            code_b = self.client.get(
                f"/api/explain/{p['to_id']}/{p['medicine_id']}",
                headers={"X-Forwarded-For": "10.0.0.2"},
            ).status_code
            self.assertEqual(code_b, 200)
        finally:
            os.environ.pop("TRUST_PROXY", None)

    def test_reset_requires_demo_mode_and_admin(self):
        self.sign_in("admin", "admin123")
        self.assertEqual(self.client.post("/api/demo/reset", headers=CSRF).status_code, 200)

        os.environ["DEMO_MODE"] = "false"
        try:
            self.assertEqual(self.client.post("/api/demo/reset", headers=CSRF).status_code, 403)
        finally:
            os.environ["DEMO_MODE"] = "true"

    def test_concurrent_double_approval_only_succeeds_once(self):
        self.sign_in("asha", "pharmacist123")
        body = self.decision()

        def submit():
            return self.client.post(
                "/api/transfers/approve", json=body, headers=CSRF
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: submit(), range(2)))
        self.assertEqual(codes, [200, 409])


if __name__ == "__main__":
    unittest.main()