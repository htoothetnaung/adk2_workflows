from .config import VerificationConfig
from .workflow import build_workflow

root_agent = build_workflow(VerificationConfig())
