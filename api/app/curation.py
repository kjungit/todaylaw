"""하루 목록 큐레이션 — 법률 우선 노출, 같은 날 하위법령·직제는 접는다.

하루 시행 건수가 많아 보이는 건 법률 1건이 바뀌면 시행령·시행규칙도 함께 바뀌기 때문이다.
모두 평평하게 늘어놓으면 정작 법률이 묻힌다. 규칙(`docs/06_디자인.md` 4절):

    법률                                  → 그대로 노출
    하위법령, 모법이 **같은 날** 시행       → 접음 (모법 카드가 대표)
    하위법령, 모법 없음 / 다른 날 시행      → 그대로 노출 (대표가 될 모법이 없다)
    직제·조직 규정                         → 접음 (법령명에 "직제" 포함으로 1차 필터)

접는 건 같은 날짜 안에서만이다. 날짜가 다르면 각자 자기 날짜에 독립적으로 뜬다.
"""

from __future__ import annotations

from datetime import date

from app.schemas.items import DeptLaw, DeptSummary, LawBundle, LawItem, LawPost


def is_organization_rule(item: LawItem) -> bool:
    return "직제" in item.fact.official_name


def split_day(items: list[LawItem]) -> tuple[list[LawItem], list[LawItem]]:
    """하루치 목록 → (노출, 접힘). 입력 순서를 유지한다."""
    same_day = {item.fact.law_id for item in items}
    main: list[LawItem] = []
    folded: list[LawItem] = []
    for item in items:
        if is_organization_rule(item):
            folded.append(item)
        elif item.parent is not None and item.parent.law_id in same_day:
            folded.append(item)
        else:
            main.append(item)
    # 법률을 위로. 같은 그룹 안에서는 입력 순서를 유지한다(stable sort).
    main.sort(key=lambda item: item.fact.law_type != "법률")
    return main, folded


# --- 피드 ---------------------------------------------------------------------

OTHER_AMENDMENT = "타법개정"
_REVISION_RANK = {"제정": 0, "전부개정": 1, "일부개정": 2}


def build_feed(items: list[LawItem]) -> tuple[list[LawPost], list[LawBundle]]:
    """하루치 목록 → 피드 게시물 + 묶음.

    · 하위법령은 같은 날 모법 게시물의 답글(children)로 붙인다.
    · 타법개정(다른 법이 바뀌며 명칭 등만 정비)은 게시물 하나로 묶는다. 하루 178건이 몰리기도 한다.
    · 직제 규정도 묶는다.
    · 게시물 순서: 법률 → 제정·전부개정 → 바뀐 곳이 많은 순.
    """
    main, folded = split_day(items)
    by_id: dict[str, LawPost] = {}
    posts: list[LawPost] = []
    amendments: list[LawItem] = []
    organization: list[LawItem] = []

    for item in main:
        if item.fact.revision_type == OTHER_AMENDMENT:
            amendments.append(item)
            continue
        post = LawPost(item=item)
        posts.append(post)
        by_id[item.fact.law_id] = post

    bundled = {i.fact.law_id: amendments for i in amendments}
    for item in folded:
        if is_organization_rule(item):
            organization.append(item)
            continue
        parent_id = item.parent.law_id if item.parent else None
        if parent_id in by_id:
            by_id[parent_id].children.append(item)
        elif parent_id in bundled:
            bundled[parent_id].append(item)  # 모법이 타법개정이면 하위법령도 같은 묶음
        else:
            post = LawPost(item=item)
            posts.append(post)
            by_id[item.fact.law_id] = post

    posts.sort(key=_post_rank)
    bundles: list[LawBundle] = []
    if amendments:
        bundles.append(
            LawBundle(
                kind="other_amendment",
                title=f"다른 법 개정에 따른 정비 {len(amendments)}건",
                count=len(amendments),
                items=amendments,
            )
        )
    if organization:
        bundles.append(
            LawBundle(
                kind="organization",
                title=f"직제·조직 개편 {len(organization)}건",
                count=len(organization),
                items=organization,
            )
        )
    return posts, bundles


def _post_rank(post: LawPost) -> tuple[int, int, int]:
    fact = post.item.fact
    change = post.item.change.count if post.item.change else 0
    return (
        fact.law_type != "법률",
        _REVISION_RANK.get(fact.revision_type or "", 3),
        -change,
    )


FRAGMENT_CONTEXT = 18  # 바뀐 구간 앞뒤로 남길 글자 수
FRAGMENT_MAX = 90


def diff_fragment(before: str | None, after: str | None) -> tuple[str | None, str | None]:
    """바뀐 구간만 남긴다 — '제3조(…) ①누구든지 …「형사소송법」…' 에서 공통 앞뒤를 걷어낸다.

    앞뒤로 FRAGMENT_CONTEXT 글자를 남기고, 잘린 쪽에는 '…' 를 붙인다.
    신설(before 없음)·삭제(after 없음)는 있는 쪽 앞부분만.
    """
    if not before or not after:
        return _clip(before), _clip(after)
    start = 0
    limit = min(len(before), len(after))
    while start < limit and before[start] == after[start]:
        start += 1
    end = 0
    while (
        end < limit - start
        and before[len(before) - 1 - end] == after[len(after) - 1 - end]
    ):
        end += 1
    lo = _word_start(before, max(0, start - FRAGMENT_CONTEXT), start)
    return (
        _window(before, lo, len(before) - end + FRAGMENT_CONTEXT),
        _window(after, lo, len(after) - end + FRAGMENT_CONTEXT),
    )


def _word_start(text: str, lo: int, limit: int) -> int:
    """단어 중간에서 시작하지 않도록 lo 를 다음 공백 뒤로 민다 (바뀐 지점 limit 은 넘지 않는다)."""
    if lo == 0 or text[lo - 1].isspace():
        return lo
    space = text.find(" ", lo, limit)
    return space + 1 if space != -1 else lo


def _window(text: str, lo: int, hi: int) -> str:
    hi = min(len(text), hi)
    piece = text[lo:hi].strip()
    if len(piece) > FRAGMENT_MAX:
        piece = piece[:FRAGMENT_MAX].rstrip()
        hi = len(text) + 1  # 뒤를 잘랐다
    return ("…" if lo > 0 else "") + piece + ("…" if hi < len(text) else "")


def _clip(text: str | None) -> str | None:
    if not text:
        return None
    text = text.strip()
    return text if len(text) <= FRAGMENT_MAX else text[:FRAGMENT_MAX].rstrip() + "…"


# --- AI 요약 순서 -------------------------------------------------------------

_LAW_TYPE_RANK = {"법률": 0, "대통령령": 1}
UPCOMING_DAYS = 7


def summary_rank(
    *,
    effective: date,
    today: date,
    name: str,
    law_type: str | None,
    revision_type: str | None,
    change_count: int,
    folded_under_parent: bool,
) -> tuple:
    """요약할 순서 — 작을수록 먼저. 무료 한도(하루 20건)를 사람들이 실제로 보는 화면부터 쓴다.

    1. 피드에서 묶음·답글로 접히는 것(타법개정·직제·같은 날 모법이 있는 하위법령)은 맨 뒤
    2. 날짜: 오늘 → 7일 안(가까운 순) → 그 뒤(가까운 순) → 이미 지난 것(최근 순)
    3. 같은 날 안에서는 피드 순서: 법률 → 제정·전부개정 → 바뀐 곳이 많은 순
    """
    demoted = (
        revision_type == OTHER_AMENDMENT or "직제" in name or folded_under_parent
    )
    days = (effective - today).days
    if days == 0:
        bucket, distance = 0, 0
    elif 0 < days <= UPCOMING_DAYS:
        bucket, distance = 1, days
    elif days > UPCOMING_DAYS:
        bucket, distance = 2, days
    else:
        bucket, distance = 3, -days
    return (
        demoted,
        bucket,
        distance,
        _LAW_TYPE_RANK.get(law_type or "", 2),
        _REVISION_RANK.get(revision_type or "", 3),
        -change_count,
    )


# --- 부처 목록 ---------------------------------------------------------------

DEPT_WINDOW_DAYS = 90  # 부처 목록이 보는 범위: 기준일 ±90일


def summarize_departments(rows: list[tuple[str, str, LawItem]], today: date) -> list[DeptSummary]:
    """(부처코드, 부처명, 시행 항목) → 부처별 이번 달·예정 건수와 최근/다음 시행 1건.

    공동 소관(`"1290000,1451000"`)은 호출 쪽에서 부처마다 한 행씩 풀어서 넘긴다.
    이번 달 시행이 많은 순, 같으면 예정이 많은 순, 그다음 이름순.
    """
    by_code: dict[str, DeptSummary] = {}
    for code, name, item in rows:
        effective = item.fact.effective_date
        summary = by_code.setdefault(
            code, DeptSummary(dept_code=code, dept_name=name, month_count=0, upcoming_count=0)
        )
        if (effective.year, effective.month) == (today.year, today.month):
            summary.month_count += 1
        entry = DeptLaw(
            law_id=item.fact.law_id,
            title=item.ai.easy_name if item.ai else item.fact.official_name,
            effective_date=effective,
        )
        if effective > today:
            summary.upcoming_count += 1
            if summary.next is None or effective < summary.next.effective_date:
                summary.next = entry
        elif summary.recent is None or effective > summary.recent.effective_date:
            summary.recent = entry
    return sorted(
        by_code.values(), key=lambda d: (-d.month_count, -d.upcoming_count, d.dept_name)
    )
