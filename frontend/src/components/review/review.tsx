"use client";

// S-04 確認・修正の表示（04-screens.md S-04、モック #S-04）。編集・確定の操作は Task 27・30 で足す
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useToast } from "@/components/toast";
import { ApiError } from "@/lib/api/client";
import { getFieldDetail, getItems, isOpen, type FieldDetail, type Items } from "@/lib/api/items";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import { formatDateTime } from "@/lib/format";

import { ItemTable, type Selection } from "./item-table";
import { SidePanel } from "./side-panel";

function subtitle(items: Items): string {
  if (items.case.status === "確定済み" && items.latest_version) {
    const v = items.latest_version;
    return `確定版 v${v.version_no} ・ ${formatDateTime(v.confirmed_at)} ${v.confirmed_by_name}`;
  }
  const last = items.last_run_finished_at ? formatDateTime(items.last_run_finished_at) : "—";
  return `確認中 ・ 品目 ${items.lines.length} 行 ・ 最後の実行 ${last}`;
}

function Legend() {
  return (
    <div className="ml-4 flex items-center gap-3 text-xs text-muted-foreground" data-id="S-04.E-32">
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-3 w-3 rounded-sm border border-border bg-judge-ok" />
        OK
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-3 w-3 rounded-sm bg-judge-check" />
        要確認
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-3 w-3 rounded-sm bg-judge-warn" />
        警告
      </span>
      <span className="inline-flex items-center gap-1">
        <span
          className="inline-block h-3 w-3 rounded-sm bg-judge-ok"
          style={{ boxShadow: "inset 3px 0 0 var(--primary)" }}
        />
        確認済み
      </span>
      <span className="mark-auto">自動</span>自動修正
      <span className="mark-manual">手</span>手修正・手入力
    </div>
  );
}

export function ReviewView({ caseId }: { caseId: string }) {
  const router = useRouter();
  const toast = useToast();
  const handleError = useApiErrorHandler();
  const [items, setItems] = useState<Items | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [tick, setTick] = useState(0);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [detail, setDetail] = useState<FieldDetail | null>(null);
  const [detailFailed, setDetailFailed] = useState(false);

  useEffect(() => {
    let active = true;
    getItems(caseId)
      .then((body) => active && setItems(body))
      .catch((caught: unknown) => {
        if (!active) return;
        if (caught instanceof ApiError && caught.code === "E-STATE") {
          router.push(`/cases/${caseId}`); // S-03 へ戻りトースト（API-14）
          toast(caught.message);
          return;
        }
        if (
          caught instanceof ApiError &&
          (caught.code === "E-UNAUTHORIZED" || caught.code === "E-NOT-FOUND")
        ) {
          handleError(caught);
          return;
        }
        setLoadFailed(true); // 表の位置に出す（API-14 の E-INTERNAL）
      });
    return () => {
      active = false;
    };
  }, [caseId, tick, router, toast, handleError]);

  useEffect(() => {
    if (!selection) return;
    let active = true;
    getFieldDetail(caseId, selection.itemId, selection.field)
      .then((body) => active && setDetail(body))
      .catch((caught: unknown) => {
        if (!active) return;
        if (caught instanceof ApiError && caught.code === "E-NOT-FOUND") {
          toast(caught.message); // 他の人が削除した。API-14 を取り直す（API-15）
          setSelection(null);
          setTick((n) => n + 1);
          return;
        }
        if (caught instanceof ApiError && caught.code === "E-UNAUTHORIZED") {
          handleError(caught);
          return;
        }
        setDetailFailed(true);
      });
    return () => {
      active = false;
    };
  }, [caseId, selection, toast, handleError]);

  const lines = useMemo(() => items?.lines ?? [], [items]);
  const shownLines = onlyOpen ? lines.filter((line) => line.fields.some(isOpen)) : lines;
  const selectedLine = lines.find((line) => line.item_id === selection?.itemId) ?? null;
  const selectedCell =
    selectedLine?.fields.find((cell) => cell.field_name === selection?.field) ?? null;

  /** セルを選ぶ。前の項目の詳細は消して、取り直す（API-15） */
  function select(next: Selection) {
    setDetail(null);
    setDetailFailed(false);
    setSelection(next);
  }

  function nextOpen() {
    const open = lines.flatMap((line) =>
      line.fields.filter(isOpen).map((cell) => ({ itemId: line.item_id, field: cell.field_name })),
    );
    if (open.length === 0) {
      toast("未解消の項目はありません");
      return;
    }
    const position = (s: Selection) => {
      const row = lines.findIndex((line) => line.item_id === s.itemId);
      const column = lines[row]?.fields.findIndex((cell) => cell.field_name === s.field) ?? 0;
      return row * 100 + column;
    };
    const current = selection ? position(selection) : -1;
    select(open.find((s) => position(s) > current) ?? open[0]);
  }

  const counts = items?.unresolved_count ?? { warn: 0, check: 0 };
  const remaining = counts.warn + counts.check;
  const confirmed = items?.case.status === "確定済み";

  return (
    <div>
      <div className="mb-3 flex items-center gap-3">
        <Link
          href={`/cases/${caseId}`}
          className="text-sm text-muted-foreground hover:text-foreground"
          data-id="S-04.E-01"
        >
          ← 案件詳細
        </Link>
      </div>
      <div className="mb-4 flex items-center gap-4">
        <div>
          <h1 className="text-xl font-semibold" data-id="S-04.E-02">
            {items?.case.name ?? "—"}
          </h1>
          <div className="mt-0.5 text-xs text-muted-foreground">{items ? subtitle(items) : ""}</div>
        </div>
        <div className="ml-auto flex items-center gap-2">
          {items && !confirmed ? (
            <div className="remain" data-id="S-04.E-03">
              <div>
                <div className="text-xs text-muted-foreground">確定まで残り</div>
                <div className="flex gap-2 text-xs">
                  <span data-id="S-04.E-04" className="text-judge-warn-foreground">
                    警告 {counts.warn}
                  </span>
                  <span data-id="S-04.E-05" className="text-judge-check-foreground">
                    要確認 {counts.check}
                  </span>
                </div>
              </div>
              <div className={remaining ? "remain-num" : "remain-num text-primary"}>
                {remaining}
              </div>
            </div>
          ) : null}
        </div>
      </div>
      {confirmed ? (
        <Alert className="mb-3" data-id="S-04.E-27">
          確定済みの版です（読み取り専用）。値・書類・案件情報を変えるには、確定を解除してください
        </Alert>
      ) : null}
      <div className="mb-3 flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={nextOpen} data-id="S-04.E-06">
          次の未解消へ ↓
        </Button>
        <label className="ml-1 inline-flex items-center gap-2 text-sm" data-id="S-04.E-07">
          <input
            type="checkbox"
            checked={onlyOpen}
            onChange={(e) => setOnlyOpen(e.target.checked)}
          />{" "}
          未解消だけ表示
        </label>
        <Legend />
      </div>
      <div className="grid grid-cols-[1fr_400px] gap-4">
        <Card className="overflow-auto max-h-[calc(100vh-240px)]">
          {loadFailed ? (
            <div className="px-6 py-14 text-center text-destructive">
              品目を読み込めませんでした。再読み込みしてください
            </div>
          ) : !items ? (
            <div className="px-6 py-14 text-center text-muted-foreground" data-id="S-04.E-33">
              読み込み中…
            </div>
          ) : lines.length === 0 ? (
            <div className="px-6 py-14 text-center" data-id="S-04.E-26">
              <div className="font-medium">書類から品目を読み取れませんでした</div>
              <div className="mt-1 text-muted-foreground">
                書類が引合の書類か確かめてください。品目を手で入力するときは「行を追加」を使います
              </div>
            </div>
          ) : (
            <ItemTable lines={shownLines} selection={selection} onSelect={select} />
          )}
        </Card>
        <Card className="p-0 overflow-auto max-h-[calc(100vh-240px)]" data-id="S-04.E-16">
          <SidePanel
            line={selectedLine}
            cell={selectedCell}
            detail={detail}
            failed={detailFailed}
          />
        </Card>
      </div>
    </div>
  );
}
