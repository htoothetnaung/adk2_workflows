from classifier_builder.core import make_classifier
from presentation_workflows.config import default_config
from presentation_workflows.verification import build_workflow

config = default_config("verification")
root_agent = build_workflow(config, make_classifier(config.classifier_config()))
