"""법제처 현행법령 목록(lawSearch.do) 파서."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import quote

from app.models.enums import RevisionType
from app.parsers.common import as_list, clean, extra_fields, parse_date, parse_date_required

LAW_PORTAL = "https://www.law.go.kr"

_REVISION_BY_NAME = {member.value: member for member in RevisionType}

# parse_law_row 가 컬럼으로 옮기는 필드. 나머지만 raw_extra 로 간다.
_USED = (
    "법령ID", "법령명한글", "법령약칭명", "법령구분명", "소관부처코드", "소관부처명",
    "법령일련번호", "시행일자", "공포일자", "공포번호", "제개정구분명", "현행연혁코드",
)
# 법령상세링크에는 인증키(OC)가 박혀 나온다 — 어디에도 보관하지 않는다. id 는 응답 내 순번.
_DROP = ("법령상세링크", "id")


@dataclass(slots=True)
class ParsedLawRow:
    """목록 1건 = laws 1행 + law_versions 1행."""

    law_id: str
    name: str
    short_name: str | None
    law_type: str | None
    dept_code: str | None
    dept_name: str | None
    detail_url: str
    serial_no: str | None
    effective_date: date
    promulgation_date: date | None
    promulgation_no: str | None
    revision_type: RevisionType | None
    is_current: bool
    raw: dict[str, Any]  # 실패 격리(ingest_failures)용 원본. DB 에는 raw_extra 만 들어간다.
    raw_extra: dict[str, Any] | None = None


def build_public_law_url(
    name: str, promulgation_no: str | None = None, promulgation_date: date | None = None
) -> str:
    """사용자에게 노출할 원문 링크.

    함정 2 대응: 응답의 `법령상세링크` 에는 `OC=test` 처럼 **인증키가 그대로 박혀** 나온다.
    그대로 노출하면 키가 유출되므로 쓰지 않고, 법령명 기반 한글주소로 재구성한다.

    공포번호 · 공포일자가 있으면 그 개정 버전을 가리키는 한글주소 `/법령/이름/(공포번호,공포일자)`.
    이름만 쓰면 '현행'으로 가서, 시행 전 개정은 오류 페이지가 뜨기도 한다 (2026-10-10 원본 대조).
    """
    url = f"{LAW_PORTAL}/법령/{quote(name.strip(), safe='')}"
    if promulgation_no and promulgation_date:
        url += f"/({promulgation_no},{promulgation_date:%Y%m%d})"
    return url


def parse_revision_type(value: object) -> RevisionType | None:
    """제개정구분명 → ENUM. 법제처 rrClsCd 300201~300210 의 10종.

    미지의 값이 오면 None 을 반환한다(그 자체로 실패는 아니므로 수집은 계속한다).
    """
    text = clean(value)
    if text is None:
        return None
    return _REVISION_BY_NAME.get(text.replace(" ", ""))


def parse_law_search(payload: dict[str, Any]) -> list[ParsedLawRow]:
    search = payload.get("LawSearch") or {}
    rows: list[ParsedLawRow] = []
    for item in as_list(search.get("law")):
        rows.append(parse_law_row(item))
    return rows


def parse_law_row(item: dict[str, Any]) -> ParsedLawRow:
    law_id = clean(item.get("법령ID"))
    name = clean(item.get("법령명한글"))
    if not law_id or not name:
        raise ValueError(f"법령ID/법령명한글 누락: {item!r}")

    return ParsedLawRow(
        law_id=law_id,
        name=name,
        # 함정 6: 법령약칭명은 자주 빈 문자열이다. 쉬운 이름 폴백에서 이 None 을 본다.
        short_name=clean(item.get("법령약칭명")),
        law_type=clean(item.get("법령구분명")),
        dept_code=clean(item.get("소관부처코드")),
        dept_name=clean(item.get("소관부처명")),
        detail_url=build_public_law_url(name),
        serial_no=clean(item.get("법령일련번호")),
        effective_date=parse_date_required(item.get("시행일자"), "시행일자"),
        promulgation_date=parse_date(item.get("공포일자")),
        promulgation_no=clean(item.get("공포번호")),
        revision_type=parse_revision_type(item.get("제개정구분명")),
        is_current=clean(item.get("현행연혁코드")) == "현행",
        raw=item,
        raw_extra=extra_fields(item, _USED, drop=_DROP),
    )


def total_count(payload: dict[str, Any]) -> int:
    search = payload.get("LawSearch") or {}
    try:
        return int(str(search.get("totalCnt", "0")).strip() or 0)
    except ValueError:
        return 0
