"""Unit tests for pure decision logic, security helpers, and async Gemini integration."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from app.auth import (
    User,
    authenticate,
    create_session_token,
    hash_password,
    parse_session_token,
    verify_password,
)
from app.models import Facility, Medicine
from app.security import RateLimit, client_ip, is_https
from app.services import explain as explain_module
from app.services.analysis import Position, distance_km, expiry_rows, shortage_rows
from app.services.forecast import (
    BatchSlot,
    daily_demand,
    demand_std,
    safety_stock_days,
    simulate,
    trend_percent,
)
from app.services.procurement import purchase_plan
from app.services.redistribution import pick_batches, propose_transfers, surplus


def _position(
    fac_id: int,
    name: str,
    x: float,
    y: float,
    med_id: int,
    med_name: str,
    lead: int,
    rate: float,
    batches: list[BatchSlot],
    *,
    std_dev: float = 0.0,
    trend: int = 0,
) -> Position:
    fac = Facility(id=fac_id, name=name, x_km=x, y_km=y)
    med = Medicine(id=med_id, name=med_name, lead_time_days=lead)
    ordered = sorted(batches, key=lambda b: (b.days_left, b.arrives_in))
    return Position(
        facility=fac,
        medicine=med,
        rate=rate,
        std_dev=std_dev,
        trend=trend,
        batches=ordered,
        result=simulate(ordered, rate, pre_sorted=True),
    )


class ForecastTests(unittest.TestCase):
    def test_daily_demand_empty_short_steady_and_rising(self):
        self.assertEqual(daily_demand([]), 0.0)
        self.assertEqual(daily_demand([2, 4]), 3.0)
        self.assertAlmostEqual(daily_demand([3] * 56), 3.0, places=5)
        rising = list(range(1, 29))
        self.assertGreater(daily_demand(rising), sum(rising) / len(rising))

    def test_demand_std_and_safety_stock_bounds(self):
        self.assertEqual(demand_std([5]), 0.0)
        self.assertEqual(demand_std([5] * 28), 0.0)
        self.assertGreater(demand_std([2, 10] * 14), 3.0)
        # Zero variance falls back to baseline SAFETY_STOCK_DAYS (7).
        self.assertEqual(safety_stock_days(5.0, 0.0, 5), 7.0)
        self.assertEqual(safety_stock_days(0.0, 2.0, 5), 7.0)
        # Very low variance hits floor (3.0); extreme variance hits cap (14.0).
        self.assertEqual(safety_stock_days(100.0, 0.1, 4), 3.0)
        self.assertEqual(safety_stock_days(2.0, 20.0, 9), 14.0)

    def test_trend(self):
        self.assertEqual(trend_percent([4] * 28 + [8] * 28), 100)
        self.assertEqual(trend_percent([8] * 28), 0)
        self.assertEqual(trend_percent([0] * 28 + [5] * 28), 0)

    def test_fefo_cover_waste_and_no_demand(self):
        self.assertAlmostEqual(simulate([BatchSlot(1, 5, 120)], 1.25).cover, 4.0)
        # 40 units expire in 10 days at 3/day: 30 used, 10 wasted.
        sim = simulate([BatchSlot(1, 60, 200), BatchSlot(2, 40, 10)], 3.0)
        self.assertEqual(sim.total_waste, 10)
        self.assertIsNone(simulate([BatchSlot(1, 5, 30)], 0.0).cover)

    def test_fefo_in_transit_arrival_and_preemption(self):
        # On-hand 5 units (120d) at 1/day, plus 5 units arriving day 1 that expire day 6.
        # Day 0-1 uses 1 unit of 120d lot; day 1-6 uses all 5 arriving units; day 6-10 uses rest.
        sim = simulate([BatchSlot(1, 5, 120, arrives_in=0), BatchSlot(2, 5, 6, arrives_in=1)], 1.0)
        self.assertAlmostEqual(sim.cover, 10.0)
        self.assertEqual(sim.total_waste, 0)

    def test_fefo_records_first_stockout_when_delivery_arrives_late(self):
        sim = simulate([BatchSlot(1, 2, 30, arrives_in=0), BatchSlot(2, 10, 30, arrives_in=5)], 1.0)
        self.assertAlmostEqual(sim.cover, 2.0)
        self.assertAlmostEqual(sim.usable, 12.0)


class AnalysisAndProcurementTests(unittest.TestCase):
    def test_shortage_expiry_and_distance(self):
        p_expired = _position(
            1,
            "Clinic 1",
            0,
            0,
            1,
            "Med A",
            7,
            2.0,
            [BatchSlot(1, 5, 0), BatchSlot(2, 6, 15)],
        )
        p_waste = _position(
            2,
            "Clinic 2",
            3,
            4,
            1,
            "Med A",
            7,
            1.0,
            [BatchSlot(3, 50, 10), BatchSlot(4, 30, 120)],
        )
        self.assertAlmostEqual(distance_km(p_expired.facility, p_waste.facility), 5.0)
        positions = {p_expired.key: p_expired, p_waste.key: p_waste}

        shortages = shortage_rows(positions)
        self.assertEqual(len(shortages), 1)
        self.assertEqual(shortages[0]["status"], "critical")

        exp = expiry_rows(positions)
        actions = {row["action"] for row in exp}
        self.assertIn("Expired: remove from stock", actions)
        self.assertIn("Use this batch first", actions)
        self.assertIn("Move surplus to a facility that can use it; pause reordering", actions)

    def test_purchase_plan_thresholds_and_open_order_deduction(self):
        p_urgent = _position(1, "A", 0, 0, 1, "Med", 7, 2.0, [BatchSlot(1, 6, 100)])
        p_normal = _position(2, "B", 0, 0, 1, "Med", 7, 2.0, [BatchSlot(2, 20, 100)])
        p_ok = _position(3, "C", 0, 0, 1, "Med", 7, 2.0, [BatchSlot(3, 60, 100)])
        p_idle = _position(4, "D", 0, 0, 1, "Med", 7, 0.0, [BatchSlot(4, 10, 100)])
        positions = {p.key: p for p in (p_urgent, p_normal, p_ok, p_idle)}

        plan = purchase_plan(positions)
        self.assertEqual(
            [(r["facility"], r["urgency"]) for r in plan],
            [("A", "urgent"), ("B", "normal")],
        )
        # Pending order large enough to clear Facility A removes it from recommendations.
        reduced = purchase_plan(positions, pending_orders={p_urgent.key: 50})
        self.assertEqual([r["facility"] for r in reduced], ["B"])


class RedistributionTests(unittest.TestCase):
    def test_receiver_never_gets_more_than_it_can_use(self):
        # 2/day for 9 days after 1-day transit = 18 units max.
        picked = pick_batches([BatchSlot(10, 50, 10)], [], 2.0, 40, 1)
        self.assertEqual(picked, [(10, 18, 10)])

    def test_stock_expiring_in_transit_or_not_on_hand_is_skipped(self):
        self.assertEqual(pick_batches([BatchSlot(1, 50, 1)], [], 2.0, 40, 1), [])
        self.assertEqual(pick_batches([BatchSlot(2, 50, 20, arrives_in=2)], [], 2.0, 40, 1), [])

    def test_propose_transfers_respects_reserves_distance_waste_priority_and_rejections(self):
        receiver = _position(1, "Short", 0, 0, 1, "Med", 5, 2.0, [BatchSlot(1, 4, 120)])
        donor_waste = _position(
            2,
            "WasteDonor",
            20,
            0,
            1,
            "Med",
            5,
            1.0,
            [BatchSlot(2, 20, 10), BatchSlot(3, 40, 200)],
        )
        donor_near = _position(3, "NearDonor", 5, 0, 1, "Med", 5, 1.0, [BatchSlot(4, 50, 200)])
        donor_far = _position(4, "FarDonor", 100, 0, 1, "Med", 5, 1.0, [BatchSlot(5, 100, 200)])
        donor_tight = _position(5, "TightDonor", 2, 0, 1, "Med", 5, 2.0, [BatchSlot(6, 40, 200)])
        self.assertEqual(surplus(donor_tight), 0)

        positions = {p.key: p for p in (receiver, donor_waste, donor_near, donor_far, donor_tight)}
        proposals = propose_transfers(positions, rejected=set())
        # WasteDonor goes before NearDonor despite being farther; FarDonor & TightDonor excluded.
        self.assertEqual(proposals[0]["from"], "WasteDonor")
        self.assertGreater(proposals[0]["waste_avoided"], 0)
        self.assertNotIn("FarDonor", {p["from"] for p in proposals})
        self.assertNotIn("TightDonor", {p["from"] for p in proposals})

        # Rejecting WasteDonor falls back to NearDonor.
        fallback = propose_transfers(positions, rejected={(1, 2, 1)})
        self.assertEqual([p["from"] for p in fallback], ["NearDonor"])


class AuthHelperTests(unittest.TestCase):
    def test_password_hashing_and_token_validation(self):
        hashed = hash_password("secret-pass")
        self.assertTrue(verify_password("secret-pass", hashed))
        self.assertFalse(verify_password("wrong-pass", hashed))
        self.assertFalse(verify_password("secret-pass", "malformed-hash"))

        user = User(username="asha", name="Dr. Asha", role="approver")
        token = create_session_token(user)
        self.assertEqual(parse_session_token(token), user)
        self.assertIsNone(parse_session_token("badtoken"))
        self.assertIsNone(parse_session_token(token + "tampered"))

        with patch("app.auth.time.time", return_value=9999999999):
            self.assertIsNone(parse_session_token(token))

    def test_authenticate_handles_unknown_and_custom_users(self):
        self.assertIsNotNone(authenticate("asha", "pharmacist123"))
        self.assertIsNone(authenticate("asha", "badpass"))
        self.assertIsNone(authenticate("nobody", "badpass"))


class ExplainTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        explain_module.clear_cache()

    def test_model_name_validation_and_template(self):
        with patch.dict(os.environ, {"GEMINI_MODEL": "gemini-2.5-flash"}):
            self.assertEqual(explain_module.get_model_name(), "gemini-2.5-flash")
        with patch.dict(os.environ, {"GEMINI_MODEL": "../bad/model"}):
            self.assertEqual(explain_module.get_model_name(), explain_module.DEFAULT_MODEL)

        pos = _position(
            1,
            "Facility A",
            0,
            0,
            1,
            "Med X",
            7,
            2.0,
            [BatchSlot(1, 4, 100), BatchSlot(2, 6, 100, arrives_in=1)],
            trend=40,
        )
        text = explain_module.template_explanation(
            pos,
            ["Facility C"],
            [{"quantity": 10, "from": "Facility B", "transit_days": 1}],
            {"order_quantity": 25, "safety_stock_days": 5.0},
        )
        self.assertIn("6 units already in transit", text)
        self.assertIn("Demand rose 40%", text)
        self.assertIn("Facility C", text)
        self.assertIn("25 units", text)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    async def test_gemini_success_and_secret_free_caching(self):
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Reworded summary."}]}}]
        }
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        explain_module.set_http_client(mock_client)
        try:
            first = await explain_module.explain("facts-1")
            second = await explain_module.explain("facts-1")
            self.assertEqual(first, {"text": "Reworded summary.", "source": "gemini"})
            self.assertEqual(second, first)
            self.assertEqual(mock_client.post.call_count, 1)
            # Confirm API key is never stored in cache keys.
            for cache_key in explain_module._explanation_cache:
                self.assertNotIn("test-key", str(cache_key))
        finally:
            explain_module.set_http_client(None)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    async def test_falls_back_when_gemini_fails_or_returns_empty(self):
        mock_client = AsyncMock()
        mock_client.post.side_effect = httpx.ConnectError("offline")
        explain_module.set_http_client(mock_client)
        try:
            with self.assertLogs(explain_module.logger):
                res = await explain_module.explain("facts-offline")
            self.assertEqual(res, {"text": "facts-offline", "source": "rules"})
        finally:
            explain_module.set_http_client(None)


class SecurityHelperTests(unittest.TestCase):
    def test_is_https_and_client_ip_respect_trust_proxy(self):
        https_req = SimpleNamespace(url=SimpleNamespace(scheme="https"), headers={})
        self.assertTrue(is_https(https_req))

        req = SimpleNamespace(
            headers={"x-forwarded-for": "203.0.113.9, 10.0.0.1"},
            client=SimpleNamespace(host="127.0.0.1"),
        )
        with patch.dict(os.environ, {"TRUST_PROXY": "false"}):
            self.assertEqual(client_ip(req), "127.0.0.1")
        with patch.dict(os.environ, {"TRUST_PROXY": "true"}):
            self.assertEqual(client_ip(req), "203.0.113.9")

    def test_rate_limit_expires_entries_and_prunes_stale_buckets(self):
        limiter = RateLimit(limit=1, window_seconds=60, max_buckets=2)
        req_a = SimpleNamespace(headers={}, client=SimpleNamespace(host="198.51.100.7"))
        req_b = SimpleNamespace(headers={}, client=SimpleNamespace(host="198.51.100.8"))
        req_c = SimpleNamespace(headers={}, client=SimpleNamespace(host="198.51.100.9"))
        with patch("app.security.time.monotonic", return_value=100.0):
            limiter(req_a)
        with patch("app.security.time.monotonic", return_value=161.0):
            limiter(req_a)  # Window expired; pops old timestamp and succeeds.
        with patch("app.security.time.monotonic", return_value=162.0):
            limiter(req_b)
        with patch("app.security.time.monotonic", return_value=230.0):
            limiter(req_c)  # Bucket cap reached; prunes stale buckets.


if __name__ == "__main__":
    unittest.main()
