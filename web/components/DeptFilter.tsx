"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

import type { DeptOut } from "@/lib/types";

/** 부처별 필터. 검색이 없는 대신 탐색 동선을 제공한다. */
export function DeptFilter({
  depts,
  selected,
  showTitle = true,
}: {
  depts: DeptOut[];
  selected?: string;
  showTitle?: boolean;
}) {
  const pathname = usePathname();
  const params = useSearchParams();

  function href(code: string | null) {
    const next = new URLSearchParams(params);
    if (code) next.set("dept", code);
    else next.delete("dept");
    return `${pathname}?${next}`;
  }

  return (
    <nav aria-label="소관부처">
      {showTitle && <h2 className="text-caption text-muted">부처별</h2>}
      <ul className="mt-2 space-y-0.5">
        <li>
          <Link href={href(null)} className={linkClass(!selected)}>
            전체
          </Link>
        </li>
        {depts.map((dept) => (
          <li key={dept.dept_code ?? dept.dept_name}>
            <Link
              href={href(dept.dept_code)}
              className={linkClass(selected === dept.dept_code)}
            >
              <span className="truncate">{dept.dept_name ?? "미상"}</span>
              <span className="tnum ml-auto text-micro text-muted">{dept.count}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function linkClass(active: boolean): string {
  return `flex min-h-[36px] items-center gap-2 rounded-lg px-2 text-caption ${
    active ? "bg-brand-soft font-bold text-text" : "text-muted hover:bg-sunken hover:text-text"
  }`;
}
