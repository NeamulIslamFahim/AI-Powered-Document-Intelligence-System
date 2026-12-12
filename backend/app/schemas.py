from decimal import Decimal

from pydantic import BaseModel, Field


class LineItemCorrection(BaseModel):
    description: str | None = None
    product_code: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    discount: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None


class Correction(BaseModel):
    field_name: str
    corrected_value: str | float | int | list[LineItemCorrection] | None
    reason: str = Field(min_length=1, max_length=1000)
