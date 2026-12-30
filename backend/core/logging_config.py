"""Structured logging configuration with automatic secret redaction."""

from __future__ import annotations

import logging
import sys

from backend.utils.security import SecretRedactor


class _SecretRedactingFilter(logging.Filter):
    """Logging filter that strips sensitive tokens and keys from log output."""

    def __init__(self, redactor: SecretRedactor | None = None) -> None:
        super().__init__()
        self._redactor = redactor or SecretRedactor()

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redactor.redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redactor.redact(a) if isinstance(a, str) else a
                    for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: self._redactor.redact(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def setup_logging(level: str = "INFO") -> None:
    """Configure application logging once with redaction enabled."""
    log_level = getattr(logging, level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    if not any(isinstance(h, logging.StreamHandler) for h in root_logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        handler.addFilter(_SecretRedactingFilter())
        root_logger.addHandler(handler)
    else:
        for handler in root_logger.handlers:
            if not any(isinstance(f, _SecretRedactingFilter) for f in handler.filters):
                handler.addFilter(_SecretRedactingFilter())

    # Reduce noise from verbose third-party loggers
    for noisy in ("httpx", "httpcore", "chromadb", "urllib3", "git"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
