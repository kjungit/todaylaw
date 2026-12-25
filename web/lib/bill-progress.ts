import { daysBetween, formatFull, formatMonthDay, noticeLeft, todayIso } from "@/lib/format";
import type { BillDetail, BillStatus } from "@/lib/types";

/**
 * 법안 심사 경과를 쉬운 말로 — 날짜와 결과는 국회 원본 그대로이고, 여기서는 이름만 풀어 쓴다.
 *
 * 재의 요구(거부권)는 국회 API 에 따로 없다. 그래서 '거부권' 이라고 쓰지 않고, 확인되는 사실인
 * '다시 표결' 만 적는다. 공포 기록이 없는 법안도 이유를 짐작하지 않는다.
 */
type Bill = Pick<BillDetail, "fact" | "progress">;

/**
 * AI 해설이 있는 범위 — 이날 이후 발의됐거나, 이날 이후 본회의에서 표결한 법안.
 * vote 는 API app/ingest/jobs.py 의 VOTE_SUMMARY_SINCE 와 같은 날이어야 한다.
 */
export const AI_SINCE = { propose: "2026-09-01", vote: "2026-12-25" };

const LAW_COMMITTEE = "법제사법위원회";
const PASS = ["원안가결", "수정가결", "대안가결", "위원회안가결", "번안가결", "가결"];
const MERGED = ["대안반영폐기", "수정안반영폐기"];

const RESULT: Record<string, string> = {
  원안가결: "원안대로 통과",
  수정가결: "고쳐서 통과",
  대안가결: "위원회 대안으로 통과",
  위원회안가결: "위원회 안으로 통과",
  대안반영폐기: "다른 법안에 통합",
  수정안반영폐기: "다른 법안에 통합",
  임기만료폐기: "임기가 끝나 폐기",
};
const resultLabel = (raw?: string | null) => (raw ? (RESULT[raw.replaceAll(" ", "")] ?? raw) : null);

const passedPlenary = ({ fact, progress }: Bill) =>
  fact.status === "passed" || fact.status === "promulgated" || !!progress.revote_date;

/** 지금 어디까지 왔는지 한 문장. */
export function progressNow(bill: Bill): string {
  const { fact, progress: p } = bill;
  const committee = fact.committee ?? "위원회";

  if (p.revote_date && fact.status === "rejected") return "국회를 통과했지만, 다시 표결한 결과 부결됐어요";
  if (passedPlenary(bill)) {
    if (p.effective_date) {
      const today = todayIso();
      if (daysBetween(p.effective_date, today) >= 0) return "법이 되어 시행되고 있어요";
      const sameYear = p.effective_date.slice(0, 4) === today.slice(0, 4);
      return `공포됐고, ${(sameYear ? formatMonthDay : formatFull)(p.effective_date)}부터 시행돼요`;
    }
    if (p.promulgation_date) return "공포되어 법이 됐어요";
    if (p.gov_transfer_date) return "본회의를 통과해 정부로 넘어갔어요. 아직 공포 기록은 없어요";
    return "본회의를 통과했어요. 다음은 정부 이송과 공포예요";
  }
  switch (fact.status) {
    case "rejected":
      return "본회의에서 부결됐어요";
    case "alternative":
      return "다른 법안에 내용이 반영되어 통합됐어요";
    case "withdrawn":
      return "발의자가 법안을 거둬들였어요";
    case "discarded":
      return "폐기됐어요";
  }
  if (p.committee_result && MERGED.includes(p.committee_result))
    return "위원회가 다른 법안에 내용을 합치기로 했어요";
  if (p.law_proc_date) return "법제사법위원회 심사를 마쳤어요. 본회의를 기다리고 있어요";
  if (p.law_submit_date) return "법제사법위원회가 법의 체계와 표현을 심사하고 있어요";
  if (p.committee_proc_date && p.committee_result && PASS.includes(p.committee_result))
    return committee === LAW_COMMITTEE
      ? `${committee}를 통과했어요. 본회의를 기다리고 있어요`
      : `${committee}를 통과했어요. 다음은 법제사법위원회 심사예요`;
  if (p.committee_present_date) return `${committee}에서 심사하고 있어요`;
  if (p.committee_date) return `${committee}에 넘겨졌어요. 아직 심사 안건으로 오르지 않았어요`;
  return "접수됐어요. 아직 심사할 위원회에 넘겨지지 않았어요";
}

export interface ProgressStep {
  label: string;
  on: boolean;
}

/** 여기서 끝난 법안의 마지막 칸 — 남은 단계(본회의 · 공포)는 오지 않으므로 그리지 않는다. */
const ENDED: Partial<Record<BillStatus, string>> = { alternative: "통합", withdrawn: "철회", discarded: "폐기" };

/** 막대 — 발의 → 위원회 → 법사위 → 본회의 → 공포. 법사위를 거치지 않는 법안은 그 칸을 뺀다. */
export function progressSteps(bill: Bill): ProgressStep[] {
  const { fact, progress: p } = bill;
  const plenary = passedPlenary(bill) || fact.status === "rejected";
  const law = !!p.law_submit_date;
  const committee = plenary || law || !!(p.committee_date || p.committee_present_date || p.committee_proc_date);
  const skipsLaw = !law && (plenary || fact.committee === LAW_COMMITTEE);
  const steps = [
    { label: "발의", on: true },
    { label: "위원회", on: committee },
    ...(skipsLaw ? [] : [{ label: "법사위", on: law }]),
    { label: "본회의", on: plenary },
    { label: "공포", on: !!p.promulgation_date },
  ];
  const end = ENDED[fact.status] ?? (fact.status !== "rejected" ? null : p.revote_date ? "재표결 부결" : "부결");
  return end ? [...steps.filter((s) => s.on), { label: end, on: true }] : steps;
}

export interface ProgressEvent {
  date: string;
  label: string;
  /** 국회에서 쓰는 말 · 처리 결과 */
  detail?: string | null;
  note?: string;
  law?: { id?: string | null; url?: string | null };
}

/** 상정한 날 바로 처리했으면 결과 한 줄로 충분하다. */
const present = (start?: string | null, end?: string | null) => (start && start !== end ? start : null);

/** 날짜순 기록. 위원장 대안은 위원회 심사가 제안보다 앞서므로 단계가 아니라 날짜로 세운다. */
export function progressEvents({ fact, progress: p }: Bill): ProgressEvent[] {
  // 긴 위원회 이름은 처음 나오는 줄에만 쓴다
  const full = fact.committee ?? "위원회";
  const start = present(p.committee_present_date, p.committee_proc_date);
  const atStart = p.committee_date ? "위원회" : full;
  const atResult = p.committee_date || start ? "위원회" : full;
  const plenary = ["passed", "promulgated", "rejected"].includes(fact.status);
  const rows: (Omit<ProgressEvent, "date"> & { date?: string | null })[] = [
    { date: fact.propose_date, label: fact.proposer_kind === "위원장" ? `${fact.proposer ?? "위원장"} 제안` : "발의" },
    { date: p.committee_date, label: `${full}에 넘김`, detail: "회부" },
    { date: start, label: `${atStart} 심사 시작`, detail: "상정" },
    {
      date: fact.notice_end_date && !noticeLeft(fact.notice_end_date) ? fact.notice_end_date : null,
      label: "입법예고 의견 접수 마감",
    },
    { date: p.committee_proc_date, label: `${atResult} 심사 결과`, detail: resultLabel(p.committee_result) },
    { date: p.law_submit_date, label: `${LAW_COMMITTEE}에 넘김`, detail: "회부" },
    { date: present(p.law_present_date, p.law_proc_date), label: "법사위 심사 시작", detail: "상정" },
    { date: p.law_proc_date, label: "법사위 심사 결과", detail: resultLabel(p.law_result) },
    {
      date: fact.proc_date,
      label: plenary ? "본회의 표결" : "최종 처리",
      detail: resultLabel(fact.raw_proc_result),
    },
    { date: p.gov_transfer_date, label: "정부로 보냄", detail: "이송" },
    {
      date: p.revote_date,
      label: "본회의 다시 표결",
      detail: resultLabel(p.revote_result),
      note: "정부가 다시 논의해 달라고 요구한 법안은 출석 의원 3분의 2 이상이 찬성해야 통과돼요.",
    },
    {
      date: p.promulgation_date,
      label: "공포",
      detail: p.promulgation_no ? `법률 제${p.promulgation_no}호` : null,
      law: { id: p.law_id, url: p.law_url },
    },
    { date: p.effective_date, label: "시행" },
  ];
  return rows
    .filter((r): r is ProgressEvent => !!r.date)
    .sort((a, b) => a.date.localeCompare(b.date)); // 같은 날이면 위의 단계 순서 그대로
}
