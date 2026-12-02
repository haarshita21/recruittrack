// @vitest-environment jsdom
// Person 1's api.js: error messages (step E2: a 422 list used to become "Request failed (422)").
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAdminDrive, detailMessage } from "./api.js";

afterEach(() => vi.unstubAllGlobals());

describe("detailMessage", () => {
  it("passes a plain message through", () => expect(detailMessage("Company not found")).toBe("Company not found"));
  it("turns FastAPI's 422 list into field: message", () =>
    expect(detailMessage([
      { loc: ["body", "package"], msg: "Input should be a valid number" },
      { loc: ["body", "year"], msg: "Field required" },
    ])).toBe("package: Input should be a valid number; year: Field required"));
  it("gives null for anything else, so the caller's fallback is used", () => {
    expect(detailMessage(undefined)).toBeNull();
    expect(detailMessage([])).toBeNull();
  });
});

describe("requestJson errors", () => {
  it("shows the 422 field message instead of 'Request failed (422)'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: false, status: 422,
      json: async () => ({ detail: [{ loc: ["body", "package"], msg: "Input should be a valid number" }] }),
    })));
    await expect(createAdminDrive({ package: "abc" })).rejects.toMatchObject({
      status: 422, message: "package: Input should be a valid number" });
  });
  it("still uses the fallback when the body is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 502, json: async () => { throw new Error("html"); } })));
    await expect(createAdminDrive({})).rejects.toThrow("Request failed (502)");
  });
});
