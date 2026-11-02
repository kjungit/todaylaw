"""환경설정.

API 키는 전부 Optional 이다. 키가 없어도 fixture/stub 모드로 전체 파이프라인이 돈다.
`live`/`claude` 모드를 선택했는데 키가 비어 있으면 **기동 시점에** 명확히 실패시킨다
(런타임에 조용히 빈 응답을 받는 것보다 낫다).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

AI_PROVIDERS = ("stub", "claude", "gemini", "groq", "openrouter", "local")


def parse_providers(value: str) -> list[str]:
    """`gemini,groq` → ["gemini", "groq"]. 앞 공급자의 하루 한도가 차면 다음 공급자로 넘어간다."""
    names = [name.strip() for name in value.split(",") if name.strip()]
    unknown = [name for name in names if name not in AI_PROVIDERS]
    if not names or unknown:
        raise ValueError(
            f"AI_PROVIDER={value!r} — {', '.join(AI_PROVIDERS)} 중에서 쉼표로 고르세요."
        )
    if len(names) > 1 and "stub" in names:
        # stub 은 prompt_version 이 달라 실제 요약과 섞이면 건너뛰기 판단이 꼬인다.
        raise ValueError("AI_PROVIDER 체인에는 stub 을 넣을 수 없습니다.")
    return names


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "api" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # .env.example 을 복사하면 빈 값(`KEY=`)이 많다. 빈 값은 '설정 안 함'으로 본다
        # (그렇지 않으면 TELEGRAM_ADMIN_CHAT_ID= 같은 숫자 필드가 기동 시 파싱 오류를 낸다).
        env_ignore_empty=True,
    )

    # --- 동작 모드 ---
    data_source: Literal["fixture", "live"] = "fixture"
    # 하나 또는 쉼표 체인 (예: gemini,groq,openrouter). parse_providers 참고.
    ai_provider: str = "stub"

    # --- DB ---
    database_url: str = "postgresql+asyncpg://todaylaw:todaylaw@localhost:5432/todaylaw"

    # --- 공공 API ---
    law_api_oc: str | None = None
    law_api_base: str = "http://www.law.go.kr/DRF"
    # 시행일 법령 목록 target. eflaw(시행일 전용) 를 기본으로 두되,
    # 키 발급 후 같은 efYd 로 law 와 결과를 비교해 확정한다 (docs/03 1절, docs/08 검증 2).
    law_list_target: Literal["law", "eflaw"] = "eflaw"
    assembly_api_key: str | None = None
    assembly_api_base: str = "https://open.assembly.go.kr/portal/openapi"
    assembly_age: int = 22  # 국회 대수. 목록 API 필수값

    # --- AI ---
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    # 무료 티어로 쓸 수 있는 공급자 (aistudio.google.com)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    # OpenAI 호환 공급자 — 무료 모델이 있다. 무료 모델 목록은 자주 바뀌니 각 사이트에서 확인한다.
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_api_key: str | None = None
    openrouter_model: str = "openai/gpt-oss-20b:free"
    # 팀 데스크탑의 로컬 AI 관문 서버(OpenAI 호환 /v1). Tailscale 안에서만 열려 있다.
    # 모델은 관문 서버 config.json 이 정한다. 여기 값은 요약 기록(model 열)에 남기는 이름이다.
    local_llm_url: str | None = None  # 예: http://100.89.51.24:8080/v1
    local_llm_api_key: str | None = None  # 관문 서버 service_keys 의 키
    local_llm_model: str = "qwen3.5:9b"
    # 그래픽카드가 한 장이라 앞 요청이 끝나길 최대 30분 기다린다(관문 서버 proxy_wait_sec).
    local_llm_timeout: float = 2400.0
    # 배치 1회에 AI 를 부를 최대 횟수. 비우면 제한 없음(유료). 무료 티어(하루 20건)는 15 + 5.
    ai_law_budget: int | None = None
    ai_bill_budget: int | None = None

    # --- 소셜 / 공유 ---
    kakao_js_key: str | None = None
    jwt_secret: str = "dev-only-not-for-production"

    # --- 텔레그램 채널 (docs/07 11절) ---
    # stub: 실제 발송 없이 로그만 / live: Bot API 호출 (토큰·채널·관리자·시크릿 필요)
    telegram_mode: Literal["stub", "live"] = "stub"
    telegram_bot_token: str | None = None
    telegram_channel_id: str = "@todaylaw"
    # 선별 버튼을 받는 관리자. 콜백 발신자가 이 사람이 아니면 거부한다.
    telegram_admin_chat_id: int | None = None
    # setWebhook 의 secret_token. 요청 헤더로 대조해 위조 콜백을 막는다.
    telegram_webhook_secret: str | None = None
    # 배치 결과 보고를 관리자 DM 으로 — all: 매 실행 / problems: 실패·한도 소진 때만 / off
    telegram_ops_report: Literal["all", "problems", "off"] = "all"

    # 공개 사이트 주소 — 메시지 링크와 캡처 이미지 URL 에 쓴다(텔레그램이 직접 가져간다).
    site_url: str = Field(
        "http://localhost:3000",
        validation_alias=AliasChoices("SITE_URL", "NEXT_PUBLIC_SITE_URL"),
    )

    # 배치 완료 후 Next.js On-Demand Revalidation (web/app/api/revalidate). 비우면 호출하지 않는다.
    revalidate_secret: str | None = None

    # --- 경로 ---
    fixtures_dir: Path = Field(default_factory=lambda: REPO_ROOT / ".fixtures")

    @model_validator(mode="after")
    def _require_keys_for_live_modes(self) -> Settings:
        if self.data_source == "live":
            missing = [
                name
                for name, value in (
                    ("LAW_API_OC", self.law_api_oc),
                    ("ASSEMBLY_API_KEY", self.assembly_api_key),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    f"DATA_SOURCE=live 인데 {', '.join(missing)} 가 비어 있습니다. "
                    "키를 발급받아 .env 에 채우거나 DATA_SOURCE=fixture 로 두세요."
                )
        ai_keys = {
            "claude": ("ANTHROPIC_API_KEY", self.anthropic_api_key),
            "gemini": ("GEMINI_API_KEY", self.gemini_api_key),
            "groq": ("GROQ_API_KEY", self.groq_api_key),
            "openrouter": ("OPENROUTER_API_KEY", self.openrouter_api_key),
            "local": (
                "LOCAL_LLM_URL / LOCAL_LLM_API_KEY",
                self.local_llm_url and self.local_llm_api_key,
            ),
        }
        for provider in parse_providers(self.ai_provider):
            if provider == "stub":
                continue
            key_name, key = ai_keys[provider]
            if not key:
                raise ValueError(
                    f"AI_PROVIDER={self.ai_provider} 인데 {key_name} 가 비어 있습니다. "
                    "키를 채우거나 AI_PROVIDER=stub 으로 두세요."
                )
        if self.telegram_mode == "live":
            missing = [
                name
                for name, value in (
                    ("TELEGRAM_BOT_TOKEN", self.telegram_bot_token),
                    ("TELEGRAM_ADMIN_CHAT_ID", self.telegram_admin_chat_id),
                    ("TELEGRAM_WEBHOOK_SECRET", self.telegram_webhook_secret),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    f"TELEGRAM_MODE=live 인데 {', '.join(missing)} 가 비어 있습니다. "
                    "값을 채우거나 TELEGRAM_MODE=stub 으로 두세요."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
