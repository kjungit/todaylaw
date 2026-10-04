"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useRouter } from "next/navigation";

import { LoginPanel } from "@/components/LoginPanel";

/** 보던 화면 위에 뜨는 로그인 — 모바일은 바텀시트, md+ 는 가운데 모달. 닫으면 뒤로. */
export function LoginModal() {
  const router = useRouter();
  return (
    <Dialog.Root defaultOpen onOpenChange={(open) => !open && router.back()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-scrim/40 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-x-0 bottom-0 z-50 mx-auto max-w-[480px] rounded-t-[20px] bg-bg px-5 pb-7 pt-2.5 data-[state=open]:animate-in data-[state=open]:slide-in-from-bottom md:bottom-auto md:top-[120px] md:w-[420px] md:max-w-[calc(100%-32px)] md:rounded-[20px] md:px-7 md:pt-4 md:shadow-[0_12px_40px_rgba(0,0,0,0.18)] md:data-[state=open]:slide-in-from-bottom-0 md:data-[state=open]:zoom-in-95"
        >
          <div className="mb-1 flex items-center justify-between">
            <span className="w-11" />
            <span className="h-1 w-9 rounded-full bg-border md:hidden" aria-hidden />
            <Dialog.Close aria-label="닫기" className="flex h-11 w-11 items-center justify-center rounded-full hover:bg-sunken">
              <X className="h-5 w-5" strokeWidth={1.8} />
            </Dialog.Close>
          </div>
          <Dialog.Title className="sr-only">로그인</Dialog.Title>
          <LoginPanel />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
