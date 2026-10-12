"""조문별 시행일 — 비교표를 '그날 시행되는 조항' 으로 좁힌다.

법제처 신구법 비교표는 **공포 단위**다. 한 번에 공포된 개정이라도 조항마다 시행일이 다를 수
있어서, 비교표를 그대로 붙이면 그 시행일에 바뀌지 않는 조항까지 보인다
(2026-10-10 원본 대조에서 시행예정 샘플의 20%).

조항별 시행일은 본문 기본정보의 `조문시행일자문자열` 에 있다. 실응답으로 확인한 형식
(2026-10-11, 시행예정 법령 200건 표본):
  · 구분자 없이 이어 붙는다 — `20260923:제3조20260926:제12조`.
  · 한 날짜에 여러 조항은 쉼표로 — `20260616:제5조제1항,제15조제1항 후단`.
  · **예외만** 적는다. 여기 없는 조항은 기본정보 `시행일자` (target=law 기준, 그 공포의
    본 시행일)에 시행된다. 표본의 38%가 이 문자열을 가졌다.
  · 위치는 `제N조(의M)(제N항)(제N호(의M))(가목)` 에 `단서` · `후단` · `각 호 외의 부분`
    같은 꼬리가 붙기도 한다. 범위(`부터 … 까지`) 표기는 표본에 없었다.

판정은 보수적으로 한다 — 조항 일부만 걸치거나(꼬리 · 목 단위) 위치를 못 읽으면 남긴다.
더 보여 주는 쪽이 사실과 다른 '빠짐' 보다 낫다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from app.parsers.common import clean, parse_date

if TYPE_CHECKING:
    from app.parsers.old_and_new import OldAndNewArticle

_ARTICLE_DATES = re.compile(r"(\d{8}):(.*?)(?=\d{8}:|$)", re.S)
# 위치 머리. 나머지(목 · 단서 · 후단 …)는 '일부' 표시로만 쓴다.
_LOCATION = re.compile(
    r"^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?"
    r"(?:\s*제\s*(\d+)\s*항)?"
    r"(?:\s*제\s*(\d+)\s*호(?:\s*의\s*(\d+))?)?"
)

# (조, 항, 호). 비어 있는 단계는 None — '그 아래 전부'.
_Path = tuple[str, str | None, str | None]


@dataclass(slots=True)
class ArticleSchedule:
    """한 공포의 시행 계획. `main` 은 예외가 아닌 조항의 시행일."""

    main: date | None
    exceptions: dict[date, list[str]] = field(default_factory=dict)


def parse_article_dates(text: object) -> dict[date, list[str]]:
    """`조문시행일자문자열` → {시행일: [조항 표기, …]}."""
    out: dict[date, list[str]] = {}
    for day, spans in _ARTICLE_DATES.findall(clean(text) or ""):
        parsed = parse_date(day)
        if parsed is None:
            continue
        items = [s.strip() for s in spans.split(",") if s.strip()]
        out.setdefault(parsed, []).extend(items)
    return out


def _path(text: str) -> tuple[_Path, bool] | None:
    """위치 표기 → (경로, 일부인가). 못 읽으면 None."""
    m = _LOCATION.match(text.strip())
    if not m:
        return None
    article = m.group(1) + (f"의{m.group(2)}" if m.group(2) else "")
    item = m.group(4) + (f"의{m.group(5)}" if m.group(5) else "") if m.group(4) else None
    partial = bool(text.strip()[m.end():].strip())
    return (article, m.group(3), item), partial


def _relation(token: _Path, partial: bool, row: _Path) -> str:
    """조항 표기가 비교표 행을 'cover'(전부) / 'overlap'(일부) / 'none'(무관) 중 무엇으로 덮는가."""
    covers = True
    for want, have in zip(token, row, strict=True):
        if want is None:
            continue
        if have is None:
            covers = False  # 행이 더 넓다 (예: 행은 항 전체, 표기는 그 항의 호 하나)
        elif want != have:
            return "none"
    return "cover" if covers and not partial else "overlap"


def _row_path(label: str) -> _Path | None:
    # 비교표 라벨은 `제15조의2제1항제3호` 꼴이고, 같은 항이 여러 행이면 ` (2)` 가 붙는다.
    parsed = _path(label.split(" (")[0])
    return parsed[0] if parsed else None


def effective_on(
    articles: list[OldAndNewArticle], day: date, schedule: ArticleSchedule
) -> list[OldAndNewArticle]:
    """`day` 에 시행되는 비교표 행만. 예외가 없거나 판정할 수 없으면 그대로 돌려준다."""
    if not schedule.exceptions:
        return articles
    tokens = [
        (when, parsed)
        for when, spans in schedule.exceptions.items()
        for span in spans
        if (parsed := _path(span)) is not None
    ]
    is_main = schedule.main == day
    if not is_main and day not in schedule.exceptions:
        return articles  # 이 시행일이 문자열 어디에도 없다 — 좁힐 근거가 없다

    kept: list[OldAndNewArticle] = []
    for article in articles:
        row = _row_path(article.label)
        if row is None:
            if is_main:
                kept.append(article)
            continue
        relations = [(when, _relation(path, partial, row)) for when, (path, partial) in tokens]
        today = any(when == day and rel != "none" for when, rel in relations)
        if is_main:
            moved = any(when != day and rel == "cover" for when, rel in relations)
            if today or not moved:
                kept.append(article)
        elif today:
            kept.append(article)
    # 하나도 안 남으면 표기와 라벨이 어긋난 것이다 — 비우기보다 전체를 보여 준다.
    return kept or articles
