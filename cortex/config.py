"""Settings loaded from environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Core
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-20250514"
    claude_max_tokens: int = 4096

    # Google APIs
    google_places_key: str = ""
    google_cse_key: str = ""
    google_cse_cx: str = ""
    google_sheets_credentials_path: str = ""

    # Paths (auto-resolved relative to project root)
    project_root: Path = Path(__file__).resolve().parent.parent
    workflows_dir: Path = Path("")
    tools_dir: Path = Path("")
    knowledge_dir: Path = Path("")
    state_dir: Path = Path("")

    # Server
    server_host: str = "0.0.0.0"
    server_port: int = 8000

    # Agent
    max_agent_turns: int = 10
    max_retries: int = 3
    retry_delay_seconds: float = 2.0

    model_config = {
        "env_prefix": "CORTEX_",
        "env_file": ".env",
        "extra": "ignore",
    }

    def model_post_init(self, __context: object) -> None:
        if not self.workflows_dir.is_absolute() or str(self.workflows_dir) == ".":
            self.workflows_dir = self.project_root / "workflows"
        if not self.tools_dir.is_absolute() or str(self.tools_dir) == ".":
            self.tools_dir = self.project_root / "tools"
        if not self.knowledge_dir.is_absolute() or str(self.knowledge_dir) == ".":
            self.knowledge_dir = self.project_root / "knowledge"
        if not self.state_dir.is_absolute() or str(self.state_dir) == ".":
            self.state_dir = self.project_root / "state"


def get_settings() -> Settings:
    return Settings()
