import type { ShareInfo } from "@/components/ShareSheet";
import type { BillItem, LawItem } from "@/lib/types";

/** 공유 이미지 경로. n: 1~4 = 카드뉴스, summary = 요약 1장 */
export function cardImagePath(type: "law" | "bill", id: string, n: "1" | "2" | "3" | "4" | "summary") {
  return `/api/card?type=${type}&id=${encodeURIComponent(id)}&n=${n}`;
}

/** `오늘의법_자동차관리법_20260921.png` */
export function imageFileName(officialName: string, isoDate: string, suffix = ""): string {
  const safe = officialName.replace(/[\\/:*?"<>|]/g, "").replace(/\s+/g, "");
  return `오늘의법_${safe}_${isoDate.replaceAll("-", "")}${suffix}.png`;
}

export function lawShare(item: LawItem): ShareInfo {
  const { fact } = item;
  return {
    path: `/law/${fact.law_id}`,
    title: item.ai?.easy_name ?? fact.official_name,
    text: item.ai?.one_liner,
    imagePath: cardImagePath("law", fact.law_id, "summary"),
    imageFileName: imageFileName(fact.official_name, fact.effective_date),
    cardPath: `/law/${fact.law_id}/card`,
  };
}

export function billShare(item: BillItem): ShareInfo {
  const { fact } = item;
  return {
    path: `/bill/${fact.bill_id}`,
    title: item.ai?.easy_name ?? fact.official_name,
    text: item.ai?.one_liner,
    imagePath: cardImagePath("bill", fact.bill_id, "summary"),
    imageFileName: imageFileName(fact.official_name, fact.propose_date),
  };
}
