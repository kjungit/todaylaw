import { notFound } from "next/navigation";

import { CardMaker } from "@/components/CardMaker";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { apiOrNull } from "@/lib/api";
import { cardKinds } from "@/lib/cards";
import { cardImagePath, imageFileName } from "@/lib/share-paths";
import type { BillDetail } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "카드뉴스 만들기", robots: { index: false } };

/** 의안 카드뉴스 만들기 — 법령(/law/[id]/card)과 같은 화면, 장 수만 3장(표지 · 해설 · 정리), 본회의 표결을 마쳤으면 표결까지 4장. */
export default async function BillCardPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const bill = await apiOrNull<BillDetail>(`/api/items/bill/${id}`);
  if (!bill) notFound();
  const { fact } = bill;
  const title = bill.ai?.easy_name ?? fact.official_name;

  return (
    <Columns>
      <PageHeader title="카드뉴스 만들기" backHref={`/bill/${fact.bill_id}`} close />
      <div className="flex min-h-[calc(100dvh-52px)] flex-col gap-[18px] px-4 pt-4">
        <div className="flex flex-col gap-0.5">
          <span className="text-[13px] text-muted">{[fact.official_name, fact.committee].filter(Boolean).join(" · ")}</span>
          <span className="text-[18px] font-bold tracking-[-0.02em]">{title}</span>
        </div>
        <CardMaker
          cards={cardKinds("bill", !!bill.vote).map((n) => cardImagePath("bill", fact.bill_id, n))}
          summary={cardImagePath("bill", fact.bill_id, "summary")}
          fileBase={imageFileName(fact.official_name, fact.propose_date).replace(/\.png$/, "")}
          title={title}
        />
      </div>
    </Columns>
  );
}
