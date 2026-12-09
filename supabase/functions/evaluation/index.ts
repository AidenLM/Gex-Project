// EvaluationController: Evaluate Applicant use case (SDD Figures 4 and 7).
// POST { application_id }  ->  202 { application_id, status: "queued", forwarded }
// Checks that the caller is the representative who owns the position, marks the application as
// queued and forwards it to EvaluationService on the evaluation server (Docker). The evaluation
// server writes the result into `evaluation` and sets the status to evaluated or failed.
//
// Secrets (Edge Functions > Secrets):
//   EVAL_SERVICE_URL     base URL of the evaluation server, e.g. https://gex-eval.onrender.com
//   EVAL_SERVICE_SECRET  shared secret, sent as "Authorization: Bearer <secret>"
// Until they are set, applications stay queued and can be forwarded later.
import { adminClient, json, readJson, requireUser, serve } from "../_shared/common.ts";

const FORWARD_TIMEOUT_MS = 8000;

async function forward(applicationId: number): Promise<{ forwarded: boolean; note?: string }> {
  const base = Deno.env.get("EVAL_SERVICE_URL");
  const secret = Deno.env.get("EVAL_SERVICE_SECRET");
  if (!base || !secret) return { forwarded: false, note: "Evaluation server is not connected yet; the application stays queued." };
  try {
    const res = await fetch(`${base.replace(/\/$/, "")}/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Authorization": `Bearer ${secret}` },
      body: JSON.stringify({ application_id: applicationId }),
      signal: AbortSignal.timeout(FORWARD_TIMEOUT_MS),
    });
    await res.body?.cancel();
    if (res.ok) return { forwarded: true };
    return { forwarded: false, note: `Evaluation server answered ${res.status}; the application stays queued.` };
  } catch {
    return { forwarded: false, note: "Evaluation server did not answer; the application stays queued." };
  }
}

serve(async (req) => {
  const auth = await requireUser(req);
  if (auth instanceof Response) return auth;
  const body = await readJson(req);
  if (body instanceof Response) return body;

  const applicationId = Number(body.application_id);
  if (!Number.isInteger(applicationId) || applicationId <= 0) {
    return json({ errors: { application_id: "application_id is required." } }, 422);
  }

  // RLS: the caller only sees applications they made or that were made to their positions
  const { data: application } = await auth.db
    .from("application")
    .select("application_id, status, job_position!inner(rep_id)")
    .eq("application_id", applicationId)
    .maybeSingle();
  const owner = (application?.job_position as { rep_id?: string } | null)?.rep_id;
  if (!application || owner !== auth.user.id) {
    return json({ error: "Only the representative who owns this position can start an evaluation." }, 403);
  }

  const { error } = await adminClient()
    .from("application")
    .update({ status: "queued", status_message: null })
    .eq("application_id", applicationId);
  if (error) throw error;

  const result = await forward(applicationId);
  return json({ application_id: applicationId, status: "queued", ...result }, 202);
});
