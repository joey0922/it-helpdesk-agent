from __future__ import annotations

from typing import Any, Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class HelpdeskState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    session_id: str
    user_id: str
    response_language: str
    issue_type: str
    summary: str
    urgency: str
    plan_reasoning: str
    tool_requests: list[dict[str, Any]]
    confirmed_facts: list[str]
    executed_steps: list[str]
    missing_info: list[str]
    hypotheses: list[str]
    knowledge_hits: list[str]
    history_hits: list[str]
    status_hits: list[str]
    policy_hits: list[str]
    tool_logs: list[dict[str, Any]]
    recommendations: list[str]
    escalate: bool
    status_incident: bool
    user_record: dict[str, str]
    ticket: dict[str, Any]
    handoff_package: dict[str, Any]
    response_context: dict[str, Any]
    response_text: str
