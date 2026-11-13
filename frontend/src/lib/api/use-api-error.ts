"use client";

// 共通のエラー表示（04-screens.md §1「共通のエラー表示」）
import { useRouter } from "next/navigation";
import { useCallback } from "react";

import { useToast } from "@/components/toast";
import { COMMON } from "@/lib/messages";

import { ApiError } from "./client";

/** 画面ごとの扱いが無いエラーを共通の扱いで処理する。処理したら true。 */
export function useApiErrorHandler(): (error: unknown) => boolean {
  const router = useRouter();
  const toast = useToast();
  return useCallback(
    (error: unknown) => {
      if (!(error instanceof ApiError)) {
        toast(COMMON.internal);
        return true;
      }
      switch (error.code) {
        case "E-UNAUTHORIZED":
          router.replace("/login?expired=1");
          return true;
        case "E-NOT-FOUND":
          router.push("/cases");
          toast(COMMON.notFound);
          return true;
        case "E-FORBIDDEN":
        case "E-STALE":
        case "E-RUN-LIMIT":
        case "E-STATE":
        case "E-INTERNAL":
          toast(error.message);
          return true;
        default:
          return false;
      }
    },
    [router, toast],
  );
}
