import { notFound } from "next/navigation";

import { CardMaker } from "@/components/CardMaker";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { apiSafe } from "@/lib/api";
import { cardImagePath, imageFileName } from "@/lib/share-paths";
import type { LawDetail } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "카드뉴스 만들기", robots: { index: false } };

/** 카드뉴스 만들기 (CardMaker / DeskCardMaker). */
export default async function CardPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const law = await apiSafe<LawDetail | null>(`/api/items/law/${id}?diff_limit=1`, null);
  if (!law) notFound();
  const { fact } = law;
  const title = law.ai?.easy_name ?? fact.official_name;

  return (
    <Columns>
      <PageHeader title="카드뉴스 만들기" backHref={`/law/${fact.law_id}`} close />
      <div className="flex min-h-[calc(100dvh-52px)] flex-col gap-[18px] px-4 pt-4">
        <div className="flex flex-col gap-0.5">
          <span className="text-[13px] text-muted">
            {[fact.official_name, fact.dept_name?.split(",")[0]].filter(Boolean).join(" · ")}
          </span>
          <span className="text-[18px] font-bold tracking-[-0.02em]">{title}</span>
        </div>
        <CardMaker
          cards={(["1", "2", "3", "4"] as const).map((n) => cardImagePath("law", fact.law_id, n))}
          summary={cardImagePath("law", fact.law_id, "summary")}
          fileBase={imageFileName(fact.official_name, fact.effective_date).replace(/\.png$/, "")}
          title={title}
        />
      </div>
    </Columns>
  );
}
