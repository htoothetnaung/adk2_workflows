"""Run the ADK web server with custom model-field endpoints."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn
from google.adk.cli.fast_api import get_fast_api_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
  sys.path.insert(0, str(PROJECT_ROOT))

from custom_web_app.routes import register_routes
DEFAULT_AGENTS_DIR = os.environ.get("ADK_AGENTS_DIR", str(PROJECT_ROOT))
DEFAULT_HOST = os.environ.get("ADK_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("ADK_PORT", "8000"))


def create_app(*, agents_dir: str = DEFAULT_AGENTS_DIR, web: bool = True):
  app = get_fast_api_app(agents_dir=agents_dir, web=web)
  register_routes(app)
  return app


def main() -> None:
  app = create_app()
  uvicorn.run(app, host=DEFAULT_HOST, port=DEFAULT_PORT)


if __name__ == "__main__":
  main()
