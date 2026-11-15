"use client";

// S-03.E-19 再実行の確認ダイアログ（04-screens.md S-03、R-08-3）
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";

export function RerunDialog({
  open,
  onClose,
  onConfirm,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent data-id="S-03.E-19">
        <DialogTitle>再実行しますか</DialogTitle>
        <DialogDescription>
          再実行すると手修正の内容が破棄されます。エージェントは書類一式を最初から読み直します
        </DialogDescription>
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose render={<Button variant="outline" />}>キャンセル</DialogClose>
          <Button onClick={onConfirm}>再実行する</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
