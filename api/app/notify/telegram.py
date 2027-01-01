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

    async def send_album(
        self, chat_id: str | int, photo_urls: list[str], caption: str
    ) -> dict | None: ...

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

    async def send_album(self, chat_id, photo_urls, caption):
        return await self._record(
            "sendMediaGroup", chat_id=chat_id, photos=photo_urls, caption=caption
        )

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
            base_url=f"https://api.telegram.org/bot{token}"
        )

    async def _call(
        self, method: str, payload: dict[str, Any], timeout: float = 15.0
    ) -> dict | None:
        try:
            response = await self._client.post(f"/{method}", json=payload, timeout=timeout)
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

    async def send_album(self, chat_id, photo_urls, caption):
        """여러 장을 한 묶음으로 (2~10장). 캡션은 첫 장에만 달아야 묶음의 글로 보인다."""
        media: list[dict[str, Any]] = [{"type": "photo", "media": url} for url in photo_urls]
        media[0] |= {"caption": caption, "parse_mode": "HTML"}
        # 텔레그램이 그림을 전부 받아 간 뒤에 답한다 — 늦은 답을 실패로 알고 두 번 올리지 않게 길게
        return await self._call("sendMediaGroup", {"chat_id": chat_id, "media": media}, timeout=45)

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

@dataclass(frozen=True, slots=True)
class VoteNews:
    """본회의 표결 소식 — 숫자는 국회 기록 그대로. 다시 표결했으면 숫자는 첫 표결의 것이다."""

    first_date: date
    yes: int
    no: int
    abstain: int
    absent: int
    passed: bool  # 마지막 결과
    revoted: bool = False
    amended: bool = False  # 내용을 고쳐 통과(수정가결)
    has_parties: bool = False  # 정당별 집계가 있어 표결 이미지를 그릴 수 있나
    promulgated: bool = False
    starts: date | None = None  # 공포된 법의 시행일 (알 때만)

    @property
    def result(self) -> str:
        return f"{'재표결' if self.revoted else '본회의'} {'통과' if self.passed else '부결'}"

    @property
    def counts(self) -> str:
        return f"찬성 {self.yes} · 반대 {self.no} · 기권 {self.abstain} · 불참 {self.absent}"


@dataclass(slots=True)
class PostItem:
    """발송 후보 한 건 — 시행 법령 버전(law) · 발의 의안(bill) · 본회의 표결(vote).

    법령은 version_id·law_id, 의안은 bill_id 가 채워진다. `effective_date` 는 기준일 — 법령은
    시행일, 발의는 발의일, 표결은 (마지막) 표결일. `key` 는 관리자 API 가 쓰는 대상 식별자
    (법령: 버전 id 숫자, 발의: bill_id, 표결: "vote:" + bill_id).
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
    kind: str = "law"  # law | bill | vote
    vote: VoteNews | None = None  # kind="vote" 만
    bill_id: str | None = None
    proposer: str | None = None  # 의안: "홍길동 의원 외 9인"
    committee: str | None = None  # 의안: 소관위 (회부 전이면 None)
    # 의안 해시태그용 — 대표발의 의원 · 발의자 정당(많은 순). 위원장·정부 발의면 비어 있다
    members: tuple[str, ...] = ()
    parties: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()  # AI 요약의 내용 키워드 (없으면 빈 값)

    @property
    def key(self) -> str:
        if self.kind == "vote":
            return f"{VOTE_KEY}{self.bill_id}"
        return self.bill_id if self.kind == "bill" else str(self.version_id)


VOTE_KEY = "vote:"  # 본회의 표결 소식의 대상 식별자 앞머리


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
    if item.kind != "law":
        return bill_url(site_url, item.bill_id or "")
    return law_url(site_url, item.law_id or "", None if item.is_current else item.effective_date)


def _bill_meta(item: PostItem) -> str:
    """의안 캡션 꼬리 — 정식명칭 · 발의자 · 소관위. 쉬운 이름이 없으면 제목과 같아 뺀다."""
    name = item.official_name if item.easy_name else None
    return " · ".join(x for x in (name, item.proposer, item.committee) if x)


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
    """캡션 첫 줄 — 법령 "오늘(9월 21일)부터 시행" · "9월 21일부터 시행" / 의안 "11월 4일 발의".

    법령은 올리는 날이 시행일일 때만 '오늘'이라고 쓴다. 나중에 읽어도 맞게 날짜를 늘 함께 적고,
    해가 다르면 연도까지 적는다. 의안은 '오늘'을 따지지 않는다.
    """
    if item.vote:
        return f"🗳️ {_day(item.effective_date)} {item.vote.result}"
    if item.kind == "bill":
        return f"📝 {_day(item.effective_date)} 발의"
    day = _day(item.effective_date)
    if item.effective_date == today:
        return f"💡 오늘({day})부터 시행"
    year = "" if item.effective_date.year == today.year else f"{item.effective_date.year}년 "
    return f"💡 {year}{day}부터 시행"


_LAW_HEAD = re.compile(r"💡 (오늘(\(\d+월 \d+일\))?|(\d+년 )?\d+월 \d+일)(부터)? 시행")


def refresh_head(caption: str, item: PostItem, today: date) -> str:
    """고쳐 둔 본문의 첫 줄이 기본 문구면 올리는 날 기준으로 바꾼다.

    어제 저장한 "오늘부터 시행" 이 오늘 그대로 나가지 않게. 첫 줄을 직접 고쳐 썼으면 두고 본다.
    """
    first, sep, rest = caption.partition("\n")
    if item.kind != "law" or not _LAW_HEAD.fullmatch(first.strip()):
        return caption
    return f"{_head(item, today)}{sep}{rest}"


def _vote_counts(vote: VoteNews) -> str:
    return f"첫 표결({_day(vote.first_date)}) {vote.counts}" if vote.revoted else vote.counts


def _vote_notes(item: PostItem) -> list[str]:
    """요약 아래 붙는 안내 — 고쳐서 통과했는지, 언제부터 시행되는지."""
    vote = item.vote
    if vote is None or not vote.passed:
        return []
    notes = []
    if vote.amended:
        # AI 요약은 제안이유로 만든다 — 고쳐진 최종 내용과 다를 수 있다
        tail = " 위 요약은 발의 때 내용이에요." if item.one_liner else ""
        notes.append(f"국회에서 내용을 고쳐 통과했어요.{tail}")
    if vote.starts:
        notes.append(f"{vote.starts.year}년 {_day(vote.starts)}부터 시행돼요.")
    elif not vote.promulgated:
        notes.append("아직 공포 전이에요.")
    return ["", *notes] if notes else []


def post_caption(item: PostItem, today: date, site_url: str) -> str:
    """개별 포스팅 캡션 — 캡처 이미지와 함께 간다."""
    lines = [_head(item, today)]
    if item.vote:
        lines.append(_vote_counts(item.vote))
    lines += ["", f"<b>{_e(item.easy_name or item.official_name)}</b>"]
    if item.one_liner:
        lines.append(_e(item.one_liner))
    lines += _vote_notes(item)
    if item.kind != "law":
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
    lines = [_head(item, today)]
    if item.vote:
        lines.append(_vote_counts(item.vote))
    lines += ["", item.easy_name or item.official_name]
    if item.one_liner:
        lines.append(item.one_liner)
    lines += _vote_notes(item)
    name_tag = law_name_tag(item.official_name)
    if item.kind != "law":
        meta = _bill_meta(item)
        base = ["#오늘의법", "#법안", "#국회", *(["#본회의"] if item.vote else [])]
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
        # 표결을 마친 뒤에 올려도 발의 소식은 발의 카드로 — 글과 그림이 어긋나지 않게
        return capture_url(site_url, item.bill_id or "", None, fmt, type_="bill") + "&stage=propose"
    if item.kind == "vote":
        return capture_url(site_url, item.bill_id or "", None, fmt, type_="bill")
    return capture_url(
        site_url, item.law_id or "", None if item.is_current else item.effective_date, fmt
    )


def item_images(site_url: str, item: PostItem, fmt: str | None = None) -> list[str]:
    """올라가는 그림들 — 요약 카드, 그리고 표결 소식이면 정당별 표결 카드까지 두 장."""
    first = item_capture_url(site_url, item, fmt)
    if item.vote and item.vote.has_parties:
        return [first, f"{first}&n=vote"]
    return [first]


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
