"use client";

import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { monthCells } from "@/components/MonthGrid";
import { formatDayHeader } from "@/lib/format";
import { cn } from "@/lib/utils";

const WEEK = ["일", "월", "화", "수", "목", "금", "토"];

export type CalendarSection = { date: string; count: number; node: React.ReactNode };

/**
 * 캘린더 (Calendar / DeskCalendar).
 * 날짜를 누르면 아래 목록을 그 날로 거른다. 모바일은 기본으로 이번 주 한 줄만 보이고 펼칠 수 있다.
 */
export function CalendarView({
  year,
  month,
  today,
  days,
  sections,
  nextMonthHref,
  nextMonthLabel,
}: {
  year: number;
  month: number;
  today: string;
  days: { date: string; count: number }[];
  sections: CalendarSection[];
  nextMonthHref: string;
  nextMonthLabel: string;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const counts = new Map(days.map((d) => [d.date, d.count]));
  const cells = monthCells(year, month);
  while (cells.length % 7) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
  const focus = selected ?? today;
  const focusWeek = Math.max(0, weeks.findIndex((w) => w.includes(focus)));

  const shown = selected ? sections.filter((s) => s.date === selected) : sections;
  const next = selected ? days.find((d) => d.date > selected && d.count > 0) : null;

  return (
    <>
      <div className="border-b border-border pb-1">
        <div className="grid grid-cols-7 px-3 pb-1 text-center text-[12px] font-semibold text-muted">
          {WEEK.map((w) => (
            <span key={w}>{w}</span>
          ))}
        </div>
        <div className="flex flex-col gap-0.5 px-3">
          {weeks.map((week, wi) => (
            <div key={wi} className={cn("grid grid-cols-7 gap-0.5", !expanded && wi !== focusWeek && "max-md:hidden")}>
              {week.map((iso, di) => {
                if (!iso) return <span key={`b${wi}-${di}`} className="min-h-[54px] md:min-h-[72px]" />;
                const n = counts.get(iso) ?? 0;
                const day = Number(iso.slice(8));
                const on = iso === selected;
                return (
                  <button
                    key={iso}
                    type="button"
                    onClick={() => setSelected(on ? null : iso)}
                    aria-pressed={on}
                    aria-label={`${formatDayHeader(iso)} ${n ? `${n}건` : "없음"}`}
                    className={cn(
                      "flex min-h-[54px] flex-col items-center justify-center gap-0.5 rounded-xl border-[1.5px] border-transparent md:min-h-[72px]",
                      on ? "bg-text text-bg" : n > 0 ? "bg-point/[.08] hover:bg-point/15" : "hover:bg-sunken",
                      !on && iso < today && "text-muted",
                      iso === today && "font-bold",
                      iso === today && !on && "border-point",
                    )}
                  >
                    <span className="tnum text-[15px] leading-none">{day}</span>
                    <span className={cn("tnum min-h-[14px] text-[11px] font-bold", on ? "text-bg" : "text-point")}>
                      {n > 0 ? n : ""}
                    </span>
                  </button>
                );
              })}
            </div>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          className="flex h-10 w-full items-center justify-center gap-1 text-[13px] font-semibold text-muted md:hidden"
        >
          {expanded ? "달력 접기" : "한 달 전체 보기"}
          <ChevronDown className={cn("h-4 w-4 transition-transform", expanded && "rotate-180")} />
        </button>
      </div>

      {selected && (
        <div className="flex items-center justify-between border-b border-border px-4 py-2.5 text-[13px] text-muted">
          <span>{formatDayHeader(selected)}만 보는 중</span>
          <button
            type="button"
            onClick={() => setSelected(null)}
            className="h-8 rounded-full border border-border px-3 text-[13px] font-semibold text-text"
          >
            {month}월 전체 보기
          </button>
        </div>
      )}

      {selected && shown.length === 0 ? (
        <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
          <p className="text-[16px] font-bold">{formatDayHeader(selected)}에 시행되는 법은 없습니다</p>
          <Link
            href={next ? `/date/${next.date}` : nextMonthHref}
            className="inline-flex h-11 items-center rounded-full bg-text px-5 text-[14px] font-bold text-bg"
          >
            {next ? `다음 시행일 ${formatDayHeader(next.date)} (${next.count}건) →` : `${nextMonthLabel} 시행 일정 보기 →`}
          </Link>
        </div>
      ) : (
        shown.map((s) => <div key={s.date}>{s.node}</div>)
      )}
    </>
  );
}
