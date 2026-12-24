/**
 * API 응답 타입.
 *
 * `pnpm gen:api` 로 FastAPI 의 OpenAPI 스키마에서 `types/api.d.ts` 를 생성한다.
 * 여기서는 그 생성물에서 쓰기 편한 별칭만 뽑아 쓴다 — 손으로 타입을 다시 짜지 않는다.
 */
import type { components } from "@/types/api";

type S = components["schemas"];

export type LawFact = S["LawFact"];
export type BillFact = S["BillFact"];
export type AIFields = S["AIFields"];
export type DiffRow = S["DiffRow"];
export type LawHistoryEntry = S["LawHistoryEntry"];
export type LawDay = S["LawDay"];
export type Shortcut = S["Shortcut"];
export type ParentRef = S["ParentRef"];
export type RelatedLaw = S["RelatedLaw"];
export type ProposerOut = S["ProposerOut"];
export type BillTimelineEntry = S["BillTimelineEntry"];
export type LawItem = S["LawItem"];
export type BillItem = S["BillItem"];
export type LawDetail = S["LawDetail"];
export type BillDetail = S["BillDetail"];
export type DateGroup = S["DateGroup"];
export type CalendarOut = S["CalendarOut"];
export type CalendarDay = S["CalendarDay"];
export type DeptOut = S["DeptOut"];
export type DeptSummary = S["DeptSummary"];
export type SearchOut = S["SearchOut"];
export type BillCounts = S["BillCounts"];
export type TargetLaw = S["TargetLaw"];
export type DeptLaw = S["DeptLaw"];
export type ReactionOut = S["ReactionOut"];
export type MyReactionOut = S["MyReactionOut"];
export type PopularOut = S["PopularOut"];
export type PopularItem = S["PopularItem"];
export type SyncHealth = S["SyncHealth"];
export type BillStatus = S["BillStatus"];
export type LawPostData = S["LawPost"];
export type LawBundle = S["LawBundle"];
export type ChangeInfo = S["ChangeInfo"];
export type BillLead = S["BillLead"];
export type UpcomingDay = S["UpcomingDay"];
export type SitemapOut = S["SitemapOut"];
export type VoteTally = S["VoteTally"];
export type BillVoteOut = S["BillVoteOut"];
export type PartyVote = S["PartyVote"];
export type MemberVote = S["MemberVote"];
export type PassedOut = S["PassedOut"];
export type NoticesOut = S["NoticesOut"];
export type PetitionOut = S["PetitionOut"];
export type PetitionList = S["PetitionList"];
export type MeOut = S["MeOut"];
export type AdminPostsOut = S["AdminPostsOut"];
export type AdminPostItem = S["AdminPostItem"];
export type AdminPublishOut = S["PublishOut"];
export type AdminOverview = S["OverviewOut"];
export type AdminRun = S["RunOut"];
export type AdminHistoryItem = S["HistoryItem"];
export type AdminSocialStatus = S["SocialStatus"];
export type AdminSetting = S["SettingOut"];

export type AnyItem = LawItem | BillItem;

export function isLawItem(item: AnyItem): item is LawItem {
  return item.type === "law";
}

export function itemId(item: AnyItem): string {
  return isLawItem(item) ? item.fact.law_id : item.fact.bill_id;
}

export function itemHref(item: AnyItem): string {
  return isLawItem(item) ? `/law/${item.fact.law_id}` : `/bill/${item.fact.bill_id}`;
}

/** 표시 제목: AI 쉬운 이름이 있으면 그것, 없으면 정식명칭. */
export function displayTitle(item: AnyItem): string {
  return item.ai?.easy_name ?? item.fact.official_name;
}
