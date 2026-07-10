from app.campaigns.models import OffersOrm
from app.campaigns.service import _reconcile_stream_offers
from app.keitaro.schemas import Offers, StreamResponse


def make_stream(offers):
    return StreamResponse(id=1, type="regular", name="Flow 2", campaign_id=1, weight=100, offers=offers)


def make_db_row(offer_id, share=50, pinned=False, archived=False):
    return OffersOrm(
        name=f"Offer {offer_id}", keitaro_id=offer_id, offer_id=offer_id,
        share=share, pinned=pinned, archived=archived, stream_id=1,
    )


def test_live_offer_gets_db_pinned_and_archived_flags_merged():
    db_row = make_db_row(1, pinned=True, archived=False)
    stream = make_stream([Offers(id=1, offer_id=1, share=50)])

    dirty = _reconcile_stream_offers(stream, {1: db_row})

    assert dirty is False
    assert stream.offers[0].pinned is True
    assert stream.offers[0].archived is False


def test_offer_removed_directly_in_keitaro_is_marked_archived_in_db_and_appended():
    db_row = make_db_row(1, share=50, archived=False)
    stream = make_stream([])  # offer no longer present on the live Keitaro side

    dirty = _reconcile_stream_offers(stream, {1: db_row})

    assert dirty is True
    assert db_row.archived is True
    assert len(stream.offers) == 1
    assert stream.offers[0].offer_id == 1
    assert stream.offers[0].archived is True


def test_offer_already_archived_in_db_is_not_reported_dirty_again():
    db_row = make_db_row(1, share=0, archived=True)
    stream = make_stream([])

    dirty = _reconcile_stream_offers(stream, {1: db_row})

    assert dirty is False
    assert len(stream.offers) == 1
    assert stream.offers[0].archived is True


def test_no_db_rows_leaves_live_offers_untouched():
    stream = make_stream([Offers(id=1, offer_id=1, share=100)])

    dirty = _reconcile_stream_offers(stream, {})

    assert dirty is False
    assert stream.offers[0].pinned is False
    assert stream.offers[0].archived is False


def test_mixed_seen_and_missing_offers():
    seen_row = make_db_row(1, pinned=True)
    missing_row = make_db_row(2, share=30, archived=False)
    stream = make_stream([Offers(id=1, offer_id=1, share=70)])

    dirty = _reconcile_stream_offers(stream, {1: seen_row, 2: missing_row})

    assert dirty is True
    assert missing_row.archived is True
    offer_ids = {o.offer_id for o in stream.offers}
    assert offer_ids == {1, 2}
