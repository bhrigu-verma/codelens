/**
 * Shared utility — cn() helper for conditional Tailwind classes.
 */
import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Format bytes → human-readable string */
export function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

/** Format a date string → relative time */
export function relativeTime(dateStr: string | Date): string {
  const date = typeof dateStr === "string" ? new Date(dateStr) : dateStr;
  const diff = (Date.now() - date.getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
  return date.toLocaleDateString();
}

/** Severity → badge variant */
export function severityVariant(
  sev: string
): "destructive" | "warning" | "info" | "default" {
  switch (sev?.toLowerCase()) {
    case "critical":
    case "high":
      return "destructive";
    case "medium":
      return "warning";
    case "low":
    case "info":
      return "info";
    default:
      return "default";
  }
}

/** Language → display name */
export function languageLabel(lang: string): string {
  const map: Record<string, string> = {
    python: "Python",
    javascript: "JavaScript",
    typescript: "TypeScript",
    go: "Go",
    java: "Java",
    kotlin: "Kotlin",
    rust: "Rust",
    ruby: "Ruby",
    php: "PHP",
    c: "C",
    cpp: "C++",
    swift: "Swift",
  };
  return map[lang.toLowerCase()] ?? lang;
}

/** Truncate text */
export function truncate(s: string, max = 60): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}
