import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import {
  ClipboardList,
  FileSpreadsheet,
  Globe,
  ScanSearch,
  ListChecks,
  MessageSquareText,
  PenLine,
  UserCog,
  LayoutDashboard,
  Building2,
  BriefcaseBusiness,
  BarChart3,
  Menu,
  X,
  GraduationCap,
  Bell,
  LogOut,
  RefreshCw,
  Upload,
} from "lucide-react";

import { TOKEN_KEY, getCurrentUser, getStoredToken, setStoredToken } from "./api";
import LoginPage from "./pages/LoginPage";
import Dashboard from "./pages/Dashboard";
import Companies from "./pages/Companies";
import PlacementHistory from "./pages/PlacementHistory";
import Analytics from "./pages/Analytics";
import AdminPanel from "./pages/AdminPanel";
// Person 2's pages (INTEGRATION_PLAN.md step E). They receive login = { role: "admin" | "student" | "alumni", userId }.
import StudentExperiences from "./p2/pages/StudentExperiences";
import P2Assessments from "./p2/pages/Assessments";
import SubmitExperience from "./p2/pages/SubmitExperience";
import VerificationQueue from "./p2/pages/VerificationQueue";
import DataImport from "./p2/pages/DataImport";
import RecruitmentIntelligence from "./p2/pages/RecruitmentIntelligence";
import CompanyBrief from "./p2/pages/CompanyBrief";
import { LOGGED_OUT_EVENT } from "./p2/api/client";
import DemoBanner from "./p2/components/DemoBanner";
import "./index.css";
import "./p2/styles.css"; // every rule scoped under .p2, so it can't change her pages

// Person 2's pages are wrapped in <div className="p2"> below. Which page is which:
const P2_PAGES = [
  "Student Experiences",
  "OA & Assessments",
  "Submit Experience",
  "Verification Queue",
  "Data Import",
  "Recruitment Intelligence",
  "Company Brief",
];

function App() {
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [activePage, setActivePage] = useState("Dashboard");
  const [adminInitialTab, setAdminInitialTab] = useState("alumni");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  // Pages are switched with state (Person 1's design). The router only holds Person 2's filters in the URL
  // (?company_id=...); they are cleared when another page is opened, so one page's filter never leaks into the next.
  const navigate = useNavigate();
  // The token the shown user was loaded with. All tabs share one token (localStorage), so another tab can change it.
  const shownToken = useRef(null);

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    shownToken.current = token;
    if (!token) {
      setUser(null);
      setAuthChecking(false);
      return;
    }
    try {
      const res = await getCurrentUser();
      setUser(res.user);
    } catch {
      setStoredToken("");
      setUser(null);
    } finally {
      setAuthChecking(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const handleAuthSuccess = (token, authenticatedUser) => {
    setStoredToken(token);
    shownToken.current = token;
    setUser(authenticatedUser);
    setActivePage("Dashboard");
  };

  const handleLogout = useCallback(() => {
    setStoredToken("");
    shownToken.current = "";
    setUser(null);
    setActivePage("Dashboard");
    setNotifOpen(false);
    navigate({ search: "" }, { replace: true });
  }, [navigate]);

  // Person 2's API client says the backend refused our token (401: expired or invalid): back to the login page
  useEffect(() => {
    window.addEventListener(LOGGED_OUT_EVENT, handleLogout);
    return () => window.removeEventListener(LOGGED_OUT_EVENT, handleLogout);
  }, [handleLogout]);

  // Step H: another tab logged in as someone else (or out). Every request already uses the new token, so this tab
  // must not keep showing the old user's menu: load the new user (/api/auth/me) and start again on the Dashboard,
  // or show the login page if the token is gone. "storage" fires in every OTHER tab when localStorage changes;
  // the check on focus is a fallback in case an event was missed.
  useEffect(() => {
    const reload = () => {
      if (getStoredToken() === shownToken.current) return;
      setActivePage("Dashboard");
      setNotifOpen(false);
      navigate({ search: "" }, { replace: true });
      setUser(null);
      setAuthChecking(true);
      refreshUser();
    };
    const onStorage = (e) => {
      if (e.key === TOKEN_KEY || e.key === null) reload(); // null = the whole storage was cleared
    };
    window.addEventListener("storage", onStorage);
    window.addEventListener("focus", reload);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("focus", reload);
    };
  }, [navigate, refreshUser]);

  const triggerDataRefresh = () => {
    setDataVersion((v) => v + 1);
  };

  const toggleSidebar = () => {
    if (window.innerWidth <= 860) {
      setMobileDrawerOpen((prev) => !prev);
    } else {
      setSidebarCollapsed((prev) => !prev);
    }
  };

  const handleSelectPage = (pageName, adminTab = null) => {
    // Her old Admin Panel tabs for Excel import and testimony moderation are Person 2's pages now
    if (pageName === "Admin Panel" && adminTab === "excel") pageName = "Data Import";
    else if (pageName === "Admin Panel" && adminTab === "testimonies") pageName = "Verification Queue";
    else if (adminTab) setAdminInitialTab(adminTab);
    if (pageName !== activePage) navigate({ search: "" }, { replace: true });
    setActivePage(pageName);
    setMobileDrawerOpen(false);
    setNotifOpen(false);
  };

  if (authChecking) {
    return (
      <div className="auth-loading">
        <div className="brand-icon">
          <GraduationCap size={26} />
        </div>
        <p>Loading RecruitTrack...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <DemoBanner />
        <LoginPage onAuthSuccess={handleAuthSuccess} />
      </>
    );
  }

  const exploreNav = [
    { label: "Dashboard", hint: "Overview & charts", icon: LayoutDashboard },
    { label: "Companies", hint: "Company explorer", icon: Building2 },
    { label: "Placement History", hint: "Drives & CTC", icon: BriefcaseBusiness },
    { label: "Analytics", hint: "Visual insights", icon: BarChart3 },
    { label: "Student Experiences", hint: "Approved interview experiences", icon: MessageSquareText },
    { label: "OA & Assessments", hint: "Rounds, topics, platforms", icon: ClipboardList },
    // Step I: every role; an AI summary of public websites, shown only (never saved as an experience)
    { label: "Company Brief", hint: "AI web summary, unverified", icon: ScanSearch },
  ];

  // What a user may change, by role (the backend checks it again on every request):
  // admin: moderation, import, external posts, alumni/records; alumni: share an experience; current student: read only.
  const contributeNav = user.is_admin
    ? [
        { label: "Verification Queue", hint: "Approve or reject", icon: ListChecks },
        { label: "Data Import", hint: "Excel import", icon: FileSpreadsheet },
        { label: "Recruitment Intelligence", hint: "External posts", icon: Globe },
        { label: "Admin Panel", hint: "Alumni & records", icon: UserCog },
      ]
    : user.is_alumni
    ? [{ label: "Submit Experience", hint: "Share your interview", icon: PenLine }]
    : [];

  // Person 2's pages take the merged role from her user (app_role, added in step C)
  const login = { role: user.app_role, userId: user.user_id };

  const roleBadgeLabel = user.is_admin
    ? "Administrator"
    : user.is_alumni
    ? user.is_approved_alumni
      ? "Approved Alumnus"
      : "Alumni (Pending Approval)"
    : "Current Student";

  const roleBadgeClass = user.is_admin
    ? "role-admin"
    : user.is_alumni
    ? user.is_approved_alumni
      ? "role-alumni"
      : "role-pending"
    : "role-student";

  const initials = (user.name || "RT")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");

  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-is-collapsed" : ""}`}>
      {mobileDrawerOpen && (
        <button
          className="sidebar-overlay"
          aria-label="Close navigation"
          onClick={() => setMobileDrawerOpen(false)}
        />
      )}

      <aside
        aria-label="Main navigation"
        className={`sidebar ${sidebarCollapsed ? "collapsed" : ""} ${
          mobileDrawerOpen ? "mobile-open" : ""
        }`}
      >
        <div className="brand">
          <div className="brand-icon">
            <GraduationCap size={24} />
          </div>

          {!sidebarCollapsed && (
            <div className="brand-text">
              <h2 className="brand-title-lg">RecruitTrack</h2>
              <span>PLACEMENT INTELLIGENCE</span>
            </div>
          )}

          <button
            className="icon-button mobile-close"
            onClick={() => setMobileDrawerOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={20} />
          </button>
        </div>

        {!sidebarCollapsed && <p className="nav-caption">SEE DATA</p>}
        <nav className="navigation" aria-label="Explore RecruitTrack">
          {exploreNav.map(({ label, icon: Icon }) => {
            const isActive = activePage === label;
            return (
              <button
                key={label}
                aria-current={isActive ? "page" : undefined}
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleSelectPage(label)}
                title={sidebarCollapsed ? label : ""}
              >
                <Icon size={19} />
                {!sidebarCollapsed && <span>{label}</span>}
              </button>
            );
          })}
        </nav>

        {!sidebarCollapsed && contributeNav.length > 0 && (
          <p className="nav-caption" style={{ marginTop: "18px" }}>
            {user.is_admin ? "DATA MANAGEMENT" : "CONTRIBUTE"}
          </p>
        )}
        <nav className="navigation" aria-label="Data management">
          {contributeNav.map(({ label, icon: Icon }) => {
            const isActive = activePage === label;
            return (
              <button
                key={label}
                aria-current={isActive ? "page" : undefined}
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleSelectPage(label)}
                title={sidebarCollapsed ? label : ""}
              >
                <Icon size={19} />
                {!sidebarCollapsed && <span>{label}</span>}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="profile-avatar">{initials}</div>
          {!sidebarCollapsed && (
            <div className="profile-info">
              <strong>{user.name}</strong>
              <span>{roleBadgeLabel}</span>
            </div>
          )}
        </div>
      </aside>

      <main className={`main-area ${sidebarCollapsed ? "expanded" : ""}`}>
        <DemoBanner />
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button hamburger-btn"
              onClick={toggleSidebar}
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-label="Toggle navigation menu"
            >
              <Menu size={22} />
            </button>

            <div>
              <p className="breadcrumb">RecruitTrack / {activePage}</p>
              <h1>{activePage}</h1>
            </div>
          </div>

          <div className="topbar-actions">

            {/* Role-specific quick CTA so users never feel lost */}
            {user.is_admin && (
              <button
                type="button"
                className="topbar-cta-btn"
                onClick={() => handleSelectPage("Data Import")}
              >
                <Upload size={15} />
                <span>Upload Excel</span>
              </button>
            )}

            <button
              type="button"
              className="secondary-btn-sm"
              onClick={triggerDataRefresh}
              title="Refresh"
            >
              <RefreshCw size={14} />
              <span>Refresh</span>
            </button>

            <span className={`role-pill ${roleBadgeClass}`}>{roleBadgeLabel}</span>

            <div className="notif-anchor">
              <button
                className="icon-button notification-button"
                aria-label="Account and system status"
                title="Account & Permissions"
                onClick={() => setNotifOpen((o) => !o)}
              >
                <Bell size={19} />
              </button>

              {notifOpen && (
                <div className="notif-popover">
                  <strong>{user.name}</strong>
                  <p className="muted">{user.email}</p>
                  <div className="notif-divider" />
                  <p className="notif-line">
                    {user.is_admin &&
                      "Admin: Verification Queue, Data Import, Recruitment Intelligence, and Admin Panel (alumni approvals, records)."}
                    {user.is_alumni &&
                      user.is_approved_alumni &&
                      "Approved alumnus: read all records and share your interview experience (Submit Experience)."}
                    {user.is_alumni &&
                      !user.is_approved_alumni &&
                      "Your alumni account is awaiting admin approval. Until then you can read everything but not submit."}
                    {!user.is_admin &&
                      !user.is_alumni &&
                      "View-only: explore company records, placement history and analytics."}
                  </p>
                  <div className="notif-actions">
                    <button
                      type="button"
                      className="secondary-btn-sm"
                      onClick={() => {
                        refreshUser();
                        triggerDataRefresh();
                        setNotifOpen(false);
                      }}
                    >
                      <RefreshCw size={13} /> Sync Status
                    </button>
                    {user.is_admin && (
                      <button
                        type="button"
                        className="primary-btn-sm"
                        onClick={() => handleSelectPage("Admin Panel")}
                      >
                        Admin Panel
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>

            <button className="logout-button" onClick={handleLogout} title="Sign Out">
              <LogOut size={16} />
              <span>Sign Out</span>
            </button>
          </div>
        </header>

        <div className="page-body">
          {activePage === "Dashboard" && (
            <Dashboard
              user={user}
              dataVersion={dataVersion}
              onNavigate={handleSelectPage}
            />
          )}
          {activePage === "Companies" && <Companies user={user} dataVersion={dataVersion} />}
          {activePage === "Placement History" && <PlacementHistory dataVersion={dataVersion} />}
          {activePage === "Analytics" && <Analytics dataVersion={dataVersion} />}
          {activePage === "Admin Panel" && user.is_admin && (
            <AdminPanel
              initialTab={adminInitialTab}
              dataVersion={dataVersion}
              onDataUpdated={triggerDataRefresh}
              onNavigate={handleSelectPage}
            />
          )}
          {P2_PAGES.includes(activePage) && (
            // key: a new login or a Refresh click gives Person 2's page a fresh start
            <div className="p2" key={`${user.user_id}-${dataVersion}`}>
              {activePage === "Student Experiences" && <StudentExperiences />}
              {activePage === "OA & Assessments" && <P2Assessments />}
              {activePage === "Submit Experience" &&
                (user.is_alumni && !user.is_approved_alumni ? (
                  <p className="info">
                    Your alumni account is awaiting admin approval. You can submit experiences once an admin approves it.
                  </p>
                ) : (
                  <SubmitExperience login={login} />
                ))}
              {activePage === "Verification Queue" && <VerificationQueue login={login} />}
              {activePage === "Data Import" && <DataImport login={login} />}
              {activePage === "Recruitment Intelligence" && <RecruitmentIntelligence login={login} />}
              {activePage === "Company Brief" && <CompanyBrief />}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
