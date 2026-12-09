import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, callFunction, firstMessage, formatDate, statusLabel, supabase } from "../lib";
import type { FieldErrors, MyApplication, Position } from "../lib";
import { useView } from "../useView";

export default function Applicant({ userId }: { userId: string }) {
  const [positions, setPositions] = useState<Position[] | null>(null);
  const [mine, setMine] = useState<MyApplication[]>([]);
  const [view, go, back] = useView();

  const load = useCallback(async () => {
    const [open, applications] = await Promise.all([
      supabase.from("job_position").select("*").eq("is_published", true).order("created_at", { ascending: false }).returns<Position[]>(),
      supabase
        .from("application")
        .select("application_id,status,status_message,submitted_at,position_id,job_position(title)")
        .eq("applicant_id", userId)
        .order("submitted_at", { ascending: false })
        .returns<(MyApplication & { position_id: number })[]>(),
    ]);
    setPositions(open.data ?? []);
    setMine(applications.data ?? []);
  }, [userId]);

  useEffect(() => {
    load();
    const channel = supabase
      .channel("my-applications")
      .on("postgres_changes", { event: "*", schema: "public", table: "application" }, load)
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [load]);

  const applyId = view.startsWith("apply-") ? Number(view.slice(6)) : null;
  const applyPosition = positions?.find((p) => p.position_id === applyId);
  const appliedIds = new Set((mine as (MyApplication & { position_id: number })[]).map((a) => a.position_id));

  if (applyId !== null) {
    return (
      <>
        <button className="link" onClick={back}>← Back to positions</button>
        <h1 style={{ marginTop: 12 }}>Apply: {applyPosition?.title ?? "Position"}</h1>
        {applyPosition?.description && <p className="muted">{applyPosition.description}</p>}
        <div className="panel">
          <ApplyForm
            positionId={applyId}
            onCancel={back}
            onDone={() => {
              load();
              go("");
            }}
          />
        </div>
      </>
    );
  }

  return (
    <>
      <h1>Open positions</h1>
      <p className="muted">Apply with public GitHub repositories you worked on.</p>

      {positions === null ? (
        <p className="muted">Loading…</p>
      ) : positions.length === 0 ? (
        <p className="empty">There are no open positions right now.</p>
      ) : (
        <ul className="list">
          {positions.map((position) => (
            <li key={position.position_id}>
              <div className="row">
                <h3>{position.title}</h3>
                {appliedIds.has(position.position_id) ? (
                  <span className="muted">Applied</span>
                ) : (
                  <button onClick={() => go(`apply-${position.position_id}`)}>Apply</button>
                )}
              </div>
              {position.description && <p className="muted">{position.description}</p>}
            </li>
          ))}
        </ul>
      )}

      <h2>Your applications</h2>
      <ul className="list">
        {mine.length === 0 && <li className="empty">You have not applied to anything yet.</li>}
        {mine.map((application) => (
          <li key={application.application_id}>
            <div className="row">
              <h3>{application.job_position?.title ?? "Position"}</h3>
              <span className={`status ${application.status}`}>
                {application.status === "evaluated" ? "Received" : statusLabel[application.status]}
              </span>
            </div>
            <p className="hint">Sent {formatDate(application.submitted_at)}</p>
          </li>
        ))}
      </ul>
    </>
  );
}

function ApplyForm({ positionId, onDone, onCancel }: { positionId: number; onDone: () => void; onCancel: () => void }) {
  const [urls, setUrls] = useState<string[]>([""]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [urlErrors, setUrlErrors] = useState<Record<string, string>>({});

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    setUrlErrors({});
    try {
      await callFunction("application", {
        position_id: positionId,
        repository_urls: urls.map((url) => url.trim()).filter(Boolean),
        cover_letter: String(form.get("cover_letter") ?? "").trim() || null,
      });
      onDone();
    } catch (failure) {
      if (failure instanceof ApiError) {
        const fields: FieldErrors = failure.fields;
        const perUrl = fields.repository_urls;
        if (perUrl && typeof perUrl === "object") setUrlErrors(perUrl as Record<string, string>);
        else setError(firstMessage(fields) ?? failure.message);
      } else setError("Something went wrong.");
      setBusy(false);
    }
  }

  const change = (index: number, value: string) => setUrls(urls.map((url, i) => (i === index ? value : url)));

  return (
    <form onSubmit={submit}>
      <label>Repository links</label>
      {urls.map((url, index) => (
        <div key={index}>
          <div className="repo-row">
            <input
              value={url}
              onChange={(event) => change(index, event.target.value)}
              placeholder="https://github.com/owner/repository"
              aria-label={`Repository link ${index + 1}`}
              required={index === 0}
            />
            {urls.length > 1 && (
              <button type="button" className="secondary" onClick={() => setUrls(urls.filter((_, i) => i !== index))}>Remove</button>
            )}
          </div>
          {urlErrors[url.trim()] && <p className="error">{urlErrors[url.trim()]}</p>}
        </div>
      ))}
      {urls.length < 10 && (
        <button type="button" className="link" onClick={() => setUrls([...urls, ""])}>Add another repository</button>
      )}
      <p className="hint">Each repository must be public, use Maven or Gradle, and include your commits.</p>

      <label htmlFor="cover_letter">Cover letter (optional)</label>
      <textarea id="cover_letter" name="cover_letter" />

      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button type="submit" disabled={busy}>{busy ? "Checking your repositories…" : "Send application"}</button>
        <button type="button" className="secondary" onClick={onCancel}>Back</button>
      </div>
    </form>
  );
}
