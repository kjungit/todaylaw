"""수집 배치 진입점.

uv run python -m app.ingest.run --job law_sync
uv run python -m app.ingest.run --job bill_sync
uv run python -m app.ingest.run --job bill_refresh      # 의안 전체의 심사 단계만
uv run python -m app.ingest.run --job assembly_extra    # 심사 단계·공포·입법예고·표결·청원
uv run python -m app.ingest.run --job ai_summary
uv run python -m app.ingest.run --job all
uv run python -m app.ingest.run --job telegram_digest   # all 에 포함되지 않음 (08:00 별도 실행)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from datetime import date, timedelta

from app.ai.factory import make_summarizer, provider_chain, summarizer_meta
from app.clock import today_kst
from app.config import get_settings
from app.db import SessionLocal, engine
from app.ingest.client import close_if_needed
from app.ingest.factory import make_assembly_client, make_law_client
from app.ingest.jobs import (
    JobResult,
    ai_summary,
    bill_refresh,
    bill_sync,
    default_bill_since,
    default_law_ranges,
    law_sync,
    live_data_present,
    notice_sync,
    passage_sync,
    petition_sync,
    vote_sync,
)
from app.redact import install_log_redaction

log = logging.getLogger("ingest")


BILL_SUMMARY_DAYS = 30  # 이보다 오래된 법안은 요약하지 않는다


def _summary_since(since: date | None, settings) -> date | None:
    """ai_summary 의 의안 하한. --since 를 주면 백필(과거분 일괄 요약)이 된다.

    평소 배치는 '최근 BILL_SUMMARY_DAYS 발의분'만 요약한다 — 오래된 의안까지
    매번 훑으면 비용·시간이 새기 때문. 시작 시점을 정해 과거분을 채울 때만
    --since 로 하한을 내린다 (예: --since 2026-09-01).
    """
    if since is not None:
        return since
    if settings.data_source == "fixture":
        return None
    return today_kst() - timedelta(days=BILL_SUMMARY_DAYS)


def _bill_since(since: date | None, settings) -> date | None:
    """픽스처는 날짜가 고정돼 있으므로 전부 읽는다."""
    if since is not None:
        return since
    return None if settings.data_source == "fixture" else default_bill_since()


Reports = list[tuple[str, JobResult]]


def _report(reports: Reports, job: str, result: JobResult) -> None:
    reports.append((job, result))
    line = f"[{job}] fetched={result.fetched} upserted={result.upserted} failed={result.failed}"
    print(line)
    for note in result.notes:
        print(f"  · {note}")


class JobsFailed(RuntimeError):
    """`all` 에서 하나 이상의 잡이 죽었다. 나머지는 돌았고, 배치는 실패로 보고한다."""


Failures = list[tuple[str, BaseException]]


async def _attempt(job: str, coro, reports: Reports, failures: Failures) -> None:
    """잡 하나가 죽어도 다음 잡은 돈다.

    법령 수집이 법제처 접속 실패로 죽었을 때 의안 수집·AI 요약까지 통째로 빠지면 사이트가
    이틀째 멈춘 것처럼 보인다(2026-11-13·14). 실패는 모아 두었다가 끝에 배치 실패로 올린다
    — sync_runs 에는 run_tracked 가 이미 failed 로 남겼다.
    """
    try:
        _report(reports, job, await coro)
    except Exception as exc:  # noqa: BLE001 — 어떤 예외든 다음 잡으로
        log.exception("%s 실패 — 다음 잡은 계속 돈다", job)
        failures.append((job, exc))
        reports.append((job, JobResult(notes=[f"실패: {_describe(exc)}"])))


def _describe(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}".rstrip(": ")
    return text[:200]


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="오늘의 법 수집 배치")
    parser.add_argument(
        "--job",
        choices=[
            "law_sync",
            "bill_sync",
            "bill_refresh",
            "assembly_extra",
            "ai_summary",
            "all",
            "telegram_digest",
        ],
        default="all",
    )
    parser.add_argument(
        "--source",
        choices=["fixture", "live"],
        help="DATA_SOURCE 환경변수를 덮어씁니다.",
    )
    parser.add_argument(
        "--provider",
        help="AI_PROVIDER 환경변수를 덮어씁니다. 쉼표로 체인 (예: gemini,groq).",
    )
    parser.add_argument(
        "--ef-yd",
        action="append",
        metavar="20260901~20260930",
        help="법령 시행일자 범위. 여러 번 줄 수 있습니다. 생략 시 이번 달 + 다음 달.",
    )
    parser.add_argument(
        "--since",
        type=date.fromisoformat,
        help="이 발의일 이후 의안만 — 수집(bill_sync)과 요약(ai_summary) 모두에 적용 "
        "(예: 2026-09-01). 생략 시 수집은 최근 14일, 요약은 최근 30일. 22대 전체는 2024-05-30",
    )
    parser.add_argument("--law-budget", type=int, help="AI 요약 법령 최대 건수 (AI_LAW_BUDGET)")
    parser.add_argument("--bill-budget", type=int, help="AI 요약 법안 최대 건수 (AI_BILL_BUDGET)")
    parser.add_argument(
        "--vote-budget",
        type=int,
        help="의원별 표결을 받을 의안 최대 건수 (기본 300 — 대수 전체를 한 번에 채울 때 크게)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="실데이터가 있는 DB 에도 픽스처를 적재합니다 (섞이므로 비권장).",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    install_log_redaction()

    settings = get_settings()
    if args.source:
        settings.data_source = args.source
    if args.provider:
        settings.ai_provider = args.provider
    try:
        provider_chain(settings)
    except ValueError as exc:
        parser.error(str(exc))

    print(f"source={settings.data_source} ai={settings.ai_provider}")

    reports: Reports = []
    warnings: list[str] = []
    started = time.monotonic()
    error: BaseException | None = None
    try:
        return await _run(args, settings, reports, warnings)
    except Exception as exc:
        error = exc
        raise
    finally:
        await _send_ops_report(settings, args.job, reports, warnings, error, started)


async def _send_ops_report(settings, job, reports, warnings, error, started) -> None:
    """실행 결과를 관리자 DM 으로. 실패해도 배치 결과(종료 코드·예외)는 바꾸지 않는다."""
    from app.notify.ops import is_problem, run_report, send_ops_report
    from app.notify.telegram import get_telegram

    text = run_report(
        job, reports, error=error, elapsed=time.monotonic() - started, warnings=warnings
    )
    try:
        await send_ops_report(
            get_telegram(settings), settings, text, problem=is_problem(reports, error, warnings)
        )
    except Exception as exc:  # noqa: BLE001 — 보고 실패가 배치 결과를 덮지 않게
        log.warning("운영 보고 실패: %s", exc)


async def _run(args, settings, reports: Reports, warnings: list[str]) -> int:
    law_client = assembly_client = None
    failures: Failures = []
    try:
        async with SessionLocal() as session:
            # 관리자 페이지에서 바꾼 운영 설정(자동 게시 모드 등)이 env 보다 우선한다
            from app.runtime_settings import apply_overrides

            for note in await apply_overrides(session, settings):
                print(f"  · {note}")

            writes = args.job in (
                "law_sync", "bill_sync", "bill_refresh", "assembly_extra", "all"
            )
            if writes and settings.data_source == "fixture" and not args.force:
                if await live_data_present(session):
                    print(
                        "중단: 이 DB 에는 실데이터가 있습니다. 픽스처를 넣으면 섞입니다.\n"
                        "  --source live 로 돌리거나, 정말 섞으려면 --force 를 주세요."
                    )
                    warnings.append("중단: 실데이터가 있는 DB 에 픽스처 적재 시도")
                    return 2
            if args.job in ("law_sync", "all"):
                law_client = make_law_client(settings)
                ranges = args.ef_yd or _fixture_ranges(settings) or default_law_ranges()
                print(f"  ef_yd ranges: {ranges}")
                await _attempt("law_sync", law_sync(session, law_client, ranges), reports, failures)

            if args.job in ("bill_sync", "all"):
                assembly_client = make_assembly_client(settings)
                since = _bill_since(args.since, settings)
                await _attempt(
                    "bill_sync", bill_sync(session, assembly_client, since), reports, failures
                )

            # 심사 단계 → 통과 뒤 경과 → 입법예고 → 본회의 표결 → 청원.
            # 뒤의 것은 의안과 그 상태가 있어야 담기므로 순서대로.
            if args.job in ("assembly_extra", "all"):
                assembly_client = assembly_client or make_assembly_client(settings)
                await _attempt(
                    "bill_refresh", bill_refresh(session, assembly_client), reports, failures
                )
                await _attempt(
                    "passage_sync", passage_sync(session, assembly_client), reports, failures
                )
                await _attempt(
                    "notice_sync", notice_sync(session, assembly_client), reports, failures
                )
                budget = {} if args.vote_budget is None else {"member_budget": args.vote_budget}
                await _attempt(
                    "vote_sync", vote_sync(session, assembly_client, **budget), reports, failures
                )
                await _attempt(
                    "petition_sync", petition_sync(session, assembly_client), reports, failures
                )

            if args.job == "bill_refresh":
                assembly_client = make_assembly_client(settings)
                await _attempt(
                    "bill_refresh", bill_refresh(session, assembly_client), reports, failures
                )

            if args.job in ("ai_summary", "all"):
                summarizer = make_summarizer(settings)
                prompt_version, model = summarizer_meta(settings)
                law_budget = (
                    args.law_budget if args.law_budget is not None else settings.ai_law_budget
                )
                bill_budget = (
                    args.bill_budget if args.bill_budget is not None else settings.ai_bill_budget
                )
                def _b(n: int | None) -> str:
                    return "무제한" if n is None else str(n)  # 0 은 '부르지 않음'

                print(f"  budget: 법령 {_b(law_budget)} / 법안 {_b(bill_budget)}")
                await _attempt(
                    "ai_summary",
                    ai_summary(
                        session,
                        summarizer,
                        prompt_version=prompt_version,
                        model=model,
                        law_budget=law_budget,
                        bill_budget=bill_budget,
                        bill_since=_summary_since(args.since, settings),
                        resummarize_since=settings.ai_resummarize_since,
                    ),
                    reports,
                    failures,
                )
                usage_note = getattr(summarizer, "usage_note", lambda: None)()
                if usage_note:
                    reports[-1][1].notes.append(usage_note)
                    print(f"  · {usage_note}")

            # 화면 캐시 무효화 — 데이터를 바꾼 잡이 돈 경우에만. 실패해도 배치는 성공.
            if args.job in (
                "law_sync", "bill_sync", "bill_refresh", "assembly_extra", "ai_summary", "all"
            ):
                from app.notify.db_size import check_db_size
                from app.notify.revalidate import trigger_revalidate, warm_pages, warm_paths

                size, size_note = await check_db_size(session, settings.db_size_limit_mb)
                if size is not None:
                    print(f"  · DB 용량: {size / 1024 / 1024:.0f}MB")
                if size_note:
                    warnings.append(size_note)

                if await trigger_revalidate(settings):
                    print("  · revalidate: 화면 캐시 무효화 완료")
                    today = today_kst()
                    warmed = await warm_pages(settings, today)
                    print(f"  · warm: 화면 {warmed}/{len(warm_paths(today))} 캐시 채움")
                elif settings.revalidate_secret:
                    warnings.append("revalidate 실패 — 화면 캐시가 최대 1시간 늦게 갱신됨")

            # 채널 발송은 되돌릴 수 없으므로 'all' 에 넣지 않는다. 스케줄러가 따로 부른다.
            if args.job == "telegram_digest":
                from app.notify.digest import telegram_digest
                from app.notify.telegram import get_telegram

                _report(
                    reports,
                    "telegram_digest",
                    await telegram_digest(session, get_telegram(settings), settings),
                )

            if failures:
                # 죽은 잡이 있으면 배치는 실패다(종료 코드 ≠ 0, 보고는 ❌).
                # 나머지 잡과 캐시 갱신은 이미 돌았다.
                raise JobsFailed(", ".join(f"{job}: {_describe(exc)}" for job, exc in failures))
    finally:
        await close_if_needed(law_client)
        await close_if_needed(assembly_client)
        await engine.dispose()
    return 0


def _fixture_ranges(settings) -> list[str] | None:
    """픽스처 모드에서는 `.fixtures/law_search_YYYYMM.json` 을 전부 훑는다.

    개정 전/후 비교표를 만들려면 과거 버전(2024-03)도 함께 적재해야 하므로,
    '이번 달 + 다음 달' 기본값만으로는 부족하다.
    """
    if settings.data_source != "fixture":
        return None
    from app.ingest.jobs import month_range

    months = sorted(
        path.stem.removeprefix("law_search_")
        for path in settings.fixtures_dir.glob("law_search_*.json")
    )
    ranges = []
    for ym in months:
        if len(ym) == 6 and ym.isdigit():
            ranges.append(month_range(int(ym[:4]), int(ym[4:])))
    return ranges or None


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
