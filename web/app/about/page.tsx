import Link from "next/link";

import { KeywordPromo } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { JsonLd } from "@/components/JsonLd";
import { aboutPage, pageMeta } from "@/lib/seo";

export const metadata = pageMeta({
  title: "소개 · 면책",
  description: "오늘의 법은 매일 시행되는 법령과 발의 법안을 공공데이터로 모아 AI로 쉽게 풀어 주는 서비스입니다. 출처와 면책 안내를 확인하세요.",
  path: "/about",
});

const CONTACT = process.env.NEXT_PUBLIC_CONTACT_EMAIL;

/** 소개 · 면책 (About / DeskAbout). */
export default function AboutPage() {
  return (
    <Columns aside={<KeywordPromo />}>
      <PageHeader title="소개 · 면책" backHref="/" />
      <JsonLd data={aboutPage()} />

      <section className="flex flex-col gap-2.5 border-b border-border px-4 pb-5 pt-6">
        <span className="flex items-center gap-2 text-[22px] font-bold tracking-[-0.02em]">
          <span className="h-3 w-3 rounded-full bg-point" aria-hidden />
          오늘의 법
        </span>
        <p className="text-[15px] leading-[1.65]">
          오늘부터 바뀌는 법을 쉬운 말로 알려드려요. 매일 아침 시행되는 법령과 새로 발의된 법안을 정리합니다.
        </p>
        <span className="text-[13px] text-muted">매일 오전 6시경 업데이트</span>
      </section>

      <Block title="데이터 출처">
        <div className="flex flex-col rounded-xl border border-border">
          <div className="flex flex-col gap-0.5 border-b border-border px-3.5 py-3">
            <span className="text-[14px] font-bold">국가법령정보센터 (법제처)</span>
            <span className="text-[13px] text-muted">법령 본문, 시행일, 신구법 비교, 개정 이력</span>
          </div>
          <div className="flex flex-col gap-0.5 px-3.5 py-3">
            <span className="text-[14px] font-bold">열린국회정보 (국회사무처)</span>
            <span className="text-[13px] text-muted">발의 법안, 발의자, 진행 경과, 본회의 표결, 청원</span>
          </div>
        </div>
        <Body>공공데이터는 각 기관의 이용 조건에 따라 출처를 밝혀 사용합니다.</Body>
      </Block>

      <Block title="AI 해설 안내">
        <Body>
          쉬운 이름과 해설은 AI가 원문을 바탕으로 작성한 참고 자료이며 법적 효력이 없습니다. 내용이 부정확할 수 있으니
          중요한 판단은 반드시 법령 원문이나 전문가를 통해 확인해 주세요.
        </Body>
      </Block>

      <Block title="신구법 비교 안내">
        <Body>
          비교표는 법제처 신구법 비교 자료를 바탕으로 자동 생성되며, 일부 조문이 생략되거나 요약될 수 있습니다. 정확한
          내용은 원문을 확인해 주세요.
        </Body>
      </Block>

      <Block title="문의" id="contact">
        {CONTACT ? (
          <a href={`mailto:${CONTACT}`} className="text-[14px] font-bold text-point">
            {CONTACT}
          </a>
        ) : (
          <span className="text-[14px] font-bold text-muted">문의 메일 주소 준비 중</span>
        )}
        <Body>잘못된 정보를 발견하면 알려주세요. 확인 후 바로 고치겠습니다.</Body>
      </Block>

      <Block title="운영 원칙" id="principles">
        <Body>
          목록은 날짜와 법령 위계로만 정렬합니다. 좋아요·싫어요 수로 순서를 바꾸거나 순위를 만들지 않습니다. &lsquo;많이
          보는 법&rsquo;은 누가 봤는지와 무관한 조회수만으로 정합니다. AI 해설은 정당이나 찬반을 평가하지 않습니다.
        </Body>
        <Body>
          본회의 표결은 국회 전자투표 기록 그대로 보여 줍니다. 의원이나 정당에 점수 · 순위 · 평가를 붙이지 않고, AI가 표결을
          해석하지 않습니다. 정당은 표결 당시 소속입니다.
        </Body>
        <Body>
          텔레그램 채널에서 따로 소개하는 법령은 생활에 영향이 큰 시행 법령을 기준으로 고릅니다. 잘못된 정보는 문의 메일로
          알려주시면 원본과 대조해 영업일 3일 안에 고칩니다.
        </Body>
      </Block>

      <Block title="약관 · 개인정보" id="terms">
        <Body>
          조회는 로그인 없이 누구나 할 수 있습니다. 카카오·구글로 로그인하면 계정 고유번호와 닉네임만 받고, 이름·이메일·연락처는
          받지 않습니다. 테마와 관심 키워드는 이 브라우저에만 저장되며, 탈퇴는 마이페이지에서 바로 할 수 있습니다.
        </Body>
        <span id="privacy" className="flex scroll-mt-14 gap-4 text-[14px] font-bold">
          <Link href="/terms" className="text-point underline-offset-2 hover:underline">
            이용약관
          </Link>
          <Link href="/privacy" className="text-point underline-offset-2 hover:underline">
            개인정보 처리방침
          </Link>
        </span>
      </Block>

      <SiteFooter />
    </Columns>
  );
}

function Block({ title, id, children }: { title: string; id?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="flex scroll-mt-14 flex-col gap-2 border-b border-border px-4 py-5">
      <h2 className="text-[16px] font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Body({ children }: { children: React.ReactNode }) {
  return <p className="text-[14px] leading-[1.65] text-muted">{children}</p>;
}
