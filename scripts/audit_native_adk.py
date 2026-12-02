"""Audit root agent.py packages without inference or network/container access.

Import failures are reported, not treated as passes. This checks root types and
native graph validation, not model access, business correctness or every branch.
"""
import contextlib
import io
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch
import warnings

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from google.adk.cli.utils.agent_loader import AgentLoader
from custom_web_app.native_runtime import require_pinned_adk, validate_native_root


def audit():
    installed = require_pinned_adk()
    loader = AgentLoader(str(PROJECT))
    results = []
    names = sorted(path.parent.name for path in PROJECT.glob("*/agent.py"))
    for name in names:
        try:
            # Importing old examples can initialize Docker/MCP clients. Deny
            # outbound connections during this audit rather than using tools.
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with patch.object(socket.socket, "connect", side_effect=RuntimeError("Network disabled during import audit")), patch.object(socket.socket, "connect_ex", side_effect=RuntimeError("Network disabled during import audit")):
                    loaded = loader.load_agent(name)
                    root = validate_native_root(loaded)
            results.append({"agent": name, "status": "native_root_verified", "type": type(root).__name__,
                            "class_module": type(root).__module__, "graph_validated": getattr(root, "graph", None) is not None})
        except Exception as exc:
            # Do not echo arbitrary constructor errors: they may contain keys.
            results.append({"agent": name, "status": "not_verified", "error_type": type(exc).__name__})
    return {"adk_version": installed, "root_packages": len(names),
            "verified": sum(item["status"] == "native_root_verified" for item in results),
            "not_verified": sum(item["status"] != "native_root_verified" for item in results),
            "live_inference_tested": False, "network_during_import": "blocked",
            "scope": "Root object type and native graph validation only. Application mapping/policy code can still exist inside FunctionNodes.",
            "results": results}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
