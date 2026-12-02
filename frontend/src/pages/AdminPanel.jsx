import { useEffect, useState } from "react";
import {
  FileSpreadsheet,
  UserCheck,
  UserX,
  MessageSquareText,
  PlusCircle,
  RefreshCw,
} from "lucide-react";
import {
  createAdminCompany,
  createAdminDrive,
  getAdminAlumni,
  getCompanies,
  updateAlumniStatus,
} from "../api";

// Merged app (INTEGRATION_PLAN.md step E): Excel import and testimony moderation are Person 2's pages now
// (Data Import, Verification Queue). Their tabs here open those pages through onNavigate; the old tab bodies and their
// endpoints (/api/admin/upload-excel, import-batches, sample-files, /api/admin/experiences) are gone.
function AdminPanel({ initialTab = "alumni", dataVersion, onDataUpdated, onNavigate }) {
  const [activeTab, setActiveTab] = useState(initialTab);

  useEffect(() => {
    if (initialTab) {
      setActiveTab(initialTab);
    }
  }, [initialTab]);

  // Alumni approval state
  const [alumni, setAlumni] = useState([]);
  const [alumniLoading, setAlumniLoading] = useState(false);

  // Quick manage records state
  const [companies, setCompanies] = useState([]);
  const [newCompany, setNewCompany] = useState({ name: "", industry: "", company_website: "", description: "" });
  const [newDrive, setNewDrive] = useState({
    company_id: "",
    year: "2026",
    role: "",
    package: "",
    campus: "RVCE",
    eligibility_criteria: "",
    drive_status: "UPCOMING",
  });
  const [manageMsg, setManageMsg] = useState("");
  const [manageErr, setManageErr] = useState("");

  const loadAdminOverview = () => {
    setAlumniLoading(true);
    getAdminAlumni()
      .then(setAlumni)
      .catch(() => {})
      .finally(() => setAlumniLoading(false));
    getCompanies().then(setCompanies).catch(() => {});
  };

  useEffect(() => {
    loadAdminOverview();
  }, [dataVersion]);

  const handleAlumniToggle = async (userId, nextStatus) => {
    try {
      await updateAlumniStatus(userId, nextStatus);
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      alert(err.message || "Unable to update alumni status.");
    }
  };

  const handleAddCompany = async (e) => {
    e.preventDefault();
    setManageMsg("");
    setManageErr("");
    try {
      await createAdminCompany(newCompany);
      setManageMsg(`Added company "${newCompany.name}".`);
      setNewCompany({ name: "", industry: "", company_website: "", description: "" });
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      setManageErr(err.message || "Failed to add company.");
    }
  };

  const handleAddDrive = async (e) => {
    e.preventDefault();
    setManageMsg("");
    setManageErr("");
    try {
      await createAdminDrive(newDrive);
      setManageMsg(`Added placement drive "${newDrive.role}".`);
      setNewDrive({
        company_id: "",
        year: "2026",
        role: "",
        package: "",
        campus: "RVCE",
        eligibility_criteria: "",
        drive_status: "UPCOMING",
      });
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      setManageErr(err.message || "Failed to add placement drive.");
    }
  };

  const pendingAlumniCount = alumni.filter((a) => a.account_status === "INACTIVE").length;

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Admin Control Panel</h2>
        </div>

        <button type="button" className="secondary-btn" onClick={loadAdminOverview}>
          <RefreshCw size={14} /> Refresh All
        </button>
      </div>

      {/* Admin Sub-Navigation Tabs */}
      <div className="admin-tabs">
        <button className="admin-tab" onClick={() => onNavigate?.("Data Import")}>
          <FileSpreadsheet size={16} /> Excel Import (Data Import page)
        </button>
        <button
          className={`admin-tab ${activeTab === "alumni" ? "active" : ""}`}
          onClick={() => setActiveTab("alumni")}
        >
          <UserCheck size={16} /> Alumni Approvals
          {pendingAlumniCount > 0 && <span className="tab-badge">{pendingAlumniCount}</span>}
        </button>
        <button className="admin-tab" onClick={() => onNavigate?.("Verification Queue")}>
          <MessageSquareText size={16} /> Testimony Moderation (Verification Queue)
        </button>
        <button
          className={`admin-tab ${activeTab === "manage" ? "active" : ""}`}
          onClick={() => setActiveTab("manage")}
        >
          <PlusCircle size={16} /> Manage Records
        </button>
      </div>

      {/* TAB 2: ALUMNI APPROVALS */}
      {activeTab === "alumni" && (
        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>Alumni Account Approvals</h3>
            </div>
          </div>

          {alumniLoading ? (
            <p className="empty-state">Loading alumni accounts...</p>
          ) : (
            <div className="history-table-wrapper">
              <table className="history-table">
                <thead>
                  <tr>
                    <th>Alumnus</th>
                    <th>Email</th>
                    <th>Branch &amp; Batch</th>
                    <th>Testimonies</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {alumni.map((a) => {
                    const isApproved = a.account_status === "ACTIVE";
                    return (
                      <tr key={a.user_id}>
                        <td><strong>{a.name || "Alumni User"}</strong></td>
                        <td>{a.email}</td>
                        <td>
                          {a.branch || "RVCE"} · {a.graduation_year || "-"}
                        </td>
                        <td>{a.testimony_count || 0}</td>
                        <td>
                          <span className={`status-pill ${isApproved ? "completed" : "ongoing"}`}>
                            {isApproved ? "APPROVED (ACTIVE)" : "PENDING APPROVAL"}
                          </span>
                        </td>
                        <td>
                          {isApproved ? (
                            <button
                              type="button"
                              className="danger-btn-sm"
                              onClick={() => handleAlumniToggle(a.user_id, "INACTIVE")}
                            >
                              <UserX size={14} /> Revoke
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="success-btn-sm"
                              onClick={() => handleAlumniToggle(a.user_id, "ACTIVE")}
                            >
                              <UserCheck size={14} /> Approve Alumni
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                  {alumni.length === 0 && (
                    <tr>
                      <td colSpan="6" className="empty-table">
                        No alumni accounts found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: QUICK RECORD MANAGEMENT */}
      {activeTab === "manage" && (
        <div className="admin-manage-grid">
          {manageMsg && (
            <div className="alert-banner success" style={{ gridColumn: "1 / -1" }}>
              {manageMsg}
            </div>
          )}
          {manageErr && (
            <div className="alert-banner error" style={{ gridColumn: "1 / -1" }}>
              {manageErr}
            </div>
          )}

          <form className="panel voice-form" onSubmit={handleAddCompany}>
            <div className="panel-heading">
              <div>
                <h3>Add Company</h3>
              </div>
            </div>
            <label className="form-field">
              <span>Company Name *</span>
              <input
                className="plain-input"
                required
                value={newCompany.name}
                onChange={(e) => setNewCompany((p) => ({ ...p, name: e.target.value }))}
              />
            </label>
            <label className="form-field">
              <span>Industry</span>
              <input
                className="plain-input"
                value={newCompany.industry}
                onChange={(e) => setNewCompany((p) => ({ ...p, industry: e.target.value }))}
              />
            </label>
            <label className="form-field">
              <span>Careers Website</span>
              <input
                className="plain-input"
                type="url"
                value={newCompany.company_website}
                onChange={(e) => setNewCompany((p) => ({ ...p, company_website: e.target.value }))}
              />
            </label>
            <label className="form-field">
              <span>Description</span>
              <textarea
                rows={3}
                value={newCompany.description}
                onChange={(e) => setNewCompany((p) => ({ ...p, description: e.target.value }))}
              />
            </label>
            <button type="submit" className="primary-button">
              <PlusCircle size={15} /> Add Company
            </button>
          </form>

          <form className="panel voice-form" onSubmit={handleAddDrive}>
            <div className="panel-heading">
              <div>
                <h3>Add Placement Drive</h3>
              </div>
            </div>
            <label className="form-field">
              <span>Company *</span>
              <select
                required
                value={newDrive.company_id}
                onChange={(e) => setNewDrive((p) => ({ ...p, company_id: e.target.value }))}
              >
                <option value="">Select company...</option>
                {companies.map((c) => (
                  <option key={c.company_id} value={c.company_id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="form-row-2">
              <label className="form-field">
                <span>Role *</span>
                <input
                  className="plain-input"
                  required
                  value={newDrive.role}
                  onChange={(e) => setNewDrive((p) => ({ ...p, role: e.target.value }))}
                />
              </label>
              <label className="form-field">
                <span>Year *</span>
                <input
                  className="plain-input"
                  type="number"
                  required
                  value={newDrive.year}
                  onChange={(e) => setNewDrive((p) => ({ ...p, year: e.target.value }))}
                />
              </label>
            </div>
            <div className="form-row-2">
              <label className="form-field">
                <span>Package (₹ LPA)</span>
                <input
                  className="plain-input"
                  type="number"
                  step="0.1"
                  value={newDrive.package}
                  onChange={(e) => setNewDrive((p) => ({ ...p, package: e.target.value }))}
                />
              </label>
              <label className="form-field">
                <span>Status</span>
                <select
                  value={newDrive.drive_status}
                  onChange={(e) => setNewDrive((p) => ({ ...p, drive_status: e.target.value }))}
                >
                  <option value="UPCOMING">UPCOMING</option>
                  <option value="ONGOING">ONGOING</option>
                  <option value="COMPLETED">COMPLETED</option>
                </select>
              </label>
            </div>
            <label className="form-field">
              <span>Eligibility Criteria</span>
              <input
                className="plain-input"
                value={newDrive.eligibility_criteria}
                onChange={(e) => setNewDrive((p) => ({ ...p, eligibility_criteria: e.target.value }))}
              />
            </label>
            <button type="submit" className="primary-button">
              <PlusCircle size={15} /> Add Placement Drive
            </button>
          </form>
        </div>
      )}
    </section>
  );
}

export default AdminPanel;
