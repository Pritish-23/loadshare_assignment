# Loadshare Take-Home — Delivery Operations RCA Agent
## Build Plan for the Coding Agent (v2 — STARTING FROM ULTIMATE SCRATCH)

> **Read this whole file before writing any code or running any command.** It is the single source of truth for scope, design, order of work, and acceptance criteria.
> The human owner (Pritish) must be able to read, run, explain, and defend every file in the repo. **Simple and readable beats clever.**

---

## 0. Starting Point: ULTIMATE SCRATCH (read this first)

**Nothing exists yet.** There is no repo, no virtual environment, no installed packages, no database, no git history, no `.env`, no verified API key, and no verified MCP server. You are building the entire project from an empty folder.

What this means for how you work:

1. **Bootstrap before building.** Phase 0 (Section 11) creates the project, environment, and tooling and *proves each piece works* before any real logic is written. Do not skip it.
2. **Detect, don't assume.** You do not know the owner's OS, Python version, or which tools are installed (`python`, `pip`, `uv`, `node`, `npx`, `git`). Run checks, report what you find, and adapt. Only ask the owner for what you cannot detect (mainly: which LLM provider/API key to use).
3. **Walking skeleton first.** Before any RCA logic, get the thinnest possible end-to-end path working: browser → FastAPI `/chat` → one-node LangGraph → LLM → reply (Phase 1). Then thicken it. This surfaces environment and integration problems in the first hour instead of the last.
4. **Prove risky dependencies early.** The two biggest unknowns are (a) the LLM API key/model working with tool calling / structured output, and (b) an open-source MCP server actually installing and running. Spike both in Phase 0 and record the exact working commands.
5. **Commit after every phase** (`git init` in Phase 0). Small, meaningful commits give the owner a readable history and a safe rollback.
6. **Pin versions.** Once packages install and work, freeze them in `requirements.txt` with exact versions so the evaluators can reproduce the setup.
7. **Input files come from the owner.** The owner supplies: `quick_commerce_orders_gold_20260422.csv`, `order_ready_to_assignment.md`, `quick_commerce_orders_gold.md`, `quick_commerce_rca_logic.md`, and this plan. Place them as shown in Section 6. If any are missing, stop and ask.

---

## 1. Ground Rules

1. **Scope = mid-level.** Not a toy, not over-engineered. Finish the core well; skip extras. If a feature adds risk with little payoff, cut it and note it in the README under "Deliberately left out".
2. **Readable code.** Type hints, small functions, descriptive names, short comments that explain *why*. Aim for files under ~200 lines. No unnecessary classes, plugins, factories, or abstraction layers. No dependency that isn't needed.
3. **Deterministic where possible.** All thresholds, flags, rollups, and output formatting are plain Python. The LLM only (a) understands the user's question and (b) writes light natural-language framing. **The LLM must never compute or invent numbers.**
4. **Do not guess store names.** Store-name resolution is handled via a separate file the owner will provide (Section 8). Build the hook, do not hardcode mappings.
5. **Every threshold is a named constant in one config file.** Assumptions are labeled as such (Section 4).
6. **Leave time for the owner to learn the code.** Produce `CODEBASE_GUIDE.md` (Section 13). It is required, not optional.
7. **If something blocks you for more than ~20–30 minutes** (e.g., an MCP server won't install), use the fallback in this plan, note it, and move on. Do not burn hours.
8. **Never commit secrets.** API keys live in `.env` (git-ignored); only `.env.example` is committed.

---

## 2. Context

**Company:** Loadshare Networks runs delivery operations for Amazon's quick-commerce business across several Indian cities.

**Flow:** An order becomes ready at a dark store → a rider must be assigned quickly → SLA is tracked.

**Primary SLA metric: OR2A** (Order Ready to Assignment) = minutes between `shipment_ready_sent_qc` and `first_assigned_at`. Per order it is raw; analysis aggregates to **store × hour** using `AVG(OR2A)`.

**Problem today:** When OR2A breaches at a store-hour, an analyst manually runs SQL plus a written playbook (Section 5) to find the root cause. We are building an agent that does this **conversationally, on demand**.

---

## 3. What We Are Building

One underlying agent, surfaced as:

1. **A multi-turn chat agent** — ops users ask in natural language at **city, store, or hour** granularity. Must support **at least 5 turns per session**, including drill-downs, follow-ups, and context switches. Session persistence across page refresh is **not** required.
2. **A minimal chat frontend** — no styling expected. Its purpose is to demonstrate multi-turn behavior live in the walkthrough.

### Must demonstrate (the evaluators will check each)

| # | Requirement | How we satisfy it |
|---|---|---|
| 1 | **LangGraph** as orchestration layer | Explicit graph with typed state (Section 7) |
| 2 | **MCP integration** — at least one open-source MCP server consumed by the agent | SQL MCP server used for ad-hoc data queries (Section 9) |
| 3 | **Tool design** — judgment on what is a tool vs prompt vs deterministic code | Sections 6 and 10 |
| 4 | **Working multi-turn frontend** | Section 11 |

### Out of scope (do not build)
Recommendations engine, session persistence, fancy UI/styling, auth, deployment infrastructure, vector DB / RAG, multi-agent systems.

### Grading note from the brief
"We're grading the build, not the model output." and "We're more interested in your judgment than in completeness." The README must be explicit about design tradeoffs.

### Sample questions the agent must handle (plus 2–3 hidden ones in the live walkthrough)
1. "How did Bangalore do on 2026-04-22?"
2. "Why did TBC8 underperform that day?"
3. "Walk me through the morning hours at TBC8."
4. "What about TBF1?"
5. "How did TBC9 do?"

### Logistics
- **Brief's deadline:** Monday, 27 April 2026, 4:00 PM IST. The owner says the work is due the next day. **The owner is confirming the actual deadline** — plan backwards from whatever is confirmed.
- **Walkthrough:** ~45–60 min after submission: code review, live run of the sample questions plus held-back ones, and a discussion of tradeoffs.
- **Submission:** GitHub link or zip, with a README clear enough for the evaluators to run the code live.

---

## 4. Assumptions & Decisions (put these in the README too)

| ID | Item | Decision | Status |
|---|---|---|---|
| A1 | **OR2A threshold** | **`OR2A_THRESHOLD_MIN = 5` minutes** | **ASSUMPTION.** The metric doc is ambiguous: "Healthy: avg OR2A ≤ 0 (client-specific, typically 5–8 min)". 5 min (low end of the stated range) is the default. Single constant in `config.py`; every RCA output prints the threshold used; README flags it as an assumption. |
| A2 | **Problem-hour definition** | A store-hour is a "problem hour" if `is_problem_hour = 1` **AND** `avg_or2a > OR2A_THRESHOLD_MIN` | `is_problem_hour = 1` fires whenever breach rate > 0, flagging ~58% of rows (2,202 of 3,813), which is nearly meaningless alone. Log how many problem hours result. |
| A3 | **Single date** | Data covers only **2026-04-22**. Default date = that day. If a user asks about another date, say only 2026-04-22 is available. | Decision |
| A4 | **Hour-of-day buckets** | morning = 5–11, afternoon = 12–16, evening = 17–20, night = 21–23, late night = 0–4 (clock hour, inclusive). Configurable. | **ASSUMPTION** — "morning hours" needs a definition. |
| A5 | **Store names** | Data uses `STORE_001`…`STORE_233`; sample questions use `TBC8`, `TBF1`, `TBC9`. Mapping provided later (Section 8). | **PENDING** (owner is asking Loadshare) |
| A6 | **OR2A rollup with nulls** | Rows with null `avg_or2a` (all orders cancelled before assignment) are excluded from the weighted OR2A numerator **and** denominator. Comment this in code. | Decision |
| A7 | **Pre-aggregated data** | Per-order breaches cannot be recomputed; use `breached_count` / `breached_rate` from the gold table as given. | Decision |

---

## 5. The RCA Playbook (SOURCE OF TRUTH — implement exactly)

Provided in `docs/quick_commerce_rca_logic.md`. Summary:

**Scope:** For a store + date, take problem hours (A2). Run **ALL** checks on each. Checks are independent — causes compound.

**Weighted rollups (hour → store-day or city-day):** always weight by `total_orders`.
- Weighted breach rate = `SUM(breached_count) / SUM(total_orders)`
- Weighted avg OR2A = `SUM(avg_or2a × total_orders) / SUM(total_orders)` (see A6 for nulls)
- Never use a plain average across stores or hours.

### Check 1 — Demand
`total_orders > order_projection × 1.10` → **DEMAND SPIKE**.
Report: `[total_orders] orders vs [order_projection] projected ([+/- %]%)` where % = `(total/projection − 1) × 100`. Guard `order_projection = 0`.

### Check 2 — Pileup
`pileup_flag = 1` → **PILEUP** (`pileup_count` orders carried from previous hour).
If pileup_flag = 1 for **3 or more consecutive clock hours** for that store (hours `h, h+1, h+2`… — a gap in hours breaks the chain) and the problem hour is part of that chain → **SUSTAINED PILEUP**.
*Metric doc note:* pileup inflates OR2A of the **receiving** hour, not the hour that caused the backlog.

### Check 3 — Supply (two independent sub-checks)
- **L1 Booking Gap:** `booked_size / current_size < 0.90` → **BOOKING GAP**. Recompute from `booked_size` and `current_size`; guard `current_size = 0`. `current_capacity_booked` in the table should match; use as a sanity check.
- **L2 Utilization Gap:** `man_hour < 0.85` → **UTILIZATION GAP**. Always report `noshow_count`. If `man_hour` is null (no booked riders, `booked_hours_per_hour = 0`), print "N/A (no booked riders)" and do **not** trigger the flag.

### Required output format (per problem hour)

```markdown
### [Store Name] — Hour [X] — avg OR2A: [Y] min (threshold: [Z] min)

1. Demand Spike: [YES/NO] — [total_orders] orders vs [order_projection] projected ([+/- %]%)
2. Pileup: [YES/NO] — [pileup_count] orders carried from previous hour [+ SUSTAINED if 3+ consecutive hours]
3. Supply:
   a. Booking: [booked_size] of [current_size] slots booked ([X]%)
   b. Utilization: man_hour ratio [X] ([noshow_count] no-shows)

**Summary**: OR2A was [X] min over threshold due to [list of triggered flags in plain language].
```

Rules:
- **Always answer all three checks, even when NO.**
- The summary line must name **every** contributing factor in one sentence.
- "[X] min over threshold" = `avg_or2a − OR2A_THRESHOLD_MIN`.
- If **no** flags trigger, the summary must say so honestly (e.g., "no playbook factor explains it; may need deeper investigation"). Never invent a cause.

---

## 6. Deterministic vs LLM vs Tool — the design line

The evaluators will probe this. Defend it in the README.

| Concern | Where it lives | Why |
|---|---|---|
| Thresholds, flags, weighted rollups, consecutive-hour logic | **Deterministic Python** (`rca_engine.py`) | Playbook is rule-based; must be exact, testable, auditable. LLMs are unreliable at arithmetic. |
| Output template formatting | **Deterministic Python** | Format is mandated by the playbook. |
| Understanding the user's question (intent, city, store, hours, follow-ups) | **LLM with structured output** | Natural language is what rules handle badly. |
| Resolving "What about TBF1?" / "the morning hours" from session context | **LLM extracts → deterministic code merges with state** | Keeps context logic inspectable. |
| Light framing / follow-up answers around the RCA blocks | **LLM** (never alter or invent numbers; present RCA blocks verbatim) | Conversational feel without risking correctness. |
| Unanticipated data questions ("which store had the most no-shows?") | **LLM + MCP SQL tool** (read-only) | Flexibility for hidden questions. |
| Playbook rules text | **Code + short system-prompt summary** (no RAG) | Docs are tiny; RAG would be over-engineering. |

---

## 7. Architecture

### Stack
- **Python 3.11+**, **FastAPI**, **LangGraph**, **LangChain** (LLM + `langchain-mcp-adapters`)
- **DuckDB or SQLite** — pick one; choose whichever matches the MCP server that actually works in the Phase 0 spike.
- **pandas** for the deterministic engine is fine.
- **LLM:** configurable via env vars (`LLM_PROVIDER`, `LLM_MODEL`, API key) through one small `llm.py` (e.g., LangChain `init_chat_model`). Model must support tool calling / structured output. Don't hard-wire one vendor.
- **Frontend:** single static HTML + vanilla JS served by FastAPI (Streamlit acceptable if faster).

### Repo layout (keep it this flat; create it in Phase 0)

```
loadshare-rca-agent/
├── README.md
├── CODEBASE_GUIDE.md          # for the owner to learn the code (Section 13)
├── requirements.txt           # pinned after install is proven
├── .env.example               # committed; real .env is git-ignored
├── .gitignore
├── data/
│   ├── quick_commerce_orders_gold_20260422.csv
│   └── store_aliases.csv      # optional, created from the store-resolution file (Section 8)
├── docs/
│   ├── order_ready_to_assignment.md
│   ├── quick_commerce_orders_gold.md
│   ├── quick_commerce_rca_logic.md
│   └── store_name_resolution.md   # provided later by the owner
├── app/
│   ├── config.py              # ALL thresholds + hour buckets + constants
│   ├── data_loader.py         # CSV → DB, cleaning, city normalization
│   ├── entities.py            # store/city resolution (Section 8)
│   ├── rca_engine.py          # deterministic playbook checks + rollups + formatting
│   ├── tools.py               # LangGraph tool wrappers around the engine
│   ├── mcp_client.py          # connects to the MCP SQL server
│   ├── graph.py               # LangGraph definition (state, nodes, edges)
│   ├── llm.py                 # LLM construction from env
│   ├── prompts.py             # system prompts (short)
│   └── main.py                # FastAPI app + /chat endpoint + serves frontend
├── frontend/
│   └── index.html
├── tests/
│   ├── test_rca_engine.py
│   ├── test_entities.py
│   └── test_conversation.py   # scripted multi-turn smoke test
└── scripts/
    └── smoke_chat.py          # runs the sample conversation from the terminal
```

### Data facts (verified by profiling the CSV)

- 3,813 rows × 34 columns; **one date** (2026-04-22); 233 stores; hours 0–22; no duplicate (store, hour).
- `store` values look like `STORE_001`. Rows are **not sorted** by hour — sort before consecutive-hour logic.
- `city` values are messy: `Bangalore` (1,589 rows), `Mumbai  north` (double space), `Pune city east`, `New delhi`, `Noida`, `Gurgaon`, `Hyderabad city`, `Chennai`, `Faridabad`. Build `city_clean` (strip, collapse whitespace, lowercase key) and map to friendly names so users can say "Mumbai" or "Delhi". Keep the raw value too.
- **Slot columns repeat across hours.** `booked_size`, `current_size`, `noshow_count`, `man_hour`, etc. are slot-level values copied onto every hour of that slot. Fine for the playbook; mention in `CODEBASE_GUIDE.md`.
- **Nulls:** `man_hour` and `rider_hours_per_hour` null in 139 rows (no booked riders); `avg_or2a` null in 2 rows (all orders cancelled); `o2a` null in 1 row.
- `current_capacity_booked` exceeds 1.0 in 152 rows (over-booking) — valid, don't treat as an error.
- `rider_hours_per_hour` and `booked_hours_per_hour` are in **minutes** despite their names (divide by 60 for hours). The playbook calls them `rider_hours` / `booked_hours`; the real columns have the `_per_hour` suffix.
- `orginal_size` and `orginal_capacity_booked` are **misspelled in the data**. Use as-is.
- Docs reference `amazon_*` file names; the actual files are `quick_commerce_*`. Treat as equivalent.

### LangGraph design

**State** (typed dict / Pydantic):
```
messages          # chat history (LLM context)
context           # persistent session context: {city, store, date, hour_window}
parsed            # structured output of the understand node: intent + entities
resolved          # deterministic result after entity resolution (or a clarification need)
tool_output       # pre-rendered markdown / structured data from the tools
error / clarify   # message to the user if something couldn't be resolved
```

**Checkpointer:** `MemorySaver`, keyed by `thread_id` = session ID sent by the frontend. Gives multi-turn memory within a session with no persistence work.

**Nodes (about 5):**

1. `understand` — LLM with structured output → `{intent, city?, store?, hour_start?, hour_end?, hour_bucket?, date?, uses_previous_context}` where `intent ∈ {city_summary, store_rca, hour_drilldown, compare_stores, adhoc_query, clarify, chitchat}`.
2. `resolve` — **deterministic.** Normalizes city/store (Section 8), fills missing fields from `context` (e.g., "What about TBF1?" keeps the previous intent + hour window and swaps the store), updates `context`, and decides whether clarification is needed (unknown store, ambiguous city, unavailable date).
3. `route` — conditional edge on `intent` / clarify flag.
4. Tool nodes — `city_summary`, `store_rca` (also used for hour drill-downs), `compare_stores` (optional), and `adhoc_query` (LLM bound to MCP SQL tools, capped at ~3 tool iterations, read-only).
5. `respond` — LLM writes the final reply. RCA markdown blocks must be included **verbatim**; the LLM may add a one- or two-sentence lead-in and answer follow-ups strictly from tool output.

**Context-switch behavior to guarantee (from the sample questions):**
- Q1 "How did Bangalore do on 2026-04-22?" → city_summary; context = {city: Bangalore, date}
- Q2 "Why did TBC8 underperform that day?" → store_rca; context = {store: TBC8, date} ("that day" = context date)
- Q3 "Walk me through the morning hours at TBC8." → hour_drilldown with morning bucket; same store
- Q4 "What about TBF1?" → **same intent + same hour window, new store**
- Q5 "How did TBC9 do?" → store-level summary/RCA for the new store, same date. Default to store-day RCA over its problem hours and document it.

---

## 8. Store Name Resolution (PENDING — do not guess)

**Situation:** The sample questions use store names like `TBC8`, `TBF1`, `TBC9`. The CSV uses anonymized IDs `STORE_001`…`STORE_233`. **None of the sample names exist in the data.** The owner will provide a **separate markdown file** (`docs/store_name_resolution.md`) describing how to resolve names → store IDs.

**What to do now (before that file arrives):**
1. Implement `entities.py` with `resolve_store(text) -> Resolution` returning `{status: "found" | "ambiguous" | "not_found", store_id, display_name, candidates}`.
2. Resolution order: (a) exact match on `store_id` ignoring case/spacing/punctuation (`store_001`, `STORE 1`, `store1`, plain `1` only if unambiguous); (b) alias lookup from `data/store_aliases.csv` **if the file exists** with columns `alias,store_id,display_name`; (c) fuzzy "did you mean" suggestions (e.g., `difflib`) when nothing matches.
3. **Do not hardcode** any mapping for TBC8/TBF1/TBC9. Do not invent one.
4. If a store is not found, the agent must say so plainly and offer suggestions. It must not fabricate results.
5. Output headers use `display_name` if an alias exists, else the raw `store_id`.
6. Keep the resolver the **only** place that knows about naming, so applying the owner's file later is a small change.
7. Meanwhile, test with real IDs (e.g., a Bangalore store such as `STORE_001`, which has 17 hourly rows) and write the conversation test so store names are variables that can be swapped when the mapping lands.

**When `docs/store_name_resolution.md` is provided:** read it fully **before** finalizing `entities.py`, implement exactly what it specifies, add tests for each rule, and re-run the sample conversation with the real names.

---

## 9. MCP Integration

**Requirement:** at least one **open-source MCP server** consumed by the agent.

**Chosen design:** consume an open-source **SQL MCP server** (SQLite or DuckDB flavor) as the agent's **ad-hoc data access layer**. The `adhoc_query` node gets its tools via `langchain-mcp-adapters` (`MultiServerMCPClient` or equivalent), so the agent can handle hidden or unanticipated questions (e.g., "which store had the highest no-show count?", "list Pune stores with breach rate over 30%") by writing read-only SQL.

**How it fits the design:** the playbook (RCA) path is deterministic Python reading the same database directly; MCP is used where flexibility matters. The story for the walkthrough: *rules → code, open-ended questions → LLM + MCP.*

**Spike this in Phase 0 (≈15–20 min, before building the graph):**
1. Pick a currently maintained open-source SQLite or DuckDB MCP server. Confirm it installs on a clean machine (`pip`/`uvx`/`npx`) and can run a `SELECT` against our table over stdio. Record the **exact** install/launch command for the README.
2. Restrict to **read-only** usage (server config and/or a SQL guard rejecting anything but `SELECT`).
3. Give the LLM the table schema + data-quality notes (misspelled `orginal_*`, `_per_hour` columns are minutes, messy city values) in the ad-hoc prompt.

**Fallback if no SQL MCP server works within ~30 min:** consume an open-source **filesystem MCP server** scoped to `docs/` to serve the reference docs (metric definition, schema, playbook) to the agent via MCP, and keep ad-hoc SQL as a plain read-only tool. Note in the README why the fallback was used.

Wherever MCP is used, the README explains: why this server, where it sits in the graph, and what was deliberately **not** put behind MCP.

---

## 10. Tools (keep to this small set)

All tools return structured data plus a **pre-rendered markdown** string (so the LLM never reformats numbers).

| Tool | Inputs | What it does | Deterministic? |
|---|---|---|---|
| `resolve_store` / `resolve_city` | free text | Name → ID (Section 8), city normalization | Yes |
| `city_summary` | `city, date` | Weighted breach rate, weighted avg OR2A, total orders, number of problem hours, **top 5 worst stores** by weighted OR2A (with weighted breach rate). *Nice-to-have:* tally of which playbook flags triggered most across the city's problem hours. | Yes |
| `store_rca` | `store, date, hour_start?, hour_end?` | Store-day weighted summary line + the playbook output block for **each problem hour** in the window (all three checks, always). If the window has no problem hours, say so and show the store's weighted OR2A for those hours. | Yes |
| `adhoc_query` (via MCP) | natural-language question | LLM writes read-only SQL through the MCP SQL tool; answer grounded in returned rows | LLM + MCP |

Engine functions in `rca_engine.py` (pure, unit-testable, no LLM):
- `get_problem_hours(df, store, date, hour_window)`
- `check_demand(row)`, `check_pileup(row, store_df)`, `check_booking(row)`, `check_utilization(row)`
- `rca_for_hour(row, store_df) -> dict` (flags + numbers)
- `render_hour_block(result, store_label) -> str` (exact template from Section 5)
- `weighted_rollup(df) -> dict` (weighted breach rate, weighted OR2A)

---

## 11. Frontend & API

- `POST /chat` body `{session_id, message}` → `{reply, debug: {intent, resolved_entities, tools_called}}`
- `POST /reset` (or simply a new `session_id`) starts a new session.
- `GET /` serves `frontend/index.html`.
- Frontend: message list, text input, "New session" button, and a **collapsible "debug" panel** under each reply showing detected intent, resolved entities, and tools called (helps the walkthrough show the graph working). **No styling effort.** Render the markdown reply (small CDN lib is fine, or `<pre>` with `white-space: pre-wrap`).

---

## 12. Build Order (checklist) — from scratch

Work in this order. Each phase ends with something runnable and a git commit.

### Phase 0 — Bootstrap from nothing (prove the environment)
- [ ] **Detect the environment:** OS, `python --version` (need 3.11+), `pip`/`uv`, `git`, `node`/`npx` (some MCP servers need it). Report findings; install or work around what's missing, and tell the owner exactly what they need to install themselves if you can't.
- [ ] Create the project folder and Section 7 skeleton; `git init`; add `.gitignore` (`.env`, `.venv/`, `__pycache__/`, `*.duckdb`/`*.db`, `.pytest_cache/`); first commit.
- [ ] Create a **virtual environment**; install core dependencies (FastAPI, uvicorn, LangGraph, LangChain + a provider package, `langchain-mcp-adapters`, pandas, DuckDB or SQLite driver, pytest, python-dotenv). Freeze **pinned** versions into `requirements.txt`.
- [ ] Place the owner's provided files: CSV → `data/`, the three reference `.md` files → `docs/`. If anything is missing, stop and ask.
- [ ] **LLM spike:** write `.env.example`; get the owner's chosen provider/model/API key into `.env`; run a tiny script proving (a) a plain completion works and (b) **structured output / tool calling** works with the chosen model. If it doesn't, switch model before building anything.
- [ ] **LangGraph spike:** a 1-node hello-world graph with `MemorySaver`; confirm state persists across two invocations with the same `thread_id`.
- [ ] **MCP spike** (Section 9): install a SQL MCP server, load the CSV into the DB, run a `SELECT` through `langchain-mcp-adapters`. Record exact commands. Use the fallback if blocked ~30 min.
- [ ] Commit: "Bootstrap: environment, deps, spikes verified".

### Phase 1 — Walking skeleton (thin end-to-end slice)
- [ ] FastAPI `/chat` + static `frontend/index.html` + a graph with `understand → respond` that just echoes intent via the LLM.
- [ ] Verify in the browser: type a message, get a reply, send a second message that depends on the first (proves multi-turn memory end to end).
- [ ] Commit: "Walking skeleton works end to end".

### Phase 2 — Data layer & deterministic engine (most important to get right)
- [ ] `config.py` with all constants: `OR2A_THRESHOLD_MIN = 5`, `DEMAND_SPIKE_FACTOR = 1.10`, `BOOKING_GAP_MIN = 0.90`, `UTILIZATION_MIN = 0.85`, `SUSTAINED_PILEUP_HOURS = 3`, hour buckets, default date
- [ ] `data_loader.py`: CSV → DB, `city_clean`, sorting by store/hour, null handling; log problem-hour count under A2
- [ ] `rca_engine.py` + unit tests (Section 14)
- [ ] `entities.py` with the store/city resolution hook (Section 8)
- [ ] `tools.py`
- [ ] Commit: "Deterministic RCA engine + tests"

### Phase 3 — Real agent
- [ ] `prompts.py`; full `graph.py`: understand → resolve → route → tools → respond, with session `context` state
- [ ] MCP-backed `adhoc_query` node (read-only, iteration cap)
- [ ] `scripts/smoke_chat.py` running the 5 sample questions (placeholder store IDs until names are mapped)
- [ ] Commit: "Agent graph with tools and MCP"

### Phase 4 — Frontend polish (minimal)
- [ ] Debug panel, "New session" button, markdown rendering. No styling.
- [ ] Commit.

### Phase 5 — Verify (Section 14)
- [ ] Run all tests and the scripted conversation; fix issues.

### Phase 6 — Docs & handover
- [ ] README (Section 15), `CODEBASE_GUIDE.md` (Section 13)
- [ ] **Fresh-clone test:** clone into a new folder, follow the README exactly, confirm it runs. Fix README gaps.
- [ ] Final commit; the owner pushes to GitHub.

---

## 13. `CODEBASE_GUIDE.md` (required — the owner must understand everything)

Write it for someone who did not write the code and will be questioned on it. Include:
1. **One-paragraph overview** of how a question flows from browser to answer.
2. **File map:** one line per file saying what it does and what to read first.
3. **Request walkthrough:** trace Q3 ("Walk me through the morning hours at TBC8") step by step through the graph nodes, naming the functions called.
4. **Where each playbook rule lives** (file + function) and how to change a threshold.
5. **Data gotchas** (Section 7 data facts).
6. **At least 10 likely walkthrough questions with short answers**, e.g.:
   - Why is the RCA logic code rather than an LLM prompt?
   - Why LangGraph rather than a plain function-calling loop?
   - Why this MCP server, and why is only ad-hoc querying behind it?
   - How does "What about TBF1?" keep the morning-hours context?
   - Why is the OR2A threshold 5, and what changes if the client's value differs?
   - How are weighted averages computed and why?
   - What happens with an unknown store or a date not in the data?
   - What would you do next with more time? (multi-day data, alias management, evaluation harness)
   - How did you use AI tools, and what did you change or reject?
7. **How to run everything** in 5 commands or fewer.

---

## 14. Verification & Acceptance Criteria

### Unit tests (`tests/`)
- Demand: boundary at exactly 1.10× (not flagged), above (flagged); zero projection guarded.
- Pileup: single-hour pileup vs 3 consecutive hours (SUSTAINED); a gap in hours breaks the chain; unsorted input handled.
- Booking: boundary at 0.90; `current_size = 0` guarded; over-booking (>1.0) not flagged.
- Utilization: boundary at 0.85; null `man_hour` → "N/A", not flagged; no-shows always reported.
- Weighted rollup: hand-calculated example where weighted ≠ simple average; null `avg_or2a` rows excluded per A6.
- Output block: matches the Section 5 template exactly (golden-string test), including all three checks when everything is NO and a summary listing *every* triggered flag.
- Entities: ID normalization variants, unknown store → suggestions, city aliases ("Mumbai" → "Mumbai north").

### Conversation tests (scripted, ≥ 8 turns)
1. City summary → 2. Store RCA with "that day" → 3. Morning hours drill-down → 4. "What about <other store>?" (hour window preserved) → 5. New store, no hour window → 6. Context switch back to a city → 7. Unknown store → graceful "not found + suggestions" → 8. Ad-hoc question answered via MCP SQL → 9. Date not in data → polite message.

### Definition of Done
- [ ] Phase 0 spikes passed and exact working commands are recorded.
- [ ] All 5 sample questions produce sensible answers (with mapped store names once Section 8 is resolved).
- [ ] ≥ 5 turns work in one session, including drill-down, follow-up, and context switch.
- [ ] Every RCA block follows the exact template and answers all three checks.
- [ ] Rollups are order-weighted everywhere.
- [ ] `OR2A_THRESHOLD_MIN` is shown in each output and flagged as an assumption in the README.
- [ ] MCP server is genuinely used in the agent path; install/launch steps documented.
- [ ] Unknown stores / dates / empty windows are handled without fabrication or crashes.
- [ ] **Fresh clone → follow README → app runs; `pytest` passes.**
- [ ] `CODEBASE_GUIDE.md` present and accurate.
- [ ] No secrets committed; `.env.example` provided; `requirements.txt` pinned.

---

## 15. README Requirements (from the brief)

1. **What this is** (3–4 lines).
2. **Setup & run:** Python version, venv creation, install, env vars, how to start the MCP server, how to start the app, how to load data, how to run tests. Must be clear enough for the evaluators to run live from scratch.
3. **Architecture:** short diagram or node list; the deterministic-vs-LLM-vs-MCP table from Section 6.
4. **Assumptions** (Section 4), with the **5-minute OR2A threshold clearly marked as an assumption**.
5. **Data gotchas handled.**
6. **Deliberately left out** and why.
7. **AI tools used** (required by the brief): which tools (Claude Code, Codex, Cursor, etc.), roughly how they were used, what was generated, what was written by hand, what was discarded. **Leave a clearly marked section for the owner to fill in truthfully. Do not invent this.** Prefill only the structure.

---

## 16. Time Budget (building from scratch, sized so the owner can understand the code before submission)

Confirm the actual deadline with the owner and plan backwards. Suggested split of available time:

| Block | Share |
|---|---|
| Phase 0: bootstrap + LLM/LangGraph/MCP spikes | 12% |
| Phase 1: walking skeleton | 6% |
| Phase 2: data layer + deterministic engine + tests | 22% |
| Phase 3: agent graph + tools + MCP node | 22% |
| Phase 4 + 5: frontend polish + verification | 12% |
| Phase 6: README + `CODEBASE_GUIDE.md` + fresh-clone test | 8% |
| **Owner reads / runs / rehearses the code** | **18% — protected, do not spend on features** |

If time runs short, cut in this order: (1) city flag tally, (2) `compare_stores`, (3) debug panel polish. **Never cut:** the deterministic engine and its tests, MCP usage, multi-turn context, README, `CODEBASE_GUIDE.md`, the fresh-clone test.

---

## 17. Quick Reference — Key Terms

- **OR2A:** minutes from order ready → rider assigned (primary SLA). **O2A** is a different, longer metric.
- **Breach:** order with OR2A over the SLA; **breach rate** = `breached_count / total_orders`.
- **Pileup:** unassigned orders carried in from the previous hour; inflates the *receiving* hour.
- **Capacity funnel:** `orginal_size` (central) → `current_size` (store manager) → `booked_size` → `completed_count` (showed up).
- **Booking gap:** riders didn't book enough of the available slots. **Utilization gap:** booked riders weren't on the ground enough (`man_hour` is a ratio, not hours). **No-show:** booked but didn't show.
- **Gold table:** `quick_commerce_orders_gold`, grain store × hour. `slot_*` and capacity columns are slot-level and repeat across the slot's hours.
- **Walking skeleton:** the thinnest end-to-end version of the app, built first so integration problems show up early.

---

*End of plan. Start at Section 0, then Phase 0. When `docs/store_name_resolution.md` arrives, read it before finalizing Section 8.*
