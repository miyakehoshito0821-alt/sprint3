import { redirect } from "next/navigation";

// 入口。ログイン後の最初の画面は S-02 案件一覧（ログインしていなければ S-00 が S-01 へ移す）
export default function Home() {
  redirect("/cases");
}
