import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { KeywordPromo, MiniCalendar } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { HeaderIconLink, PageHeader } from "@/components/feed/PageHeader";
import { PAGE_SIZE, Pager, pageOf } from "@/components/feed/Pager";
import { FeedViewSwitch, FeedViewToggle, FullRow } from "@/components/feed/FeedView";
import { BundlePost, LawPost } from "@/components/feed/Post";
import { JsonLd } from "@/components/JsonLd";
import { PendingSwap } from "@/components/NavPending";
import { FeedSkeleton } from "@/components/feed/Skeletons";
import { SiteFooter, StaleBanner } from "@/components/feed/SiteFooter";
import { LawCard } from "@/components/feed/SummaryCard";
import { apiSafe } from "@/lib/api";
import { addDays, daysBetween, formatDayHeader, formatFull, formatSlash, isIsoDate, todayIso } from "@/lib/format";
import { breadcrumb, pageMeta } from "@/lib/seo";
import type { CalendarDay, LawBundle, LawDay, LawPostData } from "@/lib/types";
import { cn } from "@/lib/utils";

export const revalidate = 3600;

type Props = { params: Promise<{ d: string }>; searchParams: Promise<{ page?: string }> };

const dateHref = (date: string, n: number) => `/date/${date}${n > 1 ? `?page=${n}` : ""}`;

const getDay = (date: string) => apiSafe<LawDay | null>(`/api/laws/day?date=${date}`, null);

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const { d } = await params;
  if (!isIsoDate(d)) return { title: "날짜별 시행", robots: { index: false } };
  const page = pageOf((await searchParams).page);
  const day = await getDay(d);
  const total = day?.total ?? 0;
  const names = (day?.posts ?? []).slice(0, 3).map((p) => p.item.ai?.easy_name ?? p.item.fact.official_name);
  return pageMeta({
    title: `${formatFull(d)} 시행 법령${total ? ` ${total}건` : ""}${page > 1 ? ` ${page}쪽` : ""}`,
    description: total
      ? `${formatFull(d)}에 시행되는 법령 ${total}건${names.length ? ` — ${names.join(", ")}` : ""}. 바뀌는 내용을 쉬운 말로 확인하세요.`
      : `${formatFull(d)}에는 시행되는 법령이 없습니다.`,
    path: dateHref(d, page),
    // 빈 날은 내용이 없다. API 장애(day=null)는 빈 날이 아니므로 그대로 둔다
    index: !day || total > 0,
  });
}

/** 날짜별 시행 (DateFeed / DeskDate) — 그날 시행되는 법 전부. */
export default async function DatePage({ params, searchParams }: Props) {
  const { d: date } = await params;
  const page = pageOf((await searchParams).page);
  if (!isIsoDate(date)) notFound();
  const today = todayIso();
  const day = await getDay(date);
  const total = day?.total ?? 0;
  const posts = day?.posts ?? [];
  const laws = posts.filter((p) => p.item.fact.law_type === "법률");
  const others = posts.filter((p) => p.item.fact.law_type !== "법률");
  // 법률 → 묶음(타법개정 · 직제) → 나머지 순서로 세우고 PAGE_SIZE 개씩 나눈다
  const blocks: Block[] = [
    ...laws.map((post) => ({ kind: "post" as const, post })),
    ...(day?.bundles ?? []).map((bundle) => ({ kind: "bundle" as const, bundle })),
    ...others.map((post) => ({ kind: "post" as const, post })),
  ];
  const shown = blocks.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const diff = daysBetween(today, date);
  const badge =
    diff === 0
      ? { label: "오늘", cls: "bg-point text-on-point", verb: "오늘부터 시행", rel: "" }
      : diff > 0
        ? { label: "시행 예정", cls: "border border-point text-point", verb: "시행 예정", rel: `D-${diff}` }
        : { label: "지난 시행", cls: "border border-border bg-sunken text-muted", verb: "시행됨", rel: `${-diff}일 전` };
  const prev = addDays(date, -1);
  const next = addDays(date, 1);

  return (
    <Columns
      feed
      aside={
        <>
          <MiniCalendar />
          <KeywordPromo />
        </>
      }
    >
      <PageHeader
        title="날짜별 시행"
        titleAs="p"
        backHref="/"
        right={
          <HeaderIconLink href="/calendar" label="캘린더">
            <CalendarDays className="h-5 w-5" strokeWidth={1.8} />
          </HeaderIconLink>
        }
      >
        <nav aria-label="날짜 이동" className="grid grid-cols-3 px-2 pb-1">
          <Link href={`/date/${prev}`} className="flex h-11 items-center gap-1 text-[14px] text-muted hover:text-text">
            <ChevronLeft className="h-4 w-4" strokeWidth={2} />
            {formatSlash(prev)}
          </Link>
          <span className="flex flex-col items-center gap-1.5 pt-2.5">
            <span className="tnum text-[15px] font-bold">{formatSlash(date)}</span>
            <span className="h-[3px] w-8 rounded-full bg-point" />
          </span>
          <Link
            href={`/date/${next}`}
            className="flex h-11 items-center justify-end gap-1 text-[14px] text-muted hover:text-text"
          >
            {formatSlash(next)}
            <ChevronRight className="h-4 w-4" strokeWidth={2} />
          </Link>
        </nav>
      </PageHeader>
      <JsonLd
        data={breadcrumb([
          { name: "오늘의 법", path: "/" },
          { name: "시행 캘린더", path: "/calendar" },
          { name: `${formatFull(date)} 시행`, path: `/date/${date}` },
        ])}
      />
      <StaleBanner />

      <section className="flex flex-col gap-1.5 border-b border-border px-4 pb-4 pt-5">
        <div className="flex items-center gap-2">
          <span className={cn("rounded-full px-2.5 py-[3px] text-[12px] font-bold", badge.cls)}>{badge.label}</span>
          {badge.rel && <span className="text-[13px] text-muted">{badge.rel}</span>}
        </div>
        <h1 className="text-[26px] font-bold tracking-[-0.03em]">
          {formatDayHeader(date)} <span className="sr-only">시행 법령</span>
        </h1>
        <div className="flex items-center justify-between gap-3">
          <p className="text-[15px] text-muted">
            {badge.verb} <b className="tnum font-bold text-point">{total}건</b>
          </p>
          {total > 0 && <FeedViewToggle />}
        </div>
      </section>

      <PendingSwap top={100} fallback={<FeedSkeleton tone="law" bar={false} />}>
        {total === 0 ? (
          <NoLaws date={date} />
        ) : (
          <>
            <FeedViewSwitch
              note="AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 국가법령정보센터"
              card={shown.map((block) =>
                block.kind === "bundle" ? (
                  <FullRow key={block.bundle.kind}>
                    <BundlePost bundle={block.bundle} />
                  </FullRow>
                ) : (
                  <LawCard
                    key={block.post.item.fact.law_id}
                    item={block.post.item}
                    children={block.post.children}
                    today={today}
                  />
                ),
              )}
              list={shown.map((block) =>
                block.kind === "bundle" ? (
                  <BundlePost key={block.bundle.kind} bundle={block.bundle} />
                ) : (
                  <LawPost
                    key={block.post.item.fact.law_id}
                    item={block.post.item}
                    children={block.post.children}
                    today={today}
                    linkDept
                  />
                ),
              )}
            />
            <Pager page={page} total={blocks.length} href={(n) => dateHref(date, n)} />
          </>
        )}
      </PendingSwap>
      <SiteFooter />
    </Columns>
  );
}

type Block = { kind: "post"; post: LawPostData } | { kind: "bundle"; bundle: LawBundle };

/** 빈 날 — 다음 시행일로 안내. */
async function NoLaws({ date }: { date: string }) {
  const next = await apiSafe<CalendarDay | null>(`/api/calendar/next-effective?after=${date}`, null);
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      <p className="text-[16px] font-bold">이 날 시행되는 법은 없습니다</p>
      {next && (
        <Link
          href={`/date/${next.date}`}
          className="inline-flex h-11 items-center rounded-full bg-text px-5 text-[14px] font-bold text-bg"
        >
          다음 시행일 {formatDayHeader(next.date)} ({next.count}건) →
        </Link>
      )}
    </div>
  );
}
