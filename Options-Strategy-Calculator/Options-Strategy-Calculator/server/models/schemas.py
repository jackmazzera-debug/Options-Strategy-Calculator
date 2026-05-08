from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional
from datetime import date


class PositionInput(BaseModel):
    ticker: str
    shares: int = Field(..., gt=0)
    purchase_date: Optional[date] = None
    cost_basis: float = Field(..., ge=0)
    client_name: Optional[str] = None
    spot_price: Optional[float] = None
    dividend_yield: Optional[float] = None

    @field_validator('purchase_date', mode='before')
    @classmethod
    def parse_purchase_date(cls, v):
        if v is None or v == '' or v == 'None':
            return None
        return v

    @field_validator('spot_price')
    @classmethod
    def validate_spot_price(cls, v):
        if v is not None and v <= 0:
            raise ValueError('spot_price must be greater than 0')
        return v


class LegInput(BaseModel):
    option_type: Literal["call", "put"]
    side: Literal["long", "short"]
    strike: float = Field(..., gt=0)
    expiration: date
    contracts: int = Field(..., gt=0)
    premium: float = Field(..., ge=0)
    iv: float = Field(..., ge=0)


class SettingsInput(BaseModel):
    constructive_sale_threshold: float = -0.075
    qcc_itm_threshold: float = 0.05
    qcc_dte_threshold: int = Field(default=30, ge=0)
    dividend_yield_override: Optional[float] = None
    tax_stcg: float = 0.37
    tax_ltcg: float = 0.20
    tax_state: float = 0.05
    timezone: str = "America/Los_Angeles"


class OptionsComputeRequest(BaseModel):
    position: PositionInput
    legs: list[LegInput]
    settings: SettingsInput = SettingsInput()


