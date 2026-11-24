import type { Metadata } from "next";

import { SITE_URL } from "@/lib/site";

export const SITE_DESCRIPTION =
  "오늘부터 시행되는 법령과 새로 발의된 법안을 쉬운 말로 정리합니다. 개정 전후 비교와 국가법령정보센터 원문까지 한 번에 확인하세요.";

/** 화면마다 다른 제목 · 설명 · 대표 주소. `path` 는 검색엔진에 남길 주소(쿼리는 내용이 달라질 때만). */
export function pageMeta({
  title,
  description,
  path,
  index = true,
}: {
  title: Metadata["title"];
  description: string;
  path: string;
  index?: boolean;
}): Metadata {
  return {
    title,
    description,
    alternates: { canonical: path },
    ...(index ? {} : { robots: { index: false } }),
  };
}

/** 검색 결과의 경로 표시용 구조화 데이터. 마지막 항목이 지금 화면. */
export function breadcrumb(items: { name: string; path: string }[]): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: item.name,
      item: `${SITE_URL}${item.path}`,
    })),
  };
}

/** 사이트 자체 — 홈에 한 번만. */
export function siteGraph(): Record<string, unknown> {
  const org = `${SITE_URL}/#organization`;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "@id": org,
        name: "오늘의 법",
        url: `${SITE_URL}/`,
        logo: `${SITE_URL}/images/logo-light.png`,
      },
      {
        "@type": "WebSite",
        "@id": `${SITE_URL}/#website`,
        name: "오늘의 법",
        url: `${SITE_URL}/`,
        description: SITE_DESCRIPTION,
        inLanguage: "ko-KR",
        publisher: { "@id": org },
      },
    ],
  };
}
