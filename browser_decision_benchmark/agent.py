"""A loadable native graph. The runner supplies browser lifecycle resources."""
from .config import WorkflowConfig
from .workflow import build_workflow

root_agent = build_workflow(WorkflowConfig())
