// JobPositionController: Create Job Positions use case (SDD Figures 2 and 5).
// POST { title, required_technology, description }  ->  201 { position }
// Field and technology checks both run, so every error comes back in one response.
// The insert runs as the representative, so RLS makes sure they can only create their own positions.
import { json, readJson, requireUser, serve } from "../_shared/common.ts";

const SUPPORTED_TECHNOLOGIES = ["java_spring"]; // the only stack the model was trained on (SRS 1.4.4)
const TITLE_MAX = 200;
const DESCRIPTION_MAX = 5000;

serve(async (req) => {
  const auth = await requireUser(req);
  if (auth instanceof Response) return auth;
  const body = await readJson(req);
  if (body instanceof Response) return body;

  const title = typeof body.title === "string" ? body.title.trim() : "";
  const technology = typeof body.required_technology === "string" ? body.required_technology : "java_spring";
  const description = typeof body.description === "string" ? body.description.trim() : "";

  // validate required fields || verify supported technology (parallel branches in Figure 2)
  const errors: Record<string, string> = {};
  if (!title) errors.title = "Title is required.";
  else if (title.length > TITLE_MAX) errors.title = `Title must be at most ${TITLE_MAX} characters.`;
  if (description.length > DESCRIPTION_MAX) errors.description = `Description must be at most ${DESCRIPTION_MAX} characters.`;
  if (!SUPPORTED_TECHNOLOGIES.includes(technology)) {
    errors.required_technology = "GEX can only evaluate Java projects that use Spring with Maven or Gradle.";
  }
  if (Object.keys(errors).length > 0) return json({ errors }, 422);

  const { data: rep } = await auth.db
    .from("company_representative").select("rep_id").eq("rep_id", auth.user.id).maybeSingle();
  if (!rep) return json({ error: "Only company representatives can create job positions." }, 403);

  const { data: position, error } = await auth.db
    .from("job_position")
    .insert({ rep_id: auth.user.id, title, required_technology: technology, description })
    .select()
    .single();
  if (error) throw error;

  return json({ position }, 201);
});
