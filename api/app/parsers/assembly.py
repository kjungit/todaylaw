"""열린국회정보 API 파서.

2026-10-02 실응답으로 대조했다 (.docs/03 2절). 쓰는 서비스 3개:
  · TVBPMBILL11     의안정보 통합 — 목록. 의원·위원장·정부 발의를 모두 담는다.
  · BPMBILLSUMMARY  제안이유 및 주요내용 (BILL_NO 로 1건씩)
  · BILLINFOPPSR    발의자 명단 + 정당 + 대표발의 구분 (BILL_ID 로 1건씩)

특이사항 3가지:
  · 함정 3 — 최상위가 배열이다. `[0]` 이 head, `[1]` 이 row. `{data: [...]}` 가 아니다.
  · 함정 4 — **에러도 HTTP 200 으로 온다.** `RESULT.CODE` 가 `INFO-000` 이 아니면 실패다.
  · 에러·'데이터 없음'은 배열 껍데기 없이 `{"RESULT": {...}}` 만 온다 (실응답 확인).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.models.enums import BillStatus
from app.parsers.common import as_int, as_list, clean, extra_fields, parse_date, parse_date_required

SUCCESS_CODE = "INFO-000"
NO_DATA_CODE = "INFO-200"


class AssemblyApiError(RuntimeError):
    """RESULT.CODE 가 정상이 아닐 때. HTTP 200 이어도 여기로 온다."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message

    @property
    def is_no_data(self) -> bool:
        """'해당 데이터 없음'은 장애가 아니다 — 빈 결과로 취급해도 된다."""
        return self.code == NO_DATA_CODE


@dataclass(slots=True)
class Envelope:
    total_count: int
    rows: list[dict[str, Any]]


def unwrap(payload: dict[str, Any]) -> Envelope:
    """배열 껍데기를 벗기고 RESULT.CODE 를 검증한다.

    서비스명(최상위 키)은 API마다 다르고 변경될 수 있으므로 이름으로 찾지 않고
    '값이 리스트인 유일한 최상위 키'를 집는다.
    """
    bare = payload.get("RESULT")
    if isinstance(bare, dict):
        # 에러·'데이터 없음'은 껍데기 없이 RESULT 만 온다.
        code = clean(bare.get("CODE")) or "PARSE-000"
        if code != SUCCESS_CODE:
            raise AssemblyApiError(code, clean(bare.get("MESSAGE")) or "")
    container = _find_container(payload)
    if container is None:
        raise AssemblyApiError("PARSE-000", f"알 수 없는 응답 구조: {list(payload)[:5]}")

    head_items: list[Any] = []
    rows: list[dict[str, Any]] = []
    for block in container:
        if not isinstance(block, dict):
            continue
        if "head" in block:
            head_items.extend(as_list(block.get("head")))
        if "row" in block:
            rows.extend(item for item in as_list(block.get("row")) if isinstance(item, dict))

    total = 0
    code, message = SUCCESS_CODE, ""
    for item in head_items:
        if not isinstance(item, dict):
            continue
        if "list_total_count" in item:
            total = as_int(item.get("list_total_count")) or 0
        result = item.get("RESULT")
        if isinstance(result, dict):
            code = clean(result.get("CODE")) or SUCCESS_CODE
            message = clean(result.get("MESSAGE")) or ""

    if code != SUCCESS_CODE:
        raise AssemblyApiError(code, message)

    return Envelope(total_count=total, rows=rows)


def _find_container(payload: dict[str, Any]) -> list | None:
    for value in payload.values():
        if isinstance(value, list):
            return value
    return None


# --- 처리결과 → 내부 상태 매핑 ---------------------------------------------
# 원본 문자열은 bills.raw_proc_result 에 **그대로 보존**한다. 매핑이 틀려도 사후 재매핑이 가능하다.
# 실응답 값(22대 전체 21,175건): 대안반영폐기 4,419 · 원안/수정가결 1,734 · 철회 168 ·
# 수정안반영폐기 39 · 임기만료폐기 4 · 부결 3. 나머지(공포 등)는 대비용.
_STATUS_MAP: dict[str, BillStatus] = {
    "원안가결": BillStatus.passed,
    "수정가결": BillStatus.passed,
    "가결": BillStatus.passed,
    "부결": BillStatus.rejected,
    # 다른 법안에 흡수된 것이므로 '실패'가 아니다. UI 문구도 따로 쓴다.
    "대안반영폐기": BillStatus.alternative,
    "수정안반영폐기": BillStatus.alternative,  # 수정안에 흡수 — 대안반영폐기와 같은 성격
    "임기만료폐기": BillStatus.discarded,
    "폐기": BillStatus.discarded,
    "철회": BillStatus.withdrawn,
    "공포": BillStatus.promulgated,
}


def map_status(
    raw: object, *, has_committee: bool = False, in_legislation: bool = False
) -> BillStatus:
    """본회의 처리결과가 없으면 계류 중 — 어디까지 갔는지는 단계 날짜로 판단한다."""
    text = clean(raw)
    if text is None:
        if in_legislation:
            return BillStatus.in_legislation  # 법제사법위원회 체계자구심사
        return BillStatus.in_committee if has_committee else BillStatus.received
    mapped = _STATUS_MAP.get(text.replace(" ", ""))
    if mapped is not None:
        return mapped
    # 모르는 값 → unknown. raw 는 보존되므로 나중에 이 표만 늘리면 재매핑된다.
    return BillStatus.unknown


@dataclass(slots=True)
class ParsedBill:
    bill_id: str
    bill_no: str | None
    name: str
    assembly_term: int | None
    propose_date: date
    committee: str | None
    committee_date: date | None
    proc_date: date | None
    status: BillStatus
    raw_proc_result: str | None
    bill_url: str | None
    # "홍길동의원 등 12인" / "정부" / "국토교통위원장" — 명단을 못 받았을 때의 표시용
    proposer: str | None = None
    proposer_kind: str | None = None  # 의원 | 위원장 | 정부
    proposal_reason: str | None = None  # 목록에는 없다. BPMBILLSUMMARY 로 따로 채운다.
    raw: dict[str, Any] = field(default_factory=dict)  # 실패 격리용 원본
    raw_extra: dict[str, Any] | None = None  # DB 에는 매핑하지 않은 필드만

    @property
    def by_members(self) -> bool:
        """의원 발의만 발의자 명단 API 대상이다."""
        return self.proposer_kind in (None, "의원")


# parse_bill 이 컬럼으로 옮기는 필드
_BILL_USED = (
    "BILL_ID", "BILL_NAME", "BILL_NO", "AGE", "PROPOSE_DT", "CURR_COMMITTEE",
    "COMMITTEE_DT", "PROC_DT", "PROC_RESULT_CD", "LINK_URL", "PROPOSER", "PROPOSER_KIND",
)


def parse_bill(item: dict[str, Any]) -> ParsedBill:
    bill_id = clean(item.get("BILL_ID"))
    name = clean(item.get("BILL_NAME"))
    if not bill_id or not name:
        raise ValueError(f"BILL_ID/BILL_NAME 누락: {item!r}")

    committee = clean(item.get("CURR_COMMITTEE"))
    raw_result = clean(item.get("PROC_RESULT_CD"))
    in_legislation = bool(clean(item.get("LAW_SUBMIT_DT")) or clean(item.get("LAW_PRESENT_DT")))

    return ParsedBill(
        bill_id=bill_id,
        bill_no=clean(item.get("BILL_NO")),
        name=name,
        assembly_term=as_int(item.get("AGE")),
        propose_date=parse_date_required(item.get("PROPOSE_DT"), "PROPOSE_DT"),
        committee=committee,
        committee_date=parse_date(item.get("COMMITTEE_DT")),
        proc_date=parse_date(item.get("PROC_DT")),
        status=map_status(
            raw_result, has_committee=committee is not None, in_legislation=in_legislation
        ),
        raw_proc_result=raw_result,
        bill_url=clean(item.get("LINK_URL")),
        proposer=clean(item.get("PROPOSER")),
        proposer_kind=clean(item.get("PROPOSER_KIND")),
        raw=item,
        raw_extra=extra_fields(item, _BILL_USED),
    )


def parse_bill_list(payload: dict[str, Any]) -> list[ParsedBill]:
    return [parse_bill(row) for row in unwrap(payload).rows]


_SUMMARY_HEAD = re.compile(r"^\s*제안이유\s*및\s*주요내용\s*")


def parse_summary(payload: dict[str, Any]) -> str | None:
    """BPMBILLSUMMARY → 제안이유 및 주요내용 본문.

    본문 맨 앞의 '제안이유 및 주요내용' 제목은 화면에 이미 있으므로 뗀다.
    정부안은 '제안이유' / '주요내용' 이 나뉘어 오므로 그대로 둔다.
    """
    for row in unwrap(payload).rows:
        text = clean(row.get("SUMMARY"))
        if text:
            return _SUMMARY_HEAD.sub("", text).strip() or None
    return None


@dataclass(slots=True)
class ParsedProposer:
    bill_id: str
    member_name: str
    member_id: str | None
    party: str | None
    is_primary: bool


def parse_proposers(payload: dict[str, Any]) -> list[ParsedProposer]:
    """BILLINFOPPSR — 대표/공동 발의자와 정당.

    목록의 `PROPOSER`("홍길동의원 등 12인")는 합산값이라 구분이 불가능하다.
    `REP_DIV` 가 '대표발의' 인 행이 대표발의자, 나머지는 공동발의자다.
    """
    result: list[ParsedProposer] = []
    for row in unwrap(payload).rows:
        bill_id = clean(row.get("BILL_ID"))
        member_name = clean(row.get("PPSR_NM"))
        if not bill_id or not member_name:
            continue
        result.append(
            ParsedProposer(
                bill_id=bill_id,
                member_name=member_name,
                member_id=clean(row.get("NASS_CD")),
                party=clean(row.get("PPSR_POLY_NM")),
                is_primary=clean(row.get("REP_DIV")) == "대표발의",
            )
        )
    return result


# --- 의안 → 대상 법령 -----------------------------------------------------------
#
# 국회 의안명은 "대상 법령명 + 일부개정법률안 / 전부개정법률안 / 폐지법률안"으로 정해져 있다
# (위원회 대안은 끝에 "(대안)"). 이 규칙으로 고치려는 법을 찾는다. 제정법률안은 대상이 없다.
# 두 API 사이에 공통 키가 없어 이름 일치가 유일한 연결 고리다 — 접두·부분 일치는 쓰지 않는다.

_TARGET_KINDS = ("일부개정", "전부개정", "폐지")
_TARGET = re.compile(
    r"^(?P<name>.+?)\s*(?P<kind>일부개정|전부개정|폐지)법률안\s*(?:\(대안\))?\s*$"
)


def bill_target(bill_name: str) -> tuple[str, str] | None:
    """`자동차관리법 일부개정법률안(대안)` → `("자동차관리법", "일부개정")`. 제정안이면 None."""
    m = _TARGET.match(bill_name.strip())
    if not m:
        return None
    return m.group("name").strip(), m.group("kind")


def bill_names_for_law(law_name: str) -> list[str]:
    """법령명 → 그 법을 고치는 의안명 후보 (공백 유무 · 대안 표기 포함)."""
    names: list[str] = []
    for kind in _TARGET_KINDS:
        for sep in (" ", ""):
            base = f"{law_name}{sep}{kind}법률안"
            names += [base, f"{base}(대안)"]
    return names
