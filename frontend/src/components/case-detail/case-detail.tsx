"use client";

// S-03 案件詳細（04-screens.md S-03、モック #S-03）
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { DeleteCaseDialog } from "@/components/cases/delete-case-dialog";
import { StatusBadge } from "@/components/cases/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useToast } from "@/components/toast";
import { getCaseDetail, type CaseDetail } from "@/lib/api/case-detail";
import { ApiError } from "@/lib/api/client";
import { cancelRun, getExecutionStatus, startRun } from "@/lib/api/runs";
import { useApiErrorHandler } from "@/lib/api/use-api-error";

import { CaseInfo } from "./case-info";
import { DocumentsPanel } from "./documents-panel";
import { RunHistoryCard, VersionHistoryCard } from "./histories";
import { RerunDialog } from "./rerun-dialog";
import { RunCard } from "./run-card";

const POLL_MS = 2000; // 実行中は 2 秒ごとに API-12（04 S-03）

export function CaseDetailView({ caseId }: { caseId: string }) {
  const router = useRouter();
  const toast = useToast();
  const handleError = useApiErrorHandler();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [tick, setTick] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const [confirmingRerun, setConfirmingRerun] = useState(false);
  const running = detail?.case.status === "実行中";
  const reload = () => setTick((n) => n + 1);

  useEffect(() => {
    let active = true;
    getCaseDetail(caseId)
      .then((body) => active && setDetail(body))
      .catch((caught: unknown) => {
        if (!active) return;
        if (
          caught instanceof ApiError &&
          (caught.code === "E-UNAUTHORIZED" || caught.code === "E-NOT-FOUND")
        ) {
          handleError(caught);
          return;
        }
        router.push("/cases");
        toast("案件を読み込めませんでした");
      });
    return () => {
      active = false;
    };
  }, [caseId, tick, router, toast, handleError]);

  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => {
      getExecutionStatus(caseId)
        .then((status) => {
          if (status.case_status !== "実行中") {
            reload(); // 終わったら API-06 を取り直す
            return;
          }
          setDetail((current) =>
            current ? { ...current, current_run: status.run ?? current.current_run } : current,
          );
        })
        .catch((caught: unknown) => {
          // 取得の失敗は表示をそのままにして次の 2 秒後にもう一度（07 API-12）
          if (caught instanceof ApiError && caught.code === "E-UNAUTHORIZED") handleError(caught);
        });
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [caseId, running, handleError]);

  async function start(discardEdits: boolean) {
    if (!detail) return;
    setConfirmingRerun(false);
    try {
      await startRun(caseId, detail.case.version, discardEdits);
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "E-VALIDATION") {
        setConfirmingRerun(true);
        return;
      }
      handleError(caught);
    }
    reload();
  }

  function onStart() {
    if (detail?.case.status === "確認中") setConfirmingRerun(true);
    else void start(false);
  }

  async function onCancel() {
    try {
      await cancelRun(caseId);
    } catch (caught) {
      // 中止の前に終わった（E-STATE）ときはトーストを出さずに取り直す（07 API-13）
      if (!(caught instanceof ApiError && caught.code === "E-STATE")) handleError(caught);
    }
    reload();
  }

  return (
    <section data-id="S-03">
      {detail === null ? (
        <Card className="mb-4 px-6 py-10 text-center text-muted-foreground" data-id="S-03.E-26">
          読み込み中…
        </Card>
      ) : null}
      <Link
        href="/cases"
        className="text-sm text-muted-foreground hover:text-foreground"
        data-id="S-03.E-01"
      >
        ← 案件一覧
      </Link>
      {detail ? (
        <>
          <div className="mt-2 mb-5 flex items-center gap-3">
            <h1 className="text-xl font-semibold" data-id="S-03.E-25">
              {detail.case.name}
            </h1>
            <span data-id="S-03.E-05">
              <StatusBadge summary={detail.case} />
            </span>
            <Button
              variant="ghost"
              size="sm"
              className="ml-auto text-destructive"
              disabled={detail.case.status === "実行中"}
              title={detail.case.status === "実行中" ? "実行中の案件は削除できません" : undefined}
              onClick={() => setDeleting(true)}
              data-id="S-03.E-22"
            >
              案件を削除
            </Button>
          </div>
          <div className="grid grid-cols-[1fr_380px] gap-5">
            <div className="flex flex-col gap-5">
              <RunCard
                summary={detail.case}
                run={detail.current_run}
                hasDocuments={detail.documents.length > 0}
                onStart={onStart}
                onCancel={onCancel}
              />
              <DocumentsPanel
                summary={detail.case}
                documents={detail.documents}
                onChanged={reload}
              />
            </div>
            <div className="flex flex-col gap-5">
              <CaseInfo
                key={`${detail.case.version}`}
                summary={detail.case}
                customerNames={detail.customer_names}
                onSaved={reload}
              />
              <VersionHistoryCard versions={detail.versions} />
              <RunHistoryCard runs={detail.runs} />
            </div>
          </div>
          <RerunDialog
            open={confirmingRerun}
            onClose={() => setConfirmingRerun(false)}
            onConfirm={() => void start(true)}
          />
          <DeleteCaseDialog
            target={deleting ? detail.case : null}
            onClose={() => setDeleting(false)}
            onDeleted={() => router.push("/cases")}
          />
        </>
      ) : (
        <div className="mt-2 mb-5 flex items-center gap-3">
          <h1 className="text-xl font-semibold" data-id="S-03.E-25">
            —
          </h1>
        </div>
      )}
    </section>
  );
}
