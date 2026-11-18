"use client";

// S-04 確認・修正（04-screens.md S-04、モック #S-04）
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useToast } from "@/components/toast";
import { ApiError } from "@/lib/api/client";
import {
  addLine,
  confirmField,
  deleteLine,
  editField,
  getFieldDetail,
  getItems,
  isOpen,
  type FieldCell,
  type FieldChange,
  type FieldDetail,
  type ItemLine,
  type Items,
} from "@/lib/api/items";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import { confirmCase, downloadExcel, unconfirmCase } from "@/lib/api/versions";
import { formatDateTime } from "@/lib/format";
import { COMMON } from "@/lib/messages";

import { ConfirmDialog } from "./confirm-dialog";
import { FieldEditor, type EditorErrors } from "./field-editor";
import { ItemTable, type Selection } from "./item-table";
import { RemainCounter, blockedReason } from "./remain-counter";
import { UnconfirmDialog } from "./unconfirm-dialog";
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
  const itemsRef = useRef<Items | null>(null); // 行の部品が持つ関数から、最新の版を読むため
  useEffect(() => {
    itemsRef.current = items;
  }, [items]);
  const [loadFailed, setLoadFailed] = useState(false);
  const [tick, setTick] = useState(0);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [detail, setDetail] = useState<FieldDetail | null>(null);
  const [detailFailed, setDetailFailed] = useState(false);
  const [detailTick, setDetailTick] = useState(0);
  const [errors, setErrors] = useState<EditorErrors>({ value: null, comment: null });
  const valueRef = useRef<HTMLInputElement>(null);
  const [confirming, setConfirming] = useState(false);
  const [unconfirming, setUnconfirming] = useState(false);
  const [unconfirmError, setUnconfirmError] = useState<string | null>(null);
  const [stateError, setStateError] = useState<string | null>(null); // API-21 の E-STATE（E-09）
  const [pending, setPending] = useState(false);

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
  }, [caseId, selection, detailTick, toast, handleError]);

  const lines = useMemo(() => items?.lines ?? [], [items]);
  const shownLines = onlyOpen ? lines.filter((line) => line.fields.some(isOpen)) : lines;
  const selectedLine = lines.find((line) => line.item_id === selection?.itemId) ?? null;
  const selectedCell =
    selectedLine?.fields.find((cell) => cell.field_name === selection?.field) ?? null;

  /** セルを選ぶ。前の項目の詳細は消して、取り直す（API-15） */
  function select(next: Selection) {
    setDetail(null);
    setDetailFailed(false);
    setErrors({ value: null, comment: null });
    setSelection(next);
  }

  /** 応答の項目・残り件数・版を表に反映する（API-17〜API-20） */
  function applyFields(fields: FieldCell[], counts: Items["unresolved_count"], version: number) {
    const byKey = new Map(fields.map((f) => [`${f.item_id}:${f.field_name}`, f]));
    setItems((current) =>
      current
        ? {
            ...current,
            case: { ...current.case, version },
            unresolved_count: counts,
            lines: current.lines.map(
              (line) =>
                line.fields.some((f) => byKey.has(`${f.item_id}:${f.field_name}`))
                  ? {
                      ...line,
                      fields: line.fields.map(
                        (f) => byKey.get(`${f.item_id}:${f.field_name}`) ?? f,
                      ),
                    }
                  : line, // 変わらない行はそのまま（行の部品を描き直さない）
            ),
          }
        : current,
    );
  }

  /** 操作の失敗。入力エラーは欄の直下、消えていたら取り直し、ほかは共通の扱い */
  function failed(caught: unknown, field: keyof EditorErrors | null) {
    if (caught instanceof ApiError && caught.code === "E-VALIDATION" && field) {
      setErrors((current) => ({
        ...current,
        [field]: caught.details[0]?.message ?? caught.message,
      }));
      return;
    }
    if (caught instanceof ApiError && caught.code === "E-NOT-FOUND") {
      toast(caught.message); // S-04 にとどまり API-14 を取り直す（API-17）
      setSelection(null);
      setTick((n) => n + 1);
      return;
    }
    if (!handleError(caught)) toast(COMMON.internal);
  }

  function changed(result: FieldChange, message: string) {
    applyFields(result.affected_fields, result.unresolved_count, result.new_version);
    setErrors({ value: null, comment: null });
    setDetailTick((n) => n + 1); // 履歴・引用元を取り直す
    toast(message);
  }

  function apply(value: string, reason: string | null) {
    if (!items || !selection) return;
    editField(caseId, selection.itemId, selection.field, items.case.version, {
      value: value.trim() === "" ? null : value.trim(),
      reason,
    })
      .then((result) => changed(result, "値を反映し、検証をかけ直しました"))
      .catch((caught: unknown) => failed(caught, "value"));
  }

  function pick(candidateId: string) {
    if (!items || !selection) return;
    editField(caseId, selection.itemId, selection.field, items.case.version, {
      candidate_id: candidateId,
    })
      .then((result) => changed(result, "値を反映し、検証をかけ直しました"))
      .catch((caught: unknown) => failed(caught, "value"));
  }

  function confirmItem(comment: string | null) {
    if (!items || !selection) return;
    confirmField(caseId, selection.itemId, selection.field, items.case.version, comment)
      .then((result) => changed(result, "確認済みにしました"))
      .catch((caught: unknown) => failed(caught, "comment"));
  }

  function addRow() {
    if (!items) return;
    addLine(caseId, items.case.version)
      .then((result) => {
        setItems((current) =>
          current
            ? {
                ...current,
                case: { ...current.case, version: result.new_version },
                unresolved_count: result.unresolved_count,
                lines: [...current.lines, result.line],
              }
            : current,
        );
        select({ itemId: result.line.item_id, field: "desc" });
        toast("行を追加しました");
      })
      .catch((caught: unknown) => failed(caught, null));
  }

  function removeRow(line: ItemLine) {
    const version = itemsRef.current?.case.version;
    if (version === undefined) return;
    deleteLine(caseId, line.item_id, version)
      .then((result) => {
        const numbers = new Map(result.renumbered.map((r) => [r.item_id, r.line_no]));
        setItems((current) =>
          current
            ? {
                ...current,
                lines: current.lines
                  .filter((l) => l.item_id !== result.deleted_item_id)
                  .map((l) => {
                    const no = numbers.get(l.item_id);
                    return no === undefined ? l : { ...l, line_no: no };
                  }),
              }
            : current,
        );
        applyFields(result.affected_fields, result.unresolved_count, result.new_version);
        if (selection?.itemId === result.deleted_item_id) setSelection(null);
        toast("行を削除しました（履歴に残ります）");
      })
      .catch((caught: unknown) => failed(caught, null));
  }

  /** 確定・解除のあとは API-14 を取り直して、表示を切り替える */
  function reload() {
    setSelection(null);
    setDetail(null);
    setTick((n) => n + 1);
  }

  function confirmVersion() {
    if (!items) return;
    setPending(true);
    confirmCase(caseId, items.case.version)
      .then((result) => {
        setConfirming(false);
        setStateError(null);
        reload();
        toast(`v${result.version_no} として確定しました`);
      })
      .catch((caught: unknown) => {
        setConfirming(false);
        if (caught instanceof ApiError && caught.code === "E-STATE") {
          setStateError(caught.message); // ダイアログを閉じ、E-09 に出す（API-21）
          return;
        }
        failed(caught, null);
      })
      .finally(() => setPending(false));
  }

  function unconfirmVersion(reason: string) {
    if (!items) return;
    setPending(true);
    unconfirmCase(caseId, items.case.version, reason)
      .then(() => {
        setUnconfirming(false);
        setUnconfirmError(null);
        reload();
        toast("確定を解除しました");
      })
      .catch((caught: unknown) => {
        if (caught instanceof ApiError && caught.code === "E-VALIDATION") {
          setUnconfirmError(caught.details[0]?.message ?? caught.message);
          return;
        }
        setUnconfirming(false);
        failed(caught, null);
      })
      .finally(() => setPending(false));
  }

  function saveExcel() {
    downloadExcel(caseId)
      .then(({ blob, fileName }) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = fileName; // R-13-2
        link.click();
        URL.revokeObjectURL(url);
      })
      .catch((caught: unknown) => {
        if (caught instanceof ApiError && caught.code === "E-INTERNAL") {
          toast(caught.message);
          return;
        }
        failed(caught, null);
      });
  }

  function focusEditor(next: Selection) {
    select(next);
    setTimeout(() => valueRef.current?.focus(), 0); // ダブルクリックで E-30 へ（S-04 アクセシビリティ）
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
  const confirmed = items?.case.status === "確定済み";
  const blocked =
    items && !confirmed
      ? (stateError ?? blockedReason(counts, items.case.needs_rerun, lines.length))
      : null;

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
          <div className="mt-0.5 text-xs text-muted-foreground">
            {items ? subtitle(items) : ""}
            {blocked ? (
              <>
                {" ・ "}
                <span className="text-judge-warn-foreground" data-id="S-04.E-09">
                  {blocked}
                </span>
              </>
            ) : null}
          </div>
        </div>
        <div className="ml-auto flex items-center gap-2">
          {items && !confirmed ? (
            <RemainCounter
              counts={counts}
              needsRerun={items.case.needs_rerun}
              lineCount={lines.length}
              onConfirm={() => setConfirming(true)}
            />
          ) : null}
          {items && confirmed ? (
            <>
              <Button
                variant="outline"
                onClick={() => {
                  setUnconfirmError(null);
                  setUnconfirming(true);
                }}
                data-id="S-04.E-25"
              >
                確定を解除
              </Button>
              <Button onClick={saveExcel} data-id="S-04.E-24">
                Excel をダウンロード
              </Button>
            </>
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
        <Button
          variant="outline"
          size="sm"
          className="ml-auto"
          disabled={!items || confirmed}
          onClick={addRow}
          data-id="S-04.E-14"
        >
          ＋ 行を追加
        </Button>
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
            <ItemTable
              lines={shownLines}
              selection={selection}
              onSelect={select}
              onEdit={confirmed ? undefined : focusEditor}
              onDelete={confirmed ? undefined : removeRow}
            />
          )}
        </Card>
        <Card className="p-0 overflow-auto max-h-[calc(100vh-240px)]" data-id="S-04.E-16">
          <SidePanel
            line={selectedLine}
            cell={selectedCell}
            detail={detail}
            failed={detailFailed}
            editor={
              !confirmed && selectedCell && detail ? (
                <FieldEditor
                  key={`${selection?.itemId}:${selection?.field}:${selectedCell.value}`}
                  cell={selectedCell}
                  detail={detail}
                  errors={errors}
                  valueRef={valueRef}
                  onApply={apply}
                  onPick={pick}
                  onConfirm={confirmItem}
                  onClientError={(next) => setErrors((current) => ({ ...current, ...next }))}
                />
              ) : null
            }
          />
        </Card>
      </div>
      <ConfirmDialog
        open={confirming}
        lineCount={lines.length}
        nextVersion={(items?.case.latest_version_no ?? 0) + 1}
        pending={pending}
        onClose={() => setConfirming(false)}
        onConfirm={confirmVersion}
      />
      {unconfirming ? (
        <UnconfirmDialog
          open
          pending={pending}
          error={unconfirmError}
          onClose={() => setUnconfirming(false)}
          onUnconfirm={unconfirmVersion}
          onError={setUnconfirmError}
        />
      ) : null}
    </div>
  );
}
