// Public page: approved experiences, filtered by company and topic. No login needed.
// Anonymity comes from the backend, which sends "ISE student, 2026 batch" and never a name or student_id.
// This page shows only the fields listed in ExperienceCard.
// The filters live in the URL (/experiences?company=1&topic=DBMS), so a filtered view can be shared,
// bookmarked, and survives a reload.

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client.js";
import { externalLabel } from "../sources.js";
import { TOPICS } from "../topics.js";

const LIMIT = 100; // the API's maximum
const SOURCE_TRUST = {
  unverified: "source not verified yet",
  corroborated: "source corroborated",
  verified: "source verified",
  rejected: "source not trusted",
};

export default function StudentExperiences() {
  const [params, setParams] = useSearchParams();
  // ignore nonsense typed into the URL
  const company = /^[1-9]\d{0,8}$/.test(params.get("company") ?? "") ? params.get("company") : "";
  const topic = TOPICS.includes(params.get("topic")) ? params.get("topic") : "";

  const [companies, setCompanies] = useState([]);
  const [companiesError, setCompaniesError] = useState(false);
  const [items, setItems] = useState(null); // null = loading
  const [error, setError] = useState(null);
  const [retries, setRetries] = useState(0);

  useEffect(() => {
    let current = true;
    setCompaniesError(false);
    api.experienceCompanies()
      .then((data) => current && setCompanies(data.items))
      .catch(() => current && setCompaniesError(true));
    return () => { current = false; };
  }, [retries]);

  useEffect(() => {
    let current = true; // a slow answer for an OLD filter must not replace the new one
    setItems(null);
    setError(null);
    api.approvedExperiences({ company, topic, limit: LIMIT })
      .then((data) => current && setItems(data.items))
      .catch((err) => current && setError(err.message));
    return () => { current = false; };
  }, [company, topic, retries]);

  function setFilter(name, value) {
    const next = { company, topic, [name]: value };
    setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)));
  }

  const filtered = company || topic;
  const unlisted = company && !companies.some((c) => String(c.company_id) === company);

  return (
    <section className="page">
      <h1>Student experiences</h1>
      <p className="muted">
        Interview experiences checked by a moderator. Contributors are anonymous: names and contact details are removed.
        Posts marked "External" come from public websites, not from RVCE students.
      </p>

      <div className="filters">
        <label>
          Company
          <select value={company} onChange={(e) => setFilter("company", e.target.value)}>
            <option value="">All companies</option>
            {unlisted && <option value={company}>Selected company</option>}
            {companies.map((c) => (
              <option key={c.company_id} value={c.company_id}>{c.company_name} ({c.approved_count})</option>
            ))}
          </select>
        </label>
        <label>
          Topic
          <select value={topic} onChange={(e) => setFilter("topic", e.target.value)}>
            <option value="">All topics</option>
            {TOPICS.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        {filtered && <button type="button" onClick={() => setParams({})}>Clear filters</button>}
      </div>
      {companiesError && <p className="warning">The company list could not be loaded.</p>}

      {error ? (
        <p className="error" role="alert">
          {error} <button type="button" onClick={() => setRetries((n) => n + 1)}>Try again</button>
        </p>
      ) : items === null ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <p className="muted" role="status">
            {items.length === 0
              ? filtered ? "No approved experiences match these filters." : "No approved experiences yet."
              : `${items.length} ${items.length === 1 ? "experience" : "experiences"}, most recently submitted first.`}
          </p>
          {items.length === LIMIT && <p className="info">Showing the newest {LIMIT}. Use the filters to narrow down.</p>}
          {items.map((item) => <ExperienceCard key={item.experience_id} item={item} />)}
        </>
      )}
    </section>
  );
}

function ExperienceCard({ item }) {
  const external = externalLabel(item);
  return (
    <article className="card" aria-label={`${item.company_name}, ${item.round_name}`}>
      <h2>
        {item.company_name} · {item.role} {item.year}
        {external && <span className="badge external">{external}</span>}
      </h2>
      <p className="muted small">{item.round_name} · {item.experience_date}</p>
      <blockquote>{item.text}</blockquote>
      {item.questions?.length > 0 && (
        <ul className="questions">{item.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
      )}
      <p className="tags">
        {item.difficulty && <span className="badge">Difficulty: {item.difficulty}</span>}
        {[...item.topics, ...item.question_types.map((q) => `${q} questions`)].map((t) => <span key={t} className="badge">{t}</span>)}
      </p>
      <p className="muted small">
        {item.contributor} · {SOURCE_TRUST[item.source_verification] ?? item.source_verification}
      </p>
    </article>
  );
}
