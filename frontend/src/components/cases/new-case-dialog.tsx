"use client";

// S-02.E-11 新規案件ダイアログ（04-screens.md S-02。E-24・E-25 顧客名）
import { useRouter } from "next/navigation";
import { useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { createCase, uploadDocuments } from "@/lib/api/cases";
import { ApiError } from "@/lib/api/client";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import {
  CUSTOMER_NOTE,
  CUSTOMER_PLACEHOLDER,
  customerLines,
  isCustomerError,
} from "@/lib/customers";
import { checkFiles } from "@/lib/documents";
import { dueDateOf, todayIso } from "@/lib/format";
import { useToast } from "@/components/toast";

const FIELD_ERROR_CODES = new Set(["E-VALIDATION", "E-DUPLICATE-NAME"]);

export function NewCaseDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const router = useRouter();
  const toast = useToast();
  const handleError = useApiErrorHandler();
  const [name, setName] = useState("");
  const [received, setReceived] = useState(todayIso);
  const [files, setFiles] = useState<File[]>([]);
  const [customers, setCustomers] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [customerError, setCustomerError] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function addFiles(added: File[]) {
    const problem = checkFiles(added, files.length);
    setFileError(problem);
    if (!problem) setFiles((current) => [...current, ...added]);
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    addFiles([...event.dataTransfer.files]);
  }

  async function submit() {
    setPending(true);
    setError(null);
    setCustomerError(null);
    let created: { id: string; version: number } | null = null;
    try {
      created = (await createCase(name, received, customerLines(customers))).case;
    } catch (caught) {
      setPending(false);
      if (caught instanceof ApiError && FIELD_ERROR_CODES.has(caught.code)) {
        if (isCustomerError(caught.details)) setCustomerError(caught.message);
        else setError(caught.message);
        return;
      }
      handleError(caught);
      return;
    }
    if (files.length > 0) {
      try {
        await uploadDocuments(created.id, created.version, files);
      } catch (caught) {
        // 案件はできている。書類は S-03 から足し直せる
        if (caught instanceof ApiError) toast(caught.message);
        else handleError(caught);
      }
    }
    router.push(`/cases/${created.id}`);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-id="S-02.E-11">
        <DialogTitle>新規案件</DialogTitle>
        <DialogDescription>
          案件名と、顧客から引合を受け取った日を入れてください。書類はあとから足すこともできます
        </DialogDescription>
        <Label htmlFor="c-name">案件名</Label>
        <Input
          id="c-name"
          className="mt-1.5"
          placeholder="例: EPC-F 社 プラント配管 2026-11"
          value={name}
          onChange={(e) => setName(e.target.value)}
          data-id="S-02.E-12"
        />
        {error ? (
          <div className="text-xs text-destructive mt-1" data-id="S-02.E-17">
            {error}
          </div>
        ) : null}
        <Label htmlFor="c-recv" className="mt-4 block">
          受領日
        </Label>
        <Input
          id="c-recv"
          type="date"
          className="mt-1.5"
          value={received}
          onChange={(e) => setReceived(e.target.value)}
          data-id="S-02.E-13"
        />
        <div className="mt-2 text-sm" data-id="S-02.E-14">
          <span className="text-muted-foreground">回答期限</span>{" "}
          <span className="num ml-2 font-medium">{received ? dueDateOf(received) : "—"}</span>
        </div>
        <Label htmlFor="c-cust" className="mt-4 block">
          顧客名（任意）
        </Label>
        <Textarea
          id="c-cust"
          rows={2}
          className="mt-1.5"
          placeholder={CUSTOMER_PLACEHOLDER}
          value={customers}
          onChange={(e) => setCustomers(e.target.value)}
          data-id="S-02.E-24"
        />
        <div className="mt-1 text-xs text-muted-foreground">{CUSTOMER_NOTE}</div>
        {customerError ? (
          <div className="text-xs text-destructive mt-1" data-id="S-02.E-25">
            {customerError}
          </div>
        ) : null}
        <label
          className="dropzone mt-4 block cursor-pointer"
          data-id="S-02.E-15"
          onDragOver={(e) => e.preventDefault()}
          onDrop={onDrop}
        >
          書類一式をここにドロップ（任意）<div className="mt-1 text-xs">.xlsx / .pdf / .eml</div>
          <input
            type="file"
            multiple
            accept=".xlsx,.pdf,.eml"
            className="sr-only"
            onChange={(e) => {
              addFiles([...(e.target.files ?? [])]);
              e.target.value = "";
            }}
          />
        </label>
        {files.length > 0 ? (
          <div className="mt-2 text-xs text-muted-foreground" data-id="S-02.E-23">
            {files.length} 件: {files.map((f) => f.name).join("、")}
          </div>
        ) : null}
        {fileError ? <div className="text-xs text-destructive mt-1">{fileError}</div> : null}
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose render={<Button variant="outline" />}>キャンセル</DialogClose>
          <Button onClick={submit} disabled={pending} data-id="S-02.E-16">
            登録
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
