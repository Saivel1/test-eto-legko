import json

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.campaigns.models import CampaignsOrm, OffersOrm, StreamsOrm
from app.campaigns.schemas import CreateCampaignRequest, OffersToPushRequest
from app.campaigns.service import create_defaut_campaign, update_stream_offers


def offers_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=[
        {"id": 1, "name": "Offer 1"},
        {"id": 2, "name": "Offer 2"},
        {"id": 3, "name": "Offer 3"},
    ])


async def test_create_campaign_persists_campaign_streams_and_offer_to_db(db_session, mock_keitaro):
    mock_keitaro[("GET", "/offers")] = offers_response
    mock_keitaro[("POST", "/campaigns")] = httpx.Response(200, json={"id": 777})

    def streams_responder(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["name"] == "Flow 1":
            return httpx.Response(200, json={
                "id": 100, "type": "redirect", "name": "Flow 1",
                "campaign_id": body["campaign_id"], "weight": 100, "offers": [],
            })
        return httpx.Response(200, json={
            "id": 101, "type": "regular", "name": "Flow 2",
            "campaign_id": body["campaign_id"], "weight": 100,
            "offers": [{"id": 11, "offer_id": 1, "share": 100}],
        })

    mock_keitaro[("POST", "/streams")] = streams_responder

    payload = CreateCampaignRequest(name="Test Campaign", geo=["RU"], offer_id=1)
    campaign_id = await create_defaut_campaign(payload=payload, session=db_session)

    assert campaign_id == 777

    db_campaign = (await db_session.execute(
        select(CampaignsOrm)
        .where(CampaignsOrm.campaign_id == 777)
        .options(selectinload(CampaignsOrm.streams).selectinload(StreamsOrm.offers))
    )).scalar_one()
    assert db_campaign.name == "Test Campaign"
    assert len(db_campaign.streams) == 2

    offer_stream = next(s for s in db_campaign.streams if s.offers)
    assert offer_stream.stream_id == 101
    assert len(offer_stream.offers) == 1
    assert offer_stream.offers[0].offer_id == 1
    assert offer_stream.offers[0].name == "Offer 1"
    assert offer_stream.offers[0].share == 100


async def test_create_campaign_rejects_unknown_offer_id_before_touching_keitaro_write_endpoints(
    db_session, mock_keitaro
):
    mock_keitaro[("GET", "/offers")] = offers_response
    # No routes registered for POST /campaigns or POST /streams: if the code
    # tried to call them despite the invalid offer_id, mock_keitaro would
    # raise AssertionError("Unexpected Keitaro request").

    payload = CreateCampaignRequest(name="Test", geo=["RU"], offer_id=999)

    campaigns_before = (await db_session.execute(select(CampaignsOrm))).scalars().all()

    with pytest.raises(HTTPException) as exc_info:
        await create_defaut_campaign(payload=payload, session=db_session)
    assert exc_info.value.status_code == 422

    campaigns_after = (await db_session.execute(select(CampaignsOrm))).scalars().all()
    assert len(campaigns_after) == len(campaigns_before)


async def test_update_stream_offers_pushes_only_non_archived_and_reconciles_dropped_offer(
    db_session, mock_keitaro
):
    campaign = CampaignsOrm(name="C", campaign_id=1000)
    stream = StreamsOrm(name="Flow 2", stream_id=555, campaign=campaign)
    db_session.add_all([campaign, stream])
    await db_session.flush()

    mock_keitaro[("GET", "/offers")] = offers_response

    captured = {}

    def push_responder(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        # Simulate Keitaro silently dropping offer_id=3 from what actually got applied.
        return httpx.Response(200, json={
            "id": 555, "type": "regular", "name": "Flow 2", "campaign_id": 1000, "weight": 100,
            "offers": [{"id": 11, "offer_id": 1, "share": 50}],
        })

    mock_keitaro[("PUT", "/streams/555")] = push_responder

    data = [
        OffersToPushRequest(offer_id=1, share=50, pinned=False, archived=False),
        OffersToPushRequest(offer_id=3, share=50, pinned=False, archived=False),
        OffersToPushRequest(offer_id=2, share=0, pinned=False, archived=True),
    ]

    result = await update_stream_offers(data=data, id=555, session=db_session)

    sent_offer_ids = {o["offer_id"] for o in captured["body"]["offers"]}
    assert sent_offer_ids == {1, 3}  # archived offer_id=2 must not be pushed to Keitaro

    db_offers = (await db_session.execute(
        select(OffersOrm).where(OffersOrm.stream_id == stream.id)
    )).scalars().all()
    by_offer_id = {o.offer_id: o for o in db_offers}

    assert by_offer_id[1].share == 50
    assert by_offer_id[1].archived is False
    assert by_offer_id[2].archived is True
    # offer_id=3 was pushed as non-archived but Keitaro's response silently
    # dropped it -> reconcile must mark it archived in the DB.
    assert by_offer_id[3].archived is True

    result_offer_ids = {o.offer_id: o for o in result.offers}
    assert result_offer_ids[3].archived is True
