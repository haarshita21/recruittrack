const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const TOKEN_KEY = "recruittrack_auth_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function requestJson(endpoint, options = {}) {
  const token = getStoredToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  
if (!response.ok) {
  const message =
    (data && (data.error || (
      typeof data.detail === "string"
        ? data.detail
        : null
    ))) || `Request failed (${response.status})`;

  const err = new Error(message);
  err.status = response.status;
  throw err;
}


  return data;
}

function toQueryString(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "" && v !== "ALL") {
      qs.set(k, String(v));
    }
  });
  const str = qs.toString();
  return str ? `?${str}` : "";
}

// Auth
export function loginUser(email, password) {
  return requestJson("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function registerUser(payload) {
  return requestJson("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCurrentUser() {
  return requestJson("/api/auth/me");
}

// Core Data
export function getDashboardData(filters = {}) {
  return requestJson(`/api/dashboard${toQueryString(filters)}`);
}

export function getCompanies(filters = {}) {
  return requestJson(`/api/companies${toQueryString(filters)}`);
}

export function getCompanyDetail(companyId) {
  return requestJson(`/api/companies/${companyId}`);
}

export function getCompanyOnlineIntel(company, days = 90) {
  return requestJson(`/api/company-intel${toQueryString({ company, days })}`);
}

export function getPlacementDrives(filters = {}) {
  return requestJson(`/api/placement-drives${toQueryString(filters)}`);
}

export function getDriveOptions() {
  return requestJson("/api/drives-options");
}

export function getAssessments(filters = {}) {
  return requestJson(`/api/assessments${toQueryString(filters)}`);
}

export function getExperiences(filters = {}) {
  return requestJson(`/api/experiences${toQueryString(filters)}`);
}

export function submitExperience(payload) {
  return requestJson("/api/experiences", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getAnalytics(filters = {}) {
  return requestJson(`/api/analytics${toQueryString(filters)}`);
}

// Admin
export function uploadExcelWorkbook(file) {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson("/api/admin/upload-excel", {
    method: "POST",
    body: formData,
  });
}

export function getImportBatches() {
  return requestJson("/api/admin/import-batches");
}

export function getSampleExcelFiles() {
  return requestJson("/api/admin/sample-files");
}

export async function downloadSampleExcelFile(filename) {
  const token = getStoredToken();
  const response = await fetch(`${API_BASE_URL}/api/admin/sample-files/${encodeURIComponent(filename)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    throw new Error("Unable to download sample file.");
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export function getAdminAlumni() {
  return requestJson("/api/admin/alumni");
}

export function updateAlumniStatus(userId, accountStatus) {
  return requestJson(`/api/admin/alumni/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ account_status: accountStatus }),
  });
}

export function getAdminExperiences(status = "") {
  return requestJson(`/api/admin/experiences${toQueryString({ status })}`);
}

export function moderateExperience(experienceId, submissionStatus) {
  return requestJson(`/api/admin/experiences/${experienceId}`, {
    method: "PATCH",
    body: JSON.stringify({ submission_status: submissionStatus }),
  });
}

export function createAdminCompany(payload) {
  return requestJson("/api/admin/companies", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createAdminDrive(payload) {
  return requestJson("/api/admin/drives", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
