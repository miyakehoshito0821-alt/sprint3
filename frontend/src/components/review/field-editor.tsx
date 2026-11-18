"use client";

// S-04.E-20 食い違いの候補、E-30 値を直す、E-34 修正理由、E-21 確認済みにする（04-screens.md S-04、モック #S-04）
import { useState, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { isOpen, mmError, type FieldCell, type FieldDetail } from "@/lib/api/items";

const MM_PLACEHOLDER: FieldCell["field_name"][] = ["od", "wt", "len"];

export type EditorErrors = { value: string | null; comment: string | null };

export function FieldEditor({
  cell,
  detail,
  errors,
  valueRef,
  onApply,
  onPick,
  onConfirm,
  onClientError,
}: {
  cell: FieldCell;
  detail: FieldDetail;
  errors: EditorErrors;
  valueRef: RefObject<HTMLInputElement | null>;
  onApply: (value: string, reason: string | null) => void;
  onPick: (candidateId: string) => void;
  onConfirm: (comment: string | null) => void;
  onClientError: (errors: Partial<EditorErrors>) => void;
}) {
  const [value, setValue] = useState(cell.value ?? "");
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState("");
  const showCandidates =
    detail.conflicts.length > 0 && cell.judgement === "warn" && !cell.confirmed;

  function apply() {
    const message = mmError(cell.field_name, value);
    if (message) {
      onClientError({ value: message });
      return;
    }
    onApply(value, reason.trim() || null); // 修正理由は任意（R-10-2）
  }

  function confirm() {
    onConfirm(comment.trim() || null); // コメントは任意（R-11-1、ADR-012）
  }

  return (
    <>
      {showCandidates ? (
        <div className="px-5 py-4 border-b border-border" data-id="S-04.E-20">
          <div className="mb-2 text-xs font-medium text-muted-foreground">
            食い違いの候補から選ぶ
          </div>
          {detail.conflicts.map((candidate) => (
            <Button
              key={candidate.candidate_id}
              variant="outline"
              size="sm"
              className="mr-2 mb-1"
              aria-label={`${candidate.candidate_value}（${candidate.file_name} ${candidate.location}）`}
              onClick={() => onPick(candidate.candidate_id)}
            >
              <span className="num">{candidate.candidate_value}</span>
              <span className="text-muted-foreground font-normal">
                （{candidate.file_name} {candidate.location}）
              </span>
            </Button>
          ))}
        </div>
      ) : null}
      <div className="px-5 py-4 border-b border-border">
        <label htmlFor="side-val" className="mb-2 block text-xs font-medium text-muted-foreground">
          値を直す
        </label>
        <div className="flex gap-2" data-id="S-04.E-30">
          <Input
            id="side-val"
            ref={valueRef}
            value={value}
            placeholder={MM_PLACEHOLDER.includes(cell.field_name) ? "mm で入力" : undefined}
            aria-invalid={errors.value ? true : undefined}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button variant="outline" onClick={apply}>
            反映
          </Button>
        </div>
        <Input
          className="mt-2"
          value={reason}
          placeholder="修正理由（任意）例: 図面で WT 6.02 を確認"
          data-id="S-04.E-34"
          onChange={(e) => setReason(e.target.value)}
        />
        {errors.value ? <div className="text-xs text-destructive mt-1">{errors.value}</div> : null}
      </div>
      {isOpen(cell) ? (
        <div className="px-5 py-4 border-b border-border" data-id="S-04.E-21">
          <div className="mb-2 text-xs font-medium text-muted-foreground">
            値を変えずに確認済みにする
          </div>
          <Textarea
            rows={2}
            value={comment}
            placeholder="（任意）確かめた内容（例: 技術部門 田中氏に確認済み、特寸対応可）"
            aria-invalid={errors.comment ? true : undefined}
            onChange={(e) => setComment(e.target.value)}
          />
          {errors.comment ? (
            <div className="text-xs text-destructive mt-1">{errors.comment}</div>
          ) : null}
          <Button variant="outline" size="sm" className="mt-2" onClick={confirm}>
            確認済みにする
          </Button>
        </div>
      ) : null}
    </>
  );
}
