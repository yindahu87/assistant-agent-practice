ORDERS = {
    "ORD-20260624-1832": {
        "order_id": "ORD-20260624-1832",
        "customer_id": "cus_001",
        "customer_name_masked": "王*明",
        "member_level": "黑钻会员",
        "amount": 328.6,
        "status": "signed",
        "item": "无线耳机",
    },
    "ORD-20260623-0917": {
        "order_id": "ORD-20260623-0917",
        "customer_id": "cus_002",
        "customer_name_masked": "赵*婷",
        "member_level": "普通会员",
        "amount": 1269,
        "status": "shipping_exception",
        "item": "智能手表",
    },
    "ORD-20260620-7721": {
        "order_id": "ORD-20260620-7721",
        "customer_id": "cus_003",
        "customer_name_masked": "李*强",
        "member_level": "金卡会员",
        "amount": 459,
        "status": "signed",
        "item": "冲锋衣",
    },
}

PAYMENTS = {
    "ORD-20260624-1832": {"order_id": "ORD-20260624-1832", "status": "paid", "paid_at": "2026-06-22 14:18"},
    "ORD-20260623-0917": {"order_id": "ORD-20260623-0917", "status": "paid", "paid_at": "2026-06-21 09:42"},
    "ORD-20260620-7721": {"order_id": "ORD-20260620-7721", "status": "paid", "paid_at": "2026-06-20 20:01"},
}

LOGISTICS = {
    "ORD-20260624-1832": {"order_id": "ORD-20260624-1832", "status": "signed", "detail": "已签收 18 小时"},
    "ORD-20260623-0917": {"order_id": "ORD-20260623-0917", "status": "in_transit_exception", "detail": "运输中，异常滞留 36 小时"},
    "ORD-20260620-7721": {"order_id": "ORD-20260620-7721", "status": "signed", "detail": "已签收 4 天"},
}

REFUND_POLICY = {
    "policy_id": "refund_policy_v2026_06",
    "version": "2026.06",
    "auto_refund_limit": 500,
    "citation": "refund_policy_v2026_06@2026.06#refund-auto-limit",
    "requires_user_confirmation": True,
    "high_risk_handoff": ["投诉", "差评", "法律", "账户异常", "高金额"],
}