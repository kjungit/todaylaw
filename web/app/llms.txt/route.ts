import { SITE_DESCRIPTION } from "@/lib/seo";
import { SITE_URL } from "@/lib/site";

export const revalidate = 86400;

/**
 * llms.txt (https://llmstxt.org) — AI 가 사이트를 읽을 때 쓰는 안내문.
 * 무엇을 다루는지, 어디에 무엇이 있는지, 출처와 AI 해설의 한계를 짧게 적는다.
 */
export function GET() {
  const url = (path: string) => `${SITE_URL}${path}`;
  const body = `# 오늘의 법

> ${SITE_DESCRIPTION}

대한민국에서 오늘 시행되는 법령과 국회에 새로 발의된 법안을 매일 오전 6시경 공공데이터로 모아, 쉬운 이름과 한 줄 요약을 붙여 보여 줍니다.

- 법령 원문 · 시행일 · 개정 전후 비교: 국가법령정보센터(법제처)
- 발의 법안 · 발의자 · 진행 경과 · 입법예고 · 본회의 표결 · 청원: 열린국회정보(국회사무처)
- 쉬운 이름 · 요약 · 살펴볼 점은 AI 가 원문을 바탕으로 쓴 참고 자료이며 법적 효력이 없습니다. 인용할 때는 각 화면의 원문 링크를 함께 확인해 주세요.
- 시행일 · 공포일 · 처리 상태 같은 사실 정보는 원본 데이터 그대로이며 AI 가 만들지 않습니다.
- 본회의 표결(정당별 · 의원별)은 국회 전자투표 기록 그대로이며, 이 서비스가 평가 · 순위를 붙이지 않습니다.

## 주요 화면

- [오늘 시행 법령](${url("/")}): 오늘 시행되는 법령과 최근 발의 법안
- [발의 법안](${url("/bills")}): 날짜별 발의 법안
- [입법예고](${url("/bills?period=notice")}): 국회가 지금 국민 의견을 받는 법안과 마감일
- [통과 법안](${url("/bills?period=passed")}): 본회의를 통과한 법안과 표결 결과(찬성 · 반대 · 기권 · 불참)
- [청원](${url("/petitions")}): 국회에 접수된 국민동의청원 · 의원소개청원 (동의 수 · 소관 위원회 · 처리 결과)
- [시행 달력](${url("/calendar")}): 날짜별 시행 법령 수
- [부처별](${url("/dept")}): 소관 부처별 시행 법령
- [검색](${url("/search")}): 법령명 · 약칭 · 쉬운 이름 · 의안명 · 내용 키워드

## 주소 규칙

- 법령 상세: ${url("/law/{법령ID}")} (법제처 법령ID)
- 법안 상세: ${url("/bill/{의안ID}")} (국회 의안ID)
- 날짜별 시행 법령: ${url("/date/{YYYY-MM-DD}")}
- 부처별: ${url("/dept/{부처코드}")}

## 더 보기

- [소개 · 면책](${url("/about")}): 데이터 출처, AI 해설 안내, 운영 원칙
- [사이트맵](${url("/sitemap.xml")})
- [RSS](${url("/rss.xml")}): 최근 2주 시행 법령 · 발의 법안
`;
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
