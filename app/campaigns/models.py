from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class CampaignsOrm(Base):
    __tablename__ = "campaigns"

    name: Mapped[str]
    campaign_id: Mapped[int] = mapped_column(unique=True)

    streams: Mapped[list["StreamsOrm"]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )


class StreamsOrm(Base):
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
    __tablename__ = "offers"

    name: Mapped[str]
    keitaro_id: Mapped[int]
    offer_id: Mapped[int]
    share: Mapped[int]
    stream_id: Mapped[int] = mapped_column(ForeignKey("streams.id"))

    stream: Mapped["StreamsOrm"] = relationship(back_populates="offers")
