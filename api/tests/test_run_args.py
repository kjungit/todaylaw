"""배치 CLI 인자 해석 (app/ingest/run.py)."""

from __future__ import annotations

from datetime import date, timedelta

from app.clock import today_kst
from app.config import Settings
from app.ingest.run import BILL_SUMMARY_DAYS, _bill_since, _summary_since


def _settings(source: str) -> Settings:
    # live 모드는 기동 검증이 수집 키를 요구한다 — 여기선 가짜 키로 채운다
    return Settings(_env_file=None, data_source=source, law_api_oc="oc", assembly_api_key="ak")


def test_since_flag_applies_to_both_sync_and_summary():
    cutoff = date(2026, 9, 1)
    assert _bill_since(cutoff, _settings("live")) == cutoff
    assert _summary_since(cutoff, _settings("live")) == cutoff
    # fixture 모드여도 명시한 --since 는 그대로 쓴다
    assert _summary_since(cutoff, _settings("fixture")) == cutoff


def test_summary_since_defaults():
    assert _summary_since(None, _settings("fixture")) is None  # 픽스처는 전부 요약
    live = _summary_since(None, _settings("live"))
    assert live == today_kst() - timedelta(days=BILL_SUMMARY_DAYS)
