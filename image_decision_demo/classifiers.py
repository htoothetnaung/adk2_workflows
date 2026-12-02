"""Image policy: OpenAI and Gemini only, irrespective of old experimental flags."""

from __future__ import annotations

from classifier_builder.core import make_classifier


def require_image_provider(config):
    if config.provider not in {"openai", "gemini"}:
        raise ValueError(
            "Jev images are disabled because they are dreamer-ready, not production-ready. Select OpenAI or Gemini for image inputs; Jev remains available for text/JSON."
        )


def make_image_classifier(config):
    require_image_provider(config)
    return make_classifier(config, images=True)
