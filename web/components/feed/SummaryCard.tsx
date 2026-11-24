import Link from "next/link";

import { Thread } from "@/components/feed/Post";
import { PostActions } from "@/components/feed/PostActions";
import { billStatusView } from "@/lib/format";
import { billShare, lawPath, lawShare } from "@/lib/share-paths";
import type { BillItem, LawItem } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 피드 카드 보기 — 색 면 카드. 시행은 파랑, 발의는 초록으로 카드 전체를 옅게 칠한다.
 *   시행 · 법률 · 교육부                (13 · 종류색 굵게)
 *   쉬운 제목 23/800
 *   한 줄 정리 15
 *   [살펴볼 점]                         (흰 종이 상자 — 카드의 주인공)
 *   좋아요 · 싫어요 · 상세 · 공유
 * 확정된 법(시행)과 아직 바뀔 수 있는 제안(발의)이 색만 봐도 갈리게 했다.
 * 날짜·AI 안내는 카드마다 같아 빼고, 목록 머리(페이지 제목)·꼬리(FeedViewSwitch note)에 한 번만 둔다.
 * 이미지를 받아오지 않고 HTML 로 그린다 — 가볍고, 글자를 고를 수 있고, 다크모드를 따른다.
 */

const MAX_CHANGE = 48;

const TONE = {
  law: { card: "bg-point/[0.07] hover:bg-point/[0.12]", label: "text-point" },
  bill: { card: "bg-proposed/[0.07] hover:bg-proposed/[0.12]", label: "text-proposed" },
} as const;

function CardShell({
  tone,
  href,
  label,
  meta,
  actions,
  after,
  children,
}: {
  tone: keyof typeof TONE;
  href: string;
  label: string;
  meta?: string;
  actions: React.ReactNode;
  after?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <article className={cn("flex flex-col rounded-[24px] px-5 pb-1 pt-5 transition-colors", TONE[tone].card)}>
      <Link href={href} className="group flex flex-1 flex-col">
        <p className="truncate text-[13px]">
          <b className={cn("font-bold", TONE[tone].label)}>{label}</b>
          {meta && <span className="text-muted"> · {meta}</span>}
        </p>
        {children}
      </Link>
      <div className="mt-2">{actions}</div>
      {after && <div className="-mx-1">{after}</div>}
    </article>
  );
}

function Title({ children }: { children: React.ReactNode }) {
  return (
    <h3 className="mt-2 line-clamp-3 text-[23px] font-extrabold leading-[1.25] tracking-[-0.035em] group-hover:underline">
      {children}
    </h3>
  );
}

function OneLiner({ text }: { text: string }) {
  return <p className="mt-2 line-clamp-4 text-[15px] leading-[1.6] text-text/75">{text}</p>;
}

/** 색 면 위의 흰 종이 상자 — 살펴볼 점 / 바뀐 곳 */
function Paper({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-4 rounded-2xl bg-bg px-4 py-3 shadow-[0_1px_3px_rgba(0,0,0,0.06)] dark:bg-white/[0.06] dark:shadow-none">
      {children}
    </div>
  );
}

function Concerns({ text }: { text: string }) {
  return (
    <Paper>
      <p className="text-[12px] font-bold text-red-600 dark:text-red-400">살펴볼 점</p>
      <p className="mt-1 text-[15px] font-semibold leading-[1.55]">{text}</p>
    </Paper>
  );
}

/** 시행 법령 카드. 살펴볼 점이 없으면 그 자리에 바뀐 곳(개정 전 취소선 / 개정 후), 같은 날 하위법령은 접어 둔다. */
export function LawCard({ item, children = [] }: { item: LawItem; children?: LawItem[]; today?: string }) {
  const { fact, ai } = item;
  const href = lawPath(fact);
  const meta = fact.dept_name?.split(",")[0];
  const preview = item.change?.source !== "raw" ? item.change?.preview : null;
  const hasChange = !!(
    preview?.before &&
    preview.after &&
    preview.before.length <= MAX_CHANGE &&
    preview.after.length <= MAX_CHANGE
  );

  return (
    <CardShell
      tone="law"
      href={href}
      label={`시행 · ${fact.law_type ?? "법령"}`}
      meta={meta}
      actions={
        <PostActions
          targetType="law"
          targetId={fact.law_id}
          likes={item.reactions.likes}
          dislikes={item.reactions.dislikes}
          href={href}
          share={lawShare(item)}
        />
      }
      after={children.length > 0 && <Thread items={children} />}
    >
      <Title>{ai?.easy_name ?? fact.official_name}</Title>
      {ai?.one_liner ? (
        <OneLiner text={ai.one_liner} />
      ) : (
        ai == null && <p className="mt-2 truncate text-[14px] text-muted">{fact.official_name}</p>
      )}
      {ai?.concerns ? (
        <Concerns text={ai.concerns} />
      ) : hasChange ? (
        <Paper>
          <p className="text-[12px] font-bold text-muted">바뀐 곳</p>
          <p className="mt-1 line-clamp-2 text-[14px] text-muted line-through">{preview!.before}</p>
          <p className="line-clamp-2 text-[15px] font-semibold">{preview!.after}</p>
        </Paper>
      ) : null}
    </CardShell>
  );
}

/** 발의 법안 카드 — 라벨은 진행 단계, 메타는 대표발의자. 발의일은 목록의 날짜 머리에 이미 있어 카드에서 뺀다. */
export function BillCard({ item }: { item: BillItem }) {
  const { fact, lead } = item;
  const href = `/bill/${fact.bill_id}`;
  const who = lead ? `${lead.name} 의원${lead.count > 1 ? ` 외 ${lead.count - 1}인` : ""}` : fact.proposer ?? "발의자 미상";
  const summary = item.ai?.one_liner ?? item.reason_preview ?? null;

  return (
    <CardShell
      tone="bill"
      href={href}
      label={`발의 · ${billStatusView(fact.status).label}`}
      meta={who}
      actions={
        <PostActions
          targetType="bill"
          targetId={fact.bill_id}
          likes={item.reactions.likes}
          dislikes={item.reactions.dislikes}
          href={href}
          share={billShare(item)}
        />
      }
    >
      <Title>{item.ai?.easy_name ?? fact.official_name}</Title>
      {summary ? <OneLiner text={summary} /> : <p className="mt-2 truncate text-[14px] text-muted">{fact.official_name}</p>}
      {item.ai?.concerns && <Concerns text={item.ai.concerns} />}
    </CardShell>
  );
}
