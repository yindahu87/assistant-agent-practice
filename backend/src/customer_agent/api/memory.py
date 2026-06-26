from fastapi import APIRouter

from customer_agent.memory.policies import MemoryPolicy
from customer_agent.memory.schemas import MemoryWriteDecision, MemoryWriteRequest

router = APIRouter(prefix="/api/memory", tags=["memory"])
_memory_policy = MemoryPolicy()


@router.post("/write-decisions")
def evaluate_memory_write(payload: MemoryWriteRequest) -> MemoryWriteDecision:
    return _memory_policy.evaluate_write(payload)
