from fastapi import APIRouter

from app.campaigns import service
from app.campaigns.schemas import DefaultsResponse, CreateCampaignRequest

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
    ""
)
async def get_campaigns_offers(
    id: int    
):
    pass
