from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from customer_agent.core.config import get_settings
from customer_agent.persistence.models import Base


def create_engine_for_url(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


engine = create_engine_for_url(get_settings().database_url)
SessionLocal = create_session_factory(engine)


def initialize_database(target_engine: Engine = engine) -> None:
    Base.metadata.create_all(bind=target_engine)


def initialize_local_database_if_needed() -> None:
    if get_settings().database_url.startswith("sqlite"):
        initialize_database()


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
