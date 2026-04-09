from __future__ import annotations

import json
from typing import Iterator

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from app.agent.graph import prepare_turn, save_turn_response, stream_turn
from app.models.schemas import ChatRequest
from app.services.model_gateway import ModelGateway


router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/chat/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    def event_stream() -> Iterator[bytes]:
        gateway = ModelGateway()
        response_text = ""
        state: dict[str, object] = {}
        yield _line({"type": "meta", "data": {"session_id": payload.session_id, "issue_type": "pending"}})

        try:
            for event_type, data in stream_turn(payload.session_id, payload.user_id, payload.message):
                if event_type == "status":
                    yield _line({"type": "status", "data": data})
                elif event_type == "plan":
                    yield _line({"type": "meta", "data": {"session_id": payload.session_id, "issue_type": data.get("issue_type")}})
                elif event_type == "tool":
                    yield _line({"type": "tool", "data": data})
                elif event_type == "state":
                    state = data
        except Exception as exc:  # pragma: no cover - exercised via API tests with monkeypatch
            yield from _error_event_stream(payload.session_id, payload.message, exc)
            return

        yield _line({"type": "status", "data": {"phase": "responding", "message": "正在生成回复..."}})
        for token in gateway.stream_response(state.get("response_context", {})):
            response_text += token
            yield _line({"type": "token", "data": {"token": token}})

        if response_text:
            save_turn_response(payload.session_id, response_text)

        yield _line(
            {
                "type": "final",
                "data": {
                    "response_text": response_text,
                    "summary": state.get("summary"),
                    "confirmed_facts": state.get("confirmed_facts", []),
                    "missing_info": state.get("missing_info", []),
                    "hypotheses": state.get("hypotheses", []),
                    "recommendations": state.get("recommendations", []),
                    "knowledge_hits": state.get("knowledge_hits", []),
                    "history_hits": state.get("history_hits", []),
                    "status_hits": state.get("status_hits", []),
                    "policy_hits": state.get("policy_hits", []),
                    "escalate": state.get("escalate", False),
                    "ticket": state.get("ticket", {}),
                    "handoff_package": state.get("handoff_package", {}),
                },
            }
        )

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@router.post("/chat")
def chat(payload: ChatRequest) -> JSONResponse:
    try:
        state = prepare_turn(payload.session_id, payload.user_id, payload.message)
        response_text = ModelGateway().draft_response(state.get("response_context", {}), stream=False)
        if response_text:
            save_turn_response(payload.session_id, response_text)
    except Exception as exc:  # pragma: no cover - covered through stream error tests
        return JSONResponse(
            {
                "message": "服务暂时未能完成这次诊断，请稍后重试，或检查模型配置与网络连通性。",
                "state": _error_final_state(payload.message, exc),
            },
            status_code=200,
        )
    return JSONResponse(
        {
            "message": response_text,
            "state": {
                "response_text": response_text,
                "summary": state.get("summary"),
                "missing_info": state.get("missing_info", []),
                "escalate": state.get("escalate", False),
                "handoff_package": state.get("handoff_package", {}),
            },
        }
    )


def _line(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def _error_event_stream(session_id: str, message: str, exc: Exception) -> Iterator[bytes]:
    final_state = _error_final_state(message, exc)
    yield _line({"type": "meta", "data": {"session_id": session_id, "issue_type": "unknown"}})
    yield _line({"type": "error", "data": {"message": str(exc) or "chat processing failed"}})
    yield _line({"type": "final", "data": final_state})


def _error_final_state(message: str, exc: Exception) -> dict[str, object]:
    return {
        "summary": "本轮诊断未完成，后端处理过程中发生异常。",
        "response_text": "服务暂时未能完成这次诊断，请稍后重试，或检查模型配置与网络连通性。",
        "confirmed_facts": [f"用户输入：{message[:120]}"],
        "missing_info": ["请稍后重试，或检查大模型配置、网络连通性与服务日志。"],
        "hypotheses": ["当前更像服务端异常，而不是正常诊断结论。"],
        "recommendations": ["可先访问 /api/health 确认服务可用，再核对 config/settings.yaml 中的模型配置。"],
        "knowledge_hits": [],
        "history_hits": [],
        "status_hits": [],
        "policy_hits": [],
        "escalate": False,
        "handoff_package": {},
        "error": str(exc) or "chat processing failed",
    }
