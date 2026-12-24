"""수집 소스 어댑터 인터페이스.

호출부는 fixture 인지 live 인지 모른다. 키를 발급받으면 `LiveLawClient`/`LiveAssemblyClient`
로 바꿔 끼우기만 하면 되고, 파서·적재·API 코드는 한 줄도 바뀌지 않는다.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LawClient(Protocol):
    """법제처 국가법령정보 OPEN API."""

    async def search(self, ef_yd: str, page: int = 1, display: int = 100) -> dict[str, Any]:
        """현행법령 목록. `ef_yd` 는 `20260901~20260930` 형식의 시행일자 범위."""
        ...

    async def detail(self, mst: str) -> dict[str, Any]:
        """법령 본문(조문·부칙·개정문). `mst` 는 법령일련번호. **법령 1건당 1회**."""
        ...

    async def old_and_new_search(
        self, ef_yd: str, page: int = 1, display: int = 100
    ) -> dict[str, Any]:
        """신구법 비교 목록(공포 단위). `ef_yd` 는 목록과 같은 시행일자 범위."""
        ...

    async def old_and_new_detail(self, seq: str) -> dict[str, Any]:
        """신구법 비교 본문 — 구조문목록/신조문목록. `seq` 는 신구법일련번호."""
        ...

    async def structure(self, law_id: str) -> dict[str, Any]:
        """법령 체계도(lsStmd) — 상위·하위 법령 트리. 위계 매칭 검증용."""
        ...


@runtime_checkable
class AssemblyClient(Protocol):
    """열린국회정보 OPEN API.

    발의일 필터가 없다(넣어도 무시된다). 목록은 발의일 내림차순이므로 페이지를 넘기다
    기준일보다 오래된 건이 나오면 멈춘다.
    """

    async def bills(self, p_index: int = 1, p_size: int = 100) -> dict[str, Any]:
        ...

    async def summary(self, bill_no: str) -> dict[str, Any]:
        ...

    async def proposers(self, bill_id: str) -> dict[str, Any]:
        ...

    async def processed(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        """처리의안 — 본회의 처리결과(가결·부결·폐기)가 난 의안. 처리일 내림차순."""
        ...

    async def votes(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        """의안별 본회의 표결 합계(재적·투표·찬성·반대·기권)."""
        ...

    async def member_votes(self, bill_id: str) -> dict[str, Any]:
        """의안 하나의 의원별 표결 — 재적 의원 전원(찬성·반대·기권·불참)."""
        ...

    async def petitions(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        """청원 접수목록 — 국민동의청원은 동의 수(CITZN_AGM_CNT)가 함께 온다."""
        ...

    async def notices(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        """진행중 입법예고 — 지금 의견을 받는 의안과 마감일."""
        ...

    async def petitions_pending(self, p_index: int = 1, p_size: int = 1000) -> dict[str, Any]:
        """청원 계류현황 — 아직 처리되지 않은 청원과 소관 위원회."""
        ...

    async def petition_detail(self, ptt_id: str) -> dict[str, Any]:
        """청원 상세 — 위원회 심사결과·본회의 처리·정부 이송."""
        ...


async def close_if_needed(client: object) -> None:
    aclose = getattr(client, "aclose", None)
    if aclose is not None:
        await aclose()
