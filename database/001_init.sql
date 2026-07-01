CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS projects (
  project_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  idea_name TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN (
    'draft','intake','awaiting_research_approval','researching','awaiting_experiment_approval',
    'experimenting','awaiting_final_approval','reporting','completed','archived','cancelled','failed'
  )),
  stage TEXT NOT NULL,
  owner_id TEXT,
  idea_payload JSONB NOT NULL,
  validation_state JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS workflow_events (
  event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  source_agent_id TEXT,
  target_agent_id TEXT,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  idempotency_key TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (project_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS agent_runs (
  agent_run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  agent_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued','running','completed','blocked','failed','escalated')),
  input_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  output_payload JSONB,
  error_payload JSONB,
  retry_count INTEGER NOT NULL DEFAULT 0,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sources (
  source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  canonical_url TEXT UNIQUE,
  title TEXT,
  publisher TEXT,
  source_tier SMALLINT CHECK (source_tier BETWEEN 1 AND 3),
  publication_date DATE,
  accessed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  content_hash TEXT,
  raw_metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS claims (
  claim_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  claim_text TEXT NOT NULL,
  claim_type TEXT NOT NULL CHECK (claim_type IN ('fact','assumption','inference','counterclaim')),
  confidence NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (confidence BETWEEN 0 AND 100),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','supported','challenged','rejected','archived')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS evidence_records (
  evidence_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  claim_id UUID REFERENCES claims(claim_id) ON DELETE SET NULL,
  source_id UUID REFERENCES sources(source_id) ON DELETE SET NULL,
  stance TEXT NOT NULL CHECK (stance IN ('supports','contradicts','contextualizes')),
  excerpt TEXT NOT NULL,
  interpretation TEXT,
  reliability_score NUMERIC(5,2) NOT NULL CHECK (reliability_score BETWEEN 0 AND 100),
  freshness_score NUMERIC(5,2) NOT NULL CHECK (freshness_score BETWEEN 0 AND 100),
  geography TEXT,
  limitations TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_insights (
  insight_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  segment_name TEXT NOT NULL,
  evidence_type TEXT NOT NULL CHECK (evidence_type IN ('interview','survey','review','forum','observation','simulation')),
  insight_text TEXT NOT NULL,
  verbatim_quote TEXT,
  confidence NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (confidence BETWEEN 0 AND 100),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS competitors (
  competitor_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  url TEXT,
  category TEXT NOT NULL CHECK (category IN ('direct','indirect','substitute','non_consumption','future_threat')),
  target_user TEXT,
  pricing JSONB NOT NULL DEFAULT '{}'::jsonb,
  strengths JSONB NOT NULL DEFAULT '[]'::jsonb,
  weaknesses JSONB NOT NULL DEFAULT '[]'::jsonb,
  evidence_links JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS risks (
  risk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  category TEXT NOT NULL,
  description TEXT NOT NULL,
  likelihood SMALLINT NOT NULL CHECK (likelihood BETWEEN 1 AND 5),
  impact SMALLINT NOT NULL CHECK (impact BETWEEN 1 AND 5),
  detectability SMALLINT NOT NULL CHECK (detectability BETWEEN 1 AND 5),
  priority_score SMALLINT GENERATED ALWAYS AS (likelihood * impact * detectability) STORED,
  mitigation TEXT,
  owner TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','mitigating','accepted','closed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS approvals (
  approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  checkpoint_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','changes_requested')),
  reviewer_id TEXT,
  notes TEXT,
  decision_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  decided_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reports (
  report_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  report_type TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL CHECK (status IN ('draft','audited','approved','published','archived')),
  content JSONB NOT NULL,
  storage_uri TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(project_id, report_type, version)
);

CREATE INDEX IF NOT EXISTS idx_events_project ON workflow_events(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_project ON agent_runs(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_evidence_project ON evidence_records(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_claims_project ON claims(project_id, status);
CREATE INDEX IF NOT EXISTS idx_risks_project ON risks(project_id, priority_score DESC);
