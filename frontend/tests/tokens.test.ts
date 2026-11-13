// 04-screens.md §3「実装への転記」: モックの :root の CSS 変数を、値と名前をそのまま globals.css に写す。
// 製品の部品（.cell-* / .mark-* / .remain* / .dropzone / .tab*）はクラスの中身をそのまま写す。
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const mock = readFileSync(
  resolve(import.meta.dirname, "../../docs/design/mocks/screens.html"),
  "utf-8",
);
const css = readFileSync(resolve(import.meta.dirname, "../src/app/globals.css"), "utf-8");

// 数としての一致を見る（整形で 0.30 が 0.3 になっても同じ値）
function normalize(value: string): string {
  return value.trim().replace(/\d*\.?\d+/g, (n) => String(Number(n)));
}

function rootVariables(source: string): Record<string, string> {
  const block = source.match(/:root\s*\{([^}]*)\}/);
  if (!block) throw new Error(":root が見つからない");
  const vars: Record<string, string> = {};
  for (const m of block[1].matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) vars[m[1]] = normalize(m[2]);
  return vars;
}

function ruleBody(source: string, selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const m = source.match(new RegExp(`(?:^|[\\s,}])${escaped}\\s*\\{([^}]*)\\}`, "m"));
  if (!m) throw new Error(`${selector} が見つからない`);
  return normalize(m[1].replace(/\s+/g, " "));
}

describe("デザイントークン（04-screens.md §3）", () => {
  it("globals.css の :root がモックの :root と同じ名前・同じ値を持つ", () => {
    expect(rootVariables(css)).toEqual(rootVariables(mock));
  });

  it.each([
    ".cell",
    ".cell-ok",
    ".cell-check",
    ".cell-warn",
    ".cell-done",
    ".cell-selected",
    ".mark-auto",
    ".mark-manual",
    ".remain",
    ".remain-num",
    ".dropzone",
    ".tab",
    ".tab-active",
    ".num",
  ])("製品の部品 %s の中身がモックと同じ", (selector) => {
    expect(ruleBody(css, selector)).toBe(ruleBody(mock, selector));
  });
});
