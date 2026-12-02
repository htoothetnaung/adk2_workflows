"""ADK discovery entry point. The UI rebuilds this graph from validated config."""
from classifier_builder.core import make_classifier
from decision_innovation_lab.config import LabConfig
from decision_innovation_lab.workflows import build_workflow

config = LabConfig()
root_agent = build_workflow(config, make_classifier(config.classifier_config()))
