import type { ReactNode } from "react";

type BadgeVariant = "accent" | "success" | "warning" | "error" | "neutral";
type BadgeSize = "sm" | "md";

const variantClasses: Record<BadgeVariant, string> = {
  accent:
    "bg-accent-100 text-accent-700 border-accent-200 dark:bg-accent-900/30 dark:text-accent-300 dark:border-accent-800",
  success:
    "bg-green-100 text-green-800 border-green-200 dark:bg-green-900/30 dark:text-green-300 dark:border-green-800",
  warning:
    "bg-yellow-100 text-yellow-800 border-yellow-200 dark:bg-yellow-900/30 dark:text-yellow-300 dark:border-yellow-800",
  error:
    "bg-red-100 text-red-800 border-red-200 dark:bg-red-900/30 dark:text-red-300 dark:border-red-800",
  neutral:
    "bg-gray-100 text-gray-800 border-gray-200 dark:bg-dark-hover dark:text-gray-300 dark:border-dark-border",
};

const dotClasses: Record<BadgeVariant, string> = {
  accent: "bg-accent-500",
  success: "bg-green-500",
  warning: "bg-yellow-500",
  error: "bg-red-500",
  neutral: "bg-gray-500",
};

const sizeClasses: Record<BadgeSize, string> = {
  sm: "px-2 py-0.5 text-xs",
  md: "px-2.5 py-1 text-xs",
};

export function Badge({
  children,
  variant = "neutral",
  size = "md",
  withDot = false,
  className = "",
}: {
  children: ReactNode;
  variant?: BadgeVariant;
  size?: BadgeSize;
  withDot?: boolean;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold tracking-wide ${variantClasses[variant]} ${sizeClasses[size]} ${className}`.trim()}
    >
      {withDot && (
        <span className={`w-1.5 h-1.5 rounded-full ${dotClasses[variant]}`} />
      )}
      {children}
    </span>
  );
}

export default Badge;
