"""개정문 파서 — 이 서비스에서 가장 깨지기 쉬운 부분.

한국 법령은 **개정문 방식**을 쓴다. 개정 법률의 본문은 이렇게 생겼다.

    제43조제2항 중 "2년"을 "3년"으로 한다.

그 자체로는 의미를 알 수 없고, 피개정 법령의 해당 조문과 대비해야만 읽힌다
(국회 제출 법률안에 신구조문대비표를 첨부하는 이유가 이것이다).
여기서 하는 일은 **"어느 조문이 바뀌었는지" 위치를 특정**하는 것뿐이고,
실제 전/후 본문은 이번 버전과 직전 버전의 본문(원문 아카이브)에서 가져온다.

패턴은 다양해서 100% 자동화가 불가능하다. 매칭 실패는 버리지 않고 `matched=False` 로
돌려주며, 호출부는 parse_confidence=0 으로 격리한 뒤 **비교표 대신 개정문 원문**을 노출한다.
폴백은 예외가 아니라 정상 경로다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class AmendOp(StrEnum):
    replace_phrase = "replace_phrase"  # 제N조 중 "A"를 "B"로 한다
    replace_article = "replace_article"  # 제N조를 다음과 같이 한다
    insert_article = "insert_article"  # 제N조를 신설한다
    delete_article = "delete_article"  # 제N조를 삭제한다
    unknown = "unknown"


@dataclass(slots=True)
class AmendmentTarget:
    article_no: str
    article_sub_no: str
    paragraph_no: str
    op: AmendOp
    old_phrase: str | None
    new_phrase: str | None
    clause: str
    matched: bool


# 조문 위치: 제43조의2제2항제1호 …
_LOCATOR = r"제(?P<no>\d+)조(?:의(?P<sub>\d+))?(?:제(?P<para>\d+)항)?(?:제(?P<item>\d+)호)?"

# 따옴표는 직선("), 좌우 곡선(“ ”), 홑따옴표가 섞여 나온다.
_Q = r"[\"'“”‘’]"

_PATTERNS: tuple[tuple[re.Pattern[str], AmendOp], ...] = (
    # 제43조제2항 중 "2년"을 "3년"으로 한다
    (
        re.compile(
            _LOCATOR
            + rf"\s*(?:중|가운데)\s*{_Q}(?P<old>.+?){_Q}\s*(?:을|를)\s*"
            + rf"{_Q}(?P<new>.+?){_Q}\s*(?:으로|로)\s*한다"
        ),
        AmendOp.replace_phrase,
    ),
    # 제43조의2를 다음과 같이 신설한다
    (
        re.compile(_LOCATOR + r"(?:을|를)\s*(?:다음과\s*같이\s*)?신설한다"),
        AmendOp.insert_article,
    ),
    # 제44조를 삭제한다
    (
        re.compile(_LOCATOR + r"(?:을|를)\s*삭제한다"),
        AmendOp.delete_article,
    ),
    # 제44조를 다음과 같이 한다
    (
        re.compile(_LOCATOR + r"(?:을|를)\s*다음과\s*같이\s*한다"),
        AmendOp.replace_article,
    ),
)

# 개정문 첫 줄의 상투구 — 조문을 지목하지 않으므로 실패로 세지 않는다.
_PREAMBLE = re.compile(r"(일부|전부)를?\s*다음과\s*같이\s*개정한다|은?는?\s*폐지한다")


# 공포문 — 개정 내용이 아니라 관보 서식이다. 피드 미리보기·AI 재료에서 뺀다.
#   국회에서 의결된 ○○법 일부개정법률을 이에 공포한다 / 대통령 ○○○ (인) / 2026년 3월 31일
#   국무총리 ○○○ / 국무위원 ○○부 장관 ○○○ / ⊙법률 제21500호 / ○○법 일부개정법률
_BOILERPLATE = re.compile(
    r"이에\s*공포한다\.?$"
    r"|^(대통령|국무총리|국무위원)\s"
    r"|^⊙"
    r"|^\d{4}년\s*\d{1,2}월\s*\d{1,2}일\.?$"
    r"|(일부|전부)개정(법률|령|규칙)$"
    r"|\(인\)$"
    # "[본문과 동일하여 생략]", "[별표 생략]" 같은 생략 표시 — 내용이 아니다
    r"|^\[[^\]]*생략[^\]]*\]$"
)


def is_boilerplate(line: str) -> bool:
    """공포문 한 줄인지 (공포 문구 · 서명 · 날짜 · 관보 번호 · 개정 제목)."""
    text = line.strip()
    return bool(text) and not re.search(r"제\d+조", text) and bool(_BOILERPLATE.search(text))


def is_preamble(line: str) -> bool:
    """`○○법 일부를 다음과 같이 개정한다.` 같은 머리말이거나 공포문인지."""
    if re.search(r"제\d+조", line):
        return False
    return bool(_PREAMBLE.search(line)) or is_boilerplate(line)


def parse_line(line: str) -> AmendmentTarget | None:
    """개정문 한 줄 → 대상 조문. 머리말이면 None."""
    text = line.strip()
    if not text or is_preamble(text):
        return None

    for pattern, op in _PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        return AmendmentTarget(
            article_no=m.group("no"),
            article_sub_no=m.group("sub") or "",
            paragraph_no=m.group("para") or "",
            op=op,
            old_phrase=m.groupdict().get("old"),
            new_phrase=m.groupdict().get("new"),
            clause=text,
            matched=True,
        )

    # 어떤 패턴에도 안 걸림. 조문 번호만이라도 건지면 조 전체를 비교 대상으로 삼는다.
    loose = re.search(r"제(?P<no>\d+)조(?:의(?P<sub>\d+))?", text)
    return AmendmentTarget(
        article_no=loose.group("no") if loose else "",
        article_sub_no=(loose.group("sub") or "") if loose else "",
        paragraph_no="",
        op=AmendOp.unknown,
        old_phrase=None,
        new_phrase=None,
        clause=text,
        matched=False,
    )


def parse_amendment(lines: list[str]) -> list[AmendmentTarget]:
    """개정문 전체 → 대상 목록. 머리말은 제외된다."""
    targets: list[AmendmentTarget] = []
    for line in lines:
        # 한 줄에 여러 문장이 붙어 오는 경우가 있어 마침표로 한 번 더 쪼갠다.
        for sentence in _split_sentences(line):
            target = parse_line(sentence)
            if target is not None:
                targets.append(target)
    return targets


def _split_sentences(line: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=한다)\.\s*", line) if p.strip()]
    return parts or [line.strip()]


def format_article_label(article_no: str, sub_no: str, paragraph_no: str) -> str:
    """`("43", "2", "1")` → `"제43조의2제1항"`. `law_article_diffs.article_no` 값이 된다."""
    label = f"제{article_no}조"
    if sub_no:
        label += f"의{sub_no}"
    if paragraph_no:
        label += f"제{paragraph_no}항"
    return label


def success_rate(targets: list[AmendmentTarget]) -> float:
    """개정문 파싱 성공률. 실데이터로 폴백 비율을 판단하는 지표."""
    if not targets:
        return 0.0
    return sum(1 for t in targets if t.matched) / len(targets)
