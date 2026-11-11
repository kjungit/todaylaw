"""DB ENUM 정의.

`.docs/05_schema.sql` 과 값이 일치해야 한다. 특히 revision_type 은 법제처 rrClsCd
300201~300210 의 **10종 전부**다 (문서 03 1절에서 확정).
"""

from __future__ import annotations

from enum import StrEnum


class ItemType(StrEnum):
    bill = "bill"
    law = "law"


class RevisionType(StrEnum):
    제정 = "제정"          # 300201
    일부개정 = "일부개정"  # 300202
    전부개정 = "전부개정"  # 300203
    폐지 = "폐지"          # 300204
    폐지제정 = "폐지제정"  # 300205
    일괄개정 = "일괄개정"  # 300206
    일괄폐지 = "일괄폐지"  # 300207
    기타 = "기타"          # 300208
    타법개정 = "타법개정"  # 300209
    타법폐지 = "타법폐지"  # 300210


class BillStatus(StrEnum):
    received = "received"
    in_committee = "in_committee"
    in_legislation = "in_legislation"
    passed = "passed"
    rejected = "rejected"
    alternative = "alternative"  # 대안반영폐기 — '실패'가 아님
    discarded = "discarded"
    withdrawn = "withdrawn"
    promulgated = "promulgated"
    unknown = "unknown"


class DiffSource(StrEnum):
    """비교표 출처. 폴백 순서대로 api → parsed → raw (.docs/03 2-5절)."""

    api = "api"        # 법제처 신구법 비교 API
    parsed = "parsed"  # 개정문 직접 파싱 — 커버리지 측정 후 도입 결정 (현재 미사용)
    raw = "raw"        # 개정문 원문만. 전/후 본문 없음


class LawRelation(StrEnum):
    """모법 → 하위법령 관계."""

    enforcement_decree = "enforcement_decree"  # 시행령
    enforcement_rule = "enforcement_rule"      # 시행규칙
    other = "other"


class ChangeType(StrEnum):
    """개정 조문 diff 의 변경 구분. 개정문 표현(…로 한다/신설한다/삭제한다)에서 결정된다."""

    amend = "amend"    # 기존 조문 변경 — 전/후 모두 존재
    insert = "insert"  # 신설 — 개정 전 없음
    delete = "delete"  # 삭제 — 개정 후 없음
