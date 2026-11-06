import type { ShareInfo } from "@/components/ShareSheet";
import type { BillItem, LawItem } from "@/lib/types";

/** 카카오 공유 카드 이미지(800×400). share-image.tsx 의 ogImagePath 는 서버 전용(fs)이라 여기 따로 둔다. */
function kakaoOgPath(type: "law" | "bill", id: string): string {
  return `/api/og?type=${type}&id=${encodeURIComponent(id)}&variant=kakao`;
}

/** 공유 이미지 경로. n: 1~4 = 카드뉴스, summary = 요약 1장 */
export function cardImagePath(type: "law" | "bill", id: string, n: "1" | "2" | "3" | "4" | "summary") {
  return `/api/card?type=${type}&id=${encodeURIComponent(id)}&n=${n}`;
}

/** `오늘의법_자동차관리법_20260921.png` */
export function imageFileName(officialName: string, isoDate: string, suffix = ""): string {
  const safe = officialName.replace(/[\\/:*?"<>|]/g, "").replace(/\s+/g, "");
  return `오늘의법_${safe}_${isoDate.replaceAll("-", "")}${suffix}.png`;
}

/**
 * 법령 상세 주소. 현행이 아닌 버전(지난 시행 · 조항별로 나중에 시행되는 날)은 `?on=` 으로 그 버전을
 * 가리킨다 — 날짜 화면의 카드를 누르면 그날 바뀐 내용이 나와야 한다.
 */
export function lawPath(fact: Pick<LawItem["fact"], "law_id" | "effective_date" | "is_current">): string {
  return fact.is_current ? `/law/${fact.law_id}` : `/law/${fact.law_id}?on=${fact.effective_date}`;
}

export function lawShare(item: LawItem): ShareInfo {
  const { fact } = item;
  return {
    path: lawPath(fact),
    title: item.ai?.easy_name ?? fact.official_name,
    text: item.ai?.one_liner,
    imagePath: cardImagePath("law", fact.law_id, "summary"),
    imageFileName: imageFileName(fact.official_name, fact.effective_date),
    cardPath: `/law/${fact.law_id}/card`,
    ogPath: kakaoOgPath("law", fact.law_id),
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
    ogPath: kakaoOgPath("bill", fact.bill_id),
  };
}
