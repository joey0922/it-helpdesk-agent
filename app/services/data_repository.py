from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class SearchHit:
    source: str
    title: str
    snippet: str


class DataRepository:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.data_dir = base_dir / "data"

    def search_knowledge_base(self, query: str, limit: int = 2) -> list[dict[str, str]]:
        return self._search_markdown(self.data_dir / "knowledge_base", query, limit)

    def search_history(self, query: str, limit: int = 2) -> list[dict[str, str]]:
        return self._search_markdown(self.data_dir / "history", query, limit)

    def get_user(self, user_id: str) -> dict[str, str] | None:
        path = self.data_dir / "directory" / "users.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                if row["user_id"].lower() == user_id.lower():
                    return row
        return None

    def get_system_status(self, query: str) -> dict[str, Any]:
        payload = json.loads((self.data_dir / "system" / "status.json").read_text(encoding="utf-8"))
        tokens = [token for token in query.lower().split() if token]
        services = [
            service
            for service in payload["services"]
            if any(token in service["name"].lower() or token in service.get("status", "").lower() for token in tokens)
        ]
        incidents = [
            incident
            for incident in payload["incidents"]
            if any(
                token in incident["title"].lower()
                or token in incident.get("change_note", "").lower()
                or token in [system.lower() for system in incident.get("systems", [])]
                for token in tokens
            )
        ]
        return {"services": services or payload["services"][:2], "incidents": incidents}

    def get_policy(self, issue_type: str) -> dict[str, Any]:
        payload = json.loads((self.data_dir / "policies" / "rules.json").read_text(encoding="utf-8"))
        return payload.get(issue_type, payload["default"])

    def _search_markdown(self, directory: Path, query: str, limit: int) -> list[dict[str, str]]:
        tokens = [token for token in query.lower().split() if token]
        scored: list[tuple[int, dict[str, str]]] = []
        for file_path in sorted(directory.glob("*.md")):
            text = file_path.read_text(encoding="utf-8")
            lowered = text.lower()
            score = sum(lowered.count(token) for token in tokens)
            if score == 0:
                continue
            snippet = self._first_relevant_snippet(text, tokens)
            scored.append(
                (
                    score,
                    {
                        "source": file_path.name,
                        "title": text.splitlines()[0].lstrip("# ").strip(),
                        "snippet": snippet,
                    },
                )
            )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:limit]]

    @staticmethod
    def _first_relevant_snippet(text: str, tokens: list[str]) -> str:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for line in lines:
            lowered = line.lower()
            if any(token in lowered for token in tokens):
                return line[:220]
        return lines[1][:220] if len(lines) > 1 else lines[0][:220]
