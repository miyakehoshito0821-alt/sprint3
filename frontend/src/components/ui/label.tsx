"use client";

import * as React from "react";
import { cn } from "cn";

// 04-screens.md §3: モックの .label と 1 対 1
function Label({ className, ...props }: React.ComponentProps<"label">) {
  return <label data-slot="label" className={cn("text-sm font-medium", className)} {...props} />;
}

export { Label };
