import uuid

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.campaigns.models import CampaignsOrm, OffersOrm, StreamsOrm
from app.campaigns.schemas import (
    CreateCampaignRequest,
    DefaultsResponse,
    OffersResponse,
    OfferToCalculate,
    CampaignsResponse,
    OffersToPushRequest
)
from app.keitaro.client import keitaro_client
from app.keitaro.consts import COUNTRIES
from app.keitaro.schemas import (
    CreateCampaignRequestKeitaro,
    CreateCampaignResponetKeitaro,
    CreateStreamRequestKeitaro,
    Offers,
    StreamFilters,
    StreamResponse
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert


def get_geos() -> dict[str, str]:
    """Returns the static list of geos available for campaign targeting.

    Returns:
      Mapping of ISO country code to its Russian display name.
    """
    return COUNTRIES


async def get_offers():
    """Fetches the current offer list from Keitaro.

    Returns:
      List of offers available in Keitaro, each with an `id`, `name`, and
      optional `share`.
    """
    res: list[dict] = await keitaro_client.get_offers_list()
    return [OffersResponse.model_validate(c) for c in res]


async def get_defaults():
    """Builds the form defaults for the campaign creation page.

    Returns:
      A `DefaultsResponse` bundling the live Keitaro offers and the static
      geo list.
    """
    offers = await get_offers()
    geos = get_geos()
    return DefaultsResponse(
        offers=offers,
        geos=geos
    )


async def create_defaut_campaign(payload: CreateCampaignRequest, session: AsyncSession) -> int:
    """Creates a campaign and its two default streams in Keitaro and saves them locally.

    Creates the campaign, a redirect stream (Flow 1, pointing to a
    placeholder URL, filtered by `payload.geo`), and an offer stream
    (Flow 2, holding `payload.offer_id`), then persists the campaign and
    both streams to the local database.

    Args:
      payload: Campaign name, target geos, and the offer to attach.
      session: Database session used to persist the created campaign.

    Returns:
      The Keitaro-assigned campaign id.

    Raises:
      HTTPException: If `payload.offer_id` does not match any offer
        currently in Keitaro (422).
    """
    offers = await get_offers()
    valid_offer_ids = {offer.id for offer in offers}
    if payload.offer_id not in valid_offer_ids:
        raise HTTPException(status_code=422, detail=f"Unknown offer_id: {payload.offer_id}")

    offer_name_by_id = {offer.id: offer.name for offer in offers}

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
        filters=[StreamFilters(mode='accept', name='country', payload=payload.geo)]
    )

    offer_entries = [Offers(offer_id=payload.offer_id, share=0)]
    offer_flow = CreateStreamRequestKeitaro(
        campaign_id=company_res_py.id,
        name="Flow 2",
        weight=100,
        offers=offer_entries
    )

    redirect_stream_raw = await keitaro_client.create_stream(payload=redirect_flow.model_dump(by_alias=True))
    offer_stream_raw = await keitaro_client.create_stream(payload=offer_flow.model_dump(by_alias=True))

    redirect_stream = StreamResponse.model_validate(redirect_stream_raw)
    offer_stream = StreamResponse.model_validate(offer_stream_raw)

    campaign_orm = CampaignsOrm(
        name=payload.name,
        campaign_id=company_res_py.id,
        streams=[
            StreamsOrm(name=redirect_stream.name, stream_id=redirect_stream.id),
            StreamsOrm(
                name=offer_stream.name,
                stream_id=offer_stream.id,
                offers=[
                    OffersOrm(
                        name=offer_name_by_id.get(offer.offer_id, ""),
                        keitaro_id=offer.id,
                        offer_id=offer.offer_id,
                        share=offer.share,
                    )
                    for offer in offer_stream.offers
                ],
            ),
        ],
    )

    session.add(campaign_orm)
    await session.commit()

    return company_res_py.id


def _reconcile_stream_offers(stream: StreamResponse, db_offers: dict[int, OffersOrm]) -> bool:
    """Merges DB pinned/archived flags onto live Keitaro offers.

    Mutates `stream.offers` and the ORM rows in place: live offers get their
    `pinned`/`archived` flags overwritten from the matching DB row, and any
    DB offer missing from the live response (removed directly in Keitaro,
    outside our push flow) is appended to `stream.offers` as archived and
    marked archived in the DB row.

    Args:
      stream: Live stream data from Keitaro; mutated in place.
      db_offers: DB offer rows for this stream, keyed by `offer_id`.

    Returns:
      True if any DB row was changed and the caller needs to commit.
    """
    dirty = False
    seen_offer_ids = set()

    for offer in stream.offers:
        seen_offer_ids.add(offer.offer_id)
        db_row = db_offers.get(offer.offer_id)
        if db_row is not None:
            offer.pinned = db_row.pinned
            offer.archived = db_row.archived

    for offer_id, db_row in db_offers.items():
        if offer_id not in seen_offer_ids:
            if not db_row.archived:
                db_row.archived = True
                dirty = True

            stream.offers.append(
                Offers(
                    id=db_row.keitaro_id,
                    offer_id=db_row.offer_id,
                    share=db_row.share,
                    pinned=db_row.pinned,
                    archived=True,
                )
            )

    return dirty


async def get_campaign_streams(id: int, session: AsyncSession):
    """Returns a campaign's streams merged with locally stored offer state.

    Args:
      id: Keitaro campaign id.
      session: Database session used to read and, if needed, update offer
        `archived` flags.

    Returns:
      List of `StreamResponse`, each with `pinned`/`archived` reconciled
      against the local database.
    """
    res = await keitaro_client.get_campaign_streams(id=id)
    res_list = [StreamResponse.model_validate(c) for c in res]

    stream_ids = [stream.id for stream in res_list]
    stmt = (
        select(StreamsOrm.stream_id, OffersOrm)
        .join(OffersOrm, OffersOrm.stream_id == StreamsOrm.id)
        .where(StreamsOrm.stream_id.in_(stream_ids))
    )
    db_rows = (await session.execute(stmt)).all()

    db_by_stream_id: dict[int, dict[int, OffersOrm]] = {}
    for keitaro_stream_id, offer_row in db_rows:
        db_by_stream_id.setdefault(keitaro_stream_id, {})[offer_row.offer_id] = offer_row

    dirty = False
    for stream in res_list:
        if _reconcile_stream_offers(stream, db_by_stream_id.get(stream.id, {})):
            dirty = True

    if dirty:
        await session.commit()

    return res_list


def calculate_shares(data: list[OfferToCalculate]) -> list[OfferToCalculate]:
    """Recalculates the `share` of each offer in a stream.

    Pinned offers keep their given `share` unchanged. Archived offers are
    set to `share = 0` and excluded from the split. The remaining
    percentage (100% minus the pinned total) is divided as evenly as
    possible among the rest.

    Args:
      data: Offers to recalculate; mutated in place and returned.

    Returns:
      The same `data` list with `share` updated on each offer.

    Raises:
      HTTPException: If the combined `share` of pinned offers exceeds 100%
        (422).
    """
    TOTAL = 100
    
    pinned_share = [x.share for x in data if x.pinned]
    not_pinned = [x for x in data if not x.pinned and not x.archived]

    new_total = TOTAL - sum(pinned_share)
    if new_total < 0:
        raise HTTPException(status_code=422, detail="Share of pinned offers can not be more then 100%")

    for obj in data:
        if obj.archived:
            obj.share = 0

    if not_pinned:
        chunk = new_total // len(not_pinned)

        for obj in not_pinned:
            new_total -= chunk
            if chunk > new_total > 0:
                chunk += new_total

            obj.share = chunk

    return data


async def get_campaigns(session: AsyncSession):
    """Lists all campaigns saved in the local database.

    Args:
      session: Database session used to query campaigns.

    Returns:
      List of `CampaignsResponse` (`name`, `campaign_id`) for every saved
      campaign.
    """
    stmt = select(CampaignsOrm)
    cgns = (await session.execute(stmt)).scalars().all()

    return [CampaignsResponse.model_validate(c) for c in cgns]

    
async def update_stream_offers(data: list[OffersToPushRequest], id: int, session: AsyncSession):
    """Commits a stream's offer changes to the database and to Keitaro.

    Upserts the full offer state (`share`/`pinned`/`archived`) into the
    database, then pushes only the non-archived offers to Keitaro. Keitaro's
    actual response is reconciled back into the database, so any offer
    Keitaro silently rejected is immediately marked archived instead of
    waiting for the next read.

    Args:
      data: Full offer state to persist and push for this stream.
      id: Keitaro stream id.
      session: Database session used for the upsert and reconciliation.

    Returns:
      The stream as Keitaro applied it, reconciled with the database.

    Raises:
      HTTPException: If `id` does not match a stream saved in the local
        database (404).
    """
    stream_row = (await session.execute(
        select(StreamsOrm).where(StreamsOrm.stream_id == id)
    )).scalar_one_or_none()

    if stream_row is None:
        raise HTTPException(status_code=404, detail=f"Unknown stream_id: {id}")

    if data:
        offers = await get_offers()
        offer_name_by_id = {offer.id: offer.name for offer in offers}

        stmt = pg_insert(OffersOrm).values(
            [
                {
                    "name": offer_name_by_id.get(c.offer_id, ""),
                    "keitaro_id": c.offer_id,
                    "offer_id": c.offer_id,
                    "share": c.share,
                    "pinned": c.pinned,
                    "archived": c.archived,
                    "stream_id": stream_row.id,
                }
                for c in data
            ]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["stream_id", "offer_id"],
            set_={
                "name": stmt.excluded.name,
                "share": stmt.excluded.share,
                "pinned": stmt.excluded.pinned,
                "archived": stmt.excluded.archived,
            },
        )
        await session.execute(stmt)
        await session.commit()

    keitaro_response = await keitaro_client.update_stream_offers(
        id=id,
        offers=[c.model_dump(exclude={"pinned", "archived"}) for c in data if not c.archived],
    )
    stream = StreamResponse.model_validate(keitaro_response)

    db_offer_rows = (await session.execute(
        select(OffersOrm).where(OffersOrm.stream_id == stream_row.id)
    )).scalars().all()
    db_offers = {row.offer_id: row for row in db_offer_rows}

    if _reconcile_stream_offers(stream, db_offers):
        await session.commit()

    return stream

