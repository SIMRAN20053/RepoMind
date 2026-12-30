"""Repository file traversal, language detection, filtering, and secret-safe extraction."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from backend.core.config import Settings, get_settings
from backend.models.schemas import SourceFile
from backend.utils.security import SecretFinding, SecretRedactor, is_safe_path

logger = logging.getLogger(__name__)

IGNORED_DIRS: Set[str] = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "venv",
    ".venv",
    "env",
    ".env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "out",
    "target",
    "vendor",
    "coverage",
    "htmlcov",
    ".idea",
    ".vscode",
    ".gradle",
    "bin",
    "obj",
    "eggs",
    ".eggs",
    "site-packages",
    "bower_components",
    ".terraform",
}

BINARY_EXTENSIONS: Set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp", ".tiff",
    ".mp3", ".mp4", ".avi", ".mov", ".mkv", ".wav", ".flac", ".ogg",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".egg",
    ".exe", ".dll", ".so", ".dylib", ".class", ".pyc", ".pyo", ".pyd", ".o", ".a",
    ".bin", ".dat", ".db", ".sqlite", ".sqlite3", ".pkl", ".pickle", ".npy", ".npz",
    ".pt", ".pth", ".onnx", ".h5", ".parquet", ".feather",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".lock",
}

IGNORED_FILENAMES: Set[str] = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
    ".ds_store",
    "thumbs.db",
}

EXTENSION_TO_LANGUAGE: Dict[str, str] = {
    ".py": "Python",
    ".pyw": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".mts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".scala": "Scala",
    ".r": "R",
    ".sql": "SQL",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "SASS",
    ".less": "LESS",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".ini": "INI",
    ".cfg": "INI",
    ".conf": "Config",
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".rst": "reStructuredText",
    ".txt": "Text",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".bat": "Batch",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".tf": "Terraform",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".proto": "Protobuf",
}

SPECIAL_FILENAMES: Dict[str, str] = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "procfile": "Procfile",
    "vagrantfile": "Ruby",
    "gemfile": "Ruby",
    "rakefile": "Ruby",
    "cmakelists.txt": "CMake",
}

CONFIG_FILENAMES: Set[str] = {
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "requirements-dev.txt",
    "pipfile",
    "package.json",
    "tsconfig.json",
    "vite.config.js",
    "vite.config.ts",
    "next.config.js",
    "next.config.mjs",
    "next.config.ts",
    "webpack.config.js",
    "tailwind.config.js",
    "tailwind.config.ts",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
    "cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "composer.json",
    "gemfile",
    ".env.example",
    "alembic.ini",
    "pytest.ini",
    "makefile",
}

ENTRY_POINT_NAMES: Set[str] = {
    "main.py",
    "app.py",
    "server.py",
    "run.py",
    "cli.py",
    "manage.py",
    "wsgi.py",
    "asgi.py",
    "__main__.py",
    "index.js",
    "index.ts",
    "index.tsx",
    "index.jsx",
    "main.js",
    "main.ts",
    "main.tsx",
    "server.js",
    "server.ts",
    "app.js",
    "app.ts",
    "main.go",
    "main.rs",
    "lib.rs",
    "program.cs",
    "application.java",
}


@dataclass
class ProcessedRepository:
    """Output of RepositoryFileProcessor."""

    files: List[SourceFile] = field(default_factory=list)
    total_files_scanned: int = 0
    skipped_files: int = 0
    secret_findings: List[SecretFinding] = field(default_factory=list)


class RepositoryFileProcessor:
    """Walks a cloned repository, filters irrelevant files, and extracts redacted text."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        redactor: Optional[SecretRedactor] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._redactor = redactor or SecretRedactor()

    def process(self, repo_path: Path) -> ProcessedRepository:
        """Traverse `repo_path` and extract relevant, size-bounded source files."""
        result = ProcessedRepository()
        resolved_root = repo_path.resolve()
        max_bytes = self._settings.max_file_size_bytes
        max_files = self._settings.max_files_analyzed

        for current_root, dirs, filenames in os.walk(resolved_root, followlinks=False):
            # Filter ignored directories in-place so os.walk never descends into them
            dirs[:] = sorted(
                d for d in dirs if d.lower() not in IGNORED_DIRS and not d.endswith(".egg-info")
            )
            filenames.sort()

            for filename in filenames:
                result.total_files_scanned += 1
                file_path = Path(current_root) / filename

                if not is_safe_path(resolved_root, file_path):
                    result.skipped_files += 1
                    continue

                if file_path.is_symlink():
                    result.skipped_files += 1
                    continue

                lower_name = filename.lower()
                if lower_name in IGNORED_FILENAMES or lower_name.startswith(".env") and lower_name != ".env.example":
                    result.skipped_files += 1
                    continue

                ext = file_path.suffix.lower()
                if ext in BINARY_EXTENSIONS or lower_name.endswith(".min.js") or lower_name.endswith(".min.css"):
                    result.skipped_files += 1
                    continue

                language = self.detect_language(filename, ext)
                if language is None:
                    result.skipped_files += 1
                    continue

                try:
                    size_bytes = file_path.stat().st_size
                except OSError:
                    result.skipped_files += 1
                    continue

                if size_bytes == 0 or size_bytes > max_bytes:
                    result.skipped_files += 1
                    continue

                if len(result.files) >= max_files:
                    result.skipped_files += 1
                    continue

                content = self._read_text_if_valid(file_path)
                if content is None:
                    result.skipped_files += 1
                    continue

                rel_path = file_path.relative_to(resolved_root).as_posix()

                # Scan for potential secrets BEFORE redaction (storing metadata only)
                findings = self._redactor.scan_text(content, rel_path)
                if findings:
                    result.secret_findings.extend(findings)

                redacted_content = self._redactor.redact(content)
                line_count = len(redacted_content.splitlines())

                is_readme = lower_name.startswith("readme")
                is_config = lower_name in CONFIG_FILENAMES or lower_name.startswith("requirements")
                is_entry = self._is_entry_point(rel_path, lower_name)

                result.files.append(
                    SourceFile(
                        path=rel_path,
                        extension=ext or lower_name,
                        language=language,
                        size_bytes=size_bytes,
                        line_count=line_count,
                        content=redacted_content,
                        is_entry_point=is_entry,
                        is_config=is_config,
                        is_readme=is_readme,
                    )
                )

        logger.info(
            "Processed repository: %d scanned, %d extracted, %d skipped, %d secret patterns flagged",
            result.total_files_scanned,
            len(result.files),
            result.skipped_files,
            len(result.secret_findings),
        )
        return result

    @staticmethod
    def detect_language(filename: str, ext: str) -> Optional[str]:
        """Return language name if supported/relevant, else None."""
        lower_name = filename.lower()
        if lower_name in SPECIAL_FILENAMES:
            return SPECIAL_FILENAMES[lower_name]
        if lower_name == ".env.example":
            return "Config"
        if lower_name.startswith("readme"):
            return "Markdown"
        return EXTENSION_TO_LANGUAGE.get(ext)

    @staticmethod
    def _is_entry_point(rel_path: str, lower_name: str) -> bool:
        depth = rel_path.count("/")
        if lower_name in ENTRY_POINT_NAMES and depth <= 2:
            return True
        if rel_path.lower().endswith(("backend/main.py", "src/main.py", "src/index.ts", "src/index.js", "src/app.tsx")):
            return True
        return False

    @staticmethod
    def _read_text_if_valid(file_path: Path) -> Optional[str]:
        """Read file as UTF-8 text, skipping files containing null bytes (binaries)."""
        try:
            raw = file_path.read_bytes()
        except OSError:
            return None

        if b"\x00" in raw[:8192]:
            return None

        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return raw.decode("latin-1")
            except UnicodeDecodeError:
                return None
