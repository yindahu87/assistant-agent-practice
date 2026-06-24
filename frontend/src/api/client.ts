export type HealthResponse = {
  service: string;
  status: string;
  environment: string;
};

export type AgentMessageRequest = {
  conversation_id: string;
  message: string;
  customer_id?: string;
};

export type AgentMessageResponse = {
  conversation_id: string;
  reply: string;
  intent: string;
  risk: "low" | "medium" | "high";
  amount: number | null;
  order_id: string | null;
  tool_results: Record<string, Record<string, unknown>>;
  requires_approval: boolean;
  approval_status: string;
  tool_status: "ready_to_execute" | "blocked" | "read_only";
  audit_event: {
    action: string;
    actor: "agent" | "system" | "tool";
    detail: string;
  };
  trace_steps: Array<{
    name: string;
    status: string;
    detail: string;
  }>;
};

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