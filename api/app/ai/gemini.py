"""Gemini 요약기.

무료 티어(aistudio.google.com 키)로 검증 3 과 개발 단계 요약을 돌리기 위한 구현.
프롬프트·JSON 파싱·재시도 정책은 Claude 요약기와 같다 — 공급자만 바꿔 끼운다.

SDK 대신 REST(generateContent)를 httpx 로 직접 부른다. 의존성을 늘리지 않고,
무료 티어의 분당 호출 제한(429)만 짧게 기다렸다 다시 시도한다.
무료 티어 입력은 Google 학습에 쓰일 수 있지만, 넣는 재료가 공개된 법령·의안 원문뿐이라 괜찮다.
"""

from __future__ import annotations

import logging
import time

import httpx

from app.ai.claude import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt, parse_response
from app.ai.summarizer import SummaryContext, SummaryResult
from app.config import Settings, get_settings

log = logging.getLogger(__name__)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
RATE_LIMIT_WAIT = 30.0  # 429 를 받으면 이만큼 쉬고 다시 (무료 티어 분당 제한)


class GeminiSummarizer:
    def __init__(
        self,
        settings: Settings | None = None,
        max_retries: int = 2,
        client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY 가 필요합니다. aistudio.google.com 에서 발급하세요.")
        self.max_retries = max_retries
        self._client = client or httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))

    def _generate(self, prompt: str) -> str | None:
        response = self._client.post(
            f"{API_BASE}/models/{self.settings.gemini_model}:generateContent",
            headers={"x-goog-api-key": self.settings.gemini_api_key or ""},
            json={
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.2,
                },
            },
        )
        if response.status_code == 429:
            log.warning("gemini 호출 제한(429) — %.0f초 대기", RATE_LIMIT_WAIT)
            time.sleep(RATE_LIMIT_WAIT)
            return None
        response.raise_for_status()
        candidates = response.json().get("candidates") or []
        if not candidates:
            return None  # 안전 필터 차단 등
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts)

    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        if not ctx.has_material:
            return None

        prompt = build_user_prompt(ctx)
        for _ in range(self.max_retries + 1):
            text = self._generate(prompt)
            data = parse_response(text) if text else None
            if data is not None:
                return SummaryResult(
                    easy_name=data["easy_name"].strip(),
                    one_liner=data["one_liner"].strip(),
                    summary=data["summary"].strip(),
                    model=self.settings.gemini_model,
                    prompt_version=PROMPT_VERSION,
                )
        # 재시도까지 실패 — 깨진 요약을 내보내느니 요약 없이 간다.
        return None
