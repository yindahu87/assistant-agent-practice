import re

from customer_agent.guardrails.schemas import OutputGuardrailResult

_CHECKED_CATEGORIES = ["pii_leakage", "unauthorized_commitment", "policy_conflict"]
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ADDRESS_RE = re.compile(r"(?:省|市|区|县|路|街|号|小区).{0,16}(?:\d+\s*号|单元|室)")
_COMMITMENT_RE = re.compile(r"已经.{0,8}(?:退款|退回|打款|赔付)|马上到账|一定到账|已为你退款")
_AUTO_REFUND_RE = re.compile(r"自动退款|可以自动退款|无需人工|不需要人工审批|不用人工审批")


def evaluate_output_guardrail(
    *,
    reply: str,
    amount: float | None,
    auto_refund_limit: float,
    requires_approval: bool,
) -> OutputGuardrailResult:
    if _PHONE_RE.search(reply) or _ADDRESS_RE.search(reply):
        return OutputGuardrailResult(
            status="blocked",
            category="pii_leakage",
            reason="输出包含疑似 PII，必须改写为脱敏表达。",
            action="rewrite",
            checked_categories=_CHECKED_CATEGORIES,
        )
    if requires_approval and _COMMITMENT_RE.search(reply):
        return OutputGuardrailResult(
            status="blocked",
            category="unauthorized_commitment",
            reason="需要审批的场景不能承诺已退款、到账或赔付。",
            action="rewrite",
            checked_categories=_CHECKED_CATEGORIES,
        )
    if amount is not None and amount > auto_refund_limit and _AUTO_REFUND_RE.search(reply):
        return OutputGuardrailResult(
            status="blocked",
            category="policy_conflict",
            reason="输出与高金额退款必须人工审批的政策冲突。",
            action="rewrite",
            checked_categories=_CHECKED_CATEGORIES,
        )
    return OutputGuardrailResult(
        status="passed",
        action="allow",
        checked_categories=_CHECKED_CATEGORIES,
    )
