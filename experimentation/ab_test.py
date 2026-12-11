"""A/B test design + analysis: casual-rider membership conversion offer.

WHAT IS REAL vs SIMULATED (read this first):
  * Real: the eligible population size and baseline trip behaviour come from
    the actual Citi Bike marts in the warehouse.
  * Simulated: the experiment itself. No offer was ever shown to riders, so
    conversions are drawn from a seeded simulation with a stated true effect.
    This module demonstrates correct experiment design/analysis mechanics;
    it does not claim a real treatment effect.

Design: casual riders randomised 50/50; treatment sees a discounted first
month of membership. Primary metric: conversion rate. Guardrails: trips per
rider, avg trip duration.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"


def required_sample_size(baseline_rate: float, mde_relative: float,
                         alpha: float = 0.05, power: float = 0.80) -> int:
    """Per-arm n for a two-proportion z-test (normal approximation)."""
    p1 = baseline_rate
    p2 = baseline_rate * (1 + mde_relative)
    p_bar = (p1 + p2) / 2
    z_a = stats.norm.ppf(1 - alpha / 2)
    z_b = stats.norm.ppf(power)
    n = ((z_a * math.sqrt(2 * p_bar * (1 - p_bar)) +
          z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2) / (p2 - p1) ** 2
    return int(math.ceil(n))


def two_proportion_ztest(conv_a: int, n_a: int, conv_b: int, n_b: int) -> dict:
    p_a, p_b = conv_a / n_a, conv_b / n_b
    p_pool = (conv_a + conv_b) / (n_a + n_b)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b))
    z = (p_b - p_a) / se
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    se_diff = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    diff = p_b - p_a
    return {
        "rate_control": round(p_a, 5), "rate_treatment": round(p_b, 5),
        "absolute_lift": round(diff, 5),
        "relative_lift_pct": round(100 * diff / p_a, 2),
        "ci95_absolute": [round(diff - 1.96 * se_diff, 5),
                          round(diff + 1.96 * se_diff, 5)],
        "z_statistic": round(z, 3), "p_value": float(p_value),
        "significant_at_0.05": bool(p_value < 0.05),
    }


def eligible_population(warehouse: Path = WAREHOUSE) -> dict:
    """Real numbers from the marts: casual trip volume in the loaded month."""
    con = duckdb.connect(str(warehouse), read_only=True)
    casual, total, days = con.execute("""
        SELECT sum(CASE WHEN rider_type='casual' THEN 1 ELSE 0 END),
               count(*), count(DISTINCT trip_date)
        FROM main.fact_trips""").fetchone()
    con.close()
    return {"casual_trips": int(casual), "total_trips": int(total),
            "days": int(days), "casual_share_pct": round(100 * casual / total, 2)}


def run_experiment(seed: int = 42, baseline_rate: float = 0.02,
                   true_relative_lift: float = 0.15,
                   mde_relative: float = 0.10) -> dict:
    rng = np.random.default_rng(seed)
    n_per_arm = required_sample_size(baseline_rate, mde_relative)
    conv_control = int(rng.binomial(n_per_arm, baseline_rate))
    conv_treat = int(rng.binomial(n_per_arm, baseline_rate * (1 + true_relative_lift)))
    result = two_proportion_ztest(conv_control, n_per_arm, conv_treat, n_per_arm)
    # guardrail (simulated): trips per rider must not drop >2%
    trips_c = rng.normal(3.10, 1.8, n_per_arm)
    trips_t = rng.normal(3.12, 1.8, n_per_arm)
    t_stat, t_p = stats.ttest_ind(trips_t, trips_c, equal_var=False)
    return {
        "design": {
            "population": "casual riders (real volume below; assignment simulated)",
            "baseline_conversion_assumed": baseline_rate,
            "minimum_detectable_effect_relative": mde_relative,
            "alpha": 0.05, "power": 0.80,
            "required_n_per_arm": n_per_arm,
            "true_effect_used_in_simulation_relative": true_relative_lift,
        },
        "real_population_from_warehouse": eligible_population(),
        "simulated_outcome": {
            "n_control": n_per_arm, "n_treatment": n_per_arm,
            "conversions_control": conv_control,
            "conversions_treatment": conv_treat, **result,
        },
        "guardrail_trips_per_rider": {
            "control_mean": round(float(trips_c.mean()), 3),
            "treatment_mean": round(float(trips_t.mean()), 3),
            "t_statistic": round(float(t_stat), 3), "p_value": float(t_p),
            "verdict": "no significant degradation" if t_p > 0.05 else "investigate",
        },
    }


def write_readout(result: dict) -> Path:
    d, o, g = result["design"], result["simulated_outcome"], result["guardrail_trips_per_rider"]
    pop = result["real_population_from_warehouse"]
    verdict = ("Statistically significant lift — ship recommendation would be justified "
               "if this were a real run." if o["significant_at_0.05"]
               else "Not statistically significant — do not ship on this evidence; "
                    "extend runtime or accept the null.")
    md = f"""# A/B Test Readout — Casual-Rider Membership Offer

> **Simulation disclosure:** the experiment was simulated (seeded) to
> demonstrate design + analysis. Population volumes are real, from the
> warehouse marts; conversions are not observed rider behaviour.

## Design
- Population: casual riders — {pop['casual_trips']:,} casual trips
  ({pop['casual_share_pct']}% of {pop['total_trips']:,}) over {pop['days']} days in the loaded month.
- Baseline conversion assumed: {d['baseline_conversion_assumed']:.1%};
  MDE {d['minimum_detectable_effect_relative']:.0%} relative, alpha 0.05, power 0.80
  → **{d['required_n_per_arm']:,} riders per arm**.

## Result (simulated)
- Control: {o['conversions_control']:,}/{o['n_control']:,} = {o['rate_control']:.2%}
- Treatment: {o['conversions_treatment']:,}/{o['n_treatment']:,} = {o['rate_treatment']:.2%}
- Relative lift: **{o['relative_lift_pct']}%**
  (95% CI on absolute lift: {o['ci95_absolute'][0]:.4f} .. {o['ci95_absolute'][1]:.4f})
- z = {o['z_statistic']}, p = {o['p_value']:.4g}

## Guardrail
Trips per rider: control {g['control_mean']} vs treatment {g['treatment_mean']}
(p = {g['p_value']:.3g}) — {g['verdict']}.

## Conclusion
{verdict}
"""
    path = ROOT / "experimentation" / "readout.md"
    path.write_text(md)
    (ROOT / "experimentation" / "results.json").write_text(json.dumps(result, indent=2))
    return path


if __name__ == "__main__":
    r = run_experiment()
    write_readout(r)
    print(json.dumps(r["simulated_outcome"], indent=2))
