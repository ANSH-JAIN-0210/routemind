# Research protocol (v0.1; exploratory, not a novelty claim)

## Existing work
- LiteLLM router includes cost, latency, usage and custom routing: https://docs.litellm.ai/docs/router/learn/strategies
- RouteLLM: preference-trained model selection, https://arxiv.org/abs/2406.18665
- FrugalGPT: learned cascades, https://arxiv.org/abs/2305.05176
- LLMRouterBench: standardized benchmark and strong baseline comparisons, https://arxiv.org/abs/2601.07206 and https://github.com/ynulihao/LLMRouterBench
- LLMRouter: unified sequential routing framework, https://arxiv.org/abs/2608.06867

The base routing idea is prior art. Proposed experimental question: does discounted, confidence-penalized contextual quality feedback improve cost/quality tradeoffs after a distribution shift with delayed and missing labels? Novelty relative to existing uncertainty-aware online routing still requires a deeper systematic review.

## Proposed primary comparison
Pre-register a noninferiority threshold of 2 percentage points versus strongest fixed model and compare cost per successful answer. Secondary: accuracy by phase/domain, p95 time, failure and fallback counts, estimated vs actual cost, calibration overhead and worst-group accuracy. Report confidence intervals using paired query bootstrap and sensitivity across seeds. A negative result is valid.

1. Choose fixed models and freeze versions/config/price snapshot. Select licensed datasets with objective graders (e.g. exact-answer multiple choice and numeric answers). Use deterministic model settings where supported.
2. Construct train/calibration/test by query family/time/domain; no random splitting near duplicates. Plan stable and held-out shifted domains; record drift type.
3. Gather actual outputs once per model/query and record provenance, tokens, cost, measured latency, error, grading. For live latency comparisons randomize model order, concurrency and repeat trials. Offline replay is not live end-to-end latency.
4. Compare cheapest, strongest-by-calibration-score, random, static router, calibrated learned router (e.g. RouteLLM), LiteLLM cost/latency strategies and oracle. Current strongest proxy is highest-cost, so replace it with best calibration model for real experiments.
5. Freeze threshold and hyperparameters using calibration only. Ablate discounting, uncertainty penalty, delayed and sparse feedback, context features and exploration; report calibration and exploration costs. Feedback after decision is observed only for selected model, with explicit delay. Never use held-out labels for the current action.
6. Run at least ten independent seeds for synthetic checks, paired confidence intervals on real test queries, and report all results including failures. Do not treat synthetic numbers as LLM accuracy.
7. Compare with upstream feature and contribution guidelines; submit only if a concrete gap and tests are established.

## Milestones
- v0.1 independent routing core, optional LiteLLM adapter, synthetic replay, unit tests: implemented.
- v0.2 actual published-outcome ingestion and real LLM collection/verification; baseline replication.
- v0.3 calibrated risk bounds, active exploration, persistence, robustness tests and full ablations.
- v0.4 reproducible report, code release, possible upstream issue/PR.
