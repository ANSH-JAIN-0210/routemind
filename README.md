# RouteMind — Self-Optimizing LLM Gateway v1.0

A research release and interactive routing-control lab. An experimental quality-aware routing layer designed to use LiteLLM's Python SDK for provider calls. This is an independent extension, **not a fork or upstream contribution yet**. Base project: https://github.com/BerriAI/litellm. The SDK and provider integration are optional; no provider credentials or LLM calls are required for the replay demo.

## Quick start (Python 3.10+)
```bash
python -m unittest discover -s tests -v
python -m routemind.replay --output results/replay.json
python -m research.multi_seed
```

Outputs: aggregate JSON and per-request JSONL traces. The bundled results are **synthetic simulated outcomes**, not actual model inference. Costs are abstract units and latency values are assigned, not measured.

## Approach
1. Classify request into a coarse context (general, code, math, reasoning).
2. Maintain discounted Beta evidence per context/model; compute posterior mean minus a configurable standard-deviation penalty (a heuristic, not a calibrated confidence guarantee).
3. Filter models on estimated request budget and latency, choose cheapest candidate above the quality floor; otherwise best estimated candidate, explicitly marked below floor.
4. Update from external correctness feedback only. Replay uses delayed, partially observed selected-model labels after a full-label calibration prefix.
5. Evaluate against fixed cheapest/strongest, random, static calibrated policy, and an oracle (not deployable).

## Local gateway (optional)
```bash
pip install -e '.[gateway]'
export ROUTEMIND_KEY='replace-with-a-local-secret'
export ROUTEMIND_MODELS='[{"name":"openai/your-model-id","cost":0.01,"latency_ms":2000}]'
uvicorn routemind.gateway:app --host 127.0.0.1 --port 8080
```
POST /route with Authorization: Bearer <key> and JSON {"prompt":"Explain SQL indexes","max_estimated_cost":0.02,"max_estimated_latency_ms":3000}. Default is plan-only. Set ROUTEMIND_ENABLE_LIVE=1 and provider credentials only when ready to incur actual inference charges. POST /feedback with request_id and boolean success. Label feedback once; unscored records are bounded and in memory. Restart loses online state. The optional provider call returns usage, not a billed-cost guarantee. The model cost/latency limits are estimates, not hard provider-side enforcement. No streaming, tools, multi-turn context, or automatic response-quality judge yet. Do not expose to the public.

## Actual model evaluation
Use a licensed public benchmark (e.g. a curated exact-answer subset) and provide JSONL rows with unique id, prompt, answer, phase (warmup/stable/shift). Use a disjoint temporal or domain shift test; do not reuse held-out answers for training.
```bash
python -m routemind.collect --dataset dataset.jsonl --models prices.json --output outcomes.csv --max-calls 300 --max-estimated-total 1
# add --execute only after reviewing call count, provider billing and price assumptions
python -m routemind.replay --csv outcomes.csv --models models.json --output results/real_replay.json
```
prices.json: list of objects with name, cost (estimated per-request upper bound), latency_ms (estimated), input_price_per_million, output_price_per_million (same currency). models.json: same list without the two prices. Collector deliberately uses exact normalized answers, not a general LLM judge. Aborted partial matrices must be completed or excluded with documented missingness; the replay rejects incomplete queries.

CSV import columns: id,prompt,phase,model,success (0/1),cost,latency_ms. For actual published data, map consistently and preserve provenance; never invent missing latency or cost. See research/PROTOCOL.md.

## Limitations
The first policy has no exploration beyond chosen-model feedback; it can get stuck after drift and may require shadow calibration or constrained exploration. Confidence estimates are heuristic and can be miscalibrated. Calibration costs are excluded from replay totals; measure and amortize them in actual comparison. Cost/latency estimates are fixed in v0.1. Actual API inference, external benchmark replay, persistent state, upstream baseline comparison and publication are pending.

## v0.2 — Published model-outcome replay (SPROUT)
Run `pip install pyarrow`, download the official validation and test parquet files from https://huggingface.co/datasets/CARROT-LLM-Routing/SPROUT (data directory) and run:
```bash
python -m research.sprout_replay --validation validation-00000-of-00001.parquet --test test-00000-of-00001.parquet
```
The replay evaluates three model IDs with original judge scores and token counts, using disjoint validation and test keys. Dataset name is an available context label, not a learned prompt classifier; domain-block ordering is controlled, not natural temporal drift. Score >= 0.8 defines success. Historical-style price scenario is explicit, not actual billing; measured latency is unavailable. Validate the raw file hashes against results/sprout_replay.json. See research/SPROUT_REPORT.md. Raw third-party records are not bundled.

## v0.3 — Routing release control plane

RouteMind now audits *changes* to a routing policy, rather than simply choosing
the cheapest candidate. Declare a baseline, candidate map, critical slices and
loss/cost contract. A paired, held-out audit keeps unproven or regressed slices
on the baseline; a persistent shadow monitor revokes an approved route when
fixed-window evidence shows degradation. A versioned release digest and
transactional idempotent event ledger support reproducible decisions.

```bash
python -m research.release_stress
python -m unittest discover -s tests -v
python -m routemind.control --help
```

The synthetic stress run uses 100,000 audit + 100,000 independent test pairs
and injects a 400-pair drift window. In the constructed scenario it rejects a
minority-slice regression and cuts scenario cost by 76% versus the fixed
baseline. See [report](research/RELEASE_REPORT.md) and
[raw aggregate results](results/release_stress.json). No new LLM inference.

Operator workflow:
```bash
python -m routemind.control audit --config contract.json --pairs audit.jsonl --output release.json
python -m routemind.control install --db release.sqlite --report release.json
python -m routemind.control decide --db release.sqlite --release RELEASE_ID --slice code
python -m routemind.control observe --db release.sqlite --release RELEASE_ID --pairs shadow.jsonl
```

Config JSON has contract (slices array plus optional Contract fields), baseline
and candidate (slice-to-model maps). Each JSONL row has event_id, slice,
baseline_model, candidate_model, baseline_ok, candidate_ok, baseline_cost,
candidate_cost. Use a *separate* frozen audit dataset, never training labels.
Use unique shadow IDs for fresh paired labels. Report digest is not a signature;
only install reports from trusted operators. SQLite stores IDs, hashes and
aggregates, not prompts or raw answers.

Gateway integration: set ROUTEMIND_RELEASE_ID and ROUTEMIND_RELEASE_DB in
addition to the normal local gateway configuration. The existing classifier
supplies one of general/code/math/reasoning; declare all served categories.
Release mode routes only to the approved/baseline model, rejecting missing
routes or models outside request estimates. No automatic shadow traffic or
billed calls are enabled by this mode. To replay actual published SPROUT labels:
```bash
python -m research.release_sprout --validation validation-00000-of-00001.parquet --test test-00000-of-00001.parquet
```
This runner requires the source data, not bundled; the v0.3 published-data
experiment is pending. See the report for statistical and operational limits.


## v1.0 — Research control plane and interactive lab

```bash
pip install fastapi uvicorn
python -m research.v1_benchmark
python -m unittest discover -s tests -v
uvicorn routemind.demo:app --host 0.0.0.0 --port 8080
```

Visit http://localhost:8080 for Time Machine, release comparison, workflow
optimizer, shadow planning and the published-outcome replay. API docs at /docs.
The public lab is stateless: no credentials, prompts or paid provider calls.
For the authenticated opt-in local gateway use the separate
`routemind.gateway:app` command above.

- Three independent cohorts: candidate construction, release audit and test.
- Per-slice counterfactual comparison and quality debt.
- Budgeted paired shadow plans; no automatic inference.
- Sequential workflow planner with cost, latency and additive failure bound.
- Provider circuit breaker in the local gateway, fail closed without bypassing
  an audited route.
- Public interactive dashboard and Docker packaging.

Five-seed synthetic migration benchmark: 150,000 rows, 50,000 held-out,
55% mean scenario saving, 92.174% gated vs 92.316% baseline success.
The separate prior SPROUT replay used published model outcomes, not newly
generated completions. See [v1 report](research/V1_REPORT.md) for limitations.
This is not a production-grade distributed service; no v1 live LLM calls or
customer traffic have been tested.
