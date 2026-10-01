import Link from "next/link";

import { formatShort } from "@/lib/format";
import type { Shortcut } from "@/lib/types";

const LABEL: Record<number, string> = { 0: "오늘", 3: "3일 후", 7: "일주일 후" };

/**
 * 날짜 축 바로가기 — 오늘 / 3일 후 / 일주일 후 + 캘린더 (docs/06 4절).
 *
 * '이번 주·이번 달' 묶음은 쓰지 않는다. 시행일이 1일에 몰려서 한 덩어리로 쏟아지기 때문이다.
 * 사이 날짜(2, 5, 6일…)는 캘린더가 맡는다.
 */
export function DateShortcuts({
  shortcuts,
  current,
  billsToday,
}: {
  shortcuts: Shortcut[];
  current: string;
  billsToday: number;
}) {
  return (
    <nav aria-label="날짜 바로가기">
      <ul className="divide-y divide-border">
        {shortcuts.map((s) => {
          const active = s.date === current;
          return (
            <li key={s.offset}>
              <Link
                href={s.offset === 0 ? "/" : `/?date=${s.date}`}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-[44px] items-center gap-2 px-2 text-body ${
                  active ? "font-bold text-text" : "text-muted hover:text-text"
                }`}
              >
                {LABEL[s.offset] ?? `${s.offset}일 후`}
                <span className="tnum text-caption text-muted">({formatShort(s.date)})</span>
                <span className="tnum ml-auto text-caption">{s.count}건 →</span>
              </Link>
            </li>
          );
        })}
        <li>
          <Link
            href="/calendar"
            className="flex min-h-[44px] items-center px-2 text-body text-muted hover:text-text"
          >
            캘린더로 보기 →
          </Link>
        </li>
        {/* 발의는 부가 기능 — 링크로만 노출한다 */}
        <li>
          <Link
            href="/bills"
            className="flex min-h-[44px] items-center px-2 text-body text-muted hover:text-text"
          >
            오늘 발의된 법안
            <span className="tnum ml-auto text-caption">{billsToday}건 →</span>
          </Link>
        </li>
      </ul>
    </nav>
  );
}
