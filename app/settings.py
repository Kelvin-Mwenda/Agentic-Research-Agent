from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "postgresql://research:research@localhost:5432/researchdb"
    redis_url: str = "redis://localhost:6379/0"
    execution_mode: str = "demo"  # demo | live
    allow_external_outreach: bool = False
    require_human_approval_for_external_actions: bool = True
    max_parallel_research_agents: int = 4
    llm_provider: str = "openai_compatible"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = ""
    search_provider: str = "tavily"
    tavily_api_key: str = ""

@lru_cache
def get_settings() -> Settings:
    return Settings()
