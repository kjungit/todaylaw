import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/** shadcn/ui 클래스 병합 — 조건부 클래스 + Tailwind 충돌 해소 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
