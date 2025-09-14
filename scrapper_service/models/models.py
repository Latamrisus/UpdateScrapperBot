import datetime as dt
from typing import Any

from sqlalchemy import ARRAY, BigInteger, Column, DateTime, ForeignKey, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

chat_link_association = Table(
    "chat_link",
    Base.metadata,
    Column("chat_id", BigInteger, ForeignKey("chat.id"), primary_key=True),
    Column("link_id", BigInteger, ForeignKey("link.id"), primary_key=True),
)


class Chat(Base):
    __tablename__ = "chat"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    links: Mapped[list["Link"]] = relationship(
        secondary=chat_link_association,
        back_populates="chats",
    )

    def __repr__(self) -> str:
        return f"<Chat(id={self.id})>"


class Link(Base):
    __tablename__ = "link"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    filters: Mapped[dict[str, Any] | None] = mapped_column(ARRAY(Text), nullable=True)
    last_scanned_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    chats: Mapped[list[Chat]] = relationship(
        secondary=chat_link_association,
        back_populates="links",
    )

    def __repr__(self) -> str:
        return f"<Link(id={self.id}, url={self.url!r})>"
