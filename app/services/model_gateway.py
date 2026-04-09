from __future__ import annotations

import json
from typing import Any, Iterator

from openai import OpenAI

from app.config import get_settings
from app.agent.planner import _asked_for_human, fallback_finalize, fallback_plan, should_force_guided_diagnosis


class ModelGateway:
    def __init__(self) -> None:
        self.settings = get_settings()

    def is_configured(self) -> bool:
        model = self.settings.model
        return bool(model.api_key and model.base_url and model.model)

    def draft_response(self, response_context: dict[str, Any], stream: bool = False) -> str:
        if stream:
            return "".join(self.stream_response(response_context))
        deterministic_handoff = self._handoff_response(response_context)
        if deterministic_handoff:
            return deterministic_handoff
        if not self.is_configured():
            return self._compose_final_response(self._fallback_response(response_context), response_context)

        try:
            completion = self._client().chat.completions.create(
                model=self.settings.model.model,
                messages=self._messages(response_context),
                stream=False,
                temperature=self.settings.model.temperature,
                max_tokens=self.settings.model.max_tokens,
            )
            content = completion.choices[0].message.content or self._fallback_response(response_context)
            return self._compose_final_response(content, response_context)
        except Exception:
            return self._compose_final_response(self._fallback_response(response_context), response_context)

    def plan_diagnosis(self, planning_context: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured():
            return fallback_plan(planning_context)

        try:
            completion = self._client().chat.completions.create(
                model=self.settings.model.model,
                messages=self._planning_messages(planning_context),
                stream=False,
                temperature=0,
                max_tokens=min(self.settings.model.max_tokens, 900),
                response_format={"type": "json_object"},
            )
            payload = completion.choices[0].message.content or "{}"
            return self._normalize_plan(json.loads(payload), planning_context)
        except Exception:
            return fallback_plan(planning_context)

    def finalize_diagnosis(self, resolution_context: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured():
            return fallback_finalize(resolution_context)

        try:
            completion = self._client().chat.completions.create(
                model=self.settings.model.model,
                messages=self._finalize_messages(resolution_context),
                stream=False,
                temperature=0.1,
                max_tokens=min(self.settings.model.max_tokens, 1200),
                response_format={"type": "json_object"},
            )
            payload = completion.choices[0].message.content or "{}"
            return self._normalize_finalize(json.loads(payload), resolution_context)
        except Exception:
            return fallback_finalize(resolution_context)

    def stream_response(self, response_context: dict[str, Any]) -> Iterator[str]:
        deterministic_handoff = self._handoff_response(response_context)
        if deterministic_handoff:
            yield deterministic_handoff
            return
        if not self.is_configured():
            yield self._compose_final_response(self._fallback_response(response_context), response_context)
            return

        try:
            ticket_prefix = self._ticket_prefix(response_context)
            if ticket_prefix:
                yield ticket_prefix
            stream = self._client().chat.completions.create(
                model=self.settings.model.model,
                messages=self._messages(response_context),
                stream=True,
                temperature=self.settings.model.temperature,
                max_tokens=self.settings.model.max_tokens,
            )
            yielded = False
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if not delta:
                    continue
                content = getattr(delta, "content", None)
                if not content:
                    continue
                if isinstance(content, str):
                    yielded = True
                    yield content
                else:
                    joined = "".join(part.text for part in content if getattr(part, "text", None))
                    if joined:
                        yielded = True
                        yield joined
            if not yielded:
                yield self._compose_final_response(self._fallback_response(response_context), response_context)
        except Exception:
            yield self._compose_final_response(self._fallback_response(response_context), response_context)

    def _client(self) -> OpenAI:
        model = self.settings.model
        return OpenAI(
            api_key=model.api_key,
            base_url=model.base_url,
            timeout=model.timeout,
            max_retries=model.retry,
        )

    def _messages(self, context: dict[str, Any]) -> list[dict[str, str]]:
        language_name = self._language_name(context.get("response_language", "zh-CN"))
        system_prompt = (
            "You are an enterprise IT helpdesk agent helping an employee solve their IT issue through self-service whenever it is safe. "
            "You are not the employee. Treat any employee profile, device, department, location, or account details as the user's context, never as your own identity. "
            "Speak as the helpdesk assistant addressing the employee directly. Give concise, evidence-based replies. "
            "Do not invent actions beyond the provided evidence. If escalation is required, say so clearly. "
            f"Write the final reply entirely in {language_name}."
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": self._prompt_from_context(context)},
        ]

    def _planning_messages(self, context: dict[str, Any]) -> list[dict[str, str]]:
        language_name = self._language_name(context.get("response_language", "zh-CN"))
        system_prompt = (
            "You are an enterprise IT helpdesk triage agent helping an employee solve their IT issue. "
            "You are not the employee. Any employee record or user profile belongs to the person you are assisting, not to you. "
            "Review the FULL conversation (including your previous replies) and the already-accumulated diagnostic state. "
            "Decide which tools are still needed to advance the diagnosis — skip tools whose results are already present in the accumulated evidence. "
            "Do NOT re-ask questions that are already listed in 'already_asked_questions'. "
            "Return JSON only with keys: issue_type, summary, urgency, "
            "confirmed_facts, hypotheses, reasoning, tool_requests. tool_requests must be an array of objects with keys tool, args, reason. "
            "Allowed tools are get_user, search_kb, get_status, search_history, get_policy. "
            f"Keep all JSON values intended for user display in {language_name}."
        )
        user_prompt = (
            f"User ID: {context.get('user_id', '')}\n"
            f"Full conversation (\u5458\u5de5 = employee, \u52a9\u624b = you/assistant):\n{context.get('conversation_history', '')}\n"
        )
        if context.get("confirmed_facts"):
            user_prompt += f"\nalready_confirmed_facts: {json.dumps(context['confirmed_facts'], ensure_ascii=False)}"
        if context.get("executed_steps"):
            user_prompt += f"\nalready_executed_tool_steps: {context['executed_steps']}"
        if context.get("knowledge_hits"):
            user_prompt += f"\nknowledge_base_already_retrieved: {context['knowledge_hits']}"
        if context.get("status_hits"):
            user_prompt += f"\nsystem_status_already_checked: {context['status_hits']}"
        if context.get("history_hits"):
            user_prompt += f"\nhistory_cases_already_checked: {context['history_hits']}"
        if context.get("missing_info"):
            user_prompt += f"\nalready_asked_questions (do NOT repeat these): {context['missing_info']}"
        if context.get("hypotheses"):
            user_prompt += f"\ncurrent_hypotheses: {context['hypotheses']}"
        user_prompt += f"\nTarget output language: {language_name}\nReturn only JSON."
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def _finalize_messages(self, context: dict[str, Any]) -> list[dict[str, str]]:
        language_name = self._language_name(context.get("response_language", "zh-CN"))
        system_prompt = (
            "You are an enterprise IT helpdesk agent helping an employee solve their IT issue. "
            "You are not the employee. Any employee profile or user record in the evidence belongs to the person you are assisting. "
            "Given the user conversation and tool results, decide what facts are confirmed, "
            "what information is still missing, whether to escalate, and what recommendations to provide. Return JSON only with keys: "
            "summary, confirmed_facts, missing_info, hypotheses, recommendations, escalate. "
            f"Keep all JSON values intended for user display in {language_name}. "
            "If the policy does not require human support yet and key diagnostic facts are still missing, set escalate to false and ask up to two highest-value follow-up questions. "
            "Do not escalate only because the issue is urgent. Escalate only for explicit human-only actions, explicit user request for human support, or after enough evidence has been collected."
        )
        user_prompt = (
            f"Issue type: {context.get('issue_type', 'unknown')}\n"
            f"Turn count: {context.get('turn_count', 1)}\n"
            f"Full conversation (\u5458\u5de5 = employee, \u52a9\u624b = you/assistant):\n{context.get('conversation_history', '')}\n"
            f"Tool evidence:\n{json.dumps(context.get('tool_evidence', {}), ensure_ascii=False)}\n"
            f"Current facts: {json.dumps(context.get('confirmed_facts', []), ensure_ascii=False)}\n"
            f"Current hypotheses: {json.dumps(context.get('hypotheses', []), ensure_ascii=False)}\n"
            f"Previously missing info: {json.dumps(context.get('current_missing_info', []), ensure_ascii=False)}\n"
            f"Policy guidance: {json.dumps(context.get('policy_guidance', []), ensure_ascii=False)}\n"
            f"Target output language: {language_name}\n"
            "Return only JSON."
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def _normalize_plan(self, payload: dict[str, Any], planning_context: dict[str, Any]) -> dict[str, Any]:
        fallback = fallback_plan(planning_context)
        tool_requests = payload.get("tool_requests", fallback["tool_requests"])
        normalized_tools = []
        for request in tool_requests:
            tool = str(request.get("tool", "")).strip().lower()
            if tool not in {"get_user", "search_kb", "get_status", "search_history", "get_policy"}:
                continue
            normalized_tools.append(
                {
                    "tool": tool,
                    "args": request.get("args", {}),
                    "reason": request.get("reason", ""),
                }
            )
        return {
            "issue_type": payload.get("issue_type") or fallback["issue_type"],
            "summary": payload.get("summary") or fallback["summary"],
            "urgency": payload.get("urgency") or fallback["urgency"],
            "confirmed_facts": payload.get("confirmed_facts") or fallback["confirmed_facts"],
            "hypotheses": payload.get("hypotheses") or fallback["hypotheses"],
            "reasoning": payload.get("reasoning", ""),
            "tool_requests": normalized_tools or fallback["tool_requests"],
        }

    def _normalize_finalize(self, payload: dict[str, Any], resolution_context: dict[str, Any]) -> dict[str, Any]:
        fallback = fallback_finalize(resolution_context)
        response_language = resolution_context.get("response_language", "zh-CN")
        normalized_missing_info = fallback["missing_info"]
        human_requested = _asked_for_human(
            resolution_context.get("latest_user_message") or resolution_context.get("conversation_history", "")
        )
        force_local_escalation = (
            human_requested and fallback["escalate"]
        ) or (
            resolution_context.get("issue_type") == "out_of_scope"
            and fallback["escalate"]
            and not normalized_missing_info
        )
        normalized_recommendations = (
            fallback["recommendations"]
            if force_local_escalation
            else payload.get("recommendations") or fallback["recommendations"]
        )
        normalized_escalate = (
            True
            if force_local_escalation
            else payload.get("escalate") if isinstance(payload.get("escalate"), bool) else fallback["escalate"]
        )
        merged_hypotheses = self._unique_strings(
            list(payload.get("hypotheses") or [])
            + list(fallback["hypotheses"])
            + list(resolution_context.get("hypotheses", []))
        )
        if should_force_guided_diagnosis(resolution_context):
            guided_recommendations = (
                normalized_recommendations
                if resolution_context.get("issue_type") == "out_of_scope"
                else fallback["recommendations"]
            )
            return {
                "summary": payload.get("summary") or fallback["summary"],
                "confirmed_facts": payload.get("confirmed_facts") or fallback["confirmed_facts"],
                "missing_info": normalized_missing_info,
                "hypotheses": merged_hypotheses,
                "recommendations": guided_recommendations,
                "escalate": False,
                "response_context": {
                    **fallback["response_context"],
                    "response_language": response_language,
                    "summary": payload.get("summary") or fallback["summary"],
                    "confirmed_facts": payload.get("confirmed_facts") or fallback["confirmed_facts"],
                    "missing_info": normalized_missing_info,
                    "hypotheses": merged_hypotheses,
                    "recommendations": guided_recommendations,
                    "escalate": False,
                },
            }
        return {
            "summary": payload.get("summary") or fallback["summary"],
            "confirmed_facts": payload.get("confirmed_facts") or fallback["confirmed_facts"],
            "missing_info": normalized_missing_info,
            "hypotheses": merged_hypotheses,
            "recommendations": normalized_recommendations,
            "escalate": normalized_escalate,
            "response_context": {
                **fallback["response_context"],
                "response_language": response_language,
                "summary": payload.get("summary") or fallback["summary"],
                "confirmed_facts": payload.get("confirmed_facts") or fallback["confirmed_facts"],
                "missing_info": normalized_missing_info,
                "hypotheses": merged_hypotheses,
                "recommendations": normalized_recommendations,
                "escalate": normalized_escalate,
            },
        }

    def _prompt_from_context(self, context: dict[str, Any]) -> str:
        return (
            "Persona: You are the IT helpdesk assistant helping the employee. Do not speak as if the employee profile is your own.\n"
            f"Response language: {self._language_name(context.get('response_language', 'zh-CN'))}\n"
            f"Issue type: {context['issue_type']}\n"
            f"Summary: {context['summary']}\n"
            f"Facts: {context['confirmed_facts']}\n"
            f"Missing info: {context['missing_info']}\n"
            f"Hypotheses: {context['hypotheses']}\n"
            f"Escalate: {context['escalate']}\n"
            f"Recommendations: {context['recommendations']}\n"
            f"Evidence: {context['evidence']}\n"
            f"Ticket: {json.dumps(context.get('ticket', {}), ensure_ascii=False)}\n"
        )

    def _fallback_response(self, context: dict[str, Any]) -> str:
        if context.get("response_language") == "en-US":
            lines = [
                f"Summary: {context['summary']}",
                f"Current assessment: {'Escalation required' if context['escalate'] else 'Self-service can continue'}.",
            ]
            if context["confirmed_facts"]:
                lines.append("Confirmed facts:")
                lines.extend(f"- {fact}" for fact in context["confirmed_facts"][:5])
            if context["missing_info"]:
                lines.append("I still need:")
                lines.extend(f"- {item}" for item in context["missing_info"])
            if context["recommendations"]:
                lines.append("Recommended next steps:")
                lines.extend(f"- {item}" for item in context["recommendations"])
            if context["evidence"]:
                lines.append("Evidence sources:")
                lines.extend(f"- {item}" for item in context["evidence"][:4])
            if context["escalate"] and context.get("handoff_summary"):
                lines.append(f"Escalation summary: {context['handoff_summary']}")
            return "\n".join(lines)

        lines = [
            f"问题摘要：{context['summary']}",
            f"当前判断：{'需要转人工' if context['escalate'] else '可继续自助处理'}。",
        ]
        if context["confirmed_facts"]:
            lines.append("已确认信息：")
            lines.extend(f"- {fact}" for fact in context["confirmed_facts"][:5])
        if context["missing_info"]:
            lines.append("我还需要你补充：")
            lines.extend(f"- {item}" for item in context["missing_info"])
        if context["recommendations"]:
            lines.append("下一步建议：")
            lines.extend(f"- {item}" for item in context["recommendations"])
        if context["evidence"]:
            lines.append("依据来源：")
            lines.extend(f"- {item}" for item in context["evidence"][:4])
        if context["escalate"] and context.get("handoff_summary"):
            lines.append(f"转人工摘要：{context['handoff_summary']}")
        return "\n".join(lines)

    def _language_name(self, response_language: str) -> str:
        return "Simplified Chinese" if response_language == "zh-CN" else "English"

    def _unique_strings(self, items: list[str]) -> list[str]:
        seen: list[str] = []
        for item in items:
            if item and item not in seen:
                seen.append(item)
        return seen

    def _compose_final_response(self, content: str, context: dict[str, Any]) -> str:
        ticket_prefix = self._ticket_prefix(context)
        if not ticket_prefix:
            return content
        if context.get("ticket", {}).get("ticket_number") and context["ticket"]["ticket_number"] in content:
            return content
        return f"{ticket_prefix}{content}" if content else ticket_prefix.rstrip()

    def _handoff_response(self, context: dict[str, Any]) -> str:
        ticket = context.get("ticket") or {}
        if not context.get("escalate") or not ticket:
            return ""
        recommendations = list(context.get("recommendations") or [])
        summary = context.get("summary", "")

        if context.get("response_language") == "en-US":
            lines = [
                "Your request has been handed off to human support and a ticket has been created.",
                f"Ticket number: {ticket.get('ticket_number', 'unknown')}",
                f"Title: {ticket.get('title', summary)}",
                f"Issue type: {ticket.get('issue_type', '')}",
                f"Created at: {ticket.get('created_at', '')}",
            ]
            if summary:
                lines.append(f"Summary: {summary}")
            if recommendations:
                lines.append("Next steps:")
                lines.extend(f"- {item}" for item in recommendations[:3])
            return "\n".join(lines)

        lines = [
            "已按你的要求转人工，并为你创建工单。",
            f"工单号：{ticket.get('ticket_number', 'unknown')}",
            f"标题：{ticket.get('title', summary)}",
            f"问题类型：{ticket.get('issue_type', '')}",
            f"创建时间：{ticket.get('created_at', '')}",
        ]
        if summary:
            lines.append(f"问题摘要：{summary}")
        if recommendations:
            lines.append("下一步安排：")
            lines.extend(f"- {item}" for item in recommendations[:3])
        return "\n".join(lines)

    def _ticket_prefix(self, context: dict[str, Any]) -> str:
        ticket = context.get("ticket") or {}
        if not context.get("escalate") or not ticket:
            return ""
        if context.get("response_language") == "en-US":
            return (
                "A support ticket has been created for you.\n"
                f"Ticket number: {ticket.get('ticket_number', 'unknown')}\n"
                f"Title: {ticket.get('title', '')}\n"
                f"Issue type: {ticket.get('issue_type', '')}\n"
                f"Ticket body: {ticket.get('body', '')}\n"
                f"Created at: {ticket.get('created_at', '')}\n\n"
            )
        return (
            "已为你创建工单。\n"
            f"工单号：{ticket.get('ticket_number', 'unknown')}\n"
            f"标题：{ticket.get('title', '')}\n"
            f"问题类型：{ticket.get('issue_type', '')}\n"
            f"工单正文：{ticket.get('body', '')}\n"
            f"创建时间：{ticket.get('created_at', '')}\n\n"
        )
