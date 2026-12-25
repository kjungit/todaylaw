/**
 * 공유 이미지 레이아웃 (Satori) — 피드 카드와 같은 "색 면" 디자인.
 *   시행 법령은 옅은 파랑, 발의 법안은 옅은 초록 바탕. 살펴볼 점 · 전후 비교 · 정리표는 흰 종이 상자로 띄운다.
 *   CardNews1 표지 · CardNews2 전후 비교 · CardNews3 해설 · CardNews4 정리 · CardSummary 요약 1장 (1080×1350)
 *   본회의 표결을 마친 법안은 정리 앞에 표결 장이 하나 더 있다
 *   OgLaw · OgBill (1200×630)
 * Satori 는 자식이 둘 이상인 div 에 display:flex 가 꼭 있어야 한다.
 */
import { partyColor } from "@/lib/party";
import { C, FONT, LOGO_RATIO, SITE_DOMAIN, clamp, fit, glue, type ShareModel, type ShareVote } from "@/lib/share-image";

type PageKind = "1" | "2" | "3" | "4"; // 카드뉴스 장
/** summary 요약 1장 · vote 표결 장만 따로 (SNS 게시물의 둘째 그림) */
export type CardKind = PageKind | "summary" | "vote";

/** 종류색 — 화면의 point(시행) · status-proposed(발의) 와 같은 값 */
const TONE = {
  law: { bg: "#EAF2FD", ink: "#1D6FE8", soft: "#D6E5FB", label: "시행" },
  bill: { bg: "#E8F5EC", ink: "#16803D", soft: "#CDE9D6", label: "발의" },
} as const;
type Tone = (typeof TONE)[keyof typeof TONE];
const toneOf = (m: ShareModel): Tone => TONE[m.type];

const PAPER: React.CSSProperties = {
  display: "flex",
  flexDirection: "column",
  background: "#FFFFFF",
  borderRadius: 36,
  boxShadow: "0 2px 8px rgba(15,20,25,0.06)",
};

/** 왼쪽 상단 로고. `logo` 는 loadLogo() 가 돌려준 data URL — Satori 는 width·height 를 반드시 요구한다. */
export function Brand({ logo, height }: { logo: string; height: number }) {
  // eslint-disable-next-line @next/next/no-img-element -- Satori 가 그리는 정적 이미지
  return <img src={logo} alt="오늘의 법" width={Math.round(height * LOGO_RATIO)} height={height} />;
}

function Frame({
  m,
  logo,
  page,
  footnote,
  gap = 44,
  inset = 0,
  children,
}: {
  m: ShareModel;
  logo: string;
  page?: string;
  footnote: string;
  /** 본문 블록 사이 간격 */
  gap?: number;
  /** 본문 위아래 최소 여백 — 로고·구분선에 붙지 않게 */
  inset?: number;
  children: React.ReactNode;
}) {
  const t = toneOf(m);
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        background: t.bg,
        color: C.text,
        fontFamily: FONT,
        padding: "88px 88px 80px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Brand logo={logo} height={80} />
        {page && <div style={{ fontSize: 30, fontWeight: 700, color: t.ink }}>{page}</div>}
      </div>
      <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center", gap, padding: `${inset}px 0` }}>{children}</div>
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "space-between",
          gap: 40,
          borderTop: `2px solid ${t.soft}`,
          paddingTop: 36,
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", fontSize: 26, color: C.sub, lineHeight: 1.5 }}>
          {footnote.split("\n").map((line) => (
            <span key={line}>{line}</span>
          ))}
        </div>
        <div style={{ flexShrink: 0, fontSize: 30, fontWeight: 700, color: t.ink }}>{SITE_DOMAIN}</div>
      </div>
    </div>
  );
}

/** 맨 위 라벨 — "시행 · 11월 20일부터" / "발의 · 11월 23일". 종류색 꽉 찬 알약 */
function Label({ m, size = 34 }: { m: ShareModel; size?: number }) {
  const t = toneOf(m);
  return (
    <div
      style={{
        display: "flex",
        alignSelf: "flex-start",
        fontSize: size,
        fontWeight: 700,
        color: "#FFFFFF",
        background: t.ink,
        padding: `${size * 0.34}px ${size * 0.8}px`,
        borderRadius: 999,
      }}
    >
      {m.badge}
    </div>
  );
}

const SOURCE = "출처: 국가법령정보센터";
const BILL_SOURCE = "출처: 열린국회정보";
const AI_NOTE = "AI 해설은 참고용이며 법적 효력이 없습니다";

type CardPage = (m: ShareModel, logo: string) => React.ReactElement;

/** 카드뉴스 순서 — 법령: 표지 · 전후 비교 · 해설 · 정리. 의안은 전후 비교가 없고, 표결을 마쳤으면 표결 장이 들어간다. */
function pagesOf(type: ShareModel["type"], voted: boolean): CardPage[] {
  if (type === "law") return [Cover, Compare, Explain, Facts];
  return voted ? [Cover, Explain, Vote, Facts] : [Cover, Explain, Facts];
}

/** 카드뉴스 장 번호 목록 (1부터). */
export function cardKinds(type: ShareModel["type"], voted = false): PageKind[] {
  return pagesOf(type, voted).map((_, i) => String(i + 1) as PageKind);
}

function pageOf(m: ShareModel, page: CardPage): string {
  const pages = pagesOf(m.type, !!m.vote);
  return `${pages.indexOf(page) + 1} / ${pages.length}`;
}

function sourceOf(m: ShareModel): string {
  return m.type === "bill" ? BILL_SOURCE : SOURCE;
}

/** 살펴볼 점 — 흰 종이 상자, 붉은 라벨. 피드 카드의 살펴볼 점과 같은 모양 */
function Concerns({ text, size = 36 }: { text: string; size?: number }) {
  const head = Math.round(size * 0.78);
  return (
    <div style={{ ...PAPER, gap: 14, padding: "36px 44px" }}>
      <div style={{ display: "flex", fontSize: head, fontWeight: 700, color: C.warn }}>살펴볼 점</div>
      <div style={{ ...clamp(3), fontSize: size, fontWeight: 600, lineHeight: 1.5 }}>{glue(text)}</div>
    </div>
  );
}

/** 1 · 표지 */
function Cover(m: ShareModel, logo: string) {
  return (
    <Frame m={m} logo={logo} page={pageOf(m, Cover)} footnote="넘겨서 자세히 보기 →">
      <Label m={m} />
      <div style={{ ...clamp(3), fontSize: fit(m.title, [[10, 124], [18, 108], [30, 90]]), fontWeight: 700, letterSpacing: "-0.045em", lineHeight: 1.14 }}>
        {glue(m.title)}
      </div>
      {/* 짧게 바뀐 값("2년마다 → 3년마다")이 있으면 그것, 아니면 한 줄 요약 */}
      {m.change?.before && m.change.after && m.change.before.length + m.change.after.length <= 36 ? (
        <div style={{ ...clamp(2), fontSize: 56, fontWeight: 600, color: toneOf(m).ink, letterSpacing: "-0.02em" }}>
          {glue(`${m.change.before} → ${m.change.after}`)}
        </div>
      ) : m.oneLiner ? (
        <div style={{ ...clamp(3), fontSize: 48, color: "rgba(15,20,25,0.75)", lineHeight: 1.42 }}>{glue(m.oneLiner)}</div>
      ) : null}
      <div style={{ ...clamp(1), fontSize: 32, color: C.sub }}>{m.meta}</div>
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
  const t = toneOf(m);
  const boxesReadable =
    m.change?.before != null &&
    m.change.after != null &&
    m.change.before.length <= 48 &&
    m.change.after.length <= 48;

  const head = (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ fontSize: 72, fontWeight: 700, letterSpacing: "-0.03em" }}>무엇이 바뀌나요?</div>
      <div style={{ ...clamp(1), fontSize: 36, color: C.sub }}>{m.title}</div>
    </div>
  );

  if (!boxesReadable && m.oneLiner) {
    return (
      <Frame m={m} logo={logo} page="2 / 4" footnote="AI가 작성한 요약이며 법적 효력이 없습니다">
        {head}
        <div style={{ ...PAPER, gap: 24, padding: "52px 56px" }}>
          <div style={{ fontSize: 32, fontWeight: 700, color: t.ink }}>한 줄 정리</div>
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
    <Frame m={m} logo={logo} page="2 / 4" footnote="법제처 신구법 비교 기반">
      {head}
      <div style={{ display: "flex", flexDirection: "column", gap: 16, padding: "8px 56px" }}>
        <div style={{ fontSize: 32, fontWeight: 600, color: C.sub }}>개정 전</div>
        <div style={{ ...clamp(3), fontSize: size, fontWeight: 600, color: C.sub, textDecoration: "line-through", lineHeight: 1.3 }}>
          {glue(before)}
        </div>
      </div>
      <div style={{ ...PAPER, gap: 16, padding: "48px 56px", border: `4px solid ${t.ink}` }}>
        <div style={{ fontSize: 32, fontWeight: 700, color: t.ink }}>개정 후</div>
        <div style={{ ...clamp(3), fontSize: Math.round(size * 1.15), fontWeight: 700, lineHeight: 1.3 }}>{glue(after)}</div>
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
  const t = toneOf(m);
  const headline = m.oneLiner ?? m.title;
  const body = explainBody(m.explanation, m.concerns ? EXPLAIN_WITH_CONCERNS : EXPLAIN_LONG);
  return (
    <Frame m={m} logo={logo} page={pageOf(m, Explain)} footnote={m.explanation ? "AI가 작성한 요약이며 법적 효력이 없습니다" : sourceOf(m)}>
      <div style={{ fontSize: 32, fontWeight: 700, color: t.ink }}>{m.explanation ? "쉽게 풀면" : "한 줄 요약"}</div>
      <div style={{ ...clamp(4), fontSize: fit(headline, [[30, 72], [60, 60], [120, 52]]), fontWeight: 700, lineHeight: 1.38, letterSpacing: "-0.03em" }}>
        {glue(headline)}
      </div>
      {body && (
        <div style={{ ...clamp(m.concerns ? 5 : 7), fontSize: fit(body, [[120, 44], [EXPLAIN_MAX, 40]]), color: "rgba(15,20,25,0.72)", lineHeight: 1.55 }}>
          {glue(body)}
        </div>
      )}
      {m.concerns && <Concerns text={m.concerns} />}
    </Frame>
  );
}

const VOTE_KEYS = ["yes", "no", "abstain", "absent"] as const;
const VOTE_LABEL = { yes: "찬성", no: "반대", abstain: "기권", absent: "불참" };
/** 상세 화면의 표결 막대와 같은 무채색 단계 — 찬반을 좋고 나쁨으로 읽히지 않게 */
const VOTE_COLOR = { yes: "#0F1419", no: "#7B7F82", abstain: "#B7B9BA", absent: "#DCE2E0" };

/** 찬성 · 반대 · 기권 · 불참 막대와 숫자 */
function VoteBar({ vote, bar, size }: { vote: ShareVote; bar: number; size: number }) {
  const total = VOTE_KEYS.reduce((n, k) => n + vote[k], 0) || 1;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: Math.round(size * 0.55) }}>
      <div style={{ display: "flex", height: bar, borderRadius: bar, overflow: "hidden" }}>
        {VOTE_KEYS.filter((k) => vote[k] > 0).map((k) => (
          <div key={k} style={{ display: "flex", width: `${(vote[k] / total) * 100}%`, height: bar, background: VOTE_COLOR[k] }} />
        ))}
      </div>
      <div style={{ display: "flex", gap: size, fontSize: size }}>
        {VOTE_KEYS.map((k) => (
          <div key={k} style={{ display: "flex", alignItems: "center", gap: Math.round(size * 0.28) }}>
            <div style={{ width: size * 0.5, height: size * 0.5, borderRadius: size, background: VOTE_COLOR[k] }} />
            <span style={{ color: C.sub }}>{VOTE_LABEL[k]}</span>
            <span style={{ fontWeight: 700 }}>{vote[k]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const voteTitle = (vote: ShareVote) => (vote.revote ? "본회의 첫 표결" : "본회의 표결");

/** 3 · 본회의 표결 (표결을 마친 의안만) — 결과 한 문장 · 막대 · 정당별 표. `solo` 면 쪽 번호를 빼고 그린다 */
function Vote(m: ShareModel, logo: string, solo = false) {
  const vote = m.vote!;
  const { revote } = vote;
  const count = `찬성 ${vote.yes}명, 반대 ${vote.no}명으로`;
  const headline = revote
    ? [`${count} 통과됐지만,`, `다시 표결해 ${revote.passed ? "확정됐어요" : "부결됐어요"}`]
    : [`${count} ${vote.passed ? "통과됐어요" : "부결됐어요"}`];
  // 정당 수가 늘어도 한 장에 들어가게 행 높이를 나눈다
  const row = Math.min(64, Math.floor((revote ? 400 : 430) / Math.max(1, vote.parties.length)));
  const cell: React.CSSProperties = { display: "flex", justifyContent: "flex-end", width: 104, flexShrink: 0 };
  return (
    <Frame
      m={m}
      logo={logo}
      page={solo ? undefined : pageOf(m, Vote)}
      footnote={`${BILL_SOURCE} 본회의 전자투표 기록\n정당은 표결 당시 소속, 불참은 투표하지 않은 재적 의원`}
      gap={32}
      inset={28}
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div style={{ ...clamp(1), fontSize: 32, fontWeight: 600, color: C.sub }}>{glue(m.title)}</div>
        <div style={{ display: "flex", fontSize: 32, fontWeight: 700, color: toneOf(m).ink }}>
          {[voteTitle(vote), vote.date].filter(Boolean).join(" · ")}
        </div>
        <div style={{ display: "flex", flexDirection: "column", fontSize: revote ? 52 : 60, fontWeight: 700, lineHeight: 1.32, letterSpacing: "-0.03em" }}>
          {headline.map((line) => (
            <span key={line}>{glue(line)}</span>
          ))}
        </div>
      </div>
      <VoteBar vote={vote} bar={28} size={36} />
      {vote.parties.length > 0 && (
        <div style={{ ...PAPER, padding: "14px 40px" }}>
          <div style={{ display: "flex", alignItems: "center", height: 52, fontSize: 26, color: C.sub }}>
            <div style={{ display: "flex", flex: 1 }}>정당</div>
            {VOTE_KEYS.map((k) => (
              <div key={k} style={cell}>
                {VOTE_LABEL[k]}
              </div>
            ))}
          </div>
          {vote.parties.map((p) => (
            <div key={p.party} style={{ display: "flex", alignItems: "center", height: row, fontSize: Math.min(32, Math.round(row * 0.52)), borderTop: `2px solid ${C.line}` }}>
              <div style={{ display: "flex", flex: 1, alignItems: "center", gap: 14, fontWeight: 600 }}>
                <div style={{ width: 16, height: 16, borderRadius: 16, background: partyColor(p.party) }} />
                {p.party}
              </div>
              {VOTE_KEYS.map((k) => (
                <div key={k} style={{ ...cell, fontWeight: p[k] ? 600 : 400, color: p[k] ? C.text : "#A9B4BA" }}>
                  {p[k]}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </Frame>
  );
}

/** 마지막 장 · 한눈에 정리 */
function Facts(m: ShareModel, logo: string) {
  const t = toneOf(m);
  const bill = m.type === "bill";
  return (
    <Frame m={m} logo={logo} page={pageOf(m, Facts)} footnote={`${sourceOf(m)}\n${AI_NOTE}`} gap={36} inset={32}>
      <div style={{ fontSize: 64, fontWeight: 700, letterSpacing: "-0.03em" }}>한눈에 정리</div>
      <div style={{ ...PAPER, padding: "4px 44px" }}>
        {m.facts.map(([k, v], i) => (
          <div
            key={k}
            style={{
              display: "flex",
              gap: 40,
              fontSize: 34,
              padding: "20px 0",
              borderBottom: i === m.facts.length - 1 ? "none" : `2px solid ${C.line}`,
            }}
          >
            <div style={{ width: 110, flexShrink: 0, color: C.sub }}>{k}</div>
            <div style={{ ...clamp(2), flex: 1, fontWeight: i === m.facts.length - 1 ? 700 : 500, color: i === m.facts.length - 1 ? t.ink : C.text }}>
              {glue(v)}
            </div>
          </div>
        ))}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, background: t.ink, color: "#FFFFFF", borderRadius: 36, padding: "40px 48px" }}>
        <div style={{ display: "flex", flexDirection: "column", fontSize: 44, fontWeight: 700, lineHeight: 1.35 }}>
          <span>{!bill ? "매일 바뀌는 법," : m.vote ? "본회의 표결까지 마친 법안," : "국회에서 논의 중인 법안,"}</span>
          <span>오늘의 법에서 확인하세요</span>
        </div>
        <div style={{ fontSize: 28, color: "rgba(255,255,255,0.85)" }}>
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

/** 요약 1장의 살펴볼 점 글자 */
const CONCERNS_SIZE = 40;

/** 요약 1장의 표결 — 제목 30 + 막대 18 + 숫자 34. 크기를 줄이지 않는 고정 높이 */
const SUMMARY_VOTE_HEIGHT = 30 * 1.25 + 18 + 18 + 19 + 34 * 1.25;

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
  { gap: 30, scale: 0.85 },
  { gap: 22, scale: 0.85 },
  { gap: 20, scale: 0.78 },
];

type SummaryLayout = { gap: number; scale: number; height: number };

const titleSteps: [number, number][] = [[12, 96], [22, 80], [40, 68]];
const oneLinerSteps: [number, number][] = [[24, 60], [40, 54], [70, 48], [120, 42]];
const beforeSteps: [number, number][] = [[8, 60], [20, 44], [60, 34]];
const afterSteps: [number, number][] = [[8, 64], [20, 46], [60, 36]];

/** 요약 1장의 높이를 가늠해, 로고·구분선과 겹치지 않는 가장 큰 단계를 고른다. */
export function summaryLayout(m: ShareModel, hasChange: boolean): SummaryLayout {
  // 줄 수 가늠이 실제보다 적게 나올 때를 대비해 24px 여유
  const budget = SUMMARY.height - SUMMARY.inset * 2 - 24;
  let last: SummaryLayout = { ...SUMMARY_STEPS[0], height: 0 };
  for (const step of SUMMARY_STEPS) {
    const s = (n: number) => Math.round(n * step.scale);
    const blocks: number[] = [];
    blocks.push(34 * 1.25 + 24); // 라벨
    const titleSize = s(fit(m.title, titleSteps));
    blocks.push(Math.min(3, lineCount(m.title, titleSize, SUMMARY.width, -0.045)) * titleSize * 1.2 + 20 + 34 * 1.3);
    if (m.oneLiner) {
      const size = s(fit(m.oneLiner, oneLinerSteps));
      blocks.push(Math.min(5, lineCount(m.oneLiner, size, SUMMARY.width, -0.03)) * size * 1.45);
    }
    if (hasChange) {
      const inner = (SUMMARY.width - 20) / 2 - 72;
      const before = fit(m.change!.before!, beforeSteps);
      const after = fit(m.change!.after!, afterSteps);
      const lines = Math.max(
        Math.min(3, lineCount(m.change!.before!, before, inner)) * before,
        Math.min(3, lineCount(m.change!.after!, after, inner)) * after,
      );
      blocks.push(64 + 28 * 1.25 + 12 + lines * 1.3);
    }
    if (!hasChange && m.concerns) {
      const size = s(CONCERNS_SIZE);
      const inner = SUMMARY.width - 88;
      blocks.push(72 + size * 0.78 * 1.25 + 14 + Math.min(3, lineCount(m.concerns, size, inner)) * size * 1.5);
    }
    if (!m.oneLiner && !hasChange) blocks.push(34 * 1.3);
    if (m.vote) blocks.push(SUMMARY_VOTE_HEIGHT);
    const height = blocks.reduce((a, b) => a + b, 0) + step.gap * (blocks.length - 1);
    last = { ...step, height };
    if (height <= budget) return last;
  }
  return last;
}

/** 요약 1장 (카톡·스토리·텔레그램 자동 게시) */
function Summary(m: ShareModel, logo: string) {
  const t = toneOf(m);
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
    <Frame m={m} logo={logo} footnote={`${sourceOf(m)}\n${AI_NOTE}`} gap={gap} inset={SUMMARY.inset}>
      <Label m={m} />
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ ...clamp(3), fontSize: s(fit(m.title, titleSteps)), fontWeight: 700, letterSpacing: "-0.045em", lineHeight: 1.2 }}>
          {glue(m.title)}
        </div>
        <div style={{ ...clamp(1), fontSize: 34, color: C.sub }}>{m.bill ? `${m.bill.sponsor} · ${m.bill.committee ?? "소관위 미정"}` : m.meta}</div>
      </div>
      {/* 한 줄 정리는 상자 없이 본문으로 — 상자는 살펴볼 점 하나만 띄워 시선을 모은다 */}
      {m.oneLiner && (
        <div style={{ ...clamp(5), fontSize: s(fit(m.oneLiner, oneLinerSteps)), fontWeight: 600, lineHeight: 1.45, letterSpacing: "-0.03em", color: "rgba(15,20,25,0.82)" }}>
          {glue(m.oneLiner)}
        </div>
      )}
      {hasChange && (
        <div style={{ display: "flex", gap: 20 }}>
          <div style={{ ...PAPER, flex: 1, gap: 12, padding: "32px 36px", background: "rgba(255,255,255,0.55)", boxShadow: "none" }}>
            <div style={{ fontSize: 28, fontWeight: 600, color: C.sub }}>개정 전</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change!.before!, beforeSteps), fontWeight: 600, color: C.sub, textDecoration: "line-through", lineHeight: 1.3 }}>
              {glue(m.change!.before!)}
            </div>
          </div>
          <div style={{ ...PAPER, flex: 1, gap: 12, padding: "32px 36px" }}>
            <div style={{ fontSize: 28, fontWeight: 700, color: t.ink }}>개정 후</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change!.after!, afterSteps), fontWeight: 700, lineHeight: 1.3 }}>
              {glue(m.change!.after!)}
            </div>
          </div>
        </div>
      )}
      {!m.oneLiner && !hasChange && m.officialName !== m.title && <div style={{ ...clamp(1), fontSize: 34, color: C.sub }}>{m.officialName}</div>}
      {/* 표결은 상자 없이 — 위 라벨이 최종 결과, 여기는 숫자 */}
      {m.vote && (
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 30 }}>
            <span style={{ fontWeight: 700, color: t.ink }}>{voteTitle(m.vote)}</span>
            <span style={{ color: C.sub }}>
              {m.vote.revote ? `${m.vote.date} 통과 → ${m.vote.revote.date} 재표결 ${m.vote.revote.passed ? "통과" : "부결"}` : m.vote.date}
            </span>
          </div>
          <VoteBar vote={m.vote} bar={18} size={34} />
        </div>
      )}
      {/* 살펴볼 점과 전/후 상자는 둘 중 하나만 — 살펴볼 점 우선 */}
      {m.concerns && <Concerns text={m.concerns} size={s(CONCERNS_SIZE)} />}
    </Frame>
  );
}

/** `logo` 는 loadLogo() 결과 — 라우트가 폰트와 함께 미리 읽어 넘긴다. */
export function renderCard(m: ShareModel, n: CardKind, logo: string) {
  if (n === "summary") return Summary(m, logo);
  if (n === "vote") return m.vote ? Vote(m, logo, true) : Summary(m, logo);
  return (pagesOf(m.type, !!m.vote)[Number(n) - 1] ?? Summary)(m, logo);
}

/** 카카오(800×400) 제목 — 로고와 도메인 사이 남는 높이(118)에 들어가는 가장 큰 글자. 긴 제목은 두 줄에서 줄인다. */
function kakaoTitleSize(title: string): number {
  return [72, 60, 48].find((size) => lineCount(title, size, 800 - 48 * 2, -0.04) * size * 1.2 <= 118) ?? 48;
}

/** OG 1200×630 — 법령: 왼쪽 제목, 오른쪽 전후 비교 / 법안: 오른쪽 진행 단계. 바탕은 종류색 */
export function renderOg(m: ShareModel, logo: string, kakao = false) {
  const t = toneOf(m);
  const side = !kakao;
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        gap: 48,
        background: t.bg,
        color: C.text,
        fontFamily: FONT,
        padding: kakao ? "40px 48px" : "64px 72px",
      }}
    >
      <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "space-between", minWidth: 0 }}>
        <Brand logo={logo} height={kakao ? 44 : 56} />
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <Label m={m} size={26} />
          <div style={{ ...clamp(kakao ? 2 : 3), fontSize: kakao ? kakaoTitleSize(m.title) : fit(m.title, [[12, 72], [22, 60], [40, 50]]), fontWeight: 700, letterSpacing: "-0.04em", lineHeight: 1.2 }}>
            {glue(m.title)}
          </div>
          {/* 카카오(800×400)는 오른쪽 단이 없어 표결 숫자를 여기에 적는다 */}
          <div style={{ ...clamp(1), fontSize: 28, color: C.sub }}>
            {kakao && m.vote
              ? `${m.vote.revote ? "첫 표결 " : ""}${VOTE_KEYS.map((k) => `${VOTE_LABEL[k]} ${m.vote![k]}`).join(" · ")}`
              : m.meta}
          </div>
        </div>
        <div style={{ fontSize: 24, fontWeight: 700, color: t.ink }}>{SITE_DOMAIN}</div>
      </div>
      {side && m.type === "law" && m.change?.before && m.change.after && (
        <div style={{ width: 380, flexShrink: 0, display: "flex", flexDirection: "column", justifyContent: "center", gap: 16 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "8px 32px" }}>
            <div style={{ fontSize: 22, fontWeight: 600, color: C.sub }}>개정 전</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change.before, [[6, 72], [14, 44], [60, 30]]), fontWeight: 600, color: C.sub, textDecoration: "line-through" }}>
              {glue(m.change.before)}
            </div>
          </div>
          <div style={{ ...PAPER, borderRadius: 28, gap: 8, padding: "28px 32px", border: `3px solid ${t.ink}` }}>
            <div style={{ fontSize: 22, fontWeight: 700, color: t.ink }}>개정 후</div>
            <div style={{ ...clamp(3), fontSize: fit(m.change.after, [[6, 88], [14, 52], [60, 34]]), fontWeight: 700 }}>{glue(m.change.after)}</div>
          </div>
        </div>
      )}
      {side && m.type === "law" && !(m.change?.before && m.change.after) && m.concerns && (
        <div style={{ width: 400, flexShrink: 0, display: "flex", flexDirection: "column", justifyContent: "center" }}>
          <div style={{ ...PAPER, borderRadius: 28, gap: 10, padding: "32px 36px" }}>
            <div style={{ fontSize: 24, fontWeight: 700, color: C.warn }}>살펴볼 점</div>
            <div style={{ ...clamp(5), fontSize: 28, fontWeight: 600, lineHeight: 1.5 }}>{glue(m.concerns)}</div>
          </div>
        </div>
      )}
      {side && m.bill && (
        <div style={{ ...PAPER, borderRadius: 28, width: 380, flexShrink: 0, justifyContent: "center", gap: 26, padding: "36px 40px", alignSelf: "center" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, paddingBottom: 22, borderBottom: `2px solid ${C.line}` }}>
            <div style={{ ...clamp(1), fontSize: 30, fontWeight: 700 }}>{m.bill.sponsor}</div>
            <div style={{ ...clamp(1), fontSize: 24, color: C.sub }}>{m.bill.committee ?? "소관위 미정"}</div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            {["발의", "위원회 심사", "본회의"].map((label, i) => {
              const on = i <= m.bill!.stage;
              const voted = i === 2 && m.vote ? `찬성 ${m.vote.yes} · 반대 ${m.vote.no}` : null;
              const done = m.vote ? "마침" : "진행";
              return (
                <div key={label} style={{ display: "flex", alignItems: "center", gap: 20 }}>
                  <div
                    style={{
                      width: 26,
                      height: 26,
                      borderRadius: 26,
                      background: on ? t.ink : "#FFFFFF",
                      border: on ? "none" : `4px solid ${C.line}`,
                    }}
                  />
                  <div style={{ display: "flex", flexDirection: "column" }}>
                    <div style={{ fontSize: 30, fontWeight: on ? 700 : 500, color: on ? C.text : C.sub }}>{voted ? voteTitle(m.vote!) : label}</div>
                    <div style={{ fontSize: 22, color: C.sub }}>{i === 0 ? m.bill!.proposed : (voted ?? (on ? done : "예정"))}</div>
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
