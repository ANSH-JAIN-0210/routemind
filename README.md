# RouteMind — research prototype v0.1

An experimental quality-aware routing layer designed to use LiteLLM's Python SDK for provider calls. This is an independent extension, **not a fork or upstream contribution yet**. Base project: https://github.com/BerriAI/litellm. The SDK and provider integration are optional; no provider credentials or LLM calls are required for the replay demo.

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
