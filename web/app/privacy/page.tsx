import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { Contact, List, P, PolicyMeta, Section, Table } from "@/components/PolicyDoc";
import { OPERATOR, PRIVACY_EFFECTIVE, PRIVACY_HISTORY } from "@/lib/policy";
import { pageMeta } from "@/lib/seo";

export const metadata = pageMeta({
  title: "개인정보 처리방침",
  description: "오늘의 법 개인정보 처리방침입니다.",
  path: "/privacy",
});

/** 개인정보 처리방침. 항목 구성은 개인정보보호위원회 작성지침, 내용 근거는 .docs/10_정책.md 4절. */
export default function PrivacyPage() {
  return (
    <Columns>
      <PageHeader title="개인정보 처리방침" backHref="/about" />
      <PolicyMeta effective={PRIVACY_EFFECTIVE} history={PRIVACY_HISTORY} />

      <Section title="1. 처리 목적">
        <P>
          {OPERATOR}(이하 &lsquo;서비스&rsquo;)는 아래 목적에만 개인정보를 처리합니다. 법령 조회는 로그인 없이 모두 쓸 수
          있으며, 이때는 회원 정보를 받지 않습니다.
        </P>
        <List items={["회원 식별과 로그인 유지", "좋아요·싫어요 1인 1표 집계", "서비스 이용 통계 분석 (화면 개선 목적)"]} />
      </Section>

      <Section title="2. 처리 항목">
        <Table
          head={["구분", "항목", "수집 방법"]}
          rows={[
            ["필수", "소셜 계정 고유번호, 닉네임(카카오·구글에서 제공), 가입·마지막 로그인 시각", "소셜 로그인"],
            ["자동", "접속 기록(IP 주소, 브라우저 정보), 오류 기록, 서비스 이용 기록(방문 화면·체류 시간)", "서비스 이용 중 자동 생성"],
          ]}
        />
        <P>실명, 이메일, 전화번호, 성별, 연령대, 프로필 사진은 받지 않습니다.</P>
        <P>
          관심 키워드는 이 기기의 브라우저에만 저장되고 서버로 보내지 않습니다. 법령·법안 조회수는 누가 봤는지와 연결하지
          않고 날짜별 횟수만 집계합니다.
        </P>
      </Section>

      <Section title="3. 보유 기간과 파기">
        <List
          items={[
            "회원 정보는 탈퇴할 때까지 보관합니다. 탈퇴하면 계정과 반응 기록을 지체 없이 삭제하고, 좋아요·싫어요 수를 다시 집계합니다.",
            "접속·오류 기록은 장애 대응을 위해 최대 90일 보관 후 삭제합니다.",
            "전자 파일은 복구할 수 없는 방법으로 삭제합니다. 종이 문서는 만들지 않습니다.",
          ]}
        />
      </Section>

      <Section title="4. 제3자 제공">
        <P>개인정보를 제3자에게 제공하지 않습니다. 법령에 특별한 규정이 있는 경우만 예외입니다.</P>
      </Section>

      <Section title="5. 처리 위탁">
        <P>서비스 운영을 위해 아래 업체에 처리를 맡깁니다.</P>
        <Table
          head={["업체", "맡기는 일"]}
          rows={[
            ["Google Cloud", "웹 화면·API 서버·수집 작업 실행 (서울 리전)"],
            ["Supabase", "데이터베이스 보관"],
            ["Cloudflare", "도메인 연결, 접속 중계와 보안, 문의 메일 전달"],
            ["Google LLC (Google Analytics)", "서비스 이용 통계 분석"],
          ]}
        />
        <P>
          AI 해설을 만들 때 AI 업체에는 법령·법안 원문만 보냅니다. 회원 정보는 보내지 않습니다.
        </P>
        <P>
          카카오·구글 로그인을 쓰면 해당 업체가 로그인 인증을 처리하고, 서비스는 그 결과로 계정 고유번호와 닉네임만 받습니다.
        </P>
      </Section>

      <Section title="6. 개인정보의 국외 처리">
        <P>
          아래 업체는 국외에서 개인정보를 처리합니다. 서비스를 이용하는 동안 네트워크로 전송됩니다. 거부하려면 서비스
          이용을 멈추거나 회원 탈퇴를 하시면 됩니다. 다만 접속 중계와 데이터베이스는 서비스 제공에 꼭 필요해서, 거부하면
          서비스를 이용할 수 없습니다.
        </P>
        <Table
          head={["받는 자 (연락처)", "국가", "항목", "목적", "보유 기간"]}
          rows={[
            [
              "Supabase (privacy@supabase.com)",
              "일본 (도쿄 리전)",
              "소셜 계정 고유번호, 닉네임, 가입·로그인 시각, 반응 기록",
              "데이터베이스 보관",
              "탈퇴할 때까지",
            ],
            [
              "Cloudflare, Inc. (privacyquestions@cloudflare.com)",
              "접속 위치에서 가까운 거점 (한국에서 접속하면 주로 홍콩)",
              "접속 기록(IP 주소, 브라우저 정보), 문의 메일의 보낸 사람 주소와 내용",
              "접속 중계·보안, 메일 전달",
              "중계 후 서비스가 따로 보관하지 않음 (Cloudflare 정책에 따름)",
            ],
            ["Google LLC (Google Analytics)", "미국", "접속 기록, 이용 기록", "이용 통계 분석", "14개월"],
          ]}
        />
        <P>국외 리전을 쓰는 업체가 바뀌거나 새로 생기면 이 표를 고치고 시행 전에 알립니다.</P>
      </Section>

      <Section title="7. 이용자의 권리">
        <P>
          언제든 개인정보 열람·정정·삭제·처리정지를 요청할 수 있습니다. 탈퇴는 마이페이지에서 바로 할 수 있고, 그 밖의 요청은{" "}
          <Contact />로 보내 주시면 10일 이내에 처리합니다.
        </P>
      </Section>

      <Section title="8. 만 14세 미만">
        <P>만 14세 미만은 회원으로 가입할 수 없습니다. 로그인 없이 조회하는 것은 누구나 가능합니다.</P>
      </Section>

      <Section title="9. 자동 수집 장치">
        <List
          items={[
            "쿠키: 이용 통계(Google Analytics)에만 씁니다. 광고용 쿠키는 쓰지 않습니다.",
            "Google Analytics: 방문 화면·체류 시간 같은 이용 통계를 수집합니다. 익명 통계 목적이며, 브라우저의 추적 차단 기능이나 쿠키 삭제로 거부할 수 있습니다.",
            "브라우저 저장소(localStorage): 로그인 유지용 인증 토큰, 화면 테마, 관심 키워드를 이 기기에만 저장합니다.",
            "브라우저 설정에서 쿠키와 사이트 데이터를 지우면 거부할 수 있습니다. 이 경우 로그인이 풀리고 저장한 관심 키워드가 지워집니다.",
          ]}
        />
      </Section>

      <Section title="10. 안전성 확보 조치">
        <List
          items={[
            "모든 통신은 HTTPS 로 암호화합니다.",
            "데이터베이스 접근 권한은 운영자에게만 주고, 비밀번호·인증키는 코드와 분리해 보관합니다.",
            "비밀번호는 받지 않습니다. 로그인은 소셜 계정으로만 합니다.",
          ]}
        />
      </Section>

      <Section title="11. 개인정보 보호책임자">
        <P>
          {OPERATOR} · <Contact />
        </P>
      </Section>

      <Section title="12. 권익침해 구제">
        <P>개인정보 침해에 대해 아래 기관에 상담·신고할 수 있습니다.</P>
        <List
          items={[
            "개인정보침해신고센터 (privacy.kisa.or.kr / 국번없이 118)",
            "개인정보분쟁조정위원회 (www.kopico.go.kr / 1833-6972)",
            "대검찰청 (www.spo.go.kr / 국번없이 1301)",
            "경찰청 (ecrm.police.go.kr / 국번없이 182)",
          ]}
        />
      </Section>

      <SiteFooter />
    </Columns>
  );
}
