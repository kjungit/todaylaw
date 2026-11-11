"""착수 전 검증 도구 (.docs/08_불확실성_검증계획.md 3절).

fixture 로 먼저 돌려 출력 형식을 확인해 두고, 인증키를 받으면 `--source live` 로 바로 실행한다.

    uv run python -m app.tools.coverage        # 검증 2   신구법 커버리지 ★
    uv run python -m app.tools.hierarchy       # 검증 2-1 법령 위계 매칭
    uv run python -m app.tools.backfill        # 검증 4   백필 호출량
    uv run python -m app.tools.summary_review  # 검증 3   AI 요약 검수표
"""
