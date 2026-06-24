from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from customer_agent.domain.enums import ToolRiskLevel


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    risk_level: ToolRiskLevel
    required_args: set[str]
    requires_user_confirmation: bool
    requires_human_approval: bool
    handler: Callable[[dict[str, Any]], Any] | None = None


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        self._tools[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)