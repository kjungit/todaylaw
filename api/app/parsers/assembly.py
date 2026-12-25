"""열린국회정보 API 파서.

2026-10-02 실응답으로 대조했다 (.docs/03 2절). 쓰는 서비스 3개:
  · TVBPMBILL11     의안정보 통합 — 목록. 의원·위원장·정부 발의를 모두 담는다.
  · BPMBILLSUMMARY  제안이유 및 주요내용 (BILL_NO 로 1건씩)
  · BILLINFOPPSR    발의자 명단 + 정당 + 대표발의 구분 (BILL_ID 로 1건씩)
그 밖에 통과 뒤 경과 · 본회의 표결 · 입법예고 · 청원 파서가 아래에 있다.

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
    # 심사 단계 (회부일은 위 committee_date · law_submit_date)
    committee_present_date: date | None = None
    committee_proc_date: date | None = None
    committee_result: str | None = None
    law_submit_date: date | None = None
    law_present_date: date | None = None
    law_proc_date: date | None = None
    law_result: str | None = None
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
    "CMT_PRESENT_DT", "CMT_PROC_DT", "CMT_PROC_RESULT_CD",
    "LAW_SUBMIT_DT", "LAW_PRESENT_DT", "LAW_PROC_DT", "LAW_PROC_RESULT_CD",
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
        committee_present_date=parse_date(item.get("CMT_PRESENT_DT")),
        committee_proc_date=parse_date(item.get("CMT_PROC_DT")),
        committee_result=clean(item.get("CMT_PROC_RESULT_CD")),
        law_submit_date=parse_date(item.get("LAW_SUBMIT_DT")),
        law_present_date=parse_date(item.get("LAW_PRESENT_DT")),
        law_proc_date=parse_date(item.get("LAW_PROC_DT")),
        law_result=clean(item.get("LAW_PROC_RESULT_CD")),
        proposer=clean(item.get("PROPOSER")),
        proposer_kind=clean(item.get("PROPOSER_KIND")),
        raw=item,
        raw_extra=extra_fields(item, _BILL_USED),
    )


def parse_bill_list(payload: dict[str, Any]) -> list[ParsedBill]:
    return [parse_bill(row) for row in unwrap(payload).rows]


# --- 본회의 통과 뒤 -------------------------------------------------------------
# ALLBILL(의안정보 통합) — BILL_NO 필수라 의안마다 1회. 2026-12-25 실응답 확인(통과 1,774건 전부).
# 재의 요구를 받으면 줄이 하나 더 온다(BILL_ID 가 GOV_ 로 시작) — 의안번호로만 맞춘다.

REVOTE_FAILED = "부결"


@dataclass(slots=True)
class ParsedPassage:
    plenary_date: date | None  # 마지막 본회의 의결. 재표결했으면 그 날짜와 결과다.
    plenary_result: str | None
    gov_transfer_date: date | None
    promulgation_date: date | None
    promulgation_no: str | None
    promulgated_law: str | None


def parse_passage(payload: dict[str, Any]) -> ParsedPassage | None:
    """재의 요구를 받은 의안은 첫 표결과 재의가 따로 두 줄로 온다. 순서는 정해져 있지 않다.

    의결은 날짜가 가장 늦은 줄을 쓴다(재의 줄은 표결 전이면 날짜가 비어 있다). 정부 이송은 첫 표결
    줄에만 있으므로 나머지 칸은 값이 있는 줄에서 찾는다.
    """
    rows = unwrap(payload).rows
    if not rows:
        return None

    def latest(key: str) -> date | None:
        return max(filter(None, (parse_date(row.get(key)) for row in rows)), default=None)

    plenary_date = latest("RGS_RSLN_DT")
    vote = next((r for r in rows if parse_date(r.get("RGS_RSLN_DT")) == plenary_date), rows[0])
    law = next((r for r in rows if parse_date(r.get("PROM_DT"))), rows[0])
    return ParsedPassage(
        plenary_date=plenary_date,
        plenary_result=clean(vote.get("RGS_CONF_RSLT")),
        gov_transfer_date=latest("GVRN_TRSF_DT"),
        promulgation_date=parse_date(law.get("PROM_DT")),
        promulgation_no=clean(law.get("PROM_NO")),
        promulgated_law=clean(law.get("PROM_LAW_NM")),
    )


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


def enacted_name(bill_name: str) -> str:
    """통과된 의안명 → 법률 이름. `간호법안(대안)` → `간호법`. 공포 자료에 법령명이 빌 때 쓴다."""
    target = bill_target(bill_name)
    return target[0] if target else re.sub(r"안\s*(\(대안\))?$", "", bill_name.strip())


def bill_names_for_law(law_name: str) -> list[str]:
    """법령명 → 그 법을 고치는 의안명 후보 (공백 유무 · 대안 표기 포함)."""
    names: list[str] = []
    for kind in _TARGET_KINDS:
        for sep in (" ", ""):
            base = f"{law_name}{sep}{kind}법률안"
            names += [base, f"{base}(대안)"]
    return names


# --- 본회의 표결 ---------------------------------------------------------------
# ncocpgfiaoituanbr(의안별 합계) · nojepdqqaweusdfbi(의원별). 2026-12-14 실응답 확인.
# 합계에는 '불참'이 없다 — 재적(MEMBER_TCNT) − 투표(VOTE_TCNT) 다.


def as_count(value: object) -> int | None:
    """`"50,170"` · `299` → 정수. 국회 API 는 숫자에 쉼표를 붙여 주기도 한다."""
    text = clean(value)
    return as_int(text.replace(",", "")) if text else None


@dataclass(slots=True)
class ParsedVoteTotal:
    bill_id: str
    vote_date: date | None
    member_total: int | None
    vote_total: int | None
    yes: int | None
    no: int | None
    abstain: int | None


def parse_vote_totals(payload: dict[str, Any]) -> list[ParsedVoteTotal]:
    result: list[ParsedVoteTotal] = []
    for row in unwrap(payload).rows:
        bill_id = clean(row.get("BILL_ID"))
        if not bill_id:
            continue
        result.append(
            ParsedVoteTotal(
                bill_id=bill_id,
                vote_date=parse_date(row.get("PROC_DT")),
                member_total=as_count(row.get("MEMBER_TCNT")),
                vote_total=as_count(row.get("VOTE_TCNT")),
                yes=as_count(row.get("YES_TCNT")),
                no=as_count(row.get("NO_TCNT")),
                abstain=as_count(row.get("BLANK_TCNT")),
            )
        )
    return result


# 의원별 표결(RESULT_VOTE_MOD) → models.assembly.VoteResult 값
VOTE_CODES: dict[str, int] = {"찬성": 1, "반대": 2, "기권": 3, "불참": 4}


@dataclass(slots=True)
class ParsedMemberVote:
    bill_id: str
    member_code: str
    name: str
    name_hanja: str | None
    district: str | None
    party: str | None
    result: int  # VoteResult — 모르는 값은 0


def parse_member_votes(payload: dict[str, Any]) -> list[ParsedMemberVote]:
    result: list[ParsedMemberVote] = []
    for row in unwrap(payload).rows:
        bill_id = clean(row.get("BILL_ID"))
        code = clean(row.get("MONA_CD"))
        name = clean(row.get("HG_NM"))
        if not bill_id or not code or not name:
            continue
        raw = (clean(row.get("RESULT_VOTE_MOD")) or "").replace(" ", "")
        result.append(
            ParsedMemberVote(
                bill_id=bill_id,
                member_code=code,
                name=name,
                name_hanja=clean(row.get("HJ_NM")),
                district=clean(row.get("ORIG_NM")),
                party=clean(row.get("POLY_NM")),
                result=VOTE_CODES.get(raw, 0),
            )
        )
    return result


# --- 청원 ----------------------------------------------------------------------
# PTTRCP(접수목록 · 동의 수) · nvqbafvaajdiqhehi(계류현황) · PTTINFODETAIL(상세).
# 청원 ID(PTT_ID)는 계류현황의 BILL_ID 와 같은 값이다.


@dataclass(slots=True)
class ParsedPetition:
    petition_id: str
    petition_no: str | None
    name: str
    kind: str | None
    petitioner: str | None
    introducer: str | None
    agree_count: int | None
    received_date: date
    link_url: str | None


def parse_petitions(payload: dict[str, Any]) -> list[ParsedPetition]:
    result: list[ParsedPetition] = []
    for row in unwrap(payload).rows:
        petition_id = clean(row.get("PTT_ID"))
        name = clean(row.get("PTT_NM"))
        received = parse_date(row.get("RCP_DT"))
        if not petition_id or not name or received is None:
            continue
        result.append(
            ParsedPetition(
                petition_id=petition_id,
                petition_no=clean(row.get("PTT_NO")),
                name=name,
                kind=clean(row.get("PTT_KIND")),
                petitioner=clean(row.get("PTTR_NM")),
                introducer=clean(row.get("INTD_ASBLM_NM")),
                agree_count=as_count(row.get("CITZN_AGM_CNT")),
                received_date=received,
                link_url=clean(row.get("LINK_URL")),
            )
        )
    return result


@dataclass(slots=True)
class ParsedNotice:
    bill_id: str
    end_date: date


def parse_notices(payload: dict[str, Any]) -> list[ParsedNotice]:
    """진행중 입법예고. 마감일이 없으면 보여 줄 것이 없어 뺀다."""
    return [
        ParsedNotice(bill_id=bill_id, end_date=end)
        for row in unwrap(payload).rows
        if (bill_id := clean(row.get("BILL_ID"))) and (end := parse_date(row.get("NOTI_ED_DT")))
    ]


@dataclass(slots=True)
class ParsedPendingPetition:
    petition_id: str
    committee: str | None
    committee_date: date | None


def parse_pending_petitions(payload: dict[str, Any]) -> list[ParsedPendingPetition]:
    return [
        ParsedPendingPetition(
            petition_id=pid,
            committee=clean(row.get("CURR_COMMITTEE")),
            committee_date=parse_date(row.get("COMMITTEE_DT")),
        )
        for row in unwrap(payload).rows
        if (pid := clean(row.get("BILL_ID")))
    ]


@dataclass(slots=True)
class ParsedPetitionDetail:
    petition_id: str
    committee: str | None
    committee_date: date | None
    committee_result: str | None
    committee_result_date: date | None
    plenary_result: str | None
    plenary_date: date | None
    gov_transfer_date: date | None


def parse_petition_detail(payload: dict[str, Any]) -> ParsedPetitionDetail | None:
    for row in unwrap(payload).rows:
        petition_id = clean(row.get("PTT_ID"))
        if not petition_id:
            continue
        return ParsedPetitionDetail(
            petition_id=petition_id,
            committee=clean(row.get("JRCMIT_NM")),
            committee_date=parse_date(row.get("JRCMIT_CMMT_DT")),
            committee_result=clean(row.get("JRCMIT_PROC_RSLT")),
            committee_result_date=parse_date(row.get("JRCMIT_PROC_DT")),
            plenary_result=clean(row.get("RGS_CONF_RSLT")),
            plenary_date=parse_date(row.get("RGS_RSLN_DT")),
            gov_transfer_date=parse_date(row.get("GVRN_TRSF_DT")),
        )
    return None
