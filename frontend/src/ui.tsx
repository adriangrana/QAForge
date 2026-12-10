import type { ReactNode } from "react";

export class ApiError extends Error {
  constructor(public status: number, public detail: string | null = null) {
    super(formatHttpError(status, detail));
  }
}

const DEFINITIVE_REJECTION_STATUSES = new Set([400, 401, 403, 404, 405, 409, 413, 415, 422]);

export function isDefinitiveRejection(err: unknown): boolean {
  return err instanceof ApiError && DEFINITIVE_REJECTION_STATUSES.has(err.status);
}

// Explicit allowlist of safe, static backend detail strings. Unknown backend
// messages are never echoed into the UI, preventing leakage of internal paths,
// identifiers, or secret-like values that do not contain obvious keywords.
const KNOWN_SAFE_DETAILS: Readonly<Record<string, string>> = {
  "Unauthorized": "Authentication failed",
  "Run not found": "Run not found",
  "Project not found": "Project not found",
  "Environment not found": "Environment not found",
  "Job not found": "Job not found",
  "Target not found": "Target policy not found",
  "Static report not found": "Static observation report not found",
  "JSON report not found": "JSON evidence report not found",
  "Evidence not available": "Evidence is not available yet",
  "Exportable finding not found": "Exportable finding not found",
  "Replayable navigation finding not found": "Replayable navigation finding not found",
  "Replayable finding not found": "Replayable finding not found",
  "Exportable form finding not found": "Exportable form finding not found",
  "Replayable form finding not found": "Replayable form finding not found",
  "Project required with environment": "A project must be selected with this environment",
  "Invalid or incompatible saved test source": "Invalid or incompatible saved test source",
  "Invalid stored JSON evidence": "Stored JSON evidence is invalid",
  "Static reports are not comparable": "Selected static reports are not comparable",
  "OpenAPI JSON required": "OpenAPI JSON content is required",
  "Contract exceeds size limit": "Contract exceeds the maximum allowed size",
  "Ineligible controlled observation evidence": "Observation evidence is not eligible for contract checking",
  "Unsupported bounded OpenAPI JSON contract": "Unsupported OpenAPI JSON contract",
  "Invalid target configuration": "Invalid target configuration",
  "Explicit lab confirmation required": "Explicit lab confirmation is required",
  "Explicit confirmation required": "Explicit confirmation is required",
  "Unsupported synthetic JSON contract": "Unsupported synthetic JSON contract",
  "Invalid fixed API job": "Invalid synthetic API job configuration",
  "Environment budget insufficient for fixed lab": "Environment budget is insufficient for Northstar Test Lab",
  "Invalid project name": "Invalid project name",
  "Invalid environment name": "Invalid environment name",
  "Invalid execution budget": "Invalid execution budget",
  "Unsupported fixture scope": "Unsupported fixture scope",
  "Invalid suite name or membership": "Invalid suite name or selected tests",
  "Invalid operator build label": "Invalid build label",
  "Project name already exists": "A project with this name already exists",
  "Environment name already exists": "An environment with this name already exists",
  "Suite name already exists": "A suite with this name already exists",
  "Contract name already exists": "A contract with this name already exists",
  "Idempotency key conflict": "This request key was already used with different parameters",
  "Idempotency-Key conflict": "This request key was already used with different parameters",
  "Baseline already exists": "An immutable baseline is already saved for this suite",
  "Target limit reached": "Maximum number of target policies reached for this environment",
  "Suite limit reached": "Maximum number of suites reached for this environment",
};

export async function readSafeDetail(response: Response): Promise<string | null> {
  try {
    const contentType = response.headers.get("content-type") ?? "";
    if (!contentType.includes("application/json")) return null;
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body?.detail !== "string") return null;
    const trimmed = body.detail.trim();
    return Object.prototype.hasOwnProperty.call(KNOWN_SAFE_DETAILS, trimmed)
      ? KNOWN_SAFE_DETAILS[trimmed]
      : null;
  } catch {
    return null;
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  return new ApiError(response.status, await readSafeDetail(response));
}

export function formatHttpError(status: number, detail: string | null = null): string {
  const suffix = ` (HTTP ${status})`;
  if (status === 401) {
    return `Authentication failed${suffix}. Check the operator token and reconnect.`;
  }
  if (status === 403) {
    return `Access denied${suffix}. Verify workspace permissions for this action.`;
  }
  if (status === 404) {
    return detail
      ? `${detail}${suffix}.`
      : `Requested resource was not found in this project or environment${suffix}.`;
  }
  if (status === 408) {
    return `Request timed out${suffix}. Retry to reuse the same request identity.`;
  }
  if (status === 409) {
    return detail
      ? `${detail}${suffix}.`
      : `Conflict with an existing record or active state${suffix}. Use a unique name or refresh.`;
  }
  if (status === 422) {
    return detail
      ? `${detail}${suffix}. Review the entered values and allowed scope.`
      : `Validation failed${suffix}. Review the entered values and allowed scope.`;
  }
  if (status === 429) {
    return `Request rate limit reached${suffix}. Wait briefly and retry to reuse the same request identity.`;
  }
  if (status >= 500) {
    return `Local service unavailable${suffix}. Verify the QAForge API container and retry.`;
  }
  return detail ? `${detail}${suffix}.` : `Request could not be completed${suffix}.`;
}

export function errorText(err: unknown, fallback = "Connection unavailable. Retry."): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error && err.message) {
    if (/^HTTP \d{3}$/.test(err.message)) {
      const code = Number(err.message.slice(5));
      return formatHttpError(code);
    }
    if (err.name === "TypeError") return fallback;
    return err.message;
  }
  return fallback;
}

export function plural(count: number, singular: string, pluralForm = singular + "s"): string {
  return `${count} ${count === 1 ? singular : pluralForm}`;
}

const ENUM_LABELS: Record<string, string> = {
  verified_click: "Verified click",
  verified_semantic_click: "Open dialog (same URL)",
  not_observed: "Not observed",
  reproduced: "Reproduced",
  diverged: "Diverged",
  budget_exhausted: "Budget exhausted",
  regression_detected: "Regression detected",
  newly_reproduced: "Newly reproduced",
  no_longer_observed: "No longer observed",
  unchanged: "Unchanged",
  incomparable: "Incomparable",
  not_yet_valid: "Not yet valid",
  report_only: "Report only",
  api_json: "JSON contract",
  frontier_exhausted: "Discovered frontier exhausted",
  page_limit: "Page limit reached",
  deadline: "Time limit reached",
  matched: "Matched",
  status_mismatch: "Status mismatch",
  content_type_mismatch: "Content type mismatch",
  schema_mismatch: "Schema mismatch",
};

export function humanizeEnum(value: string | null | undefined, fallback = "—"): string {
  if (!value) return fallback;
  if (ENUM_LABELS[value]) return ENUM_LABELS[value];
  const spaced = value.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function httpStatusTone(status: number | null | undefined): string {
  if (status === null || status === undefined) return "http-none";
  if (status >= 200 && status < 300) return "http-2xx";
  if (status >= 300 && status < 400) return "http-3xx";
  if (status >= 400 && status < 500) return "http-4xx";
  if (status >= 500) return "http-5xx";
  return "http-none";
}

export function HttpStatusBadge({
  status,
  fallback = "—",
  observationOnly = false,
}: {
  status: number | null | undefined;
  fallback?: string;
  observationOnly?: boolean;
}): ReactNode {
  const tone = httpStatusTone(status);
  const label = status === null || status === undefined ? fallback : String(status);
  const title =
    status === null || status === undefined
      ? "Not observed"
      : observationOnly
        ? `Observed HTTP ${status} (observation only, not a confirmed defect)`
        : `HTTP ${status}`;
  return (
    <span className={`http-badge ${tone}`} title={title}>
      {label}
    </span>
  );
}
