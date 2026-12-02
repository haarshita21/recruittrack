// @vitest-environment jsdom
// The real page with a fake backend. The numbers themselves are tested in backend/tests/test_assessments_api.py.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({ api: { assessments: vi.fn() } }));
import { api } from "../api/client.js";
import Assessments from "./Assessments.jsx";

const round = (id, extra = {}) => ({ assessment_id: id, round_no: 1, type: "Online Test", duration: 90, difficulty_level: "medium",
  platform: "HackerRank", question_count: 3, topics: ["Aptitude", "DSA"], ...extra });
const drive = (id, extra = {}) => ({ drive_id: id, company_id: 1, company_name: "Example Tech", year: 2026, role: "SDE Intern",
  assessments: [round(1), round(2, { round_no: 2, type: "HR Interview", duration: null, difficulty_level: null, platform: null, question_count: null, topics: [] })], ...extra });
const ANSWER = {
  patterns: { drives: [drive(1), drive(3, { company_id: 2, company_name: "Sample Systems", year: 2025, assessments: [] })] },
  "topic-counts": { approved_experiences: 4, external_experiences: 1, topics: [
    { topic: "DSA", assessment_count: 4, experience_count: 2 }, { topic: "HR", assessment_count: 0, experience_count: 1 }] },
  platforms: { platforms: [{ platform: "HackerRank", assessment_count: 2, drive_count: 1 }, { platform: null, assessment_count: 1, drive_count: 1 }] },
  difficulty: { levels: [
    { difficulty_level: "easy", assessment_count: 0, avg_duration: null, avg_question_count: null },
    { difficulty_level: "medium", assessment_count: 3, avg_duration: 68.3, avg_question_count: 21.5 },
    { difficulty_level: null, assessment_count: 1, avg_duration: 30, avg_question_count: null }] },
};
const Where = () => <span data-testid="url">{useLocation().search}</span>;
const open = (url = "/assessments") => render(<MemoryRouter initialEntries={[url]}><Assessments /><Where /></MemoryRouter>);
const choose = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const cells = (row) => [...row.querySelectorAll("th, td")].map((c) => c.textContent);
const tableAfter = (heading) => {
  let el = screen.getByRole("heading", { name: heading }).nextElementSibling;
  while (!el.matches("table")) el = el.nextElementSibling;
  return [...el.querySelectorAll("tbody tr")];
};
const filtersUsed = () => api.assessments.mock.calls.slice(-4);

beforeEach(() => { api.assessments.mockImplementation(async (what) => ANSWER[what]); });
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("content", () => {
  it("says how many of the experiences are external, and nothing when there are none", async () => {
    open();
    await screen.findByText(/include 1 external post: from public websites/);
    cleanup();
    api.assessments.mockImplementation(async (what) =>
      what === "topic-counts" ? { ...ANSWER[what], external_experiences: 0 } : ANSWER[what]);
    open();
    await screen.findByRole("article", { name: "Example Tech SDE Intern 2026" });
    expect(screen.queryByText(/external post/)).toBeNull();
  });

  it("shows each drive's rounds in order, with – for what was not recorded", async () => {
    open();
    const card = await screen.findByRole("article", { name: "Example Tech SDE Intern 2026" });
    const rows = [...card.querySelectorAll("tbody tr")].map(cells);
    expect(rows).toEqual([
      ["1", "Online Test", "90 min", "Medium", "HackerRank", "3", "Aptitude, DSA"],
      ["2", "HR Interview", "–", "–", "–", "–", "–"],
    ]);
    expect(screen.getByRole("status").textContent).toMatch(/^4 assessment rounds in 2 drives/);
  });

  it("shows difficulty and platforms, keeping 'not recorded' and hiding levels with no rounds", async () => {
    open();
    await screen.findByRole("heading", { name: "Difficulty" });
    expect(tableAfter("Difficulty").map(cells)).toEqual([["Medium", "3", "68.3 min", "21.5"], ["not recorded", "1", "30 min", "–"]]);
    expect(tableAfter("Platforms").map(cells)).toEqual([["HackerRank", "2", "1"], ["not recorded", "1", "1"]]);
  });

  it("draws both topic bars on one scale, with every number as text", async () => {
    open();
    await screen.findByRole("heading", { name: "Topics" });
    const rows = tableAfter("Topics");
    expect(rows.map(cells)).toEqual([["DSA", "4", "2"], ["HR", "0", "1"]]);
    const widths = [...document.querySelectorAll(".bar")].map((b) => b.style.getPropertyValue("--share"));
    expect(widths).toEqual(["1", "0.5", "0.25"]); // 4, 2 and 1 of max 4; nothing drawn for 0
    expect(screen.getByText(/Assessments covering it \(of 4\)/)).toBeTruthy();
    expect(screen.getByText(/Approved experiences mentioning it \(of 4\)/)).toBeTruthy();
  });
});

describe("filters", () => {
  it("offers the companies and years that have assessments, newest first", async () => {
    open();
    await screen.findByRole("option", { name: "Sample Systems" });
    expect([...screen.getByLabelText("Company").options].map((o) => o.text)).toEqual(["All companies", "Example Tech", "Sample Systems"]);
    expect([...screen.getByLabelText("Year").options].map((o) => o.text)).toEqual(["All years", "2026", "2025"]);
  });

  it("applies both filters to all four requests and keeps them in the URL", async () => {
    open();
    await screen.findByRole("option", { name: "Sample Systems" });
    choose("Company", "2");
    choose("Year", "2025");
    await screen.findByRole("heading", { name: "Topics" });
    expect(filtersUsed()).toEqual(["patterns", "topic-counts", "platforms", "difficulty"].map((w) => [w, { company: "2", year: "2025" }]));
    expect(screen.getByTestId("url").textContent).toBe("?company=2&year=2025");
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await screen.findByRole("heading", { name: "Topics" });
    expect(filtersUsed()[0]).toEqual(["patterns", { company: "", year: "" }]);
  });

  it("starts from a shared link and ignores nonsense", async () => {
    open("/assessments?company=abc&year=1999");
    await screen.findByRole("heading", { name: "Topics" });
    expect(filtersUsed()[0]).toEqual(["patterns", { company: "", year: "" }]);
    cleanup();
    open("/assessments?company=1&year=2026");
    await screen.findByRole("heading", { name: "Topics" });
    expect(screen.getByLabelText("Year").value).toBe("2026");
    expect(filtersUsed()[0]).toEqual(["patterns", { company: "1", year: "2026" }]);
  });

  it("a slow answer for an old filter does not replace the new one", async () => {
    const late = [];
    api.assessments.mockImplementation((what, { year }) => {
      if (year === "") return new Promise((resolve) => late.push(() => resolve(ANSWER[what]))); // unfiltered: slow
      if (year === "2025" && what === "patterns") return Promise.resolve({ drives: [] }); // filtered: at once, empty
      return Promise.resolve(ANSWER[what]); // the choices for the dropdowns
    });
    open();
    await screen.findByRole("option", { name: "2025" });
    choose("Year", "2025");
    await screen.findByText("No assessments recorded for these filters.");
    expect(late.length).toBe(4);
    await act(async () => late.forEach((answer) => answer()));
    expect(screen.queryByRole("heading", { name: "Topics" })).toBeNull();
    expect(screen.getByText("No assessments recorded for these filters.")).toBeTruthy();
  });
});

describe("empty and errors", () => {
  it.each([["/assessments", "No assessments recorded yet."], ["/assessments?year=2024", "No assessments recorded for these filters."]])(
    "explains an empty result at %s", async (url, message) => {
      api.assessments.mockImplementation(async (what) => (what === "patterns" ? { drives: [] } : ANSWER[what]));
      open(url);
      expect((await screen.findByRole("status")).textContent).toBe(message);
    });

  it("shows an error if any part fails, and can try again", async () => {
    let broken = true;
    api.assessments.mockImplementation(async (what) => {
      if (broken && what === "platforms") throw new Error("Cannot reach the server.");
      return ANSWER[what];
    });
    open();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Cannot reach/);
    expect(screen.queryByRole("heading", { name: "Topics" })).toBeNull(); // never half a page
    broken = false;
    fireEvent.click(within(screen.getByRole("alert")).getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { name: "Topics" });
  });
});
