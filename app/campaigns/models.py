from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class CampaignsOrm(Base):
    """Campaign created through this app, mirroring a Keitaro campaign.

    Args:
      id: Local primary key (int, autoincrement, inherited from `Base`).
      name: Campaign name as entered by the user (str).
      campaign_id: Keitaro-assigned campaign id (int, unique).
      streams: Streams belonging to this campaign (list[StreamsOrm]);
        one-to-many via `StreamsOrm.campaign_id`, `cascade="all,
        delete-orphan"` — deleting the campaign deletes its streams.
    """

    __tablename__ = "campaigns"

    name: Mapped[str]
    campaign_id: Mapped[int] = mapped_column(unique=True)

    streams: Mapped[list["StreamsOrm"]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )


class StreamsOrm(Base):
    """A stream (Flow) belonging to a campaign, mirroring a Keitaro stream.

    Args:
      id: Local primary key (int, autoincrement, inherited from `Base`).
      name: Stream name as created in Keitaro, e.g. "Flow 1"/"Flow 2" (str).
      stream_id: Keitaro-assigned stream id (int).
      campaign_id: Foreign key to `CampaignsOrm.id` (int).
      campaign: Owning campaign (CampaignsOrm); many-to-one, back-populates
        `CampaignsOrm.streams`.
      offers: Offers attached to this stream (list[OffersOrm]); one-to-many
        via `OffersOrm.stream_id`, `cascade="all, delete-orphan"` —
        deleting the stream deletes its offer rows.
    """

    __tablename__ = "streams"

    name: Mapped[str]
    stream_id: Mapped[int]
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"))

    campaign: Mapped["CampaignsOrm"] = relationship(back_populates="streams")
    offers: Mapped[list["OffersOrm"]] = relationship(
        back_populates="stream",
        cascade="all, delete-orphan",
    )


class OffersOrm(Base):
    """Locally tracked state of a single offer within a stream.

    Args:
      id: Local primary key (int, autoincrement, inherited from `Base`).
      name: Offer name, resolved from Keitaro's offer list at write time (str).
      keitaro_id: Id of this offer entry as returned by Keitaro (int).
      offer_id: Keitaro offer id (int); unique together with `stream_id`
        (see `__table_args__`).
      share: Traffic share percentage for this offer within its stream
        (int, 0-100).
      pinned: Whether the share is fixed and excluded from automatic
        recalculation (bool, default False).
      archived: Whether the offer has been removed from the stream, either
        locally or detected as missing from Keitaro (bool, default False).
      stream_id: Foreign key to `StreamsOrm.id` (int).
      stream: Owning stream (StreamsOrm); many-to-one, back-populates
        `StreamsOrm.offers`.
    """

    __tablename__ = "offers"
    __table_args__ = (UniqueConstraint("stream_id", "offer_id", name="uq_offers_stream_id_offer_id"),)

    name: Mapped[str]
    keitaro_id: Mapped[int]
    offer_id: Mapped[int]
    share: Mapped[int]
    pinned: Mapped[bool] = mapped_column(default=False)
    archived: Mapped[bool] = mapped_column(default=False)
    stream_id: Mapped[int] = mapped_column(ForeignKey("streams.id"))

    stream: Mapped["StreamsOrm"] = relationship(back_populates="offers")
