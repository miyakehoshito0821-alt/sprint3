"use client";

// S-02.E-18 削除の確認ダイアログ。S-03.E-22 からも同じものを開く（04-screens.md、F-15）
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { deleteCase } from "@/lib/api/cases";
import { useApiErrorHandler } from "@/lib/api/use-api-error";

export function DeleteCaseDialog({
  target,
  onClose,
  onDeleted,
}: {
  target: { id: string; name: string } | null;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const handleError = useApiErrorHandler();
  const [pending, setPending] = useState(false);

  async function confirm() {
    if (!target) return;
    setPending(true);
    try {
      await deleteCase(target.id);
      onDeleted();
    } catch (caught) {
      handleError(caught);
    } finally {
      setPending(false);
      onClose();
    }
  }

  return (
    <Dialog open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent data-id="S-02.E-18">
        <DialogTitle>案件を削除しますか</DialogTitle>
        <DialogDescription>
          「{target?.name}
          」を削除します。原本の書類、抽出結果、修正と確定の履歴、すべての実行のトレースもまとめて消え、元に戻せません
        </DialogDescription>
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose render={<Button variant="outline" />}>キャンセル</DialogClose>
          <Button variant="destructive" onClick={confirm} disabled={pending}>
            削除する
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
