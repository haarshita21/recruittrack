// @vitest-environment jsdom
// The real page with a fake backend. Approved-only and the filters themselves are tested in
// backend/tests/test_public_list_api.py.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({ api: { experienceCompanies: vi.fn(), approvedExperiences: vi.fn() } }));
import { api } from "../api/client.js";
import StudentExperiences from "./StudentExperiences.jsx";

const item = (id, extra = {}) => ({
  experience_id: id, company_name: "Example Tech", role: "SDE Intern", year: 2026, round_name: "Technical 1",
  experience_date: "2026-08-19", contributor: "ISE student, 2026 batch", source_verification: "verified",
  text: `Text ${id}`, topics: ["DBMS"], question_types: ["Coding"], input_mode: "text", created_at: "2026-11-25T20:47:06", ...extra,
});
const Where = () => <span data-testid="url">{useLocation().search}</span>;
const open = (url = "/experiences") =>
  render(<MemoryRouter initialEntries={[url]}><StudentExperiences /><Where /></MemoryRouter>);
const choose = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const lastCall = () => api.approvedExperiences.mock.lastCall[0];

beforeEach(() => {
  api.experienceCompanies.mockResolvedValue({ items: [{ company_id: 1, company_name: "Example Tech", approved_count: 4 }] });
  api.approvedExperiences.mockResolvedValue({ items: [item(1)] });
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("the list", () => {
  it("shows the facts and the anonymous contributor, in the API's order", async () => {
    api.approvedExperiences.mockResolvedValue({ items: [item(9), item(4)] });
    open();
    const cards = await screen.findAllByRole("article");
    expect(cards.map((c) => c.querySelector("blockquote").textContent)).toEqual(["Text 9", "Text 4"]);
    for (const t of ["Example Tech · SDE Intern 2026", /Technical 1 · 2026-08-19/, "DBMS", "Coding questions",
      "ISE student, 2026 batch", "source verified"]) expect(within(cards[0]).getByText(t)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/^2 experiences/);
  });

  it.each([
    ["unverified", "External, unverified"], ["verified", "External, verified"], ["rejected", "External, not trusted"],
  ])("marks an external post whose source is %s", async (source_verification, label) => {
    api.approvedExperiences.mockResolvedValue({ items: [
      item(1, { source_type: "external", contributor: "External source", source_verification }), item(2, { source_type: "student" })] });
    open();
    const [external, own] = await screen.findAllByRole("article");
    expect(within(external).getByRole("heading").textContent).toContain(label);
    expect(within(own).queryByText(/^External/)).toBeNull();
    expect(screen.getByText(/come from public websites, not from RVCE students/)).toBeTruthy();
  });

  it("shows questions and difficulty when there are any", async () => {
    api.approvedExperiences.mockResolvedValue({ items: [item(1, { questions: ["Explain joins"], difficulty: "hard" })] });
    open();
    expect(await screen.findByText("Explain joins")).toBeTruthy();
    expect(screen.getByText("Difficulty: Hard")).toBeTruthy();
  });

  it("never shows identity fields, even if the backend sent them by mistake", async () => {
    api.approvedExperiences.mockResolvedValue({ items: [item(1, { student_id: 987, first_name: "Ananya", email: "a@b.com" })] });
    const { container } = open();
    await screen.findByRole("article");
    expect(container.textContent).not.toMatch(/987|Ananya|a@b\.com/);
  });

  it("shows HTML in a submission as plain text (no XSS)", async () => {
    api.approvedExperiences.mockResolvedValue({ items: [item(1, { text: "<img src=x onerror=alert(1)>" })] });
    const { container } = open();
    await screen.findByText("<img src=x onerror=alert(1)>");
    expect(container.querySelector("img")).toBeNull();
  });

  it.each([["/experiences", "No approved experiences yet."], ["/experiences?topic=HR", "No approved experiences match these filters."]])(
    "explains an empty list at %s", async (url, message) => {
      api.approvedExperiences.mockResolvedValue({ items: [] });
      open(url);
      expect((await screen.findByRole("status")).textContent).toBe(message);
    });

  it("shows an error and can try again", async () => {
    api.approvedExperiences.mockRejectedValueOnce(new Error("Cannot reach the server."));
    open();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Cannot reach/);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("Text 1");
  });
});

describe("filters", () => {
  it("offers only the companies the API lists, and all 8 topics", async () => {
    open();
    await screen.findByRole("option", { name: "Example Tech (4)" });
    expect(screen.getByLabelText("Company").options.length).toBe(2);
    expect(screen.getByLabelText("Topic").options.length).toBe(9);
  });

  it("asks the API again and keeps both filters in the URL", async () => {
    open();
    await screen.findByRole("option", { name: "Example Tech (4)" });
    choose("Company", "1");
    choose("Topic", "Operating Systems");
    await screen.findByText("Text 1");
    expect(lastCall()).toEqual({ company: "1", topic: "Operating Systems", limit: 100 });
    expect(screen.getByTestId("url").textContent).toBe("?company=1&topic=Operating+Systems");
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await screen.findByText("Text 1");
    expect(lastCall()).toEqual({ company: "", topic: "", limit: 100 });
    expect(screen.getByTestId("url").textContent).toBe("");
  });

  it("starts from a shared link", async () => {
    open("/experiences?company=1&topic=DBMS");
    await screen.findByText("Text 1");
    expect(lastCall()).toEqual({ company: "1", topic: "DBMS", limit: 100 });
    expect(screen.getByLabelText("Topic").value).toBe("DBMS");
  });

  it("ignores nonsense in the link", async () => {
    open("/experiences?company=abc&topic=Cooking");
    await screen.findByText("Text 1");
    expect(lastCall()).toEqual({ company: "", topic: "", limit: 100 });
  });

  it("a slow answer for an old filter does not replace the new one", async () => {
    let answerOld;
    api.approvedExperiences.mockImplementation(({ topic }) =>
      topic === "" ? new Promise((r) => { answerOld = r; }) : Promise.resolve({ items: [item(2)] }));
    open();
    choose("Topic", "DBMS");
    await screen.findByText("Text 2");
    await act(async () => answerOld({ items: [item(1)] }));
    expect(screen.queryByText("Text 1")).toBeNull();
    expect(screen.getByText("Text 2")).toBeTruthy();
  });

  it("still lists experiences when the company list fails", async () => {
    api.experienceCompanies.mockRejectedValue(new Error("x"));
    open();
    await screen.findByText("Text 1");
    expect(screen.getByText("The company list could not be loaded.")).toBeTruthy();
  });
});
