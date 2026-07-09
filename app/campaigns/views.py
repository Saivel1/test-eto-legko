from fastapi import APIRouter

from app.campaigns import service
from app.campaigns.schemas import DefaultsResponse, CreateCampaignRequest, OfferToCalculate

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get(
    "/defaults",
    response_model=DefaultsResponse,
)
async def get_defaults():
    return await service.get_defaults()


@router.post(
    "",
)
async def create_campaign(
    payload: CreateCampaignRequest
):
    return await service.create_defaut_campaign(payload=payload)


@router.get(
    "/offers"
)
async def get_campaigns_offers(
    id: int    
):
    return await service.get_campaign_streams(id=id)


@router.post(
    "/calculate"
)
async def calculate_share(
    data: list[OfferToCalculate]
):
    return service.calculate_shares(data=data)
