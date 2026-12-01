import { useEffect, useState } from "react";
import {
  FileSpreadsheet,
  Upload,
  CheckCircle2,
  XCircle,
  UserCheck,
  UserX,
  MessageSquareText,
  Download,
  PlusCircle,
  Clock,
  RefreshCw,
} from "lucide-react";
import {
  createAdminCompany,
  createAdminDrive,
  downloadSampleExcelFile,
  getAdminAlumni,
  getAdminExperiences,
  getCompanies,
  getImportBatches,
  getSampleExcelFiles,
  moderateExperience,
  updateAlumniStatus,
  uploadExcelWorkbook,
} from "../api";

function AdminPanel({ initialTab = "excel", dataVersion, onDataUpdated }) {
  const [activeTab, setActiveTab] = useState(initialTab);

  useEffect(() => {
    if (initialTab) {
      setActiveTab(initialTab);
    }
  }, [initialTab]);

  // Excel upload state
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [uploadError, setUploadError] = useState("");
  const [batches, setBatches] = useState([]);
  const [sampleFiles, setSampleFiles] = useState([]);

  // Alumni approval state
  const [alumni, setAlumni] = useState([]);
  const [alumniLoading, setAlumniLoading] = useState(false);

  // Testimony moderation state
  const [experiences, setExperiences] = useState([]);
  const [expStatusFilter, setExpStatusFilter] = useState("ALL");
  const [expLoading, setExpLoading] = useState(false);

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
    getImportBatches().then(setBatches).catch(() => {});
    getSampleExcelFiles().then(setSampleFiles).catch(() => {});
    setAlumniLoading(true);
    getAdminAlumni()
      .then(setAlumni)
      .finally(() => setAlumniLoading(false));
    setExpLoading(true);
    getAdminExperiences()
      .then(setExperiences)
      .finally(() => setExpLoading(false));
    getCompanies().then(setCompanies).catch(() => {});
  };

  useEffect(() => {
    loadAdminOverview();
  }, [dataVersion]);

  const handleExcelUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setUploadError("Please choose an .xlsx Excel file first.");
      return;
    }
    setUploading(true);
    setUploadError("");
    setUploadResult(null);
    try {
      const res = await uploadExcelWorkbook(selectedFile);
      setUploadResult(res);
      setSelectedFile(null);
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      setUploadError(err.message || "Excel upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleAlumniToggle = async (userId, nextStatus) => {
    try {
      await updateAlumniStatus(userId, nextStatus);
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      alert(err.message || "Unable to update alumni status.");
    }
  };

  const handleModerateExperience = async (expId, nextStatus) => {
    try {
      await moderateExperience(expId, nextStatus);
      loadAdminOverview();
      onDataUpdated?.();
    } catch (err) {
      alert(err.message || "Unable to moderate testimony.");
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
  const pendingExpCount = experiences.filter((x) => x.submission_status === "PENDING").length;
  const visibleExperiences =
    expStatusFilter === "ALL"
      ? experiences
      : experiences.filter((x) => x.submission_status === expStatusFilter);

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
        <button
          className={`admin-tab ${activeTab === "excel" ? "active" : ""}`}
          onClick={() => setActiveTab("excel")}
        >
          <FileSpreadsheet size={16} /> Excel Import ({batches.length})
        </button>
        <button
          className={`admin-tab ${activeTab === "alumni" ? "active" : ""}`}
          onClick={() => setActiveTab("alumni")}
        >
          <UserCheck size={16} /> Alumni Approvals
          {pendingAlumniCount > 0 && <span className="tab-badge">{pendingAlumniCount}</span>}
        </button>
        <button
          className={`admin-tab ${activeTab === "testimonies" ? "active" : ""}`}
          onClick={() => setActiveTab("testimonies")}
        >
          <MessageSquareText size={16} /> Testimony Moderation
          {pendingExpCount > 0 && <span className="tab-badge">{pendingExpCount}</span>}
        </button>
        <button
          className={`admin-tab ${activeTab === "manage" ? "active" : ""}`}
          onClick={() => setActiveTab("manage")}
        >
          <PlusCircle size={16} /> Manage Records
        </button>
      </div>

      {/* TAB 1: EXCEL UPLOAD */}
      {activeTab === "excel" && (
        <div className="admin-section-stack">
          <div className="panel">
            <div className="panel-heading">
              <div>
                <h3>Upload Recruitment Excel Workbook (.xlsx)</h3>
              </div>
              <FileSpreadsheet size={22} className="icon-subtle" />
            </div>

            <form onSubmit={handleExcelUpload} className="excel-upload-form">
              <label className="file-dropzone">
                <Upload size={24} />
                <div>
                  <strong>{selectedFile ? selectedFile.name : "Choose an Excel (.xlsx) workbook"}</strong>
                  <span>
                    {selectedFile
                      ? `${(selectedFile.size / 1024).toFixed(1)} KB ready to validate and import`
                      : "Upload recruitment records"}
                  </span>
                </div>
                <input
                  type="file"
                  accept=".xlsx,.xlsm"
                  onChange={(e) => {
                    setSelectedFile(e.target.files?.[0] || null);
                    setUploadError("");
                  }}
                />
              </label>

              <div className="upload-actions-row">
                <button type="submit" className="primary-button" disabled={uploading || !selectedFile}>
                  <Upload size={15} />
                  {uploading ? "Validating & Importing..." : "Import Excel"}
                </button>

                {sampleFiles.length > 0 && (
                  <div className="sample-downloads">
                    <span>Demo Workbooks:</span>
                    {sampleFiles.map((fname) => (
                      <button
                        type="button"
                        key={fname}
                        className="secondary-btn-sm"
                        onClick={() => downloadSampleExcelFile(fname)}
                      >
                        <Download size={13} /> {fname}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </form>

            {uploadError && <div className="alert-banner error">{uploadError}</div>}

            {uploadResult && (
              <div className="import-result-card">
                <div className="import-result-header">
                  <CheckCircle2 size={20} />
                  <div>
                    <strong>Import Completed — Batch #{uploadResult.batch_id}</strong>
                    <span>File: {uploadResult.file_name}</span>
                  </div>
                </div>

                <div className="import-metrics-grid">
                  <div className="import-metric">
                    <span>Rows Processed</span>
                    <strong>{uploadResult.rows_processed}</strong>
                  </div>
                  <div className="import-metric inserted">
                    <span>Inserted</span>
                    <strong>{uploadResult.rows_inserted}</strong>
                  </div>
                  <div className="import-metric skipped">
                    <span>Skipped (Duplicates)</span>
                    <strong>{uploadResult.rows_skipped}</strong>
                  </div>
                  <div className="import-metric rejected">
                    <span>Rejected</span>
                    <strong>{uploadResult.rows_rejected}</strong>
                  </div>
                </div>

                {uploadResult.details && (
                  <div className="import-table-breakdown">
                    {Object.entries(uploadResult.details).map(([k, v]) => (
                      <span className="mini-metric" key={k}>
                        {k.replace("_inserted", "")}: +{v}
                      </span>
                    ))}
                  </div>
                )}

                {uploadResult.errors?.length > 0 && (
                  <div className="import-errors-list">
                    <strong>Rejected Row Details:</strong>
                    <ul>
                      {uploadResult.errors.map((errMsg, idx) => (
                        <li key={idx}>{errMsg}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="panel">
            <div className="panel-heading">
              <div>
                <h3>Import Batch History</h3>
              </div>
            </div>

            <div className="history-table-wrapper">
              <table className="history-table">
                <thead>
                  <tr>
                    <th>Batch</th>
                    <th>File Name</th>
                    <th>Uploaded By</th>
                    <th>Timestamp</th>
                    <th>Processed</th>
                    <th>Inserted</th>
                    <th>Skipped</th>
                    <th>Rejected</th>
                  </tr>
                </thead>
                <tbody>
                  {batches.map((b) => (
                    <tr key={b.batch_id}>
                      <td>#{b.batch_id}</td>
                      <td><strong>{b.file_name}</strong></td>
                      <td>{b.uploaded_by_email}</td>
                      <td>{String(b.upload_time || "").replace("T", " ").slice(0, 19)}</td>
                      <td>{b.rows_processed}</td>
                      <td style={{ color: "#198754", fontWeight: 700 }}>{b.rows_inserted}</td>
                      <td style={{ color: "#a56b00", fontWeight: 700 }}>{b.rows_skipped}</td>
                      <td style={{ color: "#c43d45", fontWeight: 700 }}>{b.rows_rejected}</td>
                    </tr>
                  ))}
                  {batches.length === 0 && (
                    <tr>
                      <td colSpan="8" className="empty-table">
                        No Excel files imported yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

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

      {/* TAB 3: TESTIMONY MODERATION */}
      {activeTab === "testimonies" && (
        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>Testimony Moderation Queue</h3>
            </div>
            <div className="difficulty-pills">
              {["ALL", "PENDING", "APPROVED", "REJECTED"].map((st) => (
                <button
                  key={st}
                  className={`pill-button ${expStatusFilter === st ? "active" : ""}`}
                  onClick={() => setExpStatusFilter(st)}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          {expLoading ? (
            <p className="empty-state">Loading testimonies...</p>
          ) : (
            <div className="experience-list">
              {visibleExperiences.map((exp) => (
                <article className="experience-card" key={exp.experience_id}>
                  <div className="experience-top">
                    <div className="experience-company-block">
                      <div className="company-logo">{exp.company_name.charAt(0)}</div>
                      <div>
                        <h3>
                          {exp.company_name} — {exp.role} ({exp.year})
                        </h3>
                        <span className="experience-role">
                          By {exp.student_name || exp.student_email || "Alumni"} · Round:{" "}
                          {exp.round_name || "General"}
                        </span>
                      </div>
                    </div>

                    <span
                      className={`verify-badge ${String(exp.submission_status).toLowerCase()}`}
                    >
                      {exp.submission_status === "APPROVED" ? (
                        <CheckCircle2 size={13} />
                      ) : exp.submission_status === "REJECTED" ? (
                        <XCircle size={13} />
                      ) : (
                        <Clock size={13} />
                      )}
                      {exp.submission_status}
                    </span>
                  </div>

                  <div className="experience-body">
                    <p>{exp.experience_text}</p>
                  </div>

                  <div className="moderation-actions">
                    {exp.submission_status !== "APPROVED" && (
                      <button
                        type="button"
                        className="success-btn-sm"
                        onClick={() => handleModerateExperience(exp.experience_id, "APPROVED")}
                      >
                        <CheckCircle2 size={14} /> Approve &amp; Publish
                      </button>
                    )}
                    {exp.submission_status !== "REJECTED" && (
                      <button
                        type="button"
                        className="danger-btn-sm"
                        onClick={() => handleModerateExperience(exp.experience_id, "REJECTED")}
                      >
                        <XCircle size={14} /> Reject
                      </button>
                    )}
                  </div>
                </article>
              ))}

              {visibleExperiences.length === 0 && (
                <p className="empty-state">No testimonies match the selected moderation filter.</p>
              )}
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
                  <option value="CANCELLED">CANCELLED</option>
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
