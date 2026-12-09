# GEX web

React + Vite + TypeScript. It talks to Supabase (Auth, tables with row level security) and calls the three Edge Functions (`job-position`, `application`, `evaluation`).

```bash
cd web
cp .env.example .env.local   # fill in the project URL and the publishable key
npm install
npm run dev
```

Only the publishable key belongs in this app. Never put the Supabase secret key here.

- Representative: create positions, see applicants, start an evaluation, read the result.
- Applicant: browse open positions, apply with repository links, follow the status. Applicants never see the evaluation result.
