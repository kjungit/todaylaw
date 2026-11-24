"""텔레그램 채널 포스팅 (.docs/07_공유디자인.md 11절).

발송 정책: 아침 요약 1건 + 관리자가 고른 2~3건 개별 발송.
하루 시행 건수가 수십 건이고 대부분이 시행령·규칙이라 **전건 자동 발송은 하지 않는다.**
선별은 별도 웹 어드민 없이 봇 DM 의 인라인 버튼으로 끝낸다.

발송 실패는 본 서비스에 영향이 없어야 한다 — 예외를 던지지 않고 로그만 남기고 None 을 돌려준다.
parse_mode 는 HTML (법령명에 특수문자가 섞여도 escape 만 하면 안전).
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

DIGEST_LIMIT = 10  # 아침 요약은 가독성 때문에 10건까지 (상한 4096자에는 한참 못 미친다)
POST_CALLBACK = "post:"


class Telegram(Protocol):
    async def send_message(
        self, chat_id: str | int, text: str, reply_markup: dict | None = None
    ) -> dict | None: ...

    async def send_photo(self, chat_id: str | int, photo_url: str, caption: str) -> dict | None: ...

    async def edit_reply_markup(
        self, chat_id: str | int, message_id: int, reply_markup: dict
    ) -> dict | None: ...

    async def answer_callback(self, callback_id: str, text: str) -> dict | None: ...


@dataclass
class StubTelegram:
    """키 없이 쓰는 기본 구현. 보낸 것을 기록만 한다 (테스트·로컬 확인용)."""

    sent: list[dict[str, Any]] = field(default_factory=list)
    fail: bool = False  # True 면 발송 실패를 흉내 낸다

    async def _record(self, method: str, **payload: Any) -> dict | None:
        log.info("[telegram stub] %s %s", method, payload)
        if self.fail:
            return None
        self.sent.append({"method": method, **payload})
        return {"ok": True}

    async def send_message(self, chat_id, text, reply_markup=None):
        return await self._record(
            "sendMessage", chat_id=chat_id, text=text, reply_markup=reply_markup
        )

    async def send_photo(self, chat_id, photo_url, caption):
        return await self._record("sendPhoto", chat_id=chat_id, photo=photo_url, caption=caption)

    async def edit_reply_markup(self, chat_id, message_id, reply_markup):
        return await self._record(
            "editMessageReplyMarkup",
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )

    async def answer_callback(self, callback_id, text):
        return await self._record("answerCallbackQuery", callback_query_id=callback_id, text=text)


class LiveTelegram:
    """Bot API 실호출. 레이트리밋(분당 20건)은 이 정책에선 걸릴 일이 없다."""

    def __init__(self, token: str) -> None:
        self._client = httpx.AsyncClient(
            base_url=f"https://api.telegram.org/bot{token}", timeout=httpx.Timeout(15.0)
        )

    async def _call(self, method: str, payload: dict[str, Any]) -> dict | None:
        try:
            response = await self._client.post(f"/{method}", json=payload)
            body = response.json()
            if not body.get("ok"):
                log.warning("telegram %s 실패: %s", method, body.get("description"))
                return None
            return body
        except Exception as exc:  # noqa: BLE001 — 발송 실패가 서비스로 번지지 않게
            log.warning("telegram %s 예외: %s", method, exc)
            return None

    async def send_message(self, chat_id, text, reply_markup=None):
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return await self._call("sendMessage", payload)

    async def send_photo(self, chat_id, photo_url, caption):
        return await self._call(
            "sendPhoto",
            {"chat_id": chat_id, "photo": photo_url, "caption": caption, "parse_mode": "HTML"},
        )

    async def edit_reply_markup(self, chat_id, message_id, reply_markup):
        return await self._call(
            "editMessageReplyMarkup",
            {"chat_id": chat_id, "message_id": message_id, "reply_markup": reply_markup},
        )

    async def answer_callback(self, callback_id, text):
        return await self._call(
            "answerCallbackQuery", {"callback_query_id": callback_id, "text": text}
        )


@lru_cache
def _live(token: str) -> LiveTelegram:
    return LiveTelegram(token)


_stub = StubTelegram()


def get_telegram(settings: Settings | None = None) -> Telegram:
    """TELEGRAM_MODE 에 따라 고른다."""
    settings = settings or get_settings()
    if settings.telegram_mode == "live":
        assert settings.telegram_bot_token  # config 검증에서 보장
        return _live(settings.telegram_bot_token)
    return _stub


def telegram_dependency() -> Telegram:
    """FastAPI 의존성 (테스트에서 교체).

    get_telegram 처럼 인자가 있으면 FastAPI 가 그 인자를 요청 본문 필드로 오인한다.
    """
    return get_telegram()


# --- 메시지 ---------------------------------------------------------------

@dataclass(slots=True)
class PostItem:
    """발송 후보 한 건 — 시행 법령 버전(kind="law") 또는 발의 의안(kind="bill").

    법령은 version_id·law_id, 의안은 bill_id 가 채워진다. `effective_date` 는 기준일 — 법령은
    시행일, 의안은 발의일. `key` 는 관리자 API 가 쓰는 대상 식별자
    (법령: 버전 id 숫자, 의안: bill_id).
    """

    version_id: int | None
    law_id: str | None
    official_name: str
    law_type: str | None
    dept_name: str | None
    effective_date: date
    easy_name: str | None = None
    one_liner: str | None = None
    impact: str | None = None  # 영향도 (ai.summarizer.IMPACTS). 관리자 "생활 밀접만" 필터용
    # 현행(그 법령의 마지막 버전)이 아니면 링크가 그날 버전을 가리켜야 한다 (?on=)
    is_current: bool = True
    kind: str = "law"  # law | bill
    bill_id: str | None = None
    proposer: str | None = None  # 의안: "홍길동 의원 외 9인"
    committee: str | None = None  # 의안: 소관위 (회부 전이면 None)
    # 의안 해시태그용 — 대표발의 의원 · 발의자 정당(많은 순). 위원장·정부 발의면 비어 있다
    members: tuple[str, ...] = ()
    parties: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()  # AI 요약의 내용 키워드 (없으면 빈 값)

    @property
    def key(self) -> str:
        return self.bill_id if self.kind == "bill" else str(self.version_id)


def is_bill_key(key: str) -> bool:
    """관리자 API 의 대상 식별자 — 숫자면 법령 버전 id, 아니면 bill_id (PRC_… 꼴)."""
    return not key.isdigit()


def _e(text: str) -> str:
    return html.escape(text, quote=False)


def _day(d: date) -> str:
    return f"{d.month}월 {d.day}일"


def law_url(site_url: str, law_id: str, on: date | None = None) -> str:
    """법령 상세 주소. `on` 은 현행이 아닌 버전의 시행일 — 웹의 `lawPath` 와 같은 규칙."""
    url = f"{site_url.rstrip('/')}/law/{law_id}"
    return f"{url}?on={on.isoformat()}" if on else url


def bill_url(site_url: str, bill_id: str) -> str:
    return f"{site_url.rstrip('/')}/bill/{bill_id}"


def item_url(site_url: str, item: PostItem) -> str:
    if item.kind == "bill":
        return bill_url(site_url, item.bill_id or "")
    return law_url(site_url, item.law_id or "", None if item.is_current else item.effective_date)


def _bill_meta(item: PostItem) -> str:
    """의안 캡션 꼬리 — 정식명칭 · 발의자 · 소관위."""
    return " · ".join(x for x in (item.official_name, item.proposer, item.committee) if x)


def pick_digest(items: list[PostItem]) -> list[PostItem]:
    """아침 요약 대상 — 법률 위주로 10건까지. 법률이 모자라면 나머지로 채운다."""
    laws = [i for i in items if i.law_type == "법률"]
    rest = [i for i in items if i.law_type != "법률"]
    return (laws + rest)[:DIGEST_LIMIT]


def digest_text(day: date, items: list[PostItem], site_url: str) -> str:
    """📅 9월 1일 오늘부터 시행 (법률 7건) + 목록 + 전체 보기 링크."""
    picked = pick_digest(items)
    law_count = sum(1 for i in items if i.law_type == "법률")
    lines = [f"📅 {_day(day)} 오늘부터 시행 (법률 {law_count}건)", ""]
    for n, item in enumerate(picked, 1):
        lines.append(f"{n}. {_e(item.official_name)}")
        lines.append(f"   → {item_url(site_url, item)}")
    lines += [
        "",
        f"시행령·규칙 포함 전체 {len(items)}건 보기",
        f"→ {day_url(site_url, day)}",
    ]
    return "\n".join(lines)


def day_url(site_url: str, day: date) -> str:
    return f"{site_url.rstrip('/')}/date/{day.isoformat()}"


SOCIAL_DIGEST_LIMIT = 5  # SNS 요약은 짧게 — 스레드는 500자 상한


def digest_social_text(day: date, items: list[PostItem], site_url: str) -> str:
    """SNS 용 아침 요약(HTML 없음). 법률 위주 5건 + 전체 보기 링크."""
    picked = pick_digest(items)[:SOCIAL_DIGEST_LIMIT]
    law_count = sum(1 for i in items if i.law_type == "법률")
    lines = [f"📅 {_day(day)} 오늘부터 시행되는 법 (법률 {law_count}건 · 전체 {len(items)}건)", ""]
    for n, item in enumerate(picked, 1):
        name = item.easy_name or item.official_name
        tail = "" if name == item.official_name else f" ({item.official_name})"
        lines.append(f"{n}. {name}{tail}")
    lines += ["", f"전체 보기 → {day_url(site_url, day)}", "", "#오늘의법 #법령 #시행"]
    return "\n".join(lines)


def candidates_message(day: date, items: list[PostItem]) -> tuple[str, dict]:
    """관리자 DM — 후보 목록과 발송 버튼. 관리자는 타이핑 없이 버튼만 누른다."""
    lines = [f"📋 {_day(day)} 시행 {len(items)}건. 발송할 것 선택:", ""]
    keyboard = []
    for n, item in enumerate(items, 1):
        dept = f" ({_e(item.dept_name)})" if item.dept_name else ""
        lines.append(f"{n}. {_e(item.official_name)}{dept}")
        button = {
            "text": f"발송 {n}. {item.official_name[:24]}",
            "callback_data": f"{POST_CALLBACK}{item.version_id}",
        }
        keyboard.append([button])
    return "\n".join(lines), {"inline_keyboard": keyboard}


def _head(item: PostItem, today: date) -> str:
    """캡션 첫 줄 — 법령 "오늘부터 시행" / 의안 "11월 4일 발의" (의안은 '오늘'을 따지지 않는다)."""
    if item.kind == "bill":
        return f"📝 {_day(item.effective_date)} 발의"
    if item.effective_date == today:
        return "💡 오늘부터 시행"
    return f"💡 {_day(item.effective_date)} 시행"


def post_caption(item: PostItem, today: date, site_url: str) -> str:
    """개별 포스팅 캡션 — 캡처 이미지와 함께 간다."""
    lines = [_head(item, today), ""]
    lines.append(f"<b>{_e(item.easy_name or item.official_name)}</b>")
    if item.one_liner:
        lines.append(_e(item.one_liner))
    if item.kind == "bill":
        meta = _bill_meta(item)
    else:
        meta = " · ".join(x for x in (item.official_name, item.dept_name) if x)
    lines += ["", _e(meta), f"→ {item_url(site_url, item)}"]
    return "\n".join(lines)


def hashtag(word: str) -> str:
    """해시태그 한 개 — 공백·기호는 태그를 끊으므로 뺀다 ("더불어 민주당" → #더불어민주당)."""
    return "#" + re.sub(r"[^\w]", "", word)


_NAME_TAIL = re.compile(
    r"\s*(일부개정|전부개정|제정|폐지)?법률안$|\s*(시행령|시행규칙)$|\s*일부개정령안?$"
)


def law_name_tag(official_name: str) -> str | None:
    """법령명 해시태그 — "고등교육법 일부개정법률안(대안)" · "고등교육법 시행령" → #고등교육법."""
    name = re.sub(r"\(.*?\)|「|」", "", official_name).strip()
    name = _NAME_TAIL.sub("", name).strip()
    tag = hashtag(name)
    return tag if 1 < len(tag) <= 21 else None


def social_caption(item: PostItem, today: date, site_url: str) -> str:
    """SNS 캡션(HTML 없음) — 스레드·인스타 공용. 해시태그는 끝에.

    링크 줄은 넣지 않는다 — 인스타 캡션 링크는 눌리지 않고, 긴 주소가 본문을 어지럽힌다.
    """
    lines = [_head(item, today), "", item.easy_name or item.official_name]
    if item.one_liner:
        lines.append(item.one_liner)
    name_tag = law_name_tag(item.official_name)
    if item.kind == "bill":
        meta = _bill_meta(item)
        base = ["#오늘의법", "#법안", "#국회"]
        words = (*item.keywords, *item.members, *item.parties)
    else:
        meta = " · ".join(x for x in (item.official_name, item.dept_name) if x)
        base = ["#오늘의법", "#법령", "#시행"]
        words = item.keywords
    extra = [name_tag] if name_tag else []
    extra += [hashtag(w) for w in words if hashtag(w) != "#"]
    tags = " ".join(dict.fromkeys([*base, *extra]))
    lines += ["", meta, "", tags]
    return "\n".join(lines)


def capture_url(
    site_url: str,
    law_id: str,
    on: date | None = None,
    fmt: str | None = None,
    type_: str = "law",
) -> str:
    """요약 카드 이미지 주소 (웹 /api/capture). 현행이 아닌 버전은 on=, 인스타는 format=jpg."""
    url = f"{site_url.rstrip('/')}/api/capture?type={type_}&id={law_id}"
    if on:
        url += f"&on={on.isoformat()}"
    if fmt:
        url += f"&format={fmt}"
    return url


def item_capture_url(site_url: str, item: PostItem, fmt: str | None = None) -> str:
    if item.kind == "bill":
        return capture_url(site_url, item.bill_id or "", None, fmt, type_="bill")
    return capture_url(
        site_url, item.law_id or "", None if item.is_current else item.effective_date, fmt
    )


def mark_posted(reply_markup: dict | None, callback_data: str) -> dict:
    """누른 버튼을 '✅ 발송됨' 으로 바꾼 키보드. 다시 눌러도 아무 일 없게 noop 으로 둔다."""
    rows = (reply_markup or {}).get("inline_keyboard") or []
    new_rows = []
    for row in rows:
        new_row = []
        for button in row:
            if button.get("callback_data") == callback_data:
                label = button.get("text", "").removeprefix("발송 ")
                button = {"text": f"✅ 발송됨 {label}", "callback_data": "noop"}
            new_row.append(button)
        new_rows.append(new_row)
    return {"inline_keyboard": new_rows}
