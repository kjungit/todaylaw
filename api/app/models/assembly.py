"""본회의 표결 · 의원 · 청원.

표결은 국회 공개 기록을 그대로 옮긴다. 이 서비스가 평가·해석을 붙이지 않는다.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import IntEnum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class VoteResult(IntEnum):
    """의원 한 명의 표결. 숫자로 배열에 담는다(BillVote.results)."""

    unknown = 0
    yes = 1  # 찬성
    no = 2  # 반대
    abstain = 3  # 기권
    absent = 4  # 불참


class Member(Base, TimestampMixin):
    """국회의원. 표결에 나온 의원만 쌓인다 — 이름·지역구는 마지막으로 본 값."""

    __tablename__ = "members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    member_code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)  # MONA_CD
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    name_hanja: Mapped[str | None] = mapped_column(String(50))
    district: Mapped[str | None] = mapped_column(String(100))


class BillVote(Base, TimestampMixin):
    """의안 하나의 본회의 표결.

    의원별 표결은 행 하나에 순서가 맞는 배열 세 개로 담는다 — `member_ids[i]` 가
    `results[i]` 로 표결했고 그때 소속이 `parties[i]` 다. 의원 × 의안으로 행을 만들면 대수당
    60만 줄(약 85MB)이 돼 DB 무료 한도(500MB)를 크게 깎는다. 배열이면 몇 MB 다.
    배열이 NULL 이면 의원별 표결을 아직 받지 않은 것이다(합계만 있음).
    """

    __tablename__ = "bill_votes"

    bill_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("bills.bill_id", ondelete="CASCADE"), primary_key=True
    )
    vote_date: Mapped[date | None] = mapped_column(Date)
    member_total: Mapped[int | None] = mapped_column(Integer)  # 재적
    vote_total: Mapped[int | None] = mapped_column(Integer)  # 투표
    yes: Mapped[int | None] = mapped_column(Integer)
    no: Mapped[int | None] = mapped_column(Integer)
    abstain: Mapped[int | None] = mapped_column(Integer)
    member_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    results: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    parties: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("idx_bill_votes_date", text("vote_date DESC")),
        Index("idx_bill_votes_pending", "bill_id", postgresql_where=text("member_ids IS NULL")),
    )


class Petition(Base, TimestampMixin):
    """국회 청원 — 국민동의청원(5만 명 동의로 회부)과 의원소개청원.

    동의를 모으는 중인 국민동의청원은 Open API 가 없어 담지 않는다. 여기 있는 것은
    국회에 접수된 뒤의 청원이다.
    """

    __tablename__ = "petitions"

    petition_id: Mapped[str] = mapped_column(String(50), primary_key=True)  # PTT_ID
    petition_no: Mapped[str | None] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str | None] = mapped_column(String(20))  # 국민동의 | 의원소개
    petitioner: Mapped[str | None] = mapped_column(Text)  # "홍길동외 50,170인"
    introducer: Mapped[str | None] = mapped_column(String(100))  # 소개 의원
    agree_count: Mapped[int | None] = mapped_column(Integer)  # 국민동의청원만
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    link_url: Mapped[str | None] = mapped_column(Text)
    # 청원 계류현황에 있으면 심사 중. 빠지면 처리된 것이다 — 결과는 상세에서 받는다.
    pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    committee: Mapped[str | None] = mapped_column(String(200))
    committee_date: Mapped[date | None] = mapped_column(Date)  # 회부일
    committee_result: Mapped[str | None] = mapped_column(Text)  # 본회의불부의 · 채택 · 철회 …
    committee_result_date: Mapped[date | None] = mapped_column(Date)
    plenary_result: Mapped[str | None] = mapped_column(Text)
    plenary_date: Mapped[date | None] = mapped_column(Date)
    gov_transfer_date: Mapped[date | None] = mapped_column(Date)  # 정부 이송
    detail_loaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("idx_petitions_received", text("received_date DESC")),
        Index("idx_petitions_pending", "pending"),
    )
