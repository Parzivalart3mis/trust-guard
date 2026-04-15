# Trust & Safety Triage Agent

An LLM-powered multi-agent system that automatically classifies, prioritizes, and recommends enforcement actions for user-submitted abuse reports — grounded in community guidelines via RAG, with production-grade guardrails.

## Overview

Content moderation at scale is one of tech's hardest problems. Human reviewers handle thousands of reports daily with inconsistent quality, high burnout, and slow response times.

This system demonstrates how LLMs can **assist** (not replace) human moderators by:

- **Classifying reports** across 8 abuse categories with calibrated confidence
- **Scoring severity** to ensure P0 (imminent danger) reports are seen first
- **Recommending enforcement actions** grounded in actual policy text (not hallucinated)
- **Flagging low-confidence cases** for human review instead of making risky auto-decisions
- **Providing a full audit trail** for accountability and appeal handling

## Architecture

```
┌─────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Report    │────▶│ Input Guardrails│────▶│  Classifier     │
│  Submitted  │     │ (PII/Injection) │     │   (Category)    │
└─────────────┘     └─────────────────┘     └────────┬────────┘
                                                      │
                       ┌──────────────────────────────┼──────────┐
                       │                              ▼          │
                       │  ┌─────────────────┐    ┌────────────┐  │
                       │  │  RAG Retriever  │◀───│  Severity  │  │
                       │  │  (Policy Chunks)│    │  Scorer    │  │
                       │  └────────┬────────┘    └─────┬──────┘  │
                       │           │                    │         │
                       │           ▼                    ▼         │
                       │  ┌─────────────────┐    ┌────────────┐  │
                       └──│ Action Recommender    │ (Priority) │──┘
                          │ (Grounded in Policy)  └────────────┘
                          └────────┬────────┘
                                   │
                                   ▼
                          ┌─────────────────┐
                          │ Output Guardrails│
                          │ (Calibration/Rules)│
                          └────────┬────────┘
                                   │
                                   ▼
                          ┌─────────────────┐
                          │  TriageResult   │
                          │  + Audit Log    │
                          └─────────────────┘
```

## Tech Stack

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| LLM Orchestration | LangChain (v0.2+) | Industry-standard agent framework |
| Primary LLM | Claude Sonnet 4 | Best reasoning for nuanced classification |
| Fallback LLM | Claude Haiku 4.5 | Cost optimization for clear-cut cases |
| Embeddings | Voyage AI | Anthropic-recommended embedding provider |
| Vector Store | pgvector | Single database for everything |
| Database | PostgreSQL 16 | Relational store with JSON support |
| Backend | FastAPI | Async, type-safe, auto-generated docs |
| Frontend | React + Tailwind | Modern reviewer dashboard |
| PII Detection | Microsoft Presidio | Open-source, configurable engine |

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Anthropic API key (for Claude LLM)
- Voyage AI API key (for embeddings)

### Setup

```bash
# Clone the repository
git clone <repo-url>
cd trust-safety-agent

# Copy environment template
cp .env.example .env
# Edit .env and add your API keys:
# ANTHROPIC_API_KEY=sk-ant-...
# VOYAGE_API_KEY=pa-...

# Start all services
make up

# Run database migrations
make migrate

# Seed policy documents and sample reports
make seed

# Open the dashboard
open http://localhost:3000
```

### API Usage

Submit a report:
```bash
curl -X POST http://localhost:8000/api/v1/reports \
  -H "Content-Type: application/json" \
  -d '{
    "reporter_user_id": "user_123",
    "reported_user_id": "user_456",
    "report_text": "This user sent threatening messages to me",
    "reported_content_type": "message",
    "report_source": "user"
  }'
```

Trigger triage:
```bash
curl -X POST http://localhost:8000/api/v1/triage/{report_id}
```

View triage result:
```bash
curl http://localhost:8000/api/v1/triage/{report_id}
```

## Multi-Agent Pipeline

### Agent 1: Classifier

Classifies reports into 8 categories:
- `fraud_scam` - Deceptive financial schemes
- `harassment_bullying` - Targeted abuse and stalking
- `hate_speech` - Attacks on protected characteristics
- `spam_inauthentic` - Bots and manipulation
- `violence_threats` - Physical harm threats
- `csam_child_safety` - Child exploitation (ZERO TOLERANCE)
- `ip_violation` - Copyright/trademark infringement
- `other` - Edge cases requiring human judgment

### Agent 2: Severity Scorer

Determines P0-P4 severity based on:
- Category inherent risk
- Threat specificity (named target, location details)
- Recidivism patterns
- Reach and virality
- Presence of minors
- Real-world crossover potential

### Agent 3: Action Recommender

Recommends enforcement from the escalation ladder:
```
no_action → warn_user → restrict_feature → temp_suspend (24h/7d/30d) 
→ permanent_ban → escalate_law_enforcement
```

Every recommendation is grounded in specific policy text via RAG.

## Guardrails

| Guardrail | Phase | Purpose |
|-----------|-------|---------|
| Prompt Injection Detector | Input | Detect manipulation attempts in report text |
| PII Redactor | Input | Remove personal info before LLM processing |
| Output Validator | Output | Ensure valid JSON schema and enum values |
| Confidence Calibrator | Output | Adjust overconfident scores, apply hard rules |
| Consistency Checker | Output | Validate severity-action alignment |

### Hard Escalation Rules

- CSAM → Always P0, always escalate to human review
- Violence threats with confidence > 0.7 → Minimum P1
- Permanent ban with confidence < 0.8 → Requires human review
- Low confidence (< 0.5) → Human review required

## RAG (Retrieval-Augmented Generation)

Policy documents are:
1. **Chunked** - Section-aware with 1000 token limit
2. **Embedded** - Using Voyage AI voyage-3-large
3. **Stored** - In pgvector with cosine similarity index
4. **Retrieved** - Based on classification reasoning, not raw report text

This ensures action recommendations cite actual policy passages, not hallucinated justifications.

## Testing

```bash
# Run all tests
make test

# Run with coverage
make coverage

# Run only unit tests
make test-unit

# Run only integration tests
make test-integration
```

## Evaluation

The system includes a labeled evaluation dataset:

```bash
# Run evaluation against ground truth
make eval
```

Metrics computed:
- Classification accuracy per category
- Severity agreement rate
- Confidence calibration curve
- Mean latency and token usage

## Database Schema

See `backend/alembic/versions/` for full schema.

Key tables:
- `reports` - Abuse reports submitted by users
- `triage_results` - LLM pipeline outputs
- `policy_documents` - Community guidelines
- `policy_chunks` - Vector-embedded document chunks
- `audit_logs` - Immutable compliance trail

## API Documentation

With the server running, view interactive docs at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Project Structure

```
trust-safety-agent/
├── backend/
│   ├── app/
│   │   ├── agents/          # Multi-agent pipeline
│   │   ├── api/             # FastAPI routes
│   │   ├── guardrails/      # Safety systems
│   │   ├── models/          # SQLAlchemy models
│   │   ├── rag/             # Vector retrieval
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic
│   │   └── utils/           # Logging, metrics
│   ├── data/policies/       # Community guidelines
│   └── tests/
├── frontend/                # React dashboard
├── docker-compose.yml
└── README.md
```

## Design Decisions

**Why multi-agent over single-prompt?**
Each agent has a focused responsibility, making the system more testable, debuggable, and upgradable. We can swap the severity model without touching classification.

**Why RAG over fine-tuning?**
Policies change frequently. RAG lets us update guidelines without retraining. Fine-tuning is expensive and creates a static model that drifts from current policy.

**Why pgvector over Pinecone?**
Single database for everything reduces operational complexity. No external service to manage, no additional costs, no network latency to external vector DB.

**Why additive (not blocking) guardrails?**
False positives on injection detection are dangerous in T&S - we might suppress real abuse reports. We flag and escalate instead of blocking.

## License

MIT License - See LICENSE file for details.

## Contributing

This is a portfolio project demonstrating production-grade Trust & Safety architecture. While not accepting external contributions, the code is open for educational use.
