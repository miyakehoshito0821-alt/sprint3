import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";

// 04-screens.md §3: モックの .notice-info / .notice-warn と 1 対 1
const alertVariants = cva("rounded-md border px-4 py-3 text-sm flex gap-3 items-start", {
  variants: {
    variant: {
      info: "border-border bg-secondary text-secondary-foreground",
      warn: "border-destructive/30 bg-judge-warn text-judge-warn-foreground",
    },
  },
  defaultVariants: {
    variant: "info",
  },
});

function Alert({
  className,
  variant,
  ...props
}: React.ComponentProps<"div"> & VariantProps<typeof alertVariants>) {
  return (
    <div
      data-slot="alert"
      role="alert"
      className={cn(alertVariants({ variant }), className)}
      {...props}
    />
  );
}

export { Alert };
