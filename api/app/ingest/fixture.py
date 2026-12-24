"""픽스처 어댑터 — API 키 없이 파이프라인 전 구간을 돌리기 위한 기본 소스."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.parsers.common import as_list


class FixtureNotFound(FileNotFoundError):
    pass


class FixtureLawClient:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or get_settings().fixtures_dir

    def _load(self, name: str) -> dict[str, Any]:
        path = self.base_dir / name
        if not path.exists():
            raise FixtureNotFound(f"픽스처가 없습니다: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    async def search(self, ef_yd: str, page: int = 1, display: int = 100) -> dict[str, Any]:
        """`ef_yd` 범위의 앞 6자리(YYYYMM)로 픽스처 파일을 고른다."""
        start = ef_yd.split("~")[0].strip()
        name = f"law_search_{start[:6]}.json"
        if page > 1:
            # 픽스처는 1페이지 분량뿐이다. 2페이지 이후는 빈 결과로 응답해 순회를 끝낸다.
            return {"LawSearch": {"target": "law", "totalCnt": "0", "page": str(page), "law": []}}
        return self._load(name)

    async def detail(self, mst: str) -> dict[str, Any]:
        return self._load(f"law_service_{mst}.json")

    async def old_and_new_search(
        self, ef_yd: str, page: int = 1, display: int = 100
    ) -> dict[str, Any]:
        start = ef_yd.split("~")[0].strip()
        if page > 1:
            return {"OldAndNewLawSearch": {"totalCnt": "0", "page": str(page), "oldAndNew": []}}
        path = self.base_dir / f"oldandnew_search_{start[:6]}.json"
        if not path.exists():
            # 해당 월의 신구법 목록이 없다 — 전부 개정문 원문 폴백으로 간다.
            return {"OldAndNewLawSearch": {"totalCnt": "0", "page": "1", "oldAndNew": []}}
        return self._load(path.name)

    async def old_and_new_detail(self, seq: str) -> dict[str, Any]:
        return self._load(f"oldandnew_service_{seq}.json")

    async def structure(self, law_id: str) -> dict[str, Any]:
        path = self.base_dir / f"lsstmd_{law_id}.json"
        if not path.exists():
            # 체계도가 없는 법령 — 실응답도 상하위법이 빈 문자열로 온다.
            return {"법령체계도": {"기본정보": {"법령ID": law_id}, "관련법령": "", "상하위법": ""}}
        return self._load(path.name)


class FixtureAssemblyClient:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or get_settings().fixtures_dir

    def _load(self, name: str) -> dict[str, Any]:
        path = self.base_dir / name
        if not path.exists():
            raise FixtureNotFound(f"픽스처가 없습니다: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    async def bills(self, p_index: int = 1, p_size: int = 100) -> dict[str, Any]:
        payload = self._load("assembly_bill_list.json")
        if p_index > 1:
            return self._empty(payload)
        return payload

    async def summary(self, bill_no: str) -> dict[str, Any]:
        payload = self._load("assembly_bill_summary.json")
        return _filter_rows(payload, lambda row: row.get("BILL_NO") == bill_no)

    async def proposers(self, bill_id: str) -> dict[str, Any]:
        payload = self._load("assembly_proposers.json")
        return _filter_rows(payload, lambda row: row.get("BILL_ID") == bill_id)

    def _paged(self, name: str, p_index: int) -> dict[str, Any]:
        payload = self._load(name)
        return self._empty(payload) if p_index > 1 else payload

    async def passage(self, bill_no: str) -> dict[str, Any]:
        payload = self._load("assembly_passage.json")
        return _filter_rows(payload, lambda row: row.get("BILL_NO") == bill_no)

    async def votes(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return self._paged("assembly_votes.json", p_index)

    async def member_votes(self, bill_id: str) -> dict[str, Any]:
        payload = self._load("assembly_member_votes.json")
        return _filter_rows(payload, lambda row: row.get("BILL_ID") == bill_id)

    async def petitions(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return self._paged("assembly_petitions.json", p_index)

    async def notices(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return self._paged("assembly_notices.json", p_index)

    async def petitions_pending(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return self._paged("assembly_petitions_pending.json", p_index)

    async def petition_detail(self, ptt_id: str) -> dict[str, Any]:
        payload = self._load("assembly_petition_detail.json")
        return _filter_rows(payload, lambda row: row.get("PTT_ID") == ptt_id)

    @staticmethod
    def _empty(payload: dict[str, Any]) -> dict[str, Any]:
        key = next(iter(payload))
        return {
            key: [
                {
                    "head": [
                        {"list_total_count": 0},
                        {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상 처리되었습니다."}},
                    ]
                },
                {"row": []},
            ]
        }


def _filter_rows(payload: dict[str, Any], predicate) -> dict[str, Any]:
    key = next(iter(payload))
    blocks = []
    for block in payload[key]:
        if isinstance(block, dict) and "row" in block:
            rows = [r for r in as_list(block["row"]) if predicate(r)]
            blocks.append({"row": rows})
        else:
            blocks.append(block)
    return {key: blocks}
