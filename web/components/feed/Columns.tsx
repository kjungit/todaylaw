import { SiteFooter } from "@/components/feed/SiteFooter";

/**
 * 가운데 컬럼(≤680) + 오른쪽 aside(xl 이상).
 * aside 맨 아래에는 늘 사이트 푸터가 붙는다. 모바일에서는 본문 아래 푸터를 각 화면이 그린다.
 */
export function Columns({ children, aside }: { children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="flex justify-center">
      <main className="min-h-dvh w-full min-w-0 max-w-feed border-border md:border-x">{children}</main>
      <aside className="hidden w-[340px] shrink-0 flex-col gap-4 px-6 pb-8 pt-3 xl:flex">
        {aside}
        <SiteFooter variant="aside" />
      </aside>
    </div>
  );
}

/** aside 위젯 카드 — 테두리 16px 라운드, 제목 18/700. */
export function AsideCard({
  title,
  children,
  footer,
  id,
}: {
  title: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  id?: string;
}) {
  return (
    <section id={id} className="flex flex-col gap-2.5 rounded-2xl border border-border px-4 pb-1.5 pt-3.5">
      <h2 className="text-[18px] font-bold tracking-[-0.02em]">{title}</h2>
      {children}
      {footer}
    </section>
  );
}
