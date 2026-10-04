import Link from "next/link";

import { cn } from "@/lib/utils";

export type TabItem = { key: string; label: string; href: string };

/** 밑줄 탭 — 활성: 700 + 포인트색 3px 바. 링크 기반이라 서버 컴포넌트에서 쓴다. */
export function TabBar({ tabs, active, barWidth = 48 }: { tabs: TabItem[]; active: string; barWidth?: number }) {
  return (
    <nav className="flex" role="tablist">
      {tabs.map((tab) => {
        const on = tab.key === active;
        return (
          <Link
            key={tab.key}
            href={tab.href}
            role="tab"
            aria-selected={on}
            scroll={false}
            className={cn(
              "flex h-12 flex-1 flex-col items-center justify-end gap-2.5 text-[15px] hover:bg-sunken/60",
              on ? "font-bold text-text" : "font-medium text-muted",
            )}
          >
            <span>{tab.label}</span>
            <span
              className={cn("h-[3px] rounded-full", on ? "bg-point" : "bg-transparent")}
              style={{ width: barWidth }}
            />
          </Link>
        );
      })}
    </nav>
  );
}
