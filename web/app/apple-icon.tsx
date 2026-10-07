import { appIcon } from "@/lib/app-icon";

export const runtime = "nodejs";
export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** iOS 는 모서리를 알아서 둥글린다 — 꽉 찬 사각형으로. */
export default function AppleIcon() {
  return appIcon(180, false);
}
