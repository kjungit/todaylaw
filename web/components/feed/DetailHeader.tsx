import { ArrowLeft } from "lucide-react";
import Link from "next/link";

/** 상세 상단 고정 — 뒤로 가기 + 제목 (X 의 게시물 화면처럼). */
export function DetailHeader({ title, backHref }: { title: string; backHref: string }) {
  return (
    <div className="sticky top-0 z-20 flex h-[53px] items-center gap-6 border-b border-border bg-bg/85 px-2 backdrop-blur-md">
      <Link
        href={backHref}
        aria-label="뒤로"
        className="flex h-9 w-9 items-center justify-center rounded-full hover:bg-sunken"
      >
        <ArrowLeft className="h-5 w-5" />
      </Link>
      <p className="text-title font-extrabold">{title}</p>
    </div>
  );
}
