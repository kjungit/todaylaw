import { LoginModal } from "@/components/LoginModal";

/** 다른 화면에서 /login 으로 오면 보던 화면 위에 모달로 띄운다(가로채기 라우트). */
export default function LoginIntercept() {
  return <LoginModal />;
}
