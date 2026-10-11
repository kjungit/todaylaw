import { partyColor } from "@/lib/party";

/**
 * 대표발의자 정당 칩 — `● 정당명`.
 * 정당색은 점과 옅은 틴트에만 쓰고 글자는 본문색으로 둔다 (남색 · 민트 글자는 대비가 모자라다).
 */
export function PartyBadge({ party }: { party: string }) {
  // 다크에서는 --party-lift 만큼 흰색을 섞는다 (globals.css)
  const color = `color-mix(in srgb, ${partyColor(party)}, white var(--party-lift))`;
  return (
    <span
      className="inline-flex max-w-full shrink-0 items-center gap-1.5 self-start rounded-full border px-2 py-0.5 text-[12px] font-semibold leading-[1.4] text-text"
      style={{
        backgroundColor: `color-mix(in srgb, ${color} 10%, transparent)`,
        borderColor: `color-mix(in srgb, ${color} 35%, transparent)`,
      }}
    >
      <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden />
      <span className="truncate">{party}</span>
    </span>
  );
}
