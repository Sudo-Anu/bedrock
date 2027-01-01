import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { InputType, InvestigationStatus, ModuleStatus } from "@/types/api";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const INPUT_TYPES: { value: InputType; label: string; hint: string; placeholder: string }[] = [
  {
    value: "email",
    label: "Email",
    hint: "Public associations and domain posture for an email address.",
    placeholder: "analyst@example.com",
  },
  {
    value: "domain",
    label: "Domain",
    hint: "DNS records, mail infrastructure, SPF and DMARC posture.",
    placeholder: "example.com",
  },
  {
    value: "username",
    label: "Username",
    hint: "Evidence-backed public profile candidates for a handle or username.",
    placeholder: "ghost_analyst",
  },
  {
    value: "nickname",
    label: "Nickname",
    hint: "Handle-style nickname discovery with bounded variants and candidate scoring.",
    placeholder: "ghosty",
  },
  {
    value: "name",
    label: "Name",
    hint: "Real-name discovery. Add a public organization or domain anchor for stronger matching.",
    placeholder: "John Smith",
  },
  {
    value: "phone",
    label: "Phone",
    hint: "Numbering-plan metadata and region classification.",
    placeholder: "+14155550123",
  },
  {
    value: "image",
    label: "Image",
    hint: "Safe metadata inspection and perceptual hash (demo reference).",
    placeholder: "sample-screenshot.png",
  },
];

export function inputTypeLabel(type: string) {
  if (type === "identity") return "Identity";
  return INPUT_TYPES.find((item) => item.value === type)?.label ?? type;
}

export function inputPlaceholder(type: InputType) {
  return INPUT_TYPES.find((item) => item.value === type)?.placeholder ?? "";
}

export function formatDateTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date);
}

export function relativeTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  const diff = Date.now() - date.getTime();
  const mins = Math.round(diff / 60000);
  if (Math.abs(mins) < 1) return "just now";
  if (Math.abs(mins) < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (Math.abs(hours) < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (Math.abs(days) < 30) return `${days}d ago`;
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(date);
}

export function formatDuration(ms?: number | null) {
  if (ms == null) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

export function formatConfidence(value?: number | null) {
  if (value == null) return "—";
  return `${Math.round(value * 100)}%`;
}

export const INVESTIGATION_STATUS_LABEL: Record<InvestigationStatus, string> = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  partial: "Partial",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const MODULE_STATUS_LABEL: Record<ModuleStatus, string> = {
  pending: "Pending",
  running: "Running",
  completed: "Completed",
  no_results: "No results",
  skipped: "Skipped",
  rate_limited: "Rate limited",
  timeout: "Timed out",
  unavailable: "Unavailable",
  failed: "Failed",
};

export function isActiveStatus(status: InvestigationStatus) {
  return status === "pending" || status === "running";
}

export function downloadJson(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function humanizeKey(value: string) {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
