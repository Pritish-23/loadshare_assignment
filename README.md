# Loadshare Delivery Operations RCA Agent

A conversational root-cause analysis agent for quick-commerce delivery operations. It analyses OR2A (order-ready to rider-assigned) performance at city, store, and store-hour level using Loadshare's deterministic RCA playbook.

The agent uses LangGraph for multi-turn orchestration, FastAPI for the chat API, a minimal browser frontend, and an open-source SQLite MCP server for open-ended read-only data questions. The rules for demand, pileup, booking, utilization, weighted rollups, and output formatting are deterministic Python code rather than LLM calculations.

## What it can do

The agent supports multi-turn questions such as:

```text
How did Bangalore do on 2026-04-22?
Why did STORE 1 underperform that day?
Walk me through the morning hours at STORE 1.
What about STORE 8?
How did STORE 9 do?
Which five stores had the most no-shows on 2026-04-22?
```

The supplied sample aliases `TBC8`, `TBF1`, and `TBC9` are intentionally not mapped yet. The source CSV contains anonymized IDs such as `STORE_001`. The agent does not invent mappings; it returns a safe not-found response until an official mapping file is provided.

## Architecture

```text
Browser frontend
    |
    | POST /chat { session_id, message }
    v
FastAPI (app/main.py)
    |
    | thread_id = session_id
    v
LangGraph (app/graph.py)
    |
    +--> understand: LLM structured output for intent and entities
    |
    +--> resolve_context: deterministic date, time-bucket, and follow-up rules
    |
    +--> deterministic RCA tools:
    |      city_summary / store_rca
    |      app/tools.py -> app/rca_engine.py
    |
    +--> ad-hoc questions:
    |      LLM structured SQL -> read-only guard -> SQLite MCP server
    |
    v
Deterministic response formatting + debug details
```

### Design boundary: deterministic code vs LLM vs MCP

| Concern | Implementation | Why |
|---|---|---|
| RCA thresholds, flags, weighted rollups, sustained pileup | Deterministic Python | The playbook is rule-based and needs exact, testable logic. |
| RCA Markdown output | Deterministic Python | The required format must be consistent and numbers must not be changed by an LLM. |
| Natural-language intent and entity extraction | OpenAI structured output | This is the narrow language-understanding task where an LLM adds value. |
| Follow-up context and time buckets | Deterministic resolver + LangGraph state | The LLM can identify “morning” or “that day”; code enforces the actual meaning. |
| City and store resolution | Deterministic Python | Prevents fabricated mappings and keeps alias logic auditable. |
| Open-ended data questions | LLM-generated SQL + read-only SQLite MCP tool | Supports held-back questions without placing fixed RCA calculations behind an LLM. |
| Response wording | Deterministic Python | The reply includes deterministic output exactly once, without LLM rewriting. |

## Assumptions and decisions

| Item | Decision |
|---|---|
| OR2A threshold | `5` minutes. **Assumption:** source documentation gives a typical 5–8 minute range but no client-specific threshold. |
| Problem hour | `is_problem_hour = 1` **and** `avg_or2a > 5`. |
| Available date | Only `2026-04-22` is available in the supplied data. |
| Hour buckets | Morning `5–11`, afternoon `12–16`, evening `17–20`, night `21–23`, late night `0–4`. **Assumption:** the brief does not define these terms. |
| Weighted OR2A | `SUM(avg_or2a × total_orders) / SUM(total_orders)`. Rows with null `avg_or2a` are excluded from both the numerator and denominator. |
| Breach values | Uses the gold table's `breached_count` and `breached_rate`; per-order breaches are not recomputed. |
| Store mappings | `TBC8`, `TBF1`, and `TBC9` remain unresolved until Loadshare provides the official mapping. |

## Data gotchas handled

The source table is at store × hour grain, and source rows are not ordered by hour. The loader sorts rows before sustained-pileup evaluation.

City values are inconsistent, including `Mumbai  north`, `Pune city east`, and `New delhi`. The application preserves the raw city value and adds a normalized `city_clean` field for safe resolution.

`orginal_size` and `orginal_capacity_booked` are misspelled in the source CSV, so the code intentionally uses those source names. `rider_hours_per_hour` and `booked_hours_per_hour` are minutes despite their names. `current_capacity_booked` can exceed 1.0, which is valid over-booking rather than a data error.

## Prerequisites

- Windows PowerShell
- Python 3.12 recommended; Python 3.11+ required
- Node.js and `npx` are available for MCP-related tooling
- An OpenAI API key with access to the selected model

## Setup

From the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create your private environment file:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set these values in `.env`:

```text
LLM_PROVIDER=openai
LLM_MODEL=gpt-4.1-mini
OPENAI_API_KEY=your_openai_api_key
```

Never commit `.env`.

## Build local data files

The deterministic RCA path reads the source CSV and prepares DuckDB as needed. The MCP path needs a SQLite copy because the selected open-source MCP server supports SQLite.

Run:

```powershell
python scripts\load_data_duckdb.py
python scripts\load_data_sqlite.py
```

These scripts create ignored local database files under `data/`. They can safely be run again because they rebuild their tables from the supplied CSV.

## Run the app

Start the server:

```powershell
uvicorn app.main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

The browser interface includes a collapsible debug panel showing detected intent, resolved entities, and tools called for each response.

## Run on Streamlit

The repository also includes a Streamlit interface for deployment on Streamlit Community Cloud. It calls the same LangGraph agent directly, so no separate FastAPI server is required for the deployed UI.

Run it locally:

```powershell
streamlit run streamlit_app.py
```

Open the local address shown by Streamlit, usually:

```text
http://localhost:8501
```

### Deploy to Streamlit Community Cloud

1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create a new app from the repository.
3. Set the main file path to:

   ```text
   streamlit_app.py
   ```

4. In the app's **Secrets** settings, add:

   ```toml
   LLM_PROVIDER = "openai"
   LLM_MODEL = "gpt-4.1-mini"
   OPENAI_API_KEY = "your_openai_api_key"
   ```

5. Deploy the app.

Do not create or commit a `.streamlit/secrets.toml` file containing a real key. Streamlit Cloud exposes root-level secrets as environment variables, which the existing `app/llm.py` configuration reads.

The first MCP-backed ad-hoc question creates a local SQLite copy from the committed CSV. The deterministic RCA path reads the same committed source data and does not require an external database.

## MCP integration

The project consumes the open-source `mcp-server-sqlite` package through `langchain-mcp-adapters`.

The application starts the MCP server over stdio when an ad-hoc question is routed to `adhoc_query`. There is no separate server terminal to keep running during normal app use.

The MCP server advertises write-capable tools, but the application deliberately selects only `read_query`. It also applies a separate SQL guard that allows only one `SELECT` statement. This provides a read-only ad-hoc SQL path for questions such as:

```text
Which stores had the most no-shows?
List Pune stores with breach rate over 30%.
```

The deterministic RCA path does not use MCP because the playbook calculations must remain exact, testable, and auditable.

## Run tests

Run all automated tests:

```powershell
python -m pytest -v
```

Run the real multi-turn smoke test:

```powershell
python -m scripts.smoke_chat
```

The smoke test uses real OpenAI calls and includes an MCP-backed ad-hoc query.

## Deliberately left out

The assignment explicitly does not require a recommendations engine, persistent conversations across browser refreshes, authentication, deployment infrastructure, vector search/RAG, multi-agent orchestration, or a polished analytics dashboard.

The current frontend is intentionally minimal. Its purpose is to demonstrate multi-turn conversation, agent routing, deterministic RCA output, and debug visibility during the walkthrough.

## Project structure

```text
app/
  config.py        Thresholds, dates, and hour-bucket constants
  data_loader.py   CSV loading, validation, city normalization, DuckDB setup
  entities.py      Safe city/store resolution and optional alias-file support
  rca_engine.py    Deterministic RCA rules, rollups, and Markdown rendering
  tools.py         Thin wrappers from graph to deterministic analysis tools
  mcp_client.py    Read-only SQLite MCP client and SQL safety guard
  llm.py           OpenAI model construction from .env
  prompts.py       Short prompts for intent and ad-hoc SQL generation
  graph.py         LangGraph nodes, state, context, routing, and responses
  main.py          FastAPI application and /chat endpoint

frontend/
  index.html       Minimal multi-turn chat interface

tests/
  test_rca_engine.py    RCA rule and output-format tests
  test_entities.py      City/store resolution tests
  test_tools.py         Deterministic tool-wrapper tests
  test_mcp_client.py    SQL read-only safety tests
  test_conversation.py  Multi-turn LangGraph smoke test
  test_main.py          FastAPI request-contract tests
```

## AI tools used

Fill this section in truthfully before submission.

| Tool | How it was used | What was reviewed or changed manually |
|---|---|---|
| Claude | Used as a coding assistant to help plan the architecture, draft implementation code, explain design choices, identify bugs, and suggest test cases. | Before every commit, I independently reviewed each changed file, checked that it matched the assignment requirements and RCA playbook, ran relevant automated tests or manual checks, and corrected issues where needed. Changes were committed and pushed only after they worked properly. |