"use client";

// S-04.E-23 確定の確認ダイアログ（04-screens.md S-04、モック #S-04）
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";

export function ConfirmDialog({
  open,
  lineCount,
  nextVersion,
  pending,
  onClose,
  onConfirm,
}: {
  open: boolean;
  lineCount: number;
  nextVersion: number;
  pending: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent data-id="S-04.E-23">
        <DialogTitle>確定しますか</DialogTitle>
        <DialogDescription>
          品目 {lineCount} 行を v{nextVersion}{" "}
          として確定します。確定した版は読み取り専用になり、Excel をダウンロードできるようになります
        </DialogDescription>
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose render={<Button variant="outline" />}>キャンセル</DialogClose>
          <Button onClick={onConfirm} disabled={pending}>
            確定する
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
