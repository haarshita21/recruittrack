import { useEffect, useState } from "react";
import {
  Building2,
  BriefcaseBusiness,
  ClipboardList,
  MessageSquareText,
  TrendingUp,
  Award,
  CheckCircle2,
  ArrowRight,
  Filter,
  RotateCcw,
  Upload,
  Database,
} from "lucide-react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  BarController,
  PointElement,
  LineElement,
  LineController,
  Filler,
  Title,
  Tooltip,
  Legend,
  ArcElement,
} from "chart.js";
import { Bar } from "react-chartjs-2";
import { getDashboardData } from "../api";

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  BarController,
  PointElement,
  LineElement,
  LineController,
  Filler,
  Title,
  Tooltip,
  Legend,
  ArcElement
);

function Dashboard({ user, dataVersion, onNavigate }) {
  const [data, setData] = useState(null);
  const [filters, setFilters] = useState({
    company_id: "ALL",
    year: "ALL",
    industry: "ALL",
    status: "ALL",
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getDashboardData(filters)
      .then((res) => {
        if (active) {
          setData(res);
          setError("");
        }
      })
      .catch((err) => {
        if (active) {
          setError(err.message || "Unable to connect to the RecruitTrack backend.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [filters, dataVersion]);

  const handleFilterChange = (key, value) => {
    setLoading(true);
    setFilters((prev) => ({ ...prev, [key]: value }));
  };

  const resetFilters = () => {
    setLoading(true);
    setFilters({ company_id: "ALL", year: "ALL", industry: "ALL", status: "ALL" });
  };

  if (loading && !data) {
    return (
      <section className="page-content">
        <div className="empty-state-card">Loading dashboard...</div>
      </section>
    );
  }

  if (error) {
    return (
      <section className="page-content">
        <div className="error-state">{error}</div>
      </section>
    );
  }

  const {
    stats = {},
    filter_options = { companies: [], years: [], industries: [] },
    drives_by_year = [],
    top_packages = [],
    recent_drives = [],
  } = data || {};

  const hasAnyData =
    (filter_options.companies?.length || 0) > 0 ||
    (stats.total_drives || 0) > 0 ||
    (stats.total_companies || 0) > 0;

  const yearLabels = drives_by_year.map((d) => `${d.year}`);
  const drivesBarData = {
    labels: yearLabels,
    datasets: [
      {
        label: "Placement Drives",
        data: drives_by_year.map((d) => d.drive_count),
        backgroundColor: "rgba(24, 41, 74, 0.88)",
        borderRadius: 8,
      },
    ],
  };

  const salaryComboData = {
    labels: yearLabels,
    datasets: [
      {
        type: "line",
        label: "Highest CTC (₹ LPA)",
        data: drives_by_year.map((d) => d.max_package || 0),
        borderColor: "#d4a843",
        backgroundColor: "rgba(212, 168, 67, 0.16)",
        borderWidth: 3,
        borderDash: [6, 4],
        tension: 0.38,
        pointRadius: 6,
        pointHoverRadius: 8,
        pointBackgroundColor: "#ffffff",
        pointBorderColor: "#d4a843",
        pointBorderWidth: 3,
        order: 1,
      },
      {
        type: "bar",
        label: "Average CTC (₹ LPA)",
        data: drives_by_year.map((d) => d.avg_package || 0),
        backgroundColor: "rgba(107, 158, 120, 0.88)",
        hoverBackgroundColor: "#4f805c",
        borderRadius: 10,
        barPercentage: 0.48,
        order: 2,
      },
    ],
  };

  const topPackageData = {
    labels: top_packages.map((tp) => `${tp.company_name} (${tp.year})`),
    datasets: [
      {
        label: "Package (₹ LPA)",
        data: top_packages.map((tp) => tp.package),
        backgroundColor: ["#0f1b33", "#1e355e", "#d4a843", "#6b9e78", "#4d7c5a", "#2b4b80"],
        borderRadius: 6,
      },
    ],
  };

  return (
    <section className="page-content">
      {/* Clean Hero Banner (Unified for all roles) */}
      <div className="dash-visual-hero">
        <div className="dash-hero-bg">
          <img src="/images/enter.jpg" alt="Campus" />
          <div className="dash-hero-overlay" />
        </div>

        <div className="dash-hero-content">
          {/* an admin account has no person behind it ("Placement Administrator"), so no first name */}
          <h2>Welcome, {user?.is_admin ? "Admin" : user?.name?.split(" ")[0] || "User"}</h2>
        </div>
      </div>

      <section className="rt-shortcuts" aria-label="Quick navigation">
        <div className="rt-shortcuts-intro"><h3>Quick access</h3></div>
        <div className="rt-shortcut-list">
          <button type="button" className="rt-shortcut" onClick={() => onNavigate("Companies")}>
            <span className="rt-shortcut-icon"><Building2 size={20} /></span>
            <span><strong>Explore companies</strong></span>
            <ArrowRight size={17} />
          </button>
          <button type="button" className="rt-shortcut" onClick={() => onNavigate("Placement History")}>
            <span className="rt-shortcut-icon"><BriefcaseBusiness size={20} /></span>
            <span><strong>Placement history</strong></span>
            <ArrowRight size={17} />
          </button>
          <button type="button" className="rt-shortcut" onClick={() => onNavigate("Analytics")}>
            <span className="rt-shortcut-icon"><TrendingUp size={20} /></span>
            <span><strong>View analytics</strong></span>
            <ArrowRight size={17} />
          </button>
          {user?.is_admin && (
            <button type="button" className="rt-shortcut rt-shortcut-admin" onClick={() => onNavigate("Admin Panel", "excel")}>
              <span className="rt-shortcut-icon"><Database size={20} /></span>
              <span><strong>Import Excel</strong></span>
              <ArrowRight size={17} />
            </button>
          )}
        </div>
      </section>

      {/* Filters Toolbar */}
      <div className="panel dashboard-filters">
        <div className="filter-group-title">
          <Filter size={15} />
          <span>Filters</span>
        </div>

        <div className="filter-controls-row">
          <select
            aria-label="Filter by company"
            value={filters.company_id}
            onChange={(e) => handleFilterChange("company_id", e.target.value)}
          >
            <option value="ALL">All Companies</option>
            {(filter_options.companies || []).map((c) => (
              <option key={c.company_id} value={c.company_id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by year"
            value={filters.year}
            onChange={(e) => handleFilterChange("year", e.target.value)}
          >
            <option value="ALL">All Years</option>
            {(filter_options.years || []).map((yr) => (
              <option key={yr} value={yr}>
                Year {yr}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by industry"
            value={filters.industry}
            onChange={(e) => handleFilterChange("industry", e.target.value)}
          >
            <option value="ALL">All Industries</option>
            {(filter_options.industries || []).map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by drive status"
            value={filters.status}
            onChange={(e) => handleFilterChange("status", e.target.value)}
          >
            <option value="ALL">All Statuses</option>
            <option value="COMPLETED">COMPLETED</option>
            <option value="ONGOING">ONGOING</option>
            <option value="UPCOMING">UPCOMING</option>
          </select>

          <button type="button" className="secondary-btn" onClick={resetFilters}>
            <RotateCcw size={14} /> Reset
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="rt-section-heading"><div><h3>Overview</h3></div></div>
      <div className="stats-grid stats-grid-6">
        <article className="stat-card">
          <div className="stat-icon purple">
            <Building2 size={21} />
          </div>
          <p>Total Companies</p>
          <h3>{stats.total_companies ?? 0}</h3>
        </article>

        <article className="stat-card">
          <div className="stat-icon blue">
            <BriefcaseBusiness size={21} />
          </div>
          <p>Placement Drives</p>
          <h3>{stats.total_drives ?? 0}</h3>
        </article>

        <article className="stat-card">
          <div className="stat-icon green">
            <CheckCircle2 size={21} />
          </div>
          <p>Placed / Applied</p>
          <h3>
            {stats.selected_count ?? 0}/{stats.total_applications ?? 0}
          </h3>
        </article>

        <article className="stat-card">
          <div className="stat-icon orange">
            <Award size={21} />
          </div>
          <p>Average CTC</p>
          <h3>₹{stats.avg_package ? Number(stats.avg_package).toFixed(1) : 0} LPA</h3>
        </article>

        <article className="stat-card">
          <div className="stat-icon purple">
            <ClipboardList size={21} />
          </div>
          <p>Assessments</p>
          <h3>{stats.total_assessments ?? 0}</h3>
        </article>

        <article className="stat-card">
          <div className="stat-icon blue">
            <MessageSquareText size={21} />
          </div>
          <p>Testimonies</p>
          <h3>{stats.total_experiences ?? 0}</h3>
        </article>
      </div>

      {!hasAnyData ? (
        <div className="panel empty-dashboard-banner">
          <div className="empty-banner-icon">
            <Upload size={28} />
          </div>
          <h3>No recruitment records yet</h3>
          <p>Upload a file to view recruitment statistics.</p>
          {user?.is_admin && (
            <button
              type="button"
              className="primary-button"
              onClick={() => onNavigate("Admin Panel", "excel")}
            >
              Upload Excel Now <ArrowRight size={15} />
            </button>
          )}
        </div>
      ) : (
        <>
          <div className="charts-grid">
            <div className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h3>Placement Drives by Year</h3>
                </div>
                <BriefcaseBusiness size={20} className="icon-subtle" />
              </div>
              <div className="chart-wrapper">
                {drives_by_year.length > 0 ? (
                  <Bar
                    data={drivesBarData}
                    options={{
                      responsive: true,
                      maintainAspectRatio: false,
                      plugins: { legend: { position: "top" } },
                      scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
                    }}
                  />
                ) : (
                  <div className="chart-empty">No drive records match the current filters.</div>
                )}
              </div>
            </div>

            <div className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h3>Salary Package Trend</h3>
                </div>
                <TrendingUp size={20} className="icon-subtle" />
              </div>
              <div className="chart-wrapper">
                {drives_by_year.length > 0 ? (
                  <Bar
                    data={salaryComboData}
                    options={{
                      responsive: true,
                      maintainAspectRatio: false,
                      interaction: { mode: "index", intersect: false },
                      plugins: {
                        legend: { position: "top" },
                        tooltip: {
                          callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ₹${ctx.parsed.y} LPA`,
                          },
                        },
                      },
                      scales: {
                        x: { grid: { display: false } },
                        y: {
                          beginAtZero: true,
                          ticks: {
                            callback: (val) => `₹${val}L`,
                          },
                          grid: { color: "rgba(15, 27, 51, 0.06)" },
                        },
                      },
                    }}
                  />
                ) : (
                  <div className="chart-empty">No salary trend data available.</div>
                )}
              </div>
            </div>
          </div>

          <div className="content-grid" style={{ marginTop: "20px" }}>
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h3>Top Salary Packages</h3>
                </div>
                <button className="link-button" onClick={() => onNavigate("Companies")}>
                  Companies <ArrowRight size={14} />
                </button>
              </div>
              <div className="chart-wrapper" style={{ height: "260px" }}>
                {top_packages.length > 0 ? (
                  <Bar
                    data={topPackageData}
                    options={{
                      indexAxis: "y",
                      responsive: true,
                      maintainAspectRatio: false,
                      plugins: { legend: { display: false } },
                      scales: {
                        x: { beginAtZero: true, title: { display: true, text: "LPA (₹ Lakhs)" } },
                      },
                    }}
                  />
                ) : (
                  <div className="chart-empty">No package records available.</div>
                )}
              </div>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h3>Recent Placement Drives</h3>
                </div>
                <button className="link-button" onClick={() => onNavigate("Placement History")}>
                  View All <ArrowRight size={14} />
                </button>
              </div>

              <div className="recent-drives-list">
                {recent_drives.length === 0 ? (
                  <p className="empty-state">No placement drives match your filters.</p>
                ) : (
                  recent_drives.map((drive) => (
                    <div className="recent-drive-item" key={drive.drive_id}>
                      <div className="recent-drive-main">
                        <div className="company-logo">{drive.company_name.charAt(0)}</div>
                        <div>
                          <strong>{drive.company_name}</strong>
                          <span className="recent-drive-role">
                            {drive.role} · {drive.year}
                          </span>
                        </div>
                      </div>

                      <div className="recent-drive-meta">
                        <span className="recent-package">
                          {drive.package ? `₹${Number(drive.package)} LPA` : "N/A"}
                        </span>
                        <span className={`status-pill ${drive.drive_status.toLowerCase()}`}>
                          {drive.drive_status}
                        </span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </section>
  );
}

export default Dashboard;
