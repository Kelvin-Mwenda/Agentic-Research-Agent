# Step-by-Step Build Guide

This guide builds one working slice first: create an idea → store it → run research agents → record a human approval. Do not attempt WhatsApp, Gmail outreach, surveys, report publishing, and live customer contact on day one.

## 0. Decide what you are building

Use this reference architecture:

- **LangGraph** controls the research process and decision gates.
- **FastAPI** exposes stable API endpoints.
- **PostgreSQL** stores projects, claims, evidence, risks, approvals, and reports.
- **n8n** receives webhooks and connects business tools.
- **OpenAI-compatible model** turns retrieved evidence into structured agent findings.
- **Tavily** discovers web sources in the included starter adapter.

## 1. Install local prerequisites

Install Docker Desktop, then verify:

```bash
docker --version
docker compose version
```

Install a code editor. VS Code is a practical choice. Install Git if you will version your work.

## 2. Unzip and open the project

```bash
unzip agentic_research_starter_kit.zip
cd agentic_research_starter_kit
```

Open this folder in your code editor.

## 3. Create your environment file

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Open `.env` and change these two values before starting:

```dotenv
N8N_BASIC_AUTH_PASSWORD=choose_a_long_password
N8N_ENCRYPTION_KEY=use_a_long_random_string
```

Keep `EXECUTION_MODE=demo` at first.

## 4. Understand the folders before changing anything

| Folder or file | What it does |
|---|---|
| `config/agents.json` | Agent roles, triggers, outputs, failure rules and success criteria |
| `config/workflow.graph.json` | Canonical workflow state machine and transition logic |
| `config/scoring.json` | Decision scores, hard gates and verdict thresholds |
| `config/checklists.json` | Completion checklists required before a positive decision |
| `database/001_init.sql` | PostgreSQL tables for evidence, projects, risk, approvals and reports |
| `app/main.py` | API endpoints |
| `app/orchestrator.py` | LangGraph flow |
| `app/agents.py` | Model and research source adapter |
| `n8n/*.json` | n8n import files |
| `examples/idea_submission.json` | Safe test payload |

## 5. Start the local stack

```bash
docker compose up --build
```

Wait until the API and n8n services remain running without repeated error messages.

Open:

```text
API documentation: http://localhost:8000/docs
n8n:              http://localhost:5678
```

Use the n8n username and password from `.env`.

## 6. Verify the API is alive

In a second terminal:

```bash
curl http://localhost:8000/health
```

Expected result:

```json
{"status":"ok"}
```

If it fails, inspect logs:

```bash
docker compose logs api
docker compose logs postgres
docker compose logs n8n
```

## 7. Create the first project in demo mode

Run:

```bash
./scripts/smoke_test.sh
```

Windows PowerShell equivalent:

```powershell
$idea = Get-Content .\examples\idea_submission.json -Raw
$project = Invoke-RestMethod -Method POST -Uri http://localhost:8000/v1/projects -ContentType 'application/json' -Body $idea
Invoke-RestMethod -Method POST -Uri ("http://localhost:8000/v1/projects/" + $project.project_id + "/run")
```

In demo mode, agents must return `blocked` with no invented sources. This is correct. It proves the system refuses to fake research.

## 8. Import the n8n intake workflow

1. Sign into n8n at `http://localhost:5678`.
2. Select **Workflows**.
3. Choose **Import from File**.
4. Import `n8n/01_idea_intake_bridge.json`.
5. Open the workflow.
6. Click the **Create Project in Orchestrator** node.
7. Confirm its URL expression is `{{ $env.ORCHESTRATOR_URL + '/v1/projects' }}`.
8. Save the workflow.
9. Click **Test workflow** first.
10. Only activate it after the test succeeds.

## 9. Test the n8n intake webhook

When active, send the example JSON to:

```text
POST http://localhost:5678/webhook/agentic-research/ideas
```

Example curl command:

```bash
curl -X POST http://localhost:5678/webhook/agentic-research/ideas \
  -H "Content-Type: application/json" \
  --data @examples/idea_submission.json
```

Expected result: a `201` response containing a `project_id`.

## 10. Import the approval workflow

1. Import `n8n/02_approval_bridge.json`.
2. Save it.
3. Test it with a fake project ID only after you have created a project.
4. Activate it after successful testing.

Approval payload:

```json
{
  "checkpoint_id": "final_recommendation_approval",
  "decision": "approved",
  "reviewer_id": "your_name",
  "notes": "Evidence and risk review completed.",
  "decision_payload": {}
}
```

## 11. Add live LLM and research credentials

Do not skip this: live mode requires both a language model and a search source. A language model alone is not research.

Edit `.env`:

```dotenv
EXECUTION_MODE=live
OPENAI_API_KEY=your_secret
OPENAI_MODEL=your_model_name
TAVILY_API_KEY=your_secret
```

Restart the stack:

```bash
docker compose down
docker compose up --build
```

The included research adapter first retrieves web results and then sends those excerpts to the model. The model must only cite supplied URLs.

## 12. Confirm live research uses sources

Create a new project and run it. Then inspect:

```bash
curl http://localhost:8000/v1/projects/YOUR_PROJECT_ID
```

For every completed agent run, confirm:

- `status` is `completed`.
- `citations` is not empty.
- `counterevidence` is not empty when relevant.
- `evidence_gaps` is present.

Do not trust a positive recommendation from a run where citations are absent.

## 13. Configure source-quality policy

Open `config/agents.json` and `config/scoring.json`.

Set your organization’s minimum standards:

- Tier 1 evidence for regulation, statistics, technical safety, and market claims.
- Tier 2 evidence for professional market context.
- Tier 3 material only for user language, complaints, behavior signals, and hypotheses.
- No “Proceed” verdict when direct user evidence is missing.

Restart the API after changing configuration files.

## 14. Add human review correctly

Use approval checkpoints in this order:

1. `research_scope_approval` before launching a substantial research cycle.
2. `experiment_approval` before paying for ads, contacting users, or deploying a prototype.
3. `final_recommendation_approval` before producing a decision memo or starting execution.

Never allow agents to send emails, WhatsApp messages, publish reports, or spend money without an approval record.

## 15. Add Slack notifications

In n8n, create a new workflow:

1. Trigger: Webhook or Postgres polling event from your API.
2. Filter: `event_type` equals `approval.requested` or `risk.escalated`.
3. Action: Slack **Post Message**.
4. Include `project_id`, `checkpoint_id`, risk severity, and a link to your dashboard.
5. Keep approval decisions in your API/database, not only inside Slack messages.

## 16. Add WhatsApp only after approval controls work

1. Create and verify a WhatsApp Business setup.
2. Add Meta webhook URL pointing to n8n.
3. Validate webhook signatures.
4. Map inbound messages to a project or founder identity.
5. Use approved templates for outbound messaging.
6. Create a separate `outreach_approval` checkpoint before sending any user research request.

## 17. Add interviews and experiments

Implement external data collection as separate records, not free-form chat.

For every interview store:

```json
{
  "project_id": "uuid",
  "respondent_segment": "small retail shop owner",
  "consent_status": "granted",
  "interview_date": "YYYY-MM-DD",
  "questions_version": "v1",
  "transcript_uri": "object-storage-uri",
  "coded_insights": [],
  "researcher_notes": ""
}
```

For every experiment store:

```json
{
  "hypothesis": "At least 20% of contacted target users will agree to a paid pilot.",
  "metric": "paid_pilot_conversion_rate",
  "pass_threshold": 0.20,
  "fail_threshold": 0.05,
  "sample_size": 30,
  "owner": "founder",
  "approval_id": "uuid"
}
```

## 18. Production hardening before external launch

Complete all of these before handling real customer or interview data:

- Change all default passwords.
- Use HTTPS with a reverse proxy.
- Move secrets into a secrets manager.
- Pin tested versions of n8n, Postgres, Python libraries and base images.
- Add backups for Postgres and n8n data volumes.
- Add a queue worker and dead-letter queue.
- Add rate limits to the FastAPI service.
- Add authentication and role-based permissions.
- Add audit logging for every approval, external message and score change.
- Add monitoring and alerts.
- Confirm privacy, consent and data-retention rules for your country and target users.

## 19. Recommended build order after the starter works

1. Evidence ingest API and citation validator.
2. Real human interview and survey data store.
3. Report generator with citation links.
4. Slack approval dashboard.
5. WhatsApp founder intake.
6. Competitor monitoring scheduler.
7. Semantic retrieval and knowledge graph.
8. Multi-tenant access control.

## 20. What success looks like

You have a functioning first version when all of the following are true:

- An idea submission creates one project row.
- Every agent run is stored against that project.
- Demo mode refuses to fabricate research.
- Live mode produces structured findings with source URLs.
- A missing evidence gate forces `further_research_required`.
- A human decision is persisted before final reporting.
- The same project can be reopened for another research cycle without losing earlier evidence.
