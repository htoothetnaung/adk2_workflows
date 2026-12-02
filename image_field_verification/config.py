from typing import Literal

from google.adk.labs.classifiers import Choice
from pydantic import BaseModel, ConfigDict, Field, model_validator

from classifier_builder.core import ClassifierConfig

FIELD_LABELS = {
    "invoice_number": "Invoice / reference number",
    "total_amount": "Final payable total",
    "currency": "Currency",
}


class InvoiceFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None = Field(default=None, max_length=160)
    total_amount: str | None = Field(default=None, max_length=160)
    currency: str | None = Field(default=None, max_length=160)


class VerificationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["openai", "gemini"] = "openai"
    model: str = Field(default="gpt-6-luna", min_length=1, max_length=120)
    candidate_source: Literal["agent", "supplied"] = "agent"
    supplied_fields: InvoiceFields = Field(default_factory=InvoiceFields)
    support_threshold: float = Field(default=0.85, ge=0.5, le=1)
    timeout_seconds: float = Field(default=120, ge=5, le=180)

    @model_validator(mode="after")
    def validate_provider(self):
        # Reuse the existing model/provider validation without accepting a
        # custom endpoint, executable mapping, or a Jev image opt-in.
        self.classifier_config()
        return self

    def classifier_config(self) -> ClassifierConfig:
        return ClassifierConfig(
            name="verify_extracted_image_fields",
            provider=self.provider,
            model=self.model,
            timeout_seconds=min(60, self.timeout_seconds),
            question=Choice(
                instructions="Does the supplied candidate match the visible field?",
                criteria={"supported": "Visible value matches", "review": "Needs review"},
            ),
        )
