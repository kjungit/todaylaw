import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { Contact, List, P, PolicyMeta, Section, Table } from "@/components/PolicyDoc";
import { INACTIVE_DAYS, OPERATOR } from "@/lib/policy";

export const metadata = { title: "개인정보 처리방침" };

/** 개인정보 처리방침. 항목 구성은 개인정보보호위원회 작성지침, 내용 근거는 docs/10_정책.md 4절. */
export default function PrivacyPage() {
  return (
    <Columns>
      <PageHeader title="개인정보 처리방침" backHref="/about" />
      <PolicyMeta />

      <Section title="1. 처리 목적">
        <P>
          {OPERATOR}(이하 &lsquo;서비스&rsquo;)는 아래 목적에만 개인정보를 처리합니다. 법령 조회는 로그인 없이 모두 쓸 수
          있으며, 이때는 회원 정보를 받지 않습니다.
        </P>
        <List items={["회원 식별과 로그인 유지", "좋아요·싫어요 1인 1표 집계", "관심 키워드 알림 발송 (신청한 경우만)"]} />
      </Section>

      <Section title="2. 처리 항목">
        <Table
          head={["구분", "항목", "수집 방법"]}
          rows={[
            ["필수", "소셜 계정 고유번호(카카오·네이버·구글), 가입·마지막 로그인 시각", "소셜 로그인"],
            ["선택", "관심 키워드, 알림 수신 정보(브라우저 푸시 구독 주소)", "알림을 켤 때 직접 입력"],
            ["자동", "접속 기록(IP 주소, 브라우저 정보), 오류 기록, 서비스 이용 기록(방문 화면·체류 시간)", "서비스 이용 중 자동 생성"],
          ]}
        />
        <P>이름, 이메일, 전화번호, 성별, 연령대, 프로필 사진은 받지 않습니다.</P>
        <P>
          로그인 전에 누른 좋아요·싫어요는 이 브라우저에 만든 임의 번호로 집계됩니다. 이 번호는 누구인지 알 수 있는 정보와
          연결되지 않습니다.
        </P>
      </Section>

      <Section title="3. 보유 기간과 파기">
        <List
          items={[
            "탈퇴하면 계정과 반응 기록을 지체 없이 삭제하고, 좋아요·싫어요 수를 다시 집계합니다.",
            `마지막 로그인 후 ${INACTIVE_DAYS / 365}년이 지나면 계정을 파기합니다. 알림을 켜 둔 경우 30일 전에 미리 알립니다.`,
            "접속·오류 기록은 장애 대응을 위해 최대 90일 보관 후 삭제합니다.",
            "전자 파일은 복구할 수 없는 방법으로 삭제합니다. 종이 문서는 만들지 않습니다.",
          ]}
        />
      </Section>

      <Section title="4. 제3자 제공">
        <P>개인정보를 제3자에게 제공하지 않습니다. 법령에 특별한 규정이 있는 경우만 예외입니다.</P>
      </Section>

      <Section title="5. 처리 위탁">
        <P>서비스 운영을 위해 아래 업체에 처리를 맡깁니다. 데이터는 가능한 한 서울 리전에 둡니다.</P>
        <Table
          head={["업체", "맡기는 일"]}
          rows={[
            ["Supabase", "데이터베이스 보관"],
            ["Google Cloud", "API 서버·수집 작업 실행"],
            ["Vercel", "웹 화면 제공"],
            ["Sentry", "오류 기록 수집"],
            ["Google LLC (Google Analytics)", "서비스 이용 통계 분석"],
          ]}
        />
        <P>
          Google Analytics 의 이용 통계는 Google LLC(미국)가 처리합니다(수집 항목: 접속 기록·이용 기록, 보유 기간: 14개월). 그 밖에 국외 리전을 쓰는 업체가 생기면 이 표에 추가하고 시행 전에 알립니다.
        </P>
        <P>
          AI 해설을 만들 때 AI 업체에는 법령·법안 원문만 보냅니다. 회원 정보는 보내지 않습니다.
        </P>
      </Section>

      <Section title="6. 이용자의 권리">
        <P>
          언제든 개인정보 열람·정정·삭제·처리정지를 요청할 수 있습니다. 탈퇴는 설정에서 바로 할 수 있고, 그 밖의 요청은{" "}
          <Contact />로 보내 주시면 10일 이내에 처리합니다.
        </P>
      </Section>

      <Section title="7. 만 14세 미만">
        <P>만 14세 미만은 회원으로 가입할 수 없습니다. 로그인 없이 조회하는 것은 누구나 가능합니다.</P>
      </Section>

      <Section title="8. 자동 수집 장치">
        <List
          items={[
            "쿠키: 로그인 유지와 이용 통계(Google Analytics)에 씁니다. 광고용 쿠키는 쓰지 않습니다.",
            "Google Analytics: 방문 화면·체류 시간 같은 이용 통계를 수집합니다. 익명 통계 목적이며, 브라우저의 추적 차단 기능이나 쿠키 삭제로 거부할 수 있습니다.",
            "브라우저 저장소(localStorage): 화면 테마, 관심 키워드, 로그인 전 반응용 임의 번호를 이 기기에만 저장합니다.",
            "브라우저 설정에서 쿠키와 사이트 데이터를 지우면 거부할 수 있습니다. 이 경우 로그인 유지가 되지 않습니다.",
          ]}
        />
      </Section>

      <Section title="9. 안전성 확보 조치">
        <List
          items={[
            "모든 통신은 HTTPS 로 암호화합니다.",
            "데이터베이스 접근 권한은 운영자에게만 주고, 비밀번호·인증키는 코드와 분리해 보관합니다.",
            "비밀번호는 받지 않습니다. 로그인은 소셜 계정으로만 합니다.",
          ]}
        />
      </Section>

      <Section title="10. 개인정보 보호책임자">
        <P>
          {OPERATOR} · <Contact />
        </P>
      </Section>

      <Section title="11. 권익침해 구제">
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
