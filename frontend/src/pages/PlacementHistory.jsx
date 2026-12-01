import { useEffect, useMemo, useState } from "react";
import { Search, BriefcaseBusiness, RefreshCw, Award, CheckCircle2 } from "lucide-react";
import { getPlacementDrives } from "../api";

function PlacementHistory({ dataVersion }) {
  const [drives, setDrives] = useState([]);
  const [search, setSearch] = useState("");
  const [yearFilter, setYearFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDrives = () => {
    setLoading(true);
    setError("");
    getPlacementDrives()
      .then(setDrives)
      .catch((err) => setError(err.message || "Unable to load placement history."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDrives();
  }, [dataVersion]);

  const years = useMemo(() => {
    return ["ALL", ...Array.from(new Set(drives.map((d) => String(d.year)))).sort((a, b) => b - a)];
  }, [drives]);

  const filteredDrives = drives.filter((drive) => {
    const matchesSearch = [
      drive.company_name,
      drive.role,
      drive.year,
      drive.campus,
      drive.drive_status,
      drive.eligibility_criteria,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase());
    const matchesYear = yearFilter === "ALL" || String(drive.year) === yearFilter;
    const matchesStatus = statusFilter === "ALL" || drive.drive_status === statusFilter;
    return matchesSearch && matchesYear && matchesStatus;
  });

  const summary = useMemo(() => {
    const pkgs = filteredDrives.map((d) => Number(d.package)).filter((p) => !Number.isNaN(p) && p > 0);
    const totalApps = filteredDrives.reduce((s, d) => s + Number(d.application_count || 0), 0);
    const totalSel = filteredDrives.reduce((s, d) => s + Number(d.selected_count || 0), 0);
    return {
      avgPkg: pkgs.length ? (pkgs.reduce((a, b) => a + b, 0) / pkgs.length).toFixed(1) : "0.0",
      maxPkg: pkgs.length ? Math.max(...pkgs).toFixed(1) : "0.0",
      totalApps,
      totalSel,
    };
  }, [filteredDrives]);

  const formatPackage = (value) => {
    if (value === null || value === undefined) return "Not specified";
    return `₹${Number(value).toLocaleString("en-IN")} LPA`;
  };

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Placement History</h2>
        </div>

        <span className="count-pill">{filteredDrives.length} Drives</span>
      </div>

      {/* Numeric Summary Strip */}
      <div className="stats-grid" style={{ marginBottom: "20px" }}>
        <article className="stat-card">
          <div className="stat-icon purple"><BriefcaseBusiness size={20} /></div>
          <p>Matching Drives</p>
          <h3>{filteredDrives.length}</h3>
        </article>
        <article className="stat-card">
          <div className="stat-icon blue"><Award size={20} /></div>
          <p>Average CTC</p>
          <h3>₹{summary.avgPkg} LPA</h3>
        </article>
        <article className="stat-card">
          <div className="stat-icon orange"><Award size={20} /></div>
          <p>Highest CTC</p>
          <h3>₹{summary.maxPkg} LPA</h3>
        </article>
        <article className="stat-card">
          <div className="stat-icon green"><CheckCircle2 size={20} /></div>
          <p>Selections / Applications</p>
          <h3>{summary.totalSel} / {summary.totalApps}</h3>
        </article>
      </div>

      <div className="panel">
        <div className="history-toolbar">
          <label className="search-box history-search">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search company, role, eligibility..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>

          <div className="filter-controls-row">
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

            <select
              className="filter-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="ALL">All Statuses</option>
              <option value="COMPLETED">COMPLETED</option>
              <option value="ONGOING">ONGOING</option>
              <option value="UPCOMING">UPCOMING</option>
              <option value="CANCELLED">CANCELLED</option>
            </select>
          </div>
        </div>

        {loading && <p className="page-message">Loading placement records...</p>}

        {error && (
          <div className="page-error">
            <p>{error}</p>
            <button onClick={loadDrives}>
              <RefreshCw size={15} /> Retry
            </button>
          </div>
        )}

        {!loading && !error && (
          <div className="history-table-wrapper">
            <table className="history-table">
              <thead>
                <tr>
                  <th>Company</th>
                  <th>Role &amp; Eligibility</th>
                  <th>Year</th>
                  <th>Package</th>
                  <th>Campus</th>
                  <th>OAs / Selections</th>
                  <th>Status</th>
                </tr>
              </thead>

              <tbody>
                {filteredDrives.map((drive) => (
                  <tr key={drive.drive_id}>
                    <td>
                      <div className="history-company">
                        <div className="company-logo">
                          {drive.company_name.charAt(0)}
                        </div>
                        <div>
                          <strong>{drive.company_name}</strong>
                          <span>{drive.industry || "Industry not specified"}</span>
                        </div>
                      </div>
                    </td>

                    <td>
                      <strong style={{ color: "#2b3048", display: "block" }}>{drive.role}</strong>
                      {drive.eligibility_criteria && (
                        <small style={{ color: "#8a8ea3", whiteSpace: "normal", display: "block", maxWidth: "280px" }}>
                          {drive.eligibility_criteria}
                        </small>
                      )}
                    </td>
                    <td>{drive.year}</td>
                    <td className="package-value">{formatPackage(drive.package)}</td>
                    <td>{drive.campus || "RVCE"}</td>
                    <td>
                      {drive.assessment_count || 0} OA · {drive.selected_count || 0}/{drive.application_count || 0} placed
                    </td>
                    <td>
                      <span
                        className={`status-pill ${String(drive.drive_status || "UPCOMING").toLowerCase()}`}
                      >
                        {drive.drive_status || "UPCOMING"}
                      </span>
                    </td>
                  </tr>
                ))}

                {filteredDrives.length === 0 && (
                  <tr>
                    <td colSpan="7" className="empty-table">
                      No placement drives yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

export default PlacementHistory;
