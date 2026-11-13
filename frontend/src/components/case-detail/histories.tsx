// S-03 確定の履歴（E-20）と実行の履歴（E-21）
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { RunHistory, VersionHistory } from "@/lib/api/case-detail";
import { formatDateTime } from "@/lib/format";
import { failureReason } from "@/lib/messages";

export function VersionHistoryCard({ versions }: { versions: VersionHistory[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>確定の履歴</CardTitle>
      </CardHeader>
      <CardContent data-id="S-03.E-20">
        {versions.length === 0 ? (
          <div className="text-muted-foreground">まだ確定していません</div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>版</TableHead>
                <TableHead>確定日時</TableHead>
                <TableHead>確定者</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {versions.flatMap((v) => [
                <TableRow key={`v${v.version_no}`}>
                  <TableCell className="num font-medium">v{v.version_no}</TableCell>
                  <TableCell className="num">{formatDateTime(v.confirmed_at)}</TableCell>
                  <TableCell>{v.confirmed_by_name}</TableCell>
                </TableRow>,
                v.unconfirm_reason && v.unconfirmed_at ? (
                  <TableRow key={`u${v.version_no}`}>
                    <TableCell />
                    <TableCell colSpan={2} className="text-xs text-muted-foreground">
                      確定を解除: {v.unconfirm_reason}（{formatDateTime(v.unconfirmed_at)}{" "}
                      {v.unconfirmed_by_name}）
                    </TableCell>
                  </TableRow>
                ) : null,
              ])}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}

function runResult(run: RunHistory): string {
  if (run.status === "失敗" && run.failure_code) {
    return `失敗: ${failureReason(run.failure_code, run.failure_detail)}`;
  }
  return run.status;
}

export function RunHistoryCard({ runs }: { runs: RunHistory[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>実行の履歴</CardTitle>
      </CardHeader>
      <CardContent data-id="S-03.E-21">
        {runs.length === 0 ? (
          <div className="text-muted-foreground">まだ実行していません</div>
        ) : (
          runs.map((run) => (
            <div key={run.id} className="mb-3 last:mb-0">
              <div className="num text-xs">{run.id}</div>
              <div className="text-xs text-muted-foreground">
                {formatDateTime(run.started_at)} 〜{" "}
                {run.finished_at ? formatDateTime(run.finished_at) : "—"} ・ {run.phase} ・{" "}
                {runResult(run)}
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}
