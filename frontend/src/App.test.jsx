// @vitest-environment jsdom
// The merged shell (INTEGRATION_PLAN.md step E): Person 1's App with Person 2's pages, logged in with her token.
// Her chart pages are replaced by stubs (jsdom has no canvas); every request goes to a fake backend that records it.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import App from "./App.jsx";
import { TOKEN_KEY, getStoredToken, setStoredToken } from "./api.js";

vi.mock("./pages/Dashboard", () => ({ default: () => <p>Dashboard stub</p> }));
vi.mock("./pages/Companies", () => ({ default: () => <p>Companies stub</p> }));
vi.mock("./pages/PlacementHistory", () => ({ default: () => <p>Placement stub</p> }));
vi.mock("./pages/Analytics", () => ({ default: () => <p>Analytics stub</p> }));

const USERS = {
  admin: { user_id: 1, name: "Placement Administrator", email: "a@x.test", is_admin: true, is_alumni: false,
    is_approved_alumni: false, app_role: "admin" },
  alumni: { user_id: 2, name: "Alumni One", email: "b@x.test", is_admin: false, is_alumni: true,
    is_approved_alumni: true, app_role: "alumni" },
  pendingAlumni: { user_id: 4, name: "New Alumni", email: "d@x.test", is_admin: false, is_alumni: true,
    is_approved_alumni: false, app_role: "alumni" },
  student: { user_id: 3, name: "Student One", email: "c@x.test", is_admin: false, is_alumni: false,
    is_approved_alumni: false, app_role: "student" },
};

// Endpoints the merged backend no longer has (her old shapes); no page may call them
const REPLACED = [/^\/api\/assessments(\?|$)/, /^\/api\/admin\/upload-excel/, /^\/api\/admin\/import-batches/,
  /^\/api\/admin\/sample-files/, /^\/api\/admin\/experiences/];

let calls;
function fakeBackend(user, overrides = {}) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url, init = {}) => {
    calls.push({ url, auth: init.headers?.Authorization });
    for (const [prefix, [status, body]] of Object.entries(overrides)) {
      if (url.startsWith(prefix)) return { ok: status < 300, status, json: async () => body };
    }
    // empty answers in the shapes the pages read
    const path = url.split("?")[0];
    const body = {
      "/api/auth/me": { user },
      "/api/assessments/patterns": { drives: [] },
      "/api/assessments/topic-counts": { approved_experiences: 0, external_experiences: 0, topics: [] },
      "/api/assessments/platforms": { platforms: [] },
      "/api/assessments/difficulty": { levels: [] },
    }[path] ?? (path.startsWith("/api/experiences") || path.startsWith("/api/intelligence") ? { items: [] } : []);
    return { ok: true, status: 200, json: async () => body, blob: async () => new Blob() };
  }));
}

async function openAs(role, overrides) {
  setStoredToken(`token-for-${role}`);
  fakeBackend(USERS[role], overrides);
  render(<MemoryRouter><App /></MemoryRouter>);
  await screen.findByText("Dashboard stub");
}

const navLabels = () =>
  screen.getAllByRole("navigation").flatMap((nav) => within(nav).queryAllByRole("button").map((b) => b.textContent));

async function openPage(label) {
  await act(async () => fireEvent.click(screen.getByRole("button", { name: label })));
}

beforeEach(() => setStoredToken(""));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("navigation by role", () => {
  const everyone = ["Dashboard", "Companies", "Placement History", "Analytics", "Student Experiences", "OA & Assessments",
    "Company Brief"];
  it("admin: reading pages + Verification Queue, Data Import, Recruitment Intelligence, Admin Panel", async () => {
    await openAs("admin");
    expect(navLabels()).toEqual([...everyone, "Verification Queue", "Data Import", "Recruitment Intelligence", "Admin Panel"]);
  });
  it("alumni: reading pages + Submit Experience", async () => {
    await openAs("alumni");
    expect(navLabels()).toEqual([...everyone, "Submit Experience"]);
  });
  it("current student: reading pages only", async () => {
    await openAs("student");
    expect(navLabels()).toEqual(everyone);
  });
  it("her old Experiences and Assessments pages are not in the menu", async () => {
    await openAs("admin");
    expect(navLabels()).not.toContain("Experiences");
    expect(navLabels()).not.toContain("Assessments");
  });
  it("not logged in: her login page, and no request with a token", async () => {
    fakeBackend(null);
    render(<MemoryRouter><App /></MemoryRouter>);
    expect((await screen.findAllByRole("button", { name: /sign in/i })).length).toBeGreaterThan(0);
    expect(calls.every((c) => !c.auth)).toBe(true);
  });
});

describe("Person 2's pages inside her app", () => {
  it.each([
    ["admin", "Verification Queue", "/api/experiences/pending"],
    ["admin", "Recruitment Intelligence", "/api/intelligence/companies"],
    ["student", "Student Experiences", "/api/experiences?"],
    ["student", "Company Brief", "/api/intelligence/brief/companies"],
    ["alumni", "Company Brief", "/api/intelligence/brief/companies"],
    ["student", "OA & Assessments", "/api/assessments/patterns"],
  ])("%s opens %s, which calls %s with her token", async (role, label, endpoint) => {
    await openAs(role);
    await openPage(label);
    const call = await vi.waitFor(() => {
      const found = calls.find((c) => c.url.startsWith(endpoint));
      if (!found) throw new Error(`no call to ${endpoint}`);
      return found;
    });
    expect(call.auth).toBe(`Bearer token-for-${role}`);
    expect(document.querySelector(".p2")).toBeTruthy(); // inside the style wrapper
  });

  it("an approved alumnus gets the submit form", async () => {
    await openAs("alumni");
    await openPage("Submit Experience");
    expect(screen.getByLabelText(/drive/i)).toBeTruthy();
    expect(screen.queryByText(/awaiting admin approval/i)).toBeNull();
  });

  it("an alumnus still awaiting approval is told so instead of getting the form", async () => {
    await openAs("pendingAlumni");
    await openPage("Submit Experience");
    expect(screen.getByText(/awaiting admin approval/i)).toBeTruthy();
  });

  it("her Admin Panel's Excel and moderation tabs open Data Import and the Verification Queue", async () => {
    await openAs("admin");
    await openPage("Admin Panel");
    await openPage(/Excel Import/);
    expect(screen.getByRole("heading", { level: 1, name: "Data Import" })).toBeTruthy();
    await openPage("Admin Panel");
    await openPage(/Testimony Moderation/);
    expect(screen.getByRole("heading", { level: 1, name: "Verification Queue" })).toBeTruthy();
  });

  it("the Upload Excel button opens Data Import", async () => {
    await openAs("admin");
    await openPage(/Upload Excel/);
    expect(screen.getByRole("heading", { level: 1, name: "Data Import" })).toBeTruthy();
  });

  it("no page calls an endpoint that no longer exists", async () => {
    await openAs("admin");
    for (const label of ["Companies", "Placement History", "Analytics", "Student Experiences", "OA & Assessments",
      "Verification Queue", "Data Import", "Recruitment Intelligence", "Admin Panel"]) {
      await openPage(label);
    }
    const bad = calls.filter((c) => REPLACED.some((re) => re.test(c.url)));
    expect(bad).toEqual([]);
  });
});

describe("expired login", () => {
  it("a 401 on one of Person 2's pages goes back to her login page and forgets the token", async () => {
    await openAs("admin", { "/api/experiences/pending": [401, { detail: "Please log in again." }] });
    await openPage("Verification Queue");
    expect((await screen.findAllByRole("button", { name: /sign in/i })).length).toBeGreaterThan(0);
    expect(getStoredToken()).toBe("");
  });
});

describe("demo banner", () => {
  const BANNER = "Demo data: synthetic, for illustration only";
  it("shows on the login page and inside the app when the backend runs on the demo databases", async () => {
    fakeBackend(null, { "/api/health": [200, { healthy: true, demo: true }] });
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(await screen.findByText(BANNER)).toBeTruthy();
    cleanup();
    await openAs("student", { "/api/health": [200, { healthy: true, demo: true }] });
    expect(await screen.findByText(BANNER)).toBeTruthy();
  });
  it("is absent on the development databases", async () => {
    await openAs("admin", { "/api/health": [200, { healthy: true, demo: false }] });
    await act(async () => {});
    expect(screen.queryByText(BANNER)).toBeNull();
  });
});

describe("login quick-fill chips", () => {
  const fields = () => [document.querySelector('input[type="email"]'), document.querySelector('input[type="password"]')];
  it("fill the development email only, never a password", async () => {
    fakeBackend(null, { "/api/health": [200, { healthy: true, demo: false }] });
    render(<MemoryRouter><App /></MemoryRouter>);
    await act(async () => fireEvent.click(await screen.findByRole("button", { name: "Admin" })));
    const [email, password] = fields();
    expect(email.value).toBe("admin1@recruittrack.test");
    expect(password.value).toBe("");
  });
  it("show the demo accounts on the demo databases", async () => {
    fakeBackend(null, { "/api/health": [200, { healthy: true, demo: true }] });
    render(<MemoryRouter><App /></MemoryRouter>);
    await screen.findByText("Demo data: synthetic, for illustration only"); // health answered
    await act(async () => fireEvent.click(await screen.findByRole("button", { name: "Alumni (Ananya)" })));
    expect(fields()[0].value).toBe("ananya@recruittrack.test");
    expect(fields()[1].value).toBe("");
  });
});

describe("two tabs share one login (Step H)", () => {
  // What the browser does when ANOTHER tab writes the token: this tab's localStorage changes, then a storage event
  async function otherTabSets(token, user) {
    fakeBackend(user);
    setStoredToken(token);
    await act(async () => window.dispatchEvent(new StorageEvent("storage", { key: TOKEN_KEY, newValue: token || null })));
  }

  it("shows the new user's menu when another tab logs in as someone else", async () => {
    await openAs("admin");
    await openPage("Verification Queue");
    await otherTabSets("token-for-alumni", USERS.alumni);
    await screen.findByText("Dashboard stub");
    expect(navLabels()).toContain("Submit Experience");
    expect(navLabels()).not.toContain("Verification Queue");
    expect(calls.some((c) => c.url === "/api/auth/me" && c.auth === "Bearer token-for-alumni")).toBe(true);
  });

  it("goes to the login page when another tab logs out", async () => {
    await openAs("admin");
    await otherTabSets("", USERS.admin);
    expect((await screen.findAllByRole("button", { name: /sign in|log in/i })).length).toBeGreaterThan(0);
    expect(screen.queryByText("Dashboard stub")).toBeNull();
  });

  it("ignores other keys and an unchanged token (focus)", async () => {
    await openAs("admin");
    const before = calls.length;
    await act(async () => window.dispatchEvent(new StorageEvent("storage", { key: "something_else" })));
    await act(async () => window.dispatchEvent(new Event("focus")));
    expect(calls.length).toBe(before);
  });
});
