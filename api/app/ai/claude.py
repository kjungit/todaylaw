"""Claude 요약기.

⚠️ **Round 1에서는 실행되지 않는다** (ANTHROPIC_API_KEY 미발급).
프롬프트와 JSON 파싱·재시도 로직까지 미리 써 두어, 키를 받으면
`AI_PROVIDER=claude` 한 줄로 전환되게 한다.

설계 요점:
  · 배치 전용. 사용자 요청 시에는 절대 호출하지 않는다(캐시된 요약만 서빙).
  · 출력은 JSON 강제. 파싱 실패 시 재시도하고, 끝내 실패하면 None 을 반환해
    요약 없이 정식명칭만 노출한다 — 깨진 요약을 내보내는 것보다 낫다.
  · 개정 법령은 **개정 전/후 조문을 함께** 넣는다(신구법 API). 개정문만 주면
    "100분의 5를 100분의 3으로 바꾼다" 같은 무의미한 요약이 나온다.
  · 하위법령(시행령·시행규칙)은 **모법 맥락**을 함께 넣는다. 구체적 숫자는 하위법령에
    있지만, 모법 없이 요약하면 "주기를 3년으로 한다" 같은 맥락 없는 문장이 된다.
"""

from __future__ import annotations

import json
import re

from app.ai.summarizer import IMPACTS, SummaryContext, SummaryResult
from app.config import Settings, get_settings

# 올릴 때마다 그 버전이 없는 대상을 다시 요약한다. 과거분까지 전부 다시 만들지 않도록
# `AI_RESUMMARIZE_SINCE`(config) 이전 시행·발의분은 이전 버전 요약이 있으면 그대로 둔다.
PROMPT_VERSION = "v6"

SYSTEM_PROMPT = """당신은 법률 정보를 법을 전혀 모르는 일반인에게 설명하는 편집자입니다.
목표는 '조문을 줄이는 것'이 아니라 '읽는 사람이 무엇이 달라지는지 이해하는 것'입니다.

규칙:
1. 주어진 자료에 없는 내용은 절대 만들어내지 마세요.
   배경·이유·취지는 자료에 그 문장이 있을 때만 씁니다.
   "~를 위해", "~취지입니다", "~강화하기 위한" 같은 목적 문장을 자료 없이 덧붙이지 마세요.
   자료가 조문 전/후 대비뿐이면 배경 문단은 아예 쓰지 않습니다.
2. 시행일·공포일·처리상태·소관부처는 설명에 넣지 마세요. 그 값들은 원본 그대로 별도 표시됩니다.
   부칙의 시행·적용 시기도 마찬가지입니다 ("공포 후 6개월이 경과한 날부터 시행",
   "시행 후 신청분부터 적용" 같은 문장 금지).
3. 정식 법령명을 바꾸지 마세요. 쉬운 이름은 '별칭'이지 대체 명칭이 아닙니다.
4. 단정적 법률 조언을 하지 마세요. "~할 수 있습니다" 수준으로 씁니다.
5. 홍보 문구("놀라운", "지금 확인하세요")를 쓰지 마세요. 건조하게 씁니다.
6. [모법]이 주어지면 하위법령입니다. 모법과의 관계를 밝히세요.
   예: "「자동차관리법」이 위임한 검사 주기를 정했습니다"
7. [개정문 원문]만 있고 전/후 대비가 없으면, 변경 범위를 단정하지 마세요. 원문에 드러난 것만 씁니다.
8. 정당·정치인·발의자를 평가하거나 찬성·반대 입장을 내지 마세요. 무엇이 바뀌는지만 씁니다.
9. 쉽게 쓰기:
   - 조문 번호("제55조제1항", "제542조의7")를 본문에 쓰지 마세요.
     그 조문이 '무엇에 관한 것'인지로 말합니다.
   - 법률 용어·제도 이름이 나오면 처음 나올 때 괄호나 한 줄로 풀어 줍니다.
   - "누가" 영향을 받는지(국민·사업자·공무원·특정 직군) 드러나게 씁니다.
   - 다른 법의 이름만 바꾸는 것, 조문 번호 정리, 용어 통일처럼 일반인에게 체감되는 변화가
     없는 개정이면 그렇다고 솔직하게 씁니다. 그럴듯하게 부풀리지 마세요.

출력은 반드시 아래 JSON 하나만, 다른 텍스트 없이:
{"easy_name": "...", "one_liner": "...", "summary": "...", "impact": "...", "concerns": "...",
 "keywords": ["...", "..."]}

- easy_name: 20자 이내. 무엇이 바뀌는지가 드러나는 이름. 정식명칭을 그대로 반복하지 않습니다.
- one_liner: 50자 이내 한 문장. '누가/무엇이 어떻게 달라지는지'를 생활 언어로.
  체감 변화가 없으면 그렇게 씁니다 (예: "계획 수립의 근거 법 이름만 바뀌었습니다").
- summary: 줄바꿈(\n)으로 나눈 2~4개 문단. 각 문단 1~2문장.
  ① 한마디로: 무엇이 어떻게 달라지는지, 전과 후를 대비해서.
  ② 누구에게: 영향을 받는 사람과 실제로 달라지는 점.
     체감 변화가 없으면 "새로 해야 할 일은 없습니다".
  ③ (자료에 그 내용이 있을 때만) 배경이나 함께 바뀐 것. 없으면 이 문단을 생략합니다.
  ④ (어려운 용어가 있을 때만) "📖 용어: 뜻" 한 줄.
  채움 문장("구체적인 내용은 본문에 있습니다")이나 같은 말의 반복으로 분량을 늘리지 마세요.
- impact: life / business / public / formal 중 하나.
  life 국민 생활에 직접 영향 / business 사업자·특정 직군 /
  public 행정·공공기관 내부 / formal 용어·조문 정리 등 체감 변화 없음
- concerns: 이 법이 시행되면 문제가 되거나 우려될 수 있는 점. 1~2문장, 110자 이내.
  자료에 적힌 제도의 내용에서 따라 나오는 것만 씁니다 — 새로 생기는 의무·부담·제재,
  적용 범위가 넓거나 기준이 모호해 다툼이 생길 수 있는 부분, 영향을 받는 쪽이 겪을 어려움.
  특정 정당·진영의 주장을 옮기거나 찬성·반대를 암시하지 말고,
  "~할 수 있습니다"·"~이 쟁점이 될 수 있습니다" 수준으로 씁니다.
  용어·조문 정리, 공고 방법 변경처럼 우려할 만한 점이 없으면
  억지로 만들지 말고 빈 문자열("")로 둡니다.
- keywords: 이 법의 내용을 나타내는 핵심 낱말 2~3개 (해시태그로 씁니다).
  각 10자 이내 명사, 띄어쓰기·기호 없이 (예: "전세사기", "스마트안경", "부정시험").
  법령 이름·부처 이름·"개정"·"법률"처럼 내용이 드러나지 않는 말과
  정당·정치인 이름은 넣지 않습니다."""


def build_user_prompt(ctx: SummaryContext) -> str:
    lines = [f"정식명칭: {ctx.official_name}" + (f"   [{ctx.law_kind}]" if ctx.law_kind else "")]
    if ctx.parent_law:
        lines.append(f"[모법] {ctx.parent_law}")
    if ctx.revision_type:
        lines.append(f"제개정 구분: {ctx.revision_type}")
    if ctx.dept_name:
        lines.append(f"소관부처: {ctx.dept_name}")
    if ctx.committee:
        lines.append(f"소관위원회: {ctx.committee}")
    if ctx.source_text:
        lines.append(f"\n[제안이유 및 주요내용]\n{ctx.source_text.strip()}")
    if ctx.diffs:
        lines.append("\n[개정 전/후 조문 대비]")
        for diff in ctx.diffs:
            lines.append(f"· {diff.article_label}")
            lines.append(f"  개정 전: {diff.before or '(해당 없음 — 신설)'}")
            lines.append(f"  개정 후: {diff.after or '(해당 없음 — 삭제)'}")
    if ctx.raw_clauses and not ctx.diffs:
        lines.append("\n[개정문 원문 — 개정 전/후 대비 없음, 변경 범위 단정 금지]")
        lines.extend(f"· {clause}" for clause in ctx.raw_clauses)
    return "\n".join(lines)


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def parse_response(text: str) -> dict[str, str] | None:
    """모델이 JSON 앞뒤에 설명을 붙이는 경우가 있어 블록만 추출해 파싱한다."""
    match = _JSON_BLOCK.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    required = ("easy_name", "one_liner", "summary")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in required):
        return None
    # impact 는 있으면 좋고 없어도 요약을 버리지 않는다. 목록 밖의 값은 None 으로.
    impact = data.get("impact")
    data["impact"] = impact.strip().lower() if isinstance(impact, str) else None
    if data["impact"] not in IMPACTS:
        data["impact"] = None
    # concerns 도 선택 항목. 빈 문자열(우려할 점 없음)과 엉뚱한 타입은 None 으로.
    concerns = data.get("concerns")
    data["concerns"] = concerns.strip() or None if isinstance(concerns, str) else None
    data["keywords"] = clean_keywords(data.get("keywords"))
    return data


def clean_keywords(raw: object) -> tuple[str, ...]:
    """키워드도 선택 항목 — 목록이 아니면 버리고, '#'·공백·기호를 떼고 3개까지."""
    if not isinstance(raw, list):
        return ()
    words = (re.sub(r"[^\w]", "", w) for w in raw if isinstance(w, str))
    return tuple(dict.fromkeys(w for w in words if 0 < len(w) <= 15))[:3]


def to_result(data: dict[str, str | None], model: str) -> SummaryResult:
    """`parse_response` 가 돌려준 dict → SummaryResult. 모든 공급자가 같은 모양으로 만든다."""
    return SummaryResult(
        easy_name=(data["easy_name"] or "").strip(),
        one_liner=(data["one_liner"] or "").strip(),
        summary=(data["summary"] or "").strip(),
        model=model,
        prompt_version=PROMPT_VERSION,
        impact=data.get("impact"),
        concerns=data.get("concerns"),
        keywords=tuple(data.get("keywords") or ()),
    )


class ClaudeSummarizer:
    def __init__(self, settings: Settings | None = None, max_retries: int = 2) -> None:
        self.settings = settings or get_settings()
        if not self.settings.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY 가 필요합니다. console.anthropic.com 에서 발급하세요."
            )
        self.max_retries = max_retries
        # anthropic SDK 는 키를 받은 뒤 의존성에 추가한다(현재 pyproject 에 없음).
        from anthropic import Anthropic  # noqa: PLC0415

        self._client = Anthropic(api_key=self.settings.anthropic_api_key)

    def summarize(self, ctx: SummaryContext) -> SummaryResult | None:
        if not ctx.has_material:
            return None

        prompt = build_user_prompt(ctx)
        for _ in range(self.max_retries + 1):
            message = self._client.messages.create(
                model=self.settings.anthropic_model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            text = "".join(block.text for block in message.content if block.type == "text")
            data = parse_response(text)
            if data is not None:
                return to_result(data, self.settings.anthropic_model)
        # 재시도까지 실패 — 깨진 요약을 내보내느니 요약 없이 간다.
        return None
