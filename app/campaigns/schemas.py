from pydantic import BaseModel, field_validator
from app.keitaro.consts import COUNTRIES


class OffersResponse(BaseModel):
    id: int
    name: str
    share: int | None = None


class DefaultsResponse(BaseModel):
    offers: list[OffersResponse]
    geos: dict[str, str]


class CreateCampaignRequest(BaseModel):
    name: str
    geo: list[str]
    offer_id: int

    @field_validator("geo")
    @classmethod
    def validate_geo(cls, v):
        unknown = [code for code in v if code not in COUNTRIES.keys()]
        if unknown:
            raise ValueError(f"Unknown geo codes: {unknown}")
        return v


class OfferToCalculate(BaseModel):
    name: str
    offer_id: int
    share: int

    pinned: bool = False

