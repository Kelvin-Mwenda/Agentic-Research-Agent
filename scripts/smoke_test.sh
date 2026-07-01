#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${BASE_URL:-http://localhost:8000}"

curl -fsS "$BASE_URL/health" | jq .
PROJECT=$(curl -fsS -X POST "$BASE_URL/v1/projects" -H 'Content-Type: application/json' --data @examples/idea_submission.json)
echo "$PROJECT" | jq .
PROJECT_ID=$(echo "$PROJECT" | jq -r .project_id)
curl -fsS -X POST "$BASE_URL/v1/projects/$PROJECT_ID/run" | jq .
