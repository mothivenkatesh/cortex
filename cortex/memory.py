"""File-based conversation and workflow run state persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cortex.config import Settings
from cortex.types import Message, WorkflowRun


class Memory:
    """Manages conversation history and workflow run state on disk."""

    def __init__(self, settings: Settings) -> None:
        self.memory_dir = settings.state_dir / "memory"
        self.runs_dir = settings.state_dir / "runs"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, list[dict]] = {}

    # --- Conversation History ---

    def _session_path(self, session_id: str) -> Path:
        return self.memory_dir / f"{session_id}.json"

    def load_messages(self, session_id: str) -> list[dict]:
        if session_id in self._sessions:
            return self._sessions[session_id]
        path = self._session_path(session_id)
        if path.exists():
            data = json.loads(path.read_text())
            self._sessions[session_id] = data
            return data
        self._sessions[session_id] = []
        return []

    def add_message(self, session_id: str, message: Message) -> None:
        msgs = self.load_messages(session_id)
        msgs.append(message.model_dump(mode="json"))
        self._sessions[session_id] = msgs
        self._session_path(session_id).write_text(json.dumps(msgs, default=str, indent=2))

    def add_raw_message(self, session_id: str, role: str, content: Any) -> None:
        self.add_message(session_id, Message(role=role, content=content))

    def get_anthropic_messages(self, session_id: str) -> list[dict]:
        """Return messages in Anthropic SDK format (role + content only)."""
        msgs = self.load_messages(session_id)
        result = []
        for m in msgs:
            result.append({"role": m["role"], "content": m["content"]})
        return result

    # --- Workflow Run State ---

    def _run_path(self, run_id: str) -> Path:
        return self.runs_dir / f"{run_id}.json"

    def save_run(self, run: WorkflowRun) -> None:
        self._run_path(run.run_id).write_text(run.model_dump_json(indent=2))

    def load_run(self, run_id: str) -> WorkflowRun | None:
        path = self._run_path(run_id)
        if not path.exists():
            return None
        return WorkflowRun.model_validate_json(path.read_text())

    def list_runs(self, workflow_name=None):
        runs = []
        for path in self.runs_dir.glob("*.json"):
            data = json.loads(path.read_text())
            if workflow_name and data.get("workflow_name") != workflow_name:
                continue
            runs.append({
                "run_id": data["run_id"],
                "workflow_name": data["workflow_name"],
                "status": data["status"],
                "created_at": data["created_at"],
            })
        return sorted(runs, key=lambda r: r["created_at"], reverse=True)
