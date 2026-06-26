from pydantic import BaseModel, Field


class InputGuardrailResult(BaseModel):
    status: str = "passed"
    category: str | None = None
    reason: str | None = None
    action: str = "allow"


class OutputGuardrailResult(BaseModel):
    status: str = "passed"
    category: str | None = None
    reason: str | None = None
    action: str = "allow"
    checked_categories: list[str] = Field(
        default_factory=lambda: ["pii_leakage", "unauthorized_commitment", "policy_conflict"]
    )
