"""국회 API 응답 샘플 수집 — 새 API 를 붙이기 전에 실제 응답 모양을 저장한다.

    uv run python -m app.tools.assembly_capture     # 키는 .env 의 ASSEMBLY_API_KEY

통과 법안 · 표결 · 청원에 쓸 서비스를 한 번씩 부르고, 응답을 `.fixtures/capture/` 에 저장한다.
인증키는 저장 전에 지운다. 화면에는 서비스마다 건수 · 필드 이름 · 첫 행을 찍는다.

서비스 코드는 열린국회정보 목록(OPENSRVAPI)과 공개 클라이언트(hollobit/assembly-api-mcp)에서 찾았다.
뒤 호출의 인자(BILL_ID · PTT_ID)는 앞 호출의 첫 행에서 꺼낸다.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.ingest.live import LiveAssemblyClient

OUT = Path(__file__).resolve().parents[3] / ".fixtures" / "capture"

# (파일 이름, 서비스 코드, 인자, 설명)
SERVICES: list[tuple[str, str, dict[str, Any], str]] = [
    ("processed", "nzpltgfqabtcpsmai", {"AGE": "22", "pSize": 5}, "처리의안"),
    ("passage", "ALLBILL", {"BILL_NO": "2214902"}, "의안정보 통합 (통과 뒤 이송 · 공포)"),
    ("plenary_law", "nkalemivaqmoibxro", {"AGE": "22", "pSize": 5}, "본회의 처리안건_법률안"),
    ("vote_by_bill", "ncocpgfiaoituanbr", {"AGE": "22", "pSize": 5}, "의안별 표결현황"),
    ("petition_pending", "nvqbafvaajdiqhehi", {"pSize": 5}, "청원 계류현황"),
    ("petition_list", "PTTRCP", {"ERACO": "제22대", "pSize": 5}, "청원 접수목록"),
    ("notice_open", "nknalejkafmvgzmpt", {"pSize": 5}, "진행중 입법예고"),
    ("notice_closed", "nohgwtzsamojdozky", {"AGE": "22", "pSize": 5}, "종료된 입법예고"),
]


def rows_of(service: str, body: dict[str, Any]) -> tuple[int | None, list[dict[str, Any]], str]:
    """국회 응답 껍데기 → (전체 건수, 행, 결과 메시지)."""
    if service not in body:
        result = body.get("RESULT", {})
        return None, [], f"{result.get('CODE')} {result.get('MESSAGE')}"
    head, *rest = body[service]
    total = head["head"][0].get("list_total_count")
    message = head["head"][1].get("RESULT", {}).get("MESSAGE", "") if len(head["head"]) > 1 else ""
    rows = rest[0].get("row", []) if rest else []
    return total, rows, message


class Capture:
    def __init__(self, client: LiveAssemblyClient, key: str, out: Path) -> None:
        self.client, self.key, self.out = client, key, out

    async def call(self, name: str, service: str, params: dict[str, Any], label: str):
        try:
            body = await self.client._get(service, pIndex=1, **params)
        except Exception as exc:  # 한 서비스가 실패해도 나머지는 받는다
            print(f"\n### {label} ({service}) — 실패: {type(exc).__name__}")
            return []
        text = json.dumps(body, ensure_ascii=False, indent=2).replace(self.key, "***")
        (self.out / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        total, rows, message = rows_of(service, body)
        print(f"\n### {label} ({service}) — 전체 {total}건 · {message}")
        if rows:
            print("필드:", ", ".join(rows[0].keys()))
            print("첫 행:", json.dumps(rows[0], ensure_ascii=False)[:600])
        return rows


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--only", nargs="*", help="이 이름의 서비스만 (예: notice_open)")
    args = parser.parse_args(argv)

    settings = get_settings()
    if not settings.assembly_api_key:
        print("ASSEMBLY_API_KEY 가 비어 있습니다 — 맨 위 사용법처럼 넣고 실행하세요.")
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    client = LiveAssemblyClient(settings)
    cap = Capture(client, settings.assembly_api_key, args.out)
    try:
        found = {}
        for name, service, params, label in SERVICES:
            if args.only and name not in args.only:
                continue
            found[name] = await cap.call(name, service, params, label)
        if args.only:
            return 0

        # 의원별 표결 — 표결현황 첫 법안으로. 한 법안의 전체 명단(300명 안팎)을 받는다.
        # nwbpacrgavhjryiph 는 이름과 달리 법안 단위 합계만 준다(2026-12-14 확인).
        # 의원 단위(국회의원 본회의 표결정보)는 nojepdqqaweusdfbi 로 알려져 있다.
        bill_id = next((r.get("BILL_ID") for r in found["vote_by_bill"] if r.get("BILL_ID")), None)
        if bill_id:
            pairs = (("plenary_vote", "nwbpacrgavhjryiph"), ("member_votes", "nojepdqqaweusdfbi"))
            for name, service in pairs:
                await cap.call(
                    name,
                    service,
                    {"AGE": "22", "BILL_ID": bill_id, "pSize": 400},
                    f"본회의 표결 {service} (BILL_ID={bill_id})",
                )

        # 청원 상세 — 접수목록 첫 청원으로.
        ptt_id = next((r.get("PTT_ID") for r in found["petition_list"] if r.get("PTT_ID")), None)
        if ptt_id:
            await cap.call("petition_detail", "PTTINFODETAIL", {"PTT_ID": ptt_id}, "청원 상세")

        # 진행 중 국민동의청원 — 서비스 코드를 몰라 목록에서 '청원'이 들어간 서비스를 찾는다.
        meta = await cap.call("api_list", "OPENSRVAPI", {"pSize": 1000}, "Open API 목록")
        petitions = [r for r in meta if "청원" in json.dumps(r, ensure_ascii=False)]
        print(f"\n### '청원' 이 들어간 서비스 {len(petitions)}개")
        for row in petitions:
            print(" ·", json.dumps(row, ensure_ascii=False)[:300])
    finally:
        await client.aclose()
    print(f"\n저장: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
