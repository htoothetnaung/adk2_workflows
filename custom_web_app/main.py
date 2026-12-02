"""Run the ADK web server with custom model-field endpoints."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from google.adk.cli.fast_api import get_fast_api_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
if str(PROJECT_ROOT) not in sys.path:
  sys.path.insert(0, str(PROJECT_ROOT))

from custom_web_app.routes import register_routes
from custom_web_app.session_store import sqlite_session_uri

DEFAULT_AGENTS_DIR = os.environ.get("ADK_AGENTS_DIR", str(PROJECT_ROOT))
DEFAULT_HOST = os.environ.get("ADK_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("ADK_PORT", "8000"))


def create_app(*, agents_dir: str = DEFAULT_AGENTS_DIR, web: bool = True):
  from custom_web_app.native_runtime import require_pinned_adk
  require_pinned_adk()
  app = get_fast_api_app(
      agents_dir=agents_dir,
      web=web,
      session_service_uri=sqlite_session_uri(),
      auto_create_session=True,
      allow_origins=["*"],
  )
  register_routes(app)
  return app


def main() -> None:
  app = create_app()
  uvicorn.run(app, host=DEFAULT_HOST, port=DEFAULT_PORT)


if __name__ == "__main__":
  main()
