from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterator

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agent.state import HelpdeskState
from app.services.cli_runner import CliSkillRunner
from app.services.model_gateway import ModelGateway


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def plan_node(state: HelpdeskState) -> HelpdeskState:
    response_language = _detect_response_language(state)
    gateway = ModelGateway()
    planning_context = {
        "session_id": state.get("session_id", ""),
        "user_id": state.get("user_id", ""),
        "conversation_history": _full_conversation_text(state),
        "response_language": response_language,
        "confirmed_facts": state.get("confirmed_facts", []),
        "executed_steps": state.get("executed_steps", []),
        "missing_info": state.get("missing_info", []),
        "hypotheses": state.get("hypotheses", []),
        "knowledge_hits": state.get("knowledge_hits", []),
        "history_hits": state.get("history_hits", []),
        "status_hits": state.get("status_hits", []),
    }
    plan = gateway.plan_diagnosis(planning_context)
    return {
        "response_language": response_language,
        "issue_type": plan.get("issue_type", "unknown"),
        "summary": plan.get("summary", ""),
        "urgency": plan.get("urgency", "normal"),
        "confirmed_facts": _unique(list(state.get("confirmed_facts", [])) + list(plan.get("confirmed_facts", []))),
        "hypotheses": _unique(list(state.get("hypotheses", [])) + list(plan.get("hypotheses", []))),
        "plan_reasoning": plan.get("reasoning", ""),
        "tool_requests": plan.get("tool_requests", []),
    }


def evidence_node(state: HelpdeskState) -> HelpdeskState:
    return _execute_evidence(state)


def _execute_evidence(
    state: HelpdeskState,
    on_tool_start: Callable[[dict[str, Any], int, int], None] | None = None,
    on_tool_result: Callable[[dict[str, Any], dict[str, Any], int, int], None] | None = None,
) -> HelpdeskState:
    runner = CliSkillRunner(PROJECT_ROOT)
    tool_logs = list(state.get("tool_logs", []))
    executed_steps = list(state.get("executed_steps", []))
    knowledge_hits = list(state.get("knowledge_hits", []))
    history_hits = list(state.get("history_hits", []))
    status_hits = list(state.get("status_hits", []))
    policy_hits = list(state.get("policy_hits", []))

    status_incident = False
    incident_titles: list[str] = []

    user_record = state.get("user_record", {})
    requests = list(state.get("tool_requests", []))
    total_requests = len(requests)
    for index, request in enumerate(requests, start=1):
        tool_name = request.get("tool", "")
        args = request.get("args", {})
        skill_name = _tool_to_skill(tool_name)
        if not skill_name:
            continue
        if on_tool_start:
            on_tool_start(request, index, total_requests)
        result = runner.run(skill_name, **{key: str(value) for key, value in args.items()})
        if on_tool_result:
            on_tool_result(request, result, index, total_requests)
        tool_logs.append(result)
        if not result.get("ok"):
            executed_steps.append(f"尝试执行工具 {tool_name} 但失败。")
            continue

        executed_steps.append(request.get("reason") or f"执行工具 {tool_name}。")
        output = result.get("output")
        if tool_name == "get_user" and isinstance(output, dict):
            user_record = output
        elif tool_name == "search_kb" and isinstance(output, list):
            knowledge_hits.extend([hit["title"] for hit in output])
        elif tool_name == "search_history" and isinstance(output, list):
            history_hits.extend([hit["title"] for hit in output])
        elif tool_name == "get_policy" and isinstance(output, dict):
            if output.get("summary"):
                policy_hits.append(output["summary"])
        elif tool_name == "get_status" and isinstance(output, dict):
            services = output.get("services", [])
            incidents = output.get("incidents", [])
            status_hits.extend([service["name"] for service in services])
            status_hits.extend([incident["title"] for incident in incidents])
            incident_titles = [incident["title"] for incident in incidents]
            status_incident = bool(incidents)

    confirmed_facts = _unique(list(state.get("confirmed_facts", [])))
    if user_record:
        confirmed_facts.append(f"员工背景：部门 {user_record.get('department', 'unknown')}，地点 {user_record.get('location', 'unknown')}，设备 {user_record.get('device', 'unknown')}。")
    if state.get("urgency") == "high":
        confirmed_facts.append("用户提到了临近会议或明确时限，需按高优先级处理。")
    if state.get("issue_type") == "application_performance" and any("同事也受影响" in fact or "芝加哥办公室" in fact for fact in confirmed_facts):
        confirmed_facts.append("当前线索指向共享性能问题，而不仅是单个终端。")
    if state.get("issue_type") == "cross_system" and any("Data platform" in title or "pipeline" in title.lower() for title in incident_titles):
        confirmed_facts.append("系统状态命中了与数据平台维护相关的变更或事故。")

    return {
        "tool_logs": tool_logs,
        "executed_steps": _unique(executed_steps),
        "knowledge_hits": _unique(knowledge_hits),
        "history_hits": _unique(history_hits),
        "status_hits": _unique(status_hits),
        "policy_hits": _unique(policy_hits),
        "confirmed_facts": _unique(confirmed_facts),
        "status_incident": status_incident,
        "user_record": user_record or {},
    }


def _stream_evidence(state: HelpdeskState) -> Iterator[tuple[str, dict[str, Any]]]:
    runner = CliSkillRunner(PROJECT_ROOT)
    tool_logs = list(state.get("tool_logs", []))
    executed_steps = list(state.get("executed_steps", []))
    knowledge_hits = list(state.get("knowledge_hits", []))
    history_hits = list(state.get("history_hits", []))
    status_hits = list(state.get("status_hits", []))
    policy_hits = list(state.get("policy_hits", []))

    status_incident = False
    incident_titles: list[str] = []
    user_record = state.get("user_record", {})
    requests = list(state.get("tool_requests", []))
    total_requests = len(requests)

    for index, request in enumerate(requests, start=1):
        tool_name = request.get("tool", "")
        args = request.get("args", {})
        skill_name = _tool_to_skill(tool_name)
        if not skill_name:
            continue

        yield (
            "status",
            {
                "phase": "tools",
                "message": f"正在执行工具 {index}/{total_requests}: {request.get('tool', 'unknown')}",
            },
        )

        result = runner.run(skill_name, **{key: str(value) for key, value in args.items()})
        tool_logs.append(result)
        yield ("tool", result)

        if not result.get("ok"):
            executed_steps.append(f"尝试执行工具 {tool_name} 但失败。")
            continue

        executed_steps.append(request.get("reason") or f"执行工具 {tool_name}。")
        output = result.get("output")
        if tool_name == "get_user" and isinstance(output, dict):
            user_record = output
        elif tool_name == "search_kb" and isinstance(output, list):
            knowledge_hits.extend([hit["title"] for hit in output])
        elif tool_name == "search_history" and isinstance(output, list):
            history_hits.extend([hit["title"] for hit in output])
        elif tool_name == "get_policy" and isinstance(output, dict):
            if output.get("summary"):
                policy_hits.append(output["summary"])
        elif tool_name == "get_status" and isinstance(output, dict):
            services = output.get("services", [])
            incidents = output.get("incidents", [])
            status_hits.extend([service["name"] for service in services])
            status_hits.extend([incident["title"] for incident in incidents])
            incident_titles = [incident["title"] for incident in incidents]
            status_incident = bool(incidents)

    confirmed_facts = _unique(list(state.get("confirmed_facts", [])))
    if user_record:
        confirmed_facts.append(f"员工背景：部门 {user_record.get('department', 'unknown')}，地点 {user_record.get('location', 'unknown')}，设备 {user_record.get('device', 'unknown')}。")
    if state.get("urgency") == "high":
        confirmed_facts.append("用户提到了临近会议或明确时限，需按高优先级处理。")
    if state.get("issue_type") == "application_performance" and any("同事也受影响" in fact or "芝加哥办公室" in fact for fact in confirmed_facts):
        confirmed_facts.append("当前线索指向共享性能问题，而不仅是单个终端。")
    if state.get("issue_type") == "cross_system" and any("Data platform" in title or "pipeline" in title.lower() for title in incident_titles):
        confirmed_facts.append("系统状态命中了与数据平台维护相关的变更或事故。")

    yield (
        "evidence",
        {
            "tool_logs": tool_logs,
            "executed_steps": _unique(executed_steps),
            "knowledge_hits": _unique(knowledge_hits),
            "history_hits": _unique(history_hits),
            "status_hits": _unique(status_hits),
            "policy_hits": _unique(policy_hits),
            "confirmed_facts": _unique(confirmed_facts),
            "status_incident": status_incident,
            "user_record": user_record or {},
        },
    )


def diagnose_node(state: HelpdeskState) -> HelpdeskState:
    gateway = ModelGateway()
    evidence = _build_evidence_list(state)
    resolution_context = {
        "response_language": state.get("response_language", "zh-CN"),
        "issue_type": state.get("issue_type", "unknown"),
        "turn_count": _count_user_turns(state),
        "summary": state.get("summary", ""),
        "conversation_history": _full_conversation_text(state),
        "confirmed_facts": state.get("confirmed_facts", []),
        "current_missing_info": state.get("missing_info", []),
        "hypotheses": state.get("hypotheses", []),
        "policy_guidance": state.get("policy_hits", []),
        "tool_evidence": {
            "knowledge_hits": state.get("knowledge_hits", []),
            "history_hits": state.get("history_hits", []),
            "status_hits": state.get("status_hits", []),
            "policy_hits": state.get("policy_hits", []),
            "user_record": state.get("user_record", {}),
            "tool_logs": state.get("tool_logs", []),
        },
        "evidence": evidence,
        "status_incident": state.get("status_incident", False),
        "latest_user_message": _latest_user_text(state),
    }
    finalized = gateway.finalize_diagnosis(resolution_context)
    ticket = create_ticket(state) if finalized.get("escalate", False) else {}
    handoff_package = build_handoff_package(state, finalized.get("recommendations", []), ticket) if finalized.get("escalate", False) else {}
    response_context = dict(finalized.get("response_context", {}))
    response_context["response_language"] = state.get("response_language", "zh-CN")
    response_context["handoff_summary"] = handoff_package.get("problem_summary", "")
    response_context["ticket"] = ticket

    return {
        "response_language": state.get("response_language", "zh-CN"),
        "summary": finalized.get("summary", state.get("summary", "")),
        "confirmed_facts": _unique(finalized.get("confirmed_facts", state.get("confirmed_facts", []))),
        "missing_info": _unique(finalized.get("missing_info", [])),
        "recommendations": finalized.get("recommendations", []),
        "hypotheses": _unique(list(state.get("hypotheses", [])) + list(finalized.get("hypotheses", []))),
        "escalate": finalized.get("escalate", False),
        "ticket": ticket,
        "handoff_package": handoff_package,
        "response_context": response_context,
    }


def build_handoff_package(state: HelpdeskState, recommendations: list[str], ticket: dict[str, Any]) -> dict[str, Any]:
    user_record = state.get("user_record", {})
    all_messages = [message.content for message in state.get("messages", [])]
    return {
        "ticket": ticket,
        "problem_summary": state.get("summary", ""),
        "user_background": {
            "user_id": state.get("user_id"),
            "department": user_record.get("department", "unknown"),
            "location": user_record.get("location", "unknown"),
            "device": user_record.get("device", "unknown"),
        },
        "urgency": state.get("urgency", "normal"),
        "conversation_summary": all_messages[-6:],
        "confirmed_facts": state.get("confirmed_facts", []),
        "diagnostic_steps": state.get("executed_steps", []),
        "tool_log": state.get("tool_logs", []),
        "knowledge_hits": state.get("knowledge_hits", []),
        "history_hits": state.get("history_hits", []),
        "status_hits": state.get("status_hits", []),
        "policy_hits": state.get("policy_hits", []),
        "unresolved_points": state.get("missing_info", []),
        "suggested_next_actions": recommendations,
    }


def create_ticket(state: HelpdeskState) -> dict[str, Any]:
    created_at = datetime.now()
    session_suffix = (state.get("session_id", "local") or "local")[-6:].upper()
    ticket_number = f"INC-{created_at.strftime('%Y%m%d-%H%M%S')}-{session_suffix}"
    title = state.get("summary", "IT 支持问题")
    issue_type = state.get("issue_type", "unknown")
    conversation_summary = _conversation_summary(state)
    body_lines = [
        f"问题摘要：{title}",
        f"问题类型：{issue_type}",
        f"用户：{state.get('user_id', 'unknown')}",
    ]
    if state.get("confirmed_facts"):
        body_lines.append("已确认信息：")
        body_lines.extend(f"- {fact}" for fact in state.get("confirmed_facts", [])[:8])
    if conversation_summary:
        body_lines.append("历史对话摘要：")
        body_lines.extend(f"- {item}" for item in conversation_summary)
    return {
        "ticket_number": ticket_number,
        "title": title,
        "issue_type": issue_type,
        "body": "\n".join(body_lines),
        "created_at": created_at.strftime("%Y年%m月%d日 %H:%M:%S"),
    }


def _conversation_summary(state: HelpdeskState) -> list[str]:
    messages = [str(message.content) for message in state.get("messages", [])]
    return messages[-6:]


def build_graph():
    workflow = StateGraph(HelpdeskState)
    workflow.add_node("plan", plan_node)
    workflow.add_node("evidence", evidence_node)
    workflow.add_node("diagnose", diagnose_node)
    workflow.add_edge(START, "plan")
    workflow.add_edge("plan", "evidence")
    workflow.add_edge("evidence", "diagnose")
    workflow.add_edge("diagnose", END)
    return workflow.compile(checkpointer=MemorySaver())


graph = build_graph()


def save_turn_response(session_id: str, response_text: str) -> None:
    """Write the AI reply back into the graph state so future rounds see the full dialogue."""
    config = {"configurable": {"thread_id": session_id}}
    graph.update_state(config, {"messages": [AIMessage(content=response_text)]}, as_node="diagnose")


def prepare_turn(session_id: str, user_id: str, message: str) -> HelpdeskState:
    return graph.invoke(
        {
            "session_id": session_id,
            "user_id": user_id,
            "messages": [HumanMessage(content=message)],
        },
        config={"configurable": {"thread_id": session_id}},
    )


def run_turn(session_id: str, user_id: str, message: str) -> HelpdeskState:
    state = prepare_turn(session_id, user_id, message)
    gateway = ModelGateway()
    response_text = gateway.draft_response(state.get("response_context", {}), stream=False)
    state["response_text"] = response_text
    return state


def stream_turn(session_id: str, user_id: str, message: str) -> Iterator[tuple[str, dict[str, Any]]]:
    config = {"configurable": {"thread_id": session_id}}
    snapshot = graph.get_state(config)
    current_state = dict(snapshot.values)
    new_message = HumanMessage(content=message)
    local_state: HelpdeskState = {
        **current_state,
        "session_id": session_id,
        "user_id": user_id,
        "messages": list(current_state.get("messages", [])) + [new_message],
    }

    yield (
        "status",
        {"phase": "planning", "message": "正在分析问题并规划需要执行的工具..."},
    )
    plan_delta = plan_node(local_state)
    graph.update_state(
        config,
        {
            "session_id": session_id,
            "user_id": user_id,
            "messages": [new_message],
            **plan_delta,
        },
        as_node="plan",
    )
    yield ("plan", plan_delta)

    current_state = dict(graph.get_state(config).values)
    yield (
        "status",
        {
            "phase": "tools",
            "message": f"正在执行 {len(current_state.get('tool_requests', []))} 个诊断工具...",
        },
    )

    evidence_delta: dict[str, Any] | None = None
    for event_type, data in _stream_evidence(current_state):
        if event_type == "evidence":
            evidence_delta = data
            continue
        yield (event_type, data)
    if evidence_delta is None:
        evidence_delta = _execute_evidence(current_state)
    graph.update_state(config, evidence_delta, as_node="evidence")

    current_state = dict(graph.get_state(config).values)
    yield (
        "status",
        {"phase": "diagnosing", "message": "正在综合工具结果并生成诊断结论..."},
    )
    diagnose_delta = diagnose_node(current_state)
    graph.update_state(config, diagnose_delta, as_node="diagnose")

    final_state = dict(graph.get_state(config).values)
    yield ("state", final_state)


def _all_user_text(state: HelpdeskState) -> str:
    return "\n".join(str(message.content) for message in state.get("messages", []) if isinstance(message, HumanMessage))


def _full_conversation_text(state: HelpdeskState) -> str:
    """Return the full dialogue (both sides) with role labels for planning and finalize contexts."""
    lines = []
    for msg in state.get("messages", []):
        if isinstance(msg, HumanMessage):
            lines.append(f"员工：{msg.content}")
        else:
            lines.append(f"助手：{msg.content}")
    return "\n".join(lines)


def _latest_user_text(state: HelpdeskState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


def _build_evidence_list(state: HelpdeskState) -> list[str]:
    evidence: list[str] = []
    evidence.extend(f"知识库命中：{item}" for item in state.get("knowledge_hits", []))
    evidence.extend(f"历史案例命中：{item}" for item in state.get("history_hits", []))
    evidence.extend(f"系统状态命中：{item}" for item in state.get("status_hits", []))
    evidence.extend(f"策略规则：{item}" for item in state.get("policy_hits", []))
    return evidence


def _count_user_turns(state: HelpdeskState) -> int:
    return sum(1 for message in state.get("messages", []) if isinstance(message, HumanMessage))


def _unique(items: list[Any]) -> list[Any]:
    seen: list[Any] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _tool_to_skill(tool_name: str) -> str | None:
    mapping = {
        "get_user": "get-user",
        "search_kb": "search-kb",
        "get_status": "get-status",
        "search_history": "search-history",
        "get_policy": "get-policy",
    }
    return mapping.get(tool_name)


def _detect_response_language(state: HelpdeskState) -> str:
    latest_text = ""
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            latest_text = str(message.content)
            break
    if any("\u4e00" <= char <= "\u9fff" for char in latest_text):
        return "zh-CN"
    return "en-US"
