from datetime import date, datetime
from server.services.pricing import (
    year_fraction, greeks, prob_itm, compute_payoff_grid,
    compute_net_premium, compute_key_metrics, early_exercise_risk,
    check_constructive_sale, check_qcc, interpolate_rate,
    detect_strategy_type, has_downside_hedge, compute_scenario_analysis,
    compute_probability_zones, CONTRACT_MULTIPLIER, log_report_debug
)
from server.services.sequential_compute import (
    detect_sequential_collar, parse_layers, validate_sequential,
    compute_program_metrics, compute_coverage_rolloff,
    compute_horizon_scenario, compute_horizon_grid,
    compute_path_summary, compute_horizon_probabilities,
    enrich_collar_layers_prob,
    parse_call_layers, compute_call_program_metrics, compute_income_rolloff,
    compute_call_horizon_scenario, compute_call_horizon_grid,
    compute_call_path_summary, compute_call_horizon_probabilities,
)
import logging

logger = logging.getLogger(__name__)


def compute_options(position: dict, legs: list, settings: dict, curve_data: dict = None) -> dict:
    S = position.get("spot_price", 100)
    Q = position.get("shares", 100)
    q = position.get("dividend_yield", 0) or 0
    ticker = position.get("ticker", "")

    if settings.get("dividend_yield_override") is not None:
        q = settings["dividend_yield_override"]

    overrides = []
    if settings.get("dividend_yield_override") is not None:
        overrides.append(f"Dividend yield override: {settings['dividend_yield_override']:.2%}")

    leg_dicts = []
    for leg in legs:
        exp_date = leg["expiration"] if isinstance(leg["expiration"], date) else date.fromisoformat(str(leg["expiration"]))
        leg_dicts.append({
            "option_type": leg["option_type"],
            "side": leg["side"],
            "strike": leg["strike"],
            "contracts": leg["contracts"],
            "premium": leg["premium"],
            "iv": leg.get("iv", 0.30),
            "expiration": str(exp_date),
        })

    cost_basis = position.get("cost_basis")
    strategy_type = detect_strategy_type(leg_dicts, shares=Q)

    unique_expirations = set(l["expiration"] for l in leg_dicts)
    is_sequential = strategy_type in (
        "Sequential Collar Overlay", "Sequential Covered Call", "Partial Sequential Covered Call"
    )

    if strategy_type == "Sequential Collar Overlay":
        _pre_layers, _pre_warnings = parse_layers(leg_dicts, Q)
    elif strategy_type in ("Sequential Covered Call", "Partial Sequential Covered Call"):
        _pre_call_layers = parse_call_layers(leg_dicts, Q)

    if curve_data is None:
        from server.services.market_data import get_treasury_curve
        curve_data = get_treasury_curve()

    processed_legs = []
    for leg_dict, leg in zip(leg_dicts, legs):
        exp_date = leg["expiration"] if isinstance(leg["expiration"], date) else date.fromisoformat(str(leg["expiration"]))
        T = year_fraction(date.today(), exp_date)
        r = interpolate_rate(curve_data.get("maturities", []), curve_data.get("rates", []), T)
        processed_legs.append({
            **leg,
            "T": T,
            "r": r,
            "expiration": str(exp_date),
        })

    net_premium = compute_net_premium(leg_dicts)

    is_mixed_non_sequential = len(unique_expirations) > 1 and not is_sequential

    if is_mixed_non_sequential:
        grid = []
        metrics = {}
    else:
        grid = compute_payoff_grid(
            S, leg_dicts, Q,
            cost_basis=cost_basis,
        )
        metrics = compute_key_metrics(S, leg_dicts, Q, grid, net_premium, cost_basis=cost_basis, strategy_type=strategy_type)

    greeks_list = []
    agg = {"delta": 0.0, "gamma": 0.0, "vega": 0.0, "theta_daily": 0.0}
    for i, leg in enumerate(processed_legs):
        g = greeks(S, leg["strike"], leg["r"], q, leg.get("iv", 0.30), leg["T"], leg["option_type"])
        sign = 1 if leg["side"] == "long" else -1
        n = leg["contracts"]
        m = CONTRACT_MULTIPLIER
        pos_greeks = {
            "label": f"Leg {i+1}: {leg['side'].title()} {n} {leg['option_type'].title()} K={leg['strike']}",
            "delta": sign * n * m * g["delta"],
            "gamma": sign * n * m * g["gamma"],
            "vega": sign * n * m * g["vega"],
            "theta_daily": sign * n * m * g["theta_daily"],
        }
        greeks_list.append(pos_greeks)
        agg["delta"] += pos_greeks["delta"]
        agg["gamma"] += pos_greeks["gamma"]
        agg["vega"] += pos_greeks["vega"]
        agg["theta_daily"] += pos_greeks["theta_daily"]

    underlying_greeks = {
        "label": "Underlying",
        "delta": float(Q),
        "gamma": 0.0,
        "vega": 0.0,
        "theta_daily": 0.0,
    }
    greeks_list.append(underlying_greeks)

    portfolio_delta = agg["delta"] + float(Q)
    greeks_list.append({
        "label": "Portfolio Total",
        "delta": portfolio_delta,
        "gamma": agg["gamma"],
        "vega": agg["vega"],
        "theta_daily": agg["theta_daily"],
    })

    early_ex = []
    for i, leg in enumerate(processed_legs):
        if leg["option_type"] == "call":
            dte = max(0, (date.fromisoformat(leg["expiration"]) - date.today()).days)
            ex = early_exercise_risk(
                S, leg["strike"], leg["premium"], q, leg["T"],
                leg["r"], leg.get("iv", 0.30), "call", dte
            )
            ex["label"] = f"Leg {i+1}: {leg['side'].title()} Call K={leg['strike']}"
            early_ex.append(ex)

    prob_called = None
    prob_put_exercise = None
    for leg in processed_legs:
        pi = prob_itm(S, leg["strike"], leg["r"], q, leg.get("iv", 0.30), leg["T"], leg["option_type"])
        if leg["option_type"] == "call" and leg["side"] == "short":
            if prob_called is None or pi > prob_called:
                prob_called = pi
        if leg["option_type"] == "put" and leg["side"] == "long":
            if prob_put_exercise is None or pi > prob_put_exercise:
                prob_put_exercise = pi

    metrics["prob_called"] = prob_called
    metrics["prob_put_exercise"] = prob_put_exercise

    warn_list = []
    if has_downside_hedge(leg_dicts):
        put_strikes = [l["strike"] for l in leg_dicts if l["option_type"] == "put" and l["side"] == "long"]
        if put_strikes:
            highest_put = max(put_strikes)
            protection_pct = (S - highest_put) / S if S > 0 else 0
            if check_constructive_sale(protection_pct, settings.get("constructive_sale_threshold", -0.075)):
                warn_list.append({
                    "type": "1259",
                    "message": f"Warning: Long put at ${highest_put:,.0f} provides downside protection of {protection_pct:.1%} "
                               f"which may trigger Section 1259 constructive sale rules. "
                               f"Threshold: {abs(settings.get('constructive_sale_threshold', -0.075)):.1%}."
                })

    for i, leg in enumerate(processed_legs):
        if leg["option_type"] == "call" and leg["side"] == "short":
            dte = max(0, (date.fromisoformat(leg["expiration"]) - date.today()).days)
            if check_qcc(S, leg["strike"], settings.get("qcc_itm_threshold", 0.05), dte, settings.get("qcc_dte_threshold", 30)):
                warn_list.append({
                    "type": "QCC",
                    "message": f"QCC Warning: Leg {i+1} short call at K={leg['strike']} is ITM > {settings.get('qcc_itm_threshold', 0.05):.0%} "
                               f"with DTE={dte} < {settings.get('qcc_dte_threshold', 30)} days."
                })

    prob_data = []
    for i, leg in enumerate(processed_legs):
        pi = prob_itm(S, leg["strike"], leg["r"], q, leg.get("iv", 0.30), leg["T"], leg["option_type"])
        prob_data.append({
            "label": f"Leg {i+1}: {leg['side'].title()} {leg['option_type'].title()} K={leg['strike']}",
            "prob_itm": pi,
        })

    payoff_note = None
    if is_mixed_non_sequential:
        scenario_analysis = []
        payoff_note = (
            "Payoff grid, key metrics, and scenario analysis omitted for mixed-expiration structures. "
            "Terminal payoff assumes all legs expire simultaneously, which is not valid when expirations differ. "
            "For sequential programs, see horizon-specific analysis."
        )
    else:
        scenario_analysis = compute_scenario_analysis(S, leg_dicts, Q, cost_basis=cost_basis)

    probability_zones_note = None

    if is_mixed_non_sequential:
        probability_zones = []
        probability_zones_note = (
            "Probability zone analysis omitted for mixed-expiration structures. "
            "Averaging time-to-expiration across different maturities is not mathematically coherent. "
            "For sequential programs, see horizon-specific probability tables."
        )
    else:
        avg_iv = sum(l.get("iv", 0.30) for l in processed_legs) / len(processed_legs) if processed_legs else 0.30
        avg_r = sum(l.get("r", 0.04) for l in processed_legs) / len(processed_legs) if processed_legs else 0.04
        avg_T = sum(l.get("T", 0.25) for l in processed_legs) / len(processed_legs) if processed_legs else 0.25
        probability_zones = compute_probability_zones(S, leg_dicts, avg_r, q, avg_iv, avg_T, strategy_type=strategy_type)

    key_dates = []
    for i, leg in enumerate(processed_legs):
        exp_date = leg["expiration"]
        dte = max(0, (date.fromisoformat(exp_date) - date.today()).days)
        key_dates.append({
            "label": f"Leg {i+1}: {leg['side'].title()} {leg['option_type'].title()} K={leg['strike']}",
            "expiration": exp_date,
            "dte": dte,
        })

    log_report_debug(strategy_type, position, leg_dicts, metrics)

    result = {
        "position": {**position, "data_source": "Yahoo Finance"},
        "legs": leg_dicts,
        "metrics": metrics,
        "grid": grid,
        "greeks": greeks_list,
        "early_exercise": early_ex,
        "warnings": warn_list,
        "prob_itm": prob_data,
        "curve_data": curve_data,
        "overrides": overrides,
        "settings": settings,
        "strategy_type": strategy_type,
        "scenario_analysis": scenario_analysis,
        "probability_zones": probability_zones,
        "probability_zones_note": probability_zones_note,
        "payoff_note": payoff_note,
        "key_dates": key_dates,
        "timestamp": datetime.now().isoformat(),
    }

    if strategy_type == "Sequential Collar Overlay":
        layers, layer_warnings = parse_layers(leg_dicts, Q)
        total_net_premium = sum(l["net_premium"] for l in layers)

        avg_r = sum(l.get("r", 0.04) for l in processed_legs) / len(processed_legs) if processed_legs else 0.04

        enrich_collar_layers_prob(layers, S, avg_r, q)

        program_metrics_data = compute_program_metrics(layers, Q, S)
        coverage_rolloff_data = compute_coverage_rolloff(layers, Q)
        path_summary_data = compute_path_summary(layers, Q)

        expirations = sorted(set(l["expiration"] for l in layers))
        horizon_scenarios = {}
        horizon_grids = {}
        horizon_probabilities = {}

        for exp in expirations:
            horizon_scenarios[exp] = compute_horizon_scenario(
                S, layers, Q, total_net_premium, cost_basis, exp,
                r=avg_r, q=q,
            )
            horizon_grids[exp] = compute_horizon_grid(
                S, layers, Q, total_net_premium, cost_basis, exp,
                r=avg_r, q=q,
            )
            horizon_probabilities[exp] = compute_horizon_probabilities(
                S, layers, avg_r, q, exp
            )

        result["layers"] = layers
        if layer_warnings:
            for w in layer_warnings:
                result["warnings"].append({"type": "layer_mismatch", "message": w})
        result["layer_warnings"] = layer_warnings
        result["program_metrics"] = program_metrics_data
        result["coverage_rolloff"] = coverage_rolloff_data
        result["path_summary"] = path_summary_data
        result["horizon_scenarios"] = horizon_scenarios
        result["horizon_grids"] = horizon_grids
        result["horizon_probabilities"] = horizon_probabilities

    if strategy_type in ("Sequential Covered Call", "Partial Sequential Covered Call"):
        call_layers = parse_call_layers(leg_dicts, Q)
        total_call_premium = sum(l["net_premium"] for l in call_layers)

        call_pm = compute_call_program_metrics(call_layers, Q, S)
        income_rolloff_data = compute_income_rolloff(call_layers, Q)
        call_path_data = compute_call_path_summary(call_layers, Q)

        expirations = sorted(set(l["expiration"] for l in call_layers))
        call_horizon_scenarios = {}
        call_horizon_grids = {}
        call_horizon_probs = {}

        avg_r = sum(l.get("r", 0.04) for l in processed_legs) / len(processed_legs) if processed_legs else 0.04

        for exp in expirations:
            call_horizon_scenarios[exp] = compute_call_horizon_scenario(
                S, call_layers, Q, total_call_premium, cost_basis, exp,
                r=avg_r, q=q,
            )
            call_horizon_grids[exp] = compute_call_horizon_grid(
                S, call_layers, Q, total_call_premium, cost_basis, exp,
                r=avg_r, q=q,
            )
            call_horizon_probs[exp] = compute_call_horizon_probabilities(
                S, call_layers, avg_r, q, exp
            )

        result["call_layers"] = call_layers
        result["call_program_metrics"] = call_pm
        result["income_rolloff"] = income_rolloff_data
        result["call_path_summary"] = call_path_data
        result["call_horizon_scenarios"] = call_horizon_scenarios
        result["call_horizon_grids"] = call_horizon_grids
        result["call_horizon_probabilities"] = call_horizon_probs

    return result
