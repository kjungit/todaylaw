"use client";

import { TrendingUp } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

export type TickerItem = { type: "law" | "bill"; id: string; title: string };

const INTERVAL_MS = 4000;

/**
 * "지금 많이 보는 법" — 뉴스 헤드라인처럼 한 줄씩 위로 굴러가는 티커.
 * hover/포커스 중에는 멈추고, 모션 축소 설정이면 굴리지 않고 첫 항목만 보여준다.
 */
export function PopularTicker({ items }: { items: TickerItem[] }) {
  const [index, setIndex] = useState(0);
  const paused = useRef(false);

  useEffect(() => {
    if (items.length < 2) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => {
      if (!paused.current) setIndex((i) => (i + 1) % items.length);
    }, INTERVAL_MS);
    return () => clearInterval(timer);
  }, [items.length]);

  if (items.length === 0) return null;

  return (
    <div
      className="flex h-11 items-center gap-2.5 border-b border-border px-4"
      onMouseEnter={() => (paused.current = true)}
      onMouseLeave={() => (paused.current = false)}
      onFocus={() => (paused.current = true)}
      onBlur={() => (paused.current = false)}
    >
      <span className="flex shrink-0 items-center gap-1 text-[12px] font-bold text-point">
        <TrendingUp className="h-3.5 w-3.5" strokeWidth={2.2} aria-hidden />
        많이 보는 법
      </span>
      <div className="relative h-11 min-w-0 flex-1 overflow-hidden" aria-live="off">
        <ul
          className="transition-transform duration-500 ease-out"
          style={{ transform: `translateY(-${index * 44}px)` }}
        >
          {items.map((item, i) => (
            <li key={`${item.type}-${item.id}`} className="flex h-11 items-center">
              <Link
                href={`/${item.type}/${item.id}`}
                tabIndex={i === index ? 0 : -1}
                className="flex min-w-0 items-center gap-2 text-[14px] hover:underline"
              >
                <span
                  className={
                    "shrink-0 rounded px-1.5 py-0.5 text-[11px] font-bold " +
                    (item.type === "law" ? "bg-point/10 text-point" : "bg-sunken text-muted")
                  }
                >
                  {item.type === "law" ? "시행" : "발의"}
                </span>
                <span className="truncate">{item.title}</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
