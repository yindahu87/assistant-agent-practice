from fastapi import APIRouter

from customer_agent.core.config import get_settings
from customer_agent.core.database import check_database

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    settings = get_settings()
    database_ok = check_database()
    return {
        "service": settings.service_name,
        "status": "ok" if database_ok else "degraded",
        "environment": settings.environment,
        "database": {"status": "ok" if database_ok else "unavailable"},
    }
