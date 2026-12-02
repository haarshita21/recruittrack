// Admin: add one public post for a company that has no approved experience yet.
// Automatic: search, then the first relevant pages are read and summarised, and the form is filled in. Fallback: paste the post.
// Either way the admin reviews here (the Verification Queue can't edit a text), and only the summary and the link are stored.

import { useEffect, useRef, useState } from "react";
import { api } from "../api/client.js";
import { copied } from "../copied.js";
import { todayInIndia } from "../dates.js";

const MAX_POST = 10000; // same limits as the backend
const MAX_SUMMARY = 1000;
const PAGES_READ = 2; // automatically, at most
const TOPICS = ["DSA", "DBMS", "OOP", "Operating Systems", "Computer Networks", "Projects", "Aptitude", "HR"];
const EMPTY = { drive: "", url: "", date: "", round: "", text: "", questions: "", difficulty: "", topics: [] };

const isEmpty = (form, post) => !post.trim() && !["url", "round", "text", "questions", "difficulty"].some((k) => form[k].trim());
const site = (url) => { try { return new URL(url).hostname; } catch { return url; } };
const asForm = (ai) => ({
  text: ai.summary, round: ai.round_name, questions: ai.questions.join("\n"), difficulty: ai.difficulty === "unknown" ? "" : ai.difficulty,
  topics: ai.topics,
});

export default function RecruitmentIntelligence({ login }) {
  return (
    <section className="page-content">
      {login?.role === "admin" ? (
        <External key={login.userId} />
      ) : (
        <p className="alert-banner warning" role="alert">
          {login?.role
            ? `Not allowed: only admins can add external posts (you are logged in as ${login.role}).`
            : "Not allowed: log in as an admin first."}
        </p>
      )}
    </section>
  );
}

function External() {
  const [companies, setCompanies] = useState(null); // null = loading
  const [loadError, setLoadError] = useState(null);
  const [reloads, setReloads] = useState(0);
  const [companyId, setCompanyId] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [post, setPost] = useState(""); // the pasted post: only for the AI and the copy check, never submitted
  const [found, setFound] = useState(null); // {found, results}; each result may get .ai or .failed
  const [searchError, setSearchError] = useState(null);
  const [filledBy, setFilledBy] = useState(null); // null | "page" | "link" (from the search) | "paste"
  const [otherCompany, setOtherCompany] = useState(false);
  const [before, setBefore] = useState(null); // for Undo
  const [busy, setBusy] = useState(null); // null | "searching" | the url being read | "summarising" | "submitting"
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const latest = useRef(); // the form as it is when an answer arrives, not when the question was asked
  latest.current = { form, post };

  useEffect(() => {
    let current = true;
    setLoadError(null);
    api.fallbackCompanies()
      .then((data) => current && setCompanies(data.items))
      .catch((err) => current && setLoadError(err.message));
    return () => { current = false; };
  }, [reloads]);

  const reload = <button type="button" className="secondary-btn" onClick={() => setReloads((n) => n + 1)}>Reload the list</button>;
  if (loadError) return <><p className="alert-banner error" role="alert">{loadError}</p>{reload}</>;
  if (companies === null) return <p className="empty-state">Loading…</p>;
  if (companies.length === 0) return <p className="alert-banner info">Every company already has an approved experience. {reload}</p>;

  const company = companies.find((c) => String(c.company_id) === companyId);
  const set = (change) => setForm((f) => ({ ...f, ...change }));
  const field = (name) => ({ value: form[name], onChange: (e) => set({ [name]: e.target.value }) });

  function filled(by, ai = null) {
    setFilledBy(by);
    setOtherCompany(Boolean(ai?.other_company));
  }

  function chooseCompany(e) {
    const next = companies.find((c) => String(c.company_id) === e.target.value);
    setCompanyId(e.target.value);
    setFound(null);
    setSearchError(null);
    setBefore(null);
    setOtherCompany(false);
    // never submit one company's search result for another; what the admin wrote stays
    if (filledBy === "page") setForm(EMPTY);
    if (filledBy === "link") set({ url: "" });
    if (filledBy === "page" || filledBy === "link") filled(null);
    set({ drive: next?.drives.length === 1 ? String(next.drives[0].drive_id) : "" });
  }

  const mark = (url, change) =>
    setFound((f) => ({ ...f, results: f.results.map((r) => (r.url === url ? { ...r, ...change } : r)) }));

  // -> the AI's suggestion, or null
  async function readPage(item) {
    setBusy(item.url);
    try {
      const ai = await api.readResult(Number(companyId), item.url, item.token);
      mark(item.url, { ai });
      return ai;
    } catch {
      mark(item.url, { failed: true }); // the reason is in the backend's log; for the admin the way on is the same
      return null;
    }
  }

  async function search() {
    setSearchError(null);
    setFound(null);
    setBusy("searching"); // the company can't be changed until everything is done
    try {
      const answer = await api.searchWeb(Number(companyId));
      setFound(answer);
      const tried = [];
      for (const item of answer.results) {
        // another website the second time: if one blocks the search tool, its other pages probably do too
        if (tried.length === PAGES_READ || !item.certain || tried.some((t) => site(t) === site(item.url))) continue;
        tried.push(item.url);
        const ai = await readPage(item);
        if (ai) {
          if (isEmpty(latest.current.form, latest.current.post)) applyPage(item, ai); // never over the admin's own work
          break;
        }
      }
    } catch (err) {
      setSearchError(err.message);
    } finally {
      setBusy(null);
    }
  }

  async function readAndShow(item) {
    await readPage(item);
    setBusy(null);
  }

  function applyPage(item, ai) {
    const now = latest.current;
    setBefore(isEmpty(now.form, now.post) ? null : { ...now, filledBy });
    // everything else in the form belonged to another post: empty it, keep the drive
    setForm((f) => ({ ...EMPTY, drive: f.drive, url: item.url, ...(ai ? asForm(ai) : {}) }));
    setPost("");
    filled(ai ? "page" : "link", ai);
    setError(null);
    setResult(null);
  }

  function undo() {
    setForm(before.form);
    setPost(before.post);
    setFilledBy(before.filledBy);
    setOtherCompany(false);
    setBefore(null);
  }

  async function summarise() {
    setError(null);
    setBusy("summarising"); // the box with the post is locked meanwhile
    try {
      const ai = await api.summarisePost(Number(companyId), post);
      setForm((f) => ({ ...f, ...asForm(ai), round: f.round.trim() || ai.round_name }));
      // a link that came from the search still belongs to its company
      filled(filledBy === "link" || filledBy === "page" ? "page" : "paste", ai);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  const isCopied = copied(form.text, post);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setResult(null);
    if (form.date > todayInIndia()) return setError("The date cannot be in the future.");
    if (isCopied) return setError("The summary copies a part of the post. Please write it in other words.");
    setBusy("submitting");
    try {
      setResult(await api.addExternal({
        drive_id: Number(form.drive),
        source_url: form.url.trim(),
        round_name: form.round,
        experience_date: form.date,
        experience_text: form.text,
        questions: form.questions.split("\n").map((q) => q.trim()).filter(Boolean),
        difficulty: form.difficulty || null,
        topics: form.topics,
      }));
      // the same post may describe another round: keep drive and link. The date is cleared (Step H): our AI suggestions
      // never contain a date, so it is always typed by the admin and must not carry over to the next round unseen.
      setForm((f) => ({ ...EMPTY, drive: f.drive, url: f.url }));
      setPost("");
      filled(filledBy === "page" || filledBy === "link" ? "link" : null);
      setBefore(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  const reading = found?.results.some((r) => r.url === busy);

  return (
    <>
      <p className="muted p2-intro">
        For companies without any approved experience. Search the web, or paste one public post yourself. Only a short summary and
        the link are stored, anonymised, as <strong>external and unverified</strong>, and wait in the Verification Queue.
      </p>

      <div className="p2-stack">
      <form onSubmit={submit} className="form panel">
        <div className="form-grid">
          <label className="form-field">
            Company without approved experiences
            <select required value={companyId} onChange={chooseCompany} disabled={busy !== null}>
              <option value="">Choose…</option>
              {companies.map((c) => (
                <option key={c.company_id} value={c.company_id} disabled={c.drives.length === 0}>
                  {c.company_name}{c.drives.length === 0 ? " (no drive yet)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field">
            Drive
            <select required disabled={!company} {...field("drive")}>
              <option value="">Choose…</option>
              {company?.drives.map((d) => <option key={d.drive_id} value={d.drive_id}>{d.role} {d.year}</option>)}
            </select>
          </label>
        </div>

        {company && (
          <div className="button-row">
            <button type="button" className="secondary-btn" onClick={search} disabled={busy !== null}>
              {busy === "searching" ? "Searching…" : reading ? "Reading a page…" : "🔎 Search the web"}
            </button>
            <p className="muted small">
              Optional, takes up to two minutes. Sends only the company's name and fixed words ("campus placement online assessment
              interview experience") to Groq (USA), which searches and reads pages with Exa. Our server opens no page.
            </p>
            {searchError && <p className="alert-banner error" role="alert">{searchError} {searchError.includes("Reload the page") && reload}</p>}
          </div>
        )}
        {found && <SearchResults found={found} busy={busy} onUse={applyPage} onRead={readAndShow} />}
        {before && <button type="button" className="secondary-btn" disabled={busy !== null} onClick={undo}>Undo "Use"</button>}

        <label className="form-field">
          Address of the public post <span className="muted small">(only admins can see it)</span>
          <input className="plain-input" type="url" required maxLength={500} placeholder="https://www.reddit.com/…" {...field("url")} />
        </label>

        <details open={filledBy === "link" || post !== "" || undefined}>
          <summary>Page couldn't be read, or no search? Paste the post here</summary>
          <label className="form-field">
            Pasted post <span className="muted small">(not stored)</span>
            <textarea className="plain-input"
              rows={8} maxLength={MAX_POST} readOnly={busy === "summarising"} value={post} onChange={(e) => setPost(e.target.value)}
              placeholder="Paste only the part about the interview. Leave out user names and comments."
            />
          </label>
          <div className="button-row">
            <button type="button" className="secondary-btn" onClick={summarise} disabled={busy !== null || !post.trim() || !company}>
              {busy === "summarising" ? "Asking…" : "✨ Suggest structure (AI)"}
            </button>
            <p className="muted small">
              Optional. Names and contact details are removed first, then only the redacted text is sent to Groq (USA).
              The address is not sent.
            </p>
          </div>
        </details>

        {(filledBy === "page" || filledBy === "paste") && (
          <p className="alert-banner warning" role="status">
            <strong>Filled in by AI: open the post and compare everything before you submit.</strong> The AI can be wrong.
          </p>
        )}
        {filledBy === "link" && !form.text && (
          <p className="alert-banner info" role="status">Only the address is filled in. Open the post and paste the relevant part above.</p>
        )}
        {otherCompany && (
          <p className="alert-banner warning" role="alert">The AI thinks this post is not about {company?.company_name ?? "the chosen company"}. Check the company.</p>
        )}

        <label className="form-field">
          Summary in your own words <span className="muted small">(this is stored and shown; {form.text.length}/{MAX_SUMMARY})</span>
          <textarea className="plain-input"
            rows={6} required maxLength={MAX_SUMMARY} readOnly={busy === "summarising"} {...field("text")}
            placeholder="Which rounds, what was asked, how difficult. Don't copy sentences."
          />
        </label>
        {isCopied && <p className="alert-banner warning" role="alert">This copies a part of the post. Please write it in other words.</p>}

        <div className="form-grid">
          <label className="form-field">
            Round
            <input className="plain-input" required maxLength={100} placeholder="e.g. Technical 1, Whole process" {...field("round")} />
          </label>
          <label className="form-field">
            Date of the round, or of the post if unknown
            <input className="plain-input" type="date" required max={todayInIndia()} autoComplete="off" {...field("date")} />
          </label>
          <label className="form-field">
            Difficulty <span className="muted small">(optional)</span>
            <select {...field("difficulty")}>
              <option value="">Not stated</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </label>
        </div>
        <label className="form-field">
          Questions asked <span className="muted small">(optional, one per line, at most 10)</span>
          <textarea className="plain-input" rows={4} {...field("questions")} />
        </label>

        <fieldset>
          <legend>Topics asked <span className="muted small">(topics found in the summary are added by themselves)</span></legend>
          {TOPICS.map((t) => (
            <label key={t} className="check">
              <input
                type="checkbox" checked={form.topics.includes(t)}
                onChange={(e) => set({ topics: e.target.checked ? [...form.topics, t] : form.topics.filter((x) => x !== t) })}
              /> {t}
            </label>
          ))}
        </fieldset>

        {error && <p className="alert-banner error" role="alert">{error} {error.includes("Reload the page") && reload}</p>}
        <button type="submit" className="primary-button" disabled={busy !== null || !form.text.trim()}>
          {busy === "submitting" ? "Submitting…" : "Submit for moderation"}
        </button>
      </form>

      {result && (
        <div className="panel p2-result">
          <h3>Submitted. Waiting for moderation (#{result.experience_id}) <span className="verify-badge external">External, {result.source_verification}</span></h3>
          <p className="muted small">This is exactly what was stored after anonymisation:</p>
          <blockquote>{result.text}</blockquote>
          {result.questions.length > 0 && <ul>{result.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>}
          <p className="muted small">Source: {result.source_url}</p>
        </div>
      )}
      </div>
    </>
  );
}

// The addresses come from the search tool, not from the model. Still untrusted: only http(s) becomes a link.
function SearchResults({ found, busy, onUse, onRead }) {
  const results = found.results.filter((r) => /^https?:\/\//.test(r.url));
  if (results.length === 0) {
    return <p className="alert-banner info">No suitable post found ({found.found} results checked). You can still paste a post yourself.</p>;
  }
  return (
    <ul className="results" aria-label="Search results">
      {results.map((r) => (
        <li key={r.url}>
          <strong>{r.title}</strong>{!r.certain && <span className="muted small"> (maybe not about campus hiring here)</span>}
          <p className="small"><a href={r.url} target="_blank" rel="noopener noreferrer nofollow">{r.url}</a></p>
          {busy === r.url && <p className="muted">Reading this page…</p>}
          {r.ai && <p>{r.ai.summary}</p>}
          {r.failed && <p className="muted small">Summary not available: open the link</p>}
          {r.ai && <button type="button" className="secondary-btn" disabled={busy !== null} onClick={() => onUse(r, r.ai)}>Use this</button>}
          {!r.ai && !r.failed && <button type="button" className="secondary-btn" disabled={busy !== null} onClick={() => onRead(r)}>Read this page (AI)</button>}{" "}
          {!r.ai && <button type="button" className="secondary-btn" disabled={busy !== null} onClick={() => onUse(r, null)}>Use this link</button>}
        </li>
      ))}
    </ul>
  );
}
