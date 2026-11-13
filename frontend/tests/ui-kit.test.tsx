// 04-screens.md §3「実装への転記」: モックの汎用クラスと shadcn/ui の部品は 1 対 1。
// 部品が描くクラスに、モックのそのクラスの @apply の中身がすべて入っていることを確かめる。
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const mock = readFileSync(
  resolve(import.meta.dirname, "../../docs/design/mocks/screens.html"),
  "utf-8",
).replace(/\/\*[\s\S]*?\*\//g, "");

// セレクタ（単独、またはカンマで並んだ中の 1 つ）に当たる @apply の語をすべて集める
function mockTokens(selector: string): string[] {
  const tokens: string[] = [];
  for (const m of mock.matchAll(/([^{}]+)\{\s*@apply ([^;]+);/g)) {
    const selectors = m[1].split(",").map((s) => s.trim());
    if (selectors.includes(selector)) tokens.push(...m[2].trim().split(/\s+/));
  }
  if (tokens.length === 0) throw new Error(`${selector} がモックに無い`);
  return tokens;
}

function classesOf(element: Element | null): string[] {
  if (!element) throw new Error("要素が無い");
  return (element.getAttribute("class") ?? "").split(/\s+/);
}

describe("shadcn/ui の部品がモックのクラスを写している", () => {
  it.each([
    ["default", ".btn-primary"],
    ["outline", ".btn-outline"],
    ["ghost", ".btn-ghost"],
    ["destructive", ".btn-destructive"],
  ] as const)("Button variant=%s は %s", (variant, selector) => {
    const { container } = render(<Button variant={variant}>x</Button>);
    expect(classesOf(container.firstElementChild)).toEqual(
      expect.arrayContaining(mockTokens(selector)),
    );
  });

  it("Button size=sm は .btn-sm", () => {
    const { container } = render(<Button size="sm">x</Button>);
    expect(classesOf(container.firstElementChild)).toEqual(
      expect.arrayContaining(mockTokens(".btn-sm")),
    );
  });

  it("Input は .input", () => {
    const { container } = render(<Input />);
    expect(classesOf(container.querySelector("input"))).toEqual(
      expect.arrayContaining(mockTokens(".input")),
    );
  });

  it("Label は .label", () => {
    const { container } = render(<Label>x</Label>);
    expect(classesOf(container.firstElementChild)).toEqual(
      expect.arrayContaining(mockTokens(".label")),
    );
  });

  it("Card 一式は .card / .card-head / .card-title / .card-body", () => {
    const { container } = render(
      <Card>
        <CardHeader>
          <CardTitle>t</CardTitle>
        </CardHeader>
        <CardContent>b</CardContent>
      </Card>,
    );
    expect(classesOf(container.querySelector("[data-slot=card]"))).toEqual(
      expect.arrayContaining(mockTokens(".card")),
    );
    expect(classesOf(container.querySelector("[data-slot=card-header]"))).toEqual(
      expect.arrayContaining(mockTokens(".card-head")),
    );
    expect(classesOf(container.querySelector("[data-slot=card-title]"))).toEqual(
      expect.arrayContaining(mockTokens(".card-title")),
    );
    expect(classesOf(container.querySelector("[data-slot=card-content]"))).toEqual(
      expect.arrayContaining(mockTokens(".card-body")),
    );
  });

  it.each([
    ["info", ".notice-info"],
    ["warn", ".notice-warn"],
  ] as const)("Alert variant=%s は %s", (variant, selector) => {
    const { container } = render(<Alert variant={variant}>x</Alert>);
    expect(classesOf(container.firstElementChild)).toEqual(
      expect.arrayContaining(mockTokens(selector)),
    );
  });
});
