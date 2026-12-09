import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "./lib";
import Auth from "./pages/Auth";
import Representative from "./pages/Representative";
import Applicant from "./pages/Applicant";

type Role = "representative" | "applicant";

async function findRole(userId: string): Promise<Role | null> {
  const rep = await supabase.from("company_representative").select("rep_id").eq("rep_id", userId).maybeSingle();
  if (rep.data) return "representative";
  const app = await supabase.from("applicant").select("applicant_id").eq("applicant_id", userId).maybeSingle();
  return app.data ? "applicant" : null;
}

export default function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [role, setRole] = useState<Role | null>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, []);

  const userId = session?.user.id;
  useEffect(() => {
    if (!userId) {
      setRole(null);
      return;
    }
    findRole(userId).then(setRole);
  }, [userId]);

  if (session === undefined) return <p className="center muted">Loading…</p>;
  if (!session) return <Auth />;

  return (
    <>
      <header className="topbar">
        <strong>GEX</strong>
        <span className="muted">{session.user.email}</span>
        <button className="link" onClick={() => supabase.auth.signOut()}>
          Sign out
        </button>
      </header>
      <main>
        {role === "representative" && <Representative />}
        {role === "applicant" && <Applicant userId={session.user.id} />}
        {role === null && <p className="muted">Loading your account…</p>}
      </main>
    </>
  );
}
