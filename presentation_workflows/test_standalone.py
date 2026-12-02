"""Verify that each extracted demo really runs outside the research package."""

import ast
import shutil
import subprocess
import sys
import textwrap
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from .workflows import build_workflow

MODULES = (
    "opinionated",
    "efficiency",
    "uncertainty",
    "evidence",
    "verification",
    "regression",
    "customer_tone_score",
    "capability_dispatch",
)


def test_presentation_package_keeps_all_imports_at_the_file_top():
    """Keep the dependency list visible above constants, classes and functions."""
    for path in Path(__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        top_imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        all_imports = [
            node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        assert len(all_imports) == len(top_imports), f"Nested import in {path.name}"
        after_import_block = False
        for index, node in enumerate(tree.body):
            if index == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                continue
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                assert not after_import_block, f"Import below code in {path.name}:{node.lineno}"
            else:
                after_import_block = True


@pytest.mark.parametrize("pattern", MODULES)
def test_canvas_selector_delegates_to_the_independent_builder(pattern, monkeypatch):
    """Prevent a second master-file implementation diverging from the demos."""
    module = import_module(f"presentation_workflows.{pattern}")
    config = SimpleNamespace(pattern=pattern)
    classifier, worker, expected = object(), object(), object()
    calls = []

    def record_build(actual_config, actual_classifier, *, agent_model):
        calls.append((actual_config, actual_classifier, agent_model))
        return expected

    monkeypatch.setattr(module, "build_workflow", record_build)
    assert build_workflow(config, classifier, agent_model=worker) is expected
    assert calls == [(config, classifier, worker)]


def test_copied_workflows_run_without_the_repository(tmp_path):
    """Exercise native ADK in isolated Python with every research import blocked.

    Only tests inject provider answers. Each copied file must construct and run
    its own graph, session service and Runner without a master/service/catalog.
    """
    for name in MODULES:
        shutil.copy2(Path(__file__).with_name(f"{name}.py"), tmp_path / f"{name}.py")
    script = textwrap.dedent(r"""
        import asyncio
        import importlib.abc
        from pathlib import Path
        import runpy
        import sys

        class BlockResearchImports(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split(".")[0] in {
                    "presentation_workflows", "classifier_builder", "custom_web_app",
                    "simple_decision_demo", "decision_provider_chain",
                    "decision_innovation_lab", "image_decision_demo",
                }:
                    raise ImportError(f"Standalone workflow tried a research import: {fullname}")

        sys.meta_path.insert(0, BlockResearchImports())
        from google.adk.labs.classifiers import (
            BaseClassifier, Binary, BinaryAnswer, Choice, ChoiceAnswer,
            ClassifierResponse, ScoreAnswer,
        )
        from google.adk.models.base_llm import BaseLlm
        from google.adk.models.llm_response import LlmResponse
        from google.genai import types

        class OfflineClassifier(BaseClassifier):
            model: str = "test-only"
            pattern: str

            async def classify(self, *, input, questions):
                selected = {
                    "operation_scope": "read_only", "capability": "transaction_lookup",
                    "transaction_ref": "TX-1042", "policy_topic": "none",
                    "product_code": "none", "view": "status",
                }
                answers = {}
                for key, question in questions.items():
                    if isinstance(question, Binary):
                        answers[key] = BinaryAnswer(probability=0.95)
                    elif isinstance(question, Choice):
                        label = selected[key] if self.pattern == "capability_dispatch" else {
                            "uncertainty": "ready", "verification": "supported",
                            "regression": "followed",
                        }[self.pattern]
                        answers[key] = ChoiceAnswer(choice=label, probabilities={
                            value: float(value == label) for value in question.criteria
                        })
                    else:
                        answers[key] = ScoreAnswer(score=0.0, probabilities={
                            index: float(index == 0) for index in range(len(question.criteria))
                        })
                return ClassifierResponse(answers=answers)

        class OfflineWorker(BaseLlm):
            model: str = "gemini-test-only"

            async def generate_content_async(self, llm_request, stream=False):
                yield LlmResponse(content=types.Content(role="model", parts=[
                    types.Part(text="Test-only standalone worker response.")
                ]))

        directory = Path(sys.argv[1])
        count = 0
        for path in sorted(directory.glob("*.py")):
            module = runpy.run_path(str(path))
            config = module["WorkflowConfig"]()
            assert config.pattern == path.stem
            classifier = OfflineClassifier(pattern=path.stem)
            report = asyncio.run(module["run_demo"](
                config, classifier=classifier, agent_model=OfflineWorker(),
            ))
            assert report["pattern"] == path.stem, report
            assert report["answer"], report
            assert report["synthetic_evidence"] is True
            if path.stem == "capability_dispatch":
                assert report["selected_capability"] == "transaction_lookup"
                assert report["work"]["tool_calls"] == 1
            # A copied file is also directly executable and exposes its own CLI.
            sys.argv = [str(path), "--help"]
            try:
                runpy.run_path(str(path), run_name="__main__")
            except SystemExit as exc:
                assert exc.code == 0
            else:
                raise AssertionError("--help did not exit through argparse")
            count += 1
        print(f"STANDALONE_WORKFLOWS_VERIFIED={count}")
    """)
    completed = subprocess.run(
        [sys.executable, "-I", "-c", script, str(tmp_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "STANDALONE_WORKFLOWS_VERIFIED=8" in completed.stdout
