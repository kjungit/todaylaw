"""실호출 어댑터 (`DATA_SOURCE=live`).

법제처·국회 모두 2026-10-02 실호출로 서비스명·파라미터·응답 모양을 확인했다 (.docs/03).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

# 연결·전송 실패(ConnectTimeout, ReadTimeout, ConnectError …) 뒤 쉬는 시간. 길이만큼 더 시도한다.
# 06:00 배치가 법제처 접속 시간 초과로 이틀 연속 첫 요청에서 죽었다(2026-11-13·14) — 한 번
# 실패한 걸 바로 포기하지 않는다. HTTP 4xx/5xx 응답은 재시도하지 않는다(요청이 잘못된 것).
# 배치가 뜬 직후 1분 반~3분가량 법제처·국회 두 곳 모두 접속이 안 된다(11-16·17·19·21, 같은
# 실행의 AI 호출은 정상). 20·40초 두 번(약 90초)으로는 11-19·21 에 다 실패해 → 다섯 번,
# 대기 합 5분 30초(접속 제한 10초씩 더해 최대 6분 반)까지 버틴다. Job 제한 60분 · 평소 26분.
RETRY_WAITS: tuple[float, ...] = (20.0, 40.0, 60.0, 90.0, 120.0)


async def get_json(client: httpx.AsyncClient, path: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET → JSON. 전송 실패는 RETRY_WAITS 만큼 쉬었다가 다시 시도한다. 끝내 안 되면 예외."""
    for attempt, wait in enumerate((*RETRY_WAITS, None)):
        try:
            response = await client.get(path, params=params)
        except httpx.TransportError as exc:
            if wait is None:
                raise
            log.warning(
                "%s%s 연결 실패 (%s, %d번째) — %.0f초 뒤 재시도",
                client.base_url,
                path,
                type(exc).__name__,
                attempt + 1,
                wait,
            )
            await asyncio.sleep(wait)
            continue
        # 국회 API 는 에러도 HTTP 200 으로 온다. 상태코드는 전송 실패만 잡고,
        # 실제 성공 여부는 parsers.assembly.unwrap() 의 RESULT.CODE 검사에서 판별한다.
        response.raise_for_status()
        return response.json()
    raise AssertionError("unreachable")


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
        return await get_json(
            self._client,
            "/lawSearch.do",
            {
                "OC": self.settings.law_api_oc,
                # eflaw(시행일 법령) vs law(현행법령) — 키 발급 후 결과를 비교해 확정한다.
                "target": self.settings.law_list_target,
                "type": "JSON",
                "efYd": ef_yd,  # 20260901~20260930 — 범위 조회 지원 확정
                "sort": "efasc",  # 시행일자 오름차순
                "display": min(display, 100),  # 페이지당 최대 100건
                "page": page,
            },
        )

    async def detail(self, mst: str) -> dict[str, Any]:
        # 본문 조회는 법령 1건당 1회다. 초기 백필은 반드시 분할 실행해야 한다.
        return await get_json(
            self._client,
            "/lawService.do",
            {
                "OC": self.settings.law_api_oc,
                "target": "law",
                "MST": mst,
                "type": "JSON",
            },
        )

    async def old_and_new_search(
        self, ef_yd: str, page: int = 1, display: int = 100
    ) -> dict[str, Any]:
        # 실응답 확인: 루트 OldAndNewLawSearch / 배열 oldAndNew.
        return await get_json(
            self._client,
            "/lawSearch.do",
            {
                "OC": self.settings.law_api_oc,
                "target": "oldAndNew",
                "type": "JSON",
                "efYd": ef_yd,
                "sort": "efasc",
                "display": min(display, 100),
                "page": page,
            },
        )

    async def old_and_new_detail(self, seq: str) -> dict[str, Any]:
        # 실응답 확인: 키는 MST(=신구법일련번호). ID 로 부르면 "일치하는 신구법 없습니다".
        return await get_json(
            self._client,
            "/lawService.do",
            {
                "OC": self.settings.law_api_oc,
                "target": "oldAndNew",
                "MST": seq,
                "type": "JSON",
            },
        )

    async def structure(self, law_id: str) -> dict[str, Any]:
        # 실응답 확인: 루트 법령체계도 / 기본정보 · 관련법령 · 상하위법. 키는 법령ID.
        return await get_json(
            self._client,
            "/lawService.do",
            {
                "OC": self.settings.law_api_oc,
                "target": "lsStmd",
                "ID": law_id,
                "type": "JSON",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()


class LiveAssemblyClient:
    # 2026-10-02 실호출로 확인한 서비스 코드 (.docs/03 2절)
    BILL_SERVICE = "TVBPMBILL11"  # 의안정보 통합 — 의원·위원장·정부 발의 전부
    SUMMARY_SERVICE = "BPMBILLSUMMARY"  # 제안이유 및 주요내용 (BILL_NO 필수)
    PROPOSER_SERVICE = "BILLINFOPPSR"  # 발의자 명단 + 정당 + 대표발의 (BILL_ID)
    # 2026-12-14 실호출로 확인 (api/app/tools/assembly_capture.py)
    PROCESSED_SERVICE = "nzpltgfqabtcpsmai"  # 처리의안 — 처리일 내림차순, AGE 필수
    VOTE_SERVICE = "ncocpgfiaoituanbr"  # 의안별 표결현황 — 합계만
    MEMBER_VOTE_SERVICE = "nojepdqqaweusdfbi"  # 국회의원 본회의 표결정보 — AGE·BILL_ID 필수
    PETITION_SERVICE = "PTTRCP"  # 청원 접수목록 — ERACO('제22대')
    PETITION_PENDING_SERVICE = "nvqbafvaajdiqhehi"  # 청원 계류현황 — AGE
    PETITION_DETAIL_SERVICE = "PTTINFODETAIL"  # 청원 상세 — PTT_ID
    NOTICE_SERVICE = "nknalejkafmvgzmpt"  # 진행중 입법예고 — 2026-12-24 실호출 확인(272건)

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
        return await get_json(
            self._client,
            f"/{service}",
            {"KEY": self.settings.assembly_api_key, "Type": "json", **params},
        )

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

    def _page(self, p_index: int, p_size: int) -> dict[str, Any]:
        return {"pIndex": p_index, "pSize": min(p_size, 1000)}

    async def processed(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return await self._get(
            self.PROCESSED_SERVICE, AGE=self.settings.assembly_age, **self._page(p_index, p_size)
        )

    async def votes(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return await self._get(
            self.VOTE_SERVICE, AGE=self.settings.assembly_age, **self._page(p_index, p_size)
        )

    async def member_votes(self, bill_id: str) -> dict[str, Any]:
        # 재적 300명 안팎 — 한 쪽에 다 받는다.
        return await self._get(
            self.MEMBER_VOTE_SERVICE,
            AGE=self.settings.assembly_age,
            BILL_ID=bill_id,
            pIndex=1,
            pSize=400,
        )

    async def petitions(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return await self._get(
            self.PETITION_SERVICE,
            ERACO=f"제{self.settings.assembly_age}대",
            **self._page(p_index, p_size),
        )

    async def notices(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return await self._get(self.NOTICE_SERVICE, **self._page(p_index, p_size))

    async def petitions_pending(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        return await self._get(
            self.PETITION_PENDING_SERVICE,
            AGE=self.settings.assembly_age,
            **self._page(p_index, p_size),
        )

    async def petition_detail(self, ptt_id: str) -> dict[str, Any]:
        return await self._get(self.PETITION_DETAIL_SERVICE, PTT_ID=ptt_id)

    async def aclose(self) -> None:
        await self._client.aclose()
