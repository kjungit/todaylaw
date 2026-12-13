import { SITE_URL } from "@/lib/site";
import type { BillItem, LawItem } from "@/lib/types";

export type FeedEntry = {
  title: string;
  link: string;
  description: string;
  /** 시행일(법령) · 발의일(법안) `YYYY-MM-DD` */
  date: string;
  category: string;
};

/** RSS 에 싣는 최대 건수. 시행일이 1일에 몰리는 달은 하루에 수백 건이라 잘라야 한다. */
export const FEED_LIMIT = 100;

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

/** `YYYY-MM-DD` → RFC 822 (한국 시각 자정). */
function rfc822(iso: string): string {
  return new Date(`${iso}T00:00:00+09:00`).toUTCString();
}

export function lawEntry(law: LawItem): FeedEntry {
  const { fact, ai } = law;
  return {
    title: ai?.easy_name ?? fact.official_name,
    link: `${SITE_URL}/law/${fact.law_id}`,
    description: [ai?.one_liner, `${fact.official_name} · ${fact.effective_date} 시행`].filter(Boolean).join(" — "),
    date: fact.effective_date,
    category: "시행 법령",
  };
}

export function billEntry(bill: BillItem): FeedEntry {
  const { fact, ai } = bill;
  return {
    title: ai?.easy_name ?? fact.official_name,
    link: `${SITE_URL}/bill/${fact.bill_id}`,
    description: [ai?.one_liner, `${fact.official_name} · ${fact.propose_date} 발의`].filter(Boolean).join(" — "),
    date: fact.propose_date,
    category: "발의 법안",
  };
}

/** 최신 날짜 먼저 FEED_LIMIT 건. 같은 날 안에서는 API 순서(법령 먼저)를 그대로 둔다. */
export function pickEntries(entries: FeedEntry[]): FeedEntry[] {
  return [...entries].sort((a, b) => b.date.localeCompare(a.date)).slice(0, FEED_LIMIT);
}

export function renderRss({
  title,
  description,
  entries,
}: {
  title: string;
  description: string;
  entries: FeedEntry[];
}): string {
  const items = entries
    .map(
      (e) => `    <item>
      <title>${escapeXml(e.title)}</title>
      <link>${escapeXml(e.link)}</link>
      <guid isPermaLink="true">${escapeXml(e.link)}</guid>
      <description>${escapeXml(e.description)}</description>
      <category>${escapeXml(e.category)}</category>
      <pubDate>${rfc822(e.date)}</pubDate>
    </item>`,
    )
    .join("\n");
  const updated = entries[0]?.date;
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>${escapeXml(title)}</title>
    <link>${SITE_URL}/</link>
    <description>${escapeXml(description)}</description>
    <language>ko-KR</language>
    <atom:link href="${SITE_URL}/rss.xml" rel="self" type="application/rss+xml" />${
      updated ? `\n    <lastBuildDate>${rfc822(updated)}</lastBuildDate>` : ""
    }
${items}
  </channel>
</rss>
`;
}
