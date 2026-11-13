"use client";

// S-03 書類（E-07〜E-11, E-23）
import { useState, type DragEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { uploadDocuments, type CaseWithRerun, type DocumentView } from "@/lib/api/cases";
import { removeDocument } from "@/lib/api/case-detail";
import { ApiError } from "@/lib/api/client";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import { partitionFiles } from "@/lib/documents";
import { formatSize } from "@/lib/format";
import { cn } from "@/lib/utils";

const EDITABLE = new Set(["未実行", "確認中", "失敗"]);
const UPLOAD_ERRORS = new Set([
  "E-VALIDATION",
  "E-TOO-MANY-FILES",
  "E-FILE-TOO-LARGE",
  "E-UNSUPPORTED-FILE",
]);

export function kindLabel(document: DocumentView): string {
  const dot = document.file_name.lastIndexOf(".");
  const extension = dot >= 0 ? document.file_name.slice(dot).toLowerCase() : "";
  if (document.parent_document_id) return `${extension}（.eml の添付）`;
  if (document.is_scanned) return `${extension}（スキャン）`;
  return extension;
}

function ReadStatus({ document }: { document: DocumentView }) {
  if (document.read_status === "スキップ") {
    return (
      <Badge variant="check">スキップ（{document.skip_reason ?? "対応しない形式の添付"}）</Badge>
    );
  }
  if (document.read_status === "読込失敗") return <Badge variant="warn">開けません</Badge>;
  return <span className="text-muted-foreground">{document.read_status}</span>;
}

export function DocumentsPanel({
  summary,
  documents,
  onChanged,
}: {
  summary: CaseWithRerun;
  documents: DocumentView[];
  onChanged: () => void;
}) {
  const handleError = useApiErrorHandler();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const editable = EDITABLE.has(summary.status) && !pending;
  const uploaded = documents.filter((d) => !d.parent_document_id).length;

  async function add(files: File[]) {
    const { accepted, error: problem } = partitionFiles(files, uploaded);
    setError(problem);
    if (accepted.length === 0) return;
    setPending(true);
    try {
      await uploadDocuments(summary.id, summary.version, accepted);
      onChanged();
    } catch (caught) {
      if (caught instanceof ApiError && UPLOAD_ERRORS.has(caught.code)) setError(caught.message);
      else handleError(caught);
    } finally {
      setPending(false);
    }
  }

  async function remove(documentId: string) {
    setPending(true);
    try {
      await removeDocument(summary.id, documentId, summary.version);
      onChanged();
    } catch (caught) {
      handleError(caught);
    } finally {
      setPending(false);
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    if (editable) void add([...event.dataTransfer.files]);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>書類</CardTitle>
        <span className="text-xs text-muted-foreground">
          .xlsx / .pdf / .eml ・ 1 ファイル 20MB まで ・ 20 ファイルまで
        </span>
      </CardHeader>
      <CardContent>
        {summary.needs_rerun ? (
          <Alert variant="warn" className="mb-3" data-id="S-03.E-11">
            書類が変更されたため再実行が必要です。再実行が完了するまで確定できません
          </Alert>
        ) : null}
        {error ? (
          <div className="text-xs text-destructive mt-1 mb-2" data-id="S-03.E-10">
            {error}
          </div>
        ) : null}
        <div
          className={cn("dropzone mb-3", !editable && "opacity-50")}
          onDragOver={(e) => e.preventDefault()}
          onDrop={onDrop}
          data-id="S-03.E-07"
        >
          ここに書類をドロップ、または{" "}
          <Button
            variant="outline"
            size="sm"
            className="ml-1"
            disabled={!editable}
            render={<label />}
            nativeButton={false}
          >
            ファイルを選ぶ
            <input
              type="file"
              multiple
              accept=".xlsx,.pdf,.eml"
              className="sr-only"
              disabled={!editable}
              onChange={(e) => {
                void add([...(e.target.files ?? [])]);
                e.target.value = "";
              }}
            />
          </Button>
        </div>
        <Table data-id="S-03.E-08">
          <TableHeader>
            <TableRow>
              <TableHead>ファイル名</TableHead>
              <TableHead>形式</TableHead>
              <TableHead className="text-right">サイズ</TableHead>
              <TableHead>読み込み</TableHead>
              <TableHead className="w-16" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {documents.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="py-6 text-center text-muted-foreground">
                  書類はまだありません
                </TableCell>
              </TableRow>
            ) : (
              documents.map((d) => (
                <TableRow key={d.id}>
                  <TableCell className="font-medium">{d.file_name}</TableCell>
                  <TableCell className="text-muted-foreground">{kindLabel(d)}</TableCell>
                  <TableCell className="num text-right">{formatSize(d.size_bytes)}</TableCell>
                  <TableCell data-id="S-03.E-23">
                    <ReadStatus document={d} />
                  </TableCell>
                  <TableCell className="text-right">
                    {d.parent_document_id ? null : (
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={!editable}
                        onClick={() => void remove(d.id)}
                        data-id="S-03.E-09"
                      >
                        外す
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
