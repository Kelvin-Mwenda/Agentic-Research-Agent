"""Agent runtime.

DEMO mode is intentionally deterministic and does not invent real research.
LIVE mode requires both an LLM key and a search-provider key. It searches first,
then asks the model to interpret the retrieved material into a structured finding.
"""
import asyncio
import json
from pathlib import Path
from typing import Any
import httpx
from .schemas import AgentFinding
from .settings import get_settings
from copy import deepcopy
import re

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "agents.json"
AGENTS = {a["agent_id"]: a for a in json.loads(CONFIG_PATH.read_text())["agents"]}

RESEARCH_AGENT_IDS = [
    "problem_discovery_agent", "user_research_agent", "market_research_agent",
    "competitor_research_agent", "feasibility_agent", "business_model_agent",
    "risk_assessment_agent"
]

def make_openai_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    strict_schema = deepcopy(schema)

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" or "properties" in node:
                properties = node.get("properties", {})
                node["additionalProperties"] = False

                if properties:
                    node["required"] = list(properties.keys())

            for child in node.values():
                visit(child)

        elif isinstance(node, list):
            for child in node:
                visit(child)

    visit(strict_schema)
    return strict_schema

def _to_string_list(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []

    if isinstance(value, list):
        return [
            str(item).strip()
            for item in value
            if str(item).strip()
        ]

    cleaned = str(value).strip()
    return [cleaned] if cleaned else []

def _to_string_list(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        value = value.strip()
        return [value] if value else []

    if isinstance(value, list):
        values: list[str] = []

        for item in value:
            if isinstance(item, str):
                item = item.strip()

                if item:
                    values.append(item)

            elif item is not None:
                text = str(item).strip()

                if text:
                    values.append(text)

        return values

    text = str(value).strip()
    return [text] if text else []


def _parse_possible_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value

    if not isinstance(value, str):
        return None

    cleaned = value.strip()

    fence_match = re.match(
        r"^```(?:json)?\s*(.*?)\s*```$",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


def _normalize_finding_item(raw_item: Any) -> dict[str, Any] | None:
    item = _parse_possible_json(raw_item)

    if not isinstance(item, dict):
        return None

    claim = str(
        item.get("claim")
        or item.get("finding")
        or item.get("insight")
        or item.get("title")
        or ""
    ).strip()

    if not claim:
        return None

    valid_strengths = {
        "strong",
        "moderate",
        "weak",
        "insufficient",
    }

    strength = str(
        item.get("evidence_strength")
        or item.get("strength")
        or "insufficient"
    ).lower().strip()

    if strength not in valid_strengths:
        strength = "insufficient"

    return {
        "claim": claim,
        "evidence": _to_string_list(
            item.get("evidence")
            or item.get("supporting_evidence")
            or item.get("details")
        ),
        "source_urls": _to_string_list(
            item.get("source_urls")
            or item.get("citations")
            or item.get("urls")
            or item.get("sources")
        ),
        "implication": str(
            item.get("implication")
            or item.get("why_it_matters")
            or item.get("recommendation")
            or ""
        ).strip(),
        "evidence_strength": strength,
        "limitations": _to_string_list(
            item.get("limitations")
            or item.get("caveats")
            or item.get("evidence_gaps")
        ),
    }


def normalize_llm_payload(
    content: str,
    agent_id: str,
) -> dict[str, Any]:
    """
    Converts imperfect LLM JSON into the strict AgentFinding structure.

    It never invents claims, evidence, or citations.
    """
    parsed = _parse_possible_json(content)

    if parsed is None:
        raise RuntimeError(
            "LLM output could not be parsed as JSON. "
            f"First 1200 characters:\n{content[:1200]}"
        )

    root: dict[str, Any] = {}

    if isinstance(parsed, dict):
        root = parsed

        raw_findings = (
            parsed.get("findings")
            or parsed.get("items")
            or parsed.get("results")
            or parsed.get("insights")
            or []
        )

    elif isinstance(parsed, list):
        raw_findings = parsed

    else:
        raise RuntimeError(
            "LLM returned JSON, but the top-level value was neither "
            "an object nor an array."
        )

    if not isinstance(raw_findings, list):
        raw_findings = [raw_findings]

    normalized_findings: list[dict[str, Any]] = []

    for raw_item in raw_findings:
        normalized = _normalize_finding_item(raw_item)

        if normalized:
            normalized_findings.append(normalized)

    root_citations = _to_string_list(
        root.get("citations")
        or root.get("source_urls")
        or root.get("sources")
    )

    nested_citations = [
        url
        for finding in normalized_findings
        for url in finding["source_urls"]
    ]

    citations = sorted(set(root_citations + nested_citations))

    summary = str(
        root.get("summary")
        or root.get("analysis")
        or root.get("conclusion")
        or ""
    ).strip()

    if not summary and normalized_findings:
        summary = " ".join(
            finding["claim"]
            for finding in normalized_findings[:3]
        )

    evidence_gaps = _to_string_list(
        root.get("evidence_gaps")
        or root.get("gaps")
    )

    counterevidence = _to_string_list(
        root.get("counterevidence")
        or root.get("counter_evidence")
        or root.get("risks")
    )

    if not normalized_findings:
        return {
            "agent_id": agent_id,
            "status": "blocked",
            "summary": (
                "The LLM returned JSON, but it did not contain usable "
                "research finding objects."
            ),
            "findings": [],
            "evidence_gaps": [
                "No usable structured findings were produced by the model."
            ],
            "counterevidence": [],
            "confidence": 0,
            "citations": [],
        }

    has_valid_citations = bool(citations)

    return {
        "agent_id": agent_id,
        "status": "completed" if has_valid_citations else "blocked",
        "summary": summary or (
            "The model produced findings but did not provide a summary."
        ),
        "findings": normalized_findings,
        "evidence_gaps": (
            evidence_gaps
            if has_valid_citations
            else evidence_gaps + [
                "No valid source URLs were attached to the findings."
            ]
        ),
        "counterevidence": counterevidence,
        "confidence": 40 if has_valid_citations else 0,
        "citations": citations,
    }


async def tavily_search(query: str, max_results: int = 5) -> list[dict[str, Any]]:
    settings = get_settings()

    if not settings.tavily_api_key:
        raise RuntimeError("TAVILY_API_KEY is missing")

    payload = {
        "query": query[:400],
        "search_depth": "advanced",
        "max_results": max_results,
        "include_answer": False,
        "include_raw_content": False,
    }

    headers = {
        "Authorization": f"Bearer {settings.tavily_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    return data.get("results", [])


def build_queries(agent_id: str, idea: dict[str, Any]) -> list[str]:
    problem = idea["problem_statement"]
    users = ", ".join(idea["target_users"])
    geo = idea.get("geography", "")
    base = f"{problem} target users {users} geography {geo}".strip()
    suffixes = {
        "problem_discovery_agent": ["problem prevalence statistics", "user complaints current workarounds"],
        "user_research_agent": ["user pain points frustrations reviews forums", "jobs to be done buyer behavior"],
        "market_research_agent": ["market size growth official statistics industry report", "demand spending behavior"],
        "competitor_research_agent": ["competitors alternatives pricing reviews", "substitutes manual workflow"],
        "feasibility_agent": ["technical architecture APIs constraints", "implementation feasibility costs"],
        "business_model_agent": ["pricing willingness to pay SaaS transaction fee", "unit economics benchmarks"],
        "risk_assessment_agent": ["regulatory privacy operational risks", "market failure modes"],
    }
    return [f"{base} {s}" for s in suffixes.get(agent_id, ["research evidence"])]



async def call_openai_compatible(
    agent_id: str,
    idea: dict[str, Any],
    sources: list[dict[str, Any]],
) -> AgentFinding:
    settings = get_settings()

    if not settings.openai_api_key:
        raise RuntimeError("LLM API key is missing.")

    schema = make_openai_strict_schema(
        AgentFinding.model_json_schema()
    )

    allowed_urls = [
        str(source.get("url", "")).strip()
        for source in sources
        if source.get("url")
    ]

    source_pack = [
        {
            "title": source.get("title", "Untitled source"),
            "url": source.get("url", ""),
            "content": source.get("content", "")[:6000],
        }
        for source in sources
    ]

    system_prompt = """
        You are a rigorous startup research agent.

        Use only the source material supplied in the evidence pack.

        Never invent:
        - sources
        - URLs
        - quotes
        - statistics
        - competitors
        - user interviews
        - market claims

        Return exactly one JSON object.

        Do not return:
        - Markdown
        - code fences
        - a JSON array
        - explanatory text outside JSON

        Use this exact shape:

        {
        "agent_id": "string",
        "status": "completed or blocked",
        "summary": "string",
        "findings": [
            {
            "claim": "string",
            "evidence": ["string"],
            "source_urls": ["exact URL from supplied evidence pack"],
            "implication": "string",
            "evidence_strength": "strong, moderate, weak, or insufficient",
            "limitations": ["string"]
            }
        ],
        "evidence_gaps": ["string"],
        "counterevidence": ["string"],
        "confidence": 0,
        "citations": ["exact URL from supplied evidence pack"]
        }

        Rules:
        - The first character must be {.
        - The last character must be }.
        - Use only exact URLs supplied in the evidence pack.
        - Use empty arrays where evidence is unavailable.
        - Set status to blocked when evidence is inadequate.
        - Every finding must be a JSON object, not a JSON string.
        """.strip()

    user_prompt = json.dumps(
        {
            "agent_id": agent_id,
            "idea": idea,
            "evidence_pack": source_pack,
        },
        ensure_ascii=False,
    )

    payload = {
        "model": settings.openai_model,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
        "response_format": {
            "type": "json_object",
        },
        "provider": {
            "require_parameters": True,
        },
        "plugins": [
            {
                "id": "response-healing",
            }
        ],
        "temperature": 0.2,
    }

    endpoint = (
        f"{settings.openai_base_url.rstrip('/')}"
        "/chat/completions"
    )

    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
        "X-OpenRouter-Title": "Agentic Research Validation System",
    }

    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(
            endpoint,
            headers=headers,
            json=payload,
        )

    if response.is_error:
        raise RuntimeError(
            f"LLM request failed: HTTP {response.status_code}\n"
            f"{response.text}"
        )

    data = response.json()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            "The LLM response did not contain a normal Chat Completion "
            f"message. Raw response: {data}"
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(
            "The LLM returned an empty or non-text structured response."
        )

    normalized_payload = normalize_llm_payload(
        content,
        agent_id,
    )

    finding = AgentFinding.model_validate(
        normalized_payload
    )

    cleaned_findings = []

    for item in finding.findings:
        cleaned_findings.append(
            item.model_copy(
                update={
                    "source_urls": [
                        url
                        for url in item.source_urls
                        if url in allowed_urls
                    ]
                }
            )
        )

    valid_nested_urls = [
        url
        for item in cleaned_findings
        for url in item.source_urls
    ]

    valid_top_level_urls = [
        url
        for url in finding.citations
        if url in allowed_urls
    ]

    all_valid_citations = sorted(
        set(valid_top_level_urls + valid_nested_urls)
    )

    final_status = (
        "completed"
        if all_valid_citations and cleaned_findings
        else "blocked"
    )

    final_confidence = (
        finding.confidence
        if final_status == "completed"
        else 0
    )

    return finding.model_copy(
        update={
            "agent_id": agent_id,
            "status": final_status,
            "confidence": final_confidence,
            "citations": all_valid_citations,
            "findings": cleaned_findings,
        }
    )

async def run_agent(agent_id: str, idea: dict[str, Any]) -> AgentFinding:
    settings = get_settings()
    if settings.execution_mode != "live":
        return AgentFinding(
            agent_id=agent_id,
            status="blocked",
            summary="Demo mode: no external research was performed. Configure an LLM and search provider, then set EXECUTION_MODE=live.",
            evidence_gaps=["External research has not been configured."],
            counterevidence=[],
            confidence=0,
            citations=[]
        )
    queries = build_queries(agent_id, idea)
    search_results = []
    for query in queries:
        search_results.extend(await tavily_search(query))
    return await call_openai_compatible(agent_id, idea, search_results)

async def run_parallel_research(idea: dict[str, Any]) -> list[AgentFinding]:
    sem = asyncio.Semaphore(get_settings().max_parallel_research_agents)
    async def guarded(agent_id: str) -> AgentFinding:
        async with sem:
            try:
                return await run_agent(agent_id, idea)
            except Exception as exc:
                return AgentFinding(
                    agent_id=agent_id, status="failed", summary=f"Agent failed: {type(exc).__name__}",
                    evidence_gaps=[str(exc)], confidence=0
                )
    return await asyncio.gather(*(guarded(agent_id) for agent_id in RESEARCH_AGENT_IDS))
