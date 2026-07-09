import uuid

from fastapi import HTTPException

from app.campaigns.schemas import (
    CreateCampaignRequest,
    DefaultsResponse,
    OffersResponse,
    OfferToCalculate
)
from app.keitaro.client import keitaro_client
from app.keitaro.consts import COUNTRIES
from app.keitaro.schemas import (
    CreateCampaignRequestKeitaro,
    CreateCampaignResponetKeitaro,
    CreateStreamRequestKeitaro,
    Offers,
    StreamResponse
)


def get_geos() -> dict[str, str]:
    return COUNTRIES


async def get_offers():
    res: list[dict] = await keitaro_client.get_offers_list()
    return [OffersResponse.model_validate(c) for c in res]


async def get_defaults():
    offers = await get_offers()
    geos = get_geos()
    return DefaultsResponse(
        offers=offers,
        geos=geos
    )


async def create_defaut_campaign(payload: CreateCampaignRequest) -> int:
    offers = await get_offers()
    valid_offer_ids = {offer.id for offer in offers}
    if payload.offer_id not in valid_offer_ids:
        raise HTTPException(status_code=422, detail=f"Unknown offer_id: {payload.offer_id}")

    company_res_raw = await keitaro_client.create_campaign(
            payload=CreateCampaignRequestKeitaro(
                name=payload.name,
                alias=uuid.uuid4().hex[:12],
            ).model_dump()
    )
    company_res_py = CreateCampaignResponetKeitaro.model_validate(company_res_raw)


    redirect_flow = CreateStreamRequestKeitaro(
        campaign_id=company_res_py.id,
        name="Flow 1",
        action_payload="https://google.com",
        weight=100,
        action_type="http",
        schema="redirect",
    )

    offers = [Offers(offer_id=payload.offer_id, share=100)]
    offer_flow = CreateStreamRequestKeitaro(
        campaign_id=company_res_py.id,
        name="Flow 2",
        weight=100,
        offers=offers
    )

    await keitaro_client.create_stream(payload=redirect_flow.model_dump(by_alias=True))
    await keitaro_client.create_stream(payload=offer_flow.model_dump(by_alias=True))

    return company_res_py.id


async def get_campaign_streams(id: int):
    res = await keitaro_client.get_campaign_streams(id=id)
    res_list = [StreamResponse.model_validate(c) for c in res]

    return res_list


def calculate_shares(data: list[OfferToCalculate]):
    TOTAL = 100
    
    pinned_share = [x.share for x in data if x.pinned]
    not_pinned = [x for x in data if not x.pinned]

    new_total = TOTAL - sum(pinned_share)
    if new_total < 0:
        raise HTTPException(status_code=422, detail="Share of pinned offers can not be more then 100%")
    
    chunk = new_total // len(not_pinned)

    for obj in not_pinned:
        new_total -= chunk
        if chunk > new_total > 0:
            chunk += new_total

        obj.share = chunk

    return data

    

