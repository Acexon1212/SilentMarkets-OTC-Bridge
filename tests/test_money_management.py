import unittest

from silentmarkets_bridge.money_management import (
    MoneyManagementConfig, MoneyManagementState, plan_stake,\n    update_stake_settings, set_account_mode,
)


class MoneyManagementTests(unittest.TestCase):
    def setUp(self):
        self.state = MoneyManagementState(
            configured_bankroll=100.0,
            daily_net_pnl=0.0,
            current_instrument_exposure=0.0,
        )

    def test_usd_and_ngn_can_be_selected(self):
        usd = MoneyManagementConfig(market_type="OTC", currency="USD")
        ngn = update_stake_settings(
            MoneyManagementConfig(market_type="FOREX", currency="USD"),
        )
        from dataclasses import replace
        ngn = replace(ngn, currency="NGN")
        self.assertEqual(usd.currency, "USD")
        self.assertEqual(ngn.currency, "NGN")

    def test_live_mode_is_a_locked_preference_not_execution(self):
        config = set_account_mode(
            MoneyManagementConfig(market_type="OTC"), "LIVE"
        )
        result = plan_stake(config, self.state)
        self.assertEqual(config.account_mode, "LIVE")
        self.assertEqual(result.status, "LIVE_DISABLED")
        self.assertIsNone(result.proposed_stake)

    def test_user_can_change_fixed_stake_amount(self):
        config = update_stake_settings(
            MoneyManagementConfig(market_type="OTC"),
            fixed_stake=1.5, max_stake=2.0,
        )
        result = plan_stake(config, self.state)
        self.assertEqual(config.fixed_stake, 1.5)
        self.assertEqual(result.proposed_stake, 1.5)

    def test_user_can_change_forex_risk_percentage_independently(self):
        otc = MoneyManagementConfig(market_type="OTC", fixed_stake=1.0)
        forex = update_stake_settings(
            MoneyManagementConfig(market_type="FOREX", method="PERCENTAGE_RISK"),
            risk_percent=0.75,
        )
        self.assertEqual(otc.fixed_stake, 1.0)
        self.assertEqual(forex.risk_percent, 0.75)

    def test_stake_settings_reject_values_above_caps(self):
        with self.assertRaises(ValueError):
            update_stake_settings(
                MoneyManagementConfig(market_type="OTC"),
                fixed_stake=3.0, max_stake=2.0,
            )

    def test_fixed_stake_baseline(self):
        result = plan_stake(MoneyManagementConfig(
            market_type="OTC", method="FIXED_STAKE", fixed_stake=1.25,
            max_stake=2.0,
        ), self.state)
        self.assertEqual(result.status, "PAPER_REVIEW_ELIGIBLE")
        self.assertEqual(result.proposed_stake, 1.25)

    def test_percentage_risk_uses_explicit_configured_bankroll(self):
        result = plan_stake(MoneyManagementConfig(
            market_type="FOREX", method="PERCENTAGE_RISK", risk_percent=0.5,
            max_stake=2.0,
        ), self.state)
        self.assertEqual(result.proposed_stake, 0.5)

    def test_anti_martingale_is_simulation_only_and_capped(self):
        state = MoneyManagementState(100, consecutive_wins=5)
        result = plan_stake(MoneyManagementConfig(
            market_type="OTC", method="ANTI_MARTINGALE",
            fixed_stake=1, progression_unit_multiplier=1.5,
            max_progression_steps=2, max_stake=3,
        ), state)
        self.assertEqual(result.status, "SIMULATION_ONLY")
        self.assertEqual(result.proposed_stake, 2.25)

    def test_paroli_simulation_only(self):
        state = MoneyManagementState(100, consecutive_wins=2)
        result = plan_stake(MoneyManagementConfig(
            market_type="OTC", method="PAROLI", fixed_stake=0.5,
            max_progression_steps=2, max_stake=3,
        ), state)
        self.assertEqual(result.status, "SIMULATION_ONLY")
        self.assertEqual(result.proposed_stake, 2.0)

    def test_compounding_uses_realised_profit_only(self):
        state = MoneyManagementState(100, realised_profit_available=20)
        result = plan_stake(MoneyManagementConfig(
            market_type="FOREX", method="COMPOUNDING", risk_percent=1,
            max_stake=2,
        ), state)
        self.assertEqual(result.status, "SIMULATION_ONLY")
        self.assertEqual(result.proposed_stake, 1.2)

    def test_high_risk_progressions_never_propose_execution_stake(self):
        for method in ("MARTINGALE", "FIBONACCI", "D_ALEMBERT", "RECOVERY"):
            with self.subTest(method=method):
                result = plan_stake(MoneyManagementConfig(
                    market_type="OTC", method=method,
                ), self.state)
                self.assertEqual(result.status, "SIMULATION_ONLY")
                self.assertIsNone(result.proposed_stake)

    def test_daily_loss_limit_blocks(self):
        state = MoneyManagementState(100, daily_net_pnl=-5)
        result = plan_stake(MoneyManagementConfig(
            market_type="OTC", daily_loss_limit=5,
        ), state)
        self.assertEqual(result.status, "REJECT")
        self.assertIsNone(result.proposed_stake)

    def test_consecutive_loss_limit_blocks(self):
        state = MoneyManagementState(100, consecutive_losses=3)
        result = plan_stake(MoneyManagementConfig(
            market_type="FOREX", max_consecutive_losses=3,
        ), state)
        self.assertEqual(result.status, "REJECT")

    def test_exposure_cap_blocks(self):
        state = MoneyManagementState(100, current_instrument_exposure=3.5)
        result = plan_stake(MoneyManagementConfig(
            market_type="OTC", fixed_stake=1, max_instrument_exposure=4,
        ), state)
        self.assertEqual(result.status, "REJECT")

    def test_invalid_market_type_rejected(self):
        with self.assertRaises(ValueError):
            plan_stake(MoneyManagementConfig(market_type="UNKNOWN"), self.state)

    def test_zero_or_invalid_bankroll_rejected(self):
        with self.assertRaises(ValueError):
            plan_stake(MoneyManagementConfig(market_type="OTC"),
                       MoneyManagementState(configured_bankroll=0))

    def test_stake_cap_rejects_excessive_percentage(self):
        result = plan_stake(MoneyManagementConfig(
            market_type="FOREX", method="PERCENTAGE_RISK",
            risk_percent=5, max_stake=2,
        ), self.state)
        self.assertEqual(result.status, "REJECT")


if __name__ == "__main__":
    unittest.main()
