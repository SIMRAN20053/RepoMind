"""Reusable loader for external prompt template files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from backend.core.config import get_settings


class PromptLoader:
    """Loads system prompts from the `backend/prompts` directory."""

    def __init__(self, prompts_dir: Path | None = None) -> None:
        self._prompts_dir = prompts_dir or get_settings().prompts_dir

    def load(self, name: str) -> str:
        """Load prompt text by stem name (e.g. 'repository_analyst')."""
        filename = name if name.endswith(".txt") else f"{name}.txt"
        path = self._prompts_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Prompt template not found: {path}")
        return path.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=1)
def get_prompt_loader() -> PromptLoader:
    return PromptLoader()
