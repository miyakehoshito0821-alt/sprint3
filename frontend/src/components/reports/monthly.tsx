"use client";

// S-05 月次集計（04-screens.md S-05、モック #S-05）
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/lib/api/client";
import { getMonthlyStats, type MonthStat } from "@/lib/api/stats";
import { useApiErrorHandler } from "@/lib/api/use-api-error";
import { formatElapsed } from "@/lib/format";

export function MonthlyView() {
  const handleError = useApiErrorHandler();
  const [months, setMonths] = useState<MonthStat[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    getMonthlyStats()
      .then((body) => active && setMonths(body.months))
      .catch((caught: unknown) => {
        if (!active) return;
        if (caught instanceof ApiError && caught.code === "E-UNAUTHORIZED") {
          handleError(caught);
          return;
        }
        setFailed(true); // S-05.E-06
      });
    return () => {
      active = false;
    };
  }, [handleError]);

  return (
    <div>
      <h1 className="text-xl font-semibold" data-id="S-05.E-04">
        月次集計
      </h1>
      <p className="mt-1 mb-5 text-muted-foreground">
        受領日の月ごとに数えています。作業時間と期限遵守率は、確定した案件だけで計算します
      </p>
      <Card className="overflow-hidden">
        {failed ? (
          <div className="px-6 py-14 text-center text-judge-warn-foreground" data-id="S-05.E-06">
            集計を取得できませんでした。再読み込みしてください
          </div>
        ) : months === null ? (
          <div className="px-6 py-14 text-center text-muted-foreground" data-id="S-05.E-05">
            読み込み中…
          </div>
        ) : months.length === 0 ? (
          <div className="px-6 py-14 text-center text-muted-foreground" data-id="S-05.E-03">
            集計できる案件がまだありません
          </div>
        ) : (
          <Table data-id="S-05.E-01">
            <TableHeader>
              <TableRow>
                <TableHead>月</TableHead>
                <TableHead className="text-right">件数</TableHead>
                <TableHead className="text-right">確定</TableHead>
                <TableHead className="text-right">平均作業時間</TableHead>
                <TableHead className="text-right">期限遵守率</TableHead>
                <TableHead>目標 95%</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {months.map((m) => (
                <TableRow key={m.month}>
                  <TableCell className="num font-medium">{m.month}</TableCell>
                  <TableCell className="num text-right">{m.case_count}</TableCell>
                  <TableCell className="num text-right">{m.confirmed_count}</TableCell>
                  <TableCell className="num text-right">
                    {m.avg_minutes === null ? "—" : formatElapsed(m.avg_minutes)}
                  </TableCell>
                  <TableCell className="num text-right">
                    {m.on_time_rate === null ? "—" : `${m.on_time_rate}%`}
                  </TableCell>
                  <TableCell data-id="S-05.E-02">
                    {m.target_met === null ? (
                      "—"
                    ) : m.target_met ? (
                      <Badge variant="secondary">達成</Badge>
                    ) : (
                      <Badge variant="warn">未達</Badge>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
