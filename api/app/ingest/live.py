"""실호출 어댑터 (`DATA_SOURCE=live`).

법제처·국회 모두 2026-10-02 실호출로 서비스명·파라미터·응답 모양을 확인했다 (.docs/03).
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings, get_settings


class LiveLawClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.law_api_oc:
            raise RuntimeError("LAW_API_OC 가 필요합니다. open.law.go.kr 에서 발급하세요.")
        # 공공 API는 느리다. 타임아웃을 넉넉히 주되 무한 대기는 막는다.
        self._client = httpx.AsyncClient(
            base_url=self.settings.law_api_base,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )

    async def search(self, ef_yd: str, page: int = 1, display: int = 100) -> dict[str, Any]:
        response = await self._client.get(
            "/lawSearch.do",
            params={
                "OC": self.settings.law_api_oc,
                # eflaw(시행일 법령) vs law(현행법령) — 키 발급 후 결과를 비교해 확정한다.
                "target": self.settings.law_list_target,
                "type": "JSON",
                "efYd": ef_yd,       # 20260901~20260930 — 범위 조회 지원 확정
                "sort": "efasc",     # 시행일자 오름차순
                "display": min(display, 100),  # 페이지당 최대 100건
                "page": page,
            },
        )
        response.raise_for_status()
        return response.json()

    async def detail(self, mst: str) -> dict[str, Any]:
        # 본문 조회는 법령 1건당 1회다. 초기 백필은 반드시 분할 실행해야 한다.
        response = await self._client.get(
            "/lawService.do",
            params={
                "OC": self.settings.law_api_oc,
                "target": "law",
                "MST": mst,
                "type": "JSON",
            },
        )
        response.raise_for_status()
        return response.json()

    async def old_and_new_search(
        self, ef_yd: str, page: int = 1, display: int = 100
    ) -> dict[str, Any]:
        # 실응답 확인: 루트 OldAndNewLawSearch / 배열 oldAndNew.
        response = await self._client.get(
            "/lawSearch.do",
            params={
                "OC": self.settings.law_api_oc,
                "target": "oldAndNew",
                "type": "JSON",
                "efYd": ef_yd,
                "sort": "efasc",
                "display": min(display, 100),
                "page": page,
            },
        )
        response.raise_for_status()
        return response.json()

    async def old_and_new_detail(self, seq: str) -> dict[str, Any]:
        # 실응답 확인: 키는 MST(=신구법일련번호). ID 로 부르면 "일치하는 신구법 없습니다".
        response = await self._client.get(
            "/lawService.do",
            params={
                "OC": self.settings.law_api_oc,
                "target": "oldAndNew",
                "MST": seq,
                "type": "JSON",
            },
        )
        response.raise_for_status()
        return response.json()

    async def structure(self, law_id: str) -> dict[str, Any]:
        # 실응답 확인: 루트 법령체계도 / 기본정보 · 관련법령 · 상하위법. 키는 법령ID.
        response = await self._client.get(
            "/lawService.do",
            params={
                "OC": self.settings.law_api_oc,
                "target": "lsStmd",
                "ID": law_id,
                "type": "JSON",
            },
        )
        response.raise_for_status()
        return response.json()

    async def aclose(self) -> None:
        await self._client.aclose()


class LiveAssemblyClient:
    # 2026-10-02 실호출로 확인한 서비스 코드 (.docs/03 2절)
    BILL_SERVICE = "TVBPMBILL11"  # 의안정보 통합 — 의원·위원장·정부 발의 전부
    SUMMARY_SERVICE = "BPMBILLSUMMARY"  # 제안이유 및 주요내용 (BILL_NO 필수)
    PROPOSER_SERVICE = "BILLINFOPPSR"  # 발의자 명단 + 정당 + 대표발의 (BILL_ID)

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.assembly_api_key:
            raise RuntimeError(
                "ASSEMBLY_API_KEY 가 필요합니다. open.assembly.go.kr 에서 발급하세요."
            )
        # 주의: curl 기본 User-Agent 는 'Bad Request.' 로 막힌다. httpx 기본값은 통과한다.
        self._client = httpx.AsyncClient(
            base_url=self.settings.assembly_api_base,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )

    async def _get(self, service: str, **params: Any) -> dict[str, Any]:
        response = await self._client.get(
            f"/{service}",
            params={"KEY": self.settings.assembly_api_key, "Type": "json", **params},
        )
        # 주의: 에러도 HTTP 200 으로 온다. 상태코드는 전송 실패만 잡는다.
        # 실제 성공 여부는 parsers.assembly.unwrap() 의 RESULT.CODE 검사에서 판별한다.
        response.raise_for_status()
        return response.json()

    async def bills(self, p_index: int = 1, p_size: int = 100) -> dict[str, Any]:
        # AGE(대수)는 필수. 1회 최대 1,000건.
        return await self._get(
            self.BILL_SERVICE,
            AGE=self.settings.assembly_age,
            pIndex=p_index,
            pSize=min(p_size, 1000),
        )

    async def summary(self, bill_no: str) -> dict[str, Any]:
        return await self._get(self.SUMMARY_SERVICE, BILL_NO=bill_no)

    async def proposers(self, bill_id: str) -> dict[str, Any]:
        return await self._get(self.PROPOSER_SERVICE, BILL_ID=bill_id, pSize=1000)

    async def aclose(self) -> None:
        await self._client.aclose()
