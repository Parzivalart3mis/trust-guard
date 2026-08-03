# TrustGuard — Trust & Safety Triage Agent

A multi-agent LLM system that classifies, prioritises and recommends enforcement
actions for user-submitted abuse reports — grounded in community-guideline text
via RAG, with production guardrails and a full audit trail.

Powered by **Google Gemini**.

```
┌──────────┐   ┌──────────────┐   ┌─────────────┐   ┌──────────┐   ┌────────┐
│  Report  │──▶│  Guardrails  │──▶│  Classifier │──▶│ Severity │──▶│ Action │
│ submitted│   │ PII·injection│   │ 8 categories│   │  P0–P4   │   │grounded│
└──────────┘   └──────────────┘   └──────┬──────┘   └────┬─────┘   └───┬────┘
                                         │               │             │
                                         └──▶  RAG  ─────┘             │
                                            (pgvector)                 ▼
                                                         ┌──────────────────┐
                                                         │ Output guardrails│
                                                         │  + calibration   │
                                                         └────────┬─────────┘
                                                                  ▼
                                                    TriageResult + audit trail
```

Severity scoring and policy retrieval run **concurrently** — both depend only on
the classification, so gathering them removes a full round trip per report.

---

## Quick start

### 1. Install

```bash
make install          # venv + backend deps + frontend deps
cp .env.example .env  # then add your GOOGLE_API_KEY
```

Get a Google AI key at <https://aistudio.google.com/apikey>.

### 2. Database

The app needs **PostgreSQL with the pgvector extension** — the RAG layer stores
`vector(1024)` columns and queries them with the `<=>` cosine operator.

**Hosted (recommended — this is what production uses):** create a free
[Neon](https://neon.tech) project, enable pgvector, and put the connection
string in `.env`. Nothing else to run locally.

```sql
CREATE EXTENSION IF NOT EXISTS vector;   -- once, in the Neon SQL editor
```

**Local:** `docker compose up -d db` starts Postgres 16 with pgvector
preinstalled. Docker is a **development convenience only** — it is not used by
any deployment target. If you use Neon for development too, you never need it.

Then, against whichever database you chose:

```bash
make migrate   # apply migrations 001-003
make seed      # chunk, embed and index the policy documents
```

### 3. Run

```bash
make dev-api   # http://localhost:8000  (docs at /docs)
make dev-web   # http://localhost:3000
```

Or the whole stack in Docker: `make up`.

### 4. See it work

```bash
make demo      # submits one report and prints the full triage result
```

---

## What it does

### Eight abuse categories

`fraud_scam` · `harassment_bullying` · `hate_speech` · `spam_inauthentic` ·
`violence_threats` · `csam_child_safety` · `ip_violation` · `other`

Each ships with a definition, worked examples and an explicit "what this is
**not**" — the boundary cases that separate a rude comment from harassment.

### Three focused agents

| Agent | Responsibility | Output |
|---|---|---|
| Classifier | Which category, and how sure | category + confidence + reasoning |
| Severity | How urgent | P0–P4, priority 1–100 |
| Action | What to do about it | enforcement action + policy citations |

Splitting the work means each stage is independently testable and swappable —
the severity model can change without touching classification.

### Enforcement ladder

```
no_action → warn_user → restrict_feature → temp_suspend (24h/7d/30d)
          → content_removal → permanent_ban → escalate_law_enforcement
```

### Guardrails

| Guardrail | Phase | What it does |
|---|---|---|
| Prompt-injection detection | Input | Flags manipulation attempts in report text |
| PII redaction | Input | Removes emails, phones, SSNs, cards, IPs, wallets before inference |
| Schema validation | Output | Strict parsing with one automatic repair attempt |
| Confidence calibration | Output | Corrects systematic model over-confidence |
| Consistency checks | Output | Rejects incoherent severity/action pairs |
| Hard escalation rules | Output | Non-negotiable routes to human review |

**Guardrails are additive, never blocking.** A suspected injection *flags* a
report; it never suppresses it. A false positive in Trust & Safety means
silencing a real victim, which is worse than an extra human review. Detections
inside reported speech ("they told me to ignore the rules") are automatically
down-weighted.

#### Hard rules the model cannot override

- Child safety → always P0, always escalated
- Violence threats above 0.7 confidence → always human review
- Permanent ban below 0.8 confidence → human review
- Any classification below 0.5 confidence → human review
- Reports under 20 characters → human review
- An **irreversible** action (permanent ban, law enforcement) on a P2-or-lower
  severity → human review. The two agents disagreeing about how serious a
  report is means neither verdict should be trusted unreviewed.

### RAG grounding

Policy documents are section-chunked, embedded with `gemini-embedding-001` at
1024 dimensions, and stored in pgvector with a cosine index. Retrieval queries
are built from the **classifier's reasoning**, not the raw report, so they use
policy vocabulary rather than the reporter's slang — and redacted PII
placeholders never pollute the embedding.

Every recommendation carries the passages it relied on, plus a grounding score.

---

## Tech stack

| Component | Choice | Why |
|---|---|---|
| LLM | Google Gemini (Flash by default) | Strong structured output; native JSON mode |
| Embeddings | `gemini-embedding-001` | Matryoshka — 1024 dims fits the existing pgvector column |
| Vector store | pgvector on Postgres | One database for relational and vector data |
| Backend | FastAPI + SQLAlchemy 2 async | Type-safe, async, generated OpenAPI |
| Frontend | React 18 + Vite + Tailwind + Framer Motion | |
| Metrics | Prometheus | Latency, tokens, guardrail counters at `/metrics` |

### Model selection

`PRIMARY_MODEL` handles normal traffic. `FALLBACK_MODEL` (cheaper, faster) is
used for automod-sourced reports that have already been machine-filtered. Both
are environment variables — no code change to switch.

Defaults are `gemini-flash-latest` and `gemini-3.5-flash-lite`. The `-latest`
aliases are deliberate: Google retires pinned model versions for *new* API keys
without notice, and a hardcoded name that worked last month returns 404 today.

Pro models require billing on the Google Cloud project — on the free tier they
return HTTP 429 with a quota of zero. The free tier also allows only
**5 requests/minute**, and one triage costs 3, so expect throttling above
~1.5 reports/minute until billing is enabled.

---

## API

Interactive docs at `/docs`; schema at `/openapi.json`.

```bash
# Submit a report (triage runs in the background)
curl -X POST http://localhost:8000/api/v1/reports \
  -H 'Content-Type: application/json' \
  -d '{
    "reporter_user_id": "user_123",
    "reported_user_id": "user_456",
    "report_text": "This user sent me threatening messages after I blocked them.",
    "reported_content_type": "message"
  }'

# Trigger triage explicitly and wait for the result
curl -X POST http://localhost:8000/api/v1/triage/{report_id}

# Result, report and audit trail in one call
curl http://localhost:8000/api/v1/triage/{report_id}/detail
```

| Route | Purpose |
|---|---|
| `GET /api/v1/health` · `/ready` · `/live` | Probes (`/ready` returns 503 when a dependency is missing) |
| `POST/GET /api/v1/reports` | Submit and list reports (filter, search, sort, paginate) |
| `PATCH /api/v1/reports/{id}` | Record a reviewer decision |
| `GET /api/v1/reports/{id}/audit` | Full audit trail |
| `POST /api/v1/triage/{id}` · `/batch` | Run the pipeline |
| `GET /api/v1/triage/{id}/detail` | Result + report + audit in one request |
| `GET/POST /api/v1/policies` | Manage and reindex policy documents |
| `GET /api/v1/dashboard/stats` · `/stats/trends` · `/system` | Dashboard data |

---

## Testing

```bash
make test        # 296 tests
make coverage    # HTML report at htmlcov/index.html
```

Currently **89% line coverage** on the backend. Tests run against in-memory
SQLite and need no API key or database — the Postgres-only column types
(`ENUM`, `ARRAY`, `vector`) degrade to portable equivalents via
`app/models/types.py`, so the migration DDL stays exactly what production gets.

Agent behaviour is tested with deterministic fakes, so the suite covers the full
pipeline — guardrails, stage-to-stage data flow, escalation rules, failure
isolation — without spending a token.

---

## Deployment

### Vercel (frontend + API together)

The repo is Vercel-ready: the React app is served statically and `api/index.py`
exposes the FastAPI app as a serverless function.

1. Import the repo in Vercel.
2. Set environment variables: `GOOGLE_API_KEY`, `DATABASE_URL`, `SECRET_KEY`.
   Use a **pooled** connection string (Neon's `-pooler` host, or Supabase's
   session pooler) — serverless functions open a connection per invocation.
   The URL is normalised automatically: `postgresql://` becomes
   `postgresql+asyncpg://`, `sslmode=require` becomes `ssl=require`, and
   libpq-only parameters asyncpg would reject are stripped.

   Docker plays no part in a Vercel deploy — the frontend is served statically
   and `api/index.py` runs as a Python serverless function.
3. Deploy. `vercel.json` handles the rewrites, caching and security headers.

Run migrations and seeding from your machine against the same database:

```bash
DATABASE_URL='postgresql+asyncpg://…' make migrate
DATABASE_URL='postgresql+asyncpg://…' make seed
```

### Railway / Fly / any container host

`backend/Dockerfile` builds a non-root image with a health check;
`backend/railway.toml` runs migrations before boot.

---

## Project layout

```
backend/
  app/
    agents/       # orchestrator + the three agent chains
    api/          # FastAPI routes and dependencies
    guardrails/   # injection detection, PII redaction, calibration, validation
    llm/          # Google AI provider layer — the only provider-aware module
    models/       # SQLAlchemy models and portable column types
    rag/          # chunker, embedder, pgvector retriever
    schemas/      # Pydantic request/response models
    services/     # business logic
  alembic/        # migrations 001-003
  data/policies/  # community guidelines
  tests/          # unit + integration
frontend/
  src/
    components/   # layout + landing-page building blocks
    pages/        # landing, dashboard, reports, detail, submit, policies, metrics
    lib/          # shared labels and formatters
api/index.py      # Vercel serverless entry point
```

Swapping model providers means changing `app/llm/` only — nothing else imports
a provider SDK.

---

## Design decisions

**Why multi-agent instead of one prompt?** Each agent has a single
responsibility, so each is separately testable, debuggable and upgradable. One
prompt doing all three jobs is a regression away from being untestable.

**Why RAG instead of fine-tuning?** Policies change constantly. RAG updates with
a re-index; fine-tuning needs a retrain and drifts from current policy the day
it ships.

**Why pgvector instead of a dedicated vector database?** One datastore, one
backup story, no cross-service latency, no extra bill.

**Why cap confidence instead of trusting the model?** LLMs are systematically
over-confident. Short reports, multi-label ambiguity and hedging language all
reduce the score, and anything under 0.5 goes to a human.

**Why does the system never auto-action high-stakes cases?** Permanent bans and
law-enforcement escalations are irreversible. The pipeline recommends; a human
decides.

---

## Remaining risks & follow-up work

- **Free-tier Gemini quotas are the practical ceiling.** 5 generate-requests
  per minute (a triage costs 3) and ~100 embedded texts per minute. Retries
  honour the server's `retryDelay`, so seeding and triage recover rather than
  fail — but throughput is capped until billing is enabled on the Cloud project.
- **Rate limiting is per-process.** The in-memory sliding window in
  `app/api/deps.py` is correct for a single server, but each serverless instance
  keeps its own counters. Move to Redis before relying on it at scale.
- **Background triage is best-effort.** `AUTO_TRIAGE_ON_SUBMIT` uses FastAPI
  background tasks. If the process dies mid-run the report stays in `submitted`
  and needs a manual re-trigger. A durable queue is the right fix for
  high-volume production.
- **Serverless cold starts.** A cold Vercel invocation pays model-client setup
  before the first token. `maxDuration` is 60s; three sequential Pro calls on a
  long report can approach that. Switch `PRIMARY_MODEL` to `gemini-2.5-flash`
  if you see timeouts.
- **Calibration constants are hand-tuned.** The confidence adjustments encode
  reasonable priors, not measured ones. Fit them against a labelled set before
  trusting `is_auto_actionable` in production.
- **No authentication.** Every endpoint is open, and the reviewer console posts
  a hardcoded `reviewer_console` ID. Add real auth before exposing this publicly.
- **Injection detection is pattern-based.** It catches known phrasings and
  simple obfuscation, not novel semantic attacks. It is a tripwire, not a
  boundary — which is why it flags rather than blocks.

---

## License

MIT — see `LICENSE`.
