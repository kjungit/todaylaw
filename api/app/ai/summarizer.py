"""AI 요약 인터페이스.

경계 원칙 (`.docs/00_최종정리.md` 7절):

    AI가 생성          | AI가 절대 건드리지 않음
    ------------------|---------------------------------------
    쉬운 이름          | 정식 법령명·법안명
    한 줄 설명         | 시행일·공포일·발의일
    해설 본문          | 처리 상태 / 소관부처·위원회·발의자
                      | 개정 전/후 비교표 (원문 발췌)

그래서 `SummaryContext` 에는 사실 데이터가 **입력으로만** 들어가고,
`SummaryResult` 에는 사실 필드가 **아예 없다.** 타입 자체가 경계다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from app.models.enums import ItemType


@dataclass(slots=True)
class DiffPair:
    """개정 전/후 원문 발췌. AI에게는 입력으로만 준다."""

    article_label: str
    before: str | None
    after: str | None


@dataclass(slots=True)
class SummaryContext:
    target_type: ItemType
    target_id: str
    official_name: str
    short_name: str | None = None
    # 법령구분명(법률/대통령령/총리령·부령 …). 법률용/하위법령용 프롬프트 분기에 쓴다.
    law_kind: str | None = None
    # 하위법령이면 모법 한 줄. 모법 맥락 없이 시행령만 요약하면 의미 없는 문장이 나온다.
    parent_law: str | None = None
    revision_type: str | None = None
    dept_name: str | None = None
    committee: str | None = None
    effective_date: date | None = None
    propose_date: date | None = None
    # 의안: 제안이유 및 주요내용
    source_text: str | None = None
    diffs: list[DiffPair] = field(default_factory=list)
    # 신구법 데이터가 없을 때의 개정문 원문. 변경 범위를 단정하지 않도록 프롬프트에서 지시한다.
    raw_clauses: list[str] = field(default_factory=list)

    @property
    def is_subordinate(self) -> bool:
        """시행령·시행규칙 등 하위법령인가."""
        return self.target_type == ItemType.law and bool(self.law_kind) and self.law_kind != "법률"

    @property
    def has_material(self) -> bool:
        """요약할 재료가 있는가.

        제안이유가 비어 있으면 AI가 만들어낼 근거가 없다. 억지로 생성하면 환각이 난다.
        → 이 경우 요약을 건너뛰고 정식명칭만 노출한다.
        """
        if self.source_text and self.source_text.strip():
            return True
        if any(d.before or d.after for d in self.diffs):
            return True
        return any(c.strip() for c in self.raw_clauses)


# 영향도 꼬리표 — 누구에게 체감되는 변화인가. 피드 배지와 관리자 "생활 밀접만 보기"에 쓴다.
#   life 국민 생활 / business 사업자·특정 직군 / public 행정·공공기관 내부
#   formal 용어·조문 정리(체감 변화 없음)
IMPACTS = ("life", "business", "public", "formal")


@dataclass(slots=True)
class SummaryResult:
    easy_name: str
    one_liner: str
    summary: str
    model: str
    prompt_version: str
    impact: str | None = None  # IMPACTS 중 하나. 모델이 안 주거나 엉뚱한 값이면 None
    # 살펴볼 점(v6~) — 새로 생기는 부담·제재, 기준이 모호해 다툼이 될 수 있는 부분. 1~2문장.
    # 자료에 드러난 제도에서 따라 나오는 것만, 찬반 없이. 우려할 점이 없는 형식 개정은 None.
    concerns: str | None = None
    # 내용 키워드 최대 3개 — SNS 해시태그용. 프롬프트 버전은 그대로라(기존 요약 재생성 없음)
    # 이 필드가 생긴 뒤 새로 만든 요약에만 있다.
    keywords: tuple[str, ...] = ()


class Summarizer(Protocol):
    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        """재료가 없으면 None 을 반환한다. 절대 지어내지 않는다."""
        ...


def fallback_easy_name(ctx: SummaryContext) -> str:
    """쉬운 이름 폴백.

    함정 6: `법령약칭명` 은 자주 빈 값이다. 약칭 → 정식명 순으로 내려간다.
    """
    return ctx.short_name or ctx.official_name
