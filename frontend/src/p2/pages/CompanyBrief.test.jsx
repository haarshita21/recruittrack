// @vitest-environment jsdom
// The page with a fake backend. Roles, cache and the daily limit themselves: backend/tests/test_company_brief.py.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({ api: { briefCompanies: vi.fn(), companyBrief: vi.fn() } }));
import { api } from "../api/client.js";
import CompanyBrief from "./CompanyBrief.jsx";

const LABEL = "AI summary of public websites — unverified";
const BRIEF = {
  company_id: 1, company_name: "Infosys", label: LABEL, summary: "An online test, then a technical and an HR interview.",
  questions: ["Explain SQL joins", "Reverse a linked list"], topics: ["DBMS", "DSA"], pages_read: 1, cached: false,
  searched_at: "2026-12-02T10:00:00+00:00", searches_left: 4, daily_limit: 5,
  sources: [
    { site: "geeksforgeeks.org", title: "Infosys interview", url: "https://www.geeksforgeeks.org/infosys/", used: true },
    { site: "linkedin.com", title: "My Infosys story", url: null, used: false },
  ],
};
const choose = (id) => fireEvent.change(screen.getByLabelText("Company"), { target: { value: String(id) } });

beforeEach(() => {
  api.briefCompanies.mockResolvedValue({
    items: [{ company_id: 1, company_name: "Infosys", ready: false }, { company_id: 2, company_name: "Wipro", ready: true }],
    searches_left: 5, daily_limit: 5,
  });
  api.companyBrief.mockResolvedValue(BRIEF);
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("company brief", () => {
  it("company from the list only: no text box", async () => {
    render(<CompanyBrief />);
    await screen.findByLabelText("Company");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getByRole("option", { name: "Wipro (ready)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Search the web" }).disabled).toBe(true);
    expect(screen.getByRole("status").textContent).toContain("New searches left today: 5.");
  });

  it("shows one brief with the unverified label, questions, topics and every source", async () => {
    render(<CompanyBrief />);
    await screen.findByLabelText("Company");
    choose(1);
    fireEvent.click(screen.getByRole("button", { name: "Search the web" }));
    const card = await screen.findByRole("article", { name: "Company brief: Infosys" });
    expect(within(card).getByText(LABEL)).toBeTruthy();
    for (const t of [BRIEF.summary, "Explain SQL joins", "Reverse a linked list", "DBMS", "DSA"]) {
      expect(within(card).getByText(t)).toBeTruthy();
    }
    expect(within(card).getByRole("link", { name: "Infosys interview" }).getAttribute("href")).toBe(BRIEF.sources[0].url);
    expect(within(card).getByText("My Infosys story")).toBeTruthy(); // listed, but without its link
    expect(within(card).getAllByRole("link")).toHaveLength(1);
    expect(card.textContent).toMatch(/\(linkedin\.com, link hidden, found but not summarised\)/);
    expect(api.companyBrief).toHaveBeenCalledWith(1);
    expect(screen.getByRole("status").textContent).toContain("New searches left today: 4.");
    expect(screen.getByRole("option", { name: "Infosys (ready)" })).toBeTruthy();
  });

  it("a ready brief opens with 'Show brief' and says no search was used", async () => {
    api.companyBrief.mockResolvedValue({ ...BRIEF, company_id: 2, company_name: "Wipro", cached: true, searches_left: 5 });
    render(<CompanyBrief />);
    await screen.findByLabelText("Company");
    choose(2);
    fireEvent.click(screen.getByRole("button", { name: "Show brief" }));
    expect(await screen.findByText(/saved brief, no search used/)).toBeTruthy();
  });

  it("at the limit: the backend's message, no new search, ready briefs still open", async () => {
    const limit = Object.assign(new Error("You have used your 5 new searches for today."), { status: 429 });
    api.companyBrief.mockRejectedValue(limit);
    render(<CompanyBrief />);
    await screen.findByLabelText("Company");
    choose(1);
    fireEvent.click(screen.getByRole("button", { name: "Search the web" }));
    expect((await screen.findByRole("alert")).textContent).toContain("used your 5 new searches");
    expect(screen.getByRole("status").textContent).toContain("No new searches left today");
    expect(screen.getByRole("button", { name: "Search the web" }).disabled).toBe(true);
    choose(2);
    expect(screen.getByRole("button", { name: "Show brief" }).disabled).toBe(false);
  });

  it("nothing found: says so, still labelled", async () => {
    api.companyBrief.mockResolvedValue({ ...BRIEF, summary: "", questions: [], topics: [], sources: [], pages_read: 0 });
    render(<CompanyBrief />);
    await screen.findByLabelText("Company");
    choose(1);
    fireEvent.click(screen.getByRole("button", { name: "Search the web" }));
    expect(await screen.findByText(/No usable public account/)).toBeTruthy();
    expect(screen.getByText(LABEL)).toBeTruthy();
  });
});
