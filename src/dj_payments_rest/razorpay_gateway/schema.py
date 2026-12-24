"""
dj_payments_rest.razorpay_gateway.schema
========================================

Schema definitions for Razorpay API responses and requests.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RazorpayBaseSchema(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class RazorpayOrderSchema(RazorpayBaseSchema):
    id: str
    entity: str
    amount_in_minor_units: int = Field(validation_alias="amount")
    amount_paid_in_minor_units: int = Field(validation_alias="amount_paid")
    amount_due_in_minor_units: int = Field(validation_alias="amount_due")
    currency: str
    receipt: str | None = None
    offer_id: str | None = None
    status: str
    attempts: int
    notes: dict[str, str] = Field(default_factory=dict)
    created_at: int

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_empty_notes(cls, value: Any) -> Any:
        """Razorpay sends empty notes as [], so turn that (or null) into {}."""
        return {} if value in (None, []) else value


class RazorpayOrderResponseSchema(RazorpayBaseSchema):
    order_id: str
    amount_in_minor_units: int = Field(validation_alias="amount")
    currency: str


class RazorpayErrorDetailSchema(RazorpayBaseSchema):
    code: str
    description: str
    source: str
    step: str
    reason: str
    metadata: dict[str, Any]
    field: str | None = None


class RazorpayErrorSchema(RazorpayBaseSchema):
    error: RazorpayErrorDetailSchema
