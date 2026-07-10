import pytest
from fastapi import HTTPException

from app.campaigns.schemas import OfferToCalculate
from app.campaigns.service import calculate_shares


def offer(offer_id, share=0, pinned=False, archived=False):
    return OfferToCalculate(name=f"Offer {offer_id}", offer_id=offer_id, share=share, pinned=pinned, archived=archived)


def test_even_split_distributes_remainder():
    result = calculate_shares([offer(1), offer(2), offer(3)])
    assert [o.share for o in result] == [33, 33, 34]
    assert sum(o.share for o in result) == 100


def test_pinned_offers_keep_share_rest_split_remainder():
    result = calculate_shares([offer(1, share=60, pinned=True), offer(2), offer(3)])
    assert result[0].share == 60
    assert result[1].share + result[2].share == 40


def test_archived_offers_get_zero_and_are_excluded_from_split():
    result = calculate_shares([offer(1, share=50, archived=True), offer(2), offer(3)])
    assert result[0].share == 0
    assert result[1].share + result[2].share == 100


def test_all_offers_pinned_does_not_crash():
    result = calculate_shares([offer(1, share=60, pinned=True), offer(2, share=40, pinned=True)])
    assert [o.share for o in result] == [60, 40]


def test_all_offers_archived_does_not_crash():
    result = calculate_shares([offer(1, share=99, archived=True)])
    assert result[0].share == 0


def test_pinned_share_over_100_raises_422():
    with pytest.raises(HTTPException) as exc_info:
        calculate_shares([offer(1, share=60, pinned=True), offer(2, share=60, pinned=True)])
    assert exc_info.value.status_code == 422
