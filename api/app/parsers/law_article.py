"""법제처 법령 본문(lawService.do) 파서 — 조문 평문화.

조문은 `제3조의2` 같은 **가지번호**가 있고, 항/호/목이 중첩 배열이다.
DB에는 조문 단위 1행으로 저장하므로 하위 구조를 평문화(flatten)하는 규칙을 여기 고정한다.

평문화 규칙:
  1. `조문내용` 을 첫 줄로 둔다.
  2. `항[].항내용` 을 순서대로 이어 붙인다.
  3. 항 아래 `호[].호내용`, 호 아래 `목[].목내용` 도 같은 방식으로 재귀 병합한다.
  4. 각 단위는 개행 1개로 구분한다(원문 들여쓰기는 보존하지 않는다).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.parsers.common import as_list, clean, parse_date
from app.parsers.effective import ArticleSchedule, parse_article_dates

# (하위 노드 키, 내용 키) — 항 → 호 → 목 순으로 재귀한다.
_NESTED = (("항", "항내용"), ("호", "호내용"), ("목", "목내용"))


@dataclass(slots=True)
class ParsedArticle:
    article_no: str
    article_sub_no: str
    title: str | None
    content: str
    ordering: int


@dataclass(slots=True)
class ParsedLawBody:
    law_id: str | None
    serial_no: str | None
    name: str | None
    effective_date: date | None
    articles: list[ParsedArticle] = field(default_factory=list)
    # 개정문 원문 줄 목록. 없는 법령도 많다(제정법 등).
    amendment_lines: list[str] = field(default_factory=list)
    # 조문별 시행일. 비교표를 그 시행일 조항으로 좁히는 데 쓴다 (`parsers/effective.py`).
    schedule: ArticleSchedule = field(default_factory=lambda: ArticleSchedule(main=None))


def _flatten_node(node: dict[str, Any], depth: int = 0) -> list[str]:
    """항/호/목을 깊이 우선으로 훑어 텍스트 줄 목록으로 만든다."""
    lines: list[str] = []
    if depth >= len(_NESTED):
        return lines
    child_key, content_key = _NESTED[depth]
    for child in as_list(node.get(child_key)):
        if not isinstance(child, dict):
            text = clean(child)
            if text:
                lines.append(text)
            continue
        text = clean(child.get(content_key))
        if text:
            lines.append(text)
        lines.extend(_flatten_node(child, depth + 1))
    return lines


def parse_article(item: dict[str, Any], ordering: int) -> ParsedArticle | None:
    article_no = clean(item.get("조문번호"))
    if not article_no:
        return None

    head = clean(item.get("조문내용")) or ""
    body = _flatten_node(item, depth=0)
    content = "\n".join(line for line in [head, *body] if line).strip()
    if not content:
        return None

    return ParsedArticle(
        article_no=article_no,
        # NULL 이면 UNIQUE 제약이 동작하지 않으므로 빈 문자열로 정규화한다.
        article_sub_no=clean(item.get("조문가지번호")) or "",
        title=clean(item.get("조문제목")),
        content=content,
        ordering=ordering,
    )


def parse_law_body(payload: dict[str, Any]) -> ParsedLawBody:
    law = payload.get("법령") or {}
    basic = law.get("기본정보") or {}

    articles: list[ParsedArticle] = []
    units = as_list((law.get("조문") or {}).get("조문단위"))
    for idx, item in enumerate(units):
        if not isinstance(item, dict):
            continue
        parsed = parse_article(item, ordering=idx)
        if parsed is not None:
            articles.append(parsed)

    amendment = law.get("개정문") or {}
    amendment_lines = [
        text for text in (clean(line) for line in _flatten(amendment.get("개정문내용"))) if text
    ]

    return ParsedLawBody(
        law_id=clean(basic.get("법령ID")),
        serial_no=clean(basic.get("법령일련번호")),
        name=clean(basic.get("법령명_한글")) or clean(basic.get("법령명한글")),
        effective_date=parse_date(basic.get("시행일자")),
        articles=articles,
        amendment_lines=amendment_lines,
        schedule=ArticleSchedule(
            main=parse_date(basic.get("시행일자")),
            exceptions=parse_article_dates(basic.get("조문시행일자문자열")),
        ),
    )


def _flatten(value: object) -> list:
    """개정문내용은 실응답에서 **줄 배열의 배열**([["…", "…"]])로 온다. 그대로 문자열로 만들면
    "['국회에서 의결된 …', …]" 같은 리스트 표기가 본문에 섞인다."""
    out: list = []
    for item in as_list(value):
        out.extend(_flatten(item) if isinstance(item, list) else [item])
    return out


def article_key(article_no: str, article_sub_no: str) -> tuple[str, str]:
    return (article_no, article_sub_no or "")


def extract_paragraph(content: str, paragraph_no: str) -> str | None:
    """평문화된 조문에서 특정 항만 뽑아낸다.

    개정문이 `제43조제2항` 처럼 항을 지목했을 때, 비교표를 조 전체가 아니라
    해당 항만 보여주기 위해 쓴다. 찾지 못하면 None (호출부가 조 전체로 폴백).
    """
    if not paragraph_no:
        return None
    try:
        index = int(paragraph_no)
    except ValueError:
        return None
    # ①②③... 원 숫자는 U+2460 부터 20개
    if not 1 <= index <= 20:
        return None
    marker = chr(0x2460 + index - 1)
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith(marker):
            return stripped
    return None
