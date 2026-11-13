"use client";

// S-03 エージェントの実行（E-12〜E-18）。この段では API-06 の内容を表示する（実行・中止・進捗の取得は Task 22）
import Link from "next/link";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { CaseWithRerun } from "@/lib/api/cases";
import type { RunDetail } from "@/lib/api/case-detail";
import { failureReason } from "@/lib/messages";

const PHASES = ["読み込み", "抽出", "検証", "自己修正", "完了"] as const;

function progressText(run: RunDetail): string {
  switch (run.phase) {
    case "読み込み":
      return `書類 ${run.docs_done}/${run.docs_total} を読み込み中`;
    case "抽出":
      return `抽出 ${run.line_count} 行`;
    case "検証":
      return `検証中 ・ 警告 ${run.warn_count} 件 ・ 要確認 ${run.check_count} 件`;
    case "自己修正":
      return `自己修正 ${run.refine_rounds} 巡目 ・ 未解消 ${run.warn_count + run.check_count} 件`;
    default:
      return "";
  }
}

function Count({
  label,
  value,
  className,
}: {
  label: string;
  value: React.ReactNode;
  className?: string;
}) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={`num text-2xl font-semibold ${className ?? ""}`}>{value}</div>
    </div>
  );
}

export function RunCard({
  summary,
  run,
  hasDocuments,
  onStart,
  onCancel,
}: {
  summary: CaseWithRerun;
  run: RunDetail | null;
  hasDocuments: boolean;
  onStart?: () => void;
  onCancel?: () => void;
}) {
  let body: React.ReactNode;
  if (summary.status === "実行中" && run) {
    const current = PHASES.indexOf(run.phase);
    body = (
      <>
        <div data-id="S-03.E-13">
          <ol className="flex items-center gap-2 mb-4">
            {PHASES.map((phase, i) => (
              <li key={phase} className="flex items-center gap-2">
                <Badge
                  variant={i < current ? "secondary" : i === current ? "default" : "outline"}
                  className={i > current ? "text-muted-foreground" : undefined}
                >
                  {i < current ? "✓ " : ""}
                  {phase}
                </Badge>
                {i < PHASES.length - 1 ? <span className="text-muted-foreground">→</span> : null}
              </li>
            ))}
          </ol>
          <div className="num text-sm" data-id="S-03.E-14" aria-live="polite">
            {progressText(run)}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            他の画面に移っても、実行は続きます
          </div>
        </div>
        <div className="mt-4">
          <Button variant="outline" onClick={onCancel} data-id="S-03.E-15">
            中止
          </Button>
        </div>
      </>
    );
  } else if (summary.status === "失敗") {
    body = (
      <>
        <Alert variant="warn" className="mb-4" data-id="S-03.E-16">
          <div>
            <div className="font-medium">実行が失敗しました</div>
            <div className="mt-0.5">
              {run?.failure_code ? failureReason(run.failure_code, run.failure_detail) : "—"}
            </div>
            <div className="mt-1 text-xs">
              途中の結果は破棄しました。書類を確かめて、もう一度実行してください
            </div>
          </div>
        </Alert>
        <Button disabled={!hasDocuments} onClick={onStart} data-id="S-03.E-12">
          再実行
        </Button>
      </>
    );
  } else if (summary.status === "確認中" || summary.status === "確定済み") {
    const confirmed = summary.status === "確定済み";
    body = (
      <>
        <div className="mb-4" data-id="S-03.E-17">
          {summary.no_items ? (
            <Alert variant="info">
              <div>
                <div className="font-medium">書類から品目を読み取れませんでした</div>
                <div className="mt-0.5">確認・修正の画面で、品目を手で入力できます</div>
              </div>
            </Alert>
          ) : (
            <div className="flex gap-6">
              <Count label="品目" value={run?.line_count ?? 0} />
              <Count
                label="警告"
                value={run?.warn_count ?? 0}
                className="text-judge-warn-foreground"
              />
              <Count
                label="要確認"
                value={run?.check_count ?? 0}
                className="text-judge-check-foreground"
              />
              <Count label="自動修正" value={run?.auto_fixed_count ?? 0} />
              <Count
                label="自己修正"
                value={
                  <>
                    {run?.refine_rounds ?? 0}
                    <span className="text-sm font-normal"> 巡</span>
                  </>
                }
              />
            </div>
          )}
        </div>
        <div className="flex gap-2">
          <Button
            render={<Link href={`/cases/${summary.id}/review`} />}
            nativeButton={false}
            data-id="S-03.E-18"
          >
            {confirmed ? "確定版を見る" : "確認へ進む"}
          </Button>
          <Button
            variant="outline"
            disabled={confirmed}
            title={confirmed ? "確定を解除すると再実行できます" : undefined}
            onClick={onStart}
            data-id="S-03.E-12"
          >
            再実行
          </Button>
        </div>
      </>
    );
  } else {
    body = (
      <>
        <p className="mb-4 text-muted-foreground">
          書類一式を読み、品目と引用元を抽出し、仕様を検証します。1 案件 3 分ほどかかります
        </p>
        <Button
          disabled={!hasDocuments}
          title={hasDocuments ? undefined : "書類を 1 つ以上上げてください"}
          onClick={onStart}
          data-id="S-03.E-12"
        >
          実行する
        </Button>
      </>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>エージェントの実行</CardTitle>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}
