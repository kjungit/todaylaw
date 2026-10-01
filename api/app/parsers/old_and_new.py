"""법제처 신구법 비교(target=oldAndNew) 파서 — 비교표의 1순위 소스.

개정 전/후 조문을 법제처가 직접 준다(`docs/03_API명세.md` 2-5절). 그래서 개정문을
파싱하지 않는다. 구조문목록과 신조문목록이 **같은 순서로 평행하게** 들어오므로
인덱스로 짝을 맞춘다.

⚠️ 응답 필드명은 문서 기반 **추정**이다. 인증키 발급 후 실응답과 대조할 것.
   - 목록 루트/배열 키 (`OldAndNewLawSearch` / `oldAndNew`)
   - 본문 루트 키 (`OldAndNewService`), 조문 원소가 문자열인지 객체인지

신구조문대비표 관례상 신설 조문은 구조문 칸에 `<신 설>`, 삭제 조문은 신조문 칸에
`<삭 제>` 가 들어간다. 이 표식으로 신설/삭제를 판정한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from itertools import zip_longest
from typing import Any

from app.models.enums import ChangeType
from app.parsers.common import as_list, clean, parse_date


@dataclass(slots=True)
class OldAndNewEntry:
    """신구법 목록 1건 = 공포 1건."""

    seq: str  # 신구법일련번호 — 본문 조회 키
    law_id: str | None  # 신구법ID (= 법령ID 로 추정)
    name: str | None
    promulgation_date: date | None
    promulgation_no: str | None
    effective_date: date | None


@dataclass(slots=True)
class OldAndNewArticle:
    label: str
    title: str | None
    before: str | None
    after: str | None
    change_type: ChangeType


@dataclass(slots=True)
class ParsedOldAndNew:
    exists: bool  # 신구법존재여부. N 이면 비교표 없음 → 개정문 원문 폴백
    articles: list[OldAndNewArticle] = field(default_factory=list)


def parse_old_and_new_search(payload: dict[str, Any]) -> list[OldAndNewEntry]:
    root = payload.get("OldAndNewLawSearch") or {}
    entries: list[OldAndNewEntry] = []
    for item in as_list(root.get("oldAndNew")):
        seq = clean(item.get("신구법일련번호"))
        if not seq:
            continue
        entries.append(
            OldAndNewEntry(
                seq=seq,
                law_id=clean(item.get("신구법ID")),
                name=clean(item.get("신구법명")),
                promulgation_date=parse_date(item.get("공포일자")),
                promulgation_no=clean(item.get("공포번호")),
                effective_date=parse_date(item.get("시행일자")),
            )
        )
    return entries


_TAG = re.compile(r"</?[A-Za-z][^>]*>")  # 강조용 HTML 태그. <신 설> 같은 한글 표식은 남긴다.
_INSERTED = re.compile(r"^<\s*신\s*설\s*>$")
_DELETED = re.compile(r"^<\s*삭\s*제\s*>$")
_ARTICLE_HEAD = re.compile(r"^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*\(([^)]*)\))?")


def _text(node: object) -> str | None:
    """조문 원소 → 평문. 문자열이든 `{"content": ...}` 객체든 받는다."""
    if isinstance(node, dict):
        node = node.get("content") or node.get("조문내용") or ""
    text = clean(node)
    if text is None:
        return None
    text = _TAG.sub("", text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return clean("\n".join(line for line in lines if line))


def _head(text: str | None) -> tuple[str | None, str | None]:
    """`제43조의2(검사 유예) …` → (`제43조의2`, `검사 유예`)."""
    if not text:
        return None, None
    m = _ARTICLE_HEAD.match(text)
    if not m:
        return None, None
    label = f"제{m.group(1)}조" + (f"의{m.group(2)}" if m.group(2) else "")
    return label, clean(m.group(3))


def parse_old_and_new_detail(payload: dict[str, Any]) -> ParsedOldAndNew:
    root = payload.get("OldAndNewService") or {}
    if clean(root.get("신구법존재여부")) == "N":
        return ParsedOldAndNew(exists=False)

    olds = as_list((root.get("구조문목록") or {}).get("조문"))
    news = as_list((root.get("신조문목록") or {}).get("조문"))

    articles: list[OldAndNewArticle] = []
    seen: dict[str, int] = {}
    for index, (old_node, new_node) in enumerate(zip_longest(olds, news)):
        before, after = _text(old_node), _text(new_node)
        if before and _INSERTED.match(before):
            before = None
        if after and _DELETED.match(after):
            after = None
        if before is None and after is None:
            continue
        if before == after:
            continue  # 바뀌지 않은 행

        if before is None:
            change = ChangeType.insert
        elif after is None:
            change = ChangeType.delete
        else:
            change = ChangeType.amend

        label, title = _head(after)
        if label is None:
            label, title = _head(before)
        label = label or f"조문 {index + 1}"
        # 한 조문이 여러 행(항 단위)으로 쪼개져 오는 경우 라벨이 겹친다.
        seen[label] = seen.get(label, 0) + 1
        if seen[label] > 1:
            label = f"{label} ({seen[label]})"

        articles.append(
            OldAndNewArticle(
                label=label, title=title, before=before, after=after, change_type=change
            )
        )

    return ParsedOldAndNew(exists=bool(articles), articles=articles)


def old_and_new_total(payload: dict[str, Any]) -> int:
    root = payload.get("OldAndNewLawSearch") or {}
    try:
        return int(str(root.get("totalCnt", "0")).strip() or 0)
    except ValueError:
        return 0
