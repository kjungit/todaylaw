import type { MetadataRoute } from "next";

import { apiSafe } from "@/lib/api";
import { addDays, todayIso } from "@/lib/format";
import { SITE_URL } from "@/lib/site";
import type { BillItem, DeptSummary, LawItem } from "@/lib/types";

export const revalidate = 3600;

/**
 * 검색엔진용 목록 — 오늘 기준 앞뒤 석 달의 법령·날짜, 이번 달 발의 법안, 부처.
 * API 는 한 번에 92일까지라 법령은 과거·미래로 나눠 받는다.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const today = todayIso();
  const [past, future, bills, depts] = await Promise.all([
    apiSafe<LawItem[]>(`/api/laws/effective?from=${addDays(today, -90)}&to=${addDays(today, -1)}`, []),
    apiSafe<LawItem[]>(`/api/laws/effective?from=${today}&to=${addDays(today, 90)}`, []),
    apiSafe<BillItem[]>(`/api/bills?period=month`, []),
    apiSafe<DeptSummary[]>(`/api/laws/departments/summary`, []),
  ]);
  const laws = [...past, ...future];
  const dates = [...new Set(laws.map((l) => l.fact.effective_date))];
  const url = (path: string) => `${SITE_URL}${path}`;

  return [
    { url: url("/"), changeFrequency: "daily", priority: 1 },
    { url: url("/bills"), changeFrequency: "daily", priority: 0.8 },
    { url: url("/calendar"), changeFrequency: "daily", priority: 0.7 },
    { url: url("/dept"), changeFrequency: "weekly", priority: 0.6 },
    { url: url("/about"), changeFrequency: "monthly", priority: 0.3 },
    { url: url("/terms"), changeFrequency: "yearly", priority: 0.1 },
    { url: url("/privacy"), changeFrequency: "yearly", priority: 0.1 },
    ...dates.map((d) => ({ url: url(`/date/${d}`), lastModified: d, priority: 0.6 })),
    ...laws.map((l) => ({ url: url(`/law/${l.fact.law_id}`), lastModified: l.fact.effective_date, priority: 0.7 })),
    ...bills.map((b) => ({ url: url(`/bill/${b.fact.bill_id}`), lastModified: b.fact.propose_date, priority: 0.5 })),
    ...depts.map((d) => ({ url: url(`/dept/${d.dept_code}`), changeFrequency: "weekly" as const, priority: 0.4 })),
  ];
}
