"""Image upload validation and safe trace serialization for workflow 10."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import warnings
from typing import Any, Literal

from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from custom_web_app.chat_service import event_record

MAX_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 16_000_000


class ImageUpload(BaseModel):
    """Validated request shape for one PNG or JPEG image."""

    model_config = ConfigDict(extra="forbid")
    mime_type: Literal["image/png", "image/jpeg"]
    data_base64: str = Field(min_length=4, max_length=5_592_408)
    name: str = Field(default="uploaded-image", max_length=160)


def validate_image(upload: ImageUpload) -> types.Part:
    """Decode, validate, normalize and strip metadata from an uploaded image."""
    try:
        raw = base64.b64decode(upload.data_base64, validate=True)
        if len(raw) > MAX_BYTES:
            raise ValueError("Each image must be no larger than 4 MiB")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                expected_format = "PNG" if upload.mime_type == "image/png" else "JPEG"
                if image.format != expected_format:
                    raise ValueError("Image MIME type does not match its actual format")
                if image.width * image.height > MAX_PIXELS or max(image.size) > 4096:
                    raise ValueError("Use images at most 4096 pixels per side and 16 megapixels")
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Animated images are not supported")
                image.load()
                clean = ImageOps.exif_transpose(image).convert("RGB")
                output = io.BytesIO()
                clean.save(
                    output,
                    format=expected_format,
                    **({"quality": 95} if expected_format == "JPEG" else {}),
                )
                data = output.getvalue()
                if len(data) > MAX_BYTES:
                    raise ValueError("Decoded image is too large after safe normalization")
        return types.Part(inline_data=types.Blob(mime_type=upload.mime_type, data=data))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Invalid or unsupported image; upload a real PNG or JPEG") from exc


def image_parts(uploads: list[Any]) -> list[types.Part]:
    """Validate request uploads without requiring the other image demo's model."""
    if len(uploads) > 2:
        raise ValueError("Attach at most two images per run")
    validated = []
    for upload in uploads:
        if not isinstance(upload, ImageUpload):
            value = upload.model_dump() if hasattr(upload, "model_dump") else upload
            upload = ImageUpload.model_validate(value)
        validated.append(validate_image(upload))
    return validated


def content_with_images(value: Any, parts: list[types.Part]) -> types.Content:
    """Join the request text/JSON with the already validated original pixels."""
    if isinstance(value, types.Content):
        content_parts = list(value.parts or [])
    else:
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        content_parts = [types.Part(text=text)]
    for index, part in enumerate(parts):
        content_parts.extend((types.Part(text=f"Attached image {index + 1}:"), part))
    return types.Content(role="user", parts=content_parts)


def safe_value(value: Any) -> Any:
    """Summarize image-bearing values while omitting their bytes."""
    if isinstance(value, types.Content):
        return {"role": value.role, "parts": [safe_value(part) for part in value.parts or []]}
    if isinstance(value, types.Part):
        if value.inline_data:
            raw = value.inline_data.data or b""
            return {
                "image": {
                    "mime_type": value.inline_data.mime_type,
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "data": "[omitted]",
                }
            }
        return {"text": value.text} if value.text else {"part": "[omitted]"}
    if isinstance(value, bytes):
        return {"bytes": len(value), "data": "[omitted]"}
    if isinstance(value, dict):
        return {str(key): safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe_value(item) for item in value]
    return value


def safe_event_record(event) -> dict[str, Any]:
    """Serialize an ADK event after redacting binary image data."""
    actions = (
        event.actions.model_copy(update={"state_delta": safe_value(event.actions.state_delta)})
        if event.actions
        else None
    )
    safe_event = event.model_copy(update={"output": safe_value(event.output), "actions": actions})
    return event_record(safe_event)
