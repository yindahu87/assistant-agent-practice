from typing import Literal

from pydantic import BaseModel, Field


ReadinessStatus = Literal["reserved", "mocked"]


class ProductionReadinessItem(BaseModel):
    key: str
    status: ReadinessStatus
    current_mode: str
    target: str
    boundary: str
    risk: str


class ProductionReadinessResponse(BaseModel):
    environment: str
    items: list[ProductionReadinessItem] = Field(default_factory=list)
