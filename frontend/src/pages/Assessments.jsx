import { useEffect, useMemo, useState } from "react";
import { Search, Clock, HelpCircle, Layers } from "lucide-react";
import { getAssessments } from "../api";

function Assessments({ dataVersion }) {
  const [assessments, setAssessments] = useState([]);
  const [search, setSearch] = useState("");
  const [difficultyFilter, setDifficultyFilter] = useState("ALL");
  const [platformFilter, setPlatformFilter] = useState("ALL");
  const [yearFilter, setYearFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    getAssessments()
      .then(setAssessments)
      .catch((err) => setError(err.message || "Unable to load assessments from backend."))
      .finally(() => setLoading(false));
  }, [dataVersion]);

  const platforms = useMemo(
    () => ["ALL", ...Array.from(new Set(assessments.map((a) => a.platform).filter(Boolean))).sort()],
    [assessments]
  );

  const years = useMemo(
    () => ["ALL", ...Array.from(new Set(assessments.map((a) => String(a.year)))).sort((a, b) => b - a)],
    [assessments]
  );

  const filtered = assessments.filter((item) => {
    const matchesSearch = [
      item.company_name,
      item.assessment_type,
      item.platform,
      item.role,
      item.topics,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase());

    const matchesDifficulty =
      difficultyFilter === "ALL" || item.difficulty_level === difficultyFilter;
    const matchesPlatform =
      platformFilter === "ALL" || item.platform === platformFilter;
    const matchesYear =
      yearFilter === "ALL" || String(item.year) === yearFilter;

    return matchesSearch && matchesDifficulty && matchesPlatform && matchesYear;
  });

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Online Assessments (OA) &amp; Topics</h2>
        </div>
        <span className="count-pill">{filtered.length} Assessments</span>
      </div>

      {/* Filter and Search Bar */}
      <div className="filter-bar">
        <label className="search-box">
          <Search size={18} />
          <input
            placeholder="Search company, topic, platform..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>

        <div className="filter-controls-row">
          <select
            className="filter-select"
            value={platformFilter}
            onChange={(e) => setPlatformFilter(e.target.value)}
          >
            {platforms.map((p) => (
              <option key={p} value={p}>
                {p === "ALL" ? "All Platforms" : p}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={yearFilter}
            onChange={(e) => setYearFilter(e.target.value)}
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {y === "ALL" ? "All Years" : `Year ${y}`}
              </option>
            ))}
          </select>

          <div className="difficulty-pills">
            {["ALL", "EASY", "MEDIUM", "HARD", "MIXED"].map((diff) => (
              <button
                key={diff}
                className={`pill-button ${difficultyFilter === diff ? "active" : ""}`}
                onClick={() => setDifficultyFilter(diff)}
              >
                {diff}
              </button>
            ))}
          </div>
        </div>
      </div>

      {loading && <p className="empty-state">Loading assessments...</p>}
      {error && <p className="error-state">{error}</p>}

      {!loading && !error && (
        <div className="assessment-grid">
          {filtered.map((item) => (
            <article className="assessment-card" key={item.assessment_id}>
              <div className="assessment-header">
                <div className="assessment-company-info">
                  <div className="company-logo">{item.company_name.charAt(0)}</div>
                  <div>
                    <h4>{item.company_name}</h4>
                    <span className="assessment-role">
                      {item.role} ({item.year})
                    </span>
                  </div>
                </div>

                <span
                  className={`difficulty-badge ${String(item.difficulty_level || "MIXED").toLowerCase()}`}
                >
                  {item.difficulty_level || "MIXED"}
                </span>
              </div>

              <h3 className="assessment-type-title">{item.assessment_type}</h3>

              <div className="assessment-meta-row">
                <div className="meta-item">
                  <Clock size={16} />
                  <span>{item.duration_minutes ? `${item.duration_minutes} mins` : "Untimed"}</span>
                </div>
                <div className="meta-item">
                  <HelpCircle size={16} />
                  <span>{item.question_count ? `${item.question_count} Questions` : "Flexible"}</span>
                </div>
                <div className="meta-item">
                  <Layers size={16} />
                  <span>{item.platform || "Custom Platform"}</span>
                </div>
              </div>

              {item.topics && (
                <div className="topics-section">
                  <span className="topics-label">Tested Topics:</span>
                  <div className="topics-cloud">
                    {item.topics.split(" • ").map((topic, idx) => (
                      <span className="topic-pill" key={idx}>
                        {topic}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </article>
          ))}

          {filtered.length === 0 && (
            <div className="panel empty-state" style={{ gridColumn: "1 / -1", textAlign: "center" }}>
              No online assessments found.
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export default Assessments;
