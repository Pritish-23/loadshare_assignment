# Phase 0 bootstrap status

## Confirmed inputs

The required initial inputs are present: `data/quick_commerce_orders_gold_20260422.csv`, `docs/order_ready_to_assignment.md`, `docs/quick_commerce_orders_gold.md`, and `docs/quick_commerce_rca_logic.md`. The master plan is also stored at `docs/LOADSHARE_RCA_AGENT_PLAN.md`.

`docs/store_name_resolution.md` is intentionally absent. Sample aliases such as TBC8, TBF1, and TBC9 must not be mapped until Loadshare provides this file.

## Selected LLM configuration

The selected provider is OpenAI. Copy `.env.example` to `.env`, set `OPENAI_API_KEY`, and use `LLM_MODEL=gpt-4.1-mini` for the initial spike. The model must be proved with both structured output and tool calling before it is used by the application.

## Environment check performed here

The available build environment has Git 2.34.1, Node 22.23.5, npm/npx 10.9.9, and uv 0.13.8. Its Python version is 3.10.12, which is below the plan's Python 3.11+ requirement. No Python 3.11 or 3.12 executable was available in that environment.

Before package installation, run `py --version` or `python --version` on the machine that will run the app. Use Python 3.11+ for the project virtual environment. Do not create the production project environment with Python 3.10.

## Repository status

The project already has Git initialized and an `origin` remote. The code layout from the plan has been created, but application files are deliberately empty: Phase 0 still needs the Python 3.11+ environment, dependency installation, LLM spike, LangGraph spike, and SQL-MCP spike.

## Next actions

1. Install or select Python 3.11+.
2. Create `.venv` and install only the dependencies needed for the Phase 0 spikes.
3. Pin the versions that pass the spikes in `requirements.txt`.
4. Create `.env` from `.env.example` and supply `OPENAI_API_KEY` locally.
5. Prove OpenAI structured output/tool calling, LangGraph `MemorySaver` continuity, and a read-only SQL MCP `SELECT` before building the walking skeleton.
