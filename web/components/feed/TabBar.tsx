"use client";

import Link from "next/link";

import { useNavPending } from "@/components/NavPending";
import { cn } from "@/lib/utils";

export type TabItem = { key: string; label: string; href: string };

/** 밑줄 탭 — 활성: 700 + 포인트색 3px 바. 누르면 화면이 오기 전에 밑줄부터 옮긴다(NavPending). */
export function TabBar({ tabs, active, barWidth = 48 }: { tabs: TabItem[]; active: string; barWidth?: number }) {
  const { target } = useNavPending();
  const current = tabs.find((tab) => tab.href === target)?.key ?? active;
  return (
    <nav className="flex" role="tablist">
      {tabs.map((tab) => {
        const on = tab.key === current;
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
