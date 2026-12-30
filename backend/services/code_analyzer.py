"""Deterministic static code analyzer using Python AST and manifest parsing."""

from __future__ import annotations

import ast
import json
import logging
import re
import tomllib
from collections import Counter, defaultdict
from typing import Dict, List, Set

from backend.models.schemas import (
    APIEndpointInfo,
    CodeAnalysisResult,
    DependencyInfo,
    DirectoryStat,
    PythonSymbolInfo,
    RepositoryStats,
    SourceFile,
)
from backend.services.repository_processor import ProcessedRepository

logger = logging.getLogger(__name__)

_NON_CODE_LANGUAGES: Set[str] = {"Markdown", "Text", "reStructuredText", "JSON", "YAML", "TOML", "INI", "Config", "XML"}

_FRAMEWORK_SIGNATURES: Dict[str, str] = {
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "streamlit": "Streamlit",
    "starlette": "Starlette",
    "sqlalchemy": "SQLAlchemy",
    "pydantic": "Pydantic",
    "langchain": "LangChain",
    "langchain-core": "LangChain",
    "langchain-google-genai": "LangChain",
    "langchain-huggingface": "LangChain",
    "sentence-transformers": "Sentence Transformers",
    "google-genai": "Google Gemini",
    "chromadb": "ChromaDB",
    "openai": "OpenAI SDK",
    "anthropic": "Anthropic SDK",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scikit-learn": "scikit-learn",
    "torch": "PyTorch",
    "tensorflow": "TensorFlow",
    "celery": "Celery",
    "pytest": "Pytest",
    "plotly": "Plotly",
    "react": "React",
    "next": "Next.js",
    "vue": "Vue",
    "svelte": "Svelte",
    "angular": "Angular",
    "@angular/core": "Angular",
    "express": "Express",
    "fastify": "Fastify",
    "nestjs": "NestJS",
    "@nestjs/core": "NestJS",
    "tailwindcss": "Tailwind CSS",
    "prisma": "Prisma",
    "mongoose": "Mongoose",
    "redis": "Redis",
    "psycopg2": "PostgreSQL",
    "asyncpg": "PostgreSQL",
    "pymongo": "MongoDB",
    "gin": "Gin",
    "echo": "Echo",
    "actix-web": "Actix Web",
    "axum": "Axum",
    "spring-boot": "Spring Boot",
}

_JS_ROUTE_PATTERN = re.compile(
    r"""\b(?:app|router|server)\.(get|post|put|patch|delete|options|all)\s*\(\s*["'`]([^"'`]+)["'`]""",
    re.IGNORECASE,
)

_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "api_route", "route"}


class CodeAnalyzer:
    """Produces deterministic structure, AST, dependency, route, and statistics analysis."""

    def analyze(self, processed: ProcessedRepository) -> CodeAnalysisResult:
        files = processed.files
        file_paths = [f.path for f in files]

        directory_tree = self.build_directory_tree(file_paths)
        entry_points = [f.path for f in files if f.is_entry_point]
        config_files = [f.path for f in files if f.is_config]

        python_symbols: List[PythonSymbolInfo] = []
        imports_by_file: Dict[str, List[str]] = {}
        api_endpoints: List[APIEndpointInfo] = []
        dependencies: List[DependencyInfo] = []

        for sf in files:
            if sf.language == "Python":
                syms, imps, routes = self._analyze_python_file(sf)
                python_symbols.extend(syms)
                if imps:
                    imports_by_file[sf.path] = imps
                api_endpoints.extend(routes)
            elif sf.language in {"JavaScript", "TypeScript"}:
                api_endpoints.extend(self._extract_js_routes(sf))

            dependencies.extend(self._parse_dependencies(sf))

        frameworks = self._detect_frameworks(dependencies, imports_by_file, api_endpoints)
        readme_excerpt = self._extract_readme(files)

        secret_warnings = [
            {
                "pattern_name": f.pattern_name,
                "file_path": f.file_path,
                "line_number": f.line_number,
            }
            for f in processed.secret_findings
        ]

        stats = self._compute_stats(
            processed=processed,
            frameworks=frameworks,
            entry_points=entry_points,
            config_files=config_files,
        )

        return CodeAnalysisResult(
            directory_tree=directory_tree,
            file_paths=file_paths,
            entry_points=entry_points,
            config_files=config_files,
            frameworks_detected=frameworks,
            dependencies=dependencies,
            python_symbols=python_symbols,
            api_endpoints=api_endpoints,
            imports_by_file=imports_by_file,
            readme_excerpt=readme_excerpt,
            secret_warnings=secret_warnings,
            stats=stats,
        )

    @staticmethod
    def build_directory_tree(paths: List[str], max_lines: int = 200) -> str:
        """Render an indented directory tree string from POSIX file paths."""
        if not paths:
            return "(empty repository)"

        tree: Dict[str, dict] = {}
        for rel in sorted(paths):
            node = tree
            for part in rel.split("/"):
                node = node.setdefault(part, {})

        lines: List[str] = []

        def _render(node: Dict[str, dict], prefix: str = "") -> None:
            entries = sorted(node.items(), key=lambda kv: (len(kv[1]) == 0, kv[0].lower()))
            for idx, (name, children) in enumerate(entries):
                if len(lines) >= max_lines:
                    return
                is_last = idx == len(entries) - 1
                connector = "└── " if is_last else "├── "
                suffix = "/" if children else ""
                lines.append(f"{prefix}{connector}{name}{suffix}")
                if children:
                    extension = "    " if is_last else "│   "
                    _render(children, prefix + extension)

        _render(tree)
        if len(lines) >= max_lines:
            lines.append("... (tree truncated)")
        return "\n".join(lines)

    def _analyze_python_file(
        self, sf: SourceFile
    ) -> tuple[List[PythonSymbolInfo], List[str], List[APIEndpointInfo]]:
        symbols: List[PythonSymbolInfo] = []
        imports: List[str] = []
        routes: List[APIEndpointInfo] = []

        try:
            tree = ast.parse(sf.content, filename=sf.path)
        except SyntaxError:
            logger.debug("Skipping AST parse due to SyntaxError in %s", sf.path)
            return symbols, imports, routes

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module.split(".")[0])

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    item.name
                    for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                symbols.append(
                    PythonSymbolInfo(
                        name=node.name,
                        kind="class",
                        file_path=sf.path,
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                        docstring=self._short_doc(ast.get_docstring(node)),
                        methods=methods[:25],
                    )
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
                symbols.append(
                    PythonSymbolInfo(
                        name=node.name,
                        kind=kind,
                        file_path=sf.path,
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                        docstring=self._short_doc(ast.get_docstring(node)),
                    )
                )
                routes.extend(self._extract_python_routes(node, sf.path))

        # Deduplicate imports preserving order
        seen_imps: Set[str] = set()
        unique_imports: List[str] = []
        for imp in imports:
            if imp not in seen_imps:
                seen_imps.add(imp)
                unique_imports.append(imp)

        return symbols, unique_imports, routes

    @staticmethod
    def _extract_python_routes(
        func_node: ast.FunctionDef | ast.AsyncFunctionDef,
        file_path: str,
    ) -> List[APIEndpointInfo]:
        routes: List[APIEndpointInfo] = []
        for dec in func_node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            if not isinstance(dec.func, ast.Attribute):
                continue
            attr = dec.func.attr.lower()
            if attr not in _HTTP_METHODS:
                continue
            if not dec.args:
                continue
            first_arg = dec.args[0]
            if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                route_path = first_arg.value
                method = "ROUTE" if attr in {"route", "api_route"} else attr.upper()
                framework = "Flask" if attr == "route" else "FastAPI/Starlette"
                routes.append(
                    APIEndpointInfo(
                        method=method,
                        path=route_path,
                        handler=func_node.name,
                        file_path=file_path,
                        line_number=dec.lineno,
                        framework=framework,
                    )
                )
        return routes

    @staticmethod
    def _extract_js_routes(sf: SourceFile) -> List[APIEndpointInfo]:
        routes: List[APIEndpointInfo] = []
        for match in _JS_ROUTE_PATTERN.finditer(sf.content):
            line_no = sf.content[: match.start()].count("\n") + 1
            routes.append(
                APIEndpointInfo(
                    method=match.group(1).upper(),
                    path=match.group(2),
                    handler=None,
                    file_path=sf.path,
                    line_number=line_no,
                    framework="Express/Node",
                )
            )
        return routes

    def _parse_dependencies(self, sf: SourceFile) -> List[DependencyInfo]:
        lower_name = sf.path.rsplit("/", 1)[-1].lower()
        deps: List[DependencyInfo] = []

        if lower_name.startswith("requirements") and lower_name.endswith(".txt"):
            for raw_line in sf.content.splitlines():
                line = raw_line.split("#", 1)[0].strip()
                if not line or line.startswith("-"):
                    continue
                m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*([<>=!~]+.*)?$", line)
                if m:
                    deps.append(
                        DependencyInfo(
                            name=m.group(1),
                            version=(m.group(2) or "").strip() or None,
                            source_file=sf.path,
                            ecosystem="python",
                        )
                    )
        elif lower_name == "pyproject.toml":
            try:
                data = tomllib.loads(sf.content)
                proj_deps = data.get("project", {}).get("dependencies", []) or []
                for spec in proj_deps:
                    m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?\s*([<>=!~]+.*)?$", str(spec).strip())
                    if m:
                        deps.append(
                            DependencyInfo(
                                name=m.group(1),
                                version=(m.group(2) or "").strip() or None,
                                source_file=sf.path,
                                ecosystem="python",
                            )
                        )
                poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies", {}) or {}
                for pkg, ver in poetry_deps.items():
                    if pkg.lower() == "python":
                        continue
                    version_str = ver if isinstance(ver, str) else None
                    deps.append(
                        DependencyInfo(
                            name=pkg,
                            version=version_str,
                            source_file=sf.path,
                            ecosystem="python",
                        )
                    )
            except Exception:
                logger.debug("Failed to parse pyproject.toml at %s", sf.path)
        elif lower_name == "package.json":
            try:
                data = json.loads(sf.content)
                for section in ("dependencies", "devDependencies"):
                    block = data.get(section)
                    if isinstance(block, dict):
                        for pkg, ver in block.items():
                            deps.append(
                                DependencyInfo(
                                    name=str(pkg),
                                    version=str(ver) if ver else None,
                                    source_file=sf.path,
                                    ecosystem="node",
                                )
                            )
            except json.JSONDecodeError:
                logger.debug("Failed to parse package.json at %s", sf.path)
        elif lower_name == "go.mod":
            for raw_line in sf.content.splitlines():
                line = raw_line.strip()
                m = re.match(r"^([\w.\-/]+)\s+(v[\d.]+.*)$", line)
                if m:
                    deps.append(
                        DependencyInfo(
                            name=m.group(1),
                            version=m.group(2),
                            source_file=sf.path,
                            ecosystem="go",
                        )
                    )
        elif lower_name == "cargo.toml":
            try:
                data = tomllib.loads(sf.content)
                for pkg, ver in (data.get("dependencies") or {}).items():
                    version_str = ver if isinstance(ver, str) else (ver.get("version") if isinstance(ver, dict) else None)
                    deps.append(
                        DependencyInfo(
                            name=pkg,
                            version=version_str,
                            source_file=sf.path,
                            ecosystem="rust",
                        )
                    )
            except Exception:
                logger.debug("Failed to parse Cargo.toml at %s", sf.path)

        return deps

    @staticmethod
    def _detect_frameworks(
        deps: List[DependencyInfo],
        imports_by_file: Dict[str, List[str]],
        routes: List[APIEndpointInfo],
    ) -> List[str]:
        found: Set[str] = set()
        for dep in deps:
            key = dep.name.lower()
            if key in _FRAMEWORK_SIGNATURES:
                found.add(_FRAMEWORK_SIGNATURES[key])
            elif "spring-boot" in key:
                found.add("Spring Boot")
        for imps in imports_by_file.values():
            for imp in imps:
                key = imp.lower()
                if key in _FRAMEWORK_SIGNATURES:
                    found.add(_FRAMEWORK_SIGNATURES[key])
        for r in routes:
            if r.framework == "Flask":
                found.add("Flask")
            elif r.framework == "Express/Node":
                found.add("Express")
        return sorted(found)

    @staticmethod
    def _extract_readme(files: List[SourceFile], max_chars: int = 4000) -> str:
        candidates = [f for f in files if f.is_readme]
        if not candidates:
            return ""
        # Prefer top-level README
        candidates.sort(key=lambda f: (f.path.count("/"), len(f.path)))
        return candidates[0].content[:max_chars].strip()

    @staticmethod
    def _compute_stats(
        processed: ProcessedRepository,
        frameworks: List[str],
        entry_points: List[str],
        config_files: List[str],
    ) -> RepositoryStats:
        lang_counts: Counter[str] = Counter()
        lang_lines: Counter[str] = Counter()
        ext_counts: Counter[str] = Counter()
        dir_agg: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0])  # files, lines, bytes

        total_lines = 0
        total_bytes = 0

        for sf in processed.files:
            lang_counts[sf.language] += 1
            lang_lines[sf.language] += sf.line_count
            ext_counts[sf.extension] += 1
            total_lines += sf.line_count
            total_bytes += sf.size_bytes

            top_dir = sf.path.split("/", 1)[0] if "/" in sf.path else "(root)"
            dir_agg[top_dir][0] += 1
            dir_agg[top_dir][1] += sf.line_count
            dir_agg[top_dir][2] += sf.size_bytes

        # Pick primary programming language (prefer actual code languages over Markdown/JSON)
        code_lang_lines = {k: v for k, v in lang_lines.items() if k not in _NON_CODE_LANGUAGES}
        if code_lang_lines:
            primary_language = max(code_lang_lines.items(), key=lambda kv: kv[1])[0]
        elif lang_lines:
            primary_language = lang_lines.most_common(1)[0][0]
        else:
            primary_language = "Unknown"

        directory_stats = [
            DirectoryStat(
                directory=d,
                file_count=vals[0],
                total_lines=vals[1],
                total_bytes=vals[2],
            )
            for d, vals in sorted(dir_agg.items(), key=lambda kv: kv[1][0], reverse=True)
        ]

        return RepositoryStats(
            total_files_scanned=processed.total_files_scanned,
            total_files_analyzed=len(processed.files),
            skipped_files=processed.skipped_files,
            total_lines=total_lines,
            total_bytes=total_bytes,
            primary_language=primary_language,
            language_breakdown=dict(lang_counts.most_common()),
            language_lines=dict(lang_lines.most_common()),
            extension_breakdown=dict(ext_counts.most_common(20)),
            directory_stats=directory_stats,
            frameworks_detected=frameworks,
            entry_points=entry_points,
            config_files=config_files,
            secret_findings_count=len(processed.secret_findings),
        )

    @staticmethod
    def _short_doc(doc: str | None) -> str | None:
        if not doc:
            return None
        first_line = doc.strip().splitlines()[0].strip()
        return first_line[:200]
