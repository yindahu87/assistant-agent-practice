from collections.abc import Iterator
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from customer_agent.core.config import Settings, get_settings
from customer_agent.persistence.models import Base


class DatabaseMigrationError(RuntimeError):
    pass


def is_sqlite_database_url(database_url: str) -> bool:
    return database_url.startswith("sqlite")


def create_engine_for_url(database_url: str, settings: Settings | None = None) -> Engine:
    if is_sqlite_database_url(database_url):
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

    resolved_settings = settings or get_settings()
    return create_engine(
        database_url,
        pool_size=resolved_settings.db_pool_size,
        max_overflow=resolved_settings.db_max_overflow,
        pool_timeout=resolved_settings.db_pool_timeout_seconds,
        pool_recycle=resolved_settings.db_pool_recycle_seconds,
        pool_pre_ping=resolved_settings.db_pool_pre_ping,
        future=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


engine = create_engine_for_url(get_settings().database_url)
SessionLocal = create_session_factory(engine)


def initialize_database(target_engine: Engine = engine) -> None:
    Base.metadata.create_all(bind=target_engine)
    if target_engine.dialect.name == "sqlite":
        ensure_sqlite_schema_compatibility(target_engine)


def ensure_sqlite_schema_compatibility(target_engine: Engine) -> None:
    inspector = inspect(target_engine)
    table_names = set(inspector.get_table_names())
    if "refund_records" in table_names:
        columns = {column["name"] for column in inspector.get_columns("refund_records")}
        if "refund_request_id" not in columns:
            with target_engine.begin() as connection:
                connection.execute(text("ALTER TABLE refund_records ADD COLUMN refund_request_id VARCHAR(80)"))
                connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_refund_records_refund_request_id ON refund_records (refund_request_id)"))
    if "controlled_execution_keys" in table_names:
        columns = {column["name"] for column in inspector.get_columns("controlled_execution_keys")}
        if "refund_request_id" not in columns:
            with target_engine.begin() as connection:
                connection.execute(text("ALTER TABLE controlled_execution_keys ADD COLUMN refund_request_id VARCHAR(80)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_controlled_execution_keys_refund_request_id ON controlled_execution_keys (refund_request_id)"))


def initialize_local_database_if_needed() -> None:
    if is_sqlite_database_url(get_settings().database_url):
        initialize_database()


def get_alembic_head_revision(alembic_ini_path: Path | None = None) -> str:
    backend_root = Path(__file__).resolve().parents[3]
    config = Config(str(alembic_ini_path or backend_root / "alembic.ini"))
    head_revision = ScriptDirectory.from_config(config).get_current_head()
    if head_revision is None:
        raise DatabaseMigrationError("Alembic head revision is not configured")
    return head_revision


def get_database_current_revision(target_engine: Engine) -> str | None:
    try:
        with target_engine.connect() as connection:
            return connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    except SQLAlchemyError as exc:
        raise DatabaseMigrationError("Database schema is missing Alembic version state") from exc


def ensure_database_schema_ready(
    settings: Settings | None = None,
    target_engine: Engine | None = None,
) -> None:
    resolved_settings = settings or get_settings()
    if is_sqlite_database_url(resolved_settings.database_url):
        return

    expected_revision = get_alembic_head_revision()
    current_revision = get_database_current_revision(target_engine or engine)
    if current_revision != expected_revision:
        raise DatabaseMigrationError(
            "Database schema is not at Alembic head: "
            f"current={current_revision!r}, head={expected_revision!r}"
        )


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def check_database() -> bool:
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1")).scalar_one()
        return True
    except Exception:
        return False
