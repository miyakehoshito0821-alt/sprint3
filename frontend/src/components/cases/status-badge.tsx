// S-02.E-06 状態バッジ（S-03.E-05 も同じ）。モックの statusBadge と同じ色の割り当て
import { Badge } from "@/components/ui/badge";
import type { CaseSummary } from "@/lib/api/cases";

const VARIANT = {
  未実行: "outline",
  実行中: "default",
  確認中: "secondary",
  失敗: "warn",
  確定済み: "outline",
} as const;

export function StatusBadge({ summary }: { summary: CaseSummary }) {
  let label: string = summary.status;
  if (summary.status === "確認中" && summary.no_items) label = "確認中（品目なし）";
  if (summary.status === "確定済み" && summary.latest_version_no) {
    label = `確定済み v${summary.latest_version_no}`;
  }
  return <Badge variant={VARIANT[summary.status]}>{label}</Badge>;
}

export function DeadlineBadge({ badge }: { badge: CaseSummary["deadline_badge"] }) {
  if (badge === "期限内") return <Badge variant="secondary">期限内</Badge>;
  if (badge === "期限超過") return <Badge variant="warn">期限超過</Badge>;
  return null;
}
