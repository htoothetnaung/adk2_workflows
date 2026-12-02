from classifier_builder.core import make_classifier
from presentation_workflows.config import default_config
from presentation_workflows.efficiency import build_workflow

config = default_config("efficiency")
root_agent = build_workflow(config, make_classifier(config.classifier_config()))
