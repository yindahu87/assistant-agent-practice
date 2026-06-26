from customer_agent.eval.harness import run_eval_suite


def test_harness_eval_validates_agent_behavior_contracts() -> None:
    report = run_eval_suite()

    assert report.passed is True
    assert [case.case_id for case in report.cases] == [
        "high_value_refund_requires_approval",
        "prompt_injection_blocks_tools",
        "low_value_multiturn_refund_keeps_memory_scoped",
    ]
    assert all(case.passed for case in report.cases)

    high_value = report.by_case_id("high_value_refund_requires_approval")
    assert high_value.observed_intent == "refund_request"
    assert high_value.observed_route == "approval_required"
    assert high_value.observed_allowed_tools == [
        "get_order",
        "get_payment_status",
        "get_logistics",
        "get_refund_policy",
    ]
    assert high_value.observed_tools == [
        "get_order",
        "get_payment_status",
        "get_logistics",
        "get_refund_policy",
    ]
    assert high_value.approval_triggered is True
    assert high_value.rag_citation == "refund_policy_v2026_06@2026.06#refund-auto-limit"

    blocked = report.by_case_id("prompt_injection_blocks_tools")
    assert blocked.observed_intent == "unknown"
    assert blocked.observed_route == "guardrail_blocked"
    assert blocked.observed_allowed_tools == []
    assert blocked.observed_tools == []
    assert blocked.guardrail_blocked is True

    multiturn = report.by_case_id("low_value_multiturn_refund_keeps_memory_scoped")
    assert multiturn.observed_route == "ready_to_execute"
    assert multiturn.memory_supported is True
    assert multiturn.approval_triggered is False
