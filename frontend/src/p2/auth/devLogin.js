// DEVELOPMENT ONLY: stand-in for Person 1's real login.
// The backend's auth stub reads X-Debug-Role / X-Debug-User (and only when it runs with DEBUG_AUTH=1).
// The chosen identity is remembered in localStorage. When real login exists, replace this file;
// the rest of the frontend only uses getDevLogin() through api/client.js.

const KEY = "recruittrack.devLogin";

export const DEV_USERS = [
  { label: "Not logged in", role: null, userId: null },
  { label: "Alumni (user 2)", role: "alumni", userId: 2 },
  { label: "Admin (user 1)", role: "admin", userId: 1 },
  { label: "Student (user 3)", role: "student", userId: 3 },
];

const NOBODY = DEV_USERS[0];

// The development login doesn't exist on the deployed site (see vite.config.js).
export const DEV_LOGIN_ENABLED = !__DEPLOYED__;

export function getDevLogin() {
  if (!DEV_LOGIN_ENABLED || typeof localStorage === "undefined") return NOBODY;
  try {
    return JSON.parse(localStorage.getItem(KEY)) ?? NOBODY;
  } catch {
    return NOBODY;
  }
}

export function setDevLogin(login) {
  localStorage.setItem(KEY, JSON.stringify({ role: login.role, userId: login.userId }));
}
