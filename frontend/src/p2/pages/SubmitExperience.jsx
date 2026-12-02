// Submit an interview experience by typing, by recording a clip (sent to /api/transcribe), or by
// live speech (browser Web Speech API). Voice text lands in the same box the user types in, so
// reviewing the transcript = editing it. Submitting uses POST /api/experiences, which redacts names,
// phones, emails, USNs and URLs and tags topics, the same way for all three input modes.

import { useEffect, useState } from "react";
import { api } from "../api/client.js";
import { todayInIndia } from "../dates.js";
import { difficultyLabel } from "../difficulty";
import { useRecorder } from "../hooks/useRecorder.js";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition.js";

const MAX_LENGTH = 10000; // same limit as the backend
const MODE_LABEL = { text: "typed", audio: "recorded audio", live: "live speech" };

export default function SubmitExperience({ login }) {
  const [form, setForm] = useState({ drive_id: "", round_name: "", experience_date: "" });
  // Drives for the dropdown: Person 1's GET /api/drives-options (public: only company, role, year, status; no people)
  const [drives, setDrives] = useState(null); // null = loading
  const [drivesError, setDrivesError] = useState(null);
  const [text, setText] = useState("");
  const [inputMode, setInputMode] = useState("text");
  const [reviewNote, setReviewNote] = useState(false);
  const [questions, setQuestions] = useState(""); // one per line
  const [difficulty, setDifficulty] = useState("");
  const [originalText, setOriginalText] = useState(null); // the student's own text, while the AI version is shown
  const [suggestion, setSuggestion] = useState(null);
  const [busy, setBusy] = useState(null); // null | "transcribing" | "structuring" | "submitting"
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    let current = true;
    api.driveOptions()
      .then((rows) => current && setDrives(rows))
      .catch((err) => current && (setDrives([]), setDrivesError(err.message)));
    return () => { current = false; };
  }, []);

  const recorder = useRecorder();
  const speech = useSpeechRecognition({ onFinal: (phrase) => addVoiceText(phrase, "live") });

  const canSubmitRole = ["alumni", "admin"].includes(login?.role);
  const roleMessage = canSubmitRole
    ? null
    : login?.role
      ? "Only alumni and admins can submit experiences."
      : "Log in as an alumnus first";

  function addVoiceText(newText, mode) {
    if (!newText) return;
    setText((prev) => (prev.trim() ? `${prev.trimEnd()} ${newText}` : newText));
    setInputMode(mode);
    setReviewNote(true);
  }

  function onTextChange(e) {
    setText(e.target.value);
    if (!e.target.value.trim()) {
      setInputMode("text"); // box cleared: start over as typed text
      setReviewNote(false);
      forgetSuggestion();
    }
  }

  function updateField(e) {
    setForm({ ...form, [e.target.name]: e.target.value });
  }

  async function toggleRecording() {
    setError(null);
    if (!recorder.recording) {
      await recorder.start();
      return;
    }
    const blob = await recorder.stop();
    if (!blob || blob.size === 0) return;
    setBusy("transcribing");
    try {
      const { transcript } = await api.transcribe(blob);
      addVoiceText(transcript, "audio");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  function toggleLive() {
    setError(null);
    if (speech.listening) speech.stop();
    else speech.start();
  }

  function forgetSuggestion() {
    setOriginalText(null);
    setSuggestion(null);
  }

  // Fills the form with editable suggestions. On any failure nothing on the page changes.
  async function suggestStructure() {
    setError(null);
    setBusy("structuring"); // the text box is locked meanwhile, so the answer can't overwrite newer typing
    try {
      const s = await api.structure(text);
      setOriginalText((earlier) => earlier ?? text);
      setText(s.cleaned_text);
      setQuestions(s.questions.join("\n"));
      setDifficulty(s.difficulty === "unknown" ? "" : s.difficulty);
      setForm((f) => ({
        ...f,
        round_name: f.round_name.trim() || s.round_name, // never overwrite what the student typed
        drive_id: s.drives.length === 1 ? String(s.drives[0].drive_id) : f.drive_id,
      }));
      setSuggestion(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  function restoreText() {
    setText(originalText);
    forgetSuggestion();
  }

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setResult(null);
    if (!form.drive_id) {
      setError("Choose the drive (company, role and year) first.");
      return;
    }
    if (form.experience_date > todayInIndia()) { // YYYY-MM-DD strings compare correctly
      setError("The date of the round cannot be in the future.");
      return;
    }
    setBusy("submitting");
    try {
      const saved = await api.submitExperience({
        drive_id: Number(form.drive_id),
        round_name: form.round_name,
        experience_date: form.experience_date,
        experience_text: text,
        input_mode: inputMode,
        questions: questions.split("\n").map((q) => q.trim()).filter(Boolean),
        difficulty: difficulty || null,
      });
      setResult(saved);
      // Step H: the date is cleared too, so the next experience never silently reuses the last one's date
      setForm((f) => ({ ...f, experience_date: "" }));
      setText("");
      setQuestions("");
      setDifficulty("");
      forgetSuggestion();
      setInputMode("text");
      setReviewNote(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  const voiceBusy = recorder.recording || speech.listening || busy === "transcribing";

  return (
    <section className="page-content">
      <p className="muted p2-intro">
        It is anonymised before it is stored (names, phone numbers, emails, USNs and links are removed) and a
        moderator approves it before anyone can read it. Readers see e.g. "ISE student, 2026 batch".
      </p>

      {roleMessage && <p className="alert-banner warning">{roleMessage}</p>}

      <div className="p2-stack">
      <form onSubmit={submit} className="form panel">
        <div className="form-grid">
          <label className="form-field">
            Drive (Company · Role · Year)
            {/* the value sent is still drive_id */}
            <select name="drive_id" required value={form.drive_id} onChange={updateField} disabled={drives === null}>
              <option value="">{drives === null ? "Loading drives…" : "Choose a drive…"}</option>
              {(drives || []).map((d) => (
                <option key={d.drive_id} value={String(d.drive_id)}>
                  {d.company_name} · {d.role} · {d.year}
                </option>
              ))}
            </select>
            {drivesError && <span className="error small">Could not load the drives: {drivesError}</span>}
          </label>
          <label className="form-field">
            Round
            <input className="plain-input"
              name="round_name" required maxLength={100} placeholder="e.g. Technical 1"
              value={form.round_name} onChange={updateField}
            />
          </label>
          <label className="form-field">
            Date of the round
            <input className="plain-input"
              name="experience_date" type="date" required max={todayInIndia()} autoComplete="off"
              value={form.experience_date} onChange={updateField}
            />
          </label>
        </div>

        {/* starting needs a role that may submit; stopping is always allowed, so the mic can't get stuck on */}
        <div className="button-row">
          {recorder.supported && (
            <button type="button" onClick={toggleRecording}
              disabled={!recorder.recording && (!canSubmitRole || speech.listening || busy !== null)}
              className={`secondary-btn${recorder.recording ? " recording" : ""}`}>
              {recorder.recording ? "■ Stop recording" : "● Record a clip"}
            </button>
          )}
          {speech.supported ? (
            <button type="button" onClick={toggleLive}
              disabled={!speech.listening && (!canSubmitRole || recorder.recording || busy !== null)}
              className={`secondary-btn${speech.listening ? " recording" : ""}`}>
              {speech.listening ? "■ Stop live speech" : "🎙 Live speech"}
            </button>
          ) : (
            <span className="muted small">Live speech needs Chrome or Edge.</span>
          )}
        </div>
        <p className="muted small">
          Recorded clips are transcribed by our server and never stored. Live speech is recognised by your
          browser's speech service (Google in Chrome, Microsoft in Edge).
        </p>

        {busy === "transcribing" && <p className="alert-banner info">Transcribing your recording…</p>}
        {reviewNote && (
          <p className="alert-banner info">
            Review the transcript below: fix anything that was misheard before you submit.
          </p>
        )}

        <label className="form-field">
          Your experience <span className="muted small">(source: {MODE_LABEL[inputMode]})</span>
          <textarea className="plain-input"
            rows={12} required maxLength={MAX_LENGTH} value={text} onChange={onTextChange}
            readOnly={busy === "structuring"}
            placeholder="Type here, or use a voice button above. What was asked? Which topics? How hard was it?"
          />
        </label>
        {speech.listening && <p className="interim">Hearing: {speech.interim || "…"}</p>}
        <p className="muted small right">{text.length} / {MAX_LENGTH}</p>

        <div className="button-row">
          <button type="button" className="secondary-btn" onClick={suggestStructure} disabled={!canSubmitRole || busy !== null || voiceBusy || !text.trim()}>
            {busy === "structuring" ? "Asking…" : "✨ Suggest structure (AI)"}
          </button>
          {originalText !== null && <button type="button" className="secondary-btn" disabled={busy !== null} onClick={restoreText}>Restore my text</button>}
          <p className="muted small">
            Optional. Names and contact details are removed first, then only the redacted text is sent to Groq (USA).
            Never your recording.
          </p>
        </div>
        {suggestion && (
          <div className="alert-banner info" role="status">
            <p>
              <strong>AI suggestions: check everything below before you submit.</strong> The AI can be wrong or leave
              things out.
            </p>
            {suggestion.company === "unknown" ? (
              <p>No known company was recognised: choose the drive yourself.</p>
            ) : suggestion.drives.length === 0 ? (
              <p>Company: {suggestion.company}, but it has no drives yet: choose the drive yourself.</p>
            ) : suggestion.drives.some((d) => String(d.drive_id) === form.drive_id) ? (
              // Step H: the chosen drive already fits the AI's company, so no drive hint (and never a database id)
              <p>Company: {suggestion.company} (fits the drive you chose).</p>
            ) : (
              <p>
                {form.drive_id ? "The text mentions" : "Company:"} {suggestion.company}
                {form.drive_id ? ", not the company of the drive you chose. Its drives: " : ". Choose your drive: "}
                {suggestion.drives.map((d) => (
                  <button
                    key={d.drive_id} type="button"
                    className="pill-button" style={{ margin: "4px 6px 0 0" }}
                    onClick={() => setForm({ ...form, drive_id: String(d.drive_id) })}
                  >
                    {d.role} {d.year}
                  </button>
                ))}
              </p>
            )}
          </div>
        )}

        <label className="form-field">
          Questions asked <span className="muted small">(optional, one per line)</span>
          <textarea className="plain-input" rows={4} value={questions} onChange={(e) => setQuestions(e.target.value)} />
        </label>
        <label className="form-field">
          Difficulty <span className="muted small">(optional)</span>
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="">Not stated</option>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
        </label>

        {(error || recorder.error || speech.error) && (
          <p className="alert-banner error">{error || recorder.error || speech.error}</p>
        )}

        <button type="submit" className="primary-button" disabled={busy !== null || voiceBusy || !text.trim()}>
          {busy === "submitting" ? "Submitting…" : "Submit for moderation"}
        </button>
      </form>

      {result && (
        // Step H: laid out like an experience card (small labels, pills), not as big plain text
        <div className="panel p2-result" role="status">
          <h3>Submitted. Waiting for moderation <span className="item-number">#{result.experience_id}</span></h3>
          <p className="muted small">This is exactly what was stored after anonymisation:</p>
          <blockquote>{result.text}</blockquote>
          {result.questions?.length > 0 && (
            <>
              <p className="p2-label">Questions asked</p>
              <ul className="questions">{result.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
            </>
          )}
          <div className="topics-cloud">
            {result.difficulty && <span className="count-pill">Difficulty: {difficultyLabel(result.difficulty)}</span>}
            {result.topics.length
              ? result.topics.map((t) => <span key={t} className="topic-pill">{t}</span>)
              : <span className="muted small">Topics: none detected</span>}
            {result.question_types.map((q) => <span key={q} className="count-pill">{q} questions</span>)}
          </div>
        </div>
      )}
      </div>
    </section>
  );
}
