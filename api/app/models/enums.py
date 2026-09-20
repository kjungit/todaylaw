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


class DiffParseStatus(StrEnum):
    ok = "ok"            # 조문 위치 특정 + 이전 버전 대조까지 성공
    partial = "partial"  # 조문 위치는 찾았으나 비교할 이전 버전이 DB에 없음
    failed = "failed"    # 개정문 패턴 매칭 실패 → 비교표 없이 해설만 노출
