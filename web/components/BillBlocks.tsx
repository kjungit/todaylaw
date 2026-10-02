import { Circle, CircleCheck, CircleSlash } from "lucide-react";

import { billStatusView, formatDot } from "@/lib/format";
import { partyColor } from "@/lib/party";
import type { BillFact, BillStatus, BillTimelineEntry, ProposerOut } from "@/lib/types";

const CO_PREVIEW = 5;

/**
 * 발의자 블록 (docs/06 5-5 "발의자 블록 설계").
 *
 * · 대표발의자는 카드로 상단 고정 + `대표발의` 뱃지
 * · 공동발의자는 이름만 중점(·)으로 5명까지, 나머지는 `외 N명` → [전체 보기]
 * · 정당은 **회색 작은 글씨**. 정당색을 쓰지 않는다 — 법안을 진영으로 판단하게 되고
 *   좋아요/싫어요가 정당 호오로 변질된다.
 */
export function ProposerBlock({
  proposers,
  fallback,
}: {
  proposers: ProposerOut[];
  /** 목록 표기("정부", "국토교통위원장", "홍길동의원 등 12인") — 명단이 없을 때만 쓴다 */
  fallback?: string | null;
}) {
  if (proposers.length === 0) {
    // 정부·위원장 제출이거나 명단을 아직 못 받은 경우
    if (!fallback) return null;
    return (
      <section className="mt-8">
        <h2 className="text-title">발의자</h2>
        <p className="mt-2 text-body">{fallback}</p>
      </section>
    );
  }
  const primary = proposers.filter((p) => p.is_primary);
  const co = proposers.filter((p) => !p.is_primary);
  const lead = primary[0]?.member_name ?? proposers[0].member_name;
  const rest = co.length - CO_PREVIEW;

  return (
    <section className="mt-8">
      <h2 className="text-title">발의자</h2>
      <p className="mt-1 text-caption text-muted">
        {lead} 의원 등 <span className="tnum">{proposers.length}</span>인
      </p>

      <div className="mt-3 space-y-2">
        {primary.map((p) => (
          <div key={p.member_name} className="card flex items-baseline gap-3 px-4 py-3">
            <span className="text-body font-bold">{p.member_name}</span>
            {p.party && (
              <span
                className="rounded px-1.5 text-[11px] font-semibold text-white"
                style={{ backgroundColor: partyColor(p.party) }}
              >
                {p.party}
              </span>
            )}
            <span className="ml-auto rounded-full border border-border px-2 py-0.5 text-micro text-muted">
              대표발의
            </span>
          </div>
        ))}
      </div>

      {co.length > 0 && (
        <p className="mt-3 text-body">
          {co
            .slice(0, CO_PREVIEW)
            .map((p) => p.member_name)
            .join(" · ")}
          {rest > 0 && <span className="text-muted"> 외 {rest}명</span>}
        </p>
      )}

      {co.length > CO_PREVIEW && (
        <details className="mt-2">
          <summary className="inline-flex min-h-[40px] cursor-pointer items-center text-caption text-brand">
            전체 보기
          </summary>
          <ul className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
            {co.map((p) => (
              <li key={p.member_name} className="text-body">
                {p.member_name}
                {p.party && (
                  <span
                    className="ml-1 inline-block h-2 w-2 rounded-full align-middle"
                    style={{ backgroundColor: partyColor(p.party) }}
                    title={p.party}
                  />
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

const COMMITTEE: BillStatus[] = ["in_committee", "in_legislation"];
const PLENARY: BillStatus[] = ["passed", "rejected", "promulgated"];
// 본회의까지 가지 않고 끝나는 상태. '대안반영폐기'는 실패가 아니라 통합이다.
const ENDED: BillStatus[] = ["alternative", "discarded", "withdrawn"];

/** 진행 경과 — 발의 → 위원회 심사 → 본회의. 상태 변경 이력(bill_status_log)에서 날짜를 찾는다. */
export function BillTimeline({
  fact,
  timeline,
}: {
  fact: BillFact;
  timeline: BillTimelineEntry[];
}) {
  const dateOf = (statuses: BillStatus[]) =>
    timeline.find((e) => statuses.includes(e.status) && e.changed_at)?.changed_at ?? null;

  const atPlenary = PLENARY.includes(fact.status);
  const atCommittee = atPlenary || COMMITTEE.includes(fact.status) || !!dateOf(COMMITTEE);

  const steps = [
    { label: "발의", date: fact.propose_date, reached: true },
    { label: "위원회 심사", date: dateOf(COMMITTEE), reached: atCommittee },
    {
      label: atPlenary ? `본회의 · ${billStatusView(fact.status).label}` : "본회의",
      date: dateOf(PLENARY) ?? (atPlenary ? fact.proc_date ?? null : null),
      reached: atPlenary,
    },
  ];

  return (
    <section className="mt-8">
      <h2 className="text-title">진행 경과</h2>
      <ol className="mt-3 space-y-2">
        {steps.map((step) => (
          <li key={step.label} className="flex items-baseline gap-3 text-body">
            {step.reached ? (
              <CircleCheck aria-hidden className="h-4 w-4 shrink-0 translate-y-0.5 text-point" />
            ) : (
              <Circle aria-hidden className="h-4 w-4 shrink-0 translate-y-0.5 text-muted" />
            )}
            {step.date && (
              <time className="tnum w-24 text-caption text-muted" dateTime={step.date}>
                {formatDot(step.date)}
              </time>
            )}
            <span className={step.reached ? "text-text" : "text-muted"}>{step.label}</span>
          </li>
        ))}
        {ENDED.includes(fact.status) && (
          <li className="flex items-baseline gap-3 text-body">
            <CircleSlash aria-hidden className="h-4 w-4 shrink-0 translate-y-0.5 text-muted" />
            {fact.proc_date && (
              <time className="tnum w-24 text-caption text-muted" dateTime={fact.proc_date}>
                {formatDot(fact.proc_date)}
              </time>
            )}
            <span>{billStatusView(fact.status).label}</span>
          </li>
        )}
      </ol>
    </section>
  );
}
