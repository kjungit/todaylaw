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

from app.ai.summarizer import SummaryContext, SummaryResult
from app.config import Settings, get_settings

PROMPT_VERSION = "v4"

SYSTEM_PROMPT = """당신은 법률 정보를 일반인에게 설명하는 편집자입니다.

규칙:
1. 주어진 자료에 없는 내용은 절대 만들어내지 마세요. 모르면 비워 두세요.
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

출력은 반드시 아래 JSON 하나만, 다른 텍스트 없이:
{"easy_name": "...", "one_liner": "...", "summary": "..."}

- easy_name: 20자 이내. 무엇이 바뀌는지가 드러나는 이름.
- one_liner: 40자 이내 한 문장.
- summary: 3~5문장. 바뀌기 전과 후를 대비해서 설명. 자료가 빈약하면 확인된 것만
  1~2문장으로 짧게 쓰고, "구체적인 내용은 본문에 있습니다" 같은 채움 문장이나
  같은 말의 반복으로 분량을 늘리지 마세요."""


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
    return data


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
                return SummaryResult(
                    easy_name=data["easy_name"].strip(),
                    one_liner=data["one_liner"].strip(),
                    summary=data["summary"].strip(),
                    model=self.settings.anthropic_model,
                    prompt_version=PROMPT_VERSION,
                )
        # 재시도까지 실패 — 깨진 요약을 내보내느니 요약 없이 간다.
        return None
