// 画面の表示の決まり（04-screens.md）。

/** 経過時間 h:mm（S-02.E-07、R-04-6）。 */
export function formatElapsed(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}

function toIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** 回答期限（R-02-5）。受領日の翌日から土日を除いて 3 日目。画面内のその場の計算（S-02.E-14）。 */
export function dueDateOf(receivedDate: string): string {
  const day = new Date(`${receivedDate}T00:00:00`);
  let counted = 0;
  while (counted < 3) {
    day.setDate(day.getDate() + 1);
    const weekday = day.getDay();
    if (weekday !== 0 && weekday !== 6) counted += 1;
  }
  return toIso(day);
}

/** 今日（端末の日付。日本の事務所の PC を前提にする）。 */
export function todayIso(): string {
  return toIso(new Date());
}
