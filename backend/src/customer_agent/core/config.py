from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    service_name: str = "ecommerce-customer-agent"
    environment: str = "test"
    database_url: str = "sqlite:///./customer_agent.db"
    model_config = SettingsConfigDict(env_prefix="CUSTOMER_AGENT_", extra="ignore")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
