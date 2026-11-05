"""AI 요약 재료 필터 — 공포문·부칙 헤더·시행 문구는 재료가 아니다.

재료가 이것뿐인 법령(본문 생략된 제정법 등)은 has_material=False 가 되어
요약을 건너뛴다. 내용 없는 요약을 지어내는 것보다 낫다.
"""

from __future__ import annotations

import pytest

from app.ingest.jobs import is_ai_noise


@pytest.mark.parametrize(
    "clause",
    [
        "부칙",
        "부칙 <제21587호, 2026. 4. 28.>",
        "이 법은 공포 후 6개월이 경과한 날부터 시행한다",
        "이 영은 2026년 1월 1일부터 시행한다.",
        "이 규칙은 공포한 날부터 시행한다. 다만, 제5조의 개정규정은 2027년부터 시행한다.",
    ],
)
def test_buchik_and_commencement_are_noise(clause):
    assert is_ai_noise(clause)


@pytest.mark.parametrize(
    "clause",
    [
        # 경과조치 — 내용이 있는 부칙 조항은 재료로 남긴다
        "이 법 시행 당시 종전의 규정에 따라 등록한 자는 이 법에 따라 등록한 것으로 본다",
        '제43조제2항 중 "2년"을 "3년"으로 한다.',
        "부칙 제2조에 따른 경과조치는 다음과 같다",
    ],
)
def test_real_content_is_kept(clause):
    assert not is_ai_noise(clause)
