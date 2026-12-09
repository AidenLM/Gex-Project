import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, callFunction, firstMessage, formatDate, statusLabel, supabase } from "../lib";
import type { Position, RepApplication } from "../lib";
import { useView } from "../useView";

type PositionWithApplications = Position & { application: RepApplication[] };

const SELECT =
  "position_id,title,description,required_technology,created_at," +
  "application(application_id,status,status_message,repository_urls,cover_letter,submitted_at," +
  "applicant(full_name,github_username),evaluation(experienced,confidence_score,low_data_warning))";

export default function Representative() {
  const [positions, setPositions] = useState<PositionWithApplications[] | null>(null);
  const [view, go, back] = useView();

  const load = useCallback(async () => {
    const { data } = await supabase
      .from("job_position")
      .select(SELECT)
      .order("created_at", { ascending: false })
      .returns<PositionWithApplications[]>();
    setPositions(data ?? []);
  }, []);

  useEffect(() => {
    load();
    const channel = supabase
      .channel("rep-applications")
      .on("postgres_changes", { event: "*", schema: "public", table: "application" }, load)
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [load]);

  if (view === "new-position") {
    return (
      <>
        <button className="link" onClick={back}>← Back to positions</button>
        <h1 style={{ marginTop: 12 }}>New position</h1>
        <NewPosition
          onCancel={back}
          onDone={() => {
            load();
            go("");
          }}
        />
      </>
    );
  }

  return (
    <>
      <div className="row">
        <div>
          <h1>Your positions</h1>
          <p className="muted">Open a position, then evaluate the people who applied.</p>
        </div>
        <button onClick={() => go("new-position")}>New position</button>
      </div>


      {positions === null ? (
        <p className="muted">Loading…</p>
      ) : positions.length === 0 ? (
        <p className="empty">You have no positions yet.</p>
      ) : (
        positions.map((position) => <PositionBlock key={position.position_id} position={position} onChange={load} />)
      )}
    </>
  );
}

function NewPosition({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await callFunction("job-position", {
        title: String(form.get("title") ?? "").trim(),
        description: String(form.get("description") ?? "").trim(),
        required_technology: "java_spring",
      });
      onDone();
    } catch (failure) {
      setError(failure instanceof ApiError ? firstMessage(failure.fields) ?? failure.message : "Something went wrong.");
      setBusy(false);
    }
  }

  return (
    <form className="panel" onSubmit={submit}>
      <label htmlFor="title">Job title</label>
      <input id="title" name="title" required />
      <label htmlFor="description">Description</label>
      <textarea id="description" name="description" />
      <p className="hint">GEX evaluates Java projects built with Spring (Maven or Gradle).</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button type="submit" disabled={busy}>{busy ? "Saving…" : "Create position"}</button>
        <button type="button" className="secondary" onClick={onCancel}>Back</button>
      </div>
    </form>
  );
}

function PositionBlock({ position, onChange }: { position: PositionWithApplications; onChange: () => void }) {
  const applications = [...position.application].sort((a, b) => b.submitted_at.localeCompare(a.submitted_at));
  return (
    <>
      <h2>
        {position.title} <span className="muted">· {applications.length} {applications.length === 1 ? "applicant" : "applicants"}</span>
      </h2>
      {position.description && <p className="muted">{position.description}</p>}
      <ul className="list">
        {applications.length === 0 && <li className="empty">No applications yet.</li>}
        {applications.map((application) => (
          <ApplicationRow key={application.application_id} application={application} onChange={onChange} />
        ))}
      </ul>
    </>
  );
}

function ApplicationRow({ application, onChange }: { application: RepApplication; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { evaluation } = application;
  const canEvaluate = application.status !== "evaluated";

  async function evaluate() {
    setBusy(true);
    setError(null);
    try {
      await callFunction("evaluation", { application_id: application.application_id });
      onChange();
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Something went wrong.");
    }
    setBusy(false);
  }

  return (
    <li>
      <div className="row">
        <h3>
          {application.applicant?.full_name ?? "Applicant"}{" "}
          <span className="muted">
            · <a href={`https://github.com/${application.applicant?.github_username}`} target="_blank" rel="noreferrer">
              {application.applicant?.github_username}
            </a>
          </span>
        </h3>
        <span className={`status ${application.status}`}>{statusLabel[application.status]}</span>
      </div>
      <p className="hint">Applied {formatDate(application.submitted_at)}</p>
      <ul className="repos">
        {application.repository_urls.map((url) => (
          <li key={url}><a href={url} target="_blank" rel="noreferrer">{url.replace("https://github.com/", "")}</a></li>
        ))}
      </ul>
      {application.cover_letter && <p style={{ marginTop: 8 }}>{application.cover_letter}</p>}

      {evaluation && (
        <div className="result">
          <strong>{evaluation.experienced ? "Looks experienced" : "Does not look experienced"}</strong>
          <span className="muted"> · confidence {Math.round(evaluation.confidence_score * 100)}%</span>
          <div className="meter" aria-hidden="true"><span style={{ width: `${evaluation.confidence_score * 100}%` }} /></div>
          {evaluation.low_data_warning && (
            <p className="notice">This applicant has very few commits, so the result may not be reliable.</p>
          )}
        </div>
      )}
      {application.status === "failed" && application.status_message && (
        <p className="error">{application.status_message}</p>
      )}
      {application.status === "queued" && (
        <p className="hint">Evaluation is queued. The result appears here when it is ready.</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {canEvaluate && (
        <div className="actions">
          <button onClick={evaluate} disabled={busy}>{busy ? "Starting…" : application.status === "waiting" ? "Evaluate" : "Try again"}</button>
        </div>
      )}
    </li>
  );
}
