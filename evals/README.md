# Twiggy Genie Large-Scale Evals (`evals/`)

Reproducible evaluation setup supporting **local Ollama now** and **cloud Gemini / OpenAI / Anthropic later** with only a config change (`evals/config/llm_config.yaml`).

## Structure

- `config/llm_config.yaml` — Provider-neutral agent + judge model config.
- `generators/generate_300.py` — Generates the 300 balanced scenarios (`scenarios/eval_300_scenarios.jsonl`).
- `metrics/twiggy_deepeval_metrics.py` — DeepEval custom deterministic metrics (`ToolCorrectness`, `Grounding`, `Safety`).
- `tracing/langfuse_client.py` — Fail-open Langfuse tracer with PII masking (falls back to `reports/langfuse_traces.jsonl` when Langfuse keys are not configured).
- `runners/run_eval_300.py` — Checkpointed 300-scenario runner with live progress + side-by-side Mermaid visual report comparing against the 108 baseline.
- `Dockerfile` & `docker-compose.eval.yml` — Containerized runner and optional `--profile langfuse` stack.

## Commands

```bash
# 1. Generate 300 balanced scenarios
python evals/generators/generate_300.py

# 2. Run on local Ollama (from backend/)
cd backend
uv run python ../evals/runners/run_eval_300.py --resume

# 3. Run optional Langfuse UI locally
docker compose -f evals/docker-compose.eval.yml --profile langfuse up -d

# 4. Run full eval container
docker compose -f evals/docker-compose.eval.yml --profile eval run --rm twiggy-evals
```

## Switching Local -> Cloud

Change `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-2.5-flash`, `GEMINI_API_KEY=...` in `backend/.env` (or `active_profile: cloud_gemini` in `evals/config/llm_config.yaml`). Zero code changes needed.
