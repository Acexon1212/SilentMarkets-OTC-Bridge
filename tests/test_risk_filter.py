import unittest

from silentmarkets_bridge.risk_filter import evaluate_signal_quality


def flat_candles(n=20):
    return [{"open": 100, "high": 100.2, "low": 99.8, "close": 100}
            for _ in range(n)]


class RiskFilterTests(unittest.TestCase):
    def test_rejects_stale_signal(self):
        result = evaluate_signal_quality(flat_candles(), decision="SETUP",
            direction="CALL", entry_price=100, invalidation=99,
            signal_age_seconds=31)
        self.assertEqual(result.decision, "REJECT")
        self.assertIn("signal is stale", result.rejection_reasons)

    def test_rejects_wrong_side_invalidation(self):
        result = evaluate_signal_quality(flat_candles(), decision="SETUP",
            direction="CALL", entry_price=100, invalidation=101,
            signal_age_seconds=1)
        self.assertEqual(result.decision, "REJECT")
        self.assertIn("long invalidation must be below entry", result.rejection_reasons)

    def test_rejects_excessive_stop_distance(self):
        result = evaluate_signal_quality(flat_candles(), decision="SETUP",
            direction="PUT", entry_price=100, invalidation=102,
            signal_age_seconds=1, max_stop_distance_percent=1)
        self.assertEqual(result.decision, "REJECT")
        self.assertIn("invalidation distance exceeds configured maximum",
                      result.rejection_reasons)

    def test_rejects_weak_reward_risk(self):
        result = evaluate_signal_quality(flat_candles(), decision="SETUP",
            direction="CALL", entry_price=100, invalidation=99,
            target_price=101, signal_age_seconds=1, minimum_risk_reward=1.5)
        self.assertEqual(result.decision, "REJECT")
        self.assertIn("potential reward/risk is below configured minimum",
                      result.rejection_reasons)

    def test_non_setup_cannot_pass(self):
        result = evaluate_signal_quality(flat_candles(), decision="NO_TRADE",
            direction=None, entry_price=100, invalidation=None,
            signal_age_seconds=1)
        self.assertEqual(result.decision, "REJECT")

    def test_valid_paper_candidate_only(self):
        data = [{"open": 100, "high": 101, "low": 99, "close": 100}
                for _ in range(20)]
        result = evaluate_signal_quality(data, decision="SETUP",
            direction="CALL", entry_price=100, invalidation=99,
            target_price=102, signal_age_seconds=1,
            max_atr_percent=5, max_stop_distance_percent=2)
        self.assertEqual(result.decision, "PAPER_REVIEW_ELIGIBLE")
        self.assertTrue(result.approved_for_paper_review)


if __name__ == "__main__":
    unittest.main()
