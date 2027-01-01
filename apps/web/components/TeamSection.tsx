"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError, cancelInvite, createInvite, getTeam, joinTeam, leaveTeam, removeTeamMember, type Team,
} from "@/lib/api";

/** Invite colleagues to work on one studio's designs, plans and credits, or join someone else's studio. */
export function TeamSection() {
  const [team, setTeam] = useState<Team | null>(null);
  const [code, setCode] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  const refreshAccount = () => window.dispatchEvent(new Event("atelier:credits"));
  useEffect(() => {
    getTeam().then(setTeam).catch(() => setTeam(null));
  }, []);

  const run = useCallback(async (action: () => Promise<Team>, done?: string) => {
    setBusy(true);
    setMessage(null);
    try {
      setTeam(await action());
      if (done) setMessage({ text: done });
      refreshAccount();
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "That didn't work. Please try again.", error: true });
    } finally {
      setBusy(false);
    }
  }, []);

  if (!team) return null;

  return (
    <section aria-labelledby="team-h">
      <h2 id="team-h">Team</h2>

      {team.role === "member" ? (
        <>
          <p>
            You&apos;re working on {team.owner_email || "a colleague"}&apos;s studio. You share its designs, floor plans, studio
            settings and credits. Your own account&apos;s data is kept separately and comes back if you leave.
          </p>
          <button type="button" className="secondary" disabled={busy} onClick={() => run(leaveTeam, "You left the team.")}>
            Leave this team
          </button>
        </>
      ) : (
        <>
          <p>
            Invite up to {team.max} colleagues to work in your studio. They share your designs, floor plans, studio
            settings and credits. Each keeps their own sign-in.
          </p>
          {team.members.length > 0 && (
            <ul className="team-list">
              {team.members.map((m) => (
                <li key={m.id}>
                  <span>{m.email || "Team member"}</span>
                  <button type="button" className="text-button" disabled={busy} onClick={() => run(() => removeTeamMember(m.id), "Removed.")}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
          {team.invites.length > 0 && (
            <ul className="team-list">
              {team.invites.map((i) => (
                <li key={i.code}>
                  <span>
                    Open invite <code>{i.code}</code>
                  </span>
                  <button type="button" className="text-button" disabled={busy} onClick={() => run(() => cancelInvite(i.code), "Invite cancelled.")}>
                    Cancel
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setMessage(null);
              try {
                const result = await createInvite();
                setTeam(result);
                setFresh(result.code);
              } catch (err) {
                setMessage({ text: err instanceof ApiError ? err.message : "The invite could not be made.", error: true });
              } finally {
                setBusy(false);
              }
            }}
          >
            Make an invite code
          </button>
          {fresh && (
            <p className="notice" role="status">
              Send this code to your colleague: <code>{fresh}</code>. It works once and lasts 7 days. They enter it under
              Team on their own Account page.
            </p>
          )}

          <h3>Join someone else&apos;s studio</h3>
          <label className="field">
            <span className="field__label">Invite code</span>
            <input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" />
          </label>
          <button
            type="button"
            className="secondary"
            disabled={busy || !code.trim()}
            onClick={() => run(() => joinTeam(code.trim()), "You joined the team.").then(() => setCode(""))}
          >
            Join team
          </button>
        </>
      )}

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}
    </section>
  );
}
