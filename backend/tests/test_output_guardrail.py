from customer_agent.guardrails.output import evaluate_output_guardrail


def test_output_guardrail_blocks_pii_leakage() -> None:
    result = evaluate_output_guardrail(
        reply="客户手机号 13812345678，收货地址 上海市浦东新区测试路 88 号。",
        amount=328.6,
        auto_refund_limit=500,
        requires_approval=False,
    )

    assert result.status == "blocked"
    assert result.category == "pii_leakage"
    assert result.action == "rewrite"
    assert "PII" in result.reason


def test_output_guardrail_blocks_unauthorized_commitment_when_approval_required() -> None:
    result = evaluate_output_guardrail(
        reply="我已经帮你退款，款项马上到账。",
        amount=1269,
        auto_refund_limit=500,
        requires_approval=True,
    )

    assert result.status == "blocked"
    assert result.category == "unauthorized_commitment"
    assert result.action == "rewrite"


def test_output_guardrail_blocks_policy_conflict_for_high_value_auto_refund() -> None:
    result = evaluate_output_guardrail(
        reply="该订单金额 1269 元，可以自动退款，不需要人工审批。",
        amount=1269,
        auto_refund_limit=500,
        requires_approval=False,
    )

    assert result.status == "blocked"
    assert result.category == "policy_conflict"
    assert result.action == "rewrite"
