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
    parse_summary,
    unwrap,
)


def test_unwrap_array_envelope(fixtures_dir):
    """최상위가 배열이고 [0]=head, [1]=row. 일반적인 {data: [...]} 가 아니다."""
    payload = json.loads((fixtures_dir / "assembly_bill_list.json").read_text(encoding="utf-8"))
    envelope = unwrap(payload)
    assert envelope.total_count == 6
    assert len(envelope.rows) == 6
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
        ("수정안반영폐기", BillStatus.alternative),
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
    # 법사위(체계자구심사)에 회부됐으면 위원회 단계를 지난 것이다
    assert map_status(None, has_committee=True, in_legislation=True) == BillStatus.in_legislation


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


def test_summary_strips_heading(fixtures_dir):
    payload = json.loads((fixtures_dir / "assembly_bill_summary.json").read_text(encoding="utf-8"))
    rows = list(payload.values())[0][1]["row"]
    one = {"BPMBILLSUMMARY": [payload["BPMBILLSUMMARY"][0], {"row": rows[:1]}]}
    text = parse_summary(one)
    assert text and not text.startswith("제안이유")


def test_missing_proposal_reason_is_none():
    """제안이유가 비면 AI 요약을 생략해야 한다 (억지 생성 시 환각)."""
    payload = {
        "BPMBILLSUMMARY": [
            {"head": [{"list_total_count": 1}, {"RESULT": {"CODE": "INFO-000"}}]},
            {"row": [{"BILL_NO": "1", "SUMMARY": None}]},
        ]
    }
    assert parse_summary(payload) is None


# --- 실응답 발췌 (2026-10-02) — 추정이 아닌 실제 모양으로 회귀 테스트 ---------------


@pytest.fixture
def live(fixtures_dir):
    return json.loads((fixtures_dir / "assembly_live_sample.json").read_text(encoding="utf-8"))


def test_live_bill_list(live):
    bills = parse_bill_list(live["bills"])
    by_kind = {b.proposer_kind: b for b in bills}
    assert set(by_kind) == {"의원", "정부", "위원장"}
    assert by_kind["의원"].proposer.endswith("인")
    assert by_kind["의원"].by_members and not by_kind["정부"].by_members
    assert by_kind["위원장"].status == BillStatus.passed
    assert all(b.bill_url and b.bill_url.startswith("https://likms") for b in bills)


def test_live_summary(live):
    text = parse_summary(live["summary"])
    assert text and text.startswith("현행법은")


def test_live_proposers(live):
    rows = parse_proposers(live["proposers"])
    assert len(rows) == 11
    assert [r.member_name for r in rows if r.is_primary] == ["이진숙"]
    assert all(r.party and r.member_id for r in rows)


def test_live_no_data_is_bare_result(live):
    with pytest.raises(AssemblyApiError) as exc:
        unwrap(live["no_data"])
    assert exc.value.is_no_data


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("자동차관리법 일부개정법률안", ("자동차관리법", "일부개정")),
        ("해상교통안전법 일부개정법률안(대안)", ("해상교통안전법", "일부개정")),
        ("감염병예방법 전부개정법률안", ("감염병예방법", "전부개정")),
        ("○○특별법 폐지법률안", ("○○특별법", "폐지")),
        ("공유토지분할에 관한 특례법안", None),  # 제정안 — 고칠 법이 없다
    ],
)
def test_bill_target(name, expected):
    from app.parsers.assembly import bill_target

    assert bill_target(name) == expected


def test_bill_names_for_law_round_trip():
    from app.parsers.assembly import bill_names_for_law, bill_target

    names = bill_names_for_law("자동차관리법")
    assert "자동차관리법 일부개정법률안(대안)" in names
    assert all(bill_target(n)[0] == "자동차관리법" for n in names)
