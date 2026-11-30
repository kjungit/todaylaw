/**
 * 공유 이미지 그리기 줄 세우기 + 잠깐 보관.
 *
 * 한 장 그리는 데 CPU 를 0.5~1초 통째로 쓴다(Satori → resvg, 같은 스레드). 관리자 게시 목록이 카드 100여 장을
 * 한꺼번에 부르면 그동안 사이트 전체가 30초까지 멈췄다(2026-11-24 운영). 그래서
 *   · 한 번에 하나씩만 그린다 — 사이사이에 화면 요청이 처리된다
 *   · SNS·미리보기·공유가 목록 썸네일(thumb)보다 먼저다
 *   · 요청한 쪽이 이미 떠났으면 그리지 않는다
 *   · 방금 그린 건 다시 안 그린다 (게시 창에서 본 카드를 바로 Meta 가 가져간다)
 */
const KEEP_MS = 10 * 60 * 1000;
const KEEP_MAX = 60; // 장당 약 100KB

type Job = { run: () => Promise<void>; thumb: boolean; gone: () => boolean; drop: () => void };
type Entry = { data: Uint8Array<ArrayBuffer>; until: number };

const kept = new Map<string, Entry>();
const pending = new Map<string, { promise: Promise<Uint8Array<ArrayBuffer>>; signals: AbortSignal[]; job: Job }>();
const queue: Job[] = [];
let busy = false;

export class ImageAborted extends Error {}

async function pump() {
  if (busy) return;
  busy = true;
  try {
    while (queue.length > 0) {
      const at = queue.findIndex((j) => !j.thumb);
      const [job] = queue.splice(at >= 0 ? at : 0, 1);
      if (job.gone()) {
        job.drop();
        continue;
      }
      const start = Date.now();
      await job.run();
      // 화면 하나도 여러 번 나눠 처리된다 — 한 틱만 양보하면 화면이 이미지 사이사이에 조금씩만 나아가
      // 몇 초씩 밀린다. 썸네일은 그린 만큼 쉬어 그 틈에 화면이 끝나게 한다.
      const spent = Date.now() - start;
      await new Promise((resolve) => setTimeout(resolve, job.thumb ? Math.min(spent, 1000) : 30));
    }
  } finally {
    busy = false;
  }
}

export function queuedImage(
  key: string,
  render: () => Promise<ArrayBuffer>,
  { signal, thumb = false }: { signal: AbortSignal; thumb?: boolean },
): Promise<Uint8Array<ArrayBuffer>> {
  const hit = kept.get(key);
  if (hit && hit.until > Date.now()) {
    kept.delete(key);
    kept.set(key, hit); // 최근에 쓴 것을 뒤로
    return Promise.resolve(hit.data);
  }
  const same = pending.get(key);
  if (same) {
    same.signals.push(signal);
    if (!thumb) same.job.thumb = false;
    return same.promise;
  }

  const signals = [signal];
  let job!: Job;
  const promise = new Promise<Uint8Array<ArrayBuffer>>((resolve, reject) => {
    job = {
      thumb,
      gone: () => signals.every((s) => s.aborted),
      drop: () => {
        pending.delete(key);
        reject(new ImageAborted());
      },
      run: async () => {
        try {
          const data = new Uint8Array(await render());
          kept.delete(key);
          kept.set(key, { data, until: Date.now() + KEEP_MS });
          if (kept.size > KEEP_MAX) kept.delete(kept.keys().next().value!);
          resolve(data);
        } catch (e) {
          reject(e);
        } finally {
          pending.delete(key);
        }
      },
    };
  });
  pending.set(key, { promise, signals, job });
  queue.push(job);
  void pump();
  return promise;
}
