from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, squash_trgm_index
from app.models.enums import ChangeType, DiffSource, LawRelation, RevisionType


class Law(Base, TimestampMixin):
    """법령 마스터. 버전 무관 불변 식별자."""

    __tablename__ = "laws"

    law_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    short_name: Mapped[str | None] = mapped_column(Text)
    law_type: Mapped[str | None] = mapped_column(String(50))
    # 공동 소관이면 쉼표로 이어져 온다. 정비 대통령령은 14개 부처가 넘기도 해서 길이 제한 없음.
    dept_code: Mapped[str | None] = mapped_column(Text)
    dept_name: Mapped[str | None] = mapped_column(Text)
    # 인증키(OC)를 제거하고 한글주소로 재구성한 공개용 링크만 저장한다.
    detail_url: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    versions: Mapped[list[LawVersion]] = relationship(back_populates="law")

    __table_args__ = (
        Index("idx_laws_dept", "dept_code"),
        squash_trgm_index("idx_laws_name_trgm", "name"),
        squash_trgm_index("idx_laws_short_name_trgm", "short_name"),
    )


class LawVersion(Base, TimestampMixin):
    """법령 버전 이력. 개정 시 새 행 추가 — 덮어쓰기 절대 금지."""

    __tablename__ = "law_versions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("laws.law_id", ondelete="CASCADE"), nullable=False
    )
    serial_no: Mapped[str | None] = mapped_column(String(20))
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    promulgation_date: Mapped[date | None] = mapped_column(Date)
    promulgation_no: Mapped[str | None] = mapped_column(String(30))
    revision_type: Mapped[RevisionType | None] = mapped_column(
        Enum(RevisionType, name="revision_type", values_callable=lambda e: [m.value for m in e])
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 이 버전의 효력 종료일 = 다음 버전 시행일 - 1일. 최신 버전이면 NULL.
    expiry_date: Mapped[date | None] = mapped_column(Date)
    # 목록 응답에서 매핑하지 않은 나머지 필드만. 전체 원본은 Supabase 용량 때문에 저장하지 않는다.
    raw_extra: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    # 텔레그램 채널 큐레이션. 하루 시행 건수가 수십 건이라 관리자가 고른 것만 개별 포스팅한다.
    is_featured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    featured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 실제 채널 발송 시각. NULL 인 건만 발송 대상 → 배치 재실행·버튼 중복 탭에도 한 번만 나간다.
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    law: Mapped[Law] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint("law_id", "effective_date", name="uq_law_version"),
        Index("idx_law_versions_effective", text("effective_date DESC")),
        Index("idx_law_versions_law", "law_id", text("effective_date DESC")),
        Index("idx_law_versions_current", "effective_date", postgresql_where=text("is_current")),
        # 보정 ②: "이번달 시행 + 부처별" 동선이 laws JOIN 없이 1차 필터를 끝내도록 커버링 인덱스
        Index(
            "idx_law_versions_eff_covering",
            "effective_date",
            postgresql_include=["law_id", "revision_type", "is_current"],
        ),
        # 선별됐지만 아직 발송 안 된 건 (텔레그램 큐)
        Index(
            "idx_law_versions_pending_post",
            "effective_date",
            postgresql_where=text("is_featured AND posted_at IS NULL"),
        ),
    )


class LawHierarchy(Base, TimestampMixin):
    """모법 ↔ 하위법령 관계 (자동차관리법 ← 자동차관리법 시행령).

    법률·시행령·시행규칙은 별개 문서이고 시행일도 각자 다르다. 목록은 각자 날짜에 뜨고,
    상세에서 이 관계로 양방향 링크를 건다. 하위법령 AI 요약에는 모법 맥락을 함께 넣는다.
    매칭은 법령명 접두사가 laws.name 과 **정확히** 일치할 때만 (보수적).
    """

    __tablename__ = "law_hierarchy"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    parent_law_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("laws.law_id", ondelete="CASCADE"), nullable=False
    )
    child_law_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("laws.law_id", ondelete="CASCADE"), nullable=False
    )
    relation: Mapped[LawRelation] = mapped_column(
        Enum(LawRelation, native_enum=False, length=30, validate_strings=True,
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    match_method: Mapped[str] = mapped_column(
        String(20), nullable=False, default="name_prefix", server_default="name_prefix"
    )

    __table_args__ = (
        UniqueConstraint("parent_law_id", "child_law_id", name="uq_hierarchy"),
        CheckConstraint("parent_law_id <> child_law_id", name="chk_not_self"),
        Index("idx_hierarchy_parent", "parent_law_id"),
        Index("idx_hierarchy_child", "child_law_id"),
    )


class ArticleDiff(Base, TimestampMixin):
    """개정 전/후 비교표 — 이 서비스의 시그니처.

    출처는 법제처 **신구법 비교 API**다. 개정 전/후 조문을 법제처가 직접 주므로
    개정문을 파싱하지 않는다. 신구법 데이터가 없으면 개정문 원문만 남긴다(source='raw').
    전체 조문은 어디에도 저장하지 않는다 — 화면에서 쓰는 건 바뀐 조문뿐이다.

    AI 생성물이 아니라 **원문 발췌**이므로 ai_summaries 와 분리한다.
    """

    __tablename__ = "law_article_diffs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    law_version_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("law_versions.id", ondelete="CASCADE"), nullable=False
    )
    # 조문 위치 라벨 (예: '제43조', '제43조의2'). 위치를 못 찾으면 '개정문 3' 같은 대체 라벨.
    article_no: Mapped[str] = mapped_column(String(30), nullable=False)
    article_title: Mapped[str | None] = mapped_column(Text)
    before_text: Mapped[str | None] = mapped_column(Text)  # 신설이면 NULL
    after_text: Mapped[str | None] = mapped_column(Text)  # 삭제면 NULL
    change_type: Mapped[ChangeType] = mapped_column(
        Enum(ChangeType, native_enum=False, length=10, validate_strings=True,
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    # 신구법일련번호. 출처 추적 및 재조회용.
    old_and_new_seq: Mapped[str | None] = mapped_column(String(20))
    # 신구법 데이터가 없어 폴백한 경우의 개정문 원문. 화면에 그대로 노출한다.
    raw_clause: Mapped[str | None] = mapped_column(Text)
    source: Mapped[DiffSource] = mapped_column(
        Enum(DiffSource, native_enum=False, length=10, validate_strings=True,
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=DiffSource.api,
        server_default=DiffSource.api.value,
    )
    ordering: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("law_version_id", "article_no", name="uq_article_diff"),
        CheckConstraint("change_type IN ('amend', 'insert', 'delete')", name="chk_change_type"),
        CheckConstraint("source IN ('api', 'parsed', 'raw')", name="chk_source"),
        # raw 행은 전/후 본문 없이 개정문 원문만 가진다 → 정합성 검사에서 제외.
        CheckConstraint(
            "source = 'raw' OR "
            "(change_type = 'amend'  AND before_text IS NOT NULL AND after_text IS NOT NULL) OR "
            "(change_type = 'insert' AND before_text IS NULL     AND after_text IS NOT NULL) OR "
            "(change_type = 'delete' AND before_text IS NOT NULL AND after_text IS NULL)",
            name="chk_diff_text",
        ),
        Index("idx_article_diffs_version", "law_version_id", "ordering"),
    )
