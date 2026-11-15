"use client";

// S-00 共通ヘッダー（04-screens.md S-00、モック #S-02 の上部）
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import { currentSession, logout } from "@/lib/api/sessions";
import { S01 } from "@/lib/messages";

export function AppHeader() {
  const router = useRouter();
  const pathname = usePathname();
  const [displayName, setDisplayName] = useState("");

  useEffect(() => {
    let active = true;
    currentSession()
      .then((session) => active && setDisplayName(session.user.display_name))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.code === "E-UNAUTHORIZED") {
          router.replace("/login?expired=1");
        }
      });
    return () => {
      active = false;
    };
  }, [router, pathname]);

  async function signOut() {
    try {
      await logout();
    } catch {
      // ログアウトが失敗しても S-01 に移る（07 API-02 の E-INTERNAL）
    }
    router.push("/login");
  }

  const onReports = pathname.startsWith("/reports");
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-card">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center gap-6 px-6">
        <div className="font-semibold tracking-wide text-primary" data-id="S-00.E-01">
          {S01.productName}
        </div>
        <nav className="flex gap-1">
          <Link href="/cases" className={onReports ? "tab" : "tab-active"} data-id="S-00.E-02">
            案件一覧
          </Link>
          <Link
            href="/reports/monthly"
            className={onReports ? "tab-active" : "tab"}
            data-id="S-00.E-03"
          >
            月次集計
          </Link>
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span className="text-muted-foreground" data-id="S-00.E-04">
            {displayName}
          </span>
          <Button variant="ghost" size="sm" onClick={signOut} data-id="S-00.E-05">
            ログアウト
          </Button>
        </div>
      </div>
    </header>
  );
}
