/**
 * 공유 이미지 레이아웃 (Satori). 디자인 캔버스 보드:
 *   CardNews1 표지 · CardNews2 전후 비교 · CardNews3 해설 · CardNews4 정리 · CardSummary 요약 1장 (1080×1350)
 *   OgLaw · OgBill (1200×630)
 * Satori 는 자식이 둘 이상인 div 에 display:flex 가 꼭 있어야 한다.
 */
import { C, FONT, LOGO_RATIO, SITE_DOMAIN, clamp, fit, glue, type ShareModel } from "@/lib/share-image";

export type CardKind = "1" | "2" | "3" | "4" | "summary";

/** 왼쪽 상단 로고. `logo` 는 loadLogo() 가 돌려준 data URL — Satori 는 width·height 를 반드시 요구한다. */
export function Brand({ logo, height }: { logo: string; height: number }) {
  // eslint-disable-next-line @next/next/no-img-element -- Satori 가 그리는 정적 이미지
  return <img src={logo} alt="오늘의 법" width={Math.round(height * LOGO_RATIO)} height={height} />;
}

function Frame({
  logo,
  page,
  footnote,
  gap = 44,
  inset = 0,
  children,
}: {
  logo: string;
  page?: string;
  footnote: string;
  /** 본문 블록 사이 간격 */
  gap?: number;
  /** 본문 위아래 최소 여백 — 로고·구분선에 붙지 않게 */
  inset?: number;
  children: React.ReactNode;
}) {
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        background: C.bg,
        color: C.text,
        fontFamily: FONT,
        padding: "88px 88px 80px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Brand logo={logo} height={80} />
        {page && <div style={{ fontSize: 30, fontWeight: 600, color: C.sub }}>{page}</div>}
      </div>
      <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center", gap, padding: `${inset}px 0` }}>{children}</div>
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "space-between",
          gap: 40,
          borderTop: `2px solid ${C.line}`,
          paddingTop: 36,
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", fontSize: 26, color: C.sub, lineHeight: 1.5 }}>
          {footnote.split("\n").map((line) => (
            <span key={line}>{line}</span>
          ))}
        </div>
        <div style={{ flexShrink: 0, fontSize: 30, fontWeight: 700, color: C.accent }}>{SITE_DOMAIN}</div>
      </div>
    </div>
  );
}

function Pill({ children, size = 36, outline = false }: { children: React.ReactNode; size?: number; outline?: boolean }) {
  return (
    <div
      style={{
        display: "flex",
        alignSelf: "flex-start",
        fontSize: size,
        fontWeight: 700,
        color: outline ? C.accent : C.onAccent,
        background: outline ? C.bg : C.accent,
        border: outline ? `3px solid ${C.accent}` : "none",
        padding: `${size * 0.38}px ${size * 0.88}px`,
        borderRadius: 999,
      }}
    >
      {children}
    </div>
  );
}

function Chip({ children, size = 32 }: { children: React.ReactNode; size?: number }) {
  return (
    <div
      style={{
        ...clamp(1),
        alignSelf: "flex-start",
        maxWidth: "100%",
        fontSize: size,
        color: C.sub,
        border: `2px solid ${C.line}`,
        borderRadius: 20,
        padding: "12px 24px",
      }}
    >
      {children}
    </div>
  );
}

const SOURCE = "출처: 국가법령정보센터";
const BILL_SOURCE = "출처: 열린국회정보";
const AI_NOTE = "AI 해설은 참고용이며 법적 효력이 없습니다";

/** 카드뉴스 장 수 — 법령 4장(표지·전후 비교·해설·정리), 의안 3장(표지·해설·정리: 전후 비교가 없다). */
export const CARD_KINDS: Record<ShareModel["type"], CardKind[]> = {
  law: ["1", "2", "3", "4"],
  bill: ["1", "2", "3"],
};

function pageOf(m: ShareModel, lawPage: number): string {
  const total = CARD_KINDS[m.type].length;
  // 의안은 전후 비교(2장)가 빠지므로 그 뒤 장은 하나씩 당겨진다
  const page = m.type === "bill" && lawPage > 2 ? lawPage - 1 : lawPage;
  return `${page} / ${total}`;
}

function sourceOf(m: ShareModel): string {
  return m.type === "bill" ? BILL_SOURCE : SOURCE;
}

/** 1 · 표지 */
function Cover(m: ShareModel, logo: string) {
  return (
    <Frame logo={logo} page={pageOf(m, 1)} footnote="넘겨서 자세히 보기 →">
      <Pill>{m.badge}</Pill>
      <div style={{ ...clamp(3), fontSize: fit(m.title, [[10, 120], [18, 104], [30, 88]]), fontWeight: 700, letterSpacing: "-0.045em", lineHeight: 1.16 }}>
        {glue(m.title)}
      </div>
      {/* 짧게 바뀐 값("2년마다 → 3년마다")이 있으면 그것, 아니면 한 줄 요약 */}
      {m.change?.before && m.change.after && m.change.before.length + m.change.after.length <= 36 ? (
        <div style={{ ...clamp(2), fontSize: 56, color: C.sub, letterSpacing: "-0.02em" }}>
          {glue(`${m.change.before} → ${m.change.after}`)}
        </div>
      ) : m.oneLiner ? (
        <div style={{ ...clamp(3), fontSize: 48, color: C.sub, lineHeight: 1.4 }}>{glue(m.oneLiner)}</div>
      ) : null}
      <Chip>{m.meta}</Chip>
    </Frame>
  );
}

/**
 * 2 · 전후 비교.
 * 바뀐 구간이 짧을 때("2년마다 → 3년마다")만 전/후 박스가 읽힌다 — 신설 조문이나
 * 넓게 고쳐진 개정은 잘린 법률 원문("… 정당한 …")이 돼서, 그 경우엔 박스 대신
 * AI 한 줄 요약을 정답처럼 크게 싣는다.
 */
function Compare(m: ShareModel, logo: string) {
  const boxesReadable =
    m.change?.before != null &&
    m.change.after != null &&
    m.change.before.length <= 48 &&
    m.change.after.length <= 48;

  if (!boxesReadable && m.oneLiner) {
    return (
      <Frame logo={logo} page="2 / 4" footnote="AI가 작성한 요약이며 법적 효력이 없습니다">
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ fontSize: 72, fontWeight: 700, letterSpacing: "-0.03em" }}>무엇이 바뀌나요?</div>
          <div style={{ ...clamp(1), fontSize: 36, color: C.sub }}>{m.title}</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 28, border: `4px solid ${C.accentLine}`, borderRadius: 40, padding: "52px 56px" }}>
          <div style={{ fontSize: 32, fontWeight: 700, color: C.accent }}>한 줄 정리 · AI</div>
          <div style={{ ...clamp(6), fontSize: fit(m.oneLiner, [[24, 80], [40, 68], [70, 56], [120, 48]]), fontWeight: 700, lineHeight: 1.4, letterSpacing: "-0.03em" }}>
            {glue(m.oneLiner)}
          </div>
        </div>
      </Frame>
    );
  }

  const before = m.change?.before ?? "신설 — 이전 조문 없음";
  const after = m.change?.after ?? "삭제됨";
  const size = fit(before.length > after.length ? before : after, [[8, 120], [16, 88], [28, 64], [60, 48]]);
  return (
    <Frame logo={logo} page="2 / 4" footnote="법제처 신구법 비교 기반">
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontSize: 72, fontWeight: 700, letterSpacing: "-0.03em" }}>무엇이 바뀌나요?</div>
        <div style={{ ...clamp(1), fontSize: 36, color: C.sub }}>{m.title}</div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 16, border: `2px solid ${C.line}`, borderRadius: 40, padding: "44px 56px" }}>
        <div style={{ fontSize: 32, fontWeight: 600, color: C.sub }}>개정 전</div>
        <div style={{ ...clamp(3), fontSize: size, fontWeight: 600, color: C.sub, textDecoration: "line-through", lineHeight: 1.3 }}>
          {glue(before)}
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "center", fontSize: 56, color: C.sub, marginTop: -20, marginBottom: -20 }}>↓</div>
      <div style={{ display: "flex", flexDirection: "column", gap: 16, background: C.accentSoft, borderRadius: 40, padding: "44px 56px" }}>
        <div style={{ fontSize: 32, fontWeight: 700, color: C.accent }}>개정 후</div>
        <div style={{ ...clamp(3), fontSize: Math.round(size * 1.15), fontWeight: 700, color: C.accent, lineHeight: 1.3 }}>
          {glue(after)}
        </div>
      </div>
    </Frame>
  );
}

/** 카드 3에 넣을 해설 본문 — 7줄 안에 들어갈 만큼. 문장 중간에서 "…"로 끊기는 것보다 문단 단위로 줄이는 게 낫다. */
const EXPLAIN_MAX = 200;

/**
 * 3 · 해설 — 해설은 문단(한마디로 · 누구에게 · 배경 · 📖 용어)으로 온다.
 * 첫 문단(한마디로)은 항상, 둘째 문단(누구에게)은 합쳐서 EXPLAIN_MAX 자 안에 들어갈 때만.
 */
export function explainBody(explanation: string | null, max = EXPLAIN_LONG): string | null {
  const paragraphs = (explanation ?? "")
    .split("\n")
    .map((p) => p.replace(/\s+/g, " ").trim())
    .filter(Boolean);
  if (paragraphs.length === 0) return null;
  const [first, second] = paragraphs;
  const body = second && first.length + second.length + 1 <= EXPLAIN_MAX ? `${first} ${second}` : first;
  return cutAtSentence(body, max);
}

/** 문단 하나가 너무 길면(옛 v4 요약은 한 문단) 글자 수 안의 마지막 문장 끝에서 자른다 — "…"로 끊기지 않게. */
const EXPLAIN_LONG = 230; // 40px 기준 7줄에 들어가는 분량
const EXPLAIN_WITH_CONCERNS = 150; // 살펴볼 점 상자가 아래 붙으면 5줄

function cutAtSentence(text: string, max: number): string {
  if (text.length <= max) return text;
  const head = text.slice(0, max);
  const end = Math.max(head.lastIndexOf("다."), head.lastIndexOf("요."), head.lastIndexOf(". "));
  return end > max / 3 ? head.slice(0, end + 2).trim() : text;
}

function Explain(m: ShareModel, logo: string) {
  const headline = m.oneLiner ?? m.title;
  const body = explainBody(m.explanation, m.concerns ? EXPLAIN_WITH_CONCERNS : EXPLAIN_LONG);
  return (
    <Frame logo={logo} page={pageOf(m, 3)} footnote={m.explanation ? "AI가 작성한 요약이며 법적 효력이 없습니다" : sourceOf(m)}>
      <Pill size={32} outline>
        {m.explanation ? "한 줄 해설 · AI" : "한 줄 요약"}
      </Pill>
      <div style={{ ...clamp(4), fontSize: fit(headline, [[30, 72], [60, 60], [120, 52]]), fontWeight: 700, lineHeight: 1.38, letterSpacing: "-0.03em" }}>
        {glue(headline)}
      </div>
      {body && (
        <div style={{ ...clamp(m.concerns ? 5 : 7), fontSize: fit(body, [[120, 44], [EXPLAIN_MAX, 40]]), color: C.sub, lineHeight: 1.55 }}>
          {glue(body)}
        </div>
      )}
      {m.concerns && <Concerns text={m.concerns} />}
    </Frame>
  );
}

/** 살펴볼 점 — 화면(AiBoxes ConcernsBox)과 같은 붉은 테두리 + 주의 아이콘. 본문은 기본 글자색. */
function Concerns({ text, size = 34 }: { text: string; size?: number }) {
  const head = Math.round(size * 0.8);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, border: `4px solid ${C.warnLine}`, borderRadius: 36, padding: "30px 40px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: head, fontWeight: 700, color: C.warn }}>
        <svg width={head} height={head} viewBox="0 0 24 24" fill="none" stroke={C.warn} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          <path d="M12 9v4" />
          <path d="M12 17h.01" />
        </svg>
        살펴볼 점
      </div>
      <div style={{ ...clamp(3), fontSize: size, fontWeight: 600, lineHeight: 1.5 }}>{glue(text)}</div>
    </div>
  );
}

/** 4 · 한눈에 정리 (의안은 3장) */
function Facts(m: ShareModel, logo: string) {
  const bill = m.type === "bill";
  return (
    <Frame logo={logo} page={pageOf(m, 4)} footnote={`${sourceOf(m)}\n${AI_NOTE}`}>
      <div style={{ fontSize: 72, fontWeight: 700, letterSpacing: "-0.03em" }}>한눈에 정리</div>
      <div style={{ display: "flex", flexDirection: "column" }}>
        {m.facts.map(([k, v], i) => (
          <div key={k} style={{ display: "flex", gap: 40, fontSize: 38, padding: "26px 0", borderBottom: `2px solid ${C.line}` }}>
            <div style={{ width: 120, flexShrink: 0, color: C.sub }}>{k}</div>
            <div style={{ ...clamp(2), flex: 1, fontWeight: i === m.facts.length - 1 ? 700 : 500, color: i === m.facts.length - 1 ? C.accent : C.text }}>
              {glue(v)}
            </div>
          </div>
        ))}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 16, background: C.panel, borderRadius: 40, padding: "52px 56px" }}>
        <div style={{ display: "flex", flexDirection: "column", fontSize: 52, fontWeight: 700, lineHeight: 1.35 }}>
          <span>{bill ? "국회에서 논의 중인 법안," : "매일 바뀌는 법,"}</span>
          <span>오늘의 법에서 확인하세요</span>
        </div>
        <div style={{ fontSize: 32, color: C.sub }}>
          {bill ? "제안이유 원문과 진행 경과까지 볼 수 있어요" : "원문과 개정 이력까지 볼 수 있어요"}
        </div>
      </div>
    </Frame>
  );
}

/**
 * 대략의 줄 수 (Pretendard 기준 글자 폭: 한글 0.88em · 공백 0.26em · 그 밖 0.58em, 여기에 자간).
 * keep-all 이라 어절 단위로 줄을 넘긴다. 레이아웃이 넘칠지 미리 가늠하는 용도라 조금 넉넉하게 잡는다.
 */
export function lineCount(text: string, size: number, width: number, tracking = 0): number {
  const em = (ch: string) => (/[가-힣ㄱ-ㅎㅏ-ㅣ一-龥]/.test(ch) ? 0.88 : /\s/.test(ch) ? 0.26 : 0.58) + tracking;
  const space = em(" ") * size;
  let lines = 1;
  let x = 0;
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const w = [...word].reduce((s, ch) => s + em(ch) * size, 0);
    if (x > 0 && x + space + w > width) {
      lines += 1;
      x = 0;
    }
    if (w > width) {
      // 한 어절이 한 줄보다 길면 글자 단위로 꺾인다
      lines += Math.floor(w / width);
      x = w % width;
    } else {
      x += (x > 0 ? space : 0) + w;
    }
  }
  return lines;
}

/** 요약 1장의 살펴볼 점 글자 — 한 줄 정리(44~68)보다 한 단계 작게 */
const CONCERNS_SIZE = 40;

/** 요약 1장 캔버스 */
const SUMMARY = {
  width: 1080 - 88 * 2, // 본문 폭 904
  // 1350 − 위아래 패딩(88+80) − 로고(80) − 푸터(구분선 위 36 + 2줄 78 + 선 2)
  height: 1350 - 168 - 80 - 116,
  inset: 40,
};

/** 내용이 많을 때 줄여 갈 단계 — 간격부터, 그다음 글자 크기 */
const SUMMARY_STEPS = [
  { gap: 44, scale: 1 },
  { gap: 32, scale: 1 },
  { gap: 26, scale: 0.92 },
  { gap: 22, scale: 0.85 },
  { gap: 20, scale: 0.78 },
];

type SummaryLayout = { gap: number; scale: number; height: number };

/** 요약 1장의 높이를 가늠해, 로고·구분선과 겹치지 않는 가장 큰 단계를 고른다. */
export function summaryLayout(m: ShareModel, hasChange: boolean): SummaryLayout {
  // 줄 수 가늠이 실제보다 적게 나올 때를 대비해 24px 여유 (전/후 박스 3줄 + 따옴표 많은 원문에서 실측 ~20px 차이)
  const budget = SUMMARY.height - SUMMARY.inset * 2 - 24;
  let last: SummaryLayout = { ...SUMMARY_STEPS[0], height: 0 };
  for (const step of SUMMARY_STEPS) {
    const s = (n: number) => Math.round(n * step.scale);
    const blocks: number[] = [];
    blocks.push(34 * 1.25 + 26); // 배지
    const titleSize = s(fit(m.title, [[12, 96], [22, 80], [40, 68]]));
    blocks.push(Math.min(3, lineCount(m.title, titleSize, SUMMARY.width, -0.045)) * titleSize * 1.2 + 20 + 34 * 1.3);
    if (m.oneLiner) {
      const size = s(fit(m.oneLiner, [[24, 68], [40, 58], [70, 50], [120, 44]]));
      const inner = SUMMARY.width - 8 - 88;
      blocks.push(8 + 80 + 30 * 1.25 + 24 + Math.min(5, lineCount(m.oneLiner, size, inner, -0.03)) * size * 1.42);
    }
    if (hasChange) {
      const inner = (SUMMARY.width - 20) / 2 - 4 - 72;
      const before = fit(m.change!.before!, [[8, 60], [20, 44], [60, 34]]);
      const after = fit(m.change!.after!, [[8, 64], [20, 46], [60, 36]]);
      const lines = Math.max(
        Math.min(3, lineCount(m.change!.before!, before, inner)) * before,
        Math.min(3, lineCount(m.change!.after!, after, inner)) * after,
      );
      blocks.push(4 + 64 + 28 * 1.25 + 12 + lines * 1.3);
    }
    if (!hasChange && m.concerns) {
      const size = s(CONCERNS_SIZE);
      const inner = SUMMARY.width - 8 - 80;
      blocks.push(8 + 60 + size * 0.8 * 1.25 + 12 + Math.min(3, lineCount(m.concerns, size, inner)) * size * 1.5);
    }
    if (!m.oneLiner && !hasChange) blocks.push(34 * 1.25 + 28);
    const height = blocks.reduce((a, b) => a + b, 0) + step.gap * (blocks.length - 1);
    last = { ...step, height };
    if (height <= budget) return last;
  }
  return last;
}

/** 요약 1장 (카톡·스토리·텔레그램 자동 게시) */
function Summary(m: ShareModel, logo: string) {
  // 카드 2와 같은 규칙 — 전/후가 길면 잘린 원문 대신 AI 한 줄 요약이 주인공이 된다.
  // 살펴볼 점이 있으면 그쪽을 보인다: 전/후 상자는 대개 잘린 조문 조각이라 읽을거리가 적다
  const hasChange = !!(
    !m.concerns &&
    m.change?.before &&
    m.change.after &&
    m.change.before.length <= 48 &&
    m.change.after.length <= 48
  );
  // 제목 2줄 + 한 줄 정리 3줄 + 살펴볼 점이 겹치면 세로로 넘친다 → 간격·글자를 단계적으로 줄인다
  const { gap, scale } = summaryLayout(m, hasChange);
  const s = (n: number) => Math.round(n * scale);
  return (
    <Frame logo={logo} footnote={`${sourceOf(m)}\n${AI_NOTE}`} gap={gap} inset={SUMMARY.inset}>
      <Pill size={34} outline={m.type === "bill"}>
        {m.badge}
      </Pill>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ ...clamp(3), fontSize: s(fit(m.title, [[12, 96], [22, 80], [40, 68]])), fontWeight: 700, letterSpacing: "-0.045em", lineHeight: 1.2 }}>
          {glue(m.title)}
        </div>
        <div style={{ ...clamp(1), fontSize: 34, color: C.sub }}>{m.bill ? `${m.bill.sponsor} · ${m.bill.committee ?? "소관위 미정"}` : m.meta}</div>
      </div>
      {/* 한 줄 정리가 이 카드의 주인공 — 전/후 박스는 그 아래 보조 */}
      {m.oneLiner && (
        <div style={{ display: "flex", flexDirection: "column", gap: 24, border: `4px solid ${C.accentLine}`, borderRadius: 36, padding: "40px 44px" }}>
          <div style={{ fontSize: 30, fontWeight: 700, color: C.accent }}>한 줄 정리 · AI</div>
          <div style={{ ...clamp(5), fontSize: s(fit(m.oneLiner, [[24, 68], [40, 58], [70, 50], [120, 44]])), fontWeight: 700, lineHeight: 1.42, letterSpacing: "-0.03em" }}>
            {glue(m.oneLiner)}
          </div>
        </div>
      )}
      {hasChange && (
        <div style={{ display: "flex", gap: 20 }}>
          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 12, border: `2px solid ${C.line}`, borderRadius: 36, padding: "32px 36px" }}>
            <div style={{ fontSize: 28, fontWeight: 600, color: C.sub }}>개정 전</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change!.before!, [[8, 60], [20, 44], [60, 34]]), fontWeight: 600, color: C.sub, textDecoration: "line-through", lineHeight: 1.3 }}>
              {glue(m.change!.before!)}
            </div>
          </div>
          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 12, border: `2px solid ${C.accent}`, borderRadius: 36, padding: "32px 36px" }}>
            <div style={{ fontSize: 28, fontWeight: 700, color: C.accent }}>개정 후</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change!.after!, [[8, 64], [20, 46], [60, 36]]), fontWeight: 700, lineHeight: 1.3 }}>
              {glue(m.change!.after!)}
            </div>
          </div>
        </div>
      )}
      {/* 살펴볼 점과 전/후 상자는 둘 중 하나만 — 살펴볼 점 우선 */}
      {m.concerns && <Concerns text={m.concerns} size={s(CONCERNS_SIZE)} />}
      {!m.oneLiner && !hasChange && <Chip size={34}>{m.officialName}</Chip>}
    </Frame>
  );
}

/**
 * `logo` 는 loadLogo() 결과 — 라우트가 폰트와 함께 미리 읽어 넘긴다.
 * 의안은 전후 비교가 없어 1 표지 · 2 해설 · 3 정리. 법령은 1 표지 · 2 비교 · 3 해설 · 4 정리.
 */
export function renderCard(m: ShareModel, n: CardKind, logo: string) {
  if (n === "summary") return Summary(m, logo);
  const pages = m.type === "bill" ? [Cover, Explain, Facts] : [Cover, Compare, Explain, Facts];
  const page = pages[Number(n) - 1];
  return (page ?? Summary)(m, logo);
}

/** OG 1200×630 — 법령: 왼쪽 제목, 오른쪽 전후 비교 / 법안: 오른쪽 진행 단계. */
export function renderOg(m: ShareModel, logo: string, kakao = false) {
  const side = !kakao;
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        gap: 56,
        background: C.bg,
        color: C.text,
        fontFamily: FONT,
        padding: kakao ? "40px 48px" : "64px 72px",
      }}
    >
      <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "space-between", minWidth: 0 }}>
        <Brand logo={logo} height={kakao ? 44 : 56} />
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <Pill size={26} outline={m.type === "bill"}>
            {m.badge}
          </Pill>
          <div style={{ ...clamp(3), fontSize: fit(m.title, [[12, 72], [22, 60], [40, 50]]), fontWeight: 700, letterSpacing: "-0.04em", lineHeight: 1.2 }}>
            {glue(m.title)}
          </div>
          <div style={{ ...clamp(1), fontSize: 28, color: C.sub }}>{m.meta}</div>
        </div>
        <div style={{ fontSize: 24, fontWeight: 700, color: C.accent }}>{SITE_DOMAIN}</div>
      </div>
      {side && m.type === "law" && m.change?.before && m.change.after && (
        <div style={{ width: 360, flexShrink: 0, display: "flex", flexDirection: "column", justifyContent: "center", gap: 16 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, border: `2px solid ${C.line}`, borderRadius: 28, padding: "28px 32px" }}>
            <div style={{ fontSize: 22, fontWeight: 600, color: C.sub }}>개정 전</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change.before, [[6, 72], [14, 44], [60, 30]]), fontWeight: 600, color: C.sub, textDecoration: "line-through" }}>
              {glue(m.change.before)}
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, background: C.accentSoft, borderRadius: 28, padding: "28px 32px" }}>
            <div style={{ fontSize: 22, fontWeight: 700, color: C.accent }}>개정 후</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change.after, [[6, 88], [14, 52], [60, 34]]), fontWeight: 700, color: C.accent }}>
              {glue(m.change.after)}
            </div>
          </div>
        </div>
      )}
      {side && m.bill && (
        <div style={{ width: 380, flexShrink: 0, display: "flex", flexDirection: "column", justifyContent: "center", gap: 28 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, paddingBottom: 24, borderBottom: `2px solid ${C.line}` }}>
            <div style={{ ...clamp(1), fontSize: 30, fontWeight: 700 }}>{m.bill.sponsor}</div>
            <div style={{ ...clamp(1), fontSize: 24, color: C.sub }}>{m.bill.committee ?? "소관위 미정"}</div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            {["발의", "위원회 심사", "본회의"].map((label, i) => {
              const on = i <= m.bill!.stage;
              return (
                <div key={label} style={{ display: "flex", alignItems: "center", gap: 20 }}>
                  <div
                    style={{
                      width: 28,
                      height: 28,
                      borderRadius: 28,
                      background: on ? C.accent : C.bg,
                      border: on ? "none" : `4px solid ${C.line}`,
                    }}
                  />
                  <div style={{ display: "flex", flexDirection: "column" }}>
                    <div style={{ fontSize: 32, fontWeight: on ? 700 : 500, color: on ? C.text : C.sub }}>{label}</div>
                    <div style={{ fontSize: 22, color: C.sub }}>{i === 0 ? m.bill!.proposed : on ? "진행" : "예정"}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
