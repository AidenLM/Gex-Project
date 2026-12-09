import { createClient } from "@supabase/supabase-js";

export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
);

export type Status = "waiting" | "queued" | "evaluated" | "failed";

export interface Evaluation {
  experienced: boolean;
  confidence_score: number;
  low_data_warning: boolean;
}

export interface Position {
  position_id: number;
  title: string;
  description: string;
  required_technology: string;
  created_at: string;
}

export interface RepApplication {
  application_id: number;
  status: Status;
  status_message: string | null;
  repository_urls: string[];
  cover_letter: string | null;
  submitted_at: string;
  applicant: { full_name: string; github_username: string } | null;
  evaluation: Evaluation | null;
}

export interface MyApplication {
  application_id: number;
  status: Status;
  status_message: string | null;
  submitted_at: string;
  job_position: { title: string } | null;
}

export type FieldErrors = Record<string, unknown>;

export class ApiError extends Error {
  constructor(message: string, public status: number, public fields: FieldErrors = {}) {
    super(message);
  }
}

/** Calls an Edge Function and turns an error response into an ApiError with the server's message. */
export async function callFunction<T>(name: string, body: Record<string, unknown>): Promise<T> {
  const { data, error } = await supabase.functions.invoke(name, { body });
  if (!error) return data as T;
  const response = (error as { context?: Response }).context;
  if (response instanceof Response) {
    const payload = await response.json().catch(() => ({}));
    throw new ApiError(payload.error ?? "Something went wrong.", response.status, payload.errors ?? {});
  }
  throw new ApiError("Could not reach the server. Try again.", 0);
}

export const statusLabel: Record<Status, string> = {
  waiting: "Waiting",
  queued: "Queued",
  evaluated: "Evaluated",
  failed: "Failed",
};

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** The first message found in a server field-error object, for showing under a form. */
export function firstMessage(fields: FieldErrors): string | null {
  for (const value of Object.values(fields)) {
    if (typeof value === "string") return value;
    if (value && typeof value === "object") {
      const inner = firstMessage(value as FieldErrors);
      if (inner) return inner;
    }
  }
  return null;
}
