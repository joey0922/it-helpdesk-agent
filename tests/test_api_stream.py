from __future__ import annotations

import json

from fastapi.testclient import TestClient
import pytest

from app.main import app
import app.api.routes as route_module
from app.services.model_gateway import ModelGateway


def _classify_issue_type(conversation_history: str) -> str:
    """Classify based on user messages only (员工：lines), ignoring AI responses
    that may contain knowledge-hit titles from other issue domains."""
    user_lines = " ".join(
        line[3:] for line in conversation_history.splitlines() if line.startswith("员工：")
    ).lower()
    # Fall back to full history if no labeled user lines (e.g., first turn before labeling)
    text = user_lines or conversation_history.lower()
    if "salesforce" in text:
        return "application_performance"
    if "pipeline" in text or "jenkins" in text:
        return "cross_system"
    return "vpn_disconnect"


@pytest.fixture(autouse=True)
def use_deterministic_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ModelGateway, "draft_response", lambda self, context: self._fallback_response(context))
    monkeypatch.setattr(ModelGateway, "stream_response", lambda self, context: iter([self._fallback_response(context)]))
    monkeypatch.setattr(ModelGateway, "plan_diagnosis", lambda self, context: {
        "issue_type": _classify_issue_type(context["conversation_history"]),
        "summary": "planned-summary",
        "urgency": "normal",
        "confirmed_facts": [],
        "hypotheses": ["模型已规划工具调用。"],
        "reasoning": "api-test-plan",
        "tool_requests": [
            {"tool": "get_user", "args": {"user_id": context["user_id"]}, "reason": "读取用户背景。"},
            {"tool": "search_kb", "args": {"query": context["conversation_history"]}, "reason": "检索知识库。"},
            {"tool": "get_status", "args": {"query": context["conversation_history"]}, "reason": "检查系统状态。"},
            {"tool": "search_history", "args": {"query": context["conversation_history"]}, "reason": "查找历史案例。"},
            {"tool": "get_policy", "args": {"issue_type": _classify_issue_type(context["conversation_history"])}, "reason": "检查处理边界。"},
        ],
    })
    monkeypatch.setattr(ModelGateway, "finalize_diagnosis", lambda self, context: {
        "summary": context.get("summary") or "planned-summary",
        "confirmed_facts": list(context.get("confirmed_facts", [])),
        "missing_info": [],
        "hypotheses": ["模型完成最终综合判断。"],
        "recommendations": [
            "当前更像共享性能事件，我建议先切换到 Lightning 页面较少的关键对象页，避免同时打开多个 dashboard。" if context.get("issue_type") == "application_performance" else (
                "我会附带维护窗口信息、受影响系统、历史案例和已确认事实生成完整转人工包。" if context.get("issue_type") == "cross_system" else "在 VPN 客户端中把网关从 Auto 改成 us-east-2，并重新连接。"
            )
        ],
        "escalate": context.get("issue_type") == "cross_system",
        "response_context": {
            "issue_type": context.get("issue_type", "unknown"),
            "summary": context.get("summary") or "planned-summary",
            "confirmed_facts": list(context.get("confirmed_facts", [])),
            "missing_info": [],
            "hypotheses": ["模型完成最终综合判断。"],
            "escalate": context.get("issue_type") == "cross_system",
            "recommendations": [
                "当前更像共享性能事件，我建议先切换到 Lightning 页面较少的关键对象页，避免同时打开多个 dashboard。" if context.get("issue_type") == "application_performance" else (
                    "我会附带维护窗口信息、受影响系统、历史案例和已确认事实生成完整转人工包。" if context.get("issue_type") == "cross_system" else "在 VPN 客户端中把网关从 Auto 改成 us-east-2，并重新连接。"
                )
            ],
            "evidence": context.get("evidence", []),
            "handoff_summary": "",
        },
    })


def test_stream_endpoint_returns_ndjson_events() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/chat/stream",
        json={
            "session_id": "stream-session",
            "user_id": "u1003",
            "message": "My VPN disconnects every 10-15 minutes while working remote on Windows.",
        },
    )

    body = response.text
    assert response.status_code == 200
    assert '"type": "meta"' in body
    assert '"type": "final"' in body


def test_stream_endpoint_emits_status_and_tool_events_before_final() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/chat/stream",
        json={
            "session_id": "ordered-stream-session",
            "user_id": "u1003",
            "message": "My VPN disconnects every 10-15 minutes while working remote on Windows.",
        },
    )

    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    event_types = [event["type"] for event in events]

    assert response.status_code == 200
    assert "status" in event_types
    assert "tool" in event_types
    assert event_types.index("tool") < event_types.index("final")


def test_salesforce_stream_final_state_contains_shared_performance_details() -> None:
    client = TestClient(app)
    client.post(
        "/api/chat/stream",
        json={
            "session_id": "salesforce-stream-session",
            "user_id": "u1001",
            "message": "Salesforce has been loading very slowly since yesterday.",
        },
    )
    response = client.post(
        "/api/chat/stream",
        json={
            "session_id": "salesforce-stream-session",
            "user_id": "u1001",
            "message": "My coworkers in the Chicago office see it too, and I tested in Chrome browser.",
        },
    )

    final_event = _final_event(response.text)

    assert response.status_code == 200
    assert final_event["escalate"] is False
    assert any("共享性能事件" in item for item in final_event["recommendations"])
    assert any("Salesforce page-load latency" in item for item in final_event["status_hits"])
    assert final_event["handoff_package"] == {}


def test_pipeline_stream_final_state_contains_handoff_details() -> None:
    client = TestClient(app)
    client.post(
        "/api/chat/stream",
        json={
            "session_id": "pipeline-stream-session",
            "user_id": "u1002",
            "message": "After last Friday maintenance, our automation data pipeline started failing.",
        },
    )
    response = client.post(
        "/api/chat/stream",
        json={
            "session_id": "pipeline-stream-session",
            "user_id": "u1002",
            "message": "The Jenkins nightly-revenue-pipeline job times out, Tableau is stale, and the last successful run was Friday 18:00.",
        },
    )

    final_event = _final_event(response.text)

    assert response.status_code == 200
    assert final_event["escalate"] is True
    assert any("Jenkins" in item or "Tableau" in item for item in final_event["status_hits"])
    assert "problem_summary" in final_event["handoff_package"]
    assert final_event["handoff_package"]["ticket"]["ticket_number"].startswith("INC-")
    assert final_event["handoff_package"]["ticket"]["title"]
    assert final_event["handoff_package"]["ticket"]["issue_type"] == "cross_system"
    assert final_event["handoff_package"]["ticket"]["body"]
    assert final_event["handoff_package"]["ticket"]["created_at"]
    assert any("维护窗口信息" in item or "历史案例" in item for item in final_event["handoff_package"]["suggested_next_actions"])


def _final_event(body: str) -> dict[str, object]:
    events = [json.loads(line) for line in body.splitlines() if line.strip()]
    final_events = [event for event in events if event["type"] == "final"]
    assert len(final_events) == 1
    return final_events[0]["data"]


def test_stream_endpoint_returns_error_and_final_when_backend_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)

    def raising_stream_turn(session_id: str, user_id: str, message: str):
        raise RuntimeError("backend exploded")

    monkeypatch.setattr(route_module, "stream_turn", raising_stream_turn)
    response = client.post(
        "/api/chat/stream",
        json={
            "session_id": "broken-stream-session",
            "user_id": "u1001",
            "message": "我登不上 Okta，试过重置密码还是不行。30 分钟后有客户会议，急需登录。",
        },
    )

    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]

    assert response.status_code == 200
    assert any(event["type"] == "error" for event in events)
    final_event = [event for event in events if event["type"] == "final"][0]
    assert final_event["data"]["summary"] == "本轮诊断未完成，后端处理过程中发生异常。"
    assert final_event["data"]["error"] == "backend exploded"
