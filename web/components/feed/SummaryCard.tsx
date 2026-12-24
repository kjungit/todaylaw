import Link from "next/link";

import { NoticeChip } from "@/components/Notice";
import { Thread } from "@/components/feed/Post";
import { PostActions } from "@/components/feed/PostActions";
import { ConcernsPaper, Paper, TONE, type Tone } from "@/components/ToneCard";
import { VoteBar } from "@/components/VoteSection";
import { billStatusView, lawWhen } from "@/lib/format";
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
 * 확정된 법(시행)과 아직 바뀔 수 있는 제안(발의)이 색만 봐도 갈리게 했다 — 색 규칙 · 종이 상자는 ToneCard 공통.
 * 날짜·AI 안내는 카드마다 같아 빼고, 목록 머리(페이지 제목)·꼬리(FeedViewSwitch note)에 한 번만 둔다.
 * 이미지를 받아오지 않고 HTML 로 그린다 — 가볍고, 글자를 고를 수 있고, 다크모드를 따른다.
 */

const MAX_CHANGE = 48;

function CardShell({
  tone,
  href,
  label,
  meta,
  actions,
  after,
  children,
}: {
  tone: Tone;
  href: string;
  label: string;
  meta?: string;
  actions: React.ReactNode;
  after?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <article
      className={cn(
        "relative flex flex-col rounded-[24px] border px-5 pb-1 pt-5 transition-colors",
        // 위 줄과의 가로 구분선 — 격자 간격(24px) 한가운데. 좌우로 반 칸씩 늘려 두 칸의 선이 한 줄로 이어진다.
        // 첫 줄은 FeedViewSwitch 가 숨긴다
        "before:pointer-events-none before:absolute before:-left-2 before:-right-2 before:-top-[13px] before:h-px before:bg-border",
        TONE[tone].surface,
        TONE[tone].hover,
      )}
    >
      <Link href={href} className="group flex flex-1 flex-col">
        <p className="truncate text-[13px]">
          <b className={cn("font-bold", TONE[tone].ink)}>{label}</b>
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

/** 시행 법령 카드. 살펴볼 점이 없으면 그 자리에 바뀐 곳(개정 전 취소선 / 개정 후), 같은 날 하위법령은 접어 둔다. */
export function LawCard({
  item,
  children = [],
  today,
  showWhen = false,
}: {
  item: LawItem;
  children?: LawItem[];
  today?: string;
  /** 부처별처럼 여러 날짜가 섞인 목록 — 다 같은 부처 이름 대신 시행일을 적는다 (라벨에 '시행'이 이미 있어 날짜만) */
  showWhen?: boolean;
}) {
  const { fact, ai } = item;
  const href = lawPath(fact);
  const meta = showWhen ? lawWhen(fact.effective_date, today).replace(" 시행", "") : fact.dept_name?.split(",")[0];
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
        <ConcernsPaper className="mt-4" text={ai.concerns} />
      ) : hasChange ? (
        <Paper className="mt-4">
          <p className="text-[12px] font-bold text-muted">바뀐 곳</p>
          <p className="mt-1 line-clamp-2 text-[14px] text-muted line-through">{preview!.before}</p>
          <p className="line-clamp-2 text-[15px] font-semibold">{preview!.after}</p>
        </Paper>
      ) : null}
    </CardShell>
  );
}

/** 발의 법안 카드 — 라벨은 진행 단계, 메타는 대표발의자. 발의일은 목록의 날짜 머리에 이미 있어 카드에서 뺀다. */
export function BillCard({ item, showNotice = true }: { item: BillItem; showNotice?: boolean }) {
  const { fact, lead } = item;
  const href = `/bill/${fact.bill_id}`;
  const who = lead
    ? `${lead.name} 의원${lead.count > 1 ? ` 외 ${lead.count - 1}인` : ""}`
    : (fact.proposer ?? "발의자 미상");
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
      {summary ? (
        <OneLiner text={summary} />
      ) : (
        <p className="mt-2 truncate text-[14px] text-muted">{fact.official_name}</p>
      )}
      {item.ai?.concerns && <ConcernsPaper className="mt-4" text={item.ai.concerns} />}
      {showNotice && fact.notice_end_date && (
        <div className="mt-3 flex empty:hidden">
          <NoticeChip end={fact.notice_end_date} />
        </div>
      )}
      {item.tally && (
        <div className="mt-4">
          <VoteBar tally={item.tally} compact />
        </div>
      )}
    </CardShell>
  );
}
