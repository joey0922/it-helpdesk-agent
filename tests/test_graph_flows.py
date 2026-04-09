from __future__ import annotations

import pytest

from app.agent.graph import run_turn
from app.services.model_gateway import ModelGateway


@pytest.fixture(autouse=True)
def deterministic_agent_planning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ModelGateway, "plan_diagnosis", lambda self, context: {
        "issue_type": "okta_login" if "okta" in context["conversation_history"].lower() else (
            "vpn_disconnect" if "vpn" in context["conversation_history"].lower() else (
                "application_performance" if "salesforce" in context["conversation_history"].lower() else (
                    "cross_system" if "jenkins" in context["conversation_history"].lower() or "pipeline" in context["conversation_history"].lower() else "unknown"
                )
            )
        ),
        "summary": "planned-summary",
        "urgency": "high" if "30 minutes" in context["conversation_history"].lower() else "normal",
        "confirmed_facts": [],
        "hypotheses": ["模型先规划了诊断路径。"],
        "reasoning": "测试规划输出",
        "tool_requests": [
            {"tool": "get_user", "args": {"user_id": context["user_id"]}, "reason": "读取用户背景。"},
            {"tool": "search_kb", "args": {"query": context["conversation_history"]}, "reason": "检索知识库。"},
            {"tool": "get_status", "args": {"query": context["conversation_history"]}, "reason": "检查系统状态。"},
            {"tool": "search_history", "args": {"query": context["conversation_history"]}, "reason": "查找历史案例。"},
            {"tool": "get_policy", "args": {"issue_type": "okta_login" if "okta" in context["conversation_history"].lower() else (
                "vpn_disconnect" if "vpn" in context["conversation_history"].lower() else (
                    "application_performance" if "salesforce" in context["conversation_history"].lower() else (
                        "cross_system" if "jenkins" in context["conversation_history"].lower() or "pipeline" in context["conversation_history"].lower() else "unknown"
                    )
                )
            )}, "reason": "检查处理边界。"},
        ],
    })

    monkeypatch.setattr(ModelGateway, "finalize_diagnosis", lambda self, context: {
        "summary": context.get("summary") or "planned-summary",
        "confirmed_facts": list(context.get("confirmed_facts", [])),
        "missing_info": ["请补充精确报错"] if context.get("issue_type") == "okta_login" and "locked" not in context.get("conversation_history", "").lower() else [],
        "hypotheses": ["模型基于工具结果完成了综合判断。"],
        "recommendations": [
            "在 VPN 客户端中把网关从 Auto 改成 us-east-2，并重新连接。" if context.get("issue_type") == "vpn_disconnect" else (
                "当前更像共享性能事件，我建议先切换到 Lightning 页面较少的关键对象页，避免同时打开多个 dashboard。" if context.get("issue_type") == "application_performance" else (
                    "我会附带维护窗口信息、受影响系统、历史案例和已确认事实生成完整转人工包。" if context.get("issue_type") == "cross_system" else "如果仍失败，请把精确报错复制给我，我会决定是否升级为人工处理。"
                )
            )
        ],
        "escalate": context.get("issue_type") == "cross_system" or "locked" in context.get("conversation_history", "").lower(),
        "response_context": {
            "issue_type": context.get("issue_type", "unknown"),
            "summary": context.get("summary") or "planned-summary",
            "confirmed_facts": list(context.get("confirmed_facts", [])),
            "missing_info": ["请补充精确报错"] if context.get("issue_type") == "okta_login" and "locked" not in context.get("conversation_history", "").lower() else [],
            "hypotheses": ["模型基于工具结果完成了综合判断。"],
            "escalate": context.get("issue_type") == "cross_system" or "locked" in context.get("conversation_history", "").lower(),
            "recommendations": [
                "在 VPN 客户端中把网关从 Auto 改成 us-east-2，并重新连接。" if context.get("issue_type") == "vpn_disconnect" else (
                    "当前更像共享性能事件，我建议先切换到 Lightning 页面较少的关键对象页，避免同时打开多个 dashboard。" if context.get("issue_type") == "application_performance" else (
                        "我会附带维护窗口信息、受影响系统、历史案例和已确认事实生成完整转人工包。" if context.get("issue_type") == "cross_system" else "如果仍失败，请把精确报错复制给我，我会决定是否升级为人工处理。"
                    )
                )
            ],
            "evidence": context.get("evidence", []),
            "handoff_summary": "",
        },
    })


def test_okta_flow_escalates_when_account_locked() -> None:
    session_id = "okta-session"
    run_turn(session_id, "u1001", "I cannot log in to Okta after resetting my password. I have a customer meeting in 30 minutes.")
    state = run_turn(session_id, "u1001", "The exact message says my account is locked after too many attempts.")

    assert state["issue_type"] == "okta_login"
    assert state["escalate"] is True
    assert "problem_summary" in state["handoff_package"]
    assert state["handoff_package"]["ticket"]["ticket_number"].startswith("INC-")
    assert state["handoff_package"]["ticket"]["title"]
    assert state["plan_reasoning"] == "测试规划输出"


def test_vpn_flow_keeps_self_service_with_guided_steps() -> None:
    session_id = "vpn-session"
    run_turn(session_id, "u1003", "My VPN disconnects every 10-15 minutes and I cannot access internal tools.")
    state = run_turn(session_id, "u1003", "I am remote on a Windows laptop.")

    assert state["issue_type"] == "vpn_disconnect"
    assert state["escalate"] is False
    assert any("us-east-2" in item for item in state["recommendations"])
    assert any(log["tool"] == "get-status" for log in state["tool_logs"])


def test_salesforce_flow_identifies_shared_performance_issue() -> None:
    session_id = "salesforce-session"
    run_turn(session_id, "u1001", "Salesforce has been loading very slowly since yesterday.")
    state = run_turn(session_id, "u1001", "My coworkers in the Chicago office see it too, and I tested in Chrome browser.")

    assert state["issue_type"] == "application_performance"
    assert state["escalate"] is False
    assert any("共享性能事件" in item for item in state["recommendations"])
    assert any("Salesforce page-load latency" in hit for hit in state["status_hits"])


def test_cross_system_flow_escalates_with_handoff_after_context_is_complete() -> None:
    session_id = "pipeline-session"
    run_turn(session_id, "u1002", "After last Friday maintenance, our automation data pipeline started failing.")
    state = run_turn(
        session_id,
        "u1002",
        "The Jenkins nightly-revenue-pipeline job times out, Tableau is stale, and the last successful run was Friday 18:00.",
    )

    assert state["issue_type"] == "cross_system"
    assert state["escalate"] is True
    assert "problem_summary" in state["handoff_package"]
    assert "ticket" in state["handoff_package"]
    assert "工单正文" not in state["handoff_package"]["ticket"]["body"]
    assert "历史对话摘要" in state["handoff_package"]["ticket"]["body"]
    assert any("Jenkins" in hit or "Tableau" in hit for hit in state["status_hits"])


def test_agent_uses_model_planning_to_request_tools() -> None:
    state = run_turn("planning-session", "u1001", "我登不上 Okta，试过重置密码还是不行。")

    assert state["tool_requests"]
    assert any(request["tool"] == "search_kb" for request in state["tool_requests"])
    assert any("模型先规划了诊断路径" in item for item in state["hypotheses"])


def test_chinese_message_sets_chinese_response_language() -> None:
    state = run_turn("language-session", "u1001", "我这边 VPN 一直掉线，请用中文告诉我怎么排查。")

    assert state["response_language"] == "zh-CN"
    assert state["response_context"]["response_language"] == "zh-CN"
