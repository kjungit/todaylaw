/**
 * 게시물 아바타 — 정부 로고 대신 이니셜 원형.
 * 부처: "법무부" → "법", "국토교통부" → "국토". 색은 이름 해시로 고정(같은 부처는 늘 같은 색).
 */
const PALETTE = [
  "#2563EB", "#16A34A", "#DC2626", "#9333EA", "#EA580C",
  "#0891B2", "#CA8A04", "#DB2777", "#4F46E5", "#65A30D",
];

export function initials(name: string | null | undefined): string {
  if (!name) return "법";
  const first = name.split(",")[0].trim();
  const core = first.replace(/(부|처|청|위원회|원|실)$/, "");
  return core.length <= 2 ? core || first.slice(0, 1) : core.slice(0, 2);
}

export function hashColor(name: string | null | undefined): string {
  const key = (name ?? "").split(",")[0];
  let h = 0;
  for (const ch of key) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

/** "과학기술정보통신부,법무부" → "과학기술정보통신부 외 1" */
export function shortDept(name: string | null | undefined): string {
  if (!name) return "소관부처 미상";
  const parts = name.split(",").map((p) => p.trim());
  return parts.length > 1 ? `${parts[0]} 외 ${parts.length - 1}` : parts[0];
}
