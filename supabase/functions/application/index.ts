// ApplicationController: Submit Application use case (SDD Figures 3 and 6).
// POST { position_id, repository_urls: string[], cover_letter? }  ->  201 { application }
// Order follows the design: URL format first (no API calls), then GitHub, then the duplicate check,
// and only then the insert. Users cannot insert applications themselves (no INSERT grant), so the
// write uses the secret key after every check has passed.
import { adminClient, json, readJson, requireUser, serve } from "../_shared/common.ts";

const MAX_REPOSITORIES = 10;
const REPO_URL = /^https:\/\/github\.com\/([A-Za-z0-9-]{1,39})\/([A-Za-z0-9._-]{1,100}?)(?:\.git)?\/?$/;
const BUILD_FILES = ["pom.xml", "build.gradle", "build.gradle.kts"];

class GitHubRateLimited extends Error {}

async function github(path: string): Promise<Response> {
  const headers: Record<string, string> = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "gex-application-controller",
  };
  const token = Deno.env.get("GITHUB_TOKEN");
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`https://api.github.com${path}`, { headers });
  if ((res.status === 403 || res.status === 429) && res.headers.get("x-ratelimit-remaining") === "0") {
    throw new GitHubRateLimited();
  }
  return res;
}

/** Returns null when the repository can be evaluated, otherwise the reason it cannot. */
async function checkRepository(owner: string, repo: string, username: string): Promise<string | null> {
  const info = await github(`/repos/${owner}/${repo}`);
  if (info.status === 404) return "Repository not found or not public.";
  if (!info.ok) return `GitHub returned ${info.status} for this repository.`;
  const meta = await info.json();
  if (meta.private) return "Repository is private.";

  let hasBuildFile = false;
  for (const file of BUILD_FILES) {
    const res = await github(`/repos/${owner}/${repo}/contents/${file}`);
    await res.body?.cancel();
    if (res.ok) { hasBuildFile = true; break; }
  }
  if (!hasBuildFile) return "Not a Maven or Gradle project (no pom.xml or build.gradle in the root).";

  const commits = await github(`/repos/${owner}/${repo}/commits?author=${encodeURIComponent(username)}&per_page=1`);
  if (!commits.ok) return `Could not read the commit history (GitHub returned ${commits.status}).`;
  const list = await commits.json();
  if (!Array.isArray(list) || list.length === 0) return `No commits by ${username} in this repository.`;
  return null;
}

serve(async (req) => {
  const auth = await requireUser(req);
  if (auth instanceof Response) return auth;
  const body = await readJson(req);
  if (body instanceof Response) return body;

  const { data: applicant } = await auth.db
    .from("applicant").select("applicant_id, github_username").eq("applicant_id", auth.user.id).maybeSingle();
  if (!applicant) return json({ error: "Only applicants can submit applications." }, 403);

  const positionId = Number(body.position_id);
  if (!Number.isInteger(positionId) || positionId <= 0) return json({ errors: { position_id: "position_id is required." } }, 422);
  const { data: position } = await auth.db
    .from("job_position").select("position_id, is_published").eq("position_id", positionId).maybeSingle();
  if (!position || !position.is_published) return json({ error: "This job position is not open." }, 404);

  const rawUrls = Array.isArray(body.repository_urls) ? body.repository_urls : [];
  const urls = [...new Set(rawUrls.filter((u): u is string => typeof u === "string").map((u) => u.trim()).filter(Boolean))];
  const coverLetter = typeof body.cover_letter === "string" ? body.cover_letter.trim().slice(0, 5000) : null;
  if (urls.length === 0) return json({ errors: { repository_urls: "Add at least one GitHub repository link." } }, 422);
  if (urls.length > MAX_REPOSITORIES) return json({ errors: { repository_urls: `Add at most ${MAX_REPOSITORIES} repositories.` } }, 422);

  // 1) URL format, no API calls
  const parsed: { url: string; owner: string; repo: string }[] = [];
  const invalid: Record<string, string> = {};
  for (const url of urls) {
    const m = url.match(REPO_URL);
    if (m) parsed.push({ url, owner: m[1], repo: m[2] });
    else invalid[url] = "Not a GitHub repository link (https://github.com/owner/repository).";
  }
  if (Object.keys(invalid).length > 0) return json({ errors: { repository_urls: invalid } }, 422);

  // 2) GitHub: account, then every repository
  const username = applicant.github_username as string;
  try {
    const account = await github(`/users/${encodeURIComponent(username)}`);
    await account.body?.cancel();
    if (account.status === 404) return json({ errors: { github_username: `GitHub account ${username} was not found.` } }, 422);
    if (!account.ok) return json({ error: `GitHub returned ${account.status}. Please try again later.` }, 502);

    const repoErrors: Record<string, string> = {};
    for (const p of parsed) {
      const reason = await checkRepository(p.owner, p.repo, username);
      if (reason) repoErrors[p.url] = reason;
    }
    if (Object.keys(repoErrors).length > 0) return json({ errors: { repository_urls: repoErrors } }, 422);
  } catch (err) {
    if (err instanceof GitHubRateLimited) {
      return json({ error: "GitHub is busy right now. Please try again in a few minutes." }, 503);
    }
    throw err;
  }

  // 3) duplicate check, then 4) save
  const admin = adminClient();
  const { data: existing } = await admin
    .from("application").select("application_id")
    .eq("applicant_id", applicant.applicant_id).eq("position_id", positionId).maybeSingle();
  if (existing) return json({ error: "You have already applied to this position." }, 409);

  const { data: application, error } = await admin
    .from("application")
    .insert({
      position_id: positionId,
      applicant_id: applicant.applicant_id,
      repository_urls: parsed.map((p) => `https://github.com/${p.owner}/${p.repo}`),
      cover_letter: coverLetter,
    })
    .select("application_id, position_id, repository_urls, status, submitted_at")
    .single();
  if (error?.code === "23505") return json({ error: "You have already applied to this position." }, 409);
  if (error) throw error;

  return json({ application }, 201);
});
