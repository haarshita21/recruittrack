// Public page: approved experiences, filtered by company and topic. No login needed.
// Anonymity comes from the backend, which sends "ISE student, 2026 batch" and never a name or student_id.
// This page shows only the fields listed in ExperienceCard.
// The filters live in the URL (/experiences?company=1&topic=DBMS), so a filtered view can be shared,
// bookmarked, and survives a reload.

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Filter } from "lucide-react";
import { api } from "../api/client.js";
import { externalLabel } from "../sources.js";
import { TOPICS } from "../topics.js";
import { difficultyLabel } from "../difficulty";

const LIMIT = 100; // the API's maximum
// badge colour per source verification (her verify-badge classes)
const TRUST_BADGE = { unverified: "pending", corroborated: "corroborated", verified: "verified", rejected: "rejected" };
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
    <section className="page-content">
      <p className="muted p2-intro">
        Interview experiences checked by a moderator. Contributors are anonymous: names and contact details are removed.
        Posts marked "External" come from public websites, not from RVCE students.
      </p>

      <div className="panel dashboard-filters">
        <span className="filter-group-title"><Filter size={15} aria-hidden="true" /> Filter experiences</span>
        <div className="filter-controls-row">
        <label className="p2-filter">
          Company
          <select className="filter-select" value={company} onChange={(e) => setFilter("company", e.target.value)}>
            <option value="">All companies</option>
            {unlisted && <option value={company}>Selected company</option>}
            {companies.map((c) => (
              <option key={c.company_id} value={c.company_id}>{c.company_name} ({c.approved_count})</option>
            ))}
          </select>
        </label>
        <label className="p2-filter">
          Topic
          <select className="filter-select" value={topic} onChange={(e) => setFilter("topic", e.target.value)}>
            <option value="">All topics</option>
            {TOPICS.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        {filtered && <button type="button" className="secondary-btn-sm" onClick={() => setParams({})}>Clear filters</button>}
        </div>
      </div>
      {companiesError && <p className="alert-banner warning">The company list could not be loaded.</p>}

      {error ? (
        <p className="alert-banner error" role="alert">
          {error} <button type="button" className="secondary-btn-sm" onClick={() => setRetries((n) => n + 1)}>Try again</button>
        </p>
      ) : items === null ? (
        <p className="empty-state">Loading…</p>
      ) : (
        <div className="experience-list">
          <p className="muted" role="status">
            {items.length === 0
              ? filtered ? "No approved experiences match these filters." : "No approved experiences yet."
              : `${items.length} ${items.length === 1 ? "experience" : "experiences"}, most recently submitted first.`}
          </p>
          {items.length === LIMIT && <p className="alert-banner info">Showing the newest {LIMIT}. Use the filters to narrow down.</p>}
          {items.map((item) => <ExperienceCard key={item.experience_id} item={item} />)}
        </div>
      )}
    </section>
  );
}

function ExperienceCard({ item }) {
  const external = externalLabel(item);
  return (
    <article className="experience-card" aria-label={`${item.company_name}, ${item.round_name}`}>
      <div className="experience-top">
        <div className="experience-company-block">
          <div className="company-logo" aria-hidden="true">{item.company_name.charAt(0)}</div>
          <div>
            <h3>
              {item.company_name} · {item.role} {item.year}
              {external && <span className="verify-badge external">{external}</span>}
            </h3>
            <span className="experience-role">{item.round_name} · {item.experience_date}</span>
          </div>
        </div>
        <span className={`verify-badge ${TRUST_BADGE[item.source_verification] ?? "pending"}`}>
          {SOURCE_TRUST[item.source_verification] ?? item.source_verification}
        </span>
      </div>
      <blockquote>{item.text}</blockquote>
      {item.questions?.length > 0 && (
        <ul className="questions">{item.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
      )}
      <div className="topics-cloud">
        {item.difficulty && <span className="count-pill">Difficulty: {difficultyLabel(item.difficulty)}</span>}
        {item.topics.map((t) => <span key={t} className="topic-pill">{t}</span>)}
        {item.question_types.map((q) => <span key={q} className="count-pill">{q} questions</span>)}
      </div>
      <div className="experience-footer" style={{ marginTop: 14 }}>
        <span>{item.contributor}</span>
        <span>Anonymised · moderator-approved</span>
      </div>
    </article>
  );
}
