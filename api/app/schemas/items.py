"""API 응답 스키마.

★ 핵심 설계: **사실(fact)과 AI 생성물(ai)을 필드로 분리**해서 내려보낸다.
프론트는 `ai` 블록에만 면책 표기를 자동 부착하면 되고, `ai` 가 null 이면
정식명칭만 노출한다. 이 경계를 응답 구조에 박아 두어야 나중에 사고가 안 난다.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import BillStatus, ChangeType, DiffSource, ItemType, LawRelation


class ReactionCounts(BaseModel):
    likes: int = 0
    dislikes: int = 0


class AIBrief(BaseModel):
    """AI가 생성한 것. 전부 면책 표기 대상.

    목록용이라 쉬운 이름과 한 줄만 싣는다. 해설 본문(`summary`)은 수백 자라 목록에 실으면
    하루 수백 건이 몰리는 날 응답이 MB 단위가 된다 — 상세(`AIFields`)에만.
    """

    easy_name: str
    one_liner: str
    # 영향도: life 생활 / business 사업자·직군 / public 행정 내부 / formal 형식 정비. 옛 요약은 None
    impact: str | None = None
    # 살펴볼 점: 시행되면 문제가 되거나 우려될 수 있는 점 1~2문장, 110자 이내 (v6~). 없으면 None.
    # 목록에도 싣는다 — 피드 카드와 상세 상단(한 줄 정리 아래)에 함께 보여 준다.
    concerns: str | None = None
    model: str
    prompt_version: str


class AIFields(AIBrief):
    """상세용 — 해설 본문까지."""

    summary: str


class LawFact(BaseModel):
    """법제처 원본값. AI가 절대 건드리지 않는다."""

    model_config = ConfigDict(from_attributes=True)

    law_id: str
    official_name: str
    short_name: str | None = None
    law_type: str | None = None
    dept_name: str | None = None
    dept_code: str | None = None
    revision_type: str | None = None
    effective_date: date
    promulgation_date: date | None = None
    expiry_date: date | None = None
    is_current: bool
    source_url: str | None = None


class BillFact(BaseModel):
    """국회 원본값."""

    model_config = ConfigDict(from_attributes=True)

    bill_id: str
    bill_no: str | None = None
    official_name: str
    assembly_term: int | None = None
    propose_date: date
    committee: str | None = None
    proc_date: date | None = None
    # 국회 입법예고 의견 마감일 (그날까지 접수). 입법예고를 하지 않았거나 모르면 None.
    notice_end_date: date | None = None
    status: BillStatus
    # 매핑 실패 시 사후 재매핑이 가능하도록 원본 문자열도 함께 내려준다.
    raw_proc_result: str | None = None
    source_url: str | None = None
    # 목록 표기 그대로("홍길동의원 등 12인" / "정부"). 발의자 명단이 없을 때 이 값을 보여준다.
    proposer: str | None = None
    proposer_kind: str | None = None


class ProposerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    member_name: str
    party: str | None = None
    is_primary: bool


class DiffRow(BaseModel):
    """개정 전/후 비교표 한 줄. **AI 생성이 아니라 원문 발췌**다."""

    article_label: str
    article_title: str | None = None
    before: str | None
    after: str | None
    change_type: ChangeType


class LawHistoryEntry(BaseModel):
    """개정 이력 한 줄 — 같은 법령의 버전 목록."""

    effective_date: date
    revision_type: str | None = None
    is_current: bool


class RelatedLaw(BaseModel):
    """관련 법령 한 건 — 모법 또는 하위법령. 시행일은 그 법령의 최신 버전 기준."""

    law_id: str
    name: str
    law_type: str | None = None
    relation: LawRelation
    effective_date: date | None = None


class RelatedLaws(BaseModel):
    """법률/시행령/시행규칙은 각자 다른 날 시행된다. 상세에서 서로를 가리켜 맥락을 준다."""

    parents: list[RelatedLaw] = []  # ↑ 상위 법령
    children: list[RelatedLaw] = []  # ↓ 하위 법령


class BillProgress(BaseModel):
    """심사 경과 — 국회 원본 날짜와 결과 문자열. 본회의 처리일 · 결과는 `fact` 에 있다."""

    model_config = ConfigDict(from_attributes=True)

    committee_date: date | None = None  # 회부
    committee_present_date: date | None = None  # 상정
    committee_proc_date: date | None = None  # 처리
    committee_result: str | None = None
    # 법제사법위원회 체계·자구 심사
    law_submit_date: date | None = None
    law_present_date: date | None = None
    law_proc_date: date | None = None
    law_result: str | None = None
    # 재의 요구로 다시 한 본회의 표결
    revote_date: date | None = None
    revote_result: str | None = None
    gov_transfer_date: date | None = None
    promulgation_date: date | None = None
    promulgation_no: str | None = None
    # 공포된 법령 — 이 서비스에 있으면 law_id 와 시행일, 없으면 법제처 주소만
    law_id: str | None = None
    law_url: str | None = None
    effective_date: date | None = None


class ParentRef(BaseModel):
    """하위법령 카드의 모법 한 줄 — 「자동차관리법」(9.21 시행)의 세부 규정."""

    law_id: str
    name: str
    effective_date: date | None = None


class ChangePreview(BaseModel):
    """바뀐 구간만 잘라낸 발췌 (피드 본문). 원문 그대로이므로 사실 데이터다."""

    before: str | None = None  # 신설이면 null
    after: str | None = None  # 삭제면 null


class ChangeInfo(BaseModel):
    """이 버전에서 바뀐 곳 — 피드 게시물 본문. AI 요약이 없어도 무엇이 바뀌는지 보여준다."""

    count: int  # 비교표 행 수 (조·항·호 단위)
    source: DiffSource | None = None  # api: 신구법 비교 / raw: 개정문 원문
    preview: ChangePreview | None = None


class LawItem(BaseModel):
    type: ItemType = ItemType.law
    fact: LawFact
    ai: AIBrief | None = None
    reactions: ReactionCounts = ReactionCounts()
    # 하위법령이면 모법. 법률이거나 매칭 실패면 null.
    parent: ParentRef | None = None
    change: ChangeInfo | None = None


class LawPost(BaseModel):
    """피드 게시물 1개 — 법령 + 같은 날 시행되는 하위법령(스레드 답글)."""

    item: LawItem
    children: list[LawItem] = []


class LawBundle(BaseModel):
    """한 게시물로 묶는 정비성 개정 — 하루 수백 건이 쏟아지는 날 피드가 묻히지 않게."""

    kind: str  # other_amendment(타법개정) | organization(직제)
    title: str
    count: int = 0  # 묶음 전체 건수. `limit` 으로 items 를 잘라도 그대로다
    items: list[LawItem] = []


class LawDay(BaseModel):
    """하루치 시행 목록. 법률 우선 노출 + 같은 날 하위법령은 답글, 타법개정·직제는 묶음
    (.docs/06 4절).

    같은 법령은 한 번만 싣는다 — 예전에는 `main`/`folded` 에 같은 항목을 한 벌 더 실어
    하루 300건이 몰린 날 응답이 1MB 를 넘었다 (Next 데이터 캐시 한도 2MB 초과, 2026-10-11).
    """

    date: date
    total: int
    posts: list[LawPost] = []
    bundles: list[LawBundle] = []


class Shortcut(BaseModel):
    """홈 바로가기 — 오늘 / 3일 후 / 일주일 후."""

    offset: int
    date: date
    count: int


class BillLead(BaseModel):
    """피드 게시물 머리 — 대표발의자와 정당 (발의자 명단에서)."""

    name: str
    party: str | None = None
    count: int  # 대표 + 공동 발의자 수


class VoteTally(BaseModel):
    """본회의 표결 합계. 불참 = 재적 − 투표."""

    vote_date: date | None = None
    member_total: int | None = None
    yes: int = 0
    no: int = 0
    abstain: int = 0
    absent: int = 0


class PartyVote(BaseModel):
    """정당별 표결 — 표결 당시 소속 기준."""

    party: str
    yes: int = 0
    no: int = 0
    abstain: int = 0
    absent: int = 0


class MemberVote(BaseModel):
    name: str
    party: str | None = None
    district: str | None = None
    result: str  # yes | no | abstain | absent | unknown


class BillVoteOut(VoteTally):
    """의원별 표결은 국회 기록 그대로. 받기 전이면 parties · members 가 비어 있다."""

    parties: list[PartyVote] = []
    members: list[MemberVote] = []


class BillItem(BaseModel):
    type: ItemType = ItemType.bill
    fact: BillFact
    ai: AIBrief | None = None
    reactions: ReactionCounts = ReactionCounts()
    lead: BillLead | None = None  # 의원 발의만. 정부·위원장 제출은 fact.proposer 로 표시
    reason_preview: str | None = None  # 제안이유 앞부분 (원문 발췌)
    tally: VoteTally | None = None  # 통과 법안 목록에서만 — 본회의 표결 합계


class LawDetail(LawItem):
    ai: AIFields | None = None
    # 신구법 데이터가 없으면 비어 있다. 빈 배열이 정상 경로다.
    diff: list[DiffRow] = []
    diff_count: int = 0  # 비교표 전체 행 수. `diff_limit` 으로 diff 를 잘라도 그대로다
    # 'api' 면 "법제처 자동생성·참고용" 고지를 붙인다. 'raw' 면 비교표 대신 개정문 원문.
    diff_source: DiffSource | None = None
    raw_clauses: list[str] = []
    history: list[LawHistoryEntry] = []
    related: RelatedLaws = RelatedLaws()
    bills: list[BillItem] = []  # 이 법을 고치려는 발의 법안 (최근순, 최대 LAW_BILLS_LIMIT)
    bill_count: int = 0


class TargetLaw(BaseModel):
    """법안이 고치려는 법 — 의안명에서 뽑는다."""

    name: str
    kind: str  # 일부개정 | 전부개정 | 폐지
    law_id: str | None = None  # 이 서비스에 적재된 법령이면 상세로 링크


class BillDetail(BillItem):
    ai: AIFields | None = None
    target: TargetLaw | None = None  # 제정법률안이면 없음
    proposers: list[ProposerOut] = []
    proposal_reason: str | None = None
    progress: BillProgress
    vote: BillVoteOut | None = None  # 본회의 표결 (전자투표 기록이 있는 의안만)


class DateGroup(BaseModel):
    """날짜별 묶음. 시행일은 매월 1일에 몰리므로 날짜 그룹이 주 표현이다."""

    date: date
    count: int
    items: list[LawItem | BillItem] = []


class PassedOut(BaseModel):
    """통과 법안 — 본회의 처리일별 묶음. `total` 은 대수 전체 통과 건수."""

    total: int
    groups: list[DateGroup] = []


class NoticesOut(BaseModel):
    """의견을 받는 중인 입법예고 — 마감일별 묶음(마감이 가까운 날 먼저). 묶음의 `date` 는 마감일."""

    total: int
    groups: list[DateGroup] = []


class PetitionOut(BaseModel):
    """국회 청원. 동의 수는 국민동의청원만 있다."""

    petition_id: str
    petition_no: str | None = None
    name: str
    kind: str | None = None  # 국민동의 | 의원소개
    petitioner: str | None = None
    introducer: str | None = None
    agree_count: int | None = None
    received_date: date
    pending: bool
    committee: str | None = None
    committee_date: date | None = None
    result: str | None = None  # 처리 완료면 최종 결과(본회의 결과가 있으면 그것, 없으면 위원회)
    result_date: date | None = None
    source_url: str | None = None


class PetitionList(BaseModel):
    total: int
    pending: int  # 심사 중 전체
    done: int  # 처리 완료 전체
    items: list[PetitionOut] = []


class CalendarDay(BaseModel):
    date: date
    count: int


class UpcomingDay(BaseModel):
    """곧 시행 위젯 한 줄 — 시행일 · 건수 · 그날 대표 법령 이름."""

    date: date
    count: int
    title: str | None = None  # 쉬운 이름, 없으면 정식 명칭
    law_id: str | None = None


class SitemapLaw(BaseModel):
    law_id: str
    effective_date: date


class SitemapBill(BaseModel):
    bill_id: str
    propose_date: date


class SitemapOut(BaseModel):
    """사이트맵 재료 — 주소를 만들 키만."""

    laws: list[SitemapLaw] = []
    dates: list[date] = []
    bills: list[SitemapBill] = []
    depts: list[str] = []


class CalendarOut(BaseModel):
    year: int
    month: int
    total: int
    days: list[CalendarDay]


class DeptOut(BaseModel):
    dept_code: str | None
    dept_name: str | None
    count: int


class BillCounts(BaseModel):
    today: int
    # 주 · 달은 오늘이 아니라 latest_date 가 속한 주(월요일부터) · 달 — 월요일 · 1일에도 비지 않게
    week: int
    month: int
    # 국회 오픈 API 는 의안정보시스템보다 하루쯤 늦게 반영된다 — '오늘' 대신 쓰는 최근 발의일
    latest_date: date | None = None
    latest_count: int = 0


class DeptLaw(BaseModel):
    """부처 목록의 '최근 / 예정' 한 줄."""

    law_id: str
    title: str  # AI 쉬운 이름, 없으면 정식명칭
    effective_date: date


class DeptSummary(BaseModel):
    """부처 목록 한 행 — 이번 달 시행 많은 순."""

    dept_code: str
    dept_name: str
    month_count: int  # 기준일이 속한 달에 시행되는 건수
    upcoming_count: int  # 기준일 다음 날 ~ +DEPT_WINDOW_DAYS
    recent: DeptLaw | None = None  # 기준일까지 가장 최근 시행
    next: DeptLaw | None = None  # 기준일 이후 가장 가까운 시행


class ReactionIn(BaseModel):
    target_type: ItemType
    target_id: str = Field(min_length=1, max_length=50, pattern=r"^[\w-]+$")
    reaction: int  # 1 | -1 | 0(취소)


class ViewIn(BaseModel):
    """조회수 비콘 — 익명이라 식별자는 받지 않는다."""

    target_type: ItemType
    target_id: str = Field(min_length=1, max_length=50, pattern=r"^[\w-]+$")


class PopularItem(BaseModel):
    id: str
    title: str
    views: int


class PopularOut(BaseModel):
    """최근 N일 조회수 상위 — '지금 많이 보는 법' 티커."""

    laws: list[PopularItem]
    bills: list[PopularItem]


class ReactionOut(BaseModel):
    target_type: ItemType
    target_id: str
    my_reaction: int | None
    counts: ReactionCounts


class MyReactionOut(ReactionOut):
    """마이페이지 '내 반응' 목록 — 제목을 붙여 재조회 없이 바로 그린다."""

    title: str | None
    reacted_at: datetime


class SyncStatus(BaseModel):
    """'마지막 동기화 시각' — 배치가 조용히 죽는 것을 사용자가 눈치챌 수 있게 노출한다."""

    job_name: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    items_upserted: int
    items_failed: int
    error_message: str | None


class SyncHealth(BaseModel):
    data_source: str
    ai_provider: str
    runs: list[SyncStatus]
    stale: bool


class SearchOut(BaseModel):
    """검색 결과. 법령은 법령당 한 건(다가올 시행 버전, 없으면 가장 최근 버전)."""

    q: str
    law_total: int
    bill_total: int
    laws: list[LawItem] = []
    bills: list[BillItem] = []
