import {
  BillsSkeleton,
  CalendarSkeleton,
  CardMakerSkeleton,
  DateSkeleton,
  DeptIndexSkeleton,
  DeptSkeleton,
  DetailSkeleton,
  DiffSkeleton,
  HomeSkeleton,
  SearchSkeleton,
} from "@/components/feed/Skeletons";

/** 주소 → 그 화면 모양의 스켈레톤. 소개 · 약관처럼 미리 만들어 둔 화면은 바로 떠서 없다. */
const ROUTES: [RegExp, () => React.ReactNode][] = [
  [/^\/$/, () => <HomeSkeleton />],
  [/^\/bills$/, () => <BillsSkeleton />],
  [/^\/date\/[^/]+$/, () => <DateSkeleton />],
  [/^\/law\/[^/]+$/, () => <DetailSkeleton tone="law" />],
  [/^\/bill\/[^/]+$/, () => <DetailSkeleton tone="bill" />],
  [/^\/law\/[^/]+\/diff$/, () => <DiffSkeleton />],
  [/^\/(law|bill)\/[^/]+\/card$/, () => <CardMakerSkeleton />],
  [/^\/calendar$/, () => <CalendarSkeleton />],
  [/^\/dept$/, () => <DeptIndexSkeleton />],
  [/^\/dept\/[^/]+$/, () => <DeptSkeleton />],
  [/^\/search$/, () => <SearchSkeleton />],
];

const find = (path: string) => ROUTES.find(([re]) => re.test(path))?.[1];

export const hasRouteSkeleton = (path: string) => !!find(path);

export function RouteSkeleton({ path }: { path: string }) {
  return <>{find(path)?.()}</>;
}
