"""환경설정.

API 키는 전부 Optional 이다. 키가 없어도 fixture/stub 모드로 전체 파이프라인이 돈다.
`live`/`claude` 모드를 선택했는데 키가 비어 있으면 **기동 시점에** 명확히 실패시킨다
(런타임에 조용히 빈 응답을 받는 것보다 낫다).
"""

from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

DEV_JWT_SECRET = "dev-only-not-for-production"

AI_PROVIDERS = ("stub", "claude", "gemini", "openai", "groq", "openrouter", "local")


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
    # prod: 기동 시 개발용 기본값(JWT 비밀값 · localhost 주소 · CORS)이 남아 있으면 실패하고,
    #       /docs 를 닫고, 개발용 스텁 인증을 쓰는 좋아요/싫어요를 기본으로 끈다.
    app_env: Literal["dev", "prod"] = "dev"
    data_source: Literal["fixture", "live"] = "fixture"
    # 하나 또는 쉼표 체인 (예: gemini,groq,openrouter). parse_providers 참고.
    ai_provider: str = "stub"

    # --- DB ---
    # Supabase 접속 문자열(postgresql://…?sslmode=require)을 그대로 넣어도 된다
    # (normalize_db_url 참고).
    # Cloud Run 은 IPv4 라 Supabase 풀러 주소를 쓴다. 6543(트랜잭션 모드)도 지원(db.engine_options).
    database_url: str = "postgresql+psycopg://todaylaw:todaylaw@localhost:5432/todaylaw"
    # 인스턴스당 연결 수. Cloud Run 인스턴스 수 × (pool + overflow) 가 Supabase 한도를 넘지 않게.
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # 배치가 끝날 때 DB 크기가 이 값의 80% 를 넘으면 운영 보고에 경고.
    # Supabase 무료 500MB. 0 이면 끔.
    db_size_limit_mb: int = 500
    # 조회가 몰리는 목록 엔드포인트 앞쪽 페이지의 응답 캐시(초). 0 이면 끔 (app/cache.py).
    # 데이터는 하루 한 번 바뀌지만, 배치 직후 최대 이 시간만큼 이전 데이터가 보이므로 짧게 둔다.
    api_cache_ttl: int = 60

    # --- 공공 API ---
    law_api_oc: str | None = None
    law_api_base: str = "http://www.law.go.kr/DRF"
    # 시행일 법령 목록 target. eflaw(시행일 전용) 를 기본으로 두되,
    # 키 발급 후 같은 efYd 로 law 와 결과를 비교해 확정한다 (.docs/03 1절, .docs/08 검증 2).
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
    # OpenAI (platform.openai.com). 유료 — 하루 한도형 무료 티어가 없다.
    # gpt-5 계열(추론 모델)은 Chat Completions 에서 temperature 지정을 거부하므로
    # 기본값은 temperature 를 받는 gpt-4.1-mini 로 둔다 (app/ai/openai_compat.py 참고).
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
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
    # 프롬프트 버전을 올렸을 때 다시 요약할 하한(시행일·발의일).
    # 그 전 것은 옛 버전 요약을 그대로 쓴다. 비우면 전부 다시 만든다(비용 주의). v5 는 11월 1일부터.
    ai_resummarize_since: date | None = date(2026, 11, 1)

    # --- 소셜 / 공유 ---
    kakao_js_key: str | None = None
    # 카카오 로그인. REST 키가 OAuth client_id 역할, 시크릿은 콘솔 [보안] 활성화 시 필수.
    kakao_rest_key: str | None = None
    kakao_client_secret: str | None = None
    # 구글 로그인 (OAuth 웹 애플리케이션 클라이언트). 비우면 구글 로그인만 503.
    google_client_id: str | None = None
    google_client_secret: str | None = None
    jwt_secret: str = DEV_JWT_SECRET
    # 좋아요/싫어요. 비우면 dev 에서만 켠다. 운영에서 켜면 JWT(소셜 로그인) 전용이고
    # X-Dev-User 스텁은 prod 에서 어차피 막힌다(app/auth.py) — 단, 카카오 키가 있어야 의미가 있다.
    reactions_enabled: bool | None = None

    # --- API 서버 ---
    # 브라우저가 API 를 직접 부르는 출처(쉼표 구분). 운영은 웹 도메인으로 바꾼다.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- 텔레그램 채널 (.docs/07 11절) ---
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

    # 아침 배치가 오늘 시행분을 한 건씩 자동 게시(텔레그램 + 연결된 SNS).
    #   all: 전건 / laws: 법률만(시행령·규칙은 관리자 DM 선별로) / off: 전부 관리자 선별
    auto_post_mode: Literal["all", "laws", "off"] = "all"
    # 아침 요약 한 장(텔레그램 채널 글 + 스레드 글). off 면 채널·SNS 엔 고른 것만 나간다
    #   (관리자 선별 DM 은 그대로 온다)
    morning_summary: Literal["on", "off"] = "on"
    auto_post_limit: int = 60  # 하루 상한 (인스타 API 한도 100/일, 법률 먼저 채운다)
    auto_post_interval: float = 5.0  # 건 사이 간격(초) — 텔레그램 채널 분당 20건 한도
    # 자동 게시가 나가는 채널(쉼표). SNS 는 관리자 페이지(/admin/posts)에서 골라 올리는 게 기본.
    #   telegram / telegram,threads / telegram,threads,instagram
    auto_post_channels: str = "telegram"

    # --- 관리자 페이지 (/admin/posts) ---
    # 들어갈 수 있는 사용자 id(users.id, 쉼표). 비우면 아무도 못 들어간다.
    # 찾기: `uv run python -m app.tools.admin_users` (닉네임·로그인 수단과 함께 찍힌다).
    admin_user_ids: str = ""

    # --- SNS 자동 게시 (.docs/12) — 토큰은 DB(social_tokens)에, 여기엔 발급용 앱 정보만 ---
    # `python -m app.tools.social_auth <채널> --login` 이 쓴다. 비워도 게시 자체는 돈다.
    # 스레드: Meta 앱 대시보드 > Threads 사용 사례 설정의 Threads 앱 ID·시크릿.
    threads_app_id: str | None = None
    threads_app_secret: str | None = None
    # 인스타: Unified login — Meta 앱(앱 설정 > 기본 설정)의 앱 ID·시크릿과
    # Instagram API > API setup with Unified login 에서 만든 로그인 구성 ID.
    instagram_app_id: str | None = None
    instagram_app_secret: str | None = None
    instagram_login_config_id: str | None = None
    # OAuth 가 code 를 돌려보낼 주소. Meta 앱에 등록한 값과 글자까지 같아야 한다.
    social_oauth_redirect: str = "https://todaylaw.site/"

    # 공개 사이트 주소 — 메시지 링크와 캡처 이미지 URL 에 쓴다(텔레그램이 직접 가져간다).
    site_url: str = Field(
        "http://localhost:3000",
        validation_alias=AliasChoices("SITE_URL", "NEXT_PUBLIC_SITE_URL"),
    )

    # 배치 완료 후 Next.js On-Demand Revalidation (web/app/api/revalidate). 비우면 호출하지 않는다.
    revalidate_secret: str | None = None

    # --- 경로 ---
    fixtures_dir: Path = Field(default_factory=lambda: REPO_ROOT / ".fixtures")

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        return normalize_db_url(value)

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def reactions_on(self) -> bool:
        return self.reactions_enabled if self.reactions_enabled is not None else not self.is_prod

    @property
    def auto_post_channel_list(self) -> list[str]:
        return [c.strip() for c in self.auto_post_channels.split(",") if c.strip()]

    @property
    def admin_user_id_set(self) -> frozenset[str]:
        return frozenset(u.strip().lower() for u in self.admin_user_ids.split(",") if u.strip())

    @model_validator(mode="after")
    def _reject_dev_defaults_in_prod(self) -> Settings:
        if not self.is_prod:
            return self
        problems = []
        if self.jwt_secret == DEV_JWT_SECRET:
            problems.append("JWT_SECRET 이 개발용 기본값")
        elif len(self.jwt_secret.encode()) < 32:
            # RFC 7518 — HS256 키는 32바이트 이상. 짧으면 토큰 위조가 쉬워진다.
            problems.append("JWT_SECRET 이 32자 미만 (openssl rand -hex 32 로 생성하세요)")
        if _is_local(self.database_url):
            # 엔진은 지연 연결이라 이걸 안 잡으면 /healthz 는 ok, 모든 조회는 500 인 채로 떠 있는다
            problems.append("DATABASE_URL 이 localhost (운영 DB 주소를 넣으세요)")
        if _is_local(self.site_url):
            problems.append(f"SITE_URL 이 {self.site_url}")
        if not self.cors_origin_list or any(_is_local(o) for o in self.cors_origin_list):
            problems.append(f"CORS_ORIGINS 가 {self.cors_origins!r}")
        if self.reactions_enabled and not self.kakao_rest_key:
            problems.append(
                "REACTIONS_ENABLED=true 인데 KAKAO_REST_KEY 가 없음 (로그인 없이는 반응 불가)"
            )
        if problems:
            raise ValueError(
                "APP_ENV=prod 인데 " + " · ".join(problems) + " 입니다. 운영 값을 채우세요."
            )
        return self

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
            "openai": ("OPENAI_API_KEY", self.openai_api_key),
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


def normalize_db_url(url: str) -> str:
    """복사한 접속 문자열을 psycopg 용으로 맞춘다.

    - `postgres://` · `postgresql://` · 예전 `postgresql+asyncpg://` → `postgresql+psycopg://`
      (드라이버가 없으면 설치 안 된 psycopg2 를 찾는다)
    - 예전 asyncpg 표기 `ssl=require` → `sslmode=require`
    - 로컬이 아닌 DB 는 `sslmode=require` 를 붙인다 — 기본값(prefer)은 암호화가 안 되면 그냥
    평문으로 붙는다
    """
    for prefix in ("postgres://", "postgresql://", "postgresql+asyncpg://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix) :]
            break
    url = re.sub(r"([?&])ssl=", r"\1sslmode=", url)
    if not _is_local(url) and "sslmode=" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


def _is_local(url: str) -> bool:
    return any(h in url for h in ("localhost", "127.0.0.1", "0.0.0.0"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
