"""DATA_SOURCE 설정에 따라 어댑터를 고른다. 호출부는 이 함수만 쓴다."""

from __future__ import annotations

from app.config import Settings, get_settings
from app.ingest.client import AssemblyClient, LawClient


def make_law_client(settings: Settings | None = None) -> LawClient:
    settings = settings or get_settings()
    if settings.data_source == "live":
        from app.ingest.live import LiveLawClient

        return LiveLawClient(settings)
    from app.ingest.fixture import FixtureLawClient

    return FixtureLawClient(settings.fixtures_dir)


def make_assembly_client(settings: Settings | None = None) -> AssemblyClient:
    settings = settings or get_settings()
    if settings.data_source == "live":
        from app.ingest.live import LiveAssemblyClient

        return LiveAssemblyClient(settings)
    from app.ingest.fixture import FixtureAssemblyClient

    return FixtureAssemblyClient(settings.fixtures_dir)

