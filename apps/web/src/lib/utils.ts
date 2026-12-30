import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const diffMs = Date.now() - new Date(iso).getTime();
  const min = Math.floor(diffMs / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.floor(hr / 24);
  return `${day}d ago`;
}

export function formatPct(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return `${Math.round(val * 100)}%`;
}

export function formatUsd(val: number | null | undefined): string {
  if (val === null || val === undefined) return "$0.0000";
  return `$${Number(val).toFixed(5)}`;
}

export function humanize(snake: string | null | undefined): string {
  if (!snake) return "—";
  return snake.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
