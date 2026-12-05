"""Unit tests for the pure decision logic."""
import os
import unittest
from unittest.mock import patch

from app.services import explain as explain_module
from app.services.forecast import daily_demand, simulate, trend_percent
from app.services.redistribution import pick_batches


class ForecastTests(unittest.TestCase):
    def test_daily_demand(self):
        self.assertEqual(daily_demand([1, 1, 1, 2] * 7), 1.25)
        self.assertEqual(daily_demand([]), 0)

    def test_trend(self):
        self.assertEqual(trend_percent([4] * 28 + [8] * 28), 100)
        self.assertEqual(trend_percent([8] * 28), 0)

    def test_days_of_cover(self):
        self.assertEqual(simulate([(5, 120)], 1.25).cover, 4)

    def test_expiry_waste(self):
        # 40 units expire in 10 days at 3 a day: 30 used, 10 wasted.
        self.assertEqual(simulate([(60, 200), (40, 10)], 3).total_waste, 10)

    def test_no_demand(self):
        self.assertIsNone(simulate([(5, 30)], 0).cover)


class TransferTests(unittest.TestCase):
    def test_receiver_never_gets_more_than_it_can_use(self):
        # 2 a day for 9 days after transit = 18 units at most.
        self.assertEqual(pick_batches([(50, 10)], [], 2, 40, 1), [(18, 10)])

    def test_stock_expiring_in_transit_is_skipped(self):
        self.assertEqual(pick_batches([(50, 1)], [], 2, 40, 1), [])


class ExplainTests(unittest.TestCase):
    def setUp(self):
        explain_module.ask_gemini.cache_clear()

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    def test_uses_gemini_when_it_answers(self):
        with patch.object(explain_module, "ask_gemini", return_value="Reworded"):
            self.assertEqual(explain_module.explain("facts"),
                             {"text": "Reworded", "source": "gemini"})

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    def test_falls_back_when_gemini_fails(self):
        with patch("urllib.request.urlopen", side_effect=OSError("offline")), \
                self.assertLogs(explain_module.logger):
            self.assertEqual(explain_module.explain("facts"),
                             {"text": "facts", "source": "rules"})


if __name__ == "__main__":
    unittest.main()
