"""Shared SQLite session service used by the custom web app."""

from __future__ import annotations

import os
from pathlib import Path

from google.adk.sessions.sqlite_session_service import SqliteSessionService

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SESSION_DB = PROJECT_ROOT / ".adk" / "sessions.db"

_session_service: SqliteSessionService | None = None


def session_db_path() -> Path:
  raw = os.environ.get("ADK_SESSION_DB", str(DEFAULT_SESSION_DB))
  path = Path(raw).expanduser()
  if not path.is_absolute():
    path = PROJECT_ROOT / path
  return path.resolve()


def sqlite_session_uri(path: Path | None = None) -> str:
  """Return a sqlite:// URI that SqliteSessionService accepts as an absolute path.

  ``sqlite:////abs/path.db`` (four slashes) is required for an absolute file.
  """
  db_path = path or session_db_path()
  db_path.parent.mkdir(parents=True, exist_ok=True)
  return f"sqlite:///{db_path}"


def get_sqlite_session_service() -> SqliteSessionService:
  """Return a process-wide SqliteSessionService pointing at the session db."""
  global _session_service
  if _session_service is None:
    db_path = session_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _session_service = SqliteSessionService(db_path=str(db_path))
  return _session_service
