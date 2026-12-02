// Public page: assessment (OA) and interview patterns from placement history, by company and year.
// One filter row drives all four sections; the filters live in the URL, like on Student experiences.

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Filter } from "lucide-react";
import { api } from "../api/client.js";
import TopicChart from "../components/TopicChart.jsx";
import { difficultyLabel } from "../difficulty";

const dash = (value, unit = "") => (value === null || value === undefined ? "–" : `${value}${unit}`); // – = not recorded
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export default function Assessments() {
  const [params, setParams] = useSearchParams();
  // ignore nonsense typed into the URL
  const company = /^[1-9]\d{0,8}$/.test(params.get("company") ?? "") ? params.get("company") : "";
  const year = /^20\d\d$/.test(params.get("year") ?? "") ? params.get("year") : "";

  const [options, setOptions] = useState({ companies: [], years: [] });
  const [data, setData] = useState(null); // null = loading
  const [error, setError] = useState(null);
  const [retries, setRetries] = useState(0);

  // The choices come from all drives that have assessments, so a filter never offers an always-empty company.
  useEffect(() => {
    let current = true;
    api.assessments("patterns", {}).then(({ drives }) => {
      if (!current) return;
      const companies = [...new Map(drives.map((d) => [d.company_id, d.company_name]))].map(([id, name]) => ({ id: String(id), name }));
      setOptions({ companies, years: [...new Set(drives.map((d) => d.year))].sort((a, b) => b - a).map(String) });
    }).catch(() => {}); // the main request below shows the error
    return () => { current = false; };
  }, [retries]);

  useEffect(() => {
    let current = true; // a slow answer for an OLD filter must not replace the new one
    setData(null);
    setError(null);
    const get = (what) => api.assessments(what, { company, year });
    Promise.all([get("patterns"), get("topic-counts"), get("platforms"), get("difficulty")])
      .then(([patterns, topics, platforms, difficulty]) =>
        current && setData({ drives: patterns.drives, topics, platforms: platforms.platforms, levels: difficulty.levels }))
      .catch((err) => current && setError(err.message));
    return () => { current = false; };
  }, [company, year, retries]);

  function setFilter(name, value) {
    const next = { company, year, [name]: value };
    setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)));
  }

  const known = (list, value) => !value || list.includes(value);

  return (
    <section className="page-content">
      <p className="muted p2-intro">What companies asked in online assessments and interview rounds, from recorded drives.</p>

      <div className="panel dashboard-filters">
        <span className="filter-group-title"><Filter size={15} aria-hidden="true" /> Filter assessments</span>
        <div className="filter-controls-row">
        <label className="p2-filter">
          Company
          <select className="filter-select" value={company} onChange={(e) => setFilter("company", e.target.value)}>
            <option value="">All companies</option>
            {!known(options.companies.map((c) => c.id), company) && <option value={company}>Selected company</option>}
            {options.companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label className="p2-filter">
          Year
          <select className="filter-select" value={year} onChange={(e) => setFilter("year", e.target.value)}>
            <option value="">All years</option>
            {!known(options.years, year) && <option value={year}>{year}</option>}
            {options.years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        {(company || year) && <button type="button" className="secondary-btn-sm" onClick={() => setParams({})}>Clear filters</button>}
        </div>
      </div>

      {error ? (
        <p className="alert-banner error" role="alert">
          {error} <button type="button" className="secondary-btn-sm" onClick={() => setRetries((n) => n + 1)}>Try again</button>
        </p>
      ) : data === null ? (
        <p className="empty-state">Loading…</p>
      ) : data.drives.length === 0 ? (
        <p className="muted" role="status">
          {company || year ? "No assessments recorded for these filters." : "No assessments recorded yet."}
        </p>
      ) : (
        <Results {...data} />
      )}
    </section>
  );
}

function Results({ drives, topics, platforms, levels }) {
  const total = levels.reduce((sum, l) => sum + l.assessment_count, 0);
  const platformCount = platforms.filter((p) => p.platform).length;
  return (
    <div className="p2-stack">
      {/* her company-detail KPI tiles */}
      <div className="company-kpi-grid" style={{ margin: 0 }}>
        <div className="company-kpi"><span>Assessment rounds</span><strong>{total}</strong></div>
        <div className="company-kpi"><span>Drives</span><strong>{drives.length}</strong></div>
        <div className="company-kpi"><span>Platforms recorded</span><strong>{platformCount}</strong></div>
        <div className="company-kpi"><span>Approved experiences</span><strong>{topics.approved_experiences}</strong></div>
      </div>
      <p className="muted" role="status">
        {plural(total, "assessment round")} in {plural(drives.length, "drive")}. Small numbers: read them as examples, not as trends.
      </p>

      <div className="panel">
      <h3>Topics</h3>
      <TopicChart topics={topics.topics} assessments={total} experiences={topics.approved_experiences} />
      {topics.external_experiences > 0 && (
        <p className="muted" style={{ marginTop: 10 }}>
          The experiences include {plural(topics.external_experiences, "external post")}: from public websites, not from RVCE students.
        </p>
      )}
      </div>

      <div className="p2-grid-2">
      <div className="panel p2-scroll">
      <h3>Difficulty</h3>
      <table className="history-table">
        <thead><tr><th>Difficulty</th><th>Rounds</th><th>Average duration</th><th>Average questions</th></tr></thead>
        <tbody>
          {levels.filter((l) => l.assessment_count > 0).map((l) => (
            <tr key={l.difficulty_level ?? "none"}>
              <th scope="row">{difficultyLabel(l.difficulty_level) ?? "not recorded"}</th>
              <td>{l.assessment_count}</td>
              <td>{dash(l.avg_duration, " min")}</td>
              <td>{dash(l.avg_question_count)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small" style={{ marginTop: 10 }}>Averages use only rounds where the value was recorded (SQL AVG skips NULL). – means none was.</p>
      </div>

      <div className="panel p2-scroll">
      <h3>Platforms</h3>
      <table className="history-table">
        <thead><tr><th>Platform</th><th>Rounds</th><th>Drives</th></tr></thead>
        <tbody>
          {platforms.map((p) => (
            <tr key={p.platform ?? "none"}>
              <th scope="row">{p.platform ?? "not recorded"}</th>
              <td>{p.assessment_count}</td>
              <td>{p.drive_count}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      </div>

      <div className="rt-section-heading" style={{ margin: "6px 0 0" }}><h3>Rounds by drive</h3></div>
      {drives.map((d) => (
        <article key={d.drive_id} className="panel" aria-label={`${d.company_name} ${d.role} ${d.year}`}>
          <h3>{d.company_name} · {d.role} {d.year}</h3>
          <div className="history-table-wrapper">
            <table className="history-table">
              <thead><tr><th>Round</th><th>Type</th><th>Duration</th><th>Difficulty</th><th>Platform</th><th>Questions</th><th>Topics</th></tr></thead>
              <tbody>
                {d.assessments.map((a) => (
                  <tr key={a.assessment_id}>
                    <td>{a.round_no}</td>
                    <th scope="row">{a.type}</th>
                    <td>{dash(a.duration, " min")}</td>
                    <td>{dash(difficultyLabel(a.difficulty_level))}</td>
                    <td>{dash(a.platform)}</td>
                    <td>{dash(a.question_count)}</td>
                    <td>{a.topics.length ? a.topics.join(", ") : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </article>
      ))}
    </div>
  );
}
