/**
 * 정당색 — 발의 게시물의 아바타 테두리와 정당 칩에만 쓴다 (피드 시안에서 허용).
 * 이름이 바뀌거나 새 정당이 생기면 여기만 늘린다. 모르는 정당·무소속은 회색.
 */
const PARTY_COLORS: Record<string, string> = {
  더불어민주당: "#152484",
  국민의힘: "#E61E2B",
  조국혁신당: "#0073CF",
  개혁신당: "#FF7210",
  진보당: "#D6001C",
  기본소득당: "#00D2C3",
  사회민주당: "#F58400",
};

const NEUTRAL = "#8A8A8A";

export function partyColor(party: string | null | undefined): string {
  if (!party) return NEUTRAL;
  return PARTY_COLORS[party.replace(/\s/g, "")] ?? NEUTRAL;
}
