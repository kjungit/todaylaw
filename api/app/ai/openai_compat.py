"""OpenAI 호환(Chat Completions) 요약기 — OpenAI · Groq · OpenRouter · 로컬 AI 관문 서버.

Groq · OpenRouter 는 무료로 쓸 수 있는 모델이 있어 Gemini 무료 한도(모델당 하루 20건)를 넘는 날의
대안이 되고, OpenAI(`openai`)는 유료 본가다.
API 모양이 같으니 주소·키·모델만 바꿔 끼운다. 프롬프트·JSON 파싱·재시도 정책은 Claude 요약기와 같다.

Gemini 요약기와 마찬가지로 SDK 대신 httpx 로 REST 를 직접 부른다.
  · 429 중 '하루 한도' 는 그날 더 부르지 않는다(`exhausted`) — 배치가 그 자리에서 멈춘다.
  · 그 밖의 429 · 5xx 는 잠깐 쉬고 다시 시도한다. 끝내 실패해도 예외를 던지지 않는다.
  · 무료 모델 목록은 자주 바뀐다. 모델은 .env 의 GROQ_MODEL / OPENROUTER_MODEL 로 고른다.

로컬(`local`)은 팀 데스크탑의 관문 서버(ai-gateway)다. 다른 점:
  · 주소는 .env 의 LOCAL_LLM_URL. 그래픽카드 대기 때문에 타임아웃이 길다(LOCAL_LLM_TIMEOUT).
  · 데스크탑이 꺼져 있거나 응답이 없으면(연결 실패·시간 초과) 그 배치에서는 더 부르지 않는다
    (`exhausted`) — 체인(`local,gemini`)이면 남은 항목은 다음 공급자가 요약한다.
  · 관문 서버의 하루 토큰 한도 429("오늘 쓸 수 있는 토큰을 다 썼어요")도 한도 소진으로 본다.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from app.ai.claude import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt, parse_response
from app.ai.summarizer import SummaryContext, SummaryResult
from app.config import Settings, get_settings

log = logging.getLogger(__name__)

RETRY_WAIT = 20.0  # 일시 오류 뒤 쉬는 시간
MAX_RETRY_AFTER = 60.0  # Retry-After 가 이보다 길면 이만큼만 쉰다


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str
    signup: str
    # response_format=json_object 지원 여부.
    # OpenRouter 는 모델마다 달라 끄고 parse_response 에 맡긴다.
    json_mode: bool


PROVIDERS = {
    # 유료. gpt-5 계열(추론 모델)은 temperature 지정을 400 으로 거부하므로
    # OPENAI_MODEL 은 temperature 를 받는 모델(gpt-4.1-mini 등)로 둔다.
    "openai": Provider(
        "openai", "https://api.openai.com/v1", "OPENAI_API_KEY", "platform.openai.com", True
    ),
    "groq": Provider(
        "groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "console.groq.com", True
    ),
    "openrouter": Provider(
        "openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openrouter.ai", False
    ),
    # 주소는 .env 의 LOCAL_LLM_URL. 관문 서버가 json_object 를 Ollama format=json 으로 넘긴다.
    "local": Provider(
        "local", "", "LOCAL_LLM_API_KEY", "관문 서버 config.json service_keys", True
    ),
}


def provider_credentials(settings: Settings, name: str) -> tuple[str | None, str]:
    """(api_key, model)"""
    if name == "openai":
        return settings.openai_api_key, settings.openai_model
    if name == "groq":
        return settings.groq_api_key, settings.groq_model
    if name == "local":
        return settings.local_llm_api_key, settings.local_llm_model
    return settings.openrouter_api_key, settings.openrouter_model


def _is_daily_quota(response: httpx.Response) -> bool:
    # Groq: "... on requests per day (RPD) ..." / OpenRouter: "... free-models-per-day ..."
    # 로컬 관문 서버: "오늘 쓸 수 있는 토큰을 다 썼어요"
    text = response.text.lower()
    return "per day" in text or "per-day" in text or "오늘 쓸 수 있는" in text


class OpenAICompatSummarizer:
    def __init__(
        self,
        provider: str,
        settings: Settings | None = None,
        max_retries: int = 3,
        client: httpx.Client | None = None,
        wait: float = RETRY_WAIT,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = PROVIDERS[provider]
        self.api_key, self.model = provider_credentials(self.settings, provider)
        if not self.api_key:
            raise RuntimeError(
                f"{self.provider.key_env} 가 필요합니다. {self.provider.signup} 에서 발급하세요."
            )
        self.is_local = provider == "local"
        self.base_url = self.provider.base_url
        timeout = 90.0
        if self.is_local:
            if not self.settings.local_llm_url:
                raise RuntimeError("LOCAL_LLM_URL 이 필요합니다 (예: http://100.89.51.24:8080/v1).")
            self.base_url = self.settings.local_llm_url.rstrip("/")
            timeout = self.settings.local_llm_timeout
        self.max_retries = max_retries
        self.wait = wait
        self.exhausted = False
        self._client = client or httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0))

    def _headers(self) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.provider.name == "openrouter":
            # 선택 항목. openrouter.ai 대시보드에서 호출 출처를 구분하는 데 쓴다.
            headers["HTTP-Referer"] = self.settings.site_url
            headers["X-Title"] = "todaylaw"
        return headers

    def _sleep(self, response: httpx.Response) -> None:
        if not self.wait:  # 테스트
            return
        try:
            wait = float(response.headers.get("retry-after", self.wait))
        except ValueError:
            wait = self.wait
        time.sleep(min(wait, MAX_RETRY_AFTER))

    def _generate(self, prompt: str, label: str | None = None) -> str | None:
        body: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        if self.provider.json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.is_local:
            body["max_tokens"] = 1024  # 관문 서버 기본값(2048)보다 짧게 — 출력이 짧은 JSON 이다
            if label:
                body["metadata"] = {"label": label}  # 관문 서버 관리자 화면에 보이는 이름
        try:
            response = self._client.post(
                f"{self.base_url}/chat/completions", headers=self._headers(), json=body
            )
        except httpx.TransportError as error:  # 연결 실패 · 시간 초과
            if self.is_local:
                log.warning("로컬 AI 연결 실패 — 이번 배치에서는 더 부르지 않음: %r", error)
                self.exhausted = True
            else:
                log.warning("%s 연결 오류 — 재시도: %r", self.provider.name, error)
                if self.wait:
                    time.sleep(self.wait)
            return None
        if response.status_code == 429 and _is_daily_quota(response):
            log.warning("%s 일일 한도 소진 — 오늘은 더 요약하지 않음", self.provider.name)
            self.exhausted = True
            return None
        if response.status_code != 200:
            status, message = response.status_code, response.text[:200].replace("\n", " ")
            log.warning("%s %s — 재시도: %s", self.provider.name, status, message)
            self._sleep(response)
            return None
        choices = response.json().get("choices") or []
        if not choices:
            return None
        return (choices[0].get("message") or {}).get("content") or None

    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        if not ctx.has_material:
            return None

        prompt = build_user_prompt(ctx)
        for _ in range(self.max_retries + 1):
            if self.exhausted:
                return None
            text = self._generate(prompt, label=f"오늘의 법 / {ctx.official_name}")
            data = parse_response(text) if text else None
            if data is not None:
                return SummaryResult(
                    easy_name=data["easy_name"].strip(),
                    one_liner=data["one_liner"].strip(),
                    summary=data["summary"].strip(),
                    model=self.model,
                    prompt_version=PROMPT_VERSION,
                )
        # 재시도까지 실패 — 깨진 요약을 내보내느니 요약 없이 간다.
        return None
