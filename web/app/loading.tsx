/** 로딩 (StateLoading 보드) — 게시물 모양 스켈레톤 3개. */
export default function Loading() {
  return (
    <div className="flex justify-center">
      <main aria-busy="true" className="min-h-dvh w-full max-w-feed border-border md:border-x">
        <div className="h-[52px] border-b border-border" />
        <p className="sr-only">불러오는 중…</p>
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex gap-3 border-b border-border p-4">
            <span className="h-10 w-10 shrink-0 animate-pulse rounded-full bg-avatar" />
            <div className="flex flex-1 flex-col gap-2.5">
              <span className="h-2.5 w-[45%] animate-pulse rounded bg-avatar" />
              <span className="h-4 w-[80%] animate-pulse rounded bg-avatar" />
              <span className="h-3 w-full animate-pulse rounded bg-avatar" />
              <span className="h-3 w-[65%] animate-pulse rounded bg-avatar" />
              <span className="mt-1 flex gap-7">
                <span className="h-2.5 w-9 animate-pulse rounded bg-avatar" />
                <span className="h-2.5 w-9 animate-pulse rounded bg-avatar" />
                <span className="h-2.5 w-9 animate-pulse rounded bg-avatar" />
              </span>
            </div>
          </div>
        ))}
      </main>
      <div className="hidden w-[340px] shrink-0 xl:block" />
    </div>
  );
}
