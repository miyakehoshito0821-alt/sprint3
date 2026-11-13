import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "引合書整理",
};

// 書体は 04-screens.md §3 の --font-body / --font-num（端末に入っている書体を使い、外から読み込まない）
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ja">
      <body>{children}</body>
    </html>
  );
}
