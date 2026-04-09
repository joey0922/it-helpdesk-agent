from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


class CliSkillRunner:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def run(self, command: str, **kwargs: str) -> dict[str, Any]:
        args = [sys.executable, "-m", "app.skills.cli", command]
        for key, value in kwargs.items():
            if value:
                args.extend([f"--{key.replace('_', '-')}", value])
        completed = subprocess.run(
            args,
            cwd=self.project_root,
            text=True,
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            return {
                "tool": command,
                "ok": False,
                "error": completed.stderr.strip() or completed.stdout.strip() or "CLI skill failed",
            }
        return {
            "tool": command,
            "ok": True,
            "output": json.loads(completed.stdout),
        }
