// Company brief (Step I), for every logged-in role: one AI summary of what public websites say about a company's campus
// hiring, its questions and topics, and every website it came from. Shown only: nothing here is saved as an experience.
// The company is picked from the list (never typed). A brief is kept 24 hours for everybody; each user has 5 new searches a day.

import { useEffect, useState } from "react";
import { api } from "../api/client.js";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

export default function CompanyBrief() {
  const [companies, setCompanies] = useState(null); // null = loading
  const [loadError, setLoadError] = useState(null);
  const [left, setLeft] = useState(null);
  const [companyId, setCompanyId] = useState("");
  const [brief, setBrief] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let current = true;
    api.briefCompanies()
      .then((data) => { if (current) { setCompanies(data.items); setLeft(data.searches_left); } })
      .catch((e) => { if (current) setLoadError(e.message); });
    return () => { current = false; };
  }, []);

  const chosen = companies?.find((c) => String(c.company_id) === companyId);

  async function show() {
    setBusy(true);
    setError(null);
    setBrief(null);
    try {
      const data = await api.companyBrief(Number(companyId));
      setBrief(data);
      setLeft(data.searches_left);
      setCompanies((list) => list.map((c) => (c.company_id === data.company_id ? { ...c, ready: true } : c)));
    } catch (e) {
      setError(e.message);
      if (e.status === 429) setLeft(0);
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <section className="page-content"><p className="alert-banner error" role="alert">{loadError}</p></section>;
  if (!companies) return <section className="page-content"><p className="empty-state">Loading…</p></section>;

  const needsSearch = chosen && !chosen.ready;
  return (
    <section className="page-content">
      <p className="muted p2-intro">
        What public websites say about a company's campus hiring, summarised by AI. Not checked by anyone at RVCE: for
        verified accounts, see Student Experiences.
      </p>
      <div className="panel dashboard-filters">
        <div className="filter-controls-row">
          <label className="p2-filter">
            Company
            <select className="filter-select" value={companyId} disabled={busy}
                    onChange={(e) => { setCompanyId(e.target.value); setBrief(null); setError(null); }}>
              <option value="">Choose a company…</option>
              {companies.map((c) => (
                <option key={c.company_id} value={c.company_id}>{c.company_name}{c.ready ? " (ready)" : ""}</option>
              ))}
            </select>
          </label>
          <button type="button" className="primary-button" disabled={!chosen || busy || (needsSearch && left === 0)} onClick={show}>
            {busy ? "Searching… (up to a minute)" : chosen?.ready ? "Show brief" : "Search the web"}
          </button>
        </div>
        <p className="muted" role="status">
          {left === 0 ? "No new searches left today. Companies marked (ready) still open." : `New searches left today: ${left}.`}
          {" "}A brief someone searched in the last 24 hours opens without using a search.
        </p>
      </div>

      {error && <p className="alert-banner error" role="alert">{error}</p>}
      {brief && <Brief brief={brief} />}
    </section>
  );
}

// Same card as on Student Experiences (her experience-card, experience-top, topics-label, topic-pill; Person 2's blockquote
// and questions list), so the brief has her normal text sizes.
function Brief({ brief }) {
  return (
    <article className="experience-card" aria-label={`Company brief: ${brief.company_name}`}>
      <p className="alert-banner warning">{brief.label}</p>
      <div className="experience-top">
        <div className="experience-company-block">
          <div className="company-logo" aria-hidden="true">{brief.company_name.charAt(0)}</div>
          <div>
            <h3>{brief.company_name}</h3>
            <span className="experience-role">
              Searched {when(brief.searched_at)}{brief.cached ? " (saved brief, no search used)" : ""} · {brief.pages_read} of{" "}
              {brief.sources.length} websites summarised
            </span>
          </div>
        </div>
      </div>
      {brief.summary ? (
        <blockquote>{brief.summary}</blockquote>
      ) : (
        <p className="empty-state">No usable public account of this company's campus hiring was found.</p>
      )}
      {brief.questions.length > 0 && (
        <>
          <span className="topics-label">QUESTIONS MENTIONED</span>
          <ul className="questions">{brief.questions.map((q) => <li key={q}>{q}</li>)}</ul>
        </>
      )}
      {brief.topics.length > 0 && (
        <>
          <span className="topics-label">TOPICS</span>
          <div className="topics-cloud">{brief.topics.map((t) => <span key={t} className="topic-pill">{t}</span>)}</div>
        </>
      )}
      {brief.sources.length > 0 && (
        <>
          <span className="topics-label" style={{ marginTop: 14 }}>SOURCES</span>
          <ul className="questions brief-sources">
            {brief.sources.map((s, i) => (
              <li key={i}>
                {s.url ? <a href={s.url} target="_blank" rel="noopener noreferrer nofollow">{s.title}</a> : s.title}
                {" "}<span className="experience-role" style={{ display: "inline" }}>
                  ({s.site}{s.url ? "" : ", link hidden"}{s.used ? "" : ", found but not summarised"})
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}
