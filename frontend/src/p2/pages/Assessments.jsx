// Public page: assessment (OA) and interview patterns from placement history, by company and year.
// One filter row drives all four sections; the filters live in the URL, like on Student experiences.

import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client.js";
import TopicChart from "../components/TopicChart.jsx";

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
    <section className="page">
      <h1>OA &amp; assessments</h1>
      <p className="muted">What companies asked in online assessments and interview rounds, from recorded drives.</p>

      <div className="filters">
        <label>
          Company
          <select value={company} onChange={(e) => setFilter("company", e.target.value)}>
            <option value="">All companies</option>
            {!known(options.companies.map((c) => c.id), company) && <option value={company}>Selected company</option>}
            {options.companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label>
          Year
          <select value={year} onChange={(e) => setFilter("year", e.target.value)}>
            <option value="">All years</option>
            {!known(options.years, year) && <option value={year}>{year}</option>}
            {options.years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        {(company || year) && <button type="button" onClick={() => setParams({})}>Clear filters</button>}
      </div>

      {error ? (
        <p className="error" role="alert">
          {error} <button type="button" onClick={() => setRetries((n) => n + 1)}>Try again</button>
        </p>
      ) : data === null ? (
        <p className="muted">Loading…</p>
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
  return (
    <>
      <p className="muted" role="status">
        {plural(total, "assessment round")} in {plural(drives.length, "drive")}. Small numbers: read them as examples, not as trends.
      </p>

      <h2>Topics</h2>
      <TopicChart topics={topics.topics} assessments={total} experiences={topics.approved_experiences} />
      {topics.external_experiences > 0 && (
        <p className="muted">
          The experiences include {plural(topics.external_experiences, "external post")}: from public websites, not from RVCE students.
        </p>
      )}

      <h2>Difficulty</h2>
      <table className="data">
        <thead><tr><th>Difficulty</th><th>Rounds</th><th>Average duration</th><th>Average questions</th></tr></thead>
        <tbody>
          {levels.filter((l) => l.assessment_count > 0).map((l) => (
            <tr key={l.difficulty_level ?? "none"}>
              <th scope="row">{l.difficulty_level ?? "not recorded"}</th>
              <td>{l.assessment_count}</td>
              <td>{dash(l.avg_duration, " min")}</td>
              <td>{dash(l.avg_question_count)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">Averages use only rounds where the value was recorded (SQL AVG skips NULL). – means none was.</p>

      <h2>Platforms</h2>
      <table className="data">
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

      <h2>Rounds by drive</h2>
      {drives.map((d) => (
        <article key={d.drive_id} className="card" aria-label={`${d.company_name} ${d.role} ${d.year}`}>
          <h3>{d.company_name} · {d.role} {d.year}</h3>
          <div className="scroll">
            <table className="data">
              <thead><tr><th>Round</th><th>Type</th><th>Duration</th><th>Difficulty</th><th>Platform</th><th>Questions</th><th>Topics</th></tr></thead>
              <tbody>
                {d.assessments.map((a) => (
                  <tr key={a.assessment_id}>
                    <td>{a.round_no}</td>
                    <th scope="row">{a.type}</th>
                    <td>{dash(a.duration, " min")}</td>
                    <td>{dash(a.difficulty_level)}</td>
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
    </>
  );
}
