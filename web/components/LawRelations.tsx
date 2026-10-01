import Link from "next/link";

import { formatDot, formatMonthDay, todayIso } from "@/lib/format";
import type { LawHistoryEntry, RelatedLaw } from "@/lib/types";

/**
 * 관련 법령 — 양방향 (docs/06 5-5).
 *
 * 법률·시행령·시행규칙은 각자 다른 날 시행된다. 시행령만 보면 "이게 뭔데?"가 되므로
 * "2주 전 시행된 자동차관리법의 세부 규정" 이라는 맥락을 이 블록이 준다.
 */
export function RelatedLaws({
  parents,
  subordinates,
}: {
  parents: RelatedLaw[];
  subordinates: RelatedLaw[];
}) {
  if (parents.length === 0 && subordinates.length === 0) return null;
  return (
    <section className="mt-8">
      <h2 className="text-title">관련 법령</h2>
      {parents.length > 0 && <Group label="↑ 상위 법령" laws={parents} />}
      {subordinates.length > 0 && <Group label="↓ 하위 법령" laws={subordinates} />}
    </section>
  );
}

function Group({ label, laws }: { label: string; laws: RelatedLaw[] }) {
  return (
    <div className="mt-3">
      <p className="text-caption text-muted">{label}</p>
      <ul className="mt-1 divide-y divide-border rounded-lg border border-border">
        {laws.map((law) => (
          <li key={law.law_id}>
            <Link
              href={`/law/${law.law_id}`}
              className="flex min-h-[48px] flex-wrap items-center gap-x-3 px-4 py-2 hover:bg-sunken"
            >
              <span className="text-body">{law.name}</span>
              {law.effective_date && (
                <span className="ml-auto text-caption text-muted">{when(law.effective_date)} →</span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function when(iso: string): string {
  const today = todayIso();
  if (iso === today) return "오늘 시행";
  return iso > today ? `${formatMonthDay(iso)} 시행 예정` : `${formatMonthDay(iso)} 시행됨`;
}

/** 개정 이력 — 같은 법령의 버전을 최신순으로. 덮어쓰지 않고 쌓아 둔 이력 테이블에서 나온다. */
export function LawHistory({ history }: { history: LawHistoryEntry[] }) {
  if (history.length === 0) return null;
  return (
    <section className="mt-8">
      <h2 className="text-title">개정 이력</h2>
      <ol className="mt-3 space-y-1.5 text-body">
        {history.map((entry) => (
          <li key={entry.effective_date} className="flex gap-4">
            <time className="tnum text-muted" dateTime={entry.effective_date}>
              {formatDot(entry.effective_date)}
            </time>
            <span>
              {entry.revision_type ?? "개정"}
              {entry.is_current && <span className="ml-1 text-caption text-brand">(현행)</span>}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
