import { ExternalLink, MessageSquareText } from "lucide-react";

import { formatDayHeader, formatMonthDay, noticeLeft } from "@/lib/format";

/**
 * 국회 입법예고 — 위원회가 법안을 심사하기 전에 국민 의견을 받는 기간.
 * 마감일만 우리가 보여 주고, 의견은 국회 사이트에서 낸다. 이미 달린 의견 수 · 찬반은 다루지 않는다.
 */
const noticeUrl = (billId: string) =>
  `https://pal.assembly.go.kr/napal/lgsltpa/lgsltpaOngoing/view.do?lgsltPaId=${encodeURIComponent(billId)}`;

/** 목록 카드용 한 줄 — 의견을 받는 중일 때만. */
export function NoticeChip({ end }: { end?: string | null }) {
  const left = end ? noticeLeft(end) : null;
  if (!end || !left) return null;
  return (
    <span className="tnum inline-flex items-center gap-1.5 self-start rounded-full border border-proposed/40 px-2.5 py-1 text-[12px] font-semibold text-proposed">
      <MessageSquareText className="h-3.5 w-3.5" strokeWidth={2} aria-hidden />
      의견 접수 중 · {formatMonthDay(end)}까지
    </span>
  );
}

/** 법안 상세 — 마감일과 의견 내러 가기. 마감이 지나면 그리지 않는다(진행 경과에 마감일만 남는다). */
export function NoticeBox({ billId, end }: { billId: string; end?: string | null }) {
  const left = end ? noticeLeft(end) : null;
  if (!end || !left) return null;
  return (
    <section className="flex flex-col gap-3 rounded-[20px] border border-border px-5 py-4 sm:flex-row sm:items-center">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <h2 className="text-[15px] font-bold">국회가 이 법안에 의견을 받고 있어요</h2>
        <p className="tnum text-[14px] text-muted">
          {formatDayHeader(end)}까지 · <b className="font-bold text-text">{left}</b>
        </p>
      </div>
      <a
        href={noticeUrl(billId)}
        target="_blank"
        rel="noreferrer"
        className="inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-full bg-text px-5 text-[14px] font-bold text-bg hover:opacity-90"
      >
        국회에서 의견 내기
        <ExternalLink className="h-4 w-4" strokeWidth={2} aria-hidden />
      </a>
    </section>
  );
}
