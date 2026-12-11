# A/B Test Readout — Casual-Rider Membership Offer

> **Simulation disclosure:** the experiment was simulated (seeded) to
> demonstrate design + analysis. Population volumes are real, from the
> warehouse marts; conversions are not observed rider behaviour.

## Design
- Population: casual riders — 3,125,173 casual trips
  (17.14% of 18,233,578) over 154 days in the loaded month.
- Baseline conversion assumed: 2.0%;
  MDE 10% relative, alpha 0.05, power 0.80
  → **80,682 riders per arm**.

## Result (simulated)
- Control: 1,543/80,682 = 1.91%
- Treatment: 1,831/80,682 = 2.27%
- Relative lift: **18.66%**
  (95% CI on absolute lift: 0.0022 .. 0.0050)
- z = 5.011, p = 5.42e-07

## Guardrail
Trips per rider: control 3.097 vs treatment 3.114
(p = 0.0558) — no significant degradation.

## Conclusion
Statistically significant lift — ship recommendation would be justified if this were a real run.
