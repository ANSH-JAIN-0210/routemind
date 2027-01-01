# RouteMind v1.0 research release

## Research contribution
A control-plane prototype for deploying routing policy changes with evidence.
The release combines a three-cohort policy constructor, slice-aware paired
noninferiority audit, counterfactual comparison over complete outcome matrices,
persistent release revocation, budgeted shadow planning, local circuit breaking,
and a constrained sequential agent workflow planner.

The designs build on the prior SPROUT and LiteLLM experiments, not a claim that
all component techniques are novel. The public web application is an offline
interactive lab, separate from the authenticated opt-in local inference gateway.
It serves bundled benchmark aggregates and bounded stateless planning endpoints.

## Results
* v1 migration experiment: five seeds, 150,000 synthetic paired query rows across
  construction/audit/test, 50,000 held-out. Mean baseline success 92.316%,
  gated 92.174% (-0.142 percentage points); mean scenario saving 55%.
  Synthetic draws approximate task-specific model performance with correlated
  paired outcomes. Plan selection is constructed on disjoint IDs before audit;
  the held-out split is not used to select routes.
* v0.3 minority-slice stress experiment: 100,000 audit, 100,000 separate test.
  Strong baseline 91.914%, gated 92.417%; simulated cost saving 76%.
  A deliberately severe injected 400-pair shadow window revokes only the
  affected route; persisted state survives reopening SQLite.
* Prior SPROUT v0.2 replay: 6,637 published test outcomes, 6,636 validation
  rows. Fixed best validation model: 86.24% success, $33.16 scenario cost;
  static 85.64%, $10.68 (67.8% less scenario cost). This is a distinct
  previous published dataset replay, not evidence that v1 achieved the same
  savings. No new paid inference, no measured latency on SPROUT.

All numbers presented as research measurements or simulations, not customer
savings. No actual large-scale production requests were served in the experiment.
Costs exclude calibration, shadow evaluation and infra unless explicitly stated.

## Reproduction
```sh
python -m research.v1_benchmark
python -m research.release_stress
python -m unittest discover -s tests -v
pip install fastapi uvicorn
uvicorn routemind.demo:app --host 0.0.0.0 --port 8080
```
Inspect results/v1_benchmark.json, results/release_stress.json, and
results/sprout_replay.json. Re-execute SPROUT with the official parquet inputs
as described in the existing reports; they are not bundled.

## Limits
The v1.0 label is a research release, not enterprise GA. The SQLite controller
and circuit breaker are single-node. No distributed consensus or tenancy, no
provider SLA guarantee, no production traffic, no live v1 inference results.
No automatic shadow execution or policy deployment against real customers:
operators provide paired scores and approve installation. Shadow prioritization
is purposive, not representative audit sampling. Audit assumptions include
independent pairs and a predeclared contract; repeated tuning invalidates
bounds. Monitoring expiry remains window-based and does not detect stale/no
feedback until windows complete. The workflow model is sequential, with
caller-supplied estimates of latency, cost and risk, not a general DAG engine.
The released code intentionally does not send paid requests from the public
lab. Full distributed infrastructure, authentication and privacy governance
remain future production engineering work.
