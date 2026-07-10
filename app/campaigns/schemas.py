from pydantic import BaseModel, ConfigDict, field_validator
from app.keitaro.consts import COUNTRIES


class OffersResponse(BaseModel):
    id: int
    name: str
    share: int | None = None


class DefaultsResponse(BaseModel):
    offers: list[OffersResponse]
    geos: dict[str, str]


class CampaignsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    campaign_id: int


class CreateCampaignRequest(BaseModel):
    name: str
    geo: list[str]
    offer_id: int

    @field_validator("geo")
    @classmethod
    def validate_geo(cls, v):
        """Validates that every geo code is a known ISO country code.

        Args:
          v: List of geo codes submitted by the client.

        Returns:
          The same list, unchanged, if all codes are valid.

        Raises:
          ValueError: If any code is not present in `COUNTRIES`.
        """
        unknown = [code for code in v if code not in COUNTRIES.keys()]
        if unknown:
            raise ValueError(f"Unknown geo codes: {unknown}")
        return v
    


class OfferToCalculate(BaseModel):
    name: str
    offer_id: int
    share: int

    pinned: bool = False
    archived: bool = False


class OffersToPushRequest(BaseModel):
    offer_id: int
    share: int

    pinned: bool = False
    archived: bool = False
