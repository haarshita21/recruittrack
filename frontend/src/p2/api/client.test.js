// @vitest-environment jsdom
// Run with: npm test   (Vitest; fetch is replaced by a fake, no server needed). jsdom: the login token is in localStorage.
import { afterEach, describe, expect, it, vi } from "vitest";
import { getStoredToken, setStoredToken } from "../../api.js";
import { ApiError, LOGGED_OUT_EVENT, api, authHeaders, formatDetail } from "./client.js";

function fakeFetch(status, body) {
  const fn = vi.fn(async () => ({ ok: status >= 200 && status < 300, status, json: async () => body }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
  setStoredToken("");
});

describe("formatDetail", () => {
  it("passes a plain message through", () => {
    expect(formatDetail("Experience not found.")).toBe("Experience not found.");
  });
  it("turns a FastAPI 422 list into readable text", () => {
    const detail = [{ loc: ["body", "experience_date"], msg: "Field required" }];
    expect(formatDetail(detail)).toBe("experience_date: Field required");
  });
});

describe("authHeaders (Person 1's login token)", () => {
  it("sends nothing when not logged in", () => {
    expect(authHeaders()).toEqual({});
  });
  it("sends the stored token as a Bearer token", () => {
    setStoredToken("abc.def");
    expect(authHeaders()).toEqual({ Authorization: "Bearer abc.def" });
  });
  it("never sends the old development headers", () => {
    setStoredToken("abc.def");
    expect(Object.keys(authHeaders())).not.toContain("X-Debug-Role");
  });
});

describe("401 from the backend", () => {
  it("forgets a refused token and tells the app to show the login page", async () => {
    setStoredToken("expired");
    fakeFetch(401, { detail: "Please log in again." });
    const loggedOut = vi.fn();
    window.addEventListener(LOGGED_OUT_EVENT, loggedOut);
    await expect(api.pendingExperiences()).rejects.toMatchObject({ status: 401, message: "Please log in again." });
    window.removeEventListener(LOGGED_OUT_EVENT, loggedOut);
    expect(getStoredToken()).toBe("");
    expect(loggedOut).toHaveBeenCalledTimes(1);
  });
  it("does nothing extra when nobody was logged in", async () => {
    fakeFetch(401, { detail: "Please log in." });
    const loggedOut = vi.fn();
    window.addEventListener(LOGGED_OUT_EVENT, loggedOut);
    await expect(api.pendingExperiences()).rejects.toMatchObject({ status: 401 });
    window.removeEventListener(LOGGED_OUT_EVENT, loggedOut);
    expect(loggedOut).not.toHaveBeenCalled();
  });
  it("keeps the token on 403 (logged in, just not allowed)", async () => {
    setStoredToken("valid");
    fakeFetch(403, { detail: "Your role cannot do this." });
    await expect(api.pendingExperiences()).rejects.toMatchObject({ status: 403 });
    expect(getStoredToken()).toBe("valid");
  });
});

describe("api calls", () => {
  it("submits an experience as JSON", async () => {
    const fetch = fakeFetch(201, { experience_id: 7, moderation_status: "pending" });
    const body = { drive_id: 1, experience_text: "SQL joins", input_mode: "live" };
    expect(await api.submitExperience(body)).toEqual({ experience_id: 7, moderation_status: "pending" });
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/api/experiences");
    expect(init.method).toBe("POST");
    expect(init.headers["Content-Type"]).toBe("application/json");
    expect(JSON.parse(init.body)).toEqual(body);
  });

  it("sends audio as the raw body with its own type (not a form)", async () => {
    const fetch = fakeFetch(200, { transcript: "hello", input_mode: "audio" });
    const blob = new Blob(["fake audio"], { type: "audio/webm;codecs=opus" });
    await api.transcribe(blob);
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/api/transcribe");
    expect(init.body).toBe(blob);
    expect(init.headers["Content-Type"]).toBe("audio/webm;codecs=opus");
  });

  it("sends an import as raw bytes, and confirm with the token and an encoded file name", async () => {
    const fetch = fakeFetch(200, {});
    const bytes = new ArrayBuffer(4);
    await api.importPreview(bytes);
    await api.importConfirm(bytes, "abc", "a&b.xlsx");
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/api/imports/preview", "/api/imports/confirm?token=abc&filename=a%26b.xlsx"]);
    for (const [, init] of fetch.mock.calls) {
      expect(init.body).toBe(bytes);
      expect(init.headers["Content-Type"]).toMatch(/spreadsheetml/);
    }
  });

  it("returns the template as a file, but still reads errors as JSON", async () => {
    const blob = new Blob(["x"]);
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, blob: async () => blob })));
    expect(await api.importTemplate()).toBe(blob);
    fakeFetch(403, { detail: "Your role cannot do this." });
    await expect(api.importTemplate()).rejects.toThrow("Your role cannot do this.");
  });

  it("builds the public list URL from the filters that are set", async () => {
    const fetch = fakeFetch(200, { items: [] });
    await api.approvedExperiences();
    await api.approvedExperiences({ company: "1", topic: "Operating Systems", limit: 50 });
    await api.experienceCompanies();
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/api/experiences?limit=100",
      "/api/experiences?limit=50&company_id=1&topic=Operating+Systems",
      "/api/experiences/companies",
    ]);
  });

  it("builds the assessment URLs", async () => {
    const fetch = fakeFetch(200, {});
    await api.assessments("patterns");
    await api.assessments("topic-counts", { company: "1", year: "2026" });
    await api.assessments("difficulty", { company: "", year: "2025" });
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/api/assessments/patterns", "/api/assessments/topic-counts?company_id=1&year=2026", "/api/assessments/difficulty?year=2025",
    ]);
  });

  it("asks for AI suggestions through our backend, never Groq directly", async () => {
    const fetch = fakeFetch(200, {});
    await api.structure("They asked joins.");
    const [url, init] = fetch.mock.calls[0];
    expect([init.method, url, JSON.parse(init.body)]).toEqual(["POST", "/api/structure", { text: "They asked joins." }]);
  });

  it("uses the moderation endpoints", async () => {
    const fetch = fakeFetch(200, {});
    await api.pendingExperiences(100);
    await api.setExperienceStatus(33, "rejected");
    await api.experienceHistory(33);
    expect(fetch.mock.calls.map(([url, init]) => [init.method, url])).toEqual([
      ["GET", "/api/experiences/pending?limit=100"],
      ["PATCH", "/api/experiences/33/status"],
      ["GET", "/api/experiences/33/history"],
    ]);
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ status: "rejected" });
  });

  it("raises ApiError with the server's message", async () => {
    fakeFetch(422, { detail: [{ loc: ["body", "experience_date"], msg: "Field required" }] });
    await expect(api.submitExperience({})).rejects.toMatchObject({
      status: 422, message: "experience_date: Field required",
    });
  });

  it("explains when the backend is not running", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const error = await api.health().catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.message).toMatch(/Cannot reach the server/);
  });
});
