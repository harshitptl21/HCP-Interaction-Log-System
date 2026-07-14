# AI-First HCP CRM — Log Interaction Screen

A working replica of the "Log HCP Interaction" screen for a pharma CRM,
built around a **LangGraph agent** running on **Groq** LLMs. Field reps can
fill the structured form manually, *or* just talk to the AI Assistant panel
on the right and watch it fill (and later correct) the form for them.

```
┌───────────────────────────────┬─────────────────────┐
│  Interaction Details (form)   │   AI Assistant      │
│  - HCP Name, Type, Date/Time  │   (chat panel)      │
│  - Topics, Materials, Samples │                     │
│  - Sentiment, Outcomes        │  "Met Dr. Smith..." │
│  - Follow-ups                 │  -> agent fills the │
│                               │     form on the left│
└───────────────────────────────┴─────────────────────┘
```

## Why this is "AI-first"

The brief for this screen is deliberately strict: **the rep is not supposed
to click into the left panel to fix mistakes.** Instead:

1. Rep types (or dictates): *"Today I met with doctor Sam and discussed
   product exhibition, sentiment was positive, shared the brochures."*
   → the agent calls **`log_interaction`**, which uses an LLM to extract
   structured fields (name, topics, materials, sentiment...) and returns a
   patch. The frontend merges that patch into Redux and the form fills in.
2. Rep notices a mistake and types: *"Actually the doctor's name is Jane,
   and the sentiment was negative."*
   → the agent recognizes this as a **correction**, not a new interaction,
   and calls **`edit_interaction`**, which returns a patch containing
   **only** `hcp_name` and `sentiment`. Every other field the rep already
   filled in (topics, materials, date/time...) is left completely alone.

This "patch, don't overwrite" contract is the core design decision of the
whole system — see [How correction-only editing works](#how-correction-only-editing-works) below.

---

## Architecture

```
frontend/  React 18 + Redux Toolkit (Vite)
backend/   FastAPI + LangGraph + LangChain (ChatGroq) + SQLAlchemy
```

| Layer        | Tech                                                        |
|--------------|--------------------------------------------------------------|
| Frontend     | React, Redux Toolkit, Google Inter font, plain CSS           |
| Backend      | Python, FastAPI                                               |
| Agent        | LangGraph `StateGraph` (agent node ⇄ tool node loop)         |
| LLMs         | Groq: `llama-3.1-8b-instant` (primary, tool-routing/extraction — replaces the now-decommissioned `gemma2-9b-it` per Groq's deprecation notice, effective 2025-08-08) and `llama-3.3-70b-versatile` (reasoning: extraction/summarization, history-aware personalization, safety/compliance screening) |
| Database     | MySQL or Postgres (SQLAlchemy ORM; SQLite works out of the box for local dev) |

### Request flow (chat turn)

```
React (AIAssistant.jsx)
   │  POST /api/chat { session_id, message, current_form_state }
   ▼
FastAPI router (routers/chat.py)
   │
   ▼
LangGraph agent (agent/graph.py)
   │  agent_node: llama-3.1-8b-instant decides which tool(s) to call
   │  tools_node: executes chosen tool(s)
   │  merge_node: folds every tool's `form_patch` into one patch
   │  loops back to agent_node until the LLM has no more tool calls
   ▼
ChatResponse { reply, form_patch }
   │
   ▼
Redux: formPatchApplied(form_patch)  -> only changed fields update
```

---

## The LangGraph agent

**Role.** The agent is the sole orchestrator behind the chat panel. On every
message it has full context — the conversation so far *and* the current
state of the left-hand form — and decides which of its 5 tools to invoke
(possibly more than one per turn, e.g. log the interaction *and* generate
follow-up suggestions). It never edits the form directly; it always returns
a **`form_patch`** dict that the frontend merges into Redux. This keeps the
frontend "dumb" (a pure reducer) and the agent fully in control of intent.

**Graph shape** (`backend/app/agent/graph.py`):

```
START → agent ──(tool_calls?)──► tools → merge → agent → ... → END
          │
          └──(no tool_calls)────► END
```

### The 5 tools

| # | Tool | Purpose |
|---|------|---------|
| 1 | **`log_interaction`** *(required)* | Turns a free-text description into a brand-new interaction record. Calls the reasoning LLM with an extraction prompt to pull out `hcp_name`, `attendees`, `topics_discussed`, `materials_shared`, `samples_distributed`, `sentiment`, `outcomes`, `follow_up_actions` as strict JSON, and returns them as a `form_patch`. |
| 2 | **`edit_interaction`** *(required)* | Applies a **surgical correction**. Given the correction text *and* the current form state (for context), asks the LLM to return **only** the fields that must change — never a full rewrite — so unrelated fields are guaranteed untouched. |
| 3 | **`get_hcp_interaction_history`** | Queries the `interactions` table for this HCP's prior logged visits (topics, sentiment trend, materials/samples already given) so the agent can personalize the current log instead of treating every visit as a blank slate. Returns context only — it never writes a `form_patch` itself. |
| 4 | **`generate_followup_suggestions`** | Uses the reasoning LLM to read the interaction context (topics, outcomes, sentiment) and propose 2–4 concrete follow-up tasks, e.g. *"Schedule follow-up meeting in 2 weeks"*, *"Send OncoBoost Phase III PDF"*, *"Add Dr. Sharma to advisory board invite list"* — populates the "AI Suggested Follow-ups" list shown in the mock. |
| 5 | **`recommend_materials_samples`** | Matches the topics discussed (and the HCP's specialty, if known) against an approved materials/samples catalog and returns `materials_shared_suggestions` / `samples_distributed_suggestions` — **not** the real `materials_shared`/`samples_distributed` fields directly. The rep clicks "+ Add" on a suggestion from the (editable) Materials Shared / Samples Distributed section to accept it, so nothing gets silently appended. |

> **Why no adverse-event detection tool.** An earlier draft included
> `detect_adverse_event_mention`, an LLM classifier flagging free-text notes
> as mentioning a patient adverse event. In practice it fired on casual sales
> language it shouldn't have (false positives), and getting this kind of
> call wrong in either direction is genuinely consequential in a pharma
> context — not something to fix by tweaking a prompt. Real AE detection
> belongs in a dedicated, validated pharmacovigilance pipeline with its own
> review process, not a best-effort LLM heuristic bolted onto a CRM demo, so
> it's been removed rather than patched.

### How correction-only editing works

`edit_interaction`'s system prompt explicitly instructs the LLM to return
**strict JSON containing only the changed keys**. The graph's `merge_node`
then folds that into the running `form_patch`. The FastAPI response only
ever contains `form_patch` — never the full form — and the Redux reducer
(`formPatchApplied`) does a targeted `Object.entries(patch).forEach(...)`
assignment, never a wholesale replace of state. So in the example from the
brief:

```
Turn 1 (log_interaction):
  form_patch = { hcp_name: "Sam", topics_discussed: "...", sentiment: "Positive", materials_shared: ["Brochure"] }

Turn 2 (edit_interaction):
  form_patch = { hcp_name: "Jane", sentiment: "Negative" }   ← ONLY these two keys
```

Everything else on the panel (topics, materials, date/time, attendees...)
is untouched between turns 1 and 2.

---

## Database schema (MySQL/Postgres via SQLAlchemy)

- **`hcps`** — master directory of doctors (name, specialty, institution...)
- **`interactions`** — one row per logged interaction, holds every field
  shown on the left panel plus `status` (`draft`/`logged`)
- **`chat_messages`** — persisted transcript per `session_id`, for audit/history

Models: `backend/app/db/models.py`. Tables auto-create on startup for local
dev (`Base.metadata.create_all`); use Alembic migrations in production.

---

## Running it locally

### 1. Backend

```bash
cd backend
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and set GROQ_API_KEY (create one at https://console.groq.com/keys)
# GROQ_MODEL_PRIMARY defaults to llama-3.1-8b-instant. The brief originally
# specified gemma2-9b-it, but Groq decommissioned it (Aug 2025) - check
# https://console.groq.com/docs/models for the current list if you hit a
# "model_decommissioned" error and want to point at something else.
# DATABASE_URL defaults to a local sqlite file - fine for trying it out;
# switch to a postgresql+psycopg2://... or mysql+pymysql://... URL for real use.

uvicorn app.main:app --reload --port 8000
```

Backend is now on `http://localhost:8000` (docs at `/docs`).

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env   # VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:5173`.

### 3. Try the scenario from the brief

1. In the chat box, type:
   `Today I met with doctor Sam and discussed product exhibition, sentiment was positive, shared the brochures.`
   → the left panel fills in HCP Name, Topics Discussed, Sentiment, Materials Shared.
2. Then type:
   `Actually the doctor's name is Jane, not Sam, and the sentiment was negative.`
   → only **HCP Name** and **Sentiment** change; Topics Discussed and
   Materials Shared remain exactly as they were.
3. Click **Log** to persist the interaction via `POST /api/interactions`.

---

## Project structure

```
hcp-crm-ai/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, router registration
│   │   ├── config.py                # env-based settings (Groq keys, DB URL)
│   │   ├── agent/
│   │   │   ├── llm.py               # ChatGroq clients (llama-3.1-8b-instant / llama-3.3-70b)
│   │   │   ├── tools.py             # the 5 LangGraph tools
│   │   │   └── graph.py             # StateGraph wiring agent <-> tools
│   │   ├── db/
│   │   │   ├── database.py          # SQLAlchemy engine/session
│   │   │   └── models.py            # HCP, Interaction, ChatMessage ORM models
│   │   ├── models/schemas.py        # Pydantic request/response schemas
│   │   └── routers/
│   │       ├── chat.py              # POST /api/chat
│   │       └── interactions.py      # POST/GET /api/interactions
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── InteractionForm.jsx  # left panel
│   │   │   └── AIAssistant.jsx      # right panel (chat)
│   │   ├── store/
│   │   │   ├── interactionSlice.js  # form state + formPatchApplied reducer
│   │   │   ├── chatSlice.js         # chat message history
│   │   │   └── store.js
│   │   ├── api/client.js            # fetch wrapper for /api/chat, /api/interactions
│   │   ├── App.jsx                  # split layout
│   │   ├── main.jsx
│   │   └── index.css                # Inter font, layout matching the mock
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## Notes / production considerations

- Swap `GROQ_MODEL_PRIMARY` / `GROQ_MODEL_FALLBACK` via env vars without code changes.
- `DATABASE_URL` accepts either a MySQL (`mysql+pymysql://...`) or Postgres
  (`postgresql+psycopg2://...`) connection string; SQLite is only for local dev.
- Add Alembic for schema migrations before deploying against a shared DB.
- The materials/samples catalog in `tools.py` is illustrative — wire it up
  to your real DAM/catalog service for production use.
- Voice-note summarization button in the form is a placeholder UI hook —
  wire it to an upload → transcription → `log_interaction` pipeline when
  you add audio capture.
- The 🎤 mic icon on **Topics Discussed** uses the browser's Web Speech API
  (`SpeechRecognition`) for live dictation directly into that field. It's
  client-side only and works in Chromium-based browsers; Safari/Firefox
  support varies, so the button degrades to an alert rather than crashing.
- **Materials Shared** and **Samples Distributed** are directly editable on
  the form (add/remove chips), independent of the chat — this is what lets
  `recommend_materials_samples`'s suggestions be genuinely one-click accepts
  rather than another free-text round trip through the AI Assistant.
