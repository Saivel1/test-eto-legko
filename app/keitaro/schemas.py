from pydantic import BaseModel, ConfigDict, Field


class CreateCampaignRequestKeitaro(BaseModel):
    domain_id: int = 4622
    group_id: int = 4970
    traffic_source_id: int = 473
    name: str
    alias: str


class CreateCampaignResponetKeitaro(BaseModel):
    id: int


class StreamFilters(BaseModel):
    mode: str
    name: str
    payload: list[str]


class Offers(BaseModel):
    id: int | None = None
    offer_id: int
    share: int

    pinned: bool = False
    archived: bool = False


class CreateStreamRequestKeitaro(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    campaign_id: int
    name: str
    action_payload: str | None = None
    weight: int
    action_type: str = "http"
    schema_: str = Field(alias="schema", default="landings")
    collect_clicks: bool = False
    filter_or: bool = False
    type: str = "regular"



    filters: list[StreamFilters] | None = None
    offers: list[Offers] | None = None


class StreamResponse(BaseModel):
    id: int
    type: str
    name: str
    campaign_id: int
    weight: int
    offers: list[Offers]
