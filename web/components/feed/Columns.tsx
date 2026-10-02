/** 가운데 피드 + 오른쪽 사이드바. 사이드바는 넓은 화면(lg+)에서만. */
export function Columns({ children, aside }: { children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="flex justify-center gap-8">
      <main className="w-full min-w-0 max-w-feed border-border sm:border-x">{children}</main>
      {aside && (
        <aside className="sticky top-0 hidden h-dvh w-[320px] shrink-0 space-y-4 overflow-y-auto py-3 lg:block">
          {aside}
        </aside>
      )}
    </div>
  );
}

export function AsideCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-border p-4">
      <h2 className="text-title font-extrabold">{title}</h2>
      <div className="mt-2">{children}</div>
    </section>
  );
}
