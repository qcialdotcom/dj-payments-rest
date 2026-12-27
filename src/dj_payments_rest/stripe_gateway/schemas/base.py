"""
dj_payments_rest.stripe_gateway.schemas.base
============================================

Schema definitions for Stripe API responses and requests.
"""

from pydantic import BaseModel, ConfigDict


class StripeBaseSchema(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
