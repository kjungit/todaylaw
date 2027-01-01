from __future__ import annotations

import uuid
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
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, squash_trgm_index
from app.models.enums import ItemType

_item_type = Enum(ItemType, name="item_type", values_callable=lambda e: [m.value for m in e])


class AISummary(Base, TimestampMixin):
    """AI 요약 캐시. 배치로 1회 생성 후 불변, 사용자 요청 시 LLM 호출 없음.

    ★ 가드레일: 시행일·처리상태 같은 **사실 필드는 이 테이블에 컬럼으로 존재하지 않는다.**
    모델 정의 자체가 "AI가 사실을 만들어내지 못하게" 막는 경계다.
    """

    __tablename__ = "ai_summaries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    target_type: Mapped[ItemType] = mapped_column(_item_type, nullable=False)
    target_id: Mapped[str] = mapped_column(String(50), nullable=False)
    easy_name: Mapped[str] = mapped_column(Text, nullable=False)
    one_liner: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    # 영향도 꼬리표 (ai.summarizer.IMPACTS). v5 이전 요약과 모델이 안 준 경우는 NULL.
    impact: Mapped[str | None] = mapped_column(String(10))
    # 살펴볼 점 (ai.summarizer.SummaryResult.concerns). v6 이전 요약과 우려할 점이 없는 개정은 NULL.
    concerns: Mapped[str | None] = mapped_column(Text)
    # 내용 키워드(쉼표로 이음) — SNS 해시태그 · 검색(queries._match)용.
    # 2026-11-24 이전 요약은 NULL (다시 만들지 않는다).
    keywords: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("target_type", "target_id", "prompt_version", name="uq_summary"),
        Index("idx_summaries_target", "target_type", "target_id"),
        squash_trgm_index("idx_summaries_easy_name_trgm", "easy_name"),
        squash_trgm_index("idx_summaries_keywords_trgm", "keywords"),
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)  # kakao|google|dev
    provider_uid: Mapped[str] = mapped_column(String(100), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(100))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("provider", "provider_uid", name="uq_provider_uid"),)


class Reaction(Base, TimestampMixin):
    __tablename__ = "reactions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    target_type: Mapped[ItemType] = mapped_column(_item_type, nullable=False)
    target_id: Mapped[str] = mapped_column(String(50), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reaction: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 1 | -1
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("reaction IN (1, -1)", name="ck_reaction_value"),
        UniqueConstraint("target_type", "target_id", "user_id", name="uq_reaction"),  # 1인 1표
        Index("idx_reactions_target", "target_type", "target_id"),
        Index("idx_reactions_user", "user_id", text("created_at DESC")),
    )


class ReactionCount(Base):
    """비정규화 집계. 매 조회마다 COUNT 하지 않기 위함."""

    __tablename__ = "reaction_counts"

    target_type: Mapped[ItemType] = mapped_column(_item_type, primary_key=True)
    target_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    likes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dislikes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ViewCount(Base):
    """조회수 — KST 일 단위 버킷. 누가 봤는지는 저장하지 않는다(익명 집계만).

    정책(.docs/10_정책.md): 반응수 순위는 금지지만 조회수 기반 '많이 보는 법'은 허용.
    """

    __tablename__ = "view_counts"

    target_type: Mapped[ItemType] = mapped_column(_item_type, primary_key=True)
    target_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # 인기 목록이 "최근 N일" 로 자르므로 day 선두 인덱스가 따로 필요하다
    __table_args__ = (Index("idx_view_counts_day", "day"),)


class SocialToken(Base):
    """SNS(스레드·인스타그램) 게시용 장기 토큰. 행이 있으면 그 채널에 올린다.

    Meta 장기 토큰은 60일짜리라 배치가 주기적으로 갱신해 여기 다시 쓴다 —
    env 에 두면 갱신한 값을 저장할 곳이 없다. 발급은 `app.tools.social_auth`.
    """

    __tablename__ = "social_tokens"

    provider: Mapped[str] = mapped_column(String(20), primary_key=True)  # threads|instagram
    user_id: Mapped[str] = mapped_column(String(50), nullable=False)
    access_token: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AppSetting(Base):
    """재배포 없이 바꾸는 운영 설정 (관리자 페이지 /admin/settings).

    env 값 위에 덮어쓴다(app/runtime_settings.py). 행이 없으면 env 그대로.
    """

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SocialPost(Base):
    """채널별 게시 기록 — 한 법령 버전(또는 의안)이 텔레그램·스레드·인스타 각각에 언제 나갔는지.

    대상은 둘 중 하나다: 법령은 version_id, 의안은 bill_id (CHECK 로 정확히 하나만).
    의안은 발의 소식과 본회의 표결 소식(is_vote)을 따로 한 번씩 올린다.
    (대상, channel) 유일 제약이 선점 역할을 한다: 발송 직전에 INSERT 해 두고 실패하면 지운다.
    law_versions.posted_at 은 텔레그램 발송 시각을 그대로 비추는 열로 남긴다(선별 DM 목록·인덱스).
    """

    __tablename__ = "social_posts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    version_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("law_versions.id", ondelete="CASCADE")
    )
    bill_id: Mapped[str | None] = mapped_column(
        String(50), ForeignKey("bills.bill_id", ondelete="CASCADE")
    )
    is_vote: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # telegram|threads|instagram
    post_id: Mapped[str | None] = mapped_column(String(100))  # 플랫폼이 준 게시물 ID (있으면)
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # 선점만 하고 게시 결과를 아직 못 적은 상태. 오래 남아 있으면 도중에 끊긴 것('확인 필요')
    pending: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (
        UniqueConstraint("version_id", "channel", name="uq_social_post"),
        UniqueConstraint("bill_id", "is_vote", "channel", name="uq_social_post_bill"),
        CheckConstraint(
            "(version_id IS NULL) <> (bill_id IS NULL)", name="ck_social_post_target"
        ),
        Index("idx_social_posts_posted", text("posted_at DESC")),
    )


class PostQueue(Base):
    """올릴 목록 — 관리자가 담아 두고 한 번에 차례로 올린다 (관리자 페이지 /admin/posts).

    고친 본문도 여기 저장돼 창을 닫거나 다른 기기에서 열어도 남는다. 고른 채널에 다 올라가면 지운다.
    """

    __tablename__ = "post_queue"

    target: Mapped[str] = mapped_column(String(60), primary_key=True)  # PostItem.key
    caption: Mapped[str | None] = mapped_column(Text)  # 고친 본문. NULL 이면 올릴 때의 기본 문구
    channels: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    album: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(  # 담은 순서대로 올린다
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SyncRun(Base):
    """배치 실행 이력. '마지막 동기화 시각' 노출과 실패 알림의 근거."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    items_fetched: Mapped[int] = mapped_column(Integer, default=0)
    items_upserted: Mapped[int] = mapped_column(Integer, default=0)
    items_failed: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    cursor_state: Mapped[dict | None] = mapped_column(JSONB)  # 백필 재개용

    __table_args__ = (Index("idx_sync_runs_job", "job_name", text("started_at DESC")),)


class IngestFailure(Base, TimestampMixin):
    """파싱 실패 격리. 버리지 말고 모아뒀다가 재처리."""

    __tablename__ = "ingest_failures"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # law_api|assembly_api
    source_id: Mapped[str | None] = mapped_column(String(50))
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(50))
    error_message: Mapped[str | None] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(nullable=False, default=False)

    __table_args__ = (
        Index(
            "idx_failures_unresolved",
            text("created_at DESC"),
            postgresql_where=text("NOT resolved"),
        ),
    )
