from __future__ import annotations

from app.agent.planner import detect_issue_type
from app.services.model_gateway import ModelGateway


def test_fallback_response_uses_chinese_for_chinese_context() -> None:
    response = ModelGateway()._fallback_response(
        {
            "response_language": "zh-CN",
            "summary": "VPN 频繁断开",
            "escalate": False,
            "confirmed_facts": ["用户为远程办公。"],
            "missing_info": ["请补充操作系统版本。"],
            "hypotheses": [],
            "recommendations": ["先切换网关后重连。"],
            "evidence": ["知识库命中：VPN gateway instability"],
        }
    )

    assert "问题摘要" in response
    assert "下一步建议" in response


def test_fallback_response_uses_english_for_english_context() -> None:
    response = ModelGateway()._fallback_response(
        {
            "response_language": "en-US",
            "summary": "VPN disconnects frequently",
            "escalate": False,
            "confirmed_facts": ["User is remote."],
            "missing_info": ["Please share the OS version."],
            "hypotheses": [],
            "recommendations": ["Switch the gateway and reconnect."],
            "evidence": ["KB hit: VPN gateway instability"],
        }
    )

    assert "Summary:" in response
    assert "Recommended next steps:" in response


def test_model_prompts_keep_helpdesk_persona_separate_from_employee_identity() -> None:
    gateway = ModelGateway()

    messages = gateway._messages(
        {
            "response_language": "zh-CN",
            "issue_type": "vpn_disconnect",
            "summary": "VPN 断线。",
            "confirmed_facts": ["员工背景：部门 Finance，地点 Chicago，设备 Windows laptop。"],
            "missing_info": [],
            "hypotheses": [],
            "escalate": False,
            "recommendations": [],
            "evidence": [],
            "ticket": {},
        }
    )

    assert "You are not the employee" in messages[0]["content"]
    assert "helping an employee solve their IT issue through self-service" in messages[0]["content"]
    assert "Do not speak as if the employee profile is your own" in messages[1]["content"]


def test_draft_response_returns_deterministic_ticket_receipt_after_handoff() -> None:
    response = ModelGateway().draft_response(
        {
            "response_language": "zh-CN",
            "summary": "VPN 断线。",
            "issue_type": "vpn_disconnect",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": ["我会附上已确认事实和已尝试步骤，减少你后续重复描述。"],
            "evidence": [],
            "escalate": True,
            "ticket": {
                "ticket_number": "INC-TEST-001",
                "title": "VPN 断线",
                "issue_type": "vpn_disconnect",
                "created_at": "2026年04月09日 15:00:00",
            },
        },
        stream=False,
    )

    assert "已按你的要求转人工" in response
    assert "工单号：INC-TEST-001" in response


def test_stream_response_returns_ticket_receipt_after_handoff() -> None:
    response = "".join(
        ModelGateway().stream_response(
            {
                "response_language": "zh-CN",
                "summary": "VPN 断线。",
                "issue_type": "vpn_disconnect",
                "confirmed_facts": [],
                "missing_info": [],
                "hypotheses": [],
                "recommendations": ["我会附上已确认事实和已尝试步骤，减少你后续重复描述。"],
                "evidence": [],
                "escalate": True,
                "ticket": {
                    "ticket_number": "INC-TEST-002",
                    "title": "VPN 断线",
                    "issue_type": "vpn_disconnect",
                    "created_at": "2026年04月09日 15:00:00",
                },
            }
        )
    )

    assert "已按你的要求转人工" in response
    assert "工单号：INC-TEST-002" in response


def test_normalize_finalize_blocks_early_escalation_when_information_is_missing() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "Okta 登录失败。",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": ["可能需要人工。"],
            "recommendations": ["我直接帮你转人工。"],
            "escalate": True,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "okta_login",
            "summary": "Okta 登录失败。",
            "conversation_history": "我登不上 Okta，重置密码后还是不行。",
            "confirmed_facts": [],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["密码重置和 MFA 指导可以自助执行，但账号解锁和恢复因子变更需要人工。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is False
    assert normalized["missing_info"]
    assert normalized["recommendations"] == []


def test_normalize_finalize_allows_cross_system_escalation_after_context_is_complete() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "跨系统 pipeline 故障。",
            "confirmed_facts": ["问题与维护窗口相关。"],
            "missing_info": [],
            "hypotheses": ["需要转人工处理。"],
            "recommendations": ["我会生成完整转人工包。"],
            "escalate": True,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "cross_system",
            "summary": "跨系统 pipeline 故障。",
            "conversation_history": "上周五维护后，Jenkins nightly-revenue-pipeline 超时，Tableau 没有更新，最后一次成功是周五 18:00。",
            "confirmed_facts": ["问题与维护窗口相关。"],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["跨系统 pipeline 故障允许收集证据和生成上下文包，但任何生产修复或凭据变更都必须转人工。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": True,
        },
    )

    assert normalized["escalate"] is True
    assert normalized["missing_info"] == []


def test_normalize_finalize_does_not_repeat_answered_vpn_questions() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "VPN 断线。",
            "confirmed_facts": ["用户处于远程办公环境。"],
            "missing_info": ["你现在是远程办公还是在办公室网络下？", "请告诉我你使用的是 Windows 还是 macOS 设备。"],
            "hypotheses": ["可能需要继续确认环境。"],
            "recommendations": ["我先不急着转人工，先补齐下面这些关键信息，再继续为你定位问题。"],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "vpn_disconnect",
            "summary": "VPN 断线。",
            "conversation_history": "VPN 每 10 到 15 分钟掉一次。我现在远程办公，用的是 Windows 笔记本。",
            "confirmed_facts": ["用户处于远程办公环境。"],
            "current_missing_info": ["你现在是远程办公还是在办公室网络下？", "请告诉我你使用的是 Windows 还是 macOS 设备。"],
            "hypotheses": [],
            "policy_guidance": ["VPN 只允许只读诊断和低风险自助步骤，禁止远程修改生产网络策略。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["missing_info"] == []
    assert not any("远程办公还是在办公室" in item for item in normalized["missing_info"])
    assert not any("Windows 还是 macOS" in item for item in normalized["missing_info"])


def test_explicit_human_request_escalates_even_when_context_is_missing() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "Okta 登录失败。",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": [],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "okta_login",
            "summary": "Okta 登录失败。",
            "conversation_history": "我登不上 Okta，我要转人工。",
            "confirmed_facts": [],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["密码重置和 MFA 指导可以自助执行，但账号解锁和恢复因子变更需要人工。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is True
    assert normalized["missing_info"]
    assert any("明确要求人工支持" in item for item in normalized["recommendations"])


def test_explicit_human_request_escalates_once_minimum_context_is_ready() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "VPN 断线。",
            "confirmed_facts": ["员工背景：部门 Finance，地点 Chicago，设备 Windows laptop。"],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": [],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "vpn_disconnect",
            "summary": "VPN 断线。",
            "conversation_history": "VPN 每 10 到 15 分钟掉一次。我现在远程办公，用的是 Windows 笔记本。我想转人工。",
            "confirmed_facts": ["员工背景：部门 Finance，地点 Chicago，设备 Windows laptop。"],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["VPN 只允许只读诊断和低风险自助步骤，禁止远程修改生产网络策略。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is True
    assert normalized["missing_info"] == []
    assert any("已明确要求人工支持" in item for item in normalized["recommendations"])


def test_detect_issue_type_marks_payroll_request_as_out_of_scope() -> None:
    issue_type = detect_issue_type("I need help with payroll reimbursement in Workday.")

    assert issue_type == "out_of_scope"


def test_out_of_scope_request_collects_routing_context_before_escalation() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "需要帮助处理薪资问题。",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": [],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "out_of_scope",
            "summary": "需要帮助处理薪资问题。",
            "conversation_history": "我需要帮忙处理薪资问题。",
            "confirmed_facts": [],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["超出当前重点覆盖范围的问题应说明限制、收集最少路由信息，再转人工或对应支持团队。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is False
    assert any("系统或流程名称" in item for item in normalized["missing_info"])
    assert any("最小交接信息" in item for item in normalized["recommendations"])


def test_out_of_scope_request_escalates_when_routing_context_is_present() -> None:
    gateway = ModelGateway()

    normalized = gateway._normalize_finalize(
        {
            "summary": "需要帮助处理报销流程。",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": [],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "out_of_scope",
            "summary": "需要帮助处理报销流程。",
            "conversation_history": "我在 Workday 的报销流程卡住了，从昨天开始一直无法提交。",
            "confirmed_facts": [],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": ["超出当前重点覆盖范围的问题应说明限制、收集最少路由信息，再转人工或对应支持团队。"],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is True
    assert normalized["missing_info"] == []
    assert any("不在我能直接完成诊断的范围内" in item for item in normalized["recommendations"])


def test_fallback_response_no_longer_uses_generic_delay_handoff_phrase() -> None:
    response = ModelGateway()._fallback_response(
        {
            "response_language": "zh-CN",
            "summary": "VPN 频繁断开",
            "escalate": False,
            "confirmed_facts": [],
            "missing_info": ["请告诉我你使用的是 Windows 还是 macOS 设备。"],
            "hypotheses": [],
            "recommendations": [],
            "evidence": [],
        }
    )

    assert "先不着急转人工" not in response


def test_new_question_after_handoff_does_not_trigger_escalation_again() -> None:
    """转人工完成后，下一轮新问题不应因历史含"转人工"而再次创建工单。"""
    gateway = ModelGateway()

    # 模拟：第二轮——新问题，conversation_history 包含上一轮"转人工"，但 latest_user_message 不含
    normalized = gateway._normalize_finalize(
        {
            "summary": "VPN 断线。",
            "confirmed_facts": [],
            "missing_info": [],
            "hypotheses": [],
            "recommendations": [],
            "escalate": False,
        },
        {
            "response_language": "zh-CN",
            "issue_type": "vpn_disconnect",
            "summary": "VPN 断线。",
            "conversation_history": "我的 Okta 登不上，帮我转人工。\nVPN 突然断了怎么回事？",
            "latest_user_message": "VPN 突然断了怎么回事？",
            "confirmed_facts": [],
            "current_missing_info": [],
            "hypotheses": [],
            "policy_guidance": [],
            "tool_evidence": {},
            "evidence": [],
            "status_incident": False,
        },
    )

    assert normalized["escalate"] is False