from customer_agent.core.config import Settings


def test_database_pool_settings_keep_safe_defaults() -> None:
    settings = Settings()

    assert settings.database_url == "sqlite:///./customer_agent.db"
    assert settings.db_pool_size == 5
    assert settings.db_max_overflow == 10
    assert settings.db_pool_timeout_seconds == 30
    assert settings.db_pool_recycle_seconds == 1800
    assert settings.db_pool_pre_ping is True


def test_database_pool_settings_can_be_overridden_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("CUSTOMER_AGENT_DB_POOL_SIZE", "7")
    monkeypatch.setenv("CUSTOMER_AGENT_DB_MAX_OVERFLOW", "3")
    monkeypatch.setenv("CUSTOMER_AGENT_DB_POOL_TIMEOUT_SECONDS", "12")
    monkeypatch.setenv("CUSTOMER_AGENT_DB_POOL_RECYCLE_SECONDS", "900")
    monkeypatch.setenv("CUSTOMER_AGENT_DB_POOL_PRE_PING", "false")

    settings = Settings()

    assert settings.db_pool_size == 7
    assert settings.db_max_overflow == 3
    assert settings.db_pool_timeout_seconds == 12
    assert settings.db_pool_recycle_seconds == 900
    assert settings.db_pool_pre_ping is False
