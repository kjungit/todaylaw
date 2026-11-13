"use client";

import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { CHANNEL_LABEL, adminFetch } from "@/lib/admin";
import type { AdminSetting } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

const CHOICE_LABEL: Record<string, Record<string, string>> = {
  auto_post_mode: { all: "전건", laws: "법률만", off: "끔 (전부 선별)" },
  telegram_ops_report: { all: "매 실행", problems: "문제 있을 때만", off: "끔" },
};

/**
 * 운영 설정 — 재배포 없이 바꾼다. 저장하면 DB(app_settings)에 들어가고 다음 배치부터 적용된다.
 * "env 값으로" 를 누르면 배포된 env 값으로 되돌아간다.
 */
export function SettingsForm() {
  const [items, setItems] = useState<AdminSetting[] | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    adminFetch<AdminSetting[]>("/api/admin/settings")
      .then((rows) => {
        setItems(rows);
        setDraft(Object.fromEntries(rows.map((r) => [r.key, r.value])));
      })
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했어요."));
  }, []);

  const dirty = items ? items.filter((i) => draft[i.key] !== i.value) : [];

  async function save(values: Record<string, string | null>) {
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const rows = await adminFetch<AdminSetting[]>("/api/admin/settings", {
        method: "PUT",
        body: JSON.stringify({ values }),
      });
      setItems(rows);
      setDraft(Object.fromEntries(rows.map((r) => [r.key, r.value])));
      setSaved("저장했어요. 다음 배치부터 적용돼요.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했어요.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <AdminHeading
        title="운영 설정"
        description="저장하면 다음 아침 배치부터 적용됩니다. 재배포는 필요 없어요"
        right={
          <button
            type="button"
            disabled={busy || dirty.length === 0}
            onClick={() => void save(Object.fromEntries(dirty.map((i) => [i.key, draft[i.key]])))}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-text px-4 text-[13px] font-semibold text-bg hover:opacity-90 disabled:opacity-40"
          >
            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            저장{dirty.length > 0 && ` (${dirty.length})`}
          </button>
        }
      />
      {error && <p className="mb-3 text-[14px] text-discarded">{error}</p>}
      {saved && <p className="mb-3 text-[14px] text-point">{saved}</p>}
      {!items && !error && (
        <p className="flex items-center gap-2 text-[14px] text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> 불러오는 중
        </p>
      )}
      {items && (
        <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
          {items.map((s) => (
            <li key={s.key} className="flex flex-col gap-2 px-4 py-4 md:flex-row md:items-start md:gap-6">
              <div className="md:w-[260px] md:shrink-0">
                <p className="text-[15px] font-bold">{s.label}</p>
                <p className="mt-0.5 text-[12px] text-muted">{s.help}</p>
                <p className="mt-1 text-[11px] text-muted">
                  env: <code>{s.env_value}</code>
                  {s.overridden && (
                    <>
                      {" · "}
                      <button
                        type="button"
                        onClick={() => void save({ [s.key]: null })}
                        disabled={busy}
                        className="underline-offset-2 hover:underline"
                      >
                        env 값으로
                      </button>
                    </>
                  )}
                </p>
              </div>
              <div className="flex-1">
                {s.kind === "choice" && (
                  <div className="flex flex-wrap gap-2">
                    {s.options.map((o) => (
                      <label
                        key={o}
                        className={`inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-xl border px-3 text-[13px] font-semibold ${
                          draft[s.key] === o ? "border-text bg-text text-bg" : "border-border hover:bg-sunken"
                        }`}
                      >
                        <input
                          type="radio"
                          name={s.key}
                          value={o}
                          checked={draft[s.key] === o}
                          onChange={() => setDraft((d) => ({ ...d, [s.key]: o }))}
                          className="sr-only"
                        />
                        {CHOICE_LABEL[s.key]?.[o] ?? o} <span className="text-[11px] opacity-60">{o}</span>
                      </label>
                    ))}
                  </div>
                )}
                {s.kind === "channels" && (
                  <div className="flex flex-wrap gap-2">
                    {s.options.map((o) => {
                      const on = (draft[s.key] ?? "").split(",").includes(o);
                      return (
                        <label
                          key={o}
                          className={`inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-xl border px-3 text-[13px] font-semibold ${
                            on ? "border-text bg-text text-bg" : "border-border hover:bg-sunken"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={on}
                            onChange={() =>
                              setDraft((d) => {
                                const set = new Set((d[s.key] ?? "").split(",").filter(Boolean));
                                if (on) set.delete(o);
                                else set.add(o);
                                return { ...d, [s.key]: s.options.filter((x) => set.has(x)).join(",") };
                              })
                            }
                            className="sr-only"
                          />
                          {CHANNEL_LABEL[o] ?? o}
                        </label>
                      );
                    })}
                    {!(draft[s.key] ?? "").trim() && <span className="self-center text-[12px] text-discarded">하나 이상 골라야 해요</span>}
                  </div>
                )}
                {s.kind === "int" && (
                  <input
                    type="number"
                    min={s.minimum}
                    max={s.maximum}
                    value={draft[s.key] ?? ""}
                    onChange={(e) => setDraft((d) => ({ ...d, [s.key]: e.target.value }))}
                    className="tnum h-9 w-[120px] rounded-xl border border-border bg-bg px-3 text-[14px]"
                  />
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
