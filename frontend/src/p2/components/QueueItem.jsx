// One experience in the Verification Queue: facts, redacted text, warnings, Approve/Reject, history.

import { useState } from "react";
import { CheckCircle2, XCircle } from "lucide-react";
import { api } from "../api/client.js";
import { externalLabel } from "../sources.js";
import HighlightedText from "./HighlightedText.jsx";
import { difficultyLabel } from "../difficulty";

const SOURCE_LABEL = { placement_cell: "Placement cell", student: "Student", external: "External" };
const CONFIRM = {
  approved: { verb: "Approve", effect: "This publishes the text and can't be undone here." },
  rejected: { verb: "Reject", effect: "The text will not be published, and this can't be undone here." },
};
const MODE_LABEL = { text: "typed", audio: "recorded audio", live: "live speech" };

export default function QueueItem({ item }) {
  const [status, setStatus] = useState("pending");
  const [choice, setChoice] = useState(null); // null | "approved" | "rejected": waiting for Confirm
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState(null); // null = not loaded
  const [showHistory, setShowHistory] = useState(false);

  const id = item.experience_id;
  const names = item.possible_names ?? [];

  // Also takes the current status from the server, e.g. when another admin decided first.
  async function loadHistory() {
    const data = await api.experienceHistory(id);
    setHistory(data.history);
    setStatus(data.moderation_status);
  }

  async function toggleHistory() {
    if (showHistory) return setShowHistory(false);
    setError(null);
    try {
      await loadHistory();
      setShowHistory(true);
    } catch (err) {
      setError(`Could not load the history: ${err.message}`);
    }
  }

  async function decide(newStatus) {
    setBusy(true);
    setError(null);
    try {
      const saved = await api.setExperienceStatus(id, newStatus);
      setStatus(saved.moderation_status);
    } catch (err) {
      setError(err.message);
      if (err.status !== 409) { // not decided: let the admin try again
        setChoice(null);
        setBusy(false);
        return;
      }
    }
    setChoice(null);
    // Decided, by us or (409) by another admin: show the row the MySQL trigger wrote.
    try {
      await loadHistory();
      setShowHistory(true);
    } catch (err) {
      setError(`Could not load the history: ${err.message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="experience-card" aria-label={`Experience ${id}`}>
      <div className="experience-top">
        <div className="experience-company-block">
          <div className="company-logo" aria-hidden="true">{item.company_name.charAt(0)}</div>
          <div>
            <h3>
              <span className="item-number">#{id}</span> · {item.company_name} · {item.role} {item.year}
              <span className={`verify-badge ${status}`}>{status}</span>
              {externalLabel(item) && <span className="verify-badge external">{externalLabel(item)}</span>}
            </h3>
            <span className="experience-role">{item.round_name} · {item.contributor}</span>
          </div>
        </div>
      </div>
      <dl className="facts">
        <div><dt>Round</dt><dd>{item.round_name}</dd></div>
        <div><dt>Date of round</dt><dd>{item.experience_date}</dd></div>
        <div><dt>Source</dt><dd>{SOURCE_LABEL[item.source_type] ?? item.source_type}</dd></div>
        <div><dt>Source verification</dt><dd><span className={`verify-badge ${item.source_verification}`}>{item.source_verification}</span></dd></div>
        <div><dt>Contributor</dt><dd>{item.contributor}</dd></div>
        <div><dt>Entered as</dt><dd>{MODE_LABEL[item.input_mode] ?? item.input_mode}</dd></div>
        <div><dt>Submitted</dt><dd>{item.created_at.replace("T", " ")}</dd></div>
      </dl>

      {/^https?:\/\//.test(item.source_url ?? "") && (
        <p className="muted small">
          Public post: <a href={item.source_url} target="_blank" rel="noopener noreferrer nofollow">{item.source_url}</a>
        </p>
      )}
      {names.length > 0 && (
        <p className="alert-banner warning" role="alert" style={{ marginBottom: 12 }}>
          Possible names not redacted: <strong>{names.join(", ")}</strong>. Check them before approving.
        </p>
      )}
      <blockquote><HighlightedText text={item.text} words={names} /></blockquote>
      {item.questions?.length > 0 && (
        <ul className="questions">
          {item.questions.map((q, i) => <li key={i}><HighlightedText text={q} words={names} /></li>)}
        </ul>
      )}
      <div className="topics-cloud">
        {item.difficulty && <span className="count-pill">Difficulty: {difficultyLabel(item.difficulty)}</span>}
        {item.topics.length
          ? item.topics.map((t) => <span key={t} className="topic-pill">{t}</span>)
          : <span className="muted small">Topics: none detected</span>}
      </div>

      {error && <p className="alert-banner error" style={{ marginTop: 12 }}>{error}</p>}

      {choice && (
        <div className="alert-banner warning confirm" style={{ marginTop: 12 }} role="group" aria-label={`Confirm decision on #${id}`}>
          <p><strong>{CONFIRM[choice].verb} #{id}? {CONFIRM[choice].effect}</strong></p>
          {/* Cancel is first and focused: a double click or Enter can't confirm by accident */}
          <div className="button-row">
            <button type="button" className="secondary-btn-sm" autoFocus disabled={busy} onClick={() => setChoice(null)}>Cancel</button>
            <button
              type="button" className={choice === "approved" ? "primary-btn-sm" : "danger-btn-sm"}
              disabled={busy} onClick={() => decide(choice)}
            >
              Confirm {CONFIRM[choice].verb.toLowerCase()}
            </button>
          </div>
        </div>
      )}

      <div className="button-row" style={{ marginTop: 14 }}>
        {status === "pending" && !choice && (
          <>
            <button type="button" className="success-btn-sm" disabled={busy} onClick={() => setChoice("approved")}>
              <CheckCircle2 size={14} aria-hidden="true" /> Approve
            </button>
            <button type="button" className="danger-btn-sm" disabled={busy} onClick={() => setChoice("rejected")}>
              <XCircle size={14} aria-hidden="true" /> Reject
            </button>
          </>
        )}
        <button type="button" className="secondary-btn-sm" disabled={busy} onClick={toggleHistory}>
          {showHistory ? "Hide history" : "Show history"}
        </button>
      </div>

      {showHistory && history && (
        history.length === 0 ? (
          <p className="muted small">No status changes yet.</p>
        ) : (
          <ul className="history">
            {history.map((h, i) => (
              <li key={i}>
                {h.changed_at.replace("T", " ")}: {h.old_status} → <strong>{h.new_status}</strong> by{" "}
                {h.changed_by === null ? "unknown (changed outside the website)" : `user ${h.changed_by}`}
              </li>
            ))}
          </ul>
        )
      )}
    </article>
  );
}
