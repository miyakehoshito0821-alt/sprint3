import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";

// 04-screens.md §3: モックの .badge-secondary / .badge-primary / .badge-outline / .badge-warn / .badge-check と 1 対 1
const badgeVariants = cva(
  "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      variant: {
        secondary: "border-transparent bg-secondary text-secondary-foreground",
        default: "border-transparent bg-primary text-primary-foreground",
        outline: "border-border text-foreground",
        warn: "border-transparent bg-judge-warn text-judge-warn-foreground",
        check: "border-transparent bg-judge-check text-judge-check-foreground",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

function Badge({
  className,
  variant,
  ...props
}: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return (
    <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
