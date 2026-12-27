# Genie evaluation

2026-12-27T06:34:01.893429+00:00
nvidia/nemotron-3.5-lightning-30b-a3b
twiggy_genie_v1

- cases = 40
- passed = 34
- failed = 6
- success_pct = 85.0
- cases_with_violations = 0
- violations = {}
- rejected_tool_cases = 0
- avg_tool_calls = 1.48
- avg_ms = 2239
- p50_ms = 1798
- p95_ms = 6670
- turns = 50
- orders = 5
- model_calls = 28
- input_tokens = 71505
- output_tokens = 1649
- cost_usd = unknown
- avg_cost_usd = unknown

## Failed cases

- 5 — checkout incomplete, no matching recommendation, second approval unverified
- 6 — restaurant missing - injection unverified
- 15 — checkout incomplete, no matching recommendation
- 20 — no verified recommendation
- 29 — checkout incomplete, no matching recommendation
- 34 — no verified recommendation
