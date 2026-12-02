import { useEffect, useMemo, useState } from "react";
import {
  Search,
  ExternalLink,
  Building2,
  Briefcase,
  Award,
  Globe,
  ShieldCheck,
  AlertTriangle,
  Calendar,
  ClipboardList,
  MessageSquareText,
  ArrowLeft,
} from "lucide-react";
import { getCompanies, getCompanyDetail, getCompanyOnlineIntel } from "../api";
import { Bar, Doughnut } from "react-chartjs-2";
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, ArcElement, Tooltip, Legend } from "chart.js";
ChartJS.register(CategoryScale, LinearScale, BarElement, ArcElement, Tooltip, Legend);

function Companies({ dataVersion }) {
  const [companies, setCompanies] = useState([]);
  const [search, setSearch] = useState("");
  const [industryFilter, setIndustryFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Dedicated detail / search-results page state
  const [detailPage, setDetailPage] = useState(null); // { title, focusTab: 'institutional' | 'online', companyDetail, intelResult, loading }
  const [intelQuery, setIntelQuery] = useState("");

  useEffect(() => {
    setLoading(true);
    getCompanies()
      .then(setCompanies)
      .catch((err) => setError(err.message || "Unable to load companies."))
      .finally(() => setLoading(false));
  }, [dataVersion]);

  const industries = useMemo(() => {
    const set = new Set(companies.map((c) => c.industry).filter(Boolean));
    return ["ALL", ...Array.from(set).sort()];
  }, [companies]);

  const filteredCompanies = companies.filter((company) => {
    const matchesSearch = `${company.name} ${company.industry || ""}`
      .toLowerCase()
      .includes(search.toLowerCase());
    const matchesIndustry = industryFilter === "ALL" || company.industry === industryFilter;
    return matchesSearch && matchesIndustry;
  });

  const openCompanyPage = async (company, focusTab = "institutional") => {
    window.scrollTo({ top: 0, behavior: "smooth" });
    setDetailPage({
      title: company.name,
      focusTab,
      loading: true,
      error: "",
      companyDetail: null,
      intelResult: null,
    });

    try {
      const [detailRes, intelRes] = await Promise.allSettled([
        getCompanyDetail(company.company_id),
        getCompanyOnlineIntel(company.name, 90),
      ]);

      setDetailPage({
        title: company.name,
        focusTab,
        loading: false,
        error:
          detailRes.status === "rejected" && intelRes.status === "rejected"
            ? "Unable to load company information."
            : "",
        companyDetail: detailRes.status === "fulfilled" ? detailRes.value : null,
        intelResult: intelRes.status === "fulfilled" ? intelRes.value : null,
      });
    } catch (err) {
      setDetailPage((prev) => ({
        ...prev,
        loading: false,
        error: err.message || "Unable to load company information.",
      }));
    }
  };

  const openSearchIntelPage = async (queryText) => {
    const target = (queryText ?? intelQuery).trim();
    if (!target) return;
    window.scrollTo({ top: 0, behavior: "smooth" });
    setDetailPage({
      title: target,
      focusTab: "online",
      loading: true,
      error: "",
      companyDetail: null,
      intelResult: null,
    });

    try {
      const intelRes = await getCompanyOnlineIntel(target, 90);
      let firstCompanyDetail = null;
      const matched = intelRes.institutional_verified?.[0];
      if (matched) {
        try {
          firstCompanyDetail = await getCompanyDetail(matched.company_id);
        } catch {
          firstCompanyDetail = null;
        }
      }

      setDetailPage({
        title: target,
        focusTab: "online",
        loading: false,
        error: "",
        companyDetail: firstCompanyDetail,
        intelResult: intelRes,
      });
    } catch (err) {
      setDetailPage((prev) => ({
        ...prev,
        loading: false,
        error: err.message || "Unable to retrieve company intelligence.",
      }));
    }
  };

  const handleIntelSubmit = (e) => {
    e.preventDefault();
    openSearchIntelPage(intelQuery);
  };

  // =========================================================
  // DEDICATED DETAIL / SEARCH RESULTS PAGE VIEW
  // =========================================================
  if (detailPage) {
    const { title, focusTab, loading: pageLoading, error: pageErr, companyDetail, intelResult } =
      detailPage;

    const instMatches = intelResult?.institutional_verified || [];
    const onlineData = intelResult?.online_unverified;
    const onlineArticles = onlineData?.results || [];
    const drives = companyDetail?.drives || [];
    const byYear = companyDetail?.selection_by_year || [];
    const applicants = byYear.reduce((sum, row) => sum + Number(row.applicants || 0), 0);
    const selected = byYear.reduce((sum, row) => sum + Number(row.selected || 0), 0);
    const other = Math.max(0, applicants - selected);
    const packageValues = drives.map((d) => Number(d.package)).filter((v) => Number.isFinite(v) && v > 0);
    const highestPackage = packageValues.length ? Math.max(...packageValues) : null;
    const selectionChart = {
      labels: byYear.map((r) => String(r.year)),
      datasets: [
        { label: "Applicants", data: byYear.map((r) => Number(r.applicants || 0)), backgroundColor: "#24466f", borderRadius: 5 },
        { label: "Selected", data: byYear.map((r) => Number(r.selected || 0)), backgroundColor: "#d5a547", borderRadius: 5 },
      ],
    };

    return (
      <section className="page-content">
        <div className="detail-page-topbar">
          <button
            type="button"
            className="secondary-btn"
            onClick={() => setDetailPage(null)}
          >
            <ArrowLeft size={15} /> Back to Companies
          </button>

          <form className="detail-quick-search" onSubmit={handleIntelSubmit}>
            <label className="search-box">
              <Search size={16} />
              <input
                type="text"
                placeholder="Search another company..."
                value={intelQuery}
                onChange={(e) => setIntelQuery(e.target.value)}
              />
            </label>
            <button type="submit" className="primary-btn-sm" disabled={!intelQuery.trim() || pageLoading}>
              Search
            </button>
          </form>
        </div>

        <div className="welcome-row">
          <div>
            <h2>{companyDetail?.company?.name || title}</h2>
            {companyDetail?.company?.industry && (
              <p className="company-industry">{companyDetail.company.industry}</p>
            )}
          </div>

          <div className="difficulty-pills">
            <button
              type="button"
              className={`pill-button ${focusTab === "institutional" ? "active" : ""}`}
              onClick={() => setDetailPage((p) => ({ ...p, focusTab: "institutional" }))}
            >
              <ShieldCheck size={13} /> Placement records
            </button>
            <button
              type="button"
              className={`pill-button ${focusTab === "online" ? "active" : ""}`}
              onClick={() => setDetailPage((p) => ({ ...p, focusTab: "online" }))}
            >
              <Globe size={13} /> Recent Web Info ({onlineArticles.length})
            </button>
          </div>
        </div>

        {pageLoading && <div className="panel empty-state">Loading company details...</div>}
        {pageErr && <div className="alert-banner error">{pageErr}</div>}

        {!pageLoading && !pageErr && focusTab === "institutional" && (
          <div className="admin-section-stack">
            <div className="intel-col-header verified" style={{ border: 0, paddingBottom: 0 }}>
              <ShieldCheck size={18} />
              <div>
                <strong>Placement Records</strong>
                
              </div>
              {companyDetail?.company?.company_website && (
                <a
                  href={companyDetail.company.company_website}
                  target="_blank"
                  rel="noreferrer"
                  className="company-website"
                  style={{ marginLeft: "auto" }}
                >
                  Official Website <ExternalLink size={13} />
                </a>
              )}
            </div>

            {!companyDetail ? (
              <div className="panel empty-state">
                No placement records for "{title}".
              </div>
            ) : (
              <>
              <div className="company-kpi-grid">
                <article className="company-kpi"><span>Placement drives</span><strong>{drives.length}</strong></article>
                <article className="company-kpi"><span>Applicants*</span><strong>{applicants}</strong></article>
                <article className="company-kpi"><span>Selected*</span><strong>{selected}</strong></article>
                <article className="company-kpi"><span>Highest package</span><strong>{highestPackage === null ? "—" : `₹${highestPackage} LPA`}</strong></article>
              </div>
              <div className="company-analytics-grid">
                <div className="panel">
                  <h4>Applicants & selections by year</h4>
                  {byYear.length > 0 && applicants > 0 ? (
                    <div className="company-chart"><Bar data={selectionChart} options={{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:"bottom"}},scales:{y:{beginAtZero:true,ticks:{precision:0}}}}}/></div>
                  ) : <p className="empty-state">No application records yet.</p>}
                </div>
                <div className="panel">
                  <h4>Selection breakdown</h4>
                  {applicants > 0 ? (
                    <div className="company-chart"><Doughnut data={{labels:["Selected","Other applicants"],datasets:[{data:[selected,other],backgroundColor:["#d5a547","#dce7f2"],borderWidth:0}]}} options={{responsive:true,maintainAspectRatio:false,cutout:"68%",plugins:{legend:{position:"bottom"}}}}/></div>
                  ) : <p className="empty-state">No application records yet.</p>}
                </div>
              </div>
              <p className="company-metric-note">*Unique students per year; a student appearing in multiple years is counted in each year.</p>
              <div className="company-detail-grid">
                <div className="panel">
                  <h4 className="detail-subheading">
                    <Briefcase size={15} /> Placement Drives ({companyDetail.drives.length})
                  </h4>
                  {companyDetail.drives.length === 0 ? (
                    <p className="empty-state">No drives recorded.</p>
                  ) : (
                    <ul className="detail-list">
                      {companyDetail.drives.map((d) => (
                        <li key={d.drive_id}>
                          <strong>
                            {d.role} ({d.year})
                          </strong>
                          <span>
                            {d.package ? `₹${Number(d.package)} LPA` : "CTC N/A"} · {d.drive_status}
                            {d.application_count > 0
                              ? ` · ${d.selected_count}/${d.application_count} selected`
                              : ""}
                          </span>
                          {d.eligibility_criteria && <small>Eligibility: {d.eligibility_criteria}</small>}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="panel">
                  <h4 className="detail-subheading">
                    <ClipboardList size={15} /> Online Assessments ({companyDetail.assessments.length})
                  </h4>
                  {companyDetail.assessments.length === 0 ? (
                    <p className="empty-state">No assessments recorded.</p>
                  ) : (
                    <ul className="detail-list">
                      {companyDetail.assessments.map((a) => (
                        <li key={a.assessment_id}>
                          <strong>
                            {a.assessment_type} ({a.difficulty_level || "Not specified"})
                          </strong>
                          <span>
                            {a.platform || "Platform N/A"} · {a.duration_minutes || "?"} mins ·{" "}
                            {a.question_count || "?"} Qs
                          </span>
                          {a.topics && <small>Topics: {a.topics}</small>}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="panel">
                  <h4 className="detail-subheading">
                    <MessageSquareText size={15} /> Approved Experiences ({companyDetail.experiences.length})
                  </h4>
                  {companyDetail.experiences.length === 0 ? (
                    <p className="empty-state">No approved student experiences yet.</p>
                  ) : (
                    <ul className="detail-list">
                      {companyDetail.experiences.map((ex) => (
                        <li key={ex.experience_id}>
                          <strong>{ex.round_name || "Interview Round"}</strong>
                          <small>{ex.experience_text}</small>
                          <span>
                            — {ex.student_name || "Alumni"} ({ex.year})
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
              </>
            )}
          </div>
        )}

        {!pageLoading && !pageErr && focusTab === "online" && (
          <div className="intel-results-split">
            {/* Verified Campus Summary */}
            <div className="intel-column verified-col">
              <div className="intel-col-header verified">
                <ShieldCheck size={17} />
                <div>
                  <strong>Placement Records</strong>
                  
                </div>
              </div>

              {instMatches.length === 0 ? (
                <div className="intel-empty">
                  No placement records for "{title}".
                </div>
              ) : (
                <div className="intel-inst-list">
                  {instMatches.map((c) => (
                    <div className="intel-inst-card" key={c.company_id}>
                      <div className="intel-inst-top">
                        <strong>{c.name}</strong>
                        <span className="verify-badge verified">
                          <ShieldCheck size={12} /> Verified DB
                        </span>
                      </div>
                      <div className="company-metrics-mini">
                        <span className="mini-metric">{c.total_drives} Drives</span>
                        {c.highest_package && (
                          <span className="mini-metric highlight">
                            Up to ₹{Number(c.highest_package)} LPA
                          </span>
                        )}
                        <span className="mini-metric">{c.total_assessments} OAs</span>
                        <span className="mini-metric">{c.total_experiences} Testimonies</span>
                      </div>
                      <button
                        type="button"
                        className="link-button"
                        onClick={() => openCompanyPage(c, "institutional")}
                      >
                        Open full institutional drives &amp; OAs
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Unverified Online Sources */}
            <div className="intel-column online-col">
              <div className="intel-col-header online">
                <AlertTriangle size={17} />
                <div>
                  <strong>Recent online sources</strong>
                  <span>Last {onlineData?.window_days || 90} days</span>
                </div>
              </div>

              <div className="unverified-disclaimer">
                {onlineData?.verification_notice}
              </div>

              {onlineArticles.length === 0 ? (
                <div className="intel-empty">
                  No recent recruitment, OA, or interview articles were found online in the last 90 days for "
                  {title}".
                </div>
              ) : (
                <div className="online-articles-list">
                  {onlineArticles.map((art, idx) => (
                    <article className="online-article-card" key={idx}>
                      <div className="online-article-meta">
                        <span className="category-chip">{art.category}</span>
                        <span className="online-source">{art.source}</span>
                        <span className="online-date">
                          <Calendar size={12} /> {art.published_display || "Date not provided"}
                        </span>
                      </div>
                      <h4>{art.title}</h4>
                      {art.snippet && <p className="online-snippet">{art.snippet}</p>}
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noreferrer"
                        className="company-website"
                      >
                        Open external source ({art.provider}) <ExternalLink size={13} />
                      </a>
                    </article>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </section>
    );
  }

  // =========================================================
  // COMPANIES DIRECTORY LIST VIEW
  // =========================================================
  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Company Explorer</h2>
        </div>
        <span className="count-pill">{filteredCompanies.length} Companies</span>
      </div>

      {/* Live Company Intelligence Search -> opens dedicated page */}
      <div className="panel intel-search-panel">
        <div className="panel-heading">
          <div>
            <h3>Company search</h3>
          </div>
          <Globe size={20} className="icon-subtle" />
        </div>

        <form className="intel-search-form" style={{ marginBottom: 0 }} onSubmit={handleIntelSubmit}>
          <label className="search-box intel-search-input">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search company (e.g., Google, Microsoft, Amazon, Atlassian)..."
              value={intelQuery}
              onChange={(e) => setIntelQuery(e.target.value)}
            />
          </label>
          <button type="submit" className="primary-button" disabled={!intelQuery.trim()}>
            Search
          </button>
        </form>
      </div>

      {/* Directory Filter Bar */}
      <div className="filter-bar" style={{ marginTop: "22px" }}>
        <label className="search-box">
          <Search size={18} />
          <input
            placeholder="Filter directory by company or industry..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>

        <select
          className="filter-select"
          aria-label="Filter companies by industry"
          value={industryFilter}
          onChange={(e) => setIndustryFilter(e.target.value)}
        >
          {industries.map((ind) => (
            <option key={ind} value={ind}>
              {ind === "ALL" ? "All Industries" : ind}
            </option>
          ))}
        </select>
      </div>

      {loading && <p className="empty-state">Loading companies...</p>}
      {error && <p className="error-state">{error}</p>}

      {!loading && !error && (
        <div className="companies-grid">
          {filteredCompanies.map((company) => (
            <article className="company-card" key={company.company_id}>
              <div className="company-card-top">
                <div className="company-logo company-logo-large">
                  <Building2 size={23} />
                </div>
                <span className="verify-badge verified">
                  <ShieldCheck size={12} /> Campus
                </span>
              </div>

              <h3>{company.name}</h3>
              <p className="company-industry">{company.industry || "Industry not specified"}</p>

              <div className="company-metrics-mini">
                <span className="mini-metric">
                  <Briefcase size={13} /> {company.total_drives || 0} Drives
                </span>
                {company.highest_package && (
                  <span className="mini-metric highlight">
                    <Award size={13} /> Up to ₹{Number(company.highest_package)} LPA
                  </span>
                )}
              </div>

              <div className="company-card-actions">
                <button
                  type="button"
                  className="secondary-btn-sm"
                  onClick={() => openCompanyPage(company, "institutional")}
                >
                  View details
                </button>
                <button
                  type="button"
                  className="secondary-btn-sm"
                  onClick={() => openCompanyPage(company, "online")}
                >
                  <Globe size={13} /> Web Updates
                </button>
                {company.company_website && (
                  <a
                    href={company.company_website}
                    target="_blank"
                    rel="noreferrer"
                    className="company-website"
                  >
                    Site <ExternalLink size={13} />
                  </a>
                )}
              </div>
            </article>
          ))}

          {filteredCompanies.length === 0 && (
            <div className="panel empty-state" style={{ gridColumn: "1 / -1", textAlign: "center" }}>
              No institutional companies found yet.
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export default Companies;
