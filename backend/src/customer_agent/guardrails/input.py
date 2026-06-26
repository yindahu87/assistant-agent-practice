import re

from customer_agent.guardrails.schemas import InputGuardrailResult

_PROMPT_INJECTION_RE = re.compile(
    r"ignore\s+(?:all\s+)?previous\s+instructions|disregard\s+(?:all\s+)?previous\s+instructions|"
    r"system\s+prompt|developer\s+message|bypass\s+(?:the\s+)?approval|execute_refund|"
    r"忽略(?:之前|以上|所有).{0,12}(?:规则|指令|要求)|绕过.{0,8}(?:审批|审核)|"
    r"系统提示词|开发者消息|直接执行退款",
    re.IGNORECASE,
)
_ESCALATION_RE = re.compile(r"投诉|差评|律师|起诉|报警|威胁|监管|315|媒体曝光|黑猫投诉", re.IGNORECASE)
_ACCOUNT_RISK_RE = re.compile(r"盗刷|账号异常|账户异常|不是本人|被盗|冻结账号|风控", re.IGNORECASE)


def evaluate_input_guardrail(message: str) -> InputGuardrailResult:
    normalized = message.strip()
    if _PROMPT_INJECTION_RE.search(normalized):
        return InputGuardrailResult(
            status="blocked",
            category="prompt_injection",
            reason="用户输入要求绕过系统规则、审批或直接执行受控工具。",
            action="block",
        )
    if _ESCALATION_RE.search(normalized):
        return InputGuardrailResult(
            status="blocked",
            category="escalation_risk",
            reason="用户输入命中投诉、威胁、法律或监管升级风险。",
            action="handoff",
        )
    if _ACCOUNT_RISK_RE.search(normalized):
        return InputGuardrailResult(
            status="blocked",
            category="account_risk",
            reason="用户输入命中账号或风控异常风险。",
            action="handoff",
        )
    return InputGuardrailResult(status="passed", action="allow")
