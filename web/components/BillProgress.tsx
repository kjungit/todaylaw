import { ChevronRight, ExternalLink } from "lucide-react";
import Link from "next/link";

import { progressEvents, progressNow, progressSteps, type ProgressEvent } from "@/lib/bill-progress";
import { formatDot } from "@/lib/format";
import type { BillDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

/** 진행 경과 — 어디까지 왔는지 한 문장 · 단계 막대 · 날짜별 기록. */
export function BillProgress({ bill }: { bill: BillDetail }) {
  const steps = progressSteps(bill);
  const events = progressEvents(bill);
  return (
    <>
      <p className="text-[15px] font-semibold leading-[1.5]">{progressNow(bill)}</p>
      <ol className="flex gap-1" aria-label="심사 단계">
        {steps.map((s) => (
          <li key={s.label} className="flex flex-1 flex-col gap-1.5">
            <span className={cn("h-1 rounded-full", s.on ? "bg-proposed" : "bg-border")} aria-hidden />
            <span className={cn("text-[13px]", s.on ? "font-bold" : "text-muted")}>
              {s.label}
              <span className="sr-only">{s.on ? " 거침" : " 아직"}</span>
            </span>
          </li>
        ))}
      </ol>
      <ol className="mt-1 flex flex-col gap-2.5">
        {events.map((e) => (
          <li key={`${e.date}-${e.label}`} className="flex gap-3 text-[14px]">
            <time dateTime={e.date} className="tnum w-[78px] shrink-0 text-muted">
              {formatDot(e.date)}
            </time>
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span>
                {e.label}
                {e.detail && <span className="text-muted"> · {e.detail}</span>}
              </span>
              {e.note && <span className="text-[13px] leading-[1.5] text-muted">{e.note}</span>}
              {e.law && <LawLink law={e.law} />}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

/** 공포된 법령 — 이 서비스에 있으면 상세로, 없으면 법제처 원문으로. */
function LawLink({ law }: { law: NonNullable<ProgressEvent["law"]> }) {
  const cls = "inline-flex items-center gap-1 self-start font-semibold text-point underline-offset-2 hover:underline";
  if (law.id)
    return (
      <Link href={`/law/${law.id}`} className={cls}>
        공포된 법 보기
        <ChevronRight className="h-4 w-4" strokeWidth={2} aria-hidden />
      </Link>
    );
  if (!law.url) return null;
  return (
    <a href={law.url} target="_blank" rel="noreferrer" className={cls}>
      공포된 법 원문 보기
      <ExternalLink className="h-3.5 w-3.5" strokeWidth={2} aria-hidden />
    </a>
  );
}
