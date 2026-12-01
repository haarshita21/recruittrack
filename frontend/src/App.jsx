import { useCallback, useEffect, useState } from "react";
import {
  LayoutDashboard,
  Building2,
  BriefcaseBusiness,
  BarChart3,
  ShieldCheck,
  Menu,
  X,
  GraduationCap,
  Bell,
  LogOut,
  RefreshCw,
  Upload,
} from "lucide-react";

import { getCurrentUser, getStoredToken, setStoredToken } from "./api";
import LoginPage from "./pages/LoginPage";
import Dashboard from "./pages/Dashboard";
import Companies from "./pages/Companies";
import PlacementHistory from "./pages/PlacementHistory";
import Analytics from "./pages/Analytics";
import AdminPanel from "./pages/AdminPanel";
import "./index.css";

function App() {
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [activePage, setActivePage] = useState("Dashboard");
  const [adminInitialTab, setAdminInitialTab] = useState("excel");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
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
    setUser(authenticatedUser);
    setActivePage("Dashboard");
  };

  const handleLogout = () => {
    setStoredToken("");
    setUser(null);
    setActivePage("Dashboard");
    setNotifOpen(false);
  };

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
    if (pageName === "Data Import") pageName = "Admin Panel";
    if (adminTab) {
      setAdminInitialTab(adminTab);
    }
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
    return <LoginPage onAuthSuccess={handleAuthSuccess} />;
  }

  const exploreNav = [
    { label: "Dashboard", hint: "Overview & charts", icon: LayoutDashboard },
    { label: "Companies", hint: "Company explorer", icon: Building2 },
    { label: "Placement History", hint: "Drives & CTC", icon: BriefcaseBusiness },
    { label: "Analytics", hint: "Visual insights", icon: BarChart3 },
  ];

  // Person 1 owns the core data explorer. Administrative import remains
  // available as an integration point; Person 2 modules are not in this UI.
  const contributeNav = user.is_admin
    ? [{ label: "Data Import", hint: "Upload files", icon: ShieldCheck }]
    : [];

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
            const isActive = activePage === label || (label === "Data Import" && activePage === "Admin Panel");
            return (
              <button
                key={label}
                aria-current={isActive ? "page" : undefined}
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleSelectPage(label, label === "Data Import" ? "excel" : null)}
                title={sidebarCollapsed ? label : ""}
              >
                <Icon size={19} />
                {!sidebarCollapsed && <span>{label}</span>}
              </button>
            );
          })}
        </nav>

        {!sidebarCollapsed && (
          <p className="nav-caption" style={{ marginTop: "18px" }}>
            DATA MANAGEMENT
          </p>
        )}
        <nav className="navigation" aria-label="Data management">
          {contributeNav.map(({ label, icon: Icon }) => {
            const isActive = activePage === label || (label === "Data Import" && activePage === "Admin Panel");
            return (
              <button
                key={label}
                aria-current={isActive ? "page" : undefined}
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => handleSelectPage(label, label === "Data Import" ? "excel" : null)}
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
                onClick={() => handleSelectPage("Admin Panel", "excel")}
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
                    {user.is_admin && "Enter Data: Admin Panel → Excel Import or Manage Records."}
                    {user.is_alumni &&
                      user.is_approved_alumni &&
                      "Approved alumnus: read institutional recruitment data. Testimony entry is maintained by Person 2."}
                    {user.is_alumni &&
                      !user.is_approved_alumni &&
                      "Alumni approval is handled by the separate contribution module."}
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
                        onClick={() => handleSelectPage("Admin Panel", "excel")}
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
            />
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
