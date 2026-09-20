"""함정 3·4: 배열 껍데기 + HTTP 200 에러."""

from __future__ import annotations

import json

import pytest

from app.models.enums import BillStatus
from app.parsers.assembly import (
    AssemblyApiError,
    map_status,
    parse_bill_list,
    parse_proposers,
    unwrap,
)


def test_unwrap_array_envelope(fixtures_dir):
    """최상위가 배열이고 [0]=head, [1]=row. 일반적인 {data: [...]} 가 아니다."""
    payload = json.loads((fixtures_dir / "assembly_bill_list.json").read_text(encoding="utf-8"))
    envelope = unwrap(payload)
    assert envelope.total_count == 5
    assert len(envelope.rows) == 5
    assert envelope.rows[0]["BILL_ID"].startswith("PRC_")


def test_error_comes_back_as_http_200(fixtures_dir):
    """INFO-200 은 HTTP 200 으로 온다. 상태코드만 보면 놓친다."""
    payload = json.loads(
        (fixtures_dir / "assembly_error_info200.json").read_text(encoding="utf-8")
    )
    with pytest.raises(AssemblyApiError) as exc:
        unwrap(payload)
    assert exc.value.code == "INFO-200"
    assert exc.value.is_no_data  # '데이터 없음'은 장애가 아니다


def test_unknown_structure_is_rejected():
    with pytest.raises(AssemblyApiError):
        unwrap({"unexpected": {"not": "a list"}})


def test_service_name_is_not_hardcoded():
    """서비스명(최상위 키)은 API마다 다르고 바뀔 수 있다. 이름으로 찾으면 안 된다."""
    payload = {
        "어떤이름이든상관없음": [
            {"head": [{"list_total_count": 1}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": ""}}]},
            {"row": [{"BILL_ID": "X"}]},
        ]
    }
    assert unwrap(payload).rows == [{"BILL_ID": "X"}]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("원안가결", BillStatus.passed),
        ("수정가결", BillStatus.passed),
        ("부결", BillStatus.rejected),
        # 다른 법안에 흡수된 것 — '실패'가 아니므로 discarded 와 구분해야 한다
        ("대안반영폐기", BillStatus.alternative),
        ("임기만료폐기", BillStatus.discarded),
        ("철회", BillStatus.withdrawn),
        ("공포", BillStatus.promulgated),
        ("듣도보도못한값", BillStatus.unknown),
    ],
)
def test_status_mapping(raw, expected):
    assert map_status(raw) == expected


def test_empty_proc_result_means_pending():
    assert map_status("", has_committee=True) == BillStatus.in_committee
    assert map_status(None, has_committee=False) == BillStatus.received


def test_raw_proc_result_is_preserved(fixtures_dir):
    """실제 값 목록이 아직 미확정이므로 원본 보존이 사후 재매핑의 유일한 보험이다."""
    payload = json.loads((fixtures_dir / "assembly_bill_list.json").read_text(encoding="utf-8"))
    bills = {b.bill_id: b for b in parse_bill_list(payload)}
    alt = bills["PRC_B3C7D1E2F4G5"]
    assert alt.status == BillStatus.alternative
    assert alt.raw_proc_result == "대안반영폐기"


def test_proposers_distinguish_primary(fixtures_dir):
    """대표/공동 구분은 별도 API 에서만 얻을 수 있다 (통합 API 의 PROPOSER 는 합산값)."""
    payload = json.loads((fixtures_dir / "assembly_proposers.json").read_text(encoding="utf-8"))
    rows = parse_proposers(payload)
    primary = [r for r in rows if r.bill_id == "PRC_A2B6C0D1E2F3" and r.is_primary]
    assert [r.member_name for r in primary] == ["홍길동"]
    assert len([r for r in rows if r.bill_id == "PRC_A2B6C0D1E2F3"]) == 3


def test_missing_proposal_reason_is_none(fixtures_dir):
    """제안이유가 비면 AI 요약을 생략해야 한다 (억지 생성 시 환각)."""
    payload = json.loads((fixtures_dir / "assembly_bill_list.json").read_text(encoding="utf-8"))
    bills = {b.bill_id: b for b in parse_bill_list(payload)}
    assert bills["PRC_D5E9F3G4H6I7"].proposal_reason is None
