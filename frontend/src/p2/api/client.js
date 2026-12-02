// The ONE place that talks to the backend. Pages call api.something(); they never use fetch directly.
// That keeps the base URL, login headers and error handling in one file.

import { getDevLogin } from "../auth/devLogin.js";

// "" in development (the Vite proxy forwards /api to FastAPI); the Render URL when deployed.
const BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status; // 0 = the server could not be reached at all
  }
}

// FastAPI errors are {"detail": "text"} or, for 422, {"detail": [{loc, msg}, ...]}.
export function formatDetail(detail) {
  if (!detail) return "";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e) => `${(e.loc || []).filter((p) => p !== "body").join(".") || "request"}: ${e.msg}`)
      .join("; ");
  }
  return String(detail);
}

export function authHeaders(login = getDevLogin()) {
  if (!login.role) return {};
  return { "X-Debug-Role": login.role, "X-Debug-User": String(login.userId) };
}

export async function request(path, { method = "GET", json, body, contentType, file = false } = {}) {
  const headers = { ...authHeaders() };
  let payload = body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(json);
  } else if (contentType) {
    headers["Content-Type"] = contentType;
  }

  let response;
  try {
    response = await fetch(BASE_URL + path, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }

  if (file && response.ok) return response.blob();
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, formatDetail(data?.detail) || `Request failed (${response.status}).`);
  }
  return data;
}

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export const api = {
  health: () => request("/api/health"),

  // Audio goes as the raw body (not a form), so the backend never spools it to disk.
  // blob.type is e.g. "audio/webm;codecs=opus"; the backend strips the codec part.
  transcribe: (blob) =>
    request("/api/transcribe", { method: "POST", body: blob, contentType: blob.type || "audio/webm" }),

  submitExperience: (experience) => request("/api/experiences", { method: "POST", json: experience }),

  // AI suggestions; the backend redacts first and stores nothing
  structure: (text) => request("/api/structure", { method: "POST", json: { text } }),

  // public; empty filters are left out of the URL
  approvedExperiences: ({ company, topic, limit = 100 } = {}) => {
    const query = new URLSearchParams({ limit });
    if (company) query.set("company_id", company);
    if (topic) query.set("topic", topic);
    return request(`/api/experiences?${query}`);
  },
  // what: patterns | topic-counts | platforms | difficulty
  assessments: (what, { company, year } = {}) => {
    const query = new URLSearchParams();
    if (company) query.set("company_id", company);
    if (year) query.set("year", year);
    return request(`/api/assessments/${what}${query.size ? `?${query}` : ""}`);
  },
  experienceCompanies: () => request("/api/experiences/companies"),

  // admin only (the backend answers 401/403 otherwise)
  pendingExperiences: (limit = 100) => request(`/api/experiences/pending?limit=${limit}`),
  setExperienceStatus: (id, status) =>
    request(`/api/experiences/${id}/status`, { method: "PATCH", json: { status } }),
  experienceHistory: (id) => request(`/api/experiences/${id}/history`),

  // admin only: external posts for companies without approved experiences
  fallbackCompanies: () => request("/api/intelligence/companies"),
  searchWeb: (companyId) => request("/api/intelligence/search", { method: "POST", json: { company_id: companyId } }),
  // only an address our own search found: the token is the backend's signature
  readResult: (companyId, url, token) =>
    request("/api/intelligence/read", { method: "POST", json: { company_id: companyId, url, token } }),
  summarisePost: (companyId, text) =>
    request("/api/intelligence/summarise", { method: "POST", json: { company_id: companyId, text } }),
  addExternal: (post) => request("/api/intelligence", { method: "POST", json: post }),

  // admin only. The file is the raw body, like a recording. confirm sends the same bytes again.
  importTemplate: () => request("/api/imports/template", { file: true }),
  importPreview: (bytes) => request("/api/imports/preview", { method: "POST", body: bytes, contentType: XLSX }),
  importConfirm: (bytes, token, filename) =>
    request(`/api/imports/confirm?${new URLSearchParams({ token, filename })}`, { method: "POST", body: bytes, contentType: XLSX }),
};
