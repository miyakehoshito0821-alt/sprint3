"use client";

// S-04.E-29 確定解除のダイアログ（04-screens.md S-04、モック #S-04）。理由は必須（R-12-6）
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";

export function UnconfirmDialog({
  open,
  pending,
  error,
  onClose,
  onUnconfirm,
  onError,
}: {
  open: boolean;
  pending: boolean;
  error: string | null;
  onClose: () => void;
  onUnconfirm: (reason: string) => void;
  onError: (message: string) => void;
}) {
  const [reason, setReason] = useState("");

  function submit() {
    if (!reason.trim()) {
      onError("理由を入力してください");
      return;
    }
    onUnconfirm(reason.trim());
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent data-id="S-04.E-29">
        <DialogTitle>確定を解除しますか</DialogTitle>
        <DialogDescription>
          状態が確認中に戻ります。これまでの版は残ります。解除する理由を入力してください
        </DialogDescription>
        <Textarea
          rows={3}
          value={reason}
          placeholder="例: 顧客から数量の訂正メールが届いたため"
          aria-invalid={error ? true : undefined}
          onChange={(e) => setReason(e.target.value)}
        />
        {error ? <div className="text-xs text-destructive mt-1">{error}</div> : null}
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose render={<Button variant="outline" />}>キャンセル</DialogClose>
          <Button onClick={submit} disabled={pending}>
            解除する
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
