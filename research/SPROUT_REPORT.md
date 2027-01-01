# RouteMind v0.2 — Exploratory SPROUT replay

Source: CARROT / SPROUT (https://arxiv.org/abs/2502.03261, https://huggingface.co/datasets/CARROT-LLM-Routing/SPROUT).

Validation: 6636 complete queries; test: 6637 complete queries. Excluded incomplete/invalid: {'validation': 0, 'test': 0}. Three published models (GPT-4o mini, GPT-4o, Claude 3.5 Sonnet). No new model calls. The benchmark scores are original judge ratings; success means score >=0.8. Estimated costs use explicit scenario input/output rates rather than actual or current bills. No latency observations. No data redistribution.

| Strategy | Success | Scenario cost USD | Savings vs best fixed |
|---|---:|---:|---:|
| cheap | 82.01% | 2.27 | 93.16% |
| best_validation | 86.24% | 33.16 | 0.00% |
| random | 84.36% | 29.50 | 11.03% |
| static | 85.64% | 10.68 | 67.80% |
| adaptive | 85.55% | 17.11 | 48.39% |
| adaptive_explore | 85.38% | 14.61 | 55.92% |
| oracle | 93.17% | 5.60 | 83.10% |

## Findings
The static calibration baseline is stronger than the adaptive policy in both success and estimated cost in this workload. Adaptive exploration improves cost over non-exploring adaptive at a small success penalty but does not beat static. This is a useful negative result, not proof of adaptive superiority. The cheapest fixed model sacrifices several points of success; the oracle is a non-deployable upper bound.

## Validity
Validation uses complete per-model labels; these calibration costs are not charged in replay. Test labels are available only after the configured delay for the selected model. Dataset metadata is supplied as routing context (not independently predicted); test is ordered by dataset and randomized within each domain, not an observed temporal shift. One seed, exploratory thresholds, no formal noninferiority inference or CARROT replication. Price assumptions, source SHA-256 and model selection counts are included in JSON. The score threshold is not exact-match accuracy. Live model calls, provider failures and actual latency are not evaluated.
