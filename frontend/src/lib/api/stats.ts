// API-24 月次集計（07-api-ipo.md）
import { apiFetch } from "./client";

export type MonthStat = {
  month: string;
  case_count: number;
  confirmed_count: number;
  avg_minutes: number | null;
  on_time_rate: number | null;
  target_met: boolean | null;
};

export function getMonthlyStats(): Promise<{ months: MonthStat[] }> {
  return apiFetch("/stats/monthly");
}
