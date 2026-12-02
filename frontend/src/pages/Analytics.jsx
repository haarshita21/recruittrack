import { useEffect, useState } from "react";
import { BarChart3, PieChart, Tag, TrendingUp, Users, Layers, RotateCcw } from "lucide-react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  PointElement,
  LineElement,
  Filler,
  Title,
  Tooltip,
  Legend,
  ArcElement,
} from "chart.js";
import { Bar, Doughnut, Line, Pie } from "react-chartjs-2";
import { getAnalytics, getDashboardData } from "../api";

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  PointElement,
  LineElement,
  Filler,
  ArcElement,
  Title,
  Tooltip,
  Legend
);

function Analytics({ dataVersion }) {
  const [data, setData] = useState(null);
  const [filterOptions, setFilterOptions] = useState({ companies: [], years: [] });
  const [filters, setFilters] = useState({ year: "ALL", company_id: "ALL" });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    Promise.all([getAnalytics(filters), getDashboardData()])
      .then(([analyticsRes, dashRes]) => {
        setData(analyticsRes);
        setFilterOptions(dashRes.filter_options || { companies: [], years: [] });
      })
      .catch((err) => setError(err.message || "Unable to load recruitment analytics."))
      .finally(() => setLoading(false));
  }, [filters, dataVersion]);

  if (loading && !data) {
    return (
      <section className="page-content">
        <p className="empty-state">Loading analytics...</p>
      </section>
    );
  }

  if (error || !data) {
    return (
      <section className="page-content">
        <p className="error-state">{error || "No analytics data available."}</p>
      </section>
    );
  }

  const {
    industries = [],
    top_topics = [],
    platforms = [],
    outcome_counts = [],
    branch_stats = [],
    yearly_trends = [],
  } = data;

  const industryChartData = {
    labels: industries.map((i) => i.industry || "General Tech"),
    datasets: [
      {
        label: "Companies",
        data: industries.map((i) => i.count),
        backgroundColor: "rgba(24, 41, 74, 0.88)",
        borderRadius: 6,
      },
    ],
  };

  const topicChartData = {
    labels: top_topics.map((t) => t.topic_name),
    datasets: [
      {
        label: "Appearances in Assessments",
        data: top_topics.map((t) => t.frequency),
        backgroundColor: "rgba(212, 168, 67, 0.9)",
        borderRadius: 6,
      },
    ],
  };

  const platformChartData = {
    labels: platforms.map((p) => p.platform || "Other"),
    datasets: [
      {
        data: platforms.map((p) => p.count),
        backgroundColor: ["#0f1b33", "#d4a843", "#6b9e78", "#2b4b80", "#b84a4a", "#4d7c5a"],
        borderWidth: 2,
        borderColor: "#ffffff",
      },
    ],
  };

  const outcomeColors = {
    SELECTED: "#6b9e78",
    IN_PROGRESS: "#d4a843",
    REJECTED: "#b84a4a",
    WITHDRAWN: "#7f8799",
  };
  // The API keeps her old codes (REJECTED = final_status 'not_selected'); the legend shows the report's words.
  const outcomeLabels = {
    SELECTED: "Selected",
    REJECTED: "Not selected",
    IN_PROGRESS: "In progress",
    WITHDRAWN: "Withdrawn",
  };
  const outcomeChartData = {
    labels: outcome_counts.map((o) => outcomeLabels[o.outcome] || o.outcome),
    datasets: [
      {
        data: outcome_counts.map((o) => o.count),
        backgroundColor: outcome_counts.map((o) => outcomeColors[o.outcome] || "#18294a"),
        borderWidth: 2,
        borderColor: "#ffffff",
      },
    ],
  };

  const trendChartData = {
    labels: yearly_trends.map((t) => `${t.year}`),
    datasets: [
      {
        label: "Avg CTC (₹ LPA)",
        data: yearly_trends.map((t) => t.avg_package || 0),
        borderColor: "#18294a",
        backgroundColor: "rgba(24, 41, 74, 0.14)",
        fill: true,
        tension: 0.3,
      },
      {
        label: "Highest CTC (₹ LPA)",
        data: yearly_trends.map((t) => t.max_package || 0),
        borderColor: "#d4a843",
        fill: false,
        tension: 0.3,
      },
    ],
  };

  const branchChartData = {
    labels: branch_stats.map((b) => b.branch),
    datasets: [
      {
        label: "Total Applications",
        data: branch_stats.map((b) => b.total_applications),
        backgroundColor: "rgba(24, 41, 74, 0.85)",
        borderRadius: 6,
      },
      {
        label: "Selected",
        data: branch_stats.map((b) => b.selected_count),
        backgroundColor: "rgba(107, 158, 120, 0.9)",
        borderRadius: 6,
      },
    ],
  };

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Institutional Analytics &amp; Trends</h2>
        </div>

        <div className="filter-controls-row">
          <select
            className="filter-select"
            value={filters.company_id}
            onChange={(e) => setFilters((p) => ({ ...p, company_id: e.target.value }))}
          >
            <option value="ALL">All Companies</option>
            {(filterOptions.companies || []).map((c) => (
              <option key={c.company_id} value={c.company_id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={filters.year}
            onChange={(e) => setFilters((p) => ({ ...p, year: e.target.value }))}
          >
            <option value="ALL">All Years</option>
            {(filterOptions.years || []).map((yr) => (
              <option key={yr} value={yr}>
                Year {yr}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="secondary-btn"
            onClick={() => setFilters({ year: "ALL", company_id: "ALL" })}
          >
            <RotateCcw size={14} /> Reset
          </button>
        </div>
      </div>

      {/* Row 1 */}
      <div className="charts-grid equal-2">
        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Yearly Compensation Trends</h3>
            </div>
            <TrendingUp size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper">
            {yearly_trends.length > 0 ? (
              <Line
                data={trendChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: "top" } },
                  scales: { y: { beginAtZero: true } },
                }}
              />
            ) : (
              <div className="chart-empty">No yearly drive data available yet.</div>
            )}
          </div>
        </div>

        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Visiting Companies by Sector</h3>
            </div>
            <BarChart3 size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper">
            {industries.length > 0 ? (
              <Bar
                data={industryChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { display: false } },
                  scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
                }}
              />
            ) : (
              <div className="chart-empty">No company sector data available yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Row 2 */}
      <div className="charts-grid equal-2" style={{ marginTop: "20px" }}>
        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Application Outcomes</h3>
            </div>
            <PieChart size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper doughnut-wrapper">
            {outcome_counts.length > 0 ? (
              <Pie
                data={outcomeChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: "bottom" } },
                }}
              />
            ) : (
              <div className="chart-empty">No application outcome data available yet.</div>
            )}
          </div>
        </div>

        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Assessment Platforms Used</h3>
            </div>
            <Layers size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper doughnut-wrapper">
            {platforms.length > 0 ? (
              <Doughnut
                data={platformChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: "bottom" } },
                }}
              />
            ) : (
              <div className="chart-empty">No assessment platform data available yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Row 3 */}
      <div className="charts-grid equal-2" style={{ marginTop: "20px" }}>
        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Branch-wise Applications &amp; Selections</h3>
            </div>
            <Users size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper" style={{ height: "300px" }}>
            {branch_stats.length > 0 ? (
              <Bar
                data={branchChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { position: "top" } },
                  scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } },
                }}
              />
            ) : (
              <div className="chart-empty">No branch-level application records yet.</div>
            )}
          </div>
        </div>

        <div className="panel chart-panel">
          <div className="panel-heading">
            <div>
              <h3>Top Assessment Topics Tested</h3>
            </div>
            <Tag size={20} className="icon-subtle" />
          </div>
          <div className="chart-wrapper" style={{ height: "300px" }}>
            {top_topics.length > 0 ? (
              <Bar
                data={topicChartData}
                options={{
                  indexAxis: "y",
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: { legend: { display: false } },
                  scales: { x: { beginAtZero: true, ticks: { stepSize: 1 } } },
                }}
              />
            ) : (
              <div className="chart-empty">No assessment topic data available yet.</div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

export default Analytics;
