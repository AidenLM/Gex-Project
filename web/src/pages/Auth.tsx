import { useState } from "react";
import type { FormEvent } from "react";
import { supabase } from "../lib";

type Mode = "signin" | "applicant" | "representative";

export default function Auth() {
  const [mode, setMode] = useState<Mode>("signin");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    setBusy(true);
    setError(null);
    setInfo(null);

    if (mode === "signin") {
      const { error: failure } = await supabase.auth.signInWithPassword({
        email: text("email"),
        password: String(form.get("password")),
      });
      if (failure) setError("Email or password is incorrect.");
    } else {
      const data =
        mode === "applicant"
          ? { role: "applicant", full_name: text("full_name"), github_username: text("github_username") }
          : {
              role: "representative",
              full_name: text("full_name"),
              company_name: text("company_name"),
              phone_number: text("phone_number"),
            };
      const { data: result, error: failure } = await supabase.auth.signUp({
        email: text("email"),
        password: String(form.get("password")),
        options: { data },
      });
      if (failure) setError(failure.message);
      else if (!result.session) setInfo("Account created. Check your email to confirm it, then sign in.");
    }
    setBusy(false);
  }

  return (
    <div className="auth">
      <h1>GEX</h1>
      <p className="muted">Check a developer's experience from their GitHub commits.</p>

      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={mode === "signin"} onClick={() => setMode("signin")}>Sign in</button>
        <button role="tab" aria-selected={mode === "applicant"} onClick={() => setMode("applicant")}>Apply for jobs</button>
        <button role="tab" aria-selected={mode === "representative"} onClick={() => setMode("representative")}>Hire</button>
      </div>

      <form key={mode} className="panel" onSubmit={submit}>
        {mode !== "signin" && (
          <>
            <label htmlFor="full_name">Full name</label>
            <input id="full_name" name="full_name" required autoComplete="name" />
          </>
        )}
        {mode === "applicant" && (
          <>
            <label htmlFor="github_username">GitHub username</label>
            <input id="github_username" name="github_username" required pattern="[A-Za-z0-9][A-Za-z0-9\-]{0,38}" />
            <p className="hint">We read your public repositories to evaluate you.</p>
          </>
        )}
        {mode === "representative" && (
          <>
            <label htmlFor="company_name">Company name</label>
            <input id="company_name" name="company_name" required autoComplete="organization" />
            <label htmlFor="phone_number">Phone number</label>
            <input id="phone_number" name="phone_number" type="tel" autoComplete="tel" />
          </>
        )}
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" required autoComplete="email" />
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          type="password"
          required
          minLength={mode === "signin" ? undefined : 8}
          autoComplete={mode === "signin" ? "current-password" : "new-password"}
        />
        {mode !== "signin" && <p className="hint">At least 8 characters.</p>}

        {error && <p className="error" role="alert">{error}</p>}
        {info && <p role="status">{info}</p>}
        <div className="actions">
          <button type="submit" disabled={busy}>
            {busy ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}
          </button>
        </div>
      </form>
    </div>
  );
}
