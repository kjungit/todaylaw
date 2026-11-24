"""재배포 없이 바꾸는 운영 설정 — app_settings 행이 env 값을 덮어쓴다.

관리자 페이지(/admin/settings)가 저장하고, 배치(app/ingest/run.py)가 시작할 때 적용한다.
덮어쓸 수 있는 키는 OVERRIDABLE 에 적힌 것뿐이다 — 비밀값·접속 정보는 여기로 바꾸지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import AppSetting

CHANNELS = ("telegram", "threads", "instagram")


@dataclass(frozen=True, slots=True)
class Spec:
    key: str
    label: str
    help: str
    kind: str  # choice | channels | int
    options: tuple[str, ...] = ()
    minimum: int = 0
    maximum: int = 0


OVERRIDABLE: dict[str, Spec] = {
    "auto_post_mode": Spec(
        "auto_post_mode",
        "아침 자동 게시",
        "all 전건 / laws 법률만(시행령·규칙은 선별) / off 전부 선별",
        "choice",
        ("all", "laws", "off"),
    ),
    "morning_summary": Spec(
        "morning_summary",
        "아침 요약 글",
        "on 텔레그램 채널·스레드에 그날 요약 / off 안 올림(고른 것만 게시)",
        "choice",
        ("on", "off"),
    ),
    "auto_post_channels": Spec(
        "auto_post_channels",
        "자동 게시 채널",
        "자동으로 나가는 채널. SNS 는 게시 관리에서 골라 올리는 게 기본",
        "channels",
        CHANNELS,
    ),
    "auto_post_limit": Spec(
        "auto_post_limit",
        "하루 자동 게시 상한",
        "인스타 API 한도 100/일. 법률 먼저 채운다",
        "int",
        minimum=0,
        maximum=200,
    ),
    "telegram_ops_report": Spec(
        "telegram_ops_report",
        "배치 보고 DM",
        "all 매 실행 / problems 실패·한도 소진 때만 / off",
        "choice",
        ("all", "problems", "off"),
    ),
}


def validate(key: str, value: str) -> str:
    """저장 전 검사. 잘못된 값은 ValueError — 배치가 기동 때 넘어지지 않게 여기서 막는다."""
    spec = OVERRIDABLE.get(key)
    if spec is None:
        raise ValueError(f"바꿀 수 없는 설정: {key}")
    value = value.strip()
    if spec.kind == "choice":
        if value not in spec.options:
            raise ValueError(f"{spec.label}: {', '.join(spec.options)} 중 하나")
        return value
    if spec.kind == "channels":
        names = [v.strip() for v in value.split(",") if v.strip()]
        unknown = [n for n in names if n not in spec.options]
        if not names or unknown:
            raise ValueError(f"{spec.label}: {', '.join(spec.options)} 중에서 쉼표로")
        return ",".join(dict.fromkeys(names))
    if spec.kind == "int":
        try:
            number = int(value)
        except ValueError:
            raise ValueError(f"{spec.label}: 숫자") from None
        if not spec.minimum <= number <= spec.maximum:
            raise ValueError(f"{spec.label}: {spec.minimum}~{spec.maximum}")
        return str(number)
    raise ValueError(key)


def env_value(settings: Settings, key: str) -> str:
    return str(getattr(settings, key))


async def load_overrides(session: AsyncSession) -> dict[str, str]:
    rows = (await session.execute(select(AppSetting))).scalars()
    return {row.key: row.value for row in rows if row.key in OVERRIDABLE}


async def apply_overrides(session: AsyncSession, settings: Settings) -> list[str]:
    """DB 값을 settings 객체에 덮어쓴다. 돌려주는 값은 사람이 읽는 메모(바뀐 것만)."""
    notes = []
    for key, value in (await load_overrides(session)).items():
        try:
            clean = validate(key, value)
        except ValueError:
            continue  # 손으로 잘못 넣은 행은 무시 — env 값으로 돈다
        spec = OVERRIDABLE[key]
        typed: object = int(clean) if spec.kind == "int" else clean
        if getattr(settings, key) != typed:
            setattr(settings, key, typed)
            notes.append(f"{spec.label}: {clean} (관리자 설정)")
    return notes


async def save_overrides(session: AsyncSession, values: dict[str, str | None]) -> None:
    """None 이면 행을 지워 env 값으로 돌아간다. 검사는 호출 쪽(validate)에서 끝낸 값."""
    for key, value in values.items():
        if value is None:
            await session.execute(delete(AppSetting).where(AppSetting.key == key))
        else:
            await session.execute(
                pg_insert(AppSetting)
                .values(key=key, value=value)
                .on_conflict_do_update(index_elements=["key"], set_={"value": value})
            )
    await session.commit()
