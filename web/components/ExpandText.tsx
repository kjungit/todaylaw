"use client";

import { ChevronDown } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";

/** 긴 원문 — 처음엔 6줄만, [전체 읽기]로 펼친다. */
export function ExpandText({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > 280;
  return (
    <div>
      <p className={cn("whitespace-pre-line text-[15px] leading-[1.7]", long && !open && "line-clamp-6")}>{text}</p>
      {long && (
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="mt-1 inline-flex h-9 items-center gap-1 text-[13px] font-semibold text-point"
        >
          {open ? "접기" : "전체 읽기"}
          <ChevronDown className={cn("h-4 w-4 transition-transform", open && "rotate-180")} />
        </button>
      )}
    </div>
  );
}
