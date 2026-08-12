"""Serialize ADK Pydantic model fields for API responses."""

from __future__ import annotations

from typing import Any

from google.adk import Agent
from google.adk import Event
from google.adk import Workflow
from pydantic import BaseModel
from pydantic.fields import FieldInfo

ADK_MODELS: dict[str, type[BaseModel]] = {
    "agent": Agent,
    "workflow": Workflow,
    "event": Event,
}


def _serialize_default(value: Any) -> Any:
  if value is ...:
    return None
  if isinstance(value, (str, int, float, bool)) or value is None:
    return value
  return repr(value)


def serialize_field_info(name: str, field: FieldInfo) -> dict[str, Any]:
  """Convert a Pydantic FieldInfo into a JSON-serializable dict."""
  info: dict[str, Any] = {
      "name": name,
      "annotation": str(field.annotation),
      "required": field.is_required(),
  }

  if field.description:
    info["description"] = field.description

  default = field.get_default(call_default_factory=False)
  if default is not ...:
    info["default"] = _serialize_default(default)

  if field.default_factory is not None:
    info["default_factory"] = repr(field.default_factory)

  for attr in ("exclude", "init", "frozen", "alias"):
    value = getattr(field, attr, None)
    if value:
      info[attr] = value

  return info


def serialize_model_fields(model: type[BaseModel]) -> dict[str, dict[str, Any]]:
  return {
      name: serialize_field_info(name, field)
      for name, field in model.model_fields.items()
  }


def get_model_fields(model_name: str) -> dict[str, dict[str, Any]]:
  key = model_name.lower()
  if key not in ADK_MODELS:
    raise KeyError(model_name)
  return serialize_model_fields(ADK_MODELS[key])


def get_all_model_fields() -> dict[str, dict[str, dict[str, Any]]]:
  return {name: serialize_model_fields(model) for name, model in ADK_MODELS.items()}
