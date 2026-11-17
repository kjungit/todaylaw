import { CONTACT_EMAIL, type PolicyRevision } from "@/lib/policy";

/** 약관 · 처리방침 공통 조각. 화면 문법은 /about 의 Block · Body 와 같다. */

/** 시행일과 이전 시행 이력. 문서마다 값이 다르다 (lib/policy.ts TERMS_* · PRIVACY_*). */
export function PolicyMeta({ effective, history }: { effective: string | null; history: PolicyRevision[] }) {
  return (
    <section className="flex flex-col gap-1 border-b border-border px-4 py-4 text-[13px] text-muted">
      {effective ? (
        <span className="font-semibold text-text">시행일 {effective}</span>
      ) : (
        <span className="font-semibold text-text">초안 · 서비스 정식 공개일부터 시행됩니다</span>
      )}
      {history.map((h) => (
        <span key={h.date}>
          {h.date} {h.note}
        </span>
      ))}
    </section>
  );
}

export function Section({ title, id, children }: { title: string; id?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="flex scroll-mt-14 flex-col gap-2 border-b border-border px-4 py-5">
      <h2 className="text-[16px] font-bold">{title}</h2>
      {children}
    </section>
  );
}

export function P({ children }: { children: React.ReactNode }) {
  return <p className="text-[14px] leading-[1.65] text-muted">{children}</p>;
}

export function List({ items }: { items: React.ReactNode[] }) {
  return (
    <ul className="flex list-disc flex-col gap-1 pl-5 text-[14px] leading-[1.65] text-muted">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

export function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full text-left text-[13px] leading-[1.55]">
        <thead>
          <tr className="border-b border-border">
            {head.map((h) => (
              <th key={h} className="whitespace-nowrap px-3 py-2 font-bold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="text-muted">
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-border last:border-0">
              {row.map((cell, j) => (
                <td key={j} className="px-3 py-2 align-top">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Contact() {
  return CONTACT_EMAIL ? (
    <a href={`mailto:${CONTACT_EMAIL}`} className="font-bold text-point">
      {CONTACT_EMAIL}
    </a>
  ) : (
    <span className="font-bold">문의 메일(준비 중)</span>
  );
}
