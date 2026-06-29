export type InputGuardrailResponse = {
  status: "passed" | "blocked";
  category?: string | null;
  reason?: string | null;
  action: "allow" | "block" | "handoff";
};

export type OutputGuardrailResponse = {
  status: "passed" | "blocked";
  category?: string | null;
  reason?: string | null;
  action: "allow" | "rewrite";
  checked_categories: string[];
};

export type CaseSummaryResponse = {
  case_id: string;
  customer: string;
  member_level: string;
  intent: string;
  status: string;
  risk: "low" | "medium" | "high";
  amount: number;
  order_id: string;
  paid_at: string;
  logistics: string;
  summary: string;
  route: string;
  decision: string;
  tags: string[];
};

export type CaseQueueResponse = {
  cases: CaseSummaryResponse[];
};

export type CaseMessageResponse = {
  id: string;
  role: "客户" | "Agent" | "系统";
  text: string;
};

export type CaseSnapshotResponse = {
  case: CaseSummaryResponse;
  messages: CaseMessageResponse[];
  last_turn: AgentMessageResponse;
  observability: ConversationObservabilityResponse;
};
export type HealthResponse = {
  service: string;
  status: string;
  environment: string;
};


export type ConversationObservabilityResponse = {
  conversation_id: string;
  trace_id: string | null;
  trace_steps: Array<{
    name: string;
    status: string;
    detail: string;
  }>;
  audit_events: Array<{
    action: string;
    actor: "agent" | "system" | "tool" | "approver";
    detail: string;
    trace_id: string;
    resource_type?: string | null;
    resource_id?: string | null;
  }>;
  metrics: Record<string, number>;
};
export type AgentMessageRequest = {
  conversation_id: string;
  client_message_id: string;
  message: string;
  customer_id?: string;
};

export type ApprovalResponse = {
  approval_id: string;
  trace_id: string;
  conversation_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  tool_name: string;
  args_masked: Record<string, unknown>;
  policy_basis: string[];
  recommendation: string;
  approval_status: string;
  approver_id?: string | null;
  decision_comment?: string | null;
  decided_at?: string | null;
};
export type ControlledExecutionResponse = {
  approval_id: string;
  trace_id: string;
  tool_name: string;
  status: "success" | "blocked";
  block_reason?: string | null;
  result?: Record<string, unknown> | null;
  idempotency_key: string;
  audit_event: {
    action: string;
    actor: "tool" | "system";
    detail: string;
    resource_type?: string | null;
    resource_id?: string | null;
  };
};

export type RefundRequestSummary = {
  refund_request_id: string;
  refund_status: string;
  order_id: string;
  amount: number;
  currency: string;
  expires_at: string;
  confirmation_hash?: string | null;
  policy_basis: string[];
};

export type RefundConfirmationRequest = {
  conversation_id: string;
  confirmation_hash: string;
};

export type RefundConfirmationResponse = {
  refund_request_id: string;
  refund_status: string;
  execution_status: "success" | "blocked";
  block_reason?: string | null;
  refund_record_id?: string | null;
  idempotency_key?: string | null;
};

export type RefundStatusResponse = {
  refund_request_id: string | null;
  refund_id: string | null;
  refund_status: string;
  order_id: string;
  amount: number;
  currency: string;
  conversation_id: string;
  trace_id: string;
  approval_id?: string | null;
  approval_status: string;
  confirmation_hash?: string | null;
  refund_record_id?: string | null;
  idempotency_key?: string | null;
  tool_name: string;
  provider_refund_id?: string | null;
  failure_reason?: string | null;
  created_at: string;
  updated_at: string;
  expires_at?: string | null;
  executed_at?: string | null;
  failed_at?: string | null;
  canceled_at?: string | null;
};

export type AgentMessageResponse = {
  conversation_id: string;
  trace_id: string;
  reply: string;
  intent: string;
  risk: "low" | "medium" | "high";
  amount: number | null;
  order_id: string | null;
  tool_results: Record<string, Record<string, unknown>>;
  input_guardrail: InputGuardrailResponse;
  output_guardrail: OutputGuardrailResponse;
  tool_calls: Array<{
    tool_name: string;
    status: string;
    args_masked: Record<string, unknown>;
    result_preview: Record<string, unknown>;
  }>;
  requires_approval: boolean;
  approval_status: string;
  approval_id: string | null;
  refund_request?: RefundRequestSummary | null;
  tool_status: "ready_to_execute" | "blocked" | "read_only";
  audit_event: {
    action: string;
    actor: "agent" | "system" | "tool";
    detail: string;
    resource_type?: string | null;
    resource_id?: string | null;
  };
  audit_events: Array<{
    action: string;
    actor: "agent" | "system" | "tool";
    detail: string;
    resource_type?: string | null;
    resource_id?: string | null;
  }>;
  trace_steps: Array<{
    name: string;
    status: string;
    detail: string;
  }>;
};

export async function getCases(): Promise<CaseQueueResponse> {
  const response = await fetch("/api/cases");
  if (!response.ok) {
    throw new Error(`Cases request failed with status ${response.status}`);
  }
  return response.json() as Promise<CaseQueueResponse>;
}

export async function getCaseSnapshot(caseId: string): Promise<CaseSnapshotResponse> {
  const response = await fetch(`/api/cases/${caseId}`);
  if (!response.ok) {
    throw new Error(`Case snapshot request failed with status ${response.status}`);
  }
  return response.json() as Promise<CaseSnapshotResponse>;
}
export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch("/api/health");
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  return response.json() as Promise<HealthResponse>;
}

export async function postAgentMessage(payload: AgentMessageRequest): Promise<AgentMessageResponse> {
  const response = await fetch("/api/agent/message", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error(`Agent message failed with status ${response.status}`);
  }
  return response.json() as Promise<AgentMessageResponse>;
}
export async function decideApproval(
  approvalId: string,
  decision: "approve" | "reject",
  payload: { approver_id: string; comment: string }
): Promise<ApprovalResponse> {
  const response = await fetch(`/api/approvals/${approvalId}/${decision}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error(`Approval decision failed with status ${response.status}`);
  }
  return response.json() as Promise<ApprovalResponse>;
}
export async function executeApprovedAction(approvalId: string): Promise<ControlledExecutionResponse> {
  const response = await fetch(`/api/approvals/${approvalId}/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  if (!response.ok) {
    throw new Error(`Approval execution failed with status ${response.status}`);
  }
  return response.json() as Promise<ControlledExecutionResponse>;
}
export async function getConversationObservability(conversationId: string): Promise<ConversationObservabilityResponse> {
  const response = await fetch(`/api/observability/conversations/${conversationId}`);
  if (!response.ok) {
    throw new Error(`Conversation observability failed with status ${response.status}`);
  }
  return response.json() as Promise<ConversationObservabilityResponse>;
}

export async function getRefundStatus(refundRequestId: string): Promise<RefundStatusResponse> {
  const response = await fetch(`/api/refunds/${refundRequestId}`);
  if (!response.ok) {
    throw new Error(`Refund status request failed with status ${response.status}`);
  }
  return response.json() as Promise<RefundStatusResponse>;
}

export async function confirmRefundRequest(
  refundRequestId: string,
  payload: RefundConfirmationRequest
): Promise<RefundConfirmationResponse> {
  const response = await fetch(`/api/refunds/${refundRequestId}/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    throw new Error(`Refund confirmation failed with status ${response.status}`);
  }
  return response.json() as Promise<RefundConfirmationResponse>;
}
