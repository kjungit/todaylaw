"""검증 5 — 원본 대조 (.docs/08 6절).

    uv run python -m app.tools.source_check [--source live] [--ef-yd ...] [--sample 30] [--bills 20]

수집이 쓰는 경로와 **다른 경로**로 같은 사실을 다시 받아 맞춰 본다.

법령 (샘플 1건당 호출 2~4회)
  · 목록(lawSearch eflaw) 값 ↔ 그 시행일 기준 본문(lawService eflaw + efYd) 기본정보
    법령명 · 공포일자 · 공포번호 · 제개정구분 · 소관부처코드 · 시행일자
  · 시행일이 다르면 본문 `조문시행일자문자열` 에서 그 날짜를 찾는다 → '조문별 시행'
    (공포 일부 조항만 나중에 시행되는 경우. 비교표는 공포 전체라 그날 바뀌는 범위보다 넓다)
  · 비교표(oldAndNew)의 '개정 후' 문장이 본문 조문에 실제로 있는지. 수집처럼 그 시행일
    조항만 남긴 뒤 본다 (조문별 시행일은 target=law 본문 — 호출 1회 더)
    수집과 같은 경로 — 목록에 없으면 법령일련번호로 부른다(시행예정분은 목록에 없다)
  · 화면의 원문 링크(공포번호 한글주소)가 열리고 법령명이 보이는지

법안 (샘플 1건당 호출 1회)
  · 국회 의안 상세 페이지(LINK_URL)에 의안명 · 제안일자가 보이는지
"""

from __future__ import annotations

import asyncio
import random
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx

from app.config import Settings
from app.ingest.client import AssemblyClient, LawClient, close_if_needed
from app.ingest.factory import make_assembly_client, make_law_client
from app.ingest.jobs import JobResult, old_and_new_index
from app.parsers.assembly import parse_bill_list
from app.parsers.common import clean, parse_date
from app.parsers.effective import effective_on, parse_article_dates
from app.parsers.law_article import parse_law_body
from app.parsers.law_list import ParsedLawRow, build_public_law_url, parse_revision_type
from app.parsers.old_and_new import parse_old_and_new_detail
from app.tools._cli import base_parser, default_ef_yd, fetch_rows, pct, settings_from

_SPACE = re.compile(r"\s+")
# 개정 표시(<개정 2026.2.19>, <신 설> …). 본문 · 비교표 어느 쪽에 붙을지 일정하지 않다
_MARK = re.compile(r"<[^<>]{0,40}>")
# 비교표는 둥근 따옴표, 본문은 곧은 따옴표를 쓴다
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


def _norm(text: str) -> str:
    return _SPACE.sub("", _MARK.sub("", text.translate(_QUOTES)))


@dataclass(slots=True)
class LawCheck:
    name: str
    law_id: str
    effective: date
    mismatches: list[str] = field(default_factory=list)
    article_effective: str | None = None  # 조문별 시행이면 그 조항
    diff_rows: int = 0
    diff_trimmed: int = 0  # 그 시행일 조항이 아니라서 뺀 비교표 행
    diff_found: int = 0
    diff_missing: list[str] = field(default_factory=list)
    link_ok: bool | None = None
    error: str | None = None


@dataclass(slots=True)
class BillCheck:
    name: str
    bill_id: str
    name_ok: bool = False
    date_ok: bool = False
    error: str | None = None


@dataclass(slots=True)
class SourceReport:
    ef_yd: str
    laws: list[LawCheck] = field(default_factory=list)
    bills: list[BillCheck] = field(default_factory=list)


def compare_basic(row: ParsedLawRow, basic: dict[str, Any]) -> tuple[list[str], str | None]:
    """목록 행 ↔ 본문 기본정보. (불일치 목록, 조문별 시행 조항)."""
    mismatches: list[str] = []
    dept = basic.get("소관부처")
    dept_code = clean(dept.get("소관부처코드")) if isinstance(dept, dict) else None
    pairs = [
        ("법령명", row.name, clean(basic.get("법령명_한글"))),
        ("공포일자", row.promulgation_date, parse_date(basic.get("공포일자"))),
        ("공포번호", row.promulgation_no, clean(basic.get("공포번호"))),
        ("제개정구분", row.revision_type, parse_revision_type(basic.get("제개정구분"))),
    ]
    # 공동 소관은 목록에 "1290000,1451000" 으로 온다 — 본문 대표 부처가 그중 하나면 맞다
    if dept_code and row.dept_code and dept_code not in row.dept_code.split(","):
        mismatches.append(f"소관부처코드 목록={row.dept_code} 본문={dept_code}")
    for label, listed, detailed in pairs:
        if listed != detailed:
            mismatches.append(f"{label} 목록={listed} 본문={detailed}")

    body_effective = parse_date(basic.get("시행일자"))
    if body_effective != row.effective_date:
        mismatches.append(f"시행일자 목록={row.effective_date} 본문={body_effective}")
    spans = parse_article_dates(basic.get("조문시행일자문자열")).get(row.effective_date)
    return mismatches, ",".join(spans) if spans else None


def diff_presence(after_texts: list[str], body_text: str) -> tuple[int, list[str]]:
    """비교표 '개정 후' 문장이 본문에 있는지. (찾은 수, 못 찾은 문장 앞부분)."""
    haystack = _norm(body_text)
    found, missing = 0, []
    for text in after_texts:
        needle = _norm(text)
        if not needle:
            continue
        if needle in haystack:
            found += 1
        else:
            missing.append(text[:40])
    return found, missing


async def body_on(client: LawClient, settings: Settings, row: ParsedLawRow) -> dict[str, Any]:
    """그 시행일 기준 본문. 수집의 `detail`(target=law)은 공포 시점 기본정보를 줘서
    시행일이 목록과 다르게 나온다 — 대조에는 eflaw + efYd 를 쓴다."""
    if settings.data_source != "live":
        return await client.detail(row.serial_no or "")
    async with httpx.AsyncClient(base_url=settings.law_api_base, timeout=30) as api:
        response = await api.get(
            "/lawService.do",
            params={
                "OC": settings.law_api_oc,
                "target": "eflaw",
                "MST": row.serial_no,
                "efYd": f"{row.effective_date:%Y%m%d}",
                "type": "JSON",
            },
        )
        response.raise_for_status()
        return response.json()


async def check_laws(
    client: LawClient,
    settings: Settings,
    http: httpx.AsyncClient,
    ef_yd: str,
    sample: int,
    seed: int,
) -> list[LawCheck]:
    rows = await fetch_rows(client, ef_yd)
    picked = random.Random(seed).sample(rows, min(sample, len(rows)))
    index = await old_and_new_index(client, [ef_yd], 30, JobResult())

    checks: list[LawCheck] = []
    for row in picked:
        check = LawCheck(name=row.name, law_id=row.law_id, effective=row.effective_date)
        checks.append(check)
        try:
            payload = await body_on(client, settings, row)
            basic = (payload.get("법령") or {}).get("기본정보") or {}
            check.mismatches, check.article_effective = compare_basic(row, basic)

            entry = index.get((row.law_id, row.promulgation_no or ""))
            seq = entry.seq if entry is not None else row.serial_no
            if seq:
                try:
                    detail = parse_old_and_new_detail(await client.old_and_new_detail(seq))
                except FileNotFoundError:
                    detail = None
            if seq and detail is not None:
                # 수집과 같이 그 시행일 조항만 — 조문별 시행일은 공포 기준 본문(target=law)에 있다
                schedule = parse_law_body(await client.detail(row.serial_no or "")).schedule
                kept = effective_on(detail.articles, row.effective_date, schedule)
                check.diff_trimmed = len(detail.articles) - len(kept)
                afters = [a.after for a in kept if a.after]
                body = "\n".join(a.content for a in parse_law_body(payload).articles)
                check.diff_rows = len(afters)
                check.diff_found, check.diff_missing = diff_presence(afters, body)

            url = build_public_law_url(row.name, row.promulgation_no, row.promulgation_date)
            resp = await http.get(url)
            check.link_ok = resp.status_code == 200 and row.name in resp.text
        except Exception as exc:  # noqa: BLE001 — 한 건 실패가 전체를 멈추지 않게
            check.error = f"{type(exc).__name__}: {exc}"
    return checks


async def check_bills(
    client: AssemblyClient, http: httpx.AsyncClient, sample: int, seed: int
) -> list[BillCheck]:
    bills = parse_bill_list(await client.bills(p_index=1, p_size=200))
    picked = random.Random(seed).sample(bills, min(sample, len(bills)))
    checks: list[BillCheck] = []
    for bill in picked:
        check = BillCheck(name=bill.name, bill_id=bill.bill_id)
        checks.append(check)
        if not bill.bill_url:
            check.error = "LINK_URL 없음"
            continue
        try:
            page = (await http.get(bill.bill_url)).text
            check.name_ok = bill.name in page
            check.date_ok = bill.propose_date.isoformat() in page
        except Exception as exc:  # noqa: BLE001
            check.error = f"{type(exc).__name__}: {exc}"
    return checks


def _ox(ok: bool) -> str:
    return "O" if ok else "X"


def render(report: SourceReport) -> str:
    laws, bills = report.laws, report.bills
    ok = [c for c in laws if not c.error]
    clean_basic = [c for c in ok if not c.mismatches]
    by_article = [c for c in ok if c.article_effective]
    with_diff = [c for c in ok if c.diff_rows]
    rows = sum(c.diff_rows for c in with_diff)
    found = sum(c.diff_found for c in with_diff)
    links = [c for c in ok if c.link_ok is not None]

    lines = [
        f"# 원본 대조 — efYd={report.ef_yd}",
        "",
        "## 법령",
        f"- 샘플: {len(laws)}건 (오류 {len(laws) - len(ok)})",
        f"- 목록 ↔ 본문 기본정보 일치: {len(clean_basic)}/{len(ok)}"
        f" ({pct(len(clean_basic), len(ok))})",
        f"- 조문별 시행 (목록 시행일 = 일부 조항만 시행): {len(by_article)}건"
        f" ({pct(len(by_article), len(ok))})",
        f"- 비교표 '개정 후' 문장이 본문에 있음: {found}/{rows} ({pct(found, rows)}),"
        f" 비교표 있는 법령 {len(with_diff)}건",
        f"- 그 시행일 조항이 아니라서 뺀 비교표 행: {sum(c.diff_trimmed for c in ok)}행"
        f" ({sum(1 for c in ok if c.diff_trimmed)}건)",
        f"- 원문 링크 열림 + 법령명 보임: {sum(c.link_ok for c in links)}/{len(links)}",
    ]
    if bills:
        b_ok = [c for c in bills if not c.error]
        lines += [
            "",
            "## 법안",
            f"- 샘플: {len(bills)}건 (오류 {len(bills) - len(b_ok)})",
            f"- 의안 페이지에 의안명 보임: {sum(c.name_ok for c in b_ok)}/{len(b_ok)}",
            f"- 의안 페이지에 제안일자 보임: {sum(c.date_ok for c in b_ok)}/{len(b_ok)}",
        ]

    details = [
        (
            "기본정보 불일치",
            [f"{c.name} ({c.effective}): {'; '.join(c.mismatches)}" for c in ok if c.mismatches],
        ),
        ("조문별 시행", [f"{c.name} {c.effective}: {c.article_effective}" for c in by_article]),
        (
            "비교표 문장을 본문에서 못 찾음",
            [
                f"{c.name}: {c.diff_found}/{c.diff_rows} · {c.diff_missing[:3]}"
                for c in with_diff
                if c.diff_missing
            ],
        ),
        ("원문 링크 실패", [f"{c.name}" for c in links if not c.link_ok]),
        (
            "법안 페이지 불일치",
            [
                f"{c.name}: 의안명 {_ox(c.name_ok)} · 제안일자 {_ox(c.date_ok)}"
                for c in bills
                if not c.error and not (c.name_ok and c.date_ok)
            ],
        ),
        ("오류", [f"{c.name}: {c.error}" for c in [*laws, *bills] if c.error]),
    ]
    for title, items in details:
        if items:
            lines += ["", f"### {title}", *[f"- {item}" for item in items]]
    return "\n".join(lines)


async def main(argv: list[str] | None = None) -> int:
    parser = base_parser("검증 5 — 원본 대조")
    parser.add_argument("--sample", type=int, default=30, help="법령 샘플 수")
    parser.add_argument("--bills", type=int, default=20, help="법안 샘플 수 (0 이면 생략)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    settings = settings_from(args)
    ef_yd = args.ef_yd or default_ef_yd(settings)

    report = SourceReport(ef_yd=ef_yd)
    law_client = make_law_client(settings)
    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as http:
        try:
            report.laws = await check_laws(
                law_client, settings, http, ef_yd, args.sample, args.seed
            )
        finally:
            await close_if_needed(law_client)
        if args.bills and settings.data_source == "live":
            bill_client = make_assembly_client(settings)
            try:
                report.bills = await check_bills(bill_client, http, args.bills, args.seed)
            finally:
                await close_if_needed(bill_client)
    print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
