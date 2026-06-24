from customer_agent.approval.schemas import ApprovalRequest, ApprovalRequestCreate


class ApprovalService:
    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def create(self, payload: ApprovalRequestCreate) -> ApprovalRequest:
        request = ApprovalRequest(**payload.model_dump())
        self._requests[request.approval_id] = request
        return request
