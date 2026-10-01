"""실호출 어댑터.

⚠️ **Round 1에서는 실행되지 않는다.** 인증키가 없기 때문이다.
코드를 미리 써 두는 이유는, 키를 받은 날 `DATA_SOURCE=live` 한 줄만 바꾸면
되도록 하기 위함이다. 키 발급 후 가장 먼저 검증할 것은 아래 `# TODO(키발급)` 지점들이다.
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
        # TODO(키발급): 응답 루트/배열 키(OldAndNewLawSearch/oldAndNew)를 실응답과 대조.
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
        # TODO(키발급): 조문 원소가 문자열인지 객체인지, 신구법존재여부 키 이름 확인.
        response = await self._client.get(
            "/lawService.do",
            params={
                "OC": self.settings.law_api_oc,
                "target": "oldAndNew",
                "ID": seq,
                "type": "JSON",
            },
        )
        response.raise_for_status()
        return response.json()

    async def aclose(self) -> None:
        await self._client.aclose()


class LiveAssemblyClient:
    # TODO(키발급): 정확한 서비스명(엔드포인트 경로)은 API마다 다르다. 개발가이드 대조 필요.
    BILL_SERVICE = "nzmimeepazxkubdpn"      # 의안정보 통합
    PROPOSER_SERVICE = "nawvrbsdasfasfasf"  # 국회의원 발의법률안

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.assembly_api_key:
            raise RuntimeError(
                "ASSEMBLY_API_KEY 가 필요합니다. open.assembly.go.kr 에서 발급하세요."
            )
        self._client = httpx.AsyncClient(
            base_url=self.settings.assembly_api_base,
            timeout=httpx.Timeout(30.0, connect=10.0),
        )

    async def bills(
        self, propose_dt: str | None = None, p_index: int = 1, p_size: int = 100
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "KEY": self.settings.assembly_api_key,
            "Type": "json",
            "pIndex": p_index,
            "pSize": min(p_size, 100),  # 1회 최대 100건
        }
        if propose_dt:
            # TODO(키발급): 날짜 형식이 2026-08-30 인지 20260830 인지 확인.
            #              범위 조회(법제처 efYd 같은)가 되는지도 함께 확인할 것.
            params["PROPOSE_DT"] = propose_dt
        response = await self._client.get(f"/{self.BILL_SERVICE}", params=params)
        # 주의: 에러도 HTTP 200 으로 온다. 상태코드는 전송 실패만 잡는다.
        # 실제 성공 여부는 parsers.assembly.unwrap() 의 RESULT.CODE 검사에서 판별한다.
        response.raise_for_status()
        return response.json()

    async def proposers(
        self, bill_id: str | None = None, p_index: int = 1, p_size: int = 100
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "KEY": self.settings.assembly_api_key,
            "Type": "json",
            "pIndex": p_index,
            "pSize": min(p_size, 100),
        }
        if bill_id:
            params["BILL_ID"] = bill_id
        response = await self._client.get(f"/{self.PROPOSER_SERVICE}", params=params)
        response.raise_for_status()
        return response.json()

    async def aclose(self) -> None:
        await self._client.aclose()
