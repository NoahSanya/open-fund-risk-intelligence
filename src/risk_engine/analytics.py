"""Observable holdings metrics, a linear stress and realised return risk."""

from collections import defaultdict
from math import fsum, sqrt
from statistics import covariance, variance


EQUITY = frozenset({"EC", "EP"})
DEBT = frozenset({"DBT", "LON", "ABS-MBS", "ABS-ABCP", "ABS-CBDO", "ABS-O"})
DERIVATIVE_ASSETS = frozenset({"DE", "DC", "DCR", "DFE", "DIR", "DO", "DCO"})


def is_derivative(row: dict) -> bool:
    return row["derivative_category"] not in {"", "N/A", "NA"} or row["asset_category"] in DERIVATIVE_ASSETS


def snapshot_metrics(rows: list[dict], shocks: dict[str, float]) -> dict:
    rows_with_weight = [row for row in rows if row["nav_percent"] is not None]
    gross = fsum(abs(row["nav_percent"]) for row in rows_with_weight)
    issuers = defaultdict(float)
    buckets = defaultdict(float)
    uncovered_stress = defaultdict(float)
    stress = defaultdict(float)
    known_restricted_gross = restricted = derivative = simple_equity = simple_debt = 0.0
    for row in rows_with_weight:
        weight = row["nav_percent"]
        absolute_weight = abs(weight)
        bucket = row["asset_category"] or "UNREPORTED"
        payoff = row["payoff_profile"]
        derivative_mark = is_derivative(row)
        name = " ".join(row["issuer_name"].casefold().split())
        if name and name not in {"n/a", "na", "none", "unknown"}:
            issuers[name] += absolute_weight
        buckets[bucket] += absolute_weight
        if row["restricted"] in {"Y", "N"}:
            known_restricted_gross += absolute_weight
            if row["restricted"] == "Y":
                restricted += absolute_weight
        if derivative_mark:
            derivative += absolute_weight
            uncovered_stress["derivative_mark"] += absolute_weight
        elif payoff not in {"LONG", "SHORT"}:
            uncovered_stress["unknown_direction"] += absolute_weight
        else:
            if payoff == "LONG" and weight >= 0:
                if bucket in EQUITY:
                    simple_equity += weight
                elif bucket in DEBT:
                    simple_debt += weight
            if bucket not in shocks:
                uncovered_stress["unmapped_category"] += absolute_weight
            elif payoff == "LONG" and weight < 0:
                uncovered_stress["inconsistent_long_value"] += absolute_weight
            else:
                direction = -1 if payoff == "SHORT" else 1
                stress[bucket] += direction * absolute_weight * shocks[bucket] / 100
    ranked = sorted(issuers.items(), key=lambda pair: (-pair[1], pair[0]))
    named = fsum(issuers.values())
    excluded = fsum(uncovered_stress.values())
    covered = max(0.0, gross - excluded)
    return {
        "coverage": {
            "holding_rows": len(rows),
            "missing_weight_rows": len(rows) - len(rows_with_weight),
            "absolute_reported_mark_percent_of_nav": gross,
            "signed_reported_mark_percent_of_nav": fsum(row["nav_percent"] for row in rows_with_weight),
        },
        "issuer_concentration": {
            "issuer_name_coverage_percent": min(100, 100 * named / gross) if gross else None,
            "issuer_hhi": fsum((value / named) ** 2 for value in issuers.values()) if named else None,
            "top_5_share_of_named_marks_percent": 100 * fsum(x[1] for x in ranked[:5]) / named if named else None,
            "top_5_issuers": [{"issuer": name, "absolute_mark_percent_of_nav": value}
                              for name, value in ranked[:5]],
        },
        "asset_category_absolute_mark_percent_of_nav": dict(buckets),
        "observable_direct_long_percent_of_nav": {"equity": simple_equity, "debt": simple_debt},
        "liquidity_proxies": {
            "restricted_mark_percent_of_nav": restricted if known_restricted_gross else None,
            "restriction_flag_coverage_percent": min(100, 100 * known_restricted_gross / gross) if gross else None,
            "short_term_vehicle_mark_percent_of_nav": buckets.get("STIV", 0.0) if rows_with_weight else None,
            "derivative_mark_percent_of_nav": derivative if rows_with_weight else None,
        },
        "stress": {
            "scenario_price_shock_percent": shocks,
            "covered_mark_share_percent": min(100.0, 100 * covered / gross) if gross else None,
            "excluded_absolute_mark_percent_of_nav": dict(uncovered_stress),
            "partial_impact_percent_of_nav": fsum(stress.values()) if stress else None,
            "contribution_percent_of_nav": dict(stress),
        },
    }


def return_risk(returns: dict, minimum: int) -> dict:
    series = sorted(returns)
    months_by_series = {
        item: {month for month, record in returns[item].items() if record["return_decimal"] is not None}
        for item in series
    }
    shared = sorted(set.intersection(*months_by_series.values())) if series else []
    result = {
        "frequency": "monthly",
        "annualisation_factor": 12,
        "min_observations": minimum,
        "common_months": shared,
        "monthly_covariance_decimal_squared": None,
        "annualised_volatility_percent": {},
        "observations_by_series": {item: len(months) for item, months in months_by_series.items()},
    }
    for item, available in months_by_series.items():
        vector = [returns[item][month]["return_decimal"] for month in sorted(available)]
        result["annualised_volatility_percent"][item] = (
            100 * sqrt(12 * variance(vector)) if len(vector) >= minimum else None
        )
    if len(shared) >= minimum:
        vectors = {item: [returns[item][month]["return_decimal"] for month in shared] for item in series}
        result["monthly_covariance_decimal_squared"] = {
            x: {y: covariance(vectors[x], vectors[y]) for y in series} for x in series
        }
    result["covariance_status"] = "estimated" if len(shared) >= minimum else "insufficient_overlap"
    return result


def alerts(metrics: dict, thresholds: dict[str, float]) -> list[dict]:
    available = {
        "top_5_share_of_named_marks_percent": metrics["issuer_concentration"]["top_5_share_of_named_marks_percent"],
        "restricted_mark_percent_of_nav": metrics["liquidity_proxies"]["restricted_mark_percent_of_nav"],
    }
    return [
        {"metric": name, "value": value, "threshold": threshold,
         "status": "insufficient_evidence" if value is None else (
             "triggered" if value >= threshold else "below_threshold")}
        for name, threshold in sorted(thresholds.items())
        for value in [available[name]]
    ]
