"use client";

// S-03 案件情報（E-02〜E-04, E-06, E-24）
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/components/toast";
import type { CaseWithRerun } from "@/lib/api/cases";
import { updateCase } from "@/lib/api/case-detail";
import { ApiError } from "@/lib/api/client";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import { dueDateOf } from "@/lib/format";

const EDITABLE = new Set(["未実行", "確認中", "失敗"]);
const FIELD_ERRORS = new Set(["E-VALIDATION", "E-DUPLICATE-NAME"]);

export function lockReason(status: string): string {
  if (status === "実行中") return "実行中は変更できません";
  if (status === "確定済み") return "確定済みの案件は、確定を解除すると変更できます";
  return "";
}

export function CaseInfo({ summary, onSaved }: { summary: CaseWithRerun; onSaved: () => void }) {
  const toast = useToast();
  const handleError = useApiErrorHandler();
  const [name, setName] = useState(summary.name);
  const [received, setReceived] = useState(summary.received_date);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const editable = EDITABLE.has(summary.status);

  async function save() {
    setPending(true);
    setError(null);
    try {
      await updateCase(summary.id, summary.version, name, received);
      toast("案件情報を保存しました");
      onSaved();
    } catch (caught) {
      if (caught instanceof ApiError && FIELD_ERRORS.has(caught.code)) setError(caught.message);
      else handleError(caught);
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>案件情報</CardTitle>
      </CardHeader>
      <CardContent>
        <Label htmlFor="d-name">案件名</Label>
        <Input
          id="d-name"
          className="mt-1.5"
          value={name}
          disabled={!editable}
          onChange={(e) => setName(e.target.value)}
          data-id="S-03.E-02"
        />
        {error ? (
          <div className="text-xs text-destructive mt-1" data-id="S-03.E-24">
            {error}
          </div>
        ) : null}
        <Label htmlFor="d-recv" className="mt-4 block">
          受領日
        </Label>
        <Input
          id="d-recv"
          type="date"
          className="mt-1.5"
          value={received}
          disabled={!editable}
          onChange={(e) => setReceived(e.target.value)}
          data-id="S-03.E-03"
        />
        <div className="mt-4 text-sm">
          <span className="text-muted-foreground">回答期限</span>{" "}
          <span className="num ml-2 font-medium" data-id="S-03.E-04">
            {received ? dueDateOf(received) : "—"}
          </span>
          <span className="ml-1 text-xs text-muted-foreground">
            （受領日の翌日から土日を除いて 3 日目）
          </span>
        </div>
        <div className="mt-4 flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!editable || pending}
            onClick={save}
            data-id="S-03.E-06"
          >
            変更を保存
          </Button>
          <span className="text-xs text-muted-foreground">{lockReason(summary.status)}</span>
        </div>
      </CardContent>
    </Card>
  );
}
