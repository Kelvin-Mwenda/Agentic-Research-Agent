import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import call_openai_compatible, tavily_search
from app.settings import get_settings


async def main():
    settings = get_settings()

    print("Checking configuration...")
    print(f"Execution mode: {settings.execution_mode}")
    print(f"Model: {settings.openai_model}")
    print(f"OpenAI key present: {bool(settings.openai_api_key)}")
    print(f"Tavily key present: {bool(settings.tavily_api_key)}")

    if settings.execution_mode != "live":
        raise RuntimeError("EXECUTION_MODE must be live.")

    print("\n1. Testing Tavily search...")
    sources = await tavily_search(
        "Kenya small retail businesses inventory management challenges",
        max_results=1,
    )

    if not sources:
        raise RuntimeError("Tavily returned no results.")

    first_source = sources[0]

    print(f"Search successful: {first_source.get('title', 'Untitled')}")
    print(f"URL: {first_source.get('url', 'No URL')}")

    print("\n2. Testing OpenRouter structured output...")

    idea = {
        "idea_name": "Retail WhatsApp Operations Assistant",
        "problem_statement": (
            "Small retail shop owners struggle to track stock, "
            "daily sales, and customer debts."
        ),
        "proposed_solution": (
            "A WhatsApp-first assistant for sales, stock, debt "
            "tracking, and daily summaries."
        ),
        "target_users": ["small retail shop owners"],
        "geography": "Kenya",
    }

    finding = await call_openai_compatible(
        "problem_discovery_agent",
        idea,
        [first_source],
    )

    print("\nOpenRouter structured-output test successful.")
    print(f"Agent status: {finding.status}")
    print(f"Citations: {finding.citations}")
    print(f"Summary: {finding.summary}")

    print("\nFull structured finding:")
    print(finding.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())