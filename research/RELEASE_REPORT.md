# RouteMind v0.3 — Evidence-gated routing releases

## Research question

Can a gateway avoid deploying cheap routes that fail minority workloads, then
revoke a specific route when fresh paired shadow evaluations detect deterioration?
Routing cost and quality are not enough: the decision to **ship** a policy needs
independent evidence, and a deployed route needs a reversible lifecycle.

Related work: [RouteLLM](https://arxiv.org/abs/2406.18665),
[CARROT](https://arxiv.org/abs/2502.03261), and LiteLLM/Portkey gateway routing.
This is a system design and research prototype, not a claim of first invention.

## Protocol

Freeze the baseline and candidate model map, task slices, loss allowance, cost
saving threshold and significance budget before inspecting audit outcomes.
Supply held-out paired binary task judgments per request and observed or
scenario costs. For each slice, a paired difference is in [-1,1]; the
one-sided lower bound is mean difference minus sqrt(2 log(S/alpha)/n).
Bonferroni controls the family of predeclared slice bounds under independent
sampling. A changed route is approved only if its bound exceeds the negative
loss tolerance, its sample count is sufficient, and its empirical cost saving
passes. A second gate checks the partial policy's aggregate scenario saving.

Monitor fixed non-overlapping paired windows using an upper bound with a
separate significance budget across slices and a finite window horizon.
Evidence of excessive loss revokes only that slice. The horizon expires
even a healthy release after the specified number of windows, requiring a
new independently audited release. This is not a time-based expiry: absent
feedback can stall detection. The controller never sends shadow calls itself.
An operator must schedule approved paired sampling and feed independent labels.

## Controlled experiment

Seed 42, 100,000 audit pairs and 100,000 independently sampled test pairs.
Four synthetic slices: general 50%, code 30%, math 15%, reasoning 5%.
The strong model succeeds with probability .92; cheap .925 in the first
three slices and .72 in reasoning. Both outcomes share a uniform draw; this
deliberately models correlated paired outcomes, not actual model behavior.
Scenario per-request costs: strong .01, cheap .002 arbitrary units.
Five-percentage-point permitted loss, 10% cost saving threshold.

| Independent test policy | Success | Cost units | Reasoning success |
|---|---:|---:|---:|
| Strong baseline | 91.914% | 1000 | 91.74% |
| Unrestricted cheap | 91.445% | 200 | 72.30% |
| Evidence-gated partial policy | 92.417% | 240 | 91.74% |

In this constructed scenario the controller retains baseline on reasoning and
saves 76% versus the fixed baseline. On 400 new deliberately catastrophic
general-slice shadow events, it revokes the general route while leaving code
unchanged. The revoked state is verified after reopening SQLite. This is a
functional stress experiment, not evidence of production cost reductions.

## Reproducibility and limits

Run python -m research.release_stress and inspect results/release_stress.json.
The optional release_sprout runner splits published validation outcomes into
construction and audit partitions before evaluating frozen policies on test.
It requires the original parquet inputs; this release has not executed that
runner on published data. Do not promote results from the synthetic demo as
live inference or production metrics.

The confidence bounds assume independent pairs and predeclared sampling;
correlated requests, repeated auditing/tuning, biased labels, or traffic
selection can invalidate them. Cost savings are empirical and exclude shadow
cost; no latency inference. The SQLite ledger is one-node, not distributed.
Hashes detect accidental modification, not malicious report authors. Access
control, durable shadow scheduling, label provenance, time-based stale-data
expiry, distributed transactions, OpenAI-compatible streaming and real
provider tests are future work. Gateway model identifiers must match the
frozen map, including version where available. Provider model drift still
requires sampling. The routing API remains a local prototype, not production-ready.
