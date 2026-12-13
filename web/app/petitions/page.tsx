import { ExternalLink } from "lucide-react";
import type { Metadata } from "next";

import { PetitionSteps } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { Pager, pageOf } from "@/components/feed/Pager";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { PendingSwap } from "@/components/NavPending";
import { FeedSkeleton } from "@/components/feed/Skeletons";
import { apiSafe } from "@/lib/api";
import { formatDot } from "@/lib/format";
import { pageMeta } from "@/lib/seo";
import type { PetitionList, PetitionOut } from "@/lib/types";

export const revalidate = 3600;

/** 동의를 모으는 중인 국민동의청원은 국회 Open API 가 없다 — 공식 사이트로 안내만 한다. */
const PETITION_SITE = "https://petitions.assembly.go.kr/";
const SIZE = 30;

type Tab = "pending" | "done" | "open";
const TABS: { key: Tab; label: string }[] = [
  { key: "pending", label: "심사 중" },
  { key: "done", label: "처리 완료" },
  { key: "open", label: "동의 진행 중" },
];

type SearchParams = Promise<{ tab?: string; page?: string }>;

const tabOf = (raw?: string): Tab => (TABS.some((t) => t.key === raw) ? (raw as Tab) : "pending");

function href(tab: Tab, page = 1): string {
  const q = new URLSearchParams();
  if (tab !== "pending") q.set("tab", tab);
  if (page > 1) q.set("page", String(page));
  const s = q.toString();
  return s ? `/petitions?${s}` : "/petitions";
}

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const params = await searchParams;
  const tab = tabOf(params.tab);
  const page = pageOf(params.page);
  const label = { pending: "심사 중인", done: "처리된", open: "동의 진행 중인" }[tab];
  return pageMeta({
    title: `${label} 국회 청원${page > 1 ? ` ${page}쪽` : ""}`,
    description:
      "국회에 접수된 국민동의청원과 의원소개청원을 정리했습니다. 동의 수, 소관 위원회, 처리 결과를 열린국회정보 공개 데이터 그대로 확인하세요.",
    path: href(tab, page),
  });
}

/** 국회 청원 — 심사 중 · 처리 완료 · 동의 진행 중(공식 사이트 안내). */
export default async function PetitionsPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const tab = tabOf(params.tab);
  const page = pageOf(params.page);
  const list =
    tab === "open"
      ? null
      : await apiSafe<PetitionList | null>(
          `/api/petitions?status=${tab}&offset=${(page - 1) * SIZE}&limit=${SIZE}`,
          null,
        );
  const subtitle =
    tab === "open" ? "국민동의청원 사이트" : list ? `${tab === "pending" ? "심사 중" : "처리 완료"} · ${list.total}건` : "";

  return (
    <Columns feed aside={<PetitionSteps />}>
      <PageHeader title="청원" subtitle={subtitle} backHref="/">
        <TabBar barWidth={44} active={tab} tabs={TABS.map((t) => ({ key: t.key, label: t.label, href: href(t.key) }))} />
      </PageHeader>

      <PendingSwap top={100} fallback={<FeedSkeleton tone="bill" />}>
        {tab === "open" ? (
          <OpenNotice />
        ) : !list || list.items.length === 0 ? (
          <p className="px-6 py-16 text-center text-[15px] text-muted">
            {list ? "해당하는 청원이 없어요." : "청원을 불러오지 못했어요. 잠시 뒤 다시 확인해 주세요."}
          </p>
        ) : (
          <>
            <ul>
              {list.items.map((p) => (
                <PetitionRow key={p.petition_id} petition={p} />
              ))}
            </ul>
            <Pager page={page} total={list.total} size={SIZE} href={(n) => href(tab, n)} />
            <p className="px-4 pt-4 text-[12px] text-muted">
              국회에 접수된 청원만 담겨요. 동의 수는 국민동의청원만 있어요 · 출처 열린국회정보
            </p>
          </>
        )}
      </PendingSwap>
      <SiteFooter source="bill" />
    </Columns>
  );
}

function PetitionRow({ petition: p }: { petition: PetitionOut }) {
  const byCitizens = p.kind === "국민동의";
  const who = byCitizens ? (p.petitioner?.replace(/외\s*[\d,]+인$/, "").trim() ?? null) : p.petitioner;
  const meta = [
    `${formatDot(p.received_date)} 접수`,
    who && `청원인 ${who}`,
    p.introducer && `소개 ${p.introducer}`,
  ].filter(Boolean);
  const stage = p.pending
    ? p.committee
      ? `${p.committee} 심사 중`
      : "위원회 회부 전"
    : [p.committee, p.result].filter(Boolean).join(" · ") || "처리 완료";
  const body = (
    <>
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
        <span className="rounded-full border border-border px-2 py-0.5 text-[12px] font-semibold">
          {byCitizens ? "국민동의청원" : "의원소개청원"}
        </span>
        {p.agree_count != null && (
          <span className="tnum font-bold">동의 {p.agree_count.toLocaleString("ko-KR")}명</span>
        )}
      </span>
      <span className="text-[16px] font-bold leading-[1.45] tracking-[-0.01em] group-hover:underline">{p.name}</span>
      <span className="text-[13px] text-muted">{meta.join(" · ")}</span>
      <span className="text-[13px]">
        {stage}
        {!p.pending && p.result_date && <span className="tnum text-muted"> · {formatDot(p.result_date)}</span>}
      </span>
    </>
  );
  return (
    <li className="border-b border-border">
      {p.source_url ? (
        <a
          href={p.source_url}
          target="_blank"
          rel="noreferrer"
          className="group flex flex-col gap-1.5 px-4 py-3.5 hover:bg-sunken/60"
          aria-label={`${p.name} — 의안정보시스템에서 보기`}
        >
          {body}
        </a>
      ) : (
        <div className="flex flex-col gap-1.5 px-4 py-3.5">{body}</div>
      )}
    </li>
  );
}

function OpenNotice() {
  return (
    <div className="flex flex-col gap-3 px-4 py-6">
      <p className="text-[15px] leading-[1.65]">
        지금 동의를 모으고 있는 국민동의청원은 국회가 공개 API로 제공하지 않아서 여기서 바로 보여 드릴 수 없어요. 국회
        국민동의청원 사이트에서 확인하고 동의할 수 있어요.
      </p>
      <p className="text-[14px] leading-[1.6] text-muted">
        30일 안에 5만 명이 동의한 청원은 국회에 접수되고, 그때부터 이 화면의 &lsquo;심사 중&rsquo;에 나와요.
      </p>
      <a
        href={PETITION_SITE}
        target="_blank"
        rel="noreferrer"
        className="inline-flex h-12 items-center justify-center gap-1.5 rounded-full bg-text text-[15px] font-bold text-bg hover:opacity-90"
      >
        국민동의청원 사이트 열기
        <ExternalLink className="h-4 w-4" strokeWidth={2} />
      </a>
    </div>
  );
}
