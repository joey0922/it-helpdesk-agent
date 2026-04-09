from __future__ import annotations

from typing import Any


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
    return seen


def _asked_for_human(text: str) -> bool:
    lowered = text.lower()
    triggers = [
        "人工",
        "转人工",
        "真人",
        "客服",
        "服务台",
        "人工处理",
        "human",
        "live support",
        "service desk",
        "support person",
    ]
    return any(token in lowered for token in triggers)


def _still_blocked(text: str) -> bool:
    lowered = text.lower()
    triggers = [
        "still",
        "still fails",
        "still broken",
        "not working",
        "didn't work",
        "does not work",
        "仍然",
        "还是不行",
        "没恢复",
        "依旧",
        "继续失败",
    ]
    return any(token in lowered for token in triggers)


def _handoff_request_recommendations(issue_type: str) -> list[str]:
    if issue_type == "out_of_scope":
        return [
            "你已明确要求人工支持，我会按当前已收集的信息转给对应人工团队处理。",
            "我会附上你已提供的系统或流程信息，减少后续重复说明。",
        ]
    if issue_type == "access_request":
        return [
            "你已明确要求人工支持，我会按当前上下文转人工处理。",
            "如方便，请补充业务用途和需要的环境范围，例如只读、开发、生产，以便人工更快处理。",
        ]
    return [
        "你已明确要求人工支持，我会按当前已收集的上下文转人工处理。",
        "我会附上已确认事实和已尝试步骤，减少你后续重复描述。",
    ]


def _extract_slots(text: str) -> dict[str, Any]:
    lowered = text.lower()
    return {
        "network_context": _extract_network_context(lowered),
        "device_os": _extract_device_os(lowered),
        "okta_error_type": _extract_okta_error_type(lowered),
        "shared_impact": _extract_shared_impact(lowered),
        "start_time_known": _extract_start_time_known(lowered),
        "browser_known": _extract_browser_known(lowered),
        "maintenance_relation": _extract_maintenance_relation(lowered),
        "affected_systems": _extract_affected_systems(lowered),
        "pipeline_name_known": _extract_pipeline_name_known(lowered),
        "last_success_time_known": _extract_last_success_time_known(lowered),
        "out_of_scope_area": _extract_out_of_scope_area(lowered),
        "out_of_scope_process_known": _extract_out_of_scope_process_known(lowered),
    }


def _extract_network_context(lowered: str) -> str | None:
    if any(token in lowered for token in ["remote", "home", "家庭网络", "在家", "居家", "远程办公", "移动热点", "hotspot"]):
        return "remote"
    if any(token in lowered for token in ["office", "办公室", "公司网络", "onsite", "on-site"]):
        return "office"
    return None


def _extract_device_os(lowered: str) -> str | None:
    if "windows" in lowered:
        return "windows"
    if any(token in lowered for token in ["macos", "mac os", "macbook", "mac"]):
        return "macos"
    return None


def _extract_okta_error_type(lowered: str) -> str | None:
    if "locked" in lowered or "锁定" in lowered:
        return "locked"
    if "mfa" in lowered or "verify" in lowered or "验证码" in lowered:
        return "mfa"
    if any(token in lowered for token in ["password", "密码错误"]):
        return "password"
    return None


def _extract_shared_impact(lowered: str) -> str | None:
    if any(token in lowered for token in ["colleague", "coworker", "同事", "多人", "大家都", "团队里也", "其他人也"]):
        return "shared"
    if any(token in lowered for token in ["只有我", "just me", "only me", "我一个人"]):
        return "single"
    return None


def _extract_start_time_known(lowered: str) -> bool:
    return any(token in lowered for token in ["yesterday", "today", "since", "开始", "昨天", "今天", "上周五", "last friday", "刚刚"])


def _extract_browser_known(lowered: str) -> bool:
    return any(token in lowered for token in ["chrome", "edge", "firefox", "safari", "浏览器", "无痕", "incognito"])


def _extract_maintenance_relation(lowered: str) -> bool:
    return any(token in lowered for token in ["maintenance", "维护窗口", "维护后", "变更后", "上线后", "发布后"])


def _extract_affected_systems(lowered: str) -> list[str]:
    systems = []
    for system in ["jenkins", "tableau", "snowflake", "grafana"]:
        if system in lowered:
            systems.append(system)
    return systems


def _extract_pipeline_name_known(lowered: str) -> bool:
    return any(token in lowered for token in ["pipeline", "job", "task", "任务", "作业"])


def _extract_last_success_time_known(lowered: str) -> bool:
    return any(token in lowered for token in ["last successful", "最近一次成功", "最后一次成功", "18:00", "timestamp", "时间"])


def _extract_out_of_scope_area(lowered: str) -> str | None:
    categories = {
        "payroll": ["payroll", "salary", "bonus", "compensation", "工资", "薪资", "奖金"],
        "expense": ["expense", "reimbursement", "invoice", "receipt", "报销", "发票", "收据"],
        "hr": ["pto", "leave", "vacation", "benefits", "insurance", "onboarding", "offboarding", "休假", "请假", "福利", "保险", "入职", "离职"],
        "facilities": ["badge", "door", "access card", "desk", "seat", "air conditioning", "parking", "门禁", "工位", "座位", "空调", "停车"],
        "travel": ["travel", "trip", "flight", "hotel", "差旅", "机票", "酒店"],
    }
    for category, tokens in categories.items():
        if any(token in lowered for token in tokens):
            return category
    return None


def _extract_out_of_scope_process_known(lowered: str) -> bool:
    return any(
        token in lowered
        for token in [
            "workday",
            "expense system",
            "payroll portal",
            "benefits portal",
            "travel portal",
            "hr portal",
            "reimbursement",
            "timesheet",
            "报销系统",
            "工资单",
            "考勤",
            "门禁",
            "工位",
            "差旅",
            "福利平台",
        ]
    )


def detect_issue_type(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ["okta", "mfa", "login", "sign in", "password"]):
        return "okta_login"
    if any(token in lowered for token in ["vpn", "disconnect", "drops", "remote", "internal tools"]):
        return "vpn_disconnect"
    if any(token in lowered for token in ["snowflake", "grafana", "access", "permission", "entitlement"]):
        return "access_request"
    if any(token in lowered for token in ["salesforce", "slow", "latency"]):
        return "application_performance"
    if any(token in lowered for token in ["jenkins", "tableau", "pipeline", "cross-system"]):
        return "cross_system"
    if _extract_out_of_scope_area(lowered):
        return "out_of_scope"
    return "unknown"


def summarize_issue(text: str, issue_type: str) -> str:
    if issue_type == "okta_login":
        return "员工无法正常登录 Okta，需要确认是密码、MFA 还是账号锁定问题。"
    if issue_type == "vpn_disconnect":
        return "员工远程办公时 VPN 间歇性断线，影响访问内部工具。"
    if issue_type == "access_request":
        return "员工提出权限申请，涉及审批边界与访问最小化原则。"
    if issue_type == "application_performance":
        return "业务应用性能变慢，需要区分局部问题还是共享故障。"
    if issue_type == "cross_system":
        return "跨系统异常需要综合系统状态、历史案例和变更信息进行归因。"
    if issue_type == "out_of_scope":
        return "用户提出的问题超出当前已覆盖的诊断范围，需要补充最少路由信息后转人工处理。"
    return "用户报告了一个尚未分类的 IT 支持问题，需要先缩小范围。"


def detect_urgency(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ["urgent", "asap", "meeting", "30 min", "30 minutes", "deadline"]):
        return "high"
    return "normal"


def extract_facts(text: str, user_record: dict[str, str] | None) -> list[str]:
    facts: list[str] = []
    lowered = text.lower()
    if "chicago" in lowered:
        facts.append("用户提到芝加哥办公室。")
    if "colleague" in lowered or "coworker" in lowered or "同事" in lowered:
        facts.append("用户提到有同事也受影响，疑似共享问题。")
    if "remote" in lowered or "remote work" in lowered:
        facts.append("用户处于远程办公环境。")
    if "reset password" in lowered:
        facts.append("用户已经尝试过重置密码。")
    if "locked" in lowered:
        facts.append("错误信息指向账号锁定。")
    if any(token in lowered for token in ["10-15", "10–15", "every 10", "15 min"]):
        facts.append("VPN 大约每 10 到 15 分钟断开一次。")
    if "since yesterday" in lowered or "从昨天开始" in lowered:
        facts.append("问题从昨天开始出现。")
    if "timeout" in lowered:
        facts.append("用户提到超时错误。")
    if "maintenance" in lowered or "维护窗口" in lowered:
        facts.append("问题与维护窗口时间点相关。")
    if user_record:
        facts.append(f"员工背景：部门 {user_record['department']}，地点 {user_record['location']}，设备 {user_record['device']}。")
    return facts


def build_recommendations(issue_type: str, text: str, evidence: dict[str, Any], missing_info: list[str], latest_message: str | None = None) -> tuple[list[str], list[str], bool]:
    lowered = text.lower()
    slots = _extract_slots(text)
    hypotheses: list[str] = []
    recommendations: list[str] = []
    escalate = False
    asked_for_human = _asked_for_human(latest_message if latest_message is not None else text)

    if issue_type == "okta_login":
        hypotheses.append("需要先区分密码错误、MFA 失败和账号锁定。")
        if not slots["okta_error_type"]:
            missing_info.extend([
                "请告诉我 Okta 上显示的精确报错，尤其是是否提到 locked、verify 或 MFA。",
                "你现在是在公司网络、家庭网络还是移动热点下登录？",
            ])
        elif slots["okta_error_type"] == "locked":
            escalate = True
            hypotheses.append("账号锁定需要管理员解锁，超出自助边界。")
            recommendations.extend([
                "我会转人工处理账号解锁，并附上你已经尝试过重置密码与会议时限。",
                "在等待期间，可尝试确认手机时间自动同步已开启，以排除 MFA 时间漂移造成的额外失败。",
            ])
        else:
            recommendations.extend([
                "按知识库步骤检查手机时间自动同步，并在 Okta Verify 中重新启用推送。",
                "切换到浏览器无痕模式后再次登录，避免旧会话缓存影响。",
                "如果仍失败，请把精确报错复制给我，我会决定是否升级为人工处理。",
            ])
    elif issue_type == "vpn_disconnect":
        hypotheses.append("可能是远程网关选择、Wi-Fi 节能、或本周变更引起的客户端不稳定。")
        if not slots["network_context"]:
            missing_info.append("你现在是远程办公还是在办公室网络下？")
        if not slots["device_os"]:
            missing_info.append("请告诉我你使用的是 Windows 还是 macOS 设备。")
        if not missing_info:
            recommendations.extend([
                "在 VPN 客户端中把网关从 Auto 改成 us-east-2，并重新连接。",
                "关闭无线网卡节能，再观察 20 分钟是否还会掉线。",
                "如果你是 Windows 设备，执行知识库中的 DNS flush 和 stale tunnel reset。",
            ])
        if evidence.get("status_incident"):
            hypotheses.append("系统状态显示近期存在 VPN gateway 抖动，可能是共享故障。")
            recommendations.insert(0, "系统状态显示 VPN 网关近期有抖动告警，我会按已知问题路径给出修复步骤。")
    elif issue_type == "access_request":
        escalate = True
        hypotheses.append("权限授予涉及审批，必须转人工或走审批系统。")
        recommendations.extend([
            "我会整理你的团队、角色和目标系统，生成转人工上下文包。",
            "请补充业务用途和需要的环境范围，例如只读、开发、生产。",
        ])

    elif issue_type == "application_performance":
        hypotheses.append("需要先区分个人浏览器问题、办公室网络问题和 Salesforce 区域性共享故障。")
        if not slots["shared_impact"] and not evidence.get("shared_impact"):
            missing_info.append("受影响的是你个人，还是同办公室/同地区同事也遇到同样问题？")
        if not slots["start_time_known"]:
            missing_info.append("请补充问题大概从什么时候开始，以及是持续慢还是间歇性变慢。")
        if not slots["browser_known"]:
            missing_info.append("你主要使用哪个浏览器访问 Salesforce，是否试过无痕窗口？")
        if not missing_info:
            if evidence.get("status_incident") or evidence.get("shared_impact") or slots["shared_impact"] == "shared":
                hypotheses.append("系统状态和用户描述都指向共享性能事件，而不是单机故障。")
                recommendations.extend([
                    "当前更像共享性能事件，我建议先切换到 Lightning 页面较少的关键对象页，避免同时打开多个 dashboard。",
                    "请用无痕窗口重试一次，并记录一个最慢页面的加载时间，用于持续跟踪。",
                    "如果你们芝加哥办公室多人仍持续变慢，我会按共享故障路径升级给 CRM 支持团队。",
                ])
            else:
                hypotheses.append("目前更像本地浏览器缓存、扩展冲突或网络路径抖动。")
                recommendations.extend([
                    "先使用无痕窗口复测，并临时关闭浏览器扩展，排除前端缓存与插件干扰。",
                    "确认是否只在报表页或特定对象页变慢；若仅单页受影响，请把页面路径发给我。",
                    "如果复测后仍慢，我会继续按网络路径与共享故障方向排查。",
                ])
    elif issue_type == "cross_system":
        hypotheses.append("需要先确认故障是否确实由维护窗口后的共享变更触发，再决定升级路径。")
        if not slots["maintenance_relation"]:
            missing_info.append("请确认问题是否是在最近一次维护窗口后开始出现的。")
        if len(slots["affected_systems"]) < 2:
            missing_info.append("请说明受影响的是哪些系统，例如 Jenkins、Tableau、Snowflake 或下游任务。")
        if not slots["pipeline_name_known"] or not slots["last_success_time_known"]:
            missing_info.append("请补充失败的任务名或 pipeline 名称，以及最近一次成功时间。")
        if not missing_info:
            escalate = True
            hypotheses.append("跨系统问题已具备人工接手所需上下文，继续自动化排查收益有限。")
            if evidence.get("status_incident"):
                hypotheses.append("系统状态显示近期数据平台维护变更，和当前超时链路高度相关。")
            recommendations.extend([
                "我会附带维护窗口信息、受影响系统、历史案例和已确认事实生成完整转人工包。",
                "建议人工优先比对 Jenkins agent 网络、Snowflake 凭据轮换和 Tableau extract 刷新依赖。",
            ])

    elif issue_type == "out_of_scope":
        hypotheses.append("当前问题更像超出这版智能体重点覆盖范围的事项。")
        if not slots["out_of_scope_process_known"]:
            missing_info.extend([
                "请补充涉及的系统或流程名称，以及你希望人工帮助处理的具体事项。",
                "请补充这个问题从什么时候开始，以及目前影响到了什么工作。",
            ])
            recommendations.append("这个问题目前不在我能直接完成诊断的范围内，我先帮你补齐最小交接信息，避免后续重复描述。")
        else:
            escalate = True
            recommendations.extend([
                "这个问题目前不在我能直接完成诊断的范围内，我会按当前信息转给人工支持。",
                "我会附上你已提供的系统或流程信息，减少后续重复说明。",
            ])
    else:
        missing_info.extend([
            "你遇到的是登录、网络、软件性能还是权限申请问题？",
            "请补充受影响系统名称、开始时间和是否只有你一人受影响。",
        ])
        recommendations.append("我会先根据你补充的信息缩小问题范围，再决定是否需要更多工具检查。")

    if asked_for_human:
        escalate = True
        hypotheses.append("用户明确要求人工支持，直接进入人工交接。")
        recommendations = _handoff_request_recommendations(issue_type)

    if missing_info and not escalate and issue_type != "out_of_scope" and not asked_for_human:
        recommendations = []

    return recommendations, hypotheses, escalate


def fallback_plan(planning_context: dict[str, Any]) -> dict[str, Any]:
    conversation_history = planning_context.get("conversation_history", "")
    issue_type = detect_issue_type(conversation_history)
    tool_requests = _fallback_tool_requests(issue_type, planning_context)
    return {
        "issue_type": issue_type,
        "summary": summarize_issue(conversation_history, issue_type),
        "urgency": detect_urgency(conversation_history),
        "confirmed_facts": _unique(extract_facts(conversation_history, None)),
        "hypotheses": _fallback_hypotheses(issue_type),
        "tool_requests": tool_requests,
    }


def fallback_finalize(resolution_context: dict[str, Any]) -> dict[str, Any]:
    conversation_history = resolution_context.get("conversation_history", "")
    latest_message = resolution_context.get("latest_user_message")
    missing_info: list[str] = []
    evidence = {
        "status_incident": resolution_context.get("status_incident", False),
        "shared_impact": any("共享" in fact or "同事也受影响" in fact for fact in resolution_context.get("confirmed_facts", [])),
    }
    recommendations, hypotheses, escalate = build_recommendations(
        resolution_context.get("issue_type", "unknown"),
        conversation_history,
        evidence,
        missing_info,
        latest_message=latest_message,
    )
    confirmed_facts = _unique(list(resolution_context.get("confirmed_facts", [])))
    summary = resolution_context.get("summary") or summarize_issue(conversation_history, resolution_context.get("issue_type", "unknown"))
    response_context = {
        "issue_type": resolution_context.get("issue_type", "unknown"),
        "summary": summary,
        "confirmed_facts": confirmed_facts,
        "missing_info": _unique(missing_info),
        "hypotheses": _unique(hypotheses + list(resolution_context.get("hypotheses", []))),
        "escalate": escalate,
        "recommendations": recommendations,
        "evidence": resolution_context.get("evidence", []),
        "handoff_summary": resolution_context.get("handoff_summary", ""),
    }
    return {
        "summary": summary,
        "confirmed_facts": confirmed_facts,
        "missing_info": _unique(missing_info),
        "hypotheses": _unique(hypotheses + list(resolution_context.get("hypotheses", []))),
        "recommendations": recommendations,
        "escalate": escalate,
        "response_context": response_context,
    }


def should_force_guided_diagnosis(resolution_context: dict[str, Any]) -> bool:
    fallback = fallback_finalize(resolution_context)
    if fallback["escalate"]:
        return False
    latest_message = resolution_context.get("latest_user_message") or resolution_context.get("conversation_history", "")
    if _asked_for_human(latest_message):
        return False
    return bool(fallback["missing_info"])


def _fallback_tool_requests(issue_type: str, planning_context: dict[str, Any]) -> list[dict[str, Any]]:
    conversation_history = planning_context.get("conversation_history", "")
    user_id = planning_context.get("user_id", "")
    query_map = {
        "okta_login": "okta login mfa locked",
        "vpn_disconnect": "vpn disconnect remote",
        "access_request": "access request approval snowflake grafana",
        "application_performance": "salesforce latency chicago office",
        "cross_system": "jenkins tableau maintenance timeout",
        "out_of_scope": conversation_history,
        "unknown": conversation_history,
    }
    query = query_map.get(issue_type, conversation_history)
    return [
        {"tool": "get_user", "args": {"user_id": user_id}, "reason": "确认员工背景、地点、设备与权限基线。"},
        {"tool": "search_kb", "args": {"query": query}, "reason": "搜索与当前问题相关的排障指引。"},
        {"tool": "get_status", "args": {"query": query}, "reason": "检查当前系统健康度、已知故障与变更窗口。"},
        {"tool": "search_history", "args": {"query": query}, "reason": "查找类似历史案例和既有处理方式。"},
        {"tool": "get_policy", "args": {"issue_type": issue_type}, "reason": "核对自动化边界与转人工规则。"},
    ]


def _fallback_hypotheses(issue_type: str) -> list[str]:
    if issue_type == "okta_login":
        return ["需要区分账号锁定、MFA 失败和网络上下文问题。"]
    if issue_type == "vpn_disconnect":
        return ["需要确认是否为共享网关抖动还是单机网络问题。"]
    if issue_type == "application_performance":
        return ["需要区分共享性能事件和单机浏览器问题。"]
    if issue_type == "cross_system":
        return ["需要确认维护窗口后的共享变更是否引发跨系统故障。"]
    if issue_type == "access_request":
        return ["需要先确认审批边界和用户角色背景。"]
    if issue_type == "out_of_scope":
        return ["需要先判断该请求应路由到哪类人工支持团队。"]
    return ["需要先通过工具收集更多背景信息。"]
