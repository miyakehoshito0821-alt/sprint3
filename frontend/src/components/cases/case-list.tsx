"use client";

// S-02 案件一覧（04-screens.md S-02、モック #S-02）
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { inputClassName } from "@/components/ui/input";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { listCases, type CaseStatus, type CaseSummary } from "@/lib/api/cases";
import { ApiError } from "@/lib/api/client";
import { formatElapsed } from "@/lib/format";
import { cn } from "@/lib/utils";

import { DeleteCaseDialog } from "./delete-case-dialog";
import { NewCaseDialog } from "./new-case-dialog";
import { DeadlineBadge, StatusBadge } from "./status-badge";

const STATUSES: CaseStatus[] = ["未実行", "実行中", "確認中", "失敗", "確定済み"];
const POLL_MS = 10_000; // 実行中の案件があるあいだ 10 秒ごと（07 API-04）

export function CaseList() {
  const router = useRouter();
  const [cases, setCases] = useState<CaseSummary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [hasRunning, setHasRunning] = useState(false);
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<CaseSummary | null>(null);

  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    listCases()
      .then((body) => {
        if (!active) return;
        setCases(body.cases);
        setHasRunning(body.has_running);
        setFailed(false);
      })
      .catch((caught: unknown) => {
        if (!active) return;
        if (caught instanceof ApiError && caught.code === "E-UNAUTHORIZED") {
          router.replace("/login?expired=1");
          return;
        }
        setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [router, tick]);

  useEffect(() => {
    if (!hasRunning) return;
    const timer = setInterval(() => setTick((n) => n + 1), POLL_MS);
    return () => clearInterval(timer);
  }, [hasRunning]);

  const visible = useMemo(() => {
    const q = query.trim();
    return (cases ?? []).filter(
      (c) => (!status || c.status === status) && (!q || c.name.includes(q)),
    );
  }, [cases, status, query]);

  const loading = cases === null && !failed;
  const empty = cases !== null && cases.length === 0 && !failed;
  const noHit = cases !== null && cases.length > 0 && visible.length === 0;
  const showTable = !loading && !empty && !noHit && !failed;

  return (
    <section data-id="S-02">
      <div className="mb-5 flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold" data-id="S-02.E-21">
            案件一覧
          </h1>
          <p className="mt-1 text-muted-foreground">回答期限の近い順に並んでいます</p>
        </div>
        <Button onClick={() => setCreating(true)} data-id="S-02.E-01">
          ＋ 新規案件
        </Button>
      </div>
      <div className="mb-3 flex gap-3">
        <select
          className={cn(inputClassName, "w-48")}
          aria-label="状態で絞り込む"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          data-id="S-02.E-02"
        >
          <option value="">すべての状態</option>
          {STATUSES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <Input
          className="w-72"
          placeholder="案件名で検索"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          data-id="S-02.E-03"
        />
      </div>
      <Card className="overflow-hidden">
        {showTable ? (
          <Table data-id="S-02.E-04">
            <TableHeader>
              <TableRow>
                <TableHead>案件名</TableHead>
                <TableHead>受領日</TableHead>
                <TableHead>回答期限</TableHead>
                <TableHead>状態</TableHead>
                <TableHead className="text-right">経過時間</TableHead>
                <TableHead>期限</TableHead>
                <TableHead className="w-20" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {visible.map((c) => (
                <TableRow
                  key={c.id}
                  className="cursor-pointer"
                  onClick={() => router.push(`/cases/${c.id}`)}
                  data-id="S-02.E-05"
                >
                  <TableCell className="font-medium text-primary">{c.name}</TableCell>
                  <TableCell className="num">{c.received_date}</TableCell>
                  <TableCell className="num">{c.due_date}</TableCell>
                  <TableCell data-id="S-02.E-06">
                    <StatusBadge summary={c} />
                  </TableCell>
                  <TableCell className="num text-right" data-id="S-02.E-07">
                    {formatElapsed(c.elapsed_minutes)}
                  </TableCell>
                  <TableCell data-id="S-02.E-08">
                    <DeadlineBadge badge={c.deadline_badge} />
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive"
                      disabled={c.status === "実行中"}
                      title={c.status === "実行中" ? "実行中の案件は削除できません" : undefined}
                      onClick={(e) => {
                        e.stopPropagation();
                        setDeleting(c);
                      }}
                      data-id="S-02.E-09"
                    >
                      削除
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
        {empty ? (
          <div className="px-6 py-14 text-center" data-id="S-02.E-10">
            <div className="font-medium">案件はまだありません</div>
            <div className="mt-1 text-muted-foreground">
              「新規案件」から、引合の書類一式を登録してください
            </div>
          </div>
        ) : null}
        {noHit ? (
          <div className="px-6 py-14 text-center text-muted-foreground" data-id="S-02.E-19">
            条件に合う案件はありません
          </div>
        ) : null}
        {loading ? (
          <div className="px-6 py-14 text-center text-muted-foreground" data-id="S-02.E-20">
            読み込み中…
          </div>
        ) : null}
        {failed ? (
          <div className="px-6 py-14 text-center text-judge-warn-foreground" data-id="S-02.E-22">
            一覧を取得できませんでした。再読み込みしてください
          </div>
        ) : null}
      </Card>
      {creating ? <NewCaseDialog open={creating} onOpenChange={setCreating} /> : null}
      <DeleteCaseDialog
        target={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={() => setTick((n) => n + 1)}
      />
    </section>
  );
}
