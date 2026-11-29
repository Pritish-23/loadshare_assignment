# Codebase Guide — Loadshare Delivery Operations RCA Agent

## 1. System overview

A user asks a question in the browser chat page. The frontend sends `{session_id, message}` to FastAPI’s `POST /chat` endpoint. FastAPI passes the message into LangGraph and uses `session_id` as LangGraph’s `thread_id`, which preserves conversation context during that browser session.

The LangGraph `understand` node uses OpenAI structured output to identify intent and extract mentioned entities such as city, store, date, and time bucket. The deterministic `resolve_context` node then applies project rules: it fills in the default or previous date, translates “morning” to hours 5–11, preserves hour windows for store follow-ups, and rejects unavailable dates. The graph then routes to deterministic city/store RCA functions or the read-only MCP SQL path. Finally, deterministic code returns the result without allowing an LLM to change calculations or RCA blocks.

## 2. Read this order before the walkthrough

1. `app/config.py`
2. `app/rca_engine.py`
3. `app/entities.py`
4. `app/tools.py`
5. `app/graph.py`
6. `app/mcp_client.py`
7. `app/main.py`
8. `frontend/index.html`
9. `tests/`

This order explains the business rules first, then the conversation orchestration and web interface.

## 3. File map

| File | Purpose |
|---|---|
| `app/config.py` | Stores every threshold, the default date, and named hour buckets in one place. |
| `app/data_loader.py` | Reads the CSV, validates required fields, normalizes city values, sorts store-hours, and rebuilds the local DuckDB data store. |
| `app/entities.py` | Resolves cities and store IDs safely. It supports an optional official alias CSV but never invents mappings. |
| `app/rca_engine.py` | Contains pure deterministic RCA calculations, weighted rollups, playbook checks, and exact Markdown rendering. |
| `app/tools.py` | Thin wrappers that resolve entities and call deterministic city/store analysis functions. |
| `app/mcp_client.py` | Starts the SQLite MCP server over stdio, exposes only `read_query`, and rejects unsafe SQL. |
| `app/llm.py` | Creates the configured OpenAI chat model from `.env`. |
| `app/prompts.py` | Contains short prompts for question classification and ad-hoc SQL generation. |
| `app/graph.py` | Defines LangGraph state, nodes, edges, multi-turn context, routing, and final response construction. |
| `app/main.py` | Defines FastAPI routes and adapts browser requests to LangGraph invocations. |
| `frontend/index.html` | Provides the minimal browser chat interface and debug panel. |
| `streamlit_app.py` | Streamlit Cloud entry point; invokes the same LangGraph agent directly and displays session-scoped chat history plus debug details. |
| `runtime.txt` | Requests Python 3.12 for Streamlit Community Cloud. |
| `scripts/smoke_chat.py` | Runs a six-turn real smoke test, including the MCP-backed ad-hoc query. |
| `tests/` | Unit, conversation, MCP safety, and FastAPI endpoint tests. |

## 4. Request walkthrough: “Walk me through the morning hours at STORE 1.”

1. The browser sends the message and current `session_id` to `POST /chat`.
2. `app/main.py` passes the message to `graph.invoke()` and maps the session ID to LangGraph’s `thread_id`.
3. `understand()` in `app/graph.py` uses structured output to identify an `hour_drilldown`, `STORE 1`, and the `morning` bucket.
4. `resolve_context()` applies the configured meaning of morning from `app/config.py`: hours 5 through 11. This overrides any numeric hour range guessed by the LLM.
5. `execute_deterministic_tool()` routes both `hour_drilldown` and `store_rca` to `run_store_rca()` in `app/tools.py`.
6. `resolve_store()` in `app/entities.py` converts `STORE 1` to `STORE_001`.
7. `store_rca()` in `app/rca_engine.py` calculates the weighted store summary, selects problem hours in the 5–11 window, runs every playbook check for each, and renders exact Markdown blocks.
8. `respond()` adds deterministic lead-in text and returns the result without letting the LLM rewrite it.
9. FastAPI returns `{reply, debug}`. The frontend displays the result and debug fields.

## 5. Where playbook rules live

| Rule | Location |
|---|---|
| OR2A threshold: 5 minutes | `app/config.py` → `OR2A_THRESHOLD_MIN` |
| Demand threshold: actual orders > 110% of projection | `app/config.py` → `DEMAND_SPIKE_FACTOR`; `app/rca_engine.py` → `check_demand()` |
| Pileup and sustained pileup | `app/rca_engine.py` → `check_pileup()` |
| Sustained pileup length: 3 consecutive hours | `app/config.py` → `SUSTAINED_PILEUP_HOURS` |
| Booking gap: booked/current < 0.90 | `app/config.py` → `BOOKING_GAP_MIN`; `app/rca_engine.py` → `check_booking()` |
| Utilization gap: man_hour < 0.85 | `app/config.py` → `UTILIZATION_MIN`; `app/rca_engine.py` → `check_utilization()` |
| Problem-hour definition | `app/rca_engine.py` → `get_problem_hours()` |
| Weighted metrics | `app/rca_engine.py` → `weighted_rollup()` |
| Per-hour RCA aggregation | `app/rca_engine.py` → `rca_for_hour()` |
| Required RCA output format | `app/rca_engine.py` → `render_hour_block()` |
| Store-level report | `app/rca_engine.py` → `store_rca()` |
| City-level report | `app/rca_engine.py` → `city_summary()` |

To change a threshold, change the named constant in `app/config.py`, then run:

```powershell
python -m pytest -v
```

## 6. Data gotchas

The CSV is store × hour data, not per-order data. Per-order breach values cannot be recalculated, so the system uses `breached_count` and `breached_rate` supplied in the gold table.

Rows are not guaranteed to be ordered by hour. `load_gold_dataframe()` sorts them before pileup logic runs, because sustained pileup depends on consecutive clock hours.

City names are inconsistent in the source data. Examples include `Mumbai  north`, `Pune city east`, and `New delhi`. The loader creates `city_clean` while retaining the raw city value.

`orginal_size` and `orginal_capacity_booked` are misspelled in the source CSV. The code uses those names exactly.

`rider_hours_per_hour` and `booked_hours_per_hour` are measured in minutes despite their names.

Some `avg_or2a` values are null because all orders were cancelled before assignment. These rows remain in breach-rate calculations but are excluded from both the numerator and denominator of weighted OR2A.

`current_capacity_booked` can exceed 1.0. This means over-booking and is valid; it is not treated as an error or booking gap.

## 7. Why this design

### Why is the RCA logic deterministic Python rather than an LLM prompt?

The RCA playbook is a set of mathematical and threshold rules. Deterministic functions are easier to test, audit, and explain. An LLM should not decide whether `110%` is above a strict threshold, calculate weighted averages, or omit a required check.

### Why use LangGraph instead of a plain function-calling loop?

LangGraph makes the conversation steps explicit: understand, resolve context, run a deterministic tool or MCP query, then respond. `MemorySaver` stores state per `thread_id`, making multi-turn behavior visible and easy to test.

### Why use MCP only for ad-hoc questions?

The fixed RCA path is predictable and rule-based, so it belongs in Python. MCP is valuable for unforeseen questions where a model needs flexible read-only access to the analytical table. This separation keeps core RCA correctness independent of SQL generation.

### Why is the MCP server read-only?

The selected SQLite MCP server advertises write-capable tools. The application filters the tool list to `read_query` only and also rejects non-SELECT SQL. This is defense in depth: the LLM cannot call write tools, and unsafe SQL is rejected before it reaches MCP.

### Why keep FastAPI and also add Streamlit?

FastAPI remains the explicit API and static-frontend implementation used for local development and API testing. `streamlit_app.py` is an additional deployment interface for Streamlit Community Cloud. Both call the same LangGraph graph directly or through the API layer, so the deterministic engine, entity resolution, and MCP safety rules are not duplicated.

## 8. Likely walkthrough questions and concise answers

| Question | Answer |
|---|---|
| Why is the 5-minute threshold used? | It is an explicit assumption. The metric document gives a typical 5–8 minute range but not a client-specific value. It is a named constant and printed in every RCA output. |
| Why are weighted averages necessary? | Store-hours have different order counts. A simple average lets a low-volume hour influence the result as much as a high-volume hour. Weighting by `total_orders` correctly reflects customer impact. |
| Why is `is_problem_hour = 1` not enough? | It is too broad because it fires when breach rate is merely above zero. A problem hour requires both `is_problem_hour = 1` and average OR2A above the configured threshold. |
| How does “What about STORE 8?” preserve morning context? | `MemorySaver` retains prior graph state by `thread_id`. The deterministic resolver sees a context-dependent request without a new window and retains the previous `hour_start` and `hour_end`. |
| What prevents TBC8 from becoming STORE_008? | Canonical ID parsing only accepts numeric input or explicit `STORE` forms. Named aliases are resolved only from an official alias file. TBC8 therefore returns not found until a mapping is supplied. |
| Why is “morning” not decided by the LLM? | The model identifies the word, but deterministic configuration defines it as 5–11. This avoids inconsistent model interpretation. |
| Why are output blocks generated by Python? | The playbook requires exact fields and all three checks every time. Deterministic rendering prevents changed numbers, missing checks, and inconsistent formatting. |
| What happens if no playbook factor triggers? | The output says that no playbook factor explains the breach and deeper investigation may be needed. It does not invent a cause. |
| What happens if a user asks for another date? | The resolver replies that only 2026-04-22 is available in the provided dataset. |
| What happens with null `man_hour`? | It is displayed as `N/A (no booked riders)` and does not trigger a utilization gap. |
| Why DuckDB and SQLite? | DuckDB supports deterministic local analytical work. The selected working MCP server supports SQLite, so a repeatable SQLite copy is used only for the MCP ad-hoc path. |
| What would you add with more time? | Multi-day data support, an official store-alias management flow, a larger evaluation harness using held-out questions, and clearer tabular rendering for long ad-hoc SQL results. |
| How did you use AI tools? | See the truthful `AI tools used` section in the README. All suggested changes were reviewed and tested before commit. |

## 9. Run commands

Activate the environment and install dependencies:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Build the local data stores:

```powershell
python scripts\load_data_duckdb.py
python scripts\load_data_sqlite.py
```

Run tests:

```powershell
python -m pytest -v
```

Run the app:

```powershell
uvicorn app.main:app --reload
```

Run the real smoke test:

```powershell
python -m scripts.smoke_chat
```

Run the Streamlit deployment interface locally:

```powershell
streamlit run streamlit_app.py
```

For Streamlit Community Cloud, choose `streamlit_app.py` as the main file and configure `LLM_PROVIDER`, `LLM_MODEL`, and `OPENAI_API_KEY` in the app's Secrets settings.