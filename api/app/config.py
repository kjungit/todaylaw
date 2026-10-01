"""환경설정.

API 키는 전부 Optional 이다. 키가 없어도 fixture/stub 모드로 전체 파이프라인이 돈다.
`live`/`claude` 모드를 선택했는데 키가 비어 있으면 **기동 시점에** 명확히 실패시킨다
(런타임에 조용히 빈 응답을 받는 것보다 낫다).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "api" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- 동작 모드 ---
    data_source: Literal["fixture", "live"] = "fixture"
    ai_provider: Literal["stub", "claude"] = "stub"

    # --- DB ---
    database_url: str = "postgresql+asyncpg://todaylaw:todaylaw@localhost:5432/todaylaw"

    # --- 공공 API ---
    law_api_oc: str | None = None
    law_api_base: str = "http://www.law.go.kr/DRF"
    assembly_api_key: str | None = None
    assembly_api_base: str = "https://open.assembly.go.kr/portal/openapi"

    # --- AI ---
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5"

    # --- 소셜 / 공유 ---
    kakao_js_key: str | None = None
    jwt_secret: str = "dev-only-not-for-production"

    # --- 원문 아카이브 ---
    # 법령 본문(전체 조문)은 DB에 넣지 않고 여기에만 원문 그대로 보관한다.
    archive_backend: Literal["local", "s3"] = "local"
    archive_dir: Path = Field(default_factory=lambda: REPO_ROOT / ".archive")
    s3_bucket: str | None = None
    aws_region: str = "ap-northeast-2"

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
        if self.ai_provider == "claude" and not self.anthropic_api_key:
            raise ValueError(
                "AI_PROVIDER=claude 인데 ANTHROPIC_API_KEY 가 비어 있습니다. "
                "키를 채우거나 AI_PROVIDER=stub 으로 두세요."
            )
        if self.archive_backend == "s3" and not self.s3_bucket:
            raise ValueError(
                "ARCHIVE_BACKEND=s3 인데 S3_BUCKET 이 비어 있습니다. "
                "버킷을 채우거나 ARCHIVE_BACKEND=local 로 두세요."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
