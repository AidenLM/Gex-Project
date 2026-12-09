# GEX controllers (Supabase Edge Functions)

Base URL: `https://yxcbfwemmdlxjnuyhfkx.supabase.co/functions/v1`
All three need a signed-in user. From the web app use `supabase.functions.invoke(name, { body })`,
which sends the user's session token automatically. Without it every call returns `401`.

| Function | Controller (SDD) | Who may call |
|---|---|---|
| `job-position` | JobPositionController | company representative |
| `application` | ApplicationController | applicant |
| `evaluation` | EvaluationController | the representative who owns the position |

## `job-position`
Request: `{ "title": "Backend Developer", "required_technology": "java_spring", "description": "..." }`

| Status | Body |
|---|---|
| 201 | `{ position }` |
| 422 | `{ errors: { title?, description?, required_technology? } }` (all errors at once) |
| 403 | caller is not a representative |

## `application`
Request: `{ "position_id": 1, "repository_urls": ["https://github.com/owner/repo"], "cover_letter": "..." }`
The GitHub username comes from the applicant's profile.

Checks, in this order: URL format, GitHub account exists, each repository is public, has
`pom.xml` / `build.gradle(.kts)` in the root and has at least one commit by the applicant,
no earlier application to the same position. Then the application is saved with status `waiting`.

| Status | Body |
|---|---|
| 201 | `{ application }` |
| 422 | `{ errors: { repository_urls: { "<url>": "<reason>" } } }` or `{ errors: { github_username } }` |
| 409 | already applied to this position |
| 404 | position not open |
| 503 | GitHub rate limit, try again later |

## `evaluation`
Request: `{ "application_id": 1 }`
Sets the application to `queued` and forwards it to the evaluation server.

| Status | Body |
|---|---|
| 202 | `{ application_id, status: "queued", forwarded: true }` or `forwarded: false` with a `note` |
| 403 | caller does not own the position |

## Contract with the evaluation server (Eren)
The `evaluation` function calls:

```
POST {EVAL_SERVICE_URL}/evaluate
Authorization: Bearer {EVAL_SERVICE_SECRET}
Content-Type: application/json

{ "application_id": 1 }
```

The server should answer quickly (for example `202`) and do the work in the background. When it
finishes it writes, with the Supabase **secret key**:

1. a row in `evaluation`: `application_id`, `experienced` (boolean), `confidence_score` (0–1),
   `low_data_warning` (boolean: fewer than 3 commits, the ml-service `/predict` returns it)
2. `application.status` = `evaluated`, or `failed` with a short `status_message`
   (for example "repository not public"). On a GitHub rate limit it leaves the status `queued`.

## Secrets (Dashboard > Edge Functions > Secrets)
| Name | Used by | Required |
|---|---|---|
| `GITHUB_TOKEN` | `application` | Recommended. Without it GitHub allows 60 requests per hour |
| `EVAL_SERVICE_URL` | `evaluation` | When the evaluation server is online |
| `EVAL_SERVICE_SECRET` | `evaluation` and the evaluation server | Same random value on both sides |

`SUPABASE_URL` and the API keys are provided by Supabase automatically.
