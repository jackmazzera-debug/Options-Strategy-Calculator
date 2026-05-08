import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest
import math
from datetime import date
from server.services.pricing import (
    black_scholes_d1_d2,
    bs_call, bs_put,
    prob_itm, greeks,
    compute_terminal_pnl,
    compute_payoff_profile_metrics,
    compute_coverage_metrics,
    compute_payoff_grid,
    compute_net_premium,
    compute_probability_zones,
    early_exercise_risk,
    year_fraction,
    compute_key_metrics,
    CONTRACT_MULTIPLIER,
)


def _make_leg(option_type, side, strike, contracts, premium, iv=0.25, expiration="2026-06-19"):
    return {
        "option_type": option_type,
        "side": side,
        "strike": strike,
        "contracts": contracts,
        "premium": premium,
        "iv": iv,
        "expiration": expiration,
    }


class TestBlackScholesEdgeCases:
    def test_d1_d2_returns_none_when_expired(self):
        d1, d2 = black_scholes_d1_d2(100, 100, 0.05, 0.01, 0.25, 0.0)
        assert d1 is None
        assert d2 is None

    def test_d1_d2_returns_none_when_zero_vol(self):
        d1, d2 = black_scholes_d1_d2(100, 100, 0.05, 0.01, 0.0, 1.0)
        assert d1 is None
        assert d2 is None

    def test_bs_call_intrinsic_when_expired(self):
        assert bs_call(110, 100, 0.05, 0.01, 0.25, 0.0) == pytest.approx(10.0)
        assert bs_call(90, 100, 0.05, 0.01, 0.25, 0.0) == pytest.approx(0.0)

    def test_bs_put_intrinsic_when_expired(self):
        assert bs_put(90, 100, 0.05, 0.01, 0.25, 0.0) == pytest.approx(10.0)
        assert bs_put(110, 100, 0.05, 0.01, 0.25, 0.0) == pytest.approx(0.0)

    def test_prob_itm_deterministic_when_expired(self):
        assert prob_itm(110, 100, 0.05, 0.01, 0.25, 0.0, "call") == 1.0
        assert prob_itm(90, 100, 0.05, 0.01, 0.25, 0.0, "call") == 0.0
        assert prob_itm(90, 100, 0.05, 0.01, 0.25, 0.0, "put") == 1.0
        assert prob_itm(110, 100, 0.05, 0.01, 0.25, 0.0, "put") == 0.0

    def test_prob_itm_not_half_when_expired(self):
        result = prob_itm(100, 100, 0.05, 0.01, 0.25, 0.0, "call")
        assert result != 0.5

    def test_prob_itm_deterministic_zero_vol(self):
        assert prob_itm(110, 100, 0.05, 0.0, 0.0, 1.0, "call") == 1.0
        assert prob_itm(90, 100, 0.05, 0.0, 0.0, 1.0, "call") == 0.0

    def test_greeks_no_crash_when_expired(self):
        result = greeks(100, 100, 0.05, 0.01, 0.25, 0.0, "call")
        assert isinstance(result, dict)
        assert "delta" in result
        assert result["gamma"] == 0.0
        assert result["vega"] == 0.0

    def test_greeks_no_crash_zero_vol(self):
        result = greeks(100, 100, 0.05, 0.01, 0.0, 1.0, "call")
        assert isinstance(result, dict)


class TestFullCoveredCall:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [_make_leg("call", "short", 110, 10, 3.0)]

    def test_max_upside(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        expected_max = (110 - 100) * 1000 + 3000
        assert m["max_gain_from_basis"] == pytest.approx(expected_max, abs=50)

    def test_upside_not_unlimited(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["upside_unlimited"] is False

    def test_coverage_ratio(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["call_coverage_ratio"] == pytest.approx(1.0)
        assert m["call_covered_shares"] == 1000


class TestPartialCoveredCall:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [_make_leg("call", "short", 110, 5, 3.0)]

    def test_upside_unlimited(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["upside_unlimited"] is True

    def test_coverage_ratio_partial(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["call_coverage_ratio"] == pytest.approx(0.5)
        assert m["call_covered_shares"] == 500
        assert m["upside_open_shares"] == 500


class TestFullProtectivePut:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [_make_leg("put", "long", 90, 10, 2.0)]

    def test_floor(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        expected_min = (90 - 100) * 1000 - 2000
        assert m["max_loss_from_basis"] == pytest.approx(expected_min, abs=50)

    def test_downside_not_unlimited(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["downside_unlimited"] is False

    def test_put_coverage(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["put_coverage_ratio"] == pytest.approx(1.0)


class TestPartialProtectivePut:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [_make_leg("put", "long", 90, 5, 2.0)]

    def test_downside_unlimited(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["downside_unlimited"] is True

    def test_partial_coverage(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["put_coverage_ratio"] == pytest.approx(0.5)
        assert m["put_protected_shares"] == 500


class TestFullCollar:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [
            _make_leg("put", "long", 90, 10, 2.0),
            _make_leg("call", "short", 110, 10, 3.0),
        ]

    def test_floor_and_cap(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["floor_price"] == pytest.approx(90)
        assert m["cap_price"] == pytest.approx(110)

    def test_not_unlimited(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["upside_unlimited"] is False
        assert m["downside_unlimited"] is False

    def test_min_max_pnl(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        net_prem = 3000 - 2000
        expected_min = (90 - 100) * 1000 + net_prem
        expected_max = (110 - 100) * 1000 + net_prem
        assert m["max_loss_from_basis"] == pytest.approx(expected_min, abs=50)
        assert m["max_gain_from_basis"] == pytest.approx(expected_max, abs=50)


class TestPartialCollar:
    def setup_method(self):
        self.shares = 1000
        self.basis = 100
        self.S = 100
        self.legs = [
            _make_leg("put", "long", 90, 5, 2.0),
            _make_leg("call", "short", 110, 5, 3.0),
        ]

    def test_not_fully_floored_or_capped(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["upside_unlimited"] is True
        assert m["downside_unlimited"] is True

    def test_partial_coverage(self):
        m = compute_payoff_profile_metrics(self.S, self.shares, self.basis, self.legs)
        assert m["call_coverage_ratio"] == pytest.approx(0.5)
        assert m["put_coverage_ratio"] == pytest.approx(0.5)


class TestCsvPctReturn:
    def test_pct_return_in_grid(self):
        S = 100
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        grid = compute_payoff_grid(S, legs, 1000, cost_basis=100)
        assert len(grid) > 0
        for row in grid:
            assert "pct_return" in row


class TestMixedExpiration:
    def _make_mixed_result(self):
        from server.services.compute import compute_options
        position = {
            "ticker": "TEST",
            "shares": 1000,
            "cost_basis": 100,
            "spot_price": 100,
            "dividend_yield": 0.01,
        }
        legs = [
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-09-18"),
        ]
        settings = {"timezone": "America/New_York"}
        return compute_options(position, legs, settings)

    def test_compute_detects_mixed_expiry(self):
        result = self._make_mixed_result()
        assert result["probability_zones"] == []
        assert "probability_zones_note" in result
        assert len(result["probability_zones_note"]) > 0

    def test_mixed_expiry_omits_grid(self):
        result = self._make_mixed_result()
        assert result["grid"] == []

    def test_mixed_expiry_omits_metrics(self):
        result = self._make_mixed_result()
        assert "max_gain" not in result["metrics"]
        assert "max_loss" not in result["metrics"]
        assert "breakeven" not in result["metrics"]

    def test_mixed_expiry_omits_scenario_analysis(self):
        result = self._make_mixed_result()
        assert result["scenario_analysis"] == []

    def test_mixed_expiry_has_payoff_note(self):
        result = self._make_mixed_result()
        assert result["payoff_note"] is not None
        assert "mixed-expiration" in result["payoff_note"].lower()

    def test_mixed_expiry_still_has_greeks(self):
        result = self._make_mixed_result()
        assert len(result["greeks"]) > 0

    def test_mixed_expiry_still_has_prob_itm(self):
        result = self._make_mixed_result()
        assert len(result["prob_itm"]) > 0

    def test_mixed_expiry_strategy_is_custom(self):
        result = self._make_mixed_result()
        assert result["strategy_type"] == "Custom Strategy"

    def test_single_expiry_collar_unaffected(self):
        from server.services.compute import compute_options
        position = {
            "ticker": "TEST",
            "shares": 1000,
            "cost_basis": 100,
            "spot_price": 100,
            "dividend_yield": 0.01,
        }
        legs = [
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
        ]
        settings = {"timezone": "America/New_York"}
        result = compute_options(position, legs, settings)
        assert result["strategy_type"] == "Collar"
        assert len(result["grid"]) > 0
        assert len(result["scenario_analysis"]) > 0
        assert result["payoff_note"] is None


class TestMixedExpirationStrategyClassification:
    def test_mixed_collar_is_custom(self):
        from server.services.pricing import detect_strategy_type
        legs = [
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-09-18"),
        ]
        assert detect_strategy_type(legs, shares=1000) == "Custom Strategy"

    def test_mixed_partial_collar_is_custom(self):
        from server.services.pricing import detect_strategy_type
        legs = [
            _make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 5, 2.0, expiration="2026-09-18"),
        ]
        assert detect_strategy_type(legs, shares=1000) == "Custom Strategy"

    def test_same_expiry_collar_unchanged(self):
        from server.services.pricing import detect_strategy_type
        legs = [
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
        ]
        assert detect_strategy_type(legs, shares=1000) == "Collar"

    def test_same_expiry_partial_collar_unchanged(self):
        from server.services.pricing import detect_strategy_type
        legs = [
            _make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19"),
            _make_leg("put", "long", 90, 5, 2.0, expiration="2026-06-19"),
        ]
        assert detect_strategy_type(legs, shares=1000) == "Partial Collar"

    def test_multi_leg_mixed_expiry_custom(self):
        from server.services.pricing import detect_strategy_type
        legs = [
            _make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19"),
            _make_leg("call", "short", 115, 5, 2.5, expiration="2026-09-18"),
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
        ]
        assert detect_strategy_type(legs, shares=1000) == "Custom Strategy"


class TestSingleIVProbabilityZones:
    def test_two_strike_zones_sum_to_one(self):
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, iv=0.30),
            _make_leg("call", "short", 110, 10, 3.0, iv=0.20),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.5)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)
        assert len(zones) == 3

    def test_single_strike_zones_sum_to_one(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0, iv=0.25)]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.5)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)
        assert len(zones) == 2

    def test_uses_single_sigma_not_per_strike(self):
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, iv=0.10),
            _make_leg("call", "short", 110, 10, 3.0, iv=0.50),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.5)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)

    def test_empty_when_expired(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.0)
        assert zones == []

    def test_empty_when_zero_sigma(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.0, 0.5)
        assert zones == []

    def test_all_probabilities_positive(self):
        legs = [
            _make_leg("put", "long", 90, 10, 2.0),
            _make_leg("call", "short", 110, 10, 3.0),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.5)
        for z in zones:
            assert z["probability"] >= 0


class TestEarlyExerciseHeuristic:
    def test_heuristic_flag_present(self):
        result = early_exercise_risk(
            S=110, K=100, premium=5.0, q=0.03, T=0.25,
            r=0.05, sigma=0.25, option_type="call", dte_days=90
        )
        assert result["is_heuristic"] is True

    def test_itm_with_dividend(self):
        result = early_exercise_risk(
            S=120, K=100, premium=21.0, q=0.04, T=0.08,
            r=0.05, sigma=0.25, option_type="call", dte_days=30
        )
        assert result["is_heuristic"] is True
        assert "heuristic" in result["detail"]["rationale"].lower()

    def test_otm_no_risk(self):
        result = early_exercise_risk(
            S=90, K=100, premium=1.0, q=0.02, T=0.5,
            r=0.05, sigma=0.25, option_type="call", dte_days=180
        )
        assert result["flag"] is False

    def test_zero_dividend(self):
        result = early_exercise_risk(
            S=110, K=100, premium=12.0, q=0.0, T=0.25,
            r=0.05, sigma=0.25, option_type="call", dte_days=90
        )
        assert result["flag"] is False

    def test_deep_itm_low_extrinsic_flags(self):
        result = early_exercise_risk(
            S=150, K=100, premium=50.50, q=0.03, T=0.25,
            r=0.05, sigma=0.25, option_type="call", dte_days=20
        )
        assert result["flag"] is True
        assert result["detail"]["extrinsic"] == pytest.approx(0.50)
        assert result["detail"]["div_per_share_quarterly"] > 0.50

    def test_deep_itm_high_extrinsic_no_flag(self):
        result = early_exercise_risk(
            S=150, K=100, premium=55.0, q=0.01, T=0.5,
            r=0.05, sigma=0.25, option_type="call", dte_days=180
        )
        assert result["flag"] is False
        assert result["detail"]["extrinsic"] == pytest.approx(5.0)

    def test_atm_no_intrinsic(self):
        result = early_exercise_risk(
            S=100, K=100, premium=5.0, q=0.03, T=0.25,
            r=0.05, sigma=0.25, option_type="call", dte_days=90
        )
        assert result["flag"] is False
        assert result["detail"]["intrinsic"] == 0.0
        assert result["detail"]["extrinsic"] == pytest.approx(5.0)

    def test_market_extrinsic_used_not_bs(self):
        result = early_exercise_risk(
            S=120, K=100, premium=20.10, q=0.04, T=0.08,
            r=0.05, sigma=0.25, option_type="call", dte_days=30
        )
        assert result["detail"]["extrinsic"] == pytest.approx(0.10)
        assert "bs_extrinsic" in result["detail"]
        assert result["detail"]["bs_extrinsic"] >= 0

    def test_heuristic_estimate_label_in_rationale(self):
        result = early_exercise_risk(
            S=120, K=100, premium=21.0, q=0.04, T=0.08,
            r=0.05, sigma=0.25, option_type="call", dte_days=30
        )
        assert "Heuristic Estimate" in result["detail"]["rationale"]

    def test_put_returns_no_flag(self):
        result = early_exercise_risk(
            S=90, K=100, premium=12.0, q=0.03, T=0.25,
            r=0.05, sigma=0.25, option_type="put", dte_days=90
        )
        assert result["flag"] is False
        assert result["risk"] == "N/A"

    def test_continuous_yield_in_rationale(self):
        result = early_exercise_risk(
            S=110, K=100, premium=10.50, q=0.025, T=0.25,
            r=0.05, sigma=0.25, option_type="call", dte_days=90
        )
        assert "2.50%" in result["detail"]["rationale"]

    def test_premium_below_intrinsic_clamps_to_zero(self):
        result = early_exercise_risk(
            S=120, K=100, premium=18.0, q=0.03, T=0.08,
            r=0.05, sigma=0.25, option_type="call", dte_days=30
        )
        assert result["detail"]["extrinsic"] == 0.0
        assert result["flag"] is True

    def test_expired_option_bs_extrinsic_present(self):
        result = early_exercise_risk(
            S=110, K=100, premium=10.50, q=0.03, T=0.0,
            r=0.05, sigma=0.25, option_type="call", dte_days=0
        )
        assert "bs_extrinsic" in result["detail"]
        assert result["detail"]["bs_extrinsic"] == pytest.approx(0.0)
        assert result["is_heuristic"] is True


class TestDirectionalCoverage:
    def test_symmetric_collar_coverage(self):
        legs = [
            _make_leg("put", "long", 90, 10, 2.0),
            _make_leg("call", "short", 110, 10, 3.0),
        ]
        cov = compute_coverage_metrics(legs, 1000)
        assert cov["upside_open_shares"] == 0
        assert cov["downside_unprotected_shares"] == 0

    def test_partial_collar_coverage(self):
        legs = [
            _make_leg("put", "long", 90, 5, 2.0),
            _make_leg("call", "short", 110, 3, 3.0),
        ]
        cov = compute_coverage_metrics(legs, 1000)
        assert cov["upside_open_shares"] == 700
        assert cov["downside_unprotected_shares"] == 500

    def test_covered_call_only(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        cov = compute_coverage_metrics(legs, 1000)
        assert cov["upside_open_shares"] == 0
        assert cov["downside_unprotected_shares"] == 1000

    def test_protective_put_only(self):
        legs = [_make_leg("put", "long", 90, 10, 2.0)]
        cov = compute_coverage_metrics(legs, 1000)
        assert cov["upside_open_shares"] == 1000
        assert cov["downside_unprotected_shares"] == 0


class TestSingleLegScenarios:
    def test_long_call(self):
        legs = [_make_leg("call", "long", 100, 1, 5.0)]
        m = compute_payoff_profile_metrics(100, 0, 0, legs)
        assert m["upside_unlimited"] is True

    def test_short_call(self):
        legs = [_make_leg("call", "short", 100, 10, 5.0)]
        m = compute_payoff_profile_metrics(100, 1000, 100, legs)
        assert m["upside_unlimited"] is False

    def test_long_put(self):
        legs = [_make_leg("put", "long", 100, 10, 3.0)]
        m = compute_payoff_profile_metrics(100, 1000, 100, legs)
        assert m["downside_unlimited"] is False

    def test_short_put(self):
        legs = [_make_leg("put", "short", 100, 1, 5.0)]
        m = compute_payoff_profile_metrics(100, 0, 0, legs)
        assert m["downside_unlimited"] is True


class TestDeepITMOTMBoundary:
    def test_deep_itm_call(self):
        c = bs_call(200, 100, 0.05, 0.01, 0.25, 1.0)
        assert c > 95

    def test_deep_otm_call(self):
        c = bs_call(50, 100, 0.05, 0.01, 0.25, 1.0)
        assert c < 1.0

    def test_deep_itm_put(self):
        p = bs_put(50, 100, 0.05, 0.01, 0.25, 1.0)
        assert p > 45

    def test_deep_otm_put(self):
        p = bs_put(200, 100, 0.05, 0.01, 0.25, 1.0)
        assert p < 1.0

    def test_deep_itm_greeks(self):
        g = greeks(200, 100, 0.05, 0.01, 0.25, 1.0, "call")
        assert g["delta"] > 0.95
        assert g["gamma"] < 0.001

    def test_deep_otm_greeks(self):
        g = greeks(50, 100, 0.05, 0.01, 0.25, 1.0, "call")
        assert g["delta"] < 0.05


class TestMismatchedLayerRejection:
    def test_mismatched_contracts_raises(self):
        from server.services.sequential_compute import parse_layers
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
            _make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19"),
        ]
        with pytest.raises(ValueError, match="equal call and put contracts"):
            parse_layers(legs, 1000)


class TestYearFractionTrueZero:
    def test_same_day_returns_zero(self):
        d = date(2026, 6, 19)
        assert year_fraction(d, d) == 0.0

    def test_past_date_returns_zero(self):
        assert year_fraction(date(2026, 6, 19), date(2026, 6, 18)) == 0.0

    def test_one_day(self):
        assert year_fraction(date(2026, 1, 1), date(2026, 1, 2)) == pytest.approx(1 / 365.0)

    def test_full_year(self):
        assert year_fraction(date(2026, 1, 1), date(2027, 1, 1)) == pytest.approx(365 / 365.0)


class TestMaturityIntrinsicOnly:
    def test_call_no_extrinsic_at_expiry(self):
        S, K, r, q, sigma, T = 105, 100, 0.05, 0.01, 0.30, 0.0
        c = bs_call(S, K, r, q, sigma, T)
        assert c == pytest.approx(5.0, abs=1e-10)

    def test_put_no_extrinsic_at_expiry(self):
        S, K, r, q, sigma, T = 95, 100, 0.05, 0.01, 0.30, 0.0
        p = bs_put(S, K, r, q, sigma, T)
        assert p == pytest.approx(5.0, abs=1e-10)

    def test_greeks_theta_zero_at_expiry(self):
        g = greeks(100, 100, 0.05, 0.01, 0.25, 0.0, "call")
        assert g["theta_annual"] == 0.0
        assert g["vega"] == 0.0
        assert g["gamma"] == 0.0

    def test_itm_call_delta_one_at_expiry(self):
        g = greeks(110, 100, 0.05, 0.01, 0.25, 0.0, "call")
        assert g["delta"] == pytest.approx(1.0)

    def test_otm_call_delta_zero_at_expiry(self):
        g = greeks(90, 100, 0.05, 0.01, 0.25, 0.0, "call")
        assert g["delta"] == pytest.approx(0.0)


class TestProbabilityCoherence:
    def test_pre_normalization_sum_near_one(self):
        legs = [
            _make_leg("put", "long", 85, 10, 2.0, iv=0.28),
            _make_leg("put", "long", 90, 5, 3.0, iv=0.26),
            _make_leg("call", "short", 110, 5, 2.5, iv=0.22),
            _make_leg("call", "short", 115, 10, 1.5, iv=0.20),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.24, 0.5)
        raw_total = sum(z["probability"] for z in zones)
        assert raw_total == pytest.approx(1.0, abs=0.01)

    def test_wide_strike_spread(self):
        legs = [
            _make_leg("put", "long", 50, 10, 0.5, iv=0.40),
            _make_leg("call", "short", 200, 10, 0.5, iv=0.40),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.40, 1.0)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)


class TestDirectionalCoverageInKeyMetrics:
    def test_key_metrics_includes_directional_fields(self):
        legs = [
            _make_leg("put", "long", 90, 5, 2.0),
            _make_leg("call", "short", 110, 8, 3.0),
        ]
        grid = compute_payoff_grid(100, legs, 1000, cost_basis=100)
        net_prem = compute_net_premium(legs)
        km = compute_key_metrics(100, legs, 1000, grid, net_prem, cost_basis=100)
        assert km["upside_open_shares"] == 200
        assert km["downside_unprotected_shares"] == 500


class TestSequentialHorizonBoundary:
    def test_expired_leg_intrinsic_only(self):
        from server.services.sequential_compute import _compute_horizon_options_value
        layers = [{
            "put_strike": 90, "call_strike": 110,
            "put_contracts": 10, "call_contracts": 10,
            "put_iv": 0.25, "call_iv": 0.25,
            "expiration": "2026-06-19",
            "put_premium": 2.0, "call_premium": 3.0,
            "shares_covered": 1000,
        }]
        expired, live = _compute_horizon_options_value(
            st=105, layers=layers, horizon_exp="2026-06-19", r=0.05, q=0.01
        )
        assert live == 0.0

    def test_live_leg_has_time_value(self):
        from server.services.sequential_compute import _compute_horizon_options_value
        layers = [{
            "put_strike": 90, "call_strike": 110,
            "put_contracts": 10, "call_contracts": 10,
            "put_iv": 0.25, "call_iv": 0.25,
            "expiration": "2027-06-19",
            "put_premium": 2.0, "call_premium": 3.0,
            "shares_covered": 1000,
        }]
        expired, live = _compute_horizon_options_value(
            st=100, layers=layers, horizon_exp="2026-06-19", r=0.05, q=0.01
        )
        assert expired == 0.0
        assert live != 0.0


class TestCoreImportWithoutYfinance:
    def test_pricing_imports_without_yfinance(self):
        import importlib
        spec = importlib.util.find_spec("server.services.pricing")
        assert spec is not None

    def test_sequential_compute_imports_without_yfinance(self):
        import importlib
        spec = importlib.util.find_spec("server.services.sequential_compute")
        assert spec is not None

    def test_compute_imports_without_yfinance(self):
        import importlib
        spec = importlib.util.find_spec("server.services.compute")
        assert spec is not None

    def test_market_data_imports_without_yfinance(self):
        import importlib
        spec = importlib.util.find_spec("server.services.market_data")
        assert spec is not None


class TestComputeOptionsOffline:
    def test_compute_with_presupplied_curve(self):
        from server.services.compute import compute_options
        curve_data = {
            "maturities": [0.25, 0.5, 1.0, 2.0],
            "rates": [0.045, 0.043, 0.042, 0.041],
            "labels": ["3M", "6M", "1Y", "2Y"],
            "date": "03/13/2026",
            "source": "Test",
        }
        position = {
            "ticker": "TEST",
            "shares": 1000,
            "cost_basis": 100,
            "spot_price": 100,
            "dividend_yield": 0.01,
        }
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
        ]
        result = compute_options(position, legs, {"timezone": "America/New_York"}, curve_data=curve_data)
        assert result["strategy_type"] == "Collar"
        assert "metrics" in result
        assert result["metrics"]["floor_price"] == 90
        assert result["metrics"]["cap_price"] == 110

    def test_no_treasury_fetch_with_presupplied_curve(self):
        from unittest.mock import patch
        from server.services.compute import compute_options
        curve_data = {
            "maturities": [0.25, 0.5, 1.0],
            "rates": [0.045, 0.043, 0.042],
        }
        position = {
            "ticker": "TEST",
            "shares": 1000,
            "cost_basis": 100,
            "spot_price": 100,
            "dividend_yield": 0.01,
        }
        legs = [_make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19")]
        with patch("server.services.market_data.get_treasury_curve") as mock_fetch:
            compute_options(position, legs, {}, curve_data=curve_data)
            mock_fetch.assert_not_called()

    def test_no_uncovered_shares_in_output(self):
        from server.services.compute import compute_options
        curve_data = {
            "maturities": [0.25, 0.5, 1.0],
            "rates": [0.045, 0.043, 0.042],
        }
        position = {
            "ticker": "TEST",
            "shares": 1000,
            "cost_basis": 100,
            "spot_price": 100,
            "dividend_yield": 0.01,
        }
        legs = [_make_leg("call", "short", 110, 5, 3.0, expiration="2026-06-19")]
        result = compute_options(position, legs, {}, curve_data=curve_data)
        assert "uncovered_shares" not in result["metrics"]
        assert "upside_open_shares" in result["metrics"]
        assert "downside_unprotected_shares" in result["metrics"]


class TestNoUncoveredSharesInCoverage:
    def test_coverage_metrics_no_uncovered(self):
        legs = [
            _make_leg("put", "long", 90, 5, 2.0),
            _make_leg("call", "short", 110, 8, 3.0),
        ]
        cov = compute_coverage_metrics(legs, 1000)
        assert "uncovered_shares" not in cov
        assert "upside_open_shares" in cov
        assert "downside_unprotected_shares" in cov

    def test_key_metrics_no_uncovered(self):
        legs = [_make_leg("call", "short", 110, 5, 3.0)]
        grid = compute_payoff_grid(100, legs, 1000, cost_basis=100)
        net_prem = compute_net_premium(legs)
        km = compute_key_metrics(100, legs, 1000, grid, net_prem, cost_basis=100)
        assert "uncovered_shares" not in km


class TestProbabilityNoRedistribution:
    def test_zones_sum_exact_without_redistribution(self):
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, iv=0.25),
            _make_leg("call", "short", 110, 10, 3.0, iv=0.25),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.25, 0.5)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)

    def test_extreme_vol_zones_sum(self):
        legs = [
            _make_leg("put", "long", 50, 10, 0.1, iv=0.80),
            _make_leg("call", "short", 200, 10, 0.1, iv=0.80),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.80, 1.0)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)

    def test_low_vol_zones_sum(self):
        legs = [
            _make_leg("put", "long", 95, 10, 1.0, iv=0.05),
            _make_leg("call", "short", 105, 10, 1.0, iv=0.05),
        ]
        zones = compute_probability_zones(100, legs, 0.05, 0.01, 0.05, 0.5)
        total = sum(z["probability"] for z in zones)
        assert total == pytest.approx(1.0, abs=0.001)


class TestZeroCostBasis:
    def test_zero_basis_terminal_pnl(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        total_pnl = compute_terminal_pnl(ST=100, S=100, shares=1000, cost_basis=0, legs=legs)
        net_prem = compute_net_premium(legs)
        expected_stock_pnl = (100 - 0) * 1000
        assert total_pnl == pytest.approx(expected_stock_pnl + net_prem)

    def test_zero_basis_payoff_grid(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        grid = compute_payoff_grid(100, legs, 1000, cost_basis=0)
        at_spot = [r for r in grid if abs(r["price"] - 100) < 0.5]
        assert len(at_spot) > 0
        assert at_spot[0]["underlying_pnl"] == pytest.approx(100 * 1000, abs=100)

    def test_zero_basis_profile_metrics(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        m = compute_payoff_profile_metrics(100, 1000, 0, legs)
        expected_max = (110 - 0) * 1000 + 3000
        assert m["max_gain_from_basis"] == pytest.approx(expected_max, abs=100)

    def test_none_basis_falls_back_to_spot(self):
        legs = [_make_leg("call", "short", 110, 10, 3.0)]
        total_pnl = compute_terminal_pnl(ST=100, S=100, shares=1000, cost_basis=None, legs=legs)
        net_prem = compute_net_premium(legs)
        assert total_pnl == pytest.approx(net_prem)

    def test_zero_basis_sequential_horizon(self):
        from server.services.sequential_compute import compute_horizon_scenario, parse_layers
        legs = [
            _make_leg("put", "long", 90, 10, 2.0, expiration="2026-06-19"),
            _make_leg("call", "short", 110, 10, 3.0, expiration="2026-06-19"),
        ]
        layers, _ = parse_layers(legs, 1000)
        total_net = sum(l["net_premium"] for l in layers)
        rows = compute_horizon_scenario(100, layers, 1000, total_net, cost_basis=0, horizon_exp="2026-06-19")
        at_spot = [r for r in rows if abs(r["price"] - 100) < 1.0]
        assert len(at_spot) > 0
        assert at_spot[0]["stock_pnl"] == pytest.approx(100 * 1000, abs=100)


class TestExactLegValuation:
    def test_multi_strike_intrinsic_payoff_collar(self):
        from server.services.sequential_compute import _layer_intrinsic_payoff
        layer = {
            "call_strike": 110,
            "put_strike": 90,
            "shares_covered": 200,
            "call_legs": [
                {"strike": 100, "contracts": 1, "premium": 3.0, "iv": 0.25},
                {"strike": 120, "contracts": 1, "premium": 2.0, "iv": 0.25},
            ],
            "put_legs": [
                {"strike": 85, "contracts": 1, "premium": 1.5, "iv": 0.25},
                {"strike": 95, "contracts": 1, "premium": 2.5, "iv": 0.25},
            ],
        }
        ST = 110
        result = _layer_intrinsic_payoff(ST, layer)
        call_exact = -(max(110 - 100, 0) * 100 + max(110 - 120, 0) * 100)
        put_exact = max(85 - 110, 0) * 100 + max(95 - 110, 0) * 100
        assert result == pytest.approx(call_exact + put_exact)

    def test_multi_strike_call_intrinsic(self):
        from server.services.sequential_compute import _call_layer_intrinsic_payoff
        layer = {
            "call_strike": 110,
            "shares_covered": 200,
            "call_legs": [
                {"strike": 100, "contracts": 1, "premium": 3.0, "iv": 0.25},
                {"strike": 120, "contracts": 1, "premium": 2.0, "iv": 0.25},
            ],
        }
        ST = 110
        result = _call_layer_intrinsic_payoff(ST, layer)
        expected = -(max(110 - 100, 0) * 100 + max(110 - 120, 0) * 100)
        assert result == pytest.approx(expected)

    def test_weighted_avg_vs_exact_diverge(self):
        from server.services.sequential_compute import _layer_intrinsic_payoff
        layer_exact = {
            "call_strike": 110,
            "put_strike": 90,
            "shares_covered": 200,
            "call_legs": [
                {"strike": 100, "contracts": 1, "premium": 3.0, "iv": 0.25},
                {"strike": 120, "contracts": 1, "premium": 2.0, "iv": 0.25},
            ],
            "put_legs": [
                {"strike": 90, "contracts": 2, "premium": 2.0, "iv": 0.25},
            ],
        }
        layer_weighted = {
            "call_strike": 110,
            "put_strike": 90,
            "shares_covered": 200,
        }
        ST = 110
        exact_val = _layer_intrinsic_payoff(ST, layer_exact)
        weighted_val = _layer_intrinsic_payoff(ST, layer_weighted)
        assert exact_val != weighted_val
        call_exact = -(max(110 - 100, 0) * 100)
        assert exact_val == pytest.approx(call_exact)

    def test_single_strike_exact_matches_weighted(self):
        from server.services.sequential_compute import _layer_intrinsic_payoff
        layer = {
            "call_strike": 110,
            "put_strike": 90,
            "shares_covered": 1000,
            "call_legs": [
                {"strike": 110, "contracts": 10, "premium": 3.0, "iv": 0.25},
            ],
            "put_legs": [
                {"strike": 90, "contracts": 10, "premium": 2.0, "iv": 0.25},
            ],
        }
        layer_no_legs = {
            "call_strike": 110,
            "put_strike": 90,
            "shares_covered": 1000,
        }
        for ST in [80, 90, 100, 110, 120]:
            exact = _layer_intrinsic_payoff(ST, layer)
            weighted = _layer_intrinsic_payoff(ST, layer_no_legs)
            assert exact == pytest.approx(weighted), f"Mismatch at ST={ST}"

    def test_multi_strike_bs_mtm_collar(self):
        from server.services.sequential_compute import _layer_bs_mtm
        layer = {
            "call_strike": 110,
            "put_strike": 90,
            "call_iv": 0.25,
            "put_iv": 0.25,
            "shares_covered": 200,
            "call_legs": [
                {"strike": 100, "contracts": 1, "premium": 3.0, "iv": 0.20},
                {"strike": 120, "contracts": 1, "premium": 2.0, "iv": 0.30},
            ],
            "put_legs": [
                {"strike": 85, "contracts": 1, "premium": 1.5, "iv": 0.22},
                {"strike": 95, "contracts": 1, "premium": 2.5, "iv": 0.28},
            ],
        }
        ST, r, q, T = 100, 0.05, 0.01, 0.5
        result = _layer_bs_mtm(ST, layer, r, q, T)
        expected = 0.0
        expected += -bs_call(ST, 100, r, q, 0.20, T) * 100
        expected += -bs_call(ST, 120, r, q, 0.30, T) * 100
        expected += bs_put(ST, 85, r, q, 0.22, T) * 100
        expected += bs_put(ST, 95, r, q, 0.28, T) * 100
        assert result == pytest.approx(expected)

    def test_multi_strike_call_bs_mtm(self):
        from server.services.sequential_compute import _call_layer_bs_mtm
        layer = {
            "call_strike": 110,
            "call_iv": 0.25,
            "shares_covered": 200,
            "call_legs": [
                {"strike": 100, "contracts": 1, "premium": 3.0, "iv": 0.20},
                {"strike": 120, "contracts": 1, "premium": 2.0, "iv": 0.30},
            ],
        }
        ST, r, q, T = 100, 0.05, 0.01, 0.5
        result = _call_layer_bs_mtm(ST, layer, r, q, T)
        expected = -bs_call(ST, 100, r, q, 0.20, T) * 100 + -bs_call(ST, 120, r, q, 0.30, T) * 100
        assert result == pytest.approx(expected)

    def test_parse_layers_stores_exact_legs(self):
        from server.services.sequential_compute import parse_layers
        legs = [
            _make_leg("put", "long", 85, 5, 1.5, iv=0.22, expiration="2026-06-19"),
            _make_leg("put", "long", 95, 5, 2.5, iv=0.28, expiration="2026-06-19"),
            _make_leg("call", "short", 100, 5, 3.0, iv=0.20, expiration="2026-06-19"),
            _make_leg("call", "short", 120, 5, 2.0, iv=0.30, expiration="2026-06-19"),
        ]
        layers, _ = parse_layers(legs, 1000)
        assert len(layers) == 1
        assert len(layers[0]["call_legs"]) == 2
        assert len(layers[0]["put_legs"]) == 2
        assert layers[0]["call_legs"][0]["strike"] in (100, 120)

    def test_bs_mtm_fallback_without_legs(self):
        from server.services.sequential_compute import _layer_bs_mtm
        layer = {
            "call_strike": 110,
            "put_strike": 90,
            "call_iv": 0.25,
            "put_iv": 0.25,
            "shares_covered": 1000,
        }
        result = _layer_bs_mtm(100, layer, 0.05, 0.01, 0.5)
        expected = (-bs_call(100, 110, 0.05, 0.01, 0.25, 0.5) + bs_put(100, 90, 0.05, 0.01, 0.25, 0.5)) * 1000
        assert result == pytest.approx(expected)

    def test_call_bs_mtm_fallback_without_legs(self):
        from server.services.sequential_compute import _call_layer_bs_mtm
        layer = {
            "call_strike": 110,
            "call_iv": 0.25,
            "shares_covered": 1000,
        }
        result = _call_layer_bs_mtm(100, layer, 0.05, 0.01, 0.5)
        expected = -bs_call(100, 110, 0.05, 0.01, 0.25, 0.5) * 1000
        assert result == pytest.approx(expected)

    def test_parse_call_layers_stores_exact_legs(self):
        from server.services.sequential_compute import parse_call_layers
        legs = [
            _make_leg("call", "short", 100, 5, 3.0, iv=0.20, expiration="2026-06-19"),
            _make_leg("call", "short", 120, 5, 2.0, iv=0.30, expiration="2026-06-19"),
        ]
        layers = parse_call_layers(legs, 1000)
        assert len(layers) == 1
        assert len(layers[0]["call_legs"]) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
