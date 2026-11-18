"use client";

// S-04.E-16〜E-19, E-22, E-28, E-31 サイドパネル（04-screens.md S-04、モック #S-04）
import Image from "next/image";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import {
  FIELD_LABELS,
  pageImageUrl,
  type Citation,
  type FieldCell,
  type FieldDetail,
  type ItemLine,
} from "@/lib/api/items";

const MARK_STYLE = {
  background: "var(--judge-check)",
  color: "var(--foreground)",
  padding: "0 2px",
};

export function JudgementBadge({ cell }: { cell: FieldCell }) {
  if (cell.confirmed) return <Badge variant="outline">確認済み</Badge>;
  if (cell.judgement === "warn") return <Badge variant="warn">警告</Badge>;
  if (cell.judgement === "check") return <Badge variant="check">要確認</Badge>;
  return <Badge variant="secondary">OK</Badge>;
}

function kindOf(fileName: string): string {
  const extension = fileName.toLowerCase().split(".").pop() ?? "";
  return ["pdf", "xlsx", "eml"].includes(extension) ? extension : "";
}

function PdfPage({ citation }: { citation: Citation }) {
  const [failed, setFailed] = useState(false);
  if (citation.page === null) return null;
  if (failed) {
    return <div className="text-xs text-destructive">原本のページを表示できません</div>;
  }
  return (
    // API-16 の画像はログインが要るので最適化を通さない（image.md「unoptimized」）。長辺 1600px
    <Image
      src={pageImageUrl(citation.document_id, citation.page)}
      alt={`${citation.file_name} の ${citation.page} ページ`}
      width={1600}
      height={1600}
      unoptimized
      className="h-auto w-full rounded-sm border border-border bg-card"
      onError={() => setFailed(true)}
    />
  );
}

/** E-17 の引用元 1 つ（R-09-1〜R-09-3） */
function CitationPreview({ citation }: { citation: Citation }) {
  const kind = citation.kind || kindOf(citation.file_name);
  if (kind === "xlsx") {
    const [sheet, cellRef] = citation.location.split("!");
    return (
      <div className="rounded-md border border-border bg-muted p-3 mb-2 text-xs">
        <div className="mb-2 text-muted-foreground">{citation.file_name}</div>
        <div>
          シート <b>{sheet}</b> ・ セル <b className="num">{cellRef ?? ""}</b>
        </div>
        <div className="mt-1">
          セルの値:{" "}
          <span className="num rounded-sm bg-card border border-border px-1.5 py-0.5">
            {citation.text_snippet || "（空）"}
          </span>
        </div>
      </div>
    );
  }
  if (kind === "pdf") {
    return (
      <div className="rounded-md border border-border bg-muted p-3 mb-2">
        <div className="mb-2 flex justify-between gap-2 text-xs text-muted-foreground">
          <span>{citation.file_name}</span>
          <span>{citation.location}</span>
        </div>
        {citation.text_snippet ? (
          <div className="mb-2 rounded-sm bg-card p-3 text-[11px] leading-5 text-muted-foreground border border-border">
            <div>…</div>
            <div>
              <mark style={MARK_STYLE}>{citation.text_snippet}</mark>
            </div>
            <div>…</div>
          </div>
        ) : null}
        <PdfPage citation={citation} />
      </div>
    );
  }
  return (
    <div className="rounded-md border border-border bg-muted p-3 mb-2 text-xs">
      <div className="mb-2 text-muted-foreground">
        {`${citation.file_name} ・ ${citation.location}`}
      </div>
      <div className="leading-5">
        … <mark style={MARK_STYLE}>{citation.text_snippet}</mark> …
      </div>
    </div>
  );
}

function historyText(history: FieldDetail["histories"][number]): string {
  if (history.action_type === "confirm") {
    return history.comment ? `確認済み: ${history.comment}` : "確認済み（コメントなし）";
  }
  const reason = history.comment ? `（理由: ${history.comment}）` : "";
  return `手修正 ${history.before_value || "（空欄）"} → ${history.after_value || "（空欄）"}${reason}`;
}

const Section = ({
  id,
  title,
  children,
}: {
  id?: string;
  title: string;
  children: React.ReactNode;
}) => (
  <div className="px-5 py-4 border-b border-border" data-id={id}>
    <div className="mb-1 text-xs font-medium text-muted-foreground">{title}</div>
    {children}
  </div>
);

export function SidePanel({
  line,
  cell,
  detail,
  failed,
  editor,
}: {
  line: ItemLine | null;
  cell: FieldCell | null;
  detail: FieldDetail | null;
  failed: boolean;
  /** E-20・E-30・E-21（確認中だけ）。E-19 と E-31 のあいだに出す */
  editor?: React.ReactNode;
}) {
  if (!line || !cell) {
    return (
      <div className="p-6 text-muted-foreground">
        セルを選ぶと、原本の該当箇所・判定の理由・履歴がここに出ます。
        <div className="mt-2 text-xs">ダブルクリックで値を直せます</div>
      </div>
    );
  }
  const shown = cell;
  return (
    <>
      <div className="border-b border-border px-5 py-3">
        <div className="text-xs text-muted-foreground">
          No {line.line_no} ・ {FIELD_LABELS[cell.field_name]}
        </div>
        <div className="mt-1 flex items-center gap-2">
          <span className="num text-lg font-semibold">{shown.value || "（空欄）"}</span>
          <JudgementBadge cell={shown} />
        </div>
        {shown.inch_original ? (
          <div className="mt-1 text-xs text-muted-foreground" data-id="S-04.E-28">
            原本の表記: <span className="num">{shown.inch_original}</span> → mm に換算
          </div>
        ) : null}
      </div>
      {failed ? (
        <div className="px-5 py-4 text-sm text-destructive">詳細を読み込めませんでした</div>
      ) : !detail ? (
        <div className="px-5 py-4 text-sm text-muted-foreground">読み込み中…</div>
      ) : (
        <>
          <div className="px-5 py-4 border-b border-border" data-id="S-04.E-17">
            <div className="mb-2 text-xs font-medium text-muted-foreground">引用元</div>
            {line.is_manually_added ? (
              <div className="text-muted-foreground">
                {line.source_label}。原本の引用元はありません
              </div>
            ) : (
              <>
                {detail.citations.map((citation, index) => (
                  <CitationPreview key={`c${index}`} citation={citation} />
                ))}
                {detail.conflicts.map((conflict) => (
                  <CitationPreview
                    key={conflict.candidate_id}
                    citation={{ ...conflict, kind: kindOf(conflict.file_name) }}
                  />
                ))}
              </>
            )}
          </div>
          {shown.reason && shown.judgement !== "ok" ? (
            <Section id="S-04.E-18" title="判定の理由">
              <div>{shown.reason}</div>
            </Section>
          ) : null}
          {detail.field.auto_fixed_from !== null ? (
            <Section id="S-04.E-19" title="自動修正">
              <div className="num">
                <s className="text-muted-foreground">
                  {detail.field.auto_fixed_from || "（空欄）"}
                </s>{" "}
                → <b>{shown.value || "（空欄）"}</b>
              </div>
              {detail.field.auto_fix_reason ? (
                <div className="mt-1 text-xs text-muted-foreground">
                  {detail.field.auto_fix_reason}
                </div>
              ) : null}
            </Section>
          ) : null}
          {editor}
          {detail.field.confirmed_comment ? (
            <Section id="S-04.E-31" title="確認済みのコメント">
              <div>{detail.field.confirmed_comment}</div>
            </Section>
          ) : null}
          <div className="px-5 py-4" data-id="S-04.E-22">
            <div className="mb-1 text-xs font-medium text-muted-foreground">この項目の履歴</div>
            {detail.histories.length ? (
              detail.histories.map((history, index) => (
                <div key={index} className="text-xs mb-1">
                  <span className="num text-muted-foreground">
                    {formatDateTime(history.created_at)}
                  </span>{" "}
                  {history.user_name} ・ {historyText(history)}
                </div>
              ))
            ) : (
              <div className="text-xs text-muted-foreground">
                手修正・確認済みの履歴はありません
              </div>
            )}
          </div>
        </>
      )}
    </>
  );
}
