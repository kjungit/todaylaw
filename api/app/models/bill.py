from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, squash_trgm_index
from app.models.enums import BillStatus


class Bill(Base, TimestampMixin):
    __tablename__ = "bills"

    bill_id: Mapped[str] = mapped_column(String(50), primary_key=True)  # 실응답 34자
    bill_no: Mapped[str | None] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    assembly_term: Mapped[int | None] = mapped_column(Integer)
    propose_date: Mapped[date] = mapped_column(Date, nullable=False)
    committee: Mapped[str | None] = mapped_column(String(200))
    # 심사 단계 — 목록 API 의 날짜 · 결과 문자열 그대로. 회부 → 상정 → 처리 순.
    committee_date: Mapped[date | None] = mapped_column(Date)
    committee_present_date: Mapped[date | None] = mapped_column(Date)
    committee_proc_date: Mapped[date | None] = mapped_column(Date)
    committee_result: Mapped[str | None] = mapped_column(String(30))
    # 법제사법위원회 체계·자구 심사. 소관위가 법사위면 비어 있다.
    law_submit_date: Mapped[date | None] = mapped_column(Date)
    law_present_date: Mapped[date | None] = mapped_column(Date)
    law_proc_date: Mapped[date | None] = mapped_column(Date)
    law_result: Mapped[str | None] = mapped_column(String(30))
    proc_date: Mapped[date | None] = mapped_column(Date)
    # 본회의 통과 뒤 — 의안정보 통합(ALLBILL)에서 통과 법안만 채운다(ingest.jobs.passage_sync).
    # 목록 API 는 첫 표결 결과만 주므로, 재의 요구로 다시 표결한 결과는 따로 둔다.
    revote_date: Mapped[date | None] = mapped_column(Date)
    revote_result: Mapped[str | None] = mapped_column(String(30))
    gov_transfer_date: Mapped[date | None] = mapped_column(Date)
    promulgation_date: Mapped[date | None] = mapped_column(Date)
    promulgation_no: Mapped[str | None] = mapped_column(String(30))
    promulgated_law: Mapped[str | None] = mapped_column(Text)
    # 국회 입법예고 의견 마감일(그날까지 접수). 진행중 목록에서 본 의안만 값이 있다.
    notice_end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[BillStatus] = mapped_column(
        Enum(BillStatus, name="bill_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=BillStatus.unknown,
    )
    # 매핑에 실패해도 원본 문자열은 반드시 보존한다 → 사후 재매핑 가능
    raw_proc_result: Mapped[str | None] = mapped_column(Text)
    bill_url: Mapped[str | None] = mapped_column(Text)
    # 목록의 발의자 표기("홍길동의원 등 12인" / "정부" / "국토교통위원장"). 명단이 없을 때 표시용.
    proposer: Mapped[str | None] = mapped_column(Text)
    proposer_kind: Mapped[str | None] = mapped_column(String(20))  # 의원 | 위원장 | 정부
    # 제안이유 및 주요내용. 비어 있으면 AI 요약을 생성하지 않는다(환각 방지).
    proposal_reason: Mapped[str | None] = mapped_column(Text)
    # 매핑하지 않은 나머지 필드만 (전체 응답은 Supabase 용량 때문에 저장하지 않는다)
    raw_extra: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    proposers: Mapped[list[BillProposer]] = relationship(back_populates="bill")

    __table_args__ = (
        Index("idx_bills_propose_date", text("propose_date DESC")),
        Index("idx_bills_status", "status"),
        Index("idx_bills_committee", "committee"),
        Index(
            "idx_bills_notice_end",
            "notice_end_date",
            postgresql_where=text("notice_end_date IS NOT NULL"),
        ),
        squash_trgm_index("idx_bills_name_trgm", "name"),
    )


class BillProposer(Base, TimestampMixin):
    """발의자.

    보정 ①: 원래 스키마의 UNIQUE(bill_id, member_name, is_primary) 는
    is_primary 가 키에 포함돼 같은 사람이 대표/공동 두 행으로 중복 적재됐다.
    또 동명이인 구분이 불가능했다. member_id 가 있으면 그것을 키로 쓰고,
    없을 때만 이름으로 폴백하도록 부분 유니크 인덱스 2개로 분리한다.
    """

    __tablename__ = "bill_proposers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bill_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("bills.bill_id", ondelete="CASCADE"), nullable=False
    )
    member_name: Mapped[str] = mapped_column(String(100), nullable=False)
    member_id: Mapped[str | None] = mapped_column(String(30))
    party: Mapped[str | None] = mapped_column(String(100))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    bill: Mapped[Bill] = relationship(back_populates="proposers")

    __table_args__ = (
        Index(
            "uq_proposer_by_id",
            "bill_id",
            "member_id",
            unique=True,
            postgresql_where=text("member_id IS NOT NULL"),
        ),
        Index(
            "uq_proposer_by_name",
            "bill_id",
            "member_name",
            unique=True,
            postgresql_where=text("member_id IS NULL"),
        ),
        Index("idx_proposers_bill", "bill_id"),
        Index("idx_proposers_primary", "bill_id", postgresql_where=text("is_primary")),
    )


class BillStatusLog(Base):
    """상태가 바뀔 때만 append."""

    __tablename__ = "bill_status_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bill_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("bills.bill_id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[BillStatus] = mapped_column(
        Enum(BillStatus, name="bill_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    raw_status: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[date | None] = mapped_column(Date)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("idx_status_log_bill", "bill_id", text("detected_at DESC")),)


class BillLawLink(Base, TimestampMixin):
    """의안 → 법령 연결. 두 API 간 정합성이 완벽하지 않아 매칭 신뢰도를 함께 보관."""

    __tablename__ = "bill_law_links"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bill_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("bills.bill_id", ondelete="CASCADE"), nullable=False
    )
    law_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("laws.law_id", ondelete="CASCADE"), nullable=False
    )
    match_type: Mapped[str] = mapped_column(String(20), nullable=False)  # exact|name_match|manual
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2))

    __table_args__ = (UniqueConstraint("bill_id", "law_id", name="uq_bill_law"),)
