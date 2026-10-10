"""함정 2: `법령상세링크` 에 인증키가 박혀 나온다. 그대로 노출하면 키 유출."""

from __future__ import annotations

import json

from app.parsers.law_list import build_public_law_url, parse_law_search


def test_public_url_has_no_auth_key():
    url = build_public_law_url("자동차관리법")
    assert "OC=" not in url
    assert "lawService.do" not in url
    assert url.startswith("https://www.law.go.kr/법령/")


def test_version_url_points_to_promulgation():
    from datetime import date

    url = build_public_law_url("대한민국재향경찰회법", "21670", date(2026, 5, 19))
    assert url.endswith("/(21670,20260519)")
    assert "(" not in build_public_law_url("자동차관리법", None, None)


def test_parsed_rows_never_expose_the_raw_link(fixtures_dir):
    payload = json.loads((fixtures_dir / "law_search_202609.json").read_text(encoding="utf-8"))
    rows = parse_law_search(payload)

    assert rows, "픽스처가 비어 있습니다"
    for row in rows:
        # 원본 응답에는 키가 들어 있지만
        assert "OC=test" in row.raw["법령상세링크"]
        # DB/API 로 나가는 값에는 없어야 한다
        assert "OC=" not in row.detail_url


def test_short_name_may_be_empty(fixtures_dir):
    """함정 6: 법령약칭명은 자주 빈 값 → 쉬운 이름 폴백이 필요하다."""
    payload = json.loads((fixtures_dir / "law_search_202609.json").read_text(encoding="utf-8"))
    rows = {r.name: r for r in parse_law_search(payload)}
    assert rows["자동차관리법"].short_name is None
    assert rows["소상공인 보호 및 지원에 관한 법률"].short_name == "소상공인법"
