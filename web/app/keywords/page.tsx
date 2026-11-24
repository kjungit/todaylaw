import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { KeywordSettings, type Searchable } from "@/components/KeywordSettings";
import { apiSafe } from "@/lib/api";
import { todayIso } from "@/lib/format";
import type { LawDay } from "@/lib/types";
import { pageMeta } from "@/lib/seo";

export const revalidate = 3600;
export const metadata = pageMeta({
  title: "관심 키워드 알림",
  description: "관심 키워드를 정해 두고 바뀌는 법을 놓치지 마세요.",
  path: "/keywords",
  index: false,
});

/** 관심 키워드 알림 (Keywords / DeskKeywords). */
export default async function KeywordsPage() {
  const day = await apiSafe<LawDay | null>(`/api/laws/day?date=${todayIso()}`, null);
  const all = [
    ...(day?.posts ?? []).flatMap((p) => [p.item, ...p.children]),
    ...(day?.bundles ?? []).flatMap((b) => b.items),
  ];
  const items: Searchable[] = all.map((i) => ({
    title: i.ai?.easy_name ?? i.fact.official_name,
    text: [i.fact.official_name, i.ai?.easy_name, i.ai?.one_liner].filter(Boolean).join(" "),
  }));

  return (
    <Columns>
      <PageHeader title="관심 키워드 알림" backHref="/" />
      <KeywordSettings todayItems={items} />
      <SiteFooter />
    </Columns>
  );
}
