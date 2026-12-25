import { notFound } from "next/navigation";

import { CardMaker } from "@/components/CardMaker";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { apiOrNull } from "@/lib/api";
import { cardKinds } from "@/lib/cards";
import { isIsoDate } from "@/lib/format";
import { cardImagePath, imageFileName, lawVersion } from "@/lib/share-paths";
import type { LawDetail } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "카드뉴스 만들기", robots: { index: false } };

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ on?: string }> };

/** 카드뉴스 만들기 (CardMaker / DeskCardMaker). `?on=` 은 상세와 같은 버전(그날 시행) — 없으면 현행. */
export default async function CardPage({ params, searchParams }: Props) {
  const { id } = await params;
  const requested = (await searchParams).on;
  const version = requested && isIsoDate(requested) ? `&on=${requested}` : "";
  const law = await apiOrNull<LawDetail>(`/api/items/law/${id}?diff_limit=1${version}`);
  if (!law) notFound();
  const { fact } = law;
  const title = law.ai?.easy_name ?? fact.official_name;
  const on = lawVersion(fact);
  const back = `/law/${fact.law_id}${on ? `?on=${on}` : ""}`;

  return (
    <Columns>
      <PageHeader title="카드뉴스 만들기" backHref={back} close />
      <div className="flex min-h-[calc(100dvh-52px)] flex-col gap-[18px] px-4 pt-4">
        <div className="flex flex-col gap-0.5">
          <span className="text-[13px] text-muted">
            {[fact.official_name, fact.dept_name?.split(",")[0]].filter(Boolean).join(" · ")}
          </span>
          <span className="text-[18px] font-bold tracking-[-0.02em]">{title}</span>
        </div>
        <CardMaker
          cards={cardKinds("law").map((n) => cardImagePath("law", fact.law_id, n, on))}
          summary={cardImagePath("law", fact.law_id, "summary", on)}
          fileBase={imageFileName(fact.official_name, fact.effective_date).replace(/\.png$/, "")}
          title={title}
        />
      </div>
    </Columns>
  );
}
