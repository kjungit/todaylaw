import { HomeHeader, PageHeader } from "@/components/feed/PageHeader";
import { TONE, type Tone } from "@/components/ToneCard";
import { cn } from "@/lib/utils";

/**
 * 로딩 스켈레톤 — 화면마다 실제 자리와 같은 크기로 둔다(내용이 오면서 화면이 튀지 않게).
 * 카드/리스트 보기는 html[data-feed-view] 로 갈린다(globals.css 의 .sk-card · .sk-list).
 */
function Bar({ className, tone }: { className?: string; tone?: Tone }) {
  // 색 면 카드 위에서는 회색 막대가 묻혀서 카드와 같은 색을 조금 진하게 쓴다
  const color = tone === "law" ? "bg-point/[0.14]" : tone === "bill" ? "bg-proposed/[0.16]" : "bg-avatar";
  return <span aria-hidden className={cn("block animate-pulse rounded", color, className)} />;
}

/** Columns 와 같은 틀 — 가운데 컬럼 + 오른쪽 aside 자리. */
export function SkeletonFrame({
  feed = false,
  header,
  children,
}: {
  feed?: boolean;
  header: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="flex justify-center">
      <main
        aria-busy="true"
        className={cn("min-h-dvh w-full min-w-0 max-w-feed border-border md:border-x", feed && "feed-main")}
      >
        <p className="sr-only" role="status">
          불러오는 중…
        </p>
        {header}
        {children}
      </main>
      <div aria-hidden className="hidden w-[340px] shrink-0 flex-col gap-4 px-6 pb-8 pt-3 xl:flex">
        <div className="flex flex-col gap-3 rounded-2xl border border-border p-4">
          <Bar className="h-4 w-1/2" />
          {[0, 1, 2, 3].map((i) => (
            <Bar key={i} className="h-3 w-full" />
          ))}
        </div>
      </div>
    </div>
  );
}

function TabsSkeleton({ labels }: { labels: string[] }) {
  return (
    <div className="flex" aria-hidden>
      {labels.map((label) => (
        <span key={label} className="flex h-12 flex-1 items-center justify-center text-[15px] font-medium text-muted">
          {label}
        </span>
      ))}
    </div>
  );
}

/** 날짜 막대 자리 */
function StickyBarSkeleton() {
  return (
    <div className="flex h-[49px] items-center justify-between border-b border-border px-4">
      <Bar className="h-4 w-28" />
      <Bar className="h-4 w-24" />
    </div>
  );
}

function CardSkeleton({ tone }: { tone: Tone }) {
  return (
    <div className={cn("flex flex-col rounded-[24px] border px-5 pb-4 pt-5", TONE[tone].surface)}>
      <Bar tone={tone} className="h-3 w-2/5" />
      <Bar tone={tone} className="mt-4 h-6 w-full" />
      <Bar tone={tone} className="mt-2 h-6 w-3/5" />
      <Bar tone={tone} className="mt-4 h-3.5 w-full" />
      <Bar tone={tone} className="mt-2 h-3.5 w-4/5" />
      <div className="mt-4 rounded-2xl bg-bg px-4 py-3 dark:bg-white/[0.06]">
        <Bar className="h-3 w-16" />
        <Bar className="mt-2.5 h-3.5 w-full" />
        <Bar className="mt-2 h-3.5 w-2/3" />
      </div>
      <div className="mt-5 flex gap-8">
        {[0, 1, 2, 3].map((i) => (
          <Bar tone={tone} key={i} className="h-4 w-8" />
        ))}
      </div>
    </div>
  );
}

function RowSkeleton() {
  return (
    <div className="flex gap-3 border-b border-border p-4">
      <Bar className="h-10 w-10 shrink-0 rounded-full" />
      <div className="flex flex-1 flex-col gap-2.5">
        <Bar className="h-3 w-[45%]" />
        <Bar className="h-4 w-[80%]" />
        <Bar className="h-3.5 w-full" />
        <Bar className="h-3.5 w-[65%]" />
        <span className="mt-1 flex gap-8">
          {[0, 1, 2, 3].map((i) => (
            <Bar key={i} className="h-3 w-8" />
          ))}
        </span>
      </div>
    </div>
  );
}

/** 리스트 게시물 줄 — 검색처럼 카드 보기가 없는 화면 */
export function RowsSkeleton({ count = 4 }: { count?: number }) {
  return <>{Array.from({ length: count }, (_, i) => <RowSkeleton key={i} />)}</>;
}

/** 피드 목록 — 사용자가 고른 보기(카드 · 리스트)에 맞춰 */
export function FeedSkeleton({ tone, bar = true }: { tone: Tone; bar?: boolean }) {
  return (
    <>
      {bar && <StickyBarSkeleton />}
      <div className="sk-card grid grid-cols-1 gap-6 p-3 md:grid-cols-2 md:gap-x-4 md:p-4">
        {[0, 1, 2, 3].map((i) => (
          <CardSkeleton key={i} tone={tone} />
        ))}
      </div>
      <div className="sk-list">
        <RowsSkeleton />
      </div>
    </>
  );
}

export function HomeSkeleton() {
  return (
    <SkeletonFrame
      feed
      header={
        <HomeHeader titleAs="p">
          <TabsSkeleton labels={["시행", "발의"]} />
        </HomeHeader>
      }
    >
      <div className="flex h-11 items-center gap-3 border-b border-border px-4">
        <Bar className="h-3.5 w-20" />
        <Bar className="h-3.5 w-1/2" />
      </div>
      <FeedSkeleton tone="law" />
    </SkeletonFrame>
  );
}

export function BillsSkeleton() {
  return (
    <SkeletonFrame
      feed
      header={
        <PageHeader title="발의 법안" titleAs="p" backHref="/">
          <TabsSkeleton labels={["최근", "이번주", "이번달"]} />
        </PageHeader>
      }
    >
      <FeedSkeleton tone="bill" />
    </SkeletonFrame>
  );
}

export function DateSkeleton() {
  return (
    <SkeletonFrame
      feed
      header={
        <PageHeader title="날짜별 시행" titleAs="p" backHref="/">
          <div className="flex h-[48px] items-center justify-between px-4">
            <Bar className="h-3.5 w-12" />
            <Bar className="h-4 w-14" />
            <Bar className="h-3.5 w-12" />
          </div>
        </PageHeader>
      }
    >
      <div className="flex flex-col gap-2.5 border-b border-border px-4 pb-4 pt-5">
        <Bar className="h-5 w-20 rounded-full" />
        <Bar className="h-8 w-44" />
        <Bar className="h-4 w-28" />
      </div>
      <FeedSkeleton tone="law" bar={false} />
    </SkeletonFrame>
  );
}

/** 법령 · 법안 상세 본문 — 색 면 카드 + 스레드 */
export function DetailBodySkeleton({ tone }: { tone: Tone }) {
  return (
    <>
      <div className="flex flex-col gap-3 px-4 pt-4">
        <div className={cn("flex flex-col rounded-[24px] border px-5 pb-5 pt-4", TONE[tone].surface)}>
          <div className="flex items-center gap-2.5">
            <Bar tone={tone} className="h-11 w-11 shrink-0 rounded-full" />
            <div className="flex flex-1 flex-col gap-2">
              <Bar tone={tone} className="h-4 w-2/5" />
              <Bar tone={tone} className="h-3 w-1/4" />
            </div>
            <Bar tone={tone} className="h-6 w-16 rounded-full" />
          </div>
          <Bar tone={tone} className="mt-5 h-7 w-full" />
          <Bar tone={tone} className="mt-2 h-7 w-3/5" />
          <Bar tone={tone} className="mt-5 h-3 w-24" />
          <Bar tone={tone} className="mt-2.5 h-4 w-full" />
          <Bar tone={tone} className="mt-2 h-4 w-4/5" />
          <div className="mt-4 rounded-2xl bg-bg px-5 py-4 dark:bg-white/[0.06]">
            <Bar className="h-3 w-16" />
            <Bar className="mt-3 h-4 w-full" />
            <Bar className="mt-2 h-4 w-2/3" />
          </div>
          <Bar tone={tone} className="mt-5 h-3.5 w-1/2" />
        </div>
        <div className="flex h-11 items-center justify-between px-2">
          {[0, 1, 2, 3].map((i) => (
            <Bar key={i} className="h-5 w-10" />
          ))}
        </div>
      </div>
      <div className="flex flex-col px-4 pt-3.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex gap-3">
            <Bar className="h-10 w-10 shrink-0 rounded-full" />
            <div className="flex flex-1 flex-col gap-2.5 pb-8 pt-3">
              <Bar className="h-3.5 w-1/3" />
              <Bar className="h-4 w-full" />
              <Bar className="h-4 w-full" />
              <Bar className="h-4 w-3/4" />
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

export function DetailSkeleton({ tone }: { tone: Tone }) {
  return (
    <SkeletonFrame
      header={<PageHeader title={tone === "law" ? "법령" : "법안"} titleAs="p" backHref={tone === "law" ? "/" : "/bills"} />}
    >
      <DetailBodySkeleton tone={tone} />
    </SkeletonFrame>
  );
}

/** 비교표 행 */
export function DiffBodySkeleton() {
  return (
    <div className="flex flex-col gap-3 px-4 py-4">
      {[0, 1, 2].map((i) => (
        <div key={i} className="overflow-hidden rounded-[14px] border border-border">
          <div className="border-b border-border px-3.5 py-3">
            <Bar className="h-3.5 w-1/3" />
          </div>
          <div className="flex flex-col gap-2.5 border-b border-border px-3.5 py-3.5">
            <Bar className="h-3 w-12" />
            <Bar className="h-4 w-full" />
            <Bar className="h-4 w-4/5" />
          </div>
          <div className="flex flex-col gap-2.5 bg-point/[.07] px-3.5 py-3.5">
            <Bar className="h-3 w-12" />
            <Bar className="h-4 w-full" />
            <Bar className="h-4 w-3/5" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function DiffSkeleton() {
  return (
    <SkeletonFrame header={<PageHeader title="비교표 전체" titleAs="p" backHref="/" />}>
      <div className="flex flex-col gap-2.5 border-b border-border px-4 pb-4 pt-5">
        <Bar className="h-6 w-3/5" />
        <Bar className="h-3.5 w-2/5" />
      </div>
      <DiffBodySkeleton />
    </SkeletonFrame>
  );
}

export function CardMakerSkeleton() {
  return (
    <SkeletonFrame header={<PageHeader title="카드뉴스 만들기" titleAs="p" backHref="/" close />}>
      <div className="flex flex-col gap-5 px-4 pt-5">
        <div className="flex flex-col gap-2">
          <Bar className="h-3.5 w-2/5" />
          <Bar className="h-5 w-3/5" />
        </div>
        <Bar className="mx-auto aspect-[4/5] w-full max-w-[360px] rounded-2xl" />
        <Bar className="h-12 w-full rounded-full" />
      </div>
    </SkeletonFrame>
  );
}

/** 달력 + 날짜별 목록. 모바일은 한 주만 보인다(CalendarView 기본) */
export function CalendarBodySkeleton() {
  return (
    <>
      <div className="flex flex-col gap-0.5 border-b border-border px-3 pb-2 pt-6">
        {[0, 1, 2, 3, 4].map((week) => (
          <div key={week} className={cn("grid grid-cols-7 gap-0.5", week > 0 && "max-md:hidden")}>
            {Array.from({ length: 7 }, (_, d) => (
              <span key={d} className="flex min-h-[54px] items-center justify-center md:min-h-[72px]">
                <Bar className="h-8 w-8 rounded-xl" />
              </span>
            ))}
          </div>
        ))}
      </div>
      <StickyBarSkeleton />
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="flex min-h-[64px] items-center gap-3 border-b border-border px-4">
          <Bar className="h-9 w-9 shrink-0 rounded-full" />
          <div className="flex flex-1 flex-col gap-2">
            <Bar className="h-4 w-3/5" />
            <Bar className="h-3 w-2/5" />
          </div>
        </div>
      ))}
    </>
  );
}

export function CalendarSkeleton() {
  return (
    <SkeletonFrame header={<PageHeader title="캘린더" titleAs="p" backHref="/" />}>
      <div className="flex h-[54px] items-center justify-between px-4">
        <Bar className="h-4 w-12" />
        <Bar className="h-5 w-28" />
        <Bar className="h-4 w-12" />
      </div>
      <CalendarBodySkeleton />
    </SkeletonFrame>
  );
}

export function DeptIndexSkeleton() {
  return (
    <SkeletonFrame header={<PageHeader title="부처별" subtitle="이번 달 시행 많은 순" titleAs="p" backHref="/" />}>
      {Array.from({ length: 9 }, (_, i) => (
        <div key={i} className="flex min-h-[72px] items-center gap-3 border-b border-border px-4 py-2">
          <Bar className="h-11 w-11 shrink-0 rounded-full" />
          <div className="flex flex-1 flex-col gap-2">
            <Bar className="h-4 w-1/3" />
            <Bar className="h-3 w-3/5" />
          </div>
          <Bar className="h-4 w-10" />
        </div>
      ))}
    </SkeletonFrame>
  );
}

export function DeptSkeleton() {
  return (
    <SkeletonFrame feed header={<PageHeader title="부처" titleAs="p" backHref="/dept" />}>
      <div className="px-4 pt-4">
        <div className={cn("flex items-center gap-4 rounded-[24px] border px-5 py-5", TONE.law.surface)}>
          <Bar tone="law" className="h-16 w-16 shrink-0 rounded-full" />
          <div className="flex flex-1 flex-col gap-2.5">
            <Bar tone="law" className="h-6 w-40" />
            <Bar tone="law" className="h-4 w-52 max-w-full" />
          </div>
        </div>
      </div>
      <div className="mt-2.5 border-b border-border">
        <TabsSkeleton labels={["시행 예정", "최근 시행"]} />
      </div>
      <FeedSkeleton tone="law" />
    </SkeletonFrame>
  );
}

export function SearchSkeleton() {
  return (
    <SkeletonFrame
      header={
        <div className="sticky top-0 z-20 border-b border-border bg-bg/90">
          <div className="flex h-[52px] items-center pl-[52px] pr-3">
            <Bar className="h-10 w-full rounded-full" />
          </div>
        </div>
      }
    >
      <RowsSkeleton />
    </SkeletonFrame>
  );
}
