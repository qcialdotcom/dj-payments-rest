"""
dj_payments_rest.razorpay_gateway.schemas.refund
================================================

Schema definitions for Razorpay API responses and requests.
"""

from typing import Any, Literal

from pydantic import Field, field_validator

from .base import RazorpayBaseSchema


class RazorpayRefundRequestSchema(RazorpayBaseSchema):
    payment_id: str
    amount_in_minor_unit: int = Field(serialization_alias="amount")
    currency: str
    speed: Literal["normal", "optimum"]
    receipt: str | None = None
    notes: dict[str, str] | None = None


class RazorpayRefundResponseSchema(RazorpayBaseSchema):
    id: str
    entity: str
    amount_in_minor_unit: int = Field(validation_alias="amount")
    base_amount_in_minor_unit: int = Field(validation_alias="base_amount")
    currency: str
    payment_id: str
    receipt: str | None = None
    batch_id: str | None = None
    status: str
    speed_processed: str
    speed_requested: str
    acquirer_data: dict[str, Any]
    notes: dict[str, str] = Field(default_factory=dict)
    created_at: int

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_empty_notes(cls, value: Any) -> Any:
        """Razorpay sends empty notes as [], so turn that (or null) into {}."""
        return {} if value in (None, []) else value
