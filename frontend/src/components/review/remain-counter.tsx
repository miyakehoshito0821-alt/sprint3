"use client";

// S-04.E-03〜E-05, E-08, E-09 確定まで残り（シグネチャ要素）と確定ボタン（04-screens.md S-04、モック #S-04）
import { Button } from "@/components/ui/button";
import type { Counters } from "@/lib/api/items";

/** 確定できない理由（E-09。R-12-1〜R-12-3）。確定できるなら null */
export function blockedReason(counts: Counters, needsRerun: boolean, lineCount: number) {
  const remaining = counts.warn + counts.check;
  if (remaining > 0) {
    return `要確認・警告が ${remaining} 件残っています。値を直すか「確認済み」にすると確定できます`;
  }
  if (needsRerun) return "書類が変更されたため、再実行が完了するまで確定できません";
  if (lineCount === 0) return "品目が 0 行のままでは確定できません";
  return null;
}

export function RemainCounter({
  counts,
  needsRerun,
  lineCount,
  onConfirm,
}: {
  counts: Counters;
  needsRerun: boolean;
  lineCount: number;
  onConfirm?: () => void;
}) {
  const remaining = counts.warn + counts.check;
  const blocked = blockedReason(counts, needsRerun, lineCount);
  return (
    <div className="remain" data-id="S-04.E-03" title={blocked ?? undefined}>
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
      <div className={remaining ? "remain-num" : "remain-num text-primary"}>{remaining}</div>
      <Button disabled={blocked !== null} onClick={onConfirm} data-id="S-04.E-08">
        確定する
      </Button>
    </div>
  );
}
