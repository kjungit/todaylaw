import type { Metadata } from "next";

import { SITE_URL } from "@/lib/site";

/**
 * 검색엔진 소유 확인 코드 — 공개값이라 저장소에 둔다. 비어 있으면 태그를 넣지 않는다.
 * 구글은 Cloudflare DNS(TXT)로 확인해도 되고, 빙은 구글 서치 콘솔에서 가져오면 코드가 필요 없다.
 */
export const SITE_VERIFICATION = {
  google: "",
  naver: "14fdf4aee65e04867a516d50876549e690338e75",
  bing: "",
};

export function verificationMeta(): Metadata["verification"] {
  const { google, naver, bing } = SITE_VERIFICATION;
  const other: Record<string, string> = {};
  if (naver) other["naver-site-verification"] = naver;
  if (bing) other["msvalidate.01"] = bing;
  return { ...(google ? { google } : {}), ...(Object.keys(other).length ? { other } : {}) };
}

export const SITE_DESCRIPTION =
  "오늘부터 시행되는 법령과 새로 발의된 법안을 쉬운 말로 정리합니다. 개정 전후 비교와 국가법령정보센터 원문까지 한 번에 확인하세요.";

const ORG_ID = `${SITE_URL}/#organization`;

/** 사람들이 검색창에 치는 다른 이름 — 붙여쓰기 · 도메인 · 로고의 영문(oneullaw). */
const ALTERNATE_NAMES = ["오늘의법", "todaylaw", "oneullaw", "todaylaw.site"];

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
  const org = ORG_ID;
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "@id": org,
        name: "오늘의 법",
        alternateName: ALTERNATE_NAMES,
        url: `${SITE_URL}/`,
        logo: `${SITE_URL}/images/logo-light.png`,
      },
      {
        "@type": "WebSite",
        "@id": `${SITE_URL}/#website`,
        name: "오늘의 법",
        alternateName: ALTERNATE_NAMES,
        url: `${SITE_URL}/`,
        description: SITE_DESCRIPTION,
        inLanguage: "ko-KR",
        publisher: { "@id": org },
      },
    ],
  };
}


/** 원본 데이터를 내는 기관. 소개 화면에서 출처로 밝힌다. */
const SOURCES = [
  {
    "@type": "Dataset",
    name: "국가법령정보센터 법령 데이터",
    description: "법령 본문, 시행일, 신구법 비교, 개정 이력",
    url: "https://www.law.go.kr/",
    creator: { "@type": "GovernmentOrganization", name: "법제처" },
  },
  {
    "@type": "Dataset",
    name: "열린국회정보 의안 데이터",
    description: "발의 법안, 발의자, 진행 경과",
    url: "https://open.assembly.go.kr/",
    creator: { "@type": "GovernmentOrganization", name: "국회사무처" },
  },
];

/** 소개 화면 — 누가 운영하고, 무엇을 근거로, AI 해설이 어떤 성격인지. AI 검색이 출처를 판단할 때 읽는다. */
export function aboutPage(): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "AboutPage",
    "@id": `${SITE_URL}/about#page`,
    url: `${SITE_URL}/about`,
    name: "소개 · 면책",
    inLanguage: "ko-KR",
    isPartOf: { "@id": `${SITE_URL}/#website` },
    about: { "@id": ORG_ID },
    publisher: { "@id": ORG_ID },
    isBasedOn: SOURCES,
    description:
      "공공데이터(법제처 · 국회사무처)로 시행 법령과 발의 법안을 모으고, AI 가 원문을 바탕으로 쉬운 이름과 요약을 씁니다. AI 해설은 참고 자료이며 법적 효력이 없습니다.",
  };
}

/** 목록 화면 — 이름 · 주소 · 담긴 항목. */
export function collectionPage({
  name,
  path,
  description,
  items,
}: {
  name: string;
  path: string;
  description: string;
  items: { name: string; path: string }[];
}): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    url: `${SITE_URL}${path}`,
    name,
    description,
    inLanguage: "ko-KR",
    isPartOf: { "@id": `${SITE_URL}/#website` },
    mainEntity: {
      "@type": "ItemList",
      numberOfItems: items.length,
      itemListElement: items.map((item, i) => ({
        "@type": "ListItem",
        position: i + 1,
        name: item.name,
        url: `${SITE_URL}${item.path}`,
      })),
    },
  };
}
