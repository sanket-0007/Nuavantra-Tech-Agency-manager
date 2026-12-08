import { forwardRef, type InputHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, invalid, ...props }, ref) => (
    <input
      ref={ref}
      aria-invalid={invalid || undefined}
      className={cn(
        "flex h-11 w-full rounded-lg border bg-white px-3.5 text-sm text-slate-900 placeholder:text-slate-400 focus-ring dark:bg-slate-950 dark:text-slate-100",
        invalid
          ? "border-red-500 dark:border-red-500"
          : "border-slate-300 dark:border-slate-700",
        className
      )}
      {...props}
    />
  )
);
Input.displayName = "Input";
