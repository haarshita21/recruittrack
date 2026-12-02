// Merged app: "" = same origin. In development Vite forwards /api to FastAPI on port 8000 (vite.config.js), so both
// halves of the website use one backend through one address and need no CORS.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";
export const TOKEN_KEY = "recruittrack_auth_token"; // shared by every tab of this browser (localStorage)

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

// FastAPI errors: {"detail": "text"}, or for 422 (a field Pydantic could not read) a list
// [{"loc": ["body", "package"], "msg": "Input should be a valid number"}, ...]. Show the list as readable text.
export function detailMessage(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((e) => {
        const field = (e?.loc || []).filter((p) => p !== "body").join(".");
        return field ? `${field}: ${e?.msg ?? "invalid value"}` : e?.msg ?? "invalid value";
      })
      .join("; ");
  }
  return null;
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
    const message = (data && (data.error || detailMessage(data.detail))) || `Request failed (${response.status})`;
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

export function getAnalytics(filters = {}) {
  return requestJson(`/api/analytics${toQueryString(filters)}`);
}

// Admin
// Removed in the merged app (their endpoints are Person 2's now; only her unused old Experiences/Assessments pages
// imported some of them): getAssessments, getExperiences, submitExperience -> p2 OA & Assessments / Student
// Experiences / Submit Experience pages; uploadExcelWorkbook, getImportBatches, getSampleExcelFiles,
// downloadSampleExcelFile -> p2 Data Import; getAdminExperiences, moderateExperience -> p2 Verification Queue.

export function getAdminAlumni() {
  return requestJson("/api/admin/alumni");
}

export function updateAlumniStatus(userId, accountStatus) {
  return requestJson(`/api/admin/alumni/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ account_status: accountStatus }),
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
