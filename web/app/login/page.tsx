import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { LoginPanel } from "@/components/LoginPanel";
import { pageMeta } from "@/lib/seo";

export const metadata = pageMeta({
  title: "로그인",
  description: "오늘의 법 로그인",
  path: "/login",
  index: false,
});

/** /login 으로 바로 들어온 경우 — 화면 하나로 보여준다. */
export default function LoginPage() {
  return (
    <Columns>
      <PageHeader title="로그인" backHref="/" close />
      <div className="px-5 py-8 md:px-10">
        <LoginPanel />
      </div>
    </Columns>
  );
}
