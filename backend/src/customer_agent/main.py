from fastapi import FastAPI

from customer_agent.api.agent import router as agent_router
from customer_agent.api.approvals import router as approvals_router
from customer_agent.api.cases import router as cases_router
from customer_agent.api.health import router as health_router
from customer_agent.api.memory import router as memory_router
from customer_agent.api.observability import router as observability_router
from customer_agent.api.production_readiness import router as production_readiness_router
from customer_agent.api.refunds import router as refunds_router
from customer_agent.core.config import get_settings
from customer_agent.core.database import ensure_database_schema_ready, initialize_local_database_if_needed


def create_app() -> FastAPI:
    initialize_local_database_if_needed()
    ensure_database_schema_ready()
    app = FastAPI(title=get_settings().service_name)
    app.include_router(health_router)
    app.include_router(observability_router)
    app.include_router(cases_router)
    app.include_router(agent_router)
    app.include_router(approvals_router)
    app.include_router(refunds_router)
    app.include_router(memory_router)
    app.include_router(production_readiness_router)
    return app


app = create_app()
