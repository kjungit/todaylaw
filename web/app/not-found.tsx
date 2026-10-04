import Link from "next/link";

/** 404 (NotFound 보드). */
export default function NotFound() {
  return (
    <div className="flex justify-center">
      <main className="flex min-h-dvh w-full max-w-feed flex-col border-border md:border-x">
        <header className="flex h-[52px] items-center justify-center border-b border-border md:hidden">
          <Link href="/" className="text-[17px] font-bold">
            오늘의 법
          </Link>
        </header>
        <div className="flex flex-1 flex-col items-center justify-center gap-2.5 px-8 pb-20 text-center">
          <span className="text-[56px] font-bold leading-none text-border">404</span>
          <h1 className="text-[20px] font-bold">페이지를 찾을 수 없어요</h1>
          <p className="text-[14px] text-muted">
            주소가 바뀌었거나
            <br />더 이상 제공하지 않는 법령일 수 있어요
          </p>
          <div className="mt-3 flex w-full max-w-[260px] flex-col gap-2">
            <Link href="/" className="flex h-12 items-center justify-center rounded-full bg-text text-[15px] font-bold text-bg">
              오늘의 법 보기
            </Link>
            <Link
              href="/calendar"
              className="flex h-12 items-center justify-center rounded-full border border-border text-[15px] font-bold"
            >
              캘린더에서 찾기
            </Link>
          </div>
        </div>
      </main>
      <div className="hidden w-[340px] shrink-0 xl:block" />
    </div>
  );
}
