"""열린국회정보 API 파서.

⚠️ 이 모듈이 다루는 응답 구조는 `docs/03_API명세.md` 가 **"구조 추정"이라고 명시**한
부분이다. 인증키 발급 직후 실제 응답과 필드명을 대조하고, 어긋나면 여기와
`.fixtures/assembly_*.json` 만 고치면 된다(그러라고 어댑터로 분리해 뒀다).

특이사항 2가지:
  · 함정 3 — 최상위가 배열이다. `[0]` 이 head, `[1]` 이 row. `{data: [...]}` 가 아니다.
  · 함정 4 — **에러도 HTTP 200 으로 온다.** `RESULT.CODE` 가 `INFO-000` 이 아니면 실패다.
"""

from __future__ import annotations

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
# 원본 문자열은 bills.raw_proc_result 에 **그대로 보존**한다. 실제 값 목록을 아직
# 확정하지 못했으므로(키 발급 후 확인), 매핑이 틀려도 사후 재매핑이 가능해야 한다.
_STATUS_MAP: dict[str, BillStatus] = {
    "원안가결": BillStatus.passed,
    "수정가결": BillStatus.passed,
    "가결": BillStatus.passed,
    "부결": BillStatus.rejected,
    # 다른 법안에 흡수된 것이므로 '실패'가 아니다. UI 문구도 따로 쓴다.
    "대안반영폐기": BillStatus.alternative,
    "임기만료폐기": BillStatus.discarded,
    "폐기": BillStatus.discarded,
    "철회": BillStatus.withdrawn,
    "공포": BillStatus.promulgated,
    "접수": BillStatus.received,
    "위원회심사": BillStatus.in_committee,
    "체계자구심사": BillStatus.in_legislation,
}


def map_status(raw: object, *, has_committee: bool = False) -> BillStatus:
    text = clean(raw)
    if text is None:
        # 처리결과가 비어 있으면 계류 중이다.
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
    proposal_reason: str | None
    raw: dict[str, Any] = field(default_factory=dict)  # 실패 격리용 원본
    raw_extra: dict[str, Any] | None = None  # DB 에는 매핑하지 않은 필드만


# parse_bill 이 컬럼으로 옮기는 필드
_BILL_USED = (
    "BILL_ID", "BILL_NAME", "BILL_NO", "AGE", "PROPOSE_DT", "COMMITTEE",
    "COMMITTEE_DT", "PROC_DT", "PROC_RESULT", "DETAIL_LINK", "SUMMARY", "제안이유",
)


def parse_bill(item: dict[str, Any]) -> ParsedBill:
    bill_id = clean(item.get("BILL_ID"))
    name = clean(item.get("BILL_NAME"))
    if not bill_id or not name:
        raise ValueError(f"BILL_ID/BILL_NAME 누락: {item!r}")

    committee = clean(item.get("COMMITTEE"))
    raw_result = clean(item.get("PROC_RESULT"))

    return ParsedBill(
        bill_id=bill_id,
        bill_no=clean(item.get("BILL_NO")),
        name=name,
        assembly_term=as_int(item.get("AGE")),
        propose_date=parse_date_required(item.get("PROPOSE_DT"), "PROPOSE_DT"),
        committee=committee,
        committee_date=parse_date(item.get("COMMITTEE_DT")),
        proc_date=parse_date(item.get("PROC_DT")),
        status=map_status(raw_result, has_committee=committee is not None),
        raw_proc_result=raw_result,
        bill_url=clean(item.get("DETAIL_LINK")),
        # 제안이유 및 주요내용. 비면 AI 요약을 생성하지 않는다(환각 방지).
        proposal_reason=clean(item.get("SUMMARY")) or clean(item.get("제안이유")),
        raw=item,
        raw_extra=extra_fields(item, _BILL_USED),
    )


def parse_bill_list(payload: dict[str, Any]) -> list[ParsedBill]:
    return [parse_bill(row) for row in unwrap(payload).rows]


@dataclass(slots=True)
class ParsedProposer:
    bill_id: str
    member_name: str
    member_id: str | None
    party: str | None
    is_primary: bool


def parse_proposers(payload: dict[str, Any]) -> list[ParsedProposer]:
    """대표/공동 발의자 구분.

    통합 API의 `PROPOSER`("홍길동의원 등 12인")는 합산값이라 구분이 불가능하다.
    구분은 '국회의원 발의법률안 API' 에서만 얻을 수 있다.
    """
    result: list[ParsedProposer] = []
    for row in unwrap(payload).rows:
        bill_id = clean(row.get("BILL_ID"))
        member_name = clean(row.get("MEMBER_NAME"))
        if not bill_id or not member_name:
            continue
        result.append(
            ParsedProposer(
                bill_id=bill_id,
                member_name=member_name,
                member_id=clean(row.get("MEMBER_ID")),
                party=clean(row.get("POLY_NM")),
                is_primary=(clean(row.get("RST_PROPOSER")) or "").upper() == "Y",
            )
        )
    return result
