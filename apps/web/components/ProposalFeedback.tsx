"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError, approveDesign, fileUrl, getFeedback, reopenApproval, replyToClient, sendClientComment,
  type Feedback, type Proposal,
} from "@/lib/api";

const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Options, comments and approval on a proposal. Clients need no account. If the person looking is the
 *  designer who owns the design, they also get reply and reopen controls (the server decides; others see nothing extra). */
export function ProposalFeedback({ designId, proposal }: { designId: string; proposal: Proposal }) {
  const [feedback, setFeedback] = useState<Feedback>(proposal.feedback);
  const [owner, setOwner] = useState(false);
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const [agree, setAgree] = useState(false);
  const [signed, setSigned] = useState(proposal.contract.signed);
  const toSign = proposal.contract.fingerprint;
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  useEffect(() => {
    getFeedback(designId)
      .then((f) => {
        setOwner(true);
        setFeedback(f);
      })
      .catch(() => setOwner(false)); // not the owner: that's normal for a client
  }, [designId]);

  const run = async (what: string, action: () => Promise<Feedback | { feedback: Feedback }>, done: string) => {
    setBusy(what);
    setMessage(null);
    try {
      const result = await action();
      setFeedback("feedback" in result ? result.feedback : result);
      setMessage({ text: done });
      return true;
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "That didn't go through. Please try again.", error: true });
      return false;
    } finally {
      setBusy(null);
    }
  };

  async function comment(e: FormEvent) {
    e.preventDefault();
    const text1 = text;
    if (owner) {
      if (await run("comment", () => replyToClient(designId, text1), "Reply sent.")) setText("");
    } else if (await run("comment", () => sendClientComment(designId, name, text1), "Thank you. Your comment was sent.")) {
      setText("");
    }
  }

  async function approve(e: FormEvent) {
    e.preventDefault();
    const ok = await run(
      "approve",
      () => approveDesign(designId, name, note, agree, toSign),
      toSign ? "Thank you. You have signed, and the designer has your approval." : "Thank you. Your approval was sent to the designer.",
    );
    if (ok && toSign) setSigned(true);
  }

  const approved = feedback.approval;
  const otherChosen = proposal.chosen && proposal.chosen.id !== designId ? proposal.chosen : null;
  const thisVariant = proposal.options.find((o) => o.id === designId)?.variant;

  return (
    <section className="proposal__section no-print" aria-labelledby="feedback-h">
      <h2 id="feedback-h">{owner ? "Client feedback" : "Your feedback"}</h2>

      {proposal.options.length > 1 && (
        <div>
          <p className="muted">
            {owner ? "Options made together. Each has its own link and approval." : "Several options were made for you. Open each one, then approve the one you like."}
          </p>
          <ul className="options">
            {proposal.options.map((o) => (
              <li key={o.id}>
                <Link href={`/proposal/${o.id}`} aria-current={o.id === designId ? "page" : undefined}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={fileUrl(o.image_url)} alt={`Option ${o.variant ?? ""}`} loading="lazy" />
                  <span>
                    Option {o.variant ?? ""}
                    {o.id === designId ? " (this one)" : ""}
                    {proposal.chosen?.id === o.id ? " · chosen" : ""}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {signed && (
        <p>
          <Link href={`/proposal/${designId}/agreement`} className="text-button" target="_blank">
            View the signed agreement
          </Link>
        </p>
      )}

      {approved ? (
        <p className="notice" role="status">
          Approved by {approved.name} on {when(approved.at)}.{approved.note ? ` “${approved.note}”` : ""}
          {owner && (
            <>
              {" "}
              <button type="button" className="text-button" disabled={busy !== null} onClick={() => run("reopen", () => reopenApproval(designId), "Approval taken back.")}>
                Reopen
              </button>
            </>
          )}
        </p>
      ) : otherChosen ? (
        <p className="notice" role="status">
          {otherChosen.by} chose option {otherChosen.variant ?? ""}.{" "}
          <Link href={`/proposal/${otherChosen.id}`}>See that option</Link>
        </p>
      ) : (
        !owner && (
          <form onSubmit={approve} className="feedback-form">
            <h3>Approve {thisVariant ? `option ${thisVariant}` : "this design"}</h3>
            <label className="field">
              <span className="field__label">{toSign ? "Your full name (this is your signature)" : "Your name"}</span>
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoComplete="name" />
            </label>
            <label className="field">
              <span className="field__label">A note for the designer (optional)</span>
              <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
            </label>
            {toSign && (
              <>
                {proposal.studio.terms && <p className="proposal__terms">{proposal.studio.terms}</p>}
                <label>
                  <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> I agree to the quote
                  above{proposal.studio.terms ? " and these terms" : ""}, and typing my name counts as my signature.
                </label>
              </>
            )}
            <button type="submit" className="primary" disabled={busy !== null || !name.trim() || (!!toSign && !agree)}>
              {busy === "approve" ? "Sending…" : toSign ? "Sign and approve" : "Approve this design"}
            </button>
          </form>
        )
      )}

      {feedback.comments.length > 0 && (
        <ul className="comments" aria-label="Comments">
          {feedback.comments.map((c) => (
            <li key={c.id} className={c.side === "designer" ? "is-designer" : undefined}>
              <strong>{c.side === "designer" ? "Designer" : c.name}</strong> <span className="muted">{when(c.at)}</span>
              <p>{c.text}</p>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={comment} className="feedback-form">
        <h3>{owner ? "Reply to your client" : "Ask for a change or leave a comment"}</h3>
        {!owner && (
          <label className="field">
            <span className="field__label">Your name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoComplete="name" />
          </label>
        )}
        <label className="field">
          <span className="field__label">{owner ? "Your reply" : "Your comment"}</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} rows={3} />
        </label>
        <button type="submit" className="secondary" disabled={busy !== null || !text.trim()}>
          {busy === "comment" ? "Sending…" : owner ? "Send reply" : "Send comment"}
        </button>
      </form>

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}
    </section>
  );
}
