import * as React from "react";
import { Input as InputPrimitive } from "@base-ui/react/input";
import { cn } from "cn";

// 04-screens.md §3: モックの .input と 1 対 1（ネイティブの select にも同じクラスを使う。モックの S-02.E-02）
export const inputClassName =
  "h-9 w-full rounded-md border border-input bg-card px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:border-ring disabled:opacity-60 disabled:bg-muted";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <InputPrimitive
      type={type}
      data-slot="input"
      className={cn(inputClassName, "aria-invalid:border-destructive", className)}
      {...props}
    />
  );
}

export { Input };
