"""법제처 신구법 비교(target=oldAndNew) 파서 — 비교표의 1순위 소스.

개정 전/후 조문을 법제처가 직접 준다(`.docs/03_API명세.md` 2-5절). 그래서 개정문을
파싱하지 않는다. 구조문목록과 신조문목록이 **같은 순서로 평행하게** 들어오므로
인덱스로 짝을 맞춘다.

실응답으로 확인한 형식 (2026-10 법제처 키로 대조):
  · 본문 조회 키는 `MST={신구법일련번호}` (= 새 버전의 법령일련번호). `ID` 로 부르면
    `{"Law": "일치하는 신구법 없습니다."}` 가 온다.
  · 조문 원소는 `{"content": "...", "no": "1"}`. 행은 **항 단위**라 조 머리 없이
    `② …` 로 시작하는 행이 이어진다 → 앞 행의 조를 이어받는다.
  · 바뀐 부분은 `<P>…</P>` 로 감싼다 (태그는 벗긴다).
  · 신설은 구조문 칸이 `<P><신  설></P>`, 삭제는 신조문 칸이 `<P><삭  제></P>`.
  · `(생  략)` ↔ `(현행과 같음)` 짝은 '이 부분은 그대로' 라는 뜻 → 바뀐 행이 아니다.
  · 신구법 데이터가 없으면 `신구법존재여부` 와 기본정보만 오고 조문목록이 없다.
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
_ARTICLE_HEAD = re.compile(r"^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*\(([^)]*)\))?\s*")
# 신구조문대비표에서 '이 부분은 바뀌지 않음' 을 뜻하는 자리표시
_UNCHANGED = re.compile(r"\(\s*(?:생\s*략|현행과\s*같음)\s*\)")
_CIRCLED = re.compile(r"^[\u2460-\u2473]")  # ①~⑳ 항
_ITEM = re.compile(r"^(\d+)\.")  # 1. 2. 호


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


def _head(text: str | None) -> tuple[str | None, str | None, str]:
    """`제43조의2(검사 유예) ② …` → (`제43조의2`, `검사 유예`, `② …`)."""
    if not text:
        return None, None, ""
    m = _ARTICLE_HEAD.match(text)
    if not m:
        return None, None, text
    label = f"제{m.group(1)}조" + (f"의{m.group(2)}" if m.group(2) else "")
    return label, clean(m.group(3)), text[m.end():]


def _paragraph(rest: str) -> str | None:
    """행 본문 첫머리의 항 번호 ② → `제2항`. 없으면 None."""
    m = _CIRCLED.match(rest.strip())
    return f"제{ord(m.group(0)) - 0x2460 + 1}항" if m else None


def _item(rest: str) -> str | None:
    """행 본문 첫머리의 호 번호 `3.` → `제3호`. 없으면 None."""
    m = _ITEM.match(rest.strip())
    return f"제{m.group(1)}호" if m else None


def _unchanged(before: str, after: str) -> bool:
    """같은 문장이거나, 자리표시만 다른 행((생 략) ↔ (현행과 같음))이면 바뀌지 않은 것."""
    if before == after:
        return True
    return _UNCHANGED.sub("〃", before) == _UNCHANGED.sub("〃", after)


def parse_old_and_new_detail(payload: dict[str, Any]) -> ParsedOldAndNew:
    root = payload.get("OldAndNewService") or {}
    if clean(root.get("신구법존재여부")) == "N":
        return ParsedOldAndNew(exists=False)

    olds = as_list((root.get("구조문목록") or {}).get("조문"))
    news = as_list((root.get("신조문목록") or {}).get("조문"))

    articles: list[OldAndNewArticle] = []
    seen: dict[str, int] = {}
    # 행은 조 → 항 → 호 순으로 쪼개져 온다. 머리가 없는 행은 위 단계를 이어받는다.
    article: str | None = None
    title: str | None = None
    paragraph = ""
    for index, (old_node, new_node) in enumerate(zip_longest(olds, news)):
        before, after = _text(old_node), _text(new_node)
        if before and _INSERTED.match(before):
            before = None
        if after and _DELETED.match(after):
            after = None

        # 조·항 머리는 바뀌지 않은 행에도 나온다 — 건너뛰기 전에 먼저 갱신한다.
        head, head_title, rest = _head(after)
        if head is None:
            head, head_title, rest = _head(before)
        if head is not None:
            article, title, paragraph = head, head_title, ""
        else:
            rest = after or before or ""
        item = ""
        if (found := _paragraph(rest)) is not None:
            paragraph = found
        elif (found := _item(rest)) is not None:
            item = found

        if before is None and after is None:
            continue
        if before is not None and after is not None and _unchanged(before, after):
            continue

        if before is None:
            change = ChangeType.insert
        elif after is None:
            change = ChangeType.delete
        else:
            change = ChangeType.amend

        label = f"{article}{paragraph}{item}" if article else f"조문 {index + 1}"
        # 같은 항이 여러 행에 걸치는 경우(호·목 단위) 라벨이 겹친다.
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
