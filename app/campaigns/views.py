from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.campaigns import service
from app.campaigns.schemas import DefaultsResponse, CreateCampaignRequest, OfferToCalculate, CampaignsResponse, OffersToPushRequest
from app.database import provide_db

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get(
    "/defaults",
    response_model=DefaultsResponse,
)
async def get_defaults():
    """Returns offer and geo defaults for the campaign creation form.

    Returns:
      A `DefaultsResponse` with the live Keitaro offers and the geo list.
    """
    return await service.get_defaults()


@router.post(
    "",
)
async def create_campaign(
    payload: CreateCampaignRequest,
    session: AsyncSession = Depends(provide_db)
):
    """Creates a campaign in Keitaro and saves it locally.

    Args:
      payload: Campaign name, target geos, and the offer to attach.
      session: Database session, injected by FastAPI.

    Returns:
      The Keitaro-assigned campaign id.

    Raises:
      HTTPException: If `payload.offer_id` is not a known Keitaro offer
        (422).
    """
    return await service.create_defaut_campaign(payload=payload, session=session)


@router.get(
    "/offers"
)
async def get_campaigns_offers(
    id: int,
    session: AsyncSession = Depends(provide_db)
):
    """Returns a campaign's streams merged with locally stored offer state.

    Args:
      id: Keitaro campaign id.
      session: Database session, injected by FastAPI.

    Returns:
      List of the campaign's streams, each with `pinned`/`archived`
      reconciled against the local database.
    """
    return await service.get_campaign_streams(id=id, session=session)


@router.post(
    "/calculate"
)
async def calculate_share(
    data: list[OfferToCalculate]
):
    """Recalculates the `share` of a list of offers.

    Args:
      data: Offers to recalculate.

    Returns:
      The same offers with `share` updated.

    Raises:
      HTTPException: If the combined `share` of pinned offers exceeds 100%
        (422).
    """
    return service.calculate_shares(data=data)


@router.get(
    "",
    response_model=list[CampaignsResponse]
)
async def get_campaigns(
    session: AsyncSession = Depends(provide_db)
):
    """Lists all campaigns saved in the local database.

    Args:
      session: Database session, injected by FastAPI.

    Returns:
      List of `CampaignsResponse` for every saved campaign.
    """
    return await service.get_campaigns(session=session)


@router.put(
    "/offers"
)
async def update_offers(
    id: int,
    data: list[OffersToPushRequest],
    session: AsyncSession = Depends(provide_db)
):
    """Pushes a stream's offer changes to Keitaro and to the local database.

    Args:
      id: Keitaro stream id.
      data: Full offer state (share/pinned/archived) to persist and push.
      session: Database session, injected by FastAPI.

    Returns:
      The stream as Keitaro applied it, reconciled with the database.

    Raises:
      HTTPException: If `id` does not match a stream saved locally (404).
    """
    return await service.update_stream_offers(data=data, id=id, session=session)
