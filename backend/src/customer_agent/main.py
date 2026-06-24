from fastapi import FastAPI

from customer_agent.api.health import router as health_router
from customer_agent.core.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().service_name)
    app.include_router(health_router)
    return app


app = create_app()
