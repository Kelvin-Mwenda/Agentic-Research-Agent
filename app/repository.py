import json
from contextlib import contextmanager
from typing import Any
from psycopg import connect
from psycopg.rows import dict_row
from .settings import get_settings

@contextmanager
def db():
    conn = connect(get_settings().database_url, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def create_project(payload: dict[str, Any]) -> dict[str, Any]:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO projects (idea_name, status, stage, owner_id, idea_payload)
                VALUES (%s, 'intake', 'intake', %s, %s::jsonb)
                RETURNING project_id::text, idea_name, status, stage, created_at
                """,
                (payload["idea_name"], payload.get("owner_id"), json.dumps(payload)),
            )
            return cur.fetchone()

def get_project(project_id: str) -> dict[str, Any] | None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM projects WHERE project_id = %s", (project_id,))
            return cur.fetchone()

def set_project_status(project_id: str, status: str, stage: str, validation_state: dict[str, Any] | None = None) -> None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE projects
                SET status = %s, stage = %s, validation_state = COALESCE(%s::jsonb, validation_state), updated_at = now()
                WHERE project_id = %s
                """,
                (status, stage, json.dumps(validation_state) if validation_state is not None else None, project_id),
            )

def insert_event(project_id: str, event_type: str, source_agent_id: str | None, payload: dict[str, Any], idempotency_key: str) -> None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO workflow_events (project_id, event_type, source_agent_id, payload, idempotency_key)
                VALUES (%s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (project_id, idempotency_key) DO NOTHING
                """,
                (project_id, event_type, source_agent_id, json.dumps(payload), idempotency_key),
            )

def save_agent_run(project_id: str, agent_id: str, status: str, input_payload: dict[str, Any], output_payload: dict[str, Any] | None = None, error_payload: dict[str, Any] | None = None) -> None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO agent_runs (project_id, agent_id, status, input_payload, output_payload, error_payload, started_at, completed_at)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, now(), now())
                """,
                (project_id, agent_id, status, json.dumps(input_payload), json.dumps(output_payload) if output_payload else None, json.dumps(error_payload) if error_payload else None),
            )

def create_approval(project_id: str, checkpoint_id: str) -> None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO approvals (project_id, checkpoint_id, status)
                VALUES (%s, %s, 'pending')
                ON CONFLICT DO NOTHING
                """,
                (project_id, checkpoint_id),
            )

def decide_approval(project_id: str, checkpoint_id: str, status: str, reviewer_id: str, notes: str, decision_payload: dict[str, Any]) -> None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE approvals
                SET status=%s, reviewer_id=%s, notes=%s, decision_payload=%s::jsonb, decided_at=now()
                WHERE project_id=%s AND checkpoint_id=%s AND status='pending'
                """,
                (status, reviewer_id, notes, json.dumps(decision_payload), project_id, checkpoint_id),
            )

def latest_approval(project_id: str, checkpoint_id: str) -> dict[str, Any] | None:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM approvals
                WHERE project_id=%s AND checkpoint_id=%s
                ORDER BY created_at DESC LIMIT 1
                """,
                (project_id, checkpoint_id),
            )
            return cur.fetchone()

def list_agent_runs(project_id: str) -> list[dict[str, Any]]:
    with db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM agent_runs WHERE project_id=%s ORDER BY created_at", (project_id,))
            return list(cur.fetchall())
