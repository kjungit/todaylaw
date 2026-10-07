import { appIcon } from "@/lib/app-icon";

export const runtime = "nodejs"; // 폰트 파일을 fs 로 읽는다
export const size = { width: 512, height: 512 };
export const contentType = "image/png";

export default function Icon() {
  return appIcon(512, true);
}
