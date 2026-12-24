import type { MetadataRoute } from "next";

import { apiSafe } from "@/lib/api";
import { todayIso } from "@/lib/format";
import { SITE_URL } from "@/lib/site";
import type { SitemapOut } from "@/lib/types";

export const revalidate = 3600;

/**
 * 검색엔진용 목록 — 지난 1년과 앞으로 석 달의 법령·날짜, 지난 1년의 발의 법안, 부처.
 * 주소 재료만 주는 `/api/sitemap` 을 쓴다 (목록 API 로 항목 전체를 받으면 MB 단위였다).
 * 법령은 law_id 당 한 줄 — 기간 안 버전이 여럿이어도 주소가 겹치지 않는다.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const data = await apiSafe<SitemapOut>(`/api/sitemap`, { laws: [], dates: [], bills: [], depts: [] });
  const url = (path: string) => `${SITE_URL}${path}`;
  const today = todayIso();
  // 시행일이 아직 오지 않은 건 수정일로 쓸 수 없다(미래 날짜) — 비워 둔다
  const past = (day: string) => (day <= today ? { lastModified: day } : {});

  return [
    { url: url("/"), changeFrequency: "daily", priority: 1 },
    { url: url("/bills"), changeFrequency: "daily", priority: 0.8 },
    { url: url("/bills?period=notice"), changeFrequency: "daily", priority: 0.7 },
    { url: url("/bills?period=passed"), changeFrequency: "daily", priority: 0.7 },
    { url: url("/petitions"), changeFrequency: "daily", priority: 0.6 },
    { url: url("/petitions?tab=done"), changeFrequency: "daily", priority: 0.5 },
    { url: url("/calendar"), changeFrequency: "daily", priority: 0.7 },
    { url: url("/dept"), changeFrequency: "weekly", priority: 0.6 },
    { url: url("/about"), changeFrequency: "monthly", priority: 0.3 },
    { url: url("/terms"), changeFrequency: "yearly", priority: 0.1 },
    { url: url("/privacy"), changeFrequency: "yearly", priority: 0.1 },
    ...data.dates.map((d) => ({ url: url(`/date/${d}`), ...past(d), priority: 0.6 })),
    ...data.laws.map((l) => ({ url: url(`/law/${l.law_id}`), ...past(l.effective_date), priority: 0.7 })),
    ...data.bills.map((b) => ({ url: url(`/bill/${b.bill_id}`), ...past(b.propose_date), priority: 0.5 })),
    ...data.depts.map((d) => ({ url: url(`/dept/${d}`), changeFrequency: "weekly" as const, priority: 0.4 })),
  ];
}
