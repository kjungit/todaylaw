"""배치 운영 보고 — 문구와 발송 범위(TELEGRAM_OPS_REPORT)."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.ingest.jobs import JobResult
from app.notify.ops import ERROR_LIMIT, is_problem, run_report, send_ops_report
from app.notify.telegram import StubTelegram

ADMIN = 4242


def _ok() -> list[tuple[str, JobResult]]:
    return [("law_sync", JobResult(fetched=120, upserted=118))]


def test_success_report():
    text = run_report("all", _ok(), elapsed=192)
    assert text.splitlines()[0] == "✅ 배치 완료 (all) · 3분 12초"
    assert "[law_sync] 수집 120 · 반영 118 · 실패 0" in text
    assert not is_problem(_ok(), None)


def test_failures_quota_and_warnings_need_attention():
    failed = [("bill_sync", JobResult(fetched=3, upserted=2, failed=1))]
    quota = [("ai_summary", JobResult(notes=["AI 일일 한도 소진 — 나머지는 다음 배치에서"]))]
    assert run_report("all", failed).startswith("⚠️")
    assert run_report("all", quota).startswith("⚠️")
    assert "  · AI 일일 한도 소진" in run_report("all", quota)
    warned = run_report("all", _ok(), warnings=["revalidate 실패"])
    assert warned.startswith("⚠️") and "⚠️ revalidate 실패" in warned


def test_error_is_escaped_and_truncated():
    error = RuntimeError("<b>" + "x" * 1000)
    text = run_report("law_sync", [], error=error, elapsed=5)
    assert text.startswith("❌ 배치 실패 (law_sync) · 5초")
    last = text.splitlines()[-1]
    assert last.startswith("RuntimeError: &lt;b&gt;")
    assert last.endswith("…") and len(last) <= ERROR_LIMIT + 20


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, telegram_admin_chat_id=ADMIN, **kw)


@pytest.mark.parametrize(
    ("mode", "problem", "sent"),
    [
        ("all", False, True),
        ("problems", False, False),
        ("problems", True, True),
        ("off", True, False),
    ],
)
async def test_report_modes(mode, problem, sent):
    telegram = StubTelegram()
    result = await send_ops_report(
        telegram, _settings(telegram_ops_report=mode), "보고", problem=problem
    )
    assert result is sent
    assert [m["chat_id"] for m in telegram.sent] == ([ADMIN] if sent else [])


async def test_no_admin_no_report():
    telegram = StubTelegram()
    assert not await send_ops_report(telegram, Settings(_env_file=None), "보고", problem=True)
    assert telegram.sent == []


async def test_send_failure_returns_false():
    assert not await send_ops_report(StubTelegram(fail=True), _settings(), "보고", problem=True)


def test_db_size_warning_threshold():
    from app.notify.db_size import MB, size_warning

    assert size_warning(399 * MB, 500) is None
    note = size_warning(420 * MB, 500)
    assert note is not None and "420MB" in note and "84%" in note
    assert size_warning(10_000 * MB, 0) is None  # 0 이면 끔


async def test_check_db_size_reads_current_database(session):
    from app.notify.db_size import check_db_size

    size, note = await check_db_size(session, 500)
    assert size is not None and size > 0
    assert note is None  # 테스트 DB 는 작다
