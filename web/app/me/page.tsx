import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { MyPage } from "@/components/MyPage";

export const metadata = { title: "마이페이지", robots: { index: false } };

/** 마이페이지 — 내용은 전부 로그인한 브라우저에서만 그린다 (MyPage 클라이언트). */
export default function MePage() {
  return (
    <Columns>
      <PageHeader title="마이페이지" backHref="/" />
      <MyPage />
      <SiteFooter />
    </Columns>
  );
}
