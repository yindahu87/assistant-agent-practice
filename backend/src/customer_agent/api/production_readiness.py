from fastapi import APIRouter

from customer_agent.core.config import get_settings
from customer_agent.production_readiness.schemas import ProductionReadinessResponse
from customer_agent.production_readiness.service import build_production_readiness

router = APIRouter(prefix="/api/production-readiness", tags=["production-readiness"])


@router.get("")
def get_production_readiness() -> ProductionReadinessResponse:
    return build_production_readiness(get_settings())
