"""
dj_payments_rest.razorpay_gateway.schemas.base
==============================================

Schema definitions for Razorpay API responses and requests.
"""

from pydantic import BaseModel, ConfigDict


class RazorpayBaseSchema(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
