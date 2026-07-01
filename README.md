# Agentic Research & Idea Validation Starter Kit

This starter kit implements a **safe first slice** of the research system:

1. Create an idea project.
2. Persist project state in PostgreSQL.
3. Run a LangGraph-controlled research pass.
4. Run the seven core research agents concurrently.
5. Store all agent outputs and audit state.
6. Pause at a human-review checkpoint.
7. Bridge intake and approvals through n8n webhooks.

It starts in `EXECUTION_MODE=demo`. Demo mode does **not** invent research and deliberately blocks the evidence gate. Turn on `live` only after adding your LLM and research API credentials.

## Architecture

- **LangGraph**: agent control flow.
- **FastAPI**: stable API boundary for web, Slack, WhatsApp, and n8n.
- **PostgreSQL**: system of record and evidence ledger.
- **Redis**: reserved for queues/cache in the next phase.
- **n8n**: webhooks, external integrations, notifications, and approval routes.

## Prerequisites

- Docker Desktop or Docker Engine with Compose.
- Git optional, but recommended.
- A terminal.
- An OpenAI-compatible LLM credential for live analysis.
- A search-provider credential for live research. The included adapter expects Tavily.

## First run

```bash
cp .env.example .env
# Edit .env: set N8N_BASIC_AUTH_PASSWORD and N8N_ENCRYPTION_KEY before starting.
docker compose up --build
```

Open:

- API docs: `http://localhost:8000/docs`
- n8n: `http://localhost:5678`

## Test in demo mode

In a second terminal:

```bash
./scripts/smoke_test.sh
```

Expected behavior: project is created and research runs, but agents return `blocked` because demo mode does not perform external research. This is correct and proves the guardrail works.

## Turn on live research

Edit `.env`:

```dotenv
EXECUTION_MODE=live
OPENAI_API_KEY=your_key
OPENAI_MODEL=your_approved_model_name
TAVILY_API_KEY=your_key
```

Restart:

```bash
docker compose down
docker compose up --build
```

The live path first searches for sources and then sends only the retrieved source pack to the model. The model is instructed to cite supplied URLs only.

## Import n8n workflows

1. Log in to n8n.
2. Go to **Workflows**.
3. Choose **Import from File**.
4. Import `n8n/01_idea_intake_bridge.json`.
5. Import `n8n/02_approval_bridge.json`.
6. In each HTTP Request node, confirm `ORCHESTRATOR_URL` resolves to `http://api:8000` inside Docker.
7. Activate workflows only after testing.

## Submit an idea through n8n

After activating the intake workflow, send a POST request to:

```text
http://localhost:5678/webhook/agentic-research/ideas
```

Use the body in `examples/idea_submission.json`.

## Important next build items

This starter intentionally does not yet automate interviews, survey dispatch, report rendering, or Slack/WhatsApp sends. Add those only after the research evidence, approval policies, and access controls are tested.

## Production changes before real users

- Pin Docker image and Python dependency versions after testing.
- Move secrets from `.env` into a secrets manager.
- Place API and n8n behind HTTPS and authentication.
- Add a durable queue worker and dead-letter queue.
- Add row-level tenant isolation if serving more than one organization.
- Add a PostgreSQL-backed LangGraph checkpointer or explicit durable workflow checkpoints.
- Add audit logs, rate limiting, backups, monitoring, and incident alerts.
