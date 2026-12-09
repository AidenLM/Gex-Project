// Shared helpers for the GEX controllers (Supabase Edge Functions).
// The user's JWT arrives on the Authorization header; the platform checks it (verify_jwt = true)
// and getUser() checks it again against Supabase Auth before any work is done.
import { createClient, type SupabaseClient, type User } from "npm:@supabase/supabase-js@2.118.0";

export const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

function keyFromEnv(jsonName: string, legacyName: string): string {
  const raw = Deno.env.get(jsonName);
  if (raw) {
    const keys = JSON.parse(raw) as Record<string, string>;
    if (keys["default"]) return keys["default"];
  }
  const legacy = Deno.env.get(legacyName);
  if (legacy) return legacy;
  throw new Error(`${jsonName} is not configured`);
}

const url = () => {
  const value = Deno.env.get("SUPABASE_URL");
  if (!value) throw new Error("SUPABASE_URL is not configured");
  return value;
};

/** Client that acts as the signed-in user, so Row Level Security applies. */
export function userClient(req: Request): SupabaseClient {
  return createClient(url(), keyFromEnv("SUPABASE_PUBLISHABLE_KEYS", "SUPABASE_ANON_KEY"), {
    global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } },
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

/** Client with the secret key. Bypasses RLS: only for writes the controller has already checked. */
export function adminClient(): SupabaseClient {
  return createClient(url(), keyFromEnv("SUPABASE_SECRET_KEYS", "SUPABASE_SERVICE_ROLE_KEY"), {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

/** Returns the signed-in user, or a 401 response. */
export async function requireUser(req: Request): Promise<{ user: User; db: SupabaseClient } | Response> {
  const header = req.headers.get("Authorization") ?? "";
  if (!header.startsWith("Bearer ")) return json({ error: "Sign in required." }, 401);
  const db = userClient(req);
  const { data, error } = await db.auth.getUser(header.slice("Bearer ".length));
  if (error || !data.user) return json({ error: "Sign in required." }, 401);
  return { user: data.user, db };
}

/** Parses a JSON body, or returns a 400 response. */
export async function readJson(req: Request): Promise<Record<string, unknown> | Response> {
  try {
    const body = await req.json();
    if (body && typeof body === "object" && !Array.isArray(body)) return body as Record<string, unknown>;
  } catch {
    // fall through
  }
  return json({ error: "Request body must be a JSON object." }, 400);
}

/** Wraps a POST handler with CORS preflight, method check and a generic error response. */
export function serve(handler: (req: Request) => Promise<Response>) {
  Deno.serve(async (req) => {
    if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
    if (req.method !== "POST") return json({ error: "Use POST." }, 405);
    try {
      return await handler(req);
    } catch (err) {
      console.error("controller failed:", err);
      return json({ error: "Something went wrong. Please try again." }, 500);
    }
  });
}
