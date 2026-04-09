from __future__ import annotations

from app.agent import graph as graph_module


def test_stream_turn_emits_tool_status_before_tool_finishes(monkeypatch) -> None:
    original_runner = graph_module.CliSkillRunner.run
    call_order: list[str] = []

    def tracking_run(self, skill_name: str, **kwargs):
        call_order.append(f"run:{skill_name}")
        return original_runner(self, skill_name, **kwargs)

    monkeypatch.setattr(graph_module.CliSkillRunner, "run", tracking_run)

    events = graph_module.stream_turn(
        "streaming-order-session",
        "u1003",
        "My VPN disconnects every 10-15 minutes while working remote on Windows.",
    )

    seen_tool_status = False
    for event_type, payload in events:
        if event_type == "status" and payload.get("phase") == "tools" and "1/" in payload.get("message", ""):
            seen_tool_status = True
            break

    assert seen_tool_status is True
    assert call_order == []