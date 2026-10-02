"""법령 체계도(lsStmd) 파서.

실응답 모양 (2026-10-02 확인):

    {"법령체계도": {"기본정보": {...}, "관련법령": "", "상하위법": {
        "법률": {
            "기본정보": {"법령ID": "000850", "법령명": "…법률"},
            "시행령": {
                "기본정보": {"법령ID": "005397", …},
                "시행규칙": {"기본정보": {"법령ID": "008606", …}},
                "자치법규": {...}, "행정규칙": {...}
            },
            "자치법규": {"조례": [...], "규칙": [...]}, "행정규칙": {...}
        }}}}

· 노드 하나가 dict 로도, 같은 종류가 여럿이면 list 로도 온다.
· 하위가 없으면 `상하위법` 이 빈 문자열이다 (대통령령인 직제 등).
· 자치법규(조례·규칙)·행정규칙은 국가 법령 위계가 아니므로 건너뛴다.
"""

from __future__ import annotations

from typing import Any

from app.parsers.common import clean

_SKIP = ("자치법규", "행정규칙")


def descendants(payload: dict[str, Any]) -> dict[str, str]:
    """체계도에 나오는 국가 법령 → {법령ID: 법령명}. 루트(조회한 법령 자신)도 포함된다."""
    root = (payload.get("법령체계도") or {}).get("상하위법")
    found: dict[str, str] = {}
    _walk(root, found)
    return found


def _walk(node: Any, found: dict[str, str]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk(item, found)
        return
    if not isinstance(node, dict):
        return
    info = node.get("기본정보")
    if isinstance(info, dict):
        law_id = clean(info.get("법령ID"))
        if law_id:
            found[law_id] = clean(info.get("법령명")) or ""
    for key, child in node.items():
        if key == "기본정보" or key in _SKIP:
            continue
        _walk(child, found)
