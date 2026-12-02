import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { checkApiUrl } from "../deployCheck.js";

describe("VITE_API_URL check", () => {
  it("is skipped outside Vercel", () => expect(() => checkApiUrl({})).not.toThrow());
  it.each(["https://x.onrender.com", "https://x.onrender.com/"])("accepts %s", (url) =>
    expect(() => checkApiUrl({ VERCEL: "1", VITE_API_URL: url })).not.toThrow());
  it.each([undefined, "", "x.onrender.com", "http://x.onrender.com", "https://x.onrender.com/api"])("refuses %s", (url) =>
    expect(() => checkApiUrl({ VERCEL: "1", VITE_API_URL: url })).toThrow(/VITE_API_URL/));
});

describe("vercel.json rewrite", () => {
  const { rewrites } = JSON.parse(readFileSync("vercel.json", "utf-8"));
  const matches = (path) => new RegExp(`^${rewrites[0].source}$`).test(path);
  it.each(["/", "/submit", "/experiences", "/assessments", "/admin/queue"])("serves the app at %s", (p) => expect(matches(p)).toBe(true));
  it("leaves /api alone, so a wrong API address is a 404, not the HTML page", () =>
    expect(matches("/api/health")).toBe(false));
});
