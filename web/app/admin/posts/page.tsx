import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { AdminPosts } from "@/components/AdminPosts";

export const metadata = { title: "게시 관리", robots: { index: false, follow: false } };

/** 관리자 게시 관리 — 내용은 관리자로 로그인한 브라우저에서만 그린다 (AdminPosts 클라이언트). */
export default function AdminPostsPage() {
  return (
    <Columns>
      <PageHeader title="게시 관리" subtitle="시행분을 보고 채널별로 골라 올립니다" backHref="/me" />
      <AdminPosts />
    </Columns>
  );
}
