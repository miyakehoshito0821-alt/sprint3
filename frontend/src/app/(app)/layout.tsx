import { AppHeader } from "@/components/layout/app-header";
import { ToastProvider } from "@/components/toast";

// ログイン後の全画面（S-02〜S-05）: 上に S-00、本文は最大幅 1440px・余白 24px（04-screens.md §1）
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <ToastProvider>
      <AppHeader />
      <main className="mx-auto max-w-[1440px] px-6 py-6">{children}</main>
    </ToastProvider>
  );
}
