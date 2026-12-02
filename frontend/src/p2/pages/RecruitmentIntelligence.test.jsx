// @vitest-environment jsdom
// The real page with a fake backend. Server-side rules are tested in backend/tests/test_intelligence_api.py and test_web_search.py.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({
  api: { fallbackCompanies: vi.fn(), searchWeb: vi.fn(), readResult: vi.fn(), summarisePost: vi.fn(), addExternal: vi.fn() },
}));
import { api } from "../api/client.js";
import { copied } from "../copied.js";
import RecruitmentIntelligence from "./RecruitmentIntelligence.jsx";

const ADMIN = { role: "admin", userId: 1 };
const LIST = { items: [
  { company_id: 2, company_name: "Sample Systems", drives: [{ drive_id: 3, year: 2026, role: "Analyst" }] },
  { company_id: 5, company_name: "Two Drives", drives: [{ drive_id: 8, year: 2026, role: "SDE" }, { drive_id: 9, year: 2025, role: "SDE" }] },
  { company_id: 7, company_name: "Driveless", drives: [] },
] };
const AI = { summary: "Two rounds about SQL joins.", round_name: "Whole process", topics: ["DBMS"], questions: ["Joins", "Keys"],
  difficulty: "medium", other_company: false };
const res = (n, host = `s${n}.example`, change = {}) => ({ url: `https://${host}/${n}`, title: `Post ${n}`, certain: true, token: `t${n}`, ...change });
const SAVED = { experience_id: 77, text: "Two rounds about SQL joins.", questions: [], source_url: "https://r.com/x", source_verification: "unverified" };
const apiError = (status, message) => Object.assign(new Error(message), { status });
const UNREADABLE = "Summary not available: open the link";

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const value = (label) => screen.getByLabelText(label).value;
const button = (name) => screen.getByRole("button", { name });
const click = (name) => fireEvent.click(button(name));
async function open() {
  render(<RecruitmentIntelligence login={ADMIN} />);
  await screen.findByLabelText(/Company without/);
}
async function fill() {
  await open();
  type(/Company without/, "2");
  type(/Address/, " https://r.com/x ");
  type(/Summary in your own/, "SQL joins, my words");
  type(/^Round/, "HR");
  type(/Date of the round/, "2025-08-19");
}
const submit = () => click("Submit for moderation");
async function search(results, found = 7) {
  api.searchWeb.mockResolvedValue({ found, results });
  type(/Company without/, "2");
  click(/Search the web/);
  await screen.findByRole("list", { name: "Search results" });
  await screen.findByRole("button", { name: /Search the web/ }); // everything read
}
const ticked = () => screen.getAllByRole("checkbox").filter((c) => c.checked).map((c) => c.parentElement.textContent.trim());
const card = (n) => screen.getByText(`Post ${n}`).closest("li");

beforeEach(() => {
  api.fallbackCompanies.mockResolvedValue(LIST);
  api.readResult.mockResolvedValue(AI);
  api.summarisePost.mockResolvedValue(AI);
  api.addExternal.mockResolvedValue(SAVED);
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });

it.each([
  [{ role: "student", userId: 3 }, /only admins.*student/], [{ role: "alumni", userId: 2 }, /only admins.*alumni/],
  [{ role: null }, /log in as an admin/],
])("refuses %o and never asks the backend", (login, message) => {
  render(<RecruitmentIntelligence login={login} />);
  expect(screen.getByRole("alert").textContent).toMatch(message);
  expect(api.fallbackCompanies).not.toHaveBeenCalled();
});

describe("choosing", () => {
  it("offers the companies; one without a drive can't be chosen", async () => {
    await open();
    expect(screen.getByRole("option", { name: "Driveless (no drive yet)" }).disabled).toBe(true);
    expect(screen.getByLabelText("Drive").disabled).toBe(true);
  });

  it("chooses the only drive, but never guesses between two", async () => {
    await open();
    type(/Company without/, "2");
    expect(value("Drive")).toBe("3");
    type(/Company without/, "5");
    expect(value("Drive")).toBe("");
    expect(within(screen.getByLabelText("Drive")).getAllByRole("option").map((o) => o.textContent)).toEqual(["Choose…", "SDE 2026", "SDE 2025"]);
  });

  it("says when no company needs this, or when the list can't be loaded", async () => {
    api.fallbackCompanies.mockRejectedValueOnce(apiError(0, "Cannot reach the server."));
    render(<RecruitmentIntelligence login={ADMIN} />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Cannot reach/);
    api.fallbackCompanies.mockResolvedValue({ items: [] });
    click("Reload the list");
    await screen.findByText(/Every company already has/);
  });
});

describe("submitting", () => {
  it("sends the summary and the link, never the pasted post", async () => {
    await fill();
    type(/Pasted post/, "Zubin told a long story about the interview");
    submit();
    await screen.findByText(/#77/);
    expect(api.addExternal).toHaveBeenCalledExactlyOnceWith({
      drive_id: 3, source_url: "https://r.com/x", round_name: "HR", experience_date: "2025-08-19",
      experience_text: "SQL joins, my words", questions: [], difficulty: null, topics: [],
    });
    expect(screen.getByText("External, unverified")).toBeTruthy();
    expect(value(/Pasted post/) + value(/Summary in your own/)).toBe("");
    expect(api.summarisePost).not.toHaveBeenCalled();
  });

  it("refuses a summary that copies the pasted post", async () => {
    await fill();
    const story = "first we had an online test with twenty questions about databases and then an interview";
    type(/Pasted post/, story);
    type(/Summary in your own/, `They say: ${story}.`);
    expect(screen.getByRole("alert").textContent).toMatch(/other words/);
    submit();
    expect(api.addExternal).not.toHaveBeenCalled();
    type(/Summary in your own/, "An online test, then an interview.");
    submit();
    await screen.findByText(/#77/);
  });

  it("limits the summary", async () => {
    await open();
    expect(screen.getByLabelText(/Summary in your own/).maxLength).toBe(1000);
  });

  it("starts with an empty date and clears it after a submission (Step H)", async () => {
    await open();
    expect(value(/Date of the round/)).toBe("");
    type(/Company without/, "2");
    type(/Address/, "https://r.com/x");
    type(/Summary in your own/, "SQL joins, my words");
    type(/^Round/, "HR");
    type(/Date of the round/, "2025-08-19");
    submit();
    await screen.findByText(/#77/);
    expect(value(/Date of the round/)).toBe("");
    expect(value(/Address/)).toBe("https://r.com/x"); // the same post may describe another round
  });

  it("refuses a future date", async () => {
    await fill();
    type(/Date of the round/, "2999-01-01");
    fireEvent.submit(document.querySelector("form"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/future/);
    expect(api.addExternal).not.toHaveBeenCalled();
  });

  it("keeps everything when the backend refuses, and can reload an old list", async () => {
    api.addExternal.mockRejectedValue(apiError(409, "This company already has approved experiences. Reload the page."));
    await fill();
    submit();
    await screen.findByRole("alert");
    expect(value(/Summary in your own/)).toBe("SQL joins, my words");
    click("Reload the list");
    expect(api.fallbackCompanies).toHaveBeenCalledTimes(2);
    await screen.findByLabelText(/Company without/);
  });
});

describe("pasting (fallback)", () => {
  it("Suggest structure fills the form for review, keeps a typed round, and submits nothing", async () => {
    await fill();
    type(/Pasted post/, "Zubin asked SQL joins");
    click(/Suggest structure/);
    await screen.findByText(/Filled in by AI/);
    expect(api.summarisePost).toHaveBeenCalledExactlyOnceWith(2, "Zubin asked SQL joins"); // not the address
    expect(value(/Summary in your own/)).toBe(AI.summary);
    expect(value(/^Round/)).toBe("HR");
    expect(value(/Questions/)).toBe("Joins\nKeys");
    expect(value(/Difficulty/)).toBe("medium");
    expect(value(/Address/)).toBe("https://r.com/x");
    expect(value(/Pasted post/)).toBe("Zubin asked SQL joins");
    expect(ticked()).toEqual(["DBMS"]);
    expect(api.addExternal).not.toHaveBeenCalled();
  });

  it("warns when the post seems to be about another company", async () => {
    api.summarisePost.mockResolvedValue({ ...AI, other_company: true });
    await fill();
    type(/Pasted post/, "x");
    click(/Suggest structure/);
    expect((await screen.findByRole("alert")).textContent).toMatch(/not about Sample Systems/);
  });

  it("a failure changes nothing and the form still works", async () => {
    api.summarisePost.mockRejectedValue(apiError(503, "Groq's usage limit is reached."));
    await fill();
    type(/Pasted post/, "Zubin asked");
    click(/Suggest structure/);
    await screen.findByRole("alert");
    expect(value(/Summary in your own/)).toBe("SQL joins, my words");
    submit();
    await screen.findByText(/#77/);
  });
});

describe("web search", () => {
  it("needs a company and sends only its id", async () => {
    await open();
    expect(screen.queryByRole("button", { name: /Search the web/ })).toBeNull();
    await search([res(1)]);
    expect(api.searchWeb).toHaveBeenCalledExactlyOnceWith(2);
    expect(within(card(1)).getByRole("link").rel).toMatch(/noopener noreferrer/);
  });

  it("reads the first result and fills an empty form; nothing is submitted", async () => {
    await open();
    await search([res(1), res(2)]);
    expect(api.readResult).toHaveBeenCalledExactlyOnceWith(2, "https://s1.example/1", "t1");
    expect(value(/Address/)).toBe("https://s1.example/1");
    expect(value(/Summary in your own/)).toBe(AI.summary);
    expect(value(/^Round/)).toBe("Whole process");
    expect(value(/Questions/)).toBe("Joins\nKeys");
    expect(value(/Difficulty/)).toBe("medium");
    expect(value("Drive")).toBe("3");
    screen.getByText(/Filled in by AI/);
    expect(value(/Date of the round/)).toBe(""); // the admin takes it from the post
    expect(api.addExternal).not.toHaveBeenCalled();
  });

  it("an unreadable page: says so, then tries one other website, and no third", async () => {
    api.readResult.mockRejectedValue(apiError(422, UNREADABLE));
    await open();
    await search([res(1, "same.example"), res(2, "same.example"), res(3), res(4)]);
    expect(api.readResult.mock.calls.map((c) => c[1])).toEqual(["https://same.example/1", "https://s3.example/3"]);
    expect(within(card(1)).getByText(UNREADABLE).className).toMatch(/muted/);
    expect(within(card(2)).queryByText(UNREADABLE)).toBeNull();
    expect(value(/Address/) + value(/Summary in your own/)).toBe("");
  });

  it("the second page is used when the first can't be read", async () => {
    api.readResult.mockRejectedValueOnce(apiError(422, UNREADABLE));
    await open();
    await search([res(1), res(2)]);
    expect(value(/Address/)).toBe("https://s2.example/2");
  });

  it.each([[422, "Couldn't read"], [503, "Web search failed (Groq answered 400)."], [0, "Cannot reach"]])(
    "a page that can't be read (%s) shows title, link, a grey note and one button, no technical error", async (status, message) => {
      api.readResult.mockRejectedValue(apiError(status, message));
      await open();
      await search([res(1)]);
      const c = card(1);
      expect(c.textContent).toBe(`Post 1https://s1.example/1${UNREADABLE}Use this link`.replace(UNREADABLE, `${UNREADABLE} `));
      expect(within(c).getAllByRole("button").map((b) => b.textContent)).toEqual(["Use this link"]);
      expect(screen.queryByText(/Groq answered|Cannot reach|Couldn't read/)).toBeNull();
    });

  it("topics are ticked by the AI, and what the admin leaves ticked is sent", async () => {
    api.readResult.mockResolvedValue({ ...AI, topics: ["DBMS", "OOP"] });
    await open();
    await search([res(1)]);
    expect(ticked()).toEqual(["DBMS", "OOP"]);
    fireEvent.click(screen.getByRole("checkbox", { name: "OOP" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "HR" }));
    type(/Date of the round/, "2025-08-19");
    submit();
    await screen.findByText(/#77/);
    expect(api.addExternal.mock.calls[0][0].topics).toEqual(["DBMS", "HR"]);
    expect(ticked()).toEqual([]);
  });

  it("uncertain results are not read automatically", async () => {
    await open();
    await search([res(1, undefined, { certain: false })]);
    expect(api.readResult).not.toHaveBeenCalled();
    expect(within(card(1)).getByText(/maybe not/)).toBeTruthy();
  });

  it("never overwrites the admin's own text; Use this does, and can be undone", async () => {
    await fill();
    type(/Pasted post/, "my paste");
    await search([res(1)]);
    expect(value(/Summary in your own/)).toBe("SQL joins, my words");
    fireEvent.click(within(card(1)).getByRole("button", { name: "Use this" }));
    expect(value(/Summary in your own/)).toBe(AI.summary);
    expect(value(/Pasted post/)).toBe("");
    expect(value(/Date of the round/)).toBe("");
    click(/Undo/);
    expect(value(/Summary in your own/)).toBe("SQL joins, my words");
    expect(value(/Pasted post/)).toBe("my paste");
    expect(screen.queryByText(/Filled in by AI/)).toBeNull();
  });

  it("what the admin types while a page is being read is kept", async () => {
    let answer;
    api.readResult.mockReturnValue(new Promise((r) => { answer = r; }));
    api.searchWeb.mockResolvedValue({ found: 1, results: [res(1)] });
    await open();
    type(/Company without/, "2");
    click(/Search the web/);
    await screen.findByText("Reading this page…");
    expect(screen.getByLabelText(/Company without/).disabled).toBe(true);
    type(/Summary in your own/, "typed meanwhile");
    answer(AI);
    await screen.findByRole("button", { name: "Use this" });
    expect(value(/Summary in your own/)).toBe("typed meanwhile");
  });

  it("another result can be read on request; that alone fills nothing in", async () => {
    await open();
    await search([res(1), res(2)]);
    api.readResult.mockResolvedValue({ ...AI, summary: "Second." });
    fireEvent.click(within(card(2)).getByRole("button", { name: "Read this page (AI)" }));
    await within(card(2)).findByText("Second.");
    expect(value(/Address/)).toBe("https://s1.example/1");
    fireEvent.click(within(card(2)).getByRole("button", { name: "Use this" }));
    expect(value(/Summary in your own/)).toBe("Second.");
  });

  it("Use this link: only the address, then paste and Suggest structure", async () => {
    api.readResult.mockRejectedValue(apiError(422, UNREADABLE));
    await open();
    await search([res(1)]);
    fireEvent.click(within(card(1)).getByRole("button", { name: "Use this link" }));
    expect(value(/Address/)).toBe("https://s1.example/1");
    expect(value(/Summary in your own/)).toBe("");
    screen.getByText(/Only the address is filled in/);
    expect(button("Submit for moderation").disabled).toBe(true);
    type(/Pasted post/, "the post");
    click(/Suggest structure/);
    await screen.findByText(/Filled in by AI/);
    expect(value(/Address/)).toBe("https://s1.example/1");
    type(/Company without/, "5"); // a search result never goes to another company
    expect(value(/Address/) + value(/Summary in your own/)).toBe("");
  });

  it("another company: results and a used page are gone", async () => {
    await open();
    await search([res(1)]);
    type(/Company without/, "5");
    expect(screen.queryByRole("list", { name: "Search results" })).toBeNull();
    expect(value(/Address/) + value(/Summary in your own/) + value(/Questions/)).toBe("");
  });

  it("another company: the admin's own text stays", async () => {
    await fill();
    await search([res(1)]);
    type(/Company without/, "5");
    expect(value(/Summary in your own/)).toBe("SQL joins, my words");
  });

  it("after submitting a page, its address still can't go to another company", async () => {
    await open();
    await search([res(1)]);
    type(/Date of the round/, "2025-08-19");
    submit();
    await screen.findByText(/#77/);
    expect(value(/Address/)).toBe("https://s1.example/1"); // another round of the same post
    type(/Company without/, "5");
    expect(value(/Address/)).toBe("");
  });

  it("no result, or only unsafe addresses: says so", async () => {
    api.searchWeb.mockResolvedValue({ found: 6, results: [res(1, undefined, { url: "javascript:alert(1)", certain: false })] });
    await open();
    type(/Company without/, "2");
    click(/Search the web/);
    await screen.findByText(/No suitable post found \(6 results checked\)/);
    expect(screen.queryByRole("button", { name: /^Use this/ })).toBeNull();
  });

  it("a failed search is shown and writing by hand still works", async () => {
    api.searchWeb.mockRejectedValue(apiError(503, "Groq can't be reached."));
    await fill();
    click(/Search the web/);
    expect((await screen.findByRole("alert")).textContent).toMatch(/can't be reached/);
    submit();
    await screen.findByText(/#77/);
  });
});

it("copied: 10 words in a row, any case and punctuation", () => {
  const words = Array.from({ length: 30 }, (_, i) => `w${i}`);
  expect(copied(`A ${words.slice(3, 13).join(", ").toUpperCase()} b`, words.join(" "))).toBe(true);
  expect(copied(`A ${words.slice(3, 12).join(" ")} b`, words.join(" "))).toBe(false);
  expect(copied("short", "short")).toBe(false);
  expect(copied("", "")).toBe(false);
});
