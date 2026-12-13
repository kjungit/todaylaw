import { apiSafe } from "@/lib/api";
import { todayIso } from "@/lib/format";
import { billEntry, lawEntry, pickEntries, renderRss } from "@/lib/rss";
import { SITE_DESCRIPTION } from "@/lib/seo";
import type { BillItem, LawItem } from "@/lib/types";

export const revalidate = 3600;

/** 피드에 담는 기간. 검색엔진(네이버 서치어드바이저 등)은 새 글만 가져가면 된다. */
const DAYS = 14;

function daysAgo(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

/**
 * RSS — 최근 2주에 시행된 법령과 발의된 법안. 시행 예정(미래 날짜)은 넣지 않는다.
 * 검색엔진에 새 주소를 빨리 알리는 용도라 본문 대신 쉬운 이름 · 한 줄 요약만 싣는다.
 */
export async function GET() {
  const today = todayIso();
  const from = daysAgo(today, DAYS);
  const [laws, bills] = await Promise.all([
    apiSafe<LawItem[]>(`/api/laws/effective?from=${from}&to=${today}`, []),
    apiSafe<BillItem[]>(`/api/bills?from=${from}&to=${today}`, []),
  ]);
  const xml = renderRss({
    title: "오늘의 법",
    description: SITE_DESCRIPTION,
    entries: pickEntries([...laws.map(lawEntry), ...bills.map(billEntry)]),
  });
  return new Response(xml, {
    headers: { "Content-Type": "application/rss+xml; charset=utf-8" },
  });
}
