"""Unified provider-selectable classifier demo; browser Apply overrides config per run."""
from classifier_builder.core import ClassifierConfig, build_chain

root_agent = build_chain(ClassifierConfig())
