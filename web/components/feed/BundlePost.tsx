import { ChevronDown, Layers } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { LawBundle } from "@/lib/types";

const DESCRIPTION: Record<string, string> = {
  other_amendment:
    "다른 법이 바뀌면서 이름·인용 조문 등을 함께 맞춘 개정입니다. 내용이 실질적으로 바뀌는 경우는 드뭅니다.",
  organization: "정부 조직·정원을 정한 직제 규정의 개정입니다.",
};

/** 정비성 개정 묶음 — 하루 수백 건이 몰리는 날 피드가 묻히지 않게 게시물 하나로. */
export function BundlePost({ bundle }: { bundle: LawBundle }) {
  const preview = bundle.items.slice(0, 3).map((i) => i.fact.official_name);

  return (
    <article className="border-b border-border px-4 py-4">
      <div className="flex gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-sunken text-muted">
          <Layers className="h-5 w-5" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-caption font-bold">묶음</p>
          <h3 className="mt-0.5 text-[1.0625rem] font-bold leading-snug">{bundle.title}</h3>
          <p className="mt-1 text-body text-muted">{DESCRIPTION[bundle.kind]}</p>
          <p className="mt-2 line-clamp-2 text-caption text-muted">
            {preview.join(" · ")}
            {bundle.items.length > 3 && ` 외 ${bundle.items.length - 3}건`}
          </p>

          <Collapsible className="mt-1">
            <CollapsibleTrigger className="group flex min-h-[36px] items-center gap-1 text-caption font-semibold text-point hover:underline">
              전체 목록 보기
              <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" />
            </CollapsibleTrigger>
            <CollapsibleContent>
              <ul className="mt-1 max-h-96 space-y-0.5 overflow-y-auto rounded-xl border border-border p-1.5">
                {bundle.items.map((item) => (
                  <li key={item.fact.law_id}>
                    <Link
                      href={`/law/${item.fact.law_id}`}
                      className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-body hover:bg-sunken"
                    >
                      <Badge variant="secondary" className="shrink-0 rounded-md px-1.5 py-0 text-[11px]">
                        {item.fact.law_type}
                      </Badge>
                      <span className="min-w-0 truncate">{item.fact.official_name}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </CollapsibleContent>
          </Collapsible>
        </div>
      </div>
    </article>
  );
}
