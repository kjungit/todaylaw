import { ArrowLeft, Search } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { KeywordPromo, UpcomingList } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { PAGE_SIZE, Pager, pageOf } from "@/components/feed/Pager";
import { BillPost, LawPost } from "@/components/feed/Post";
import { AccentRow, StickyBar } from "@/components/feed/Rows";
import { PendingSwap } from "@/components/NavPending";
import { RowsSkeleton } from "@/components/feed/Skeletons";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { apiSafe } from "@/lib/api";
import { todayIso } from "@/lib/format";
import type { SearchOut } from "@/lib/types";

type Tab = "all" | "law" | "bill";

/** '전체' 탭에서 종류별로 보여 줄 개수. 나머지는 각 탭에서. */
const PREVIEW = 5;
/** 종류별 탭은 PAGE_SIZE 건씩 쪽을 나눈다. */

const EXAMPLES = ["주택임대차보호법", "최저임금", "자동차", "개인정보"];

type Params = Promise<{ q?: string; tab?: string; page?: string }>;

export async function generateMetadata({ searchParams }: { searchParams: Params }): Promise<Metadata> {
  const q = (await searchParams).q?.trim();
  // 검색 결과 화면은 색인하지 않는다 — 같은 내용이 법령 · 법안 화면에 이미 있다.
  return { title: q ? `'${q}' 검색` : "검색", robots: { index: false } };
}

/** 검색 — 법령명 · 약칭 · 쉬운 이름 · 의안명 · 내용 키워드. 띄어쓰기는 무시한다. */
export default async function SearchPage({ searchParams }: { searchParams: Params }) {
  const params = await searchParams;
  const q = params.q?.trim().slice(0, 50) ?? "";
  const tab: Tab = params.tab === "law" || params.tab === "bill" ? params.tab : "all";
  const page = tab === "all" ? 1 : pageOf(params.page);

  const result = q
    ? await apiSafe<SearchOut | null>(
        `/api/search?q=${encodeURIComponent(q)}&limit=${tab === "all" ? PREVIEW : PAGE_SIZE}&offset=${(page - 1) * PAGE_SIZE}`,
        null,
      )
    : null;
  const href = (t: Tab, n = 1) =>
    `/search?q=${encodeURIComponent(q)}${t === "all" ? "" : `&tab=${t}`}${n > 1 ? `&page=${n}` : ""}`;

  return (
    <Columns
      aside={
        <>
          <UpcomingList />
          <KeywordPromo />
        </>
      }
    >
      <h1 className="sr-only">{q ? `'${q}' 검색 결과` : "법령 · 법안 검색"}</h1>
      <header className="sticky top-0 z-20 border-b border-border bg-bg/90 backdrop-blur">
        <div className="flex h-[52px] items-center gap-1 pl-1.5 pr-3">
          <Link
            href="/"
            aria-label="뒤로"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-sunken"
          >
            <ArrowLeft className="h-[22px] w-[22px]" strokeWidth={1.8} />
          </Link>
          <form action="/search" role="search" className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-muted" strokeWidth={1.8} />
            <input
              type="search"
              name="q"
              defaultValue={q}
              autoFocus={!q}
              maxLength={50}
              enterKeyHint="search"
              placeholder="법령명 · 법안명 검색"
              aria-label="검색어"
              className="h-10 w-full rounded-full border border-border bg-sunken pl-10 pr-4 text-[15px] outline-none placeholder:text-muted focus:border-point focus:bg-bg"
            />
            {tab !== "all" && <input type="hidden" name="tab" value={tab} />}
          </form>
        </div>
        {result && (
          <TabBar
            barWidth={44}
            active={tab}
            tabs={[
              { key: "all", label: "전체", href: href("all") },
              { key: "law", label: `법령 ${result.law_total}`, href: href("law") },
              { key: "bill", label: `법안 ${result.bill_total}`, href: href("bill") },
            ]}
          />
        )}
      </header>

      <PendingSwap top={100} fallback={<RowsSkeleton />}>
        {!q ? (
          <Intro />
        ) : !result ? (
          <Empty>검색하지 못했어요. 잠시 후 다시 시도해 주세요.</Empty>
        ) : result.law_total + result.bill_total === 0 ? (
          <Empty>
            &lsquo;{q}&rsquo;에 맞는 법령 · 법안이 없어요.
            <br />
            정식 명칭의 일부(예: &lsquo;임대차&rsquo;)로 찾아보세요.
          </Empty>
        ) : (
          <Results result={result} tab={tab} href={href} page={page} />
        )}

      </PendingSwap>
      <SiteFooter />
    </Columns>
  );
}

function Results({
  result,
  tab,
  href,
  page,
}: {
  result: SearchOut;
  tab: Tab;
  href: (t: Tab, n?: number) => string;
  page: number;
}) {
  const today = todayIso();
  const laws = tab !== "bill" && result.laws.length > 0 && (
    <section>
      <StickyBar top={100} left={<span className="text-[15px] font-bold">시행 법령</span>} right={<span className="tnum">{result.law_total}건</span>} />
      {result.laws.map((item) => (
        <LawPost key={item.fact.law_id} item={item} today={today} linkDept />
      ))}
      {tab === "all" ? (
        <More shown={result.laws.length} total={result.law_total} href={href("law")} label="법령" />
      ) : (
        <Pager page={page} total={result.law_total} href={(n) => href("law", n)} />
      )}
    </section>
  );
  const bills = tab !== "law" && result.bills.length > 0 && (
    <section>
      <StickyBar top={100} left={<span className="text-[15px] font-bold">발의 법안</span>} right={<span className="tnum">{result.bill_total}건</span>} />
      {result.bills.map((item) => (
        <BillPost key={item.fact.bill_id} item={item} />
      ))}
      {tab === "all" ? (
        <More shown={result.bills.length} total={result.bill_total} href={href("bill")} label="법안" />
      ) : (
        <Pager page={page} total={result.bill_total} href={(n) => href("bill", n)} />
      )}
    </section>
  );
  const none = (tab === "law" && !result.laws.length) || (tab === "bill" && !result.bills.length);

  return (
    <>
      {laws}
      {bills}
      {none && <Empty>이 종류에서는 찾은 게 없어요.</Empty>}
    </>
  );
}

function More({ shown, total, href, label }: { shown: number; total: number; href: string; label: string }) {
  if (shown >= total) return null;
  return <AccentRow href={href}>{`${label} ${total}건 모두 보기`}</AccentRow>;
}

function Intro() {
  return (
    <section className="flex flex-col gap-3 px-4 py-6">
      <p className="text-[14px] leading-[1.65] text-muted">
        법령 이름, 약칭, 쉬운 이름, 발의 법안 이름, 내용 키워드로 찾을 수 있어요. 띄어쓰기는 신경 쓰지 않아도 돼요.
      </p>
      <div className="flex flex-wrap gap-2">
        {EXAMPLES.map((ex) => (
          <Link
            key={ex}
            href={`/search?q=${encodeURIComponent(ex)}`}
            className="rounded-full border border-border px-3.5 py-1.5 text-[14px] font-semibold hover:bg-sunken"
          >
            {ex}
          </Link>
        ))}
      </div>
    </section>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="px-6 py-16 text-center text-[15px] leading-[1.6] text-muted">{children}</p>;
}
