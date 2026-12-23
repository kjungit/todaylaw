import Link from "next/link";

import { AsideCard } from "@/components/feed/Columns";
import { MonthGrid } from "@/components/MonthGrid";
import { apiSafe } from "@/lib/api";
import { lawPath } from "@/lib/share-paths";
import { addDays, formatDayHeader, todayIso } from "@/lib/format";
import type { CalendarOut, DeptSummary, LawDay, UpcomingDay } from "@/lib/types";

/** aside 카드 맨 아래 포인트색 링크. */
export function CardLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="flex min-h-[44px] items-center text-[14px] font-semibold text-point hover:underline">
      {children}
    </Link>
  );
}

function ListRow({ href, meta, title }: { href: string; meta: string; title: string }) {
  return (
    <Link href={href} className="flex flex-col gap-0.5 border-t border-border py-2 hover:opacity-80">
      <span className="text-[12px] text-muted">{meta}</span>
      <span className="line-clamp-2 text-[15px] font-bold leading-[1.4]">{title}</span>
    </Link>
  );
}

/** W1 — 이번 달 시행 캘린더. 날짜를 누르면 그 날 목록으로. */
export async function MiniCalendar() {
  const today = todayIso();
  const [y, m] = today.split("-").map(Number);
  const cal = await apiSafe<CalendarOut | null>(`/api/calendar?year=${y}&month=${m}`, null);
  return (
    <AsideCard title={`${m}월 시행 캘린더`} footer={<CardLink href="/calendar">캘린더 크게 보기</CardLink>}>
      <MonthGrid year={y} month={m} days={cal?.days ?? []} today={today} size="mini" />
    </AsideCard>
  );
}

/** W2 — 곧 시행: 오늘 이후 가장 가까운 시행일 4개와 그날 대표 1건. */
export async function UpcomingList() {
  // 날짜마다 하루치 목록을 통째로 받지 않는다 — 대표 1건 이름만 주는 전용 API
  const days = await apiSafe<UpcomingDay[]>(`/api/calendar/upcoming?after=${todayIso()}&limit=4`, []);
  if (days.length === 0) return null;
  return (
    <AsideCard title="곧 시행" footer={<CardLink href="/calendar">이번 달 전체 보기</CardLink>}>
      <div>
        {days.map((d) => (
          <ListRow
            key={d.date}
            href={`/date/${d.date}`}
            meta={`${formatDayHeader(d.date)} · ${d.count}건`}
            title={d.title ?? `${d.count}건 시행`}
          />
        ))}
      </div>
    </AsideCard>
  );
}

/** W3 — 관심 키워드 알림 안내. */
export function KeywordPromo() {
  return (
    <AsideCard title="관심 키워드 알림">
      <p className="text-[14px] leading-relaxed text-muted">
        전세, 육아휴직처럼 관심 있는 키워드를 등록하면 관련 법이 시행되는 날 알려드려요.
      </p>
      <Link
        href="/keywords"
        className="mb-3 inline-flex h-10 items-center self-start rounded-full bg-text px-[18px] text-[14px] font-bold text-bg"
      >
        키워드 등록하기
      </Link>
    </AsideCard>
  );
}

const STEPS = [
  ["발의", "의원 10인 이상 또는 정부가 제출"],
  ["위원회 심사", "소관 상임위에서 검토·의결"],
  ["법사위", "체계·자구 심사"],
  ["본회의", "표결로 가결 여부 결정"],
  ["공포 · 시행", "정해진 날부터 효력 발생"],
] as const;

/** W4 — 법안은 이렇게 진행돼요. */
export function BillSteps() {
  return (
    <AsideCard title="법안은 이렇게 진행돼요">
      <ol className="mb-3 flex flex-col gap-3">
        {STEPS.map(([title, sub], i) => (
          <li key={title} className="flex gap-3">
            <span className="flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border border-border bg-sunken text-[12px] font-bold">
              {i + 1}
            </span>
            <span className="flex flex-col">
              <b className="text-[14px] font-bold">{title}</b>
              <span className="text-[13px] text-muted">{sub}</span>
            </span>
          </li>
        ))}
      </ol>
    </AsideCard>
  );
}

/** 같은 날 시행 — 법령 상세 오른쪽. */
export async function SameDay({ date, exclude }: { date: string; exclude: string }) {
  // 앞의 몇 건만 쓴다 (자기 자신을 빼고 4건) — total 은 자르기 전 전체 건수
  const day = await apiSafe<LawDay | null>(`/api/laws/day?date=${date}&limit=5`, null);
  const items = (day?.posts ?? []).map((p) => p.item).filter((i) => i.fact.law_id !== exclude);
  if (!day || items.length === 0) return null;
  const isToday = date === todayIso();
  return (
    <AsideCard
      title="같은 날 시행"
      footer={
        <CardLink href={isToday ? "/" : `/date/${date}`}>
          {isToday ? "오늘" : formatDayHeader(date)} 시행 {day.total}건 모두 보기
        </CardLink>
      }
    >
      <div>
        {items.slice(0, 4).map((i) => (
          <ListRow
            key={i.fact.law_id}
            href={lawPath(i.fact)}
            meta={[i.fact.dept_name?.split(",")[0], i.fact.law_type].filter(Boolean).join(" · ")}
            title={i.ai?.easy_name ?? i.fact.official_name}
          />
        ))}
      </div>
    </AsideCard>
  );
}

/** 다른 부처 — 부처 화면 오른쪽. */
export async function OtherDepts({ exclude }: { exclude?: string }) {
  const rows = await apiSafe<DeptSummary[]>(`/api/laws/departments/summary`, []);
  const list = rows.filter((r) => r.dept_code !== exclude).slice(0, 5);
  if (list.length === 0) return null;
  return (
    <AsideCard title="다른 부처" footer={<CardLink href="/dept">전체 부처 보기</CardLink>}>
      <div>
        {list.map((d) => (
          <ListRow key={d.dept_code} href={`/dept/${d.dept_code}`} meta={`이번 달 ${d.month_count}건`} title={d.dept_name} />
        ))}
      </div>
    </AsideCard>
  );
}

export function weekRange(today = todayIso()): [string, string] {
  return [addDays(today, -6), today];
}

const PETITION_STEPS = [
  ["접수", "국민동의청원은 30일 안에 5만 명이 동의하면, 의원소개청원은 의원 소개로"],
  ["위원회 심사", "소관 상임위원회가 청원심사소위에서 검토"],
  ["본회의", "위원회가 부의하기로 하면 본회의에서 의결"],
  ["정부 이송", "채택된 청원은 정부로 보내 처리 결과를 보고받음"],
] as const;

/** 청원은 이렇게 처리돼요 — 청원 화면 오른쪽. */
export function PetitionSteps() {
  return (
    <AsideCard title="청원은 이렇게 처리돼요">
      <ol className="mb-3 flex flex-col gap-3">
        {PETITION_STEPS.map(([title, sub], i) => (
          <li key={title} className="flex gap-3">
            <span className="flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border border-border bg-sunken text-[12px] font-bold">
              {i + 1}
            </span>
            <span className="flex flex-col">
              <b className="text-[14px] font-bold">{title}</b>
              <span className="text-[13px] text-muted">{sub}</span>
            </span>
          </li>
        ))}
      </ol>
    </AsideCard>
  );
}
