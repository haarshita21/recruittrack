// @vitest-environment jsdom
// The real page with a fake backend. Server-side admin checks are tested in backend/tests/test_moderation_api.py.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({
  api: { pendingExperiences: vi.fn(), setExperienceStatus: vi.fn(), experienceHistory: vi.fn() },
}));
import { api } from "../api/client.js";
import VerificationQueue from "./VerificationQueue.jsx";

const ADMIN = { role: "admin", userId: 1 };
const item = (id, extra = {}) => ({
  experience_id: id, company_name: "Example Tech", role: "SDE Intern", year: 2026, round_name: "Technical 1",
  experience_date: "2026-08-19", source_type: "placement_cell", source_verification: "corroborated",
  contributor: "ISE student, 2026 batch", input_mode: "live", text: "They asked SQL joins.", topics: ["DBMS"],
  question_types: [], possible_names: [], created_at: "2026-11-25T20:47:06", ...extra,
});
const apiError = (status, message) => Object.assign(new Error(message), { status });
const logRow = (status) => ({ old_status: "pending", new_status: status, changed_by: 1, changed_at: "2026-12-01T11:00:00" });
const card = (id) => screen.findByRole("article", { name: `Experience ${id}` });
const button = (c, name) => within(c).queryByRole("button", { name });
const decide = (c, name) => { // the two clicks an admin makes
  fireEvent.click(button(c, name));
  fireEvent.click(button(c, /^Confirm/));
};

beforeEach(() => {
  api.pendingExperiences.mockResolvedValue({ count: 1, items: [item(33)] });
  api.experienceHistory.mockResolvedValue({ moderation_status: "pending", history: [] });
});
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("who may see it", () => {
  it.each([
    [{ role: "student", userId: 3 }, /Not allowed: only admins.*student/],
    [{ role: "alumni", userId: 2 }, /Not allowed: only admins.*alumni/],
    [{ role: null, userId: null }, /Not allowed: choose the Admin role/],
  ])("refuses %o and never asks the backend", (login, message) => {
    render(<VerificationQueue login={login} />);
    expect(screen.getByRole("alert").textContent).toMatch(message);
    expect(api.pendingExperiences).not.toHaveBeenCalled();
  });

  it("removes the pending texts when the admin role is left", async () => {
    const { rerender } = render(<VerificationQueue login={ADMIN} />);
    await card(33);
    rerender(<VerificationQueue login={{ role: "student", userId: 3 }} />);
    expect(screen.queryByText("They asked SQL joins.")).toBeNull();
  });

  it("shows a clear message if the backend answers 403", async () => {
    api.pendingExperiences.mockRejectedValue(apiError(403, "Your role cannot do this."));
    render(<VerificationQueue login={ADMIN} />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Not allowed/);
  });
});

describe("the list", () => {
  it("keeps the API's order (oldest first) and shows the facts", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 2, items: [item(33), item(20)] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    for (const t of [/Example Tech/, "Technical 1", "2026-08-19", "Placement cell", "corroborated", "live speech"])
      expect(within(c).getByText(t)).toBeTruthy();
    expect(screen.getAllByRole("article").map((a) => a.getAttribute("aria-label"))).toEqual(["Experience 33", "Experience 20"]);
  });

  it("says when nothing is pending, and can refresh", async () => {
    api.pendingExperiences.mockResolvedValueOnce({ count: 0, items: [] });
    render(<VerificationQueue login={ADMIN} />);
    await screen.findByText(/Nothing is waiting/);
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await card(33);
  });

  it("shows an error and allows a retry when the backend is down", async () => {
    api.pendingExperiences.mockRejectedValueOnce(apiError(0, "Cannot reach the server."));
    render(<VerificationQueue login={ADMIN} />);
    expect((await screen.findByRole("alert")).textContent).toBe("Cannot reach the server.");
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await card(33);
  });
});

describe("external posts", () => {
  it("are marked, and link to the post without sending it our address", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 1, items: [
      item(5, { source_type: "external", source_verification: "unverified", source_url: "https://r.com/x" })] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(5);
    expect(within(c).getByText("External, unverified")).toBeTruthy();
    const link = within(c).getByRole("link", { name: "https://r.com/x" });
    expect(link.rel).toMatch(/noopener noreferrer/);
  });

  it("an address that is not http(s) never becomes a link", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 1, items: [item(5, { source_type: "external", source_url: "javascript:alert(1)" })] });
    render(<VerificationQueue login={ADMIN} />);
    expect(within(await card(5)).queryByRole("link")).toBeNull();
  });
});

describe("possible names", () => {
  it("warns and marks whole words only, including hyphenated ones", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 1, items: [
      item(5, { text: "Front-up and Will were there. Willing to help. Will left.", possible_names: ["Will", "Front-up"] })] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(5);
    expect(within(c).getByRole("alert").textContent).toMatch(/Will, Front-up/);
    expect([...c.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["Front-up", "Will", "Will"]);
    expect(c.querySelector("blockquote").textContent).toBe("Front-up and Will were there. Willing to help. Will left.");
  });

  it("shows the questions too, with names marked, and the difficulty", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 1, items: [
      item(5, { questions: ["Zubin: explain joins"], difficulty: "hard", possible_names: ["Zubin"] })] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(5);
    expect(c.querySelector(".questions").textContent).toBe("Zubin: explain joins");
    expect(c.querySelector(".questions mark").textContent).toBe("Zubin");
    expect(within(c).getByText("Difficulty: hard")).toBeTruthy();
  });

  it("shows no warning when there are none", async () => {
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    expect(within(c).queryByRole("alert")).toBeNull();
    expect(c.querySelector("mark")).toBeNull();
  });

  it("shows HTML in a submission as plain text (no XSS)", async () => {
    const text = "<img src=x onerror=alert(1)> Zubin asked";
    api.pendingExperiences.mockResolvedValue({ count: 1, items: [item(5, { text, possible_names: ["Zubin"] })] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(5);
    expect(c.querySelector("img")).toBeNull();
    expect(c.querySelector("blockquote").textContent).toBe(text);
  });
});

describe("approve and reject", () => {
  it.each([["Approve", "approved"], ["Reject", "rejected"]])("%s sends the status and shows the audit row", async (name, status) => {
    api.setExperienceStatus.mockResolvedValue({ experience_id: 33, moderation_status: status });
    api.experienceHistory.mockResolvedValue({ moderation_status: status, history: [logRow(status)] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, name);
    await within(c).findByText(/2026-12-01 11:00:00: pending →/);
    expect(within(c).getByText(/by user 1/)).toBeTruthy();
    expect(api.setExperienceStatus.mock.calls).toEqual([[33, status]]);
    expect(button(c, "Approve")).toBeNull(); // decided: no second decision
    expect(button(c, "Reject")).toBeNull();
  });

  it("disables the buttons while saving, so a double click sends one request", async () => {
    api.setExperienceStatus.mockReturnValue(new Promise(() => {}));
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, "Approve");
    fireEvent.click(button(c, /^Confirm/));
    expect(button(c, /^Confirm/).disabled).toBe(true);
    expect(button(c, "Cancel").disabled).toBe(true);
    expect(api.setExperienceStatus).toHaveBeenCalledTimes(1);
  });

  it("shows the real status when another admin decided first (409)", async () => {
    api.setExperienceStatus.mockRejectedValue(apiError(409, "Experience is already rejected."));
    api.experienceHistory.mockResolvedValue({ moderation_status: "rejected", history: [logRow("rejected")] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, "Approve");
    await within(c).findByText(/pending →/);
    expect(within(c).getByText("Experience is already rejected.")).toBeTruthy();
    expect(button(c, "Approve")).toBeNull();
  });

  it("keeps the item pending and retryable when saving fails", async () => {
    api.setExperienceStatus.mockRejectedValue(apiError(0, "Cannot reach the server."));
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, "Approve");
    await within(c).findByText("Cannot reach the server.");
    expect(button(c, "Approve").disabled).toBe(false);
    expect(api.experienceHistory).not.toHaveBeenCalled();
  });

  it("stays decided if only the history fails to load", async () => {
    api.setExperienceStatus.mockResolvedValue({ experience_id: 33, moderation_status: "approved" });
    api.experienceHistory.mockRejectedValue(apiError(0, "offline"));
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, "Approve");
    await within(c).findByText(/Could not load the history/);
    expect(within(c).getByText("approved")).toBeTruthy();
    expect(button(c, "Approve")).toBeNull();
  });
});

describe("confirmation", () => {
  const APPROVE_TEXT = "Approve #33? This publishes the text and can't be undone here.";
  const REJECT_TEXT = "Reject #33? The text will not be published, and this can't be undone here.";

  it.each([["Approve", APPROVE_TEXT], ["Reject", REJECT_TEXT]])("%s asks first, inside the page, naming the item", async (name, text) => {
    const popup = vi.spyOn(window, "confirm");
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, name));
    expect(within(c).getByText(text)).toBeTruthy();
    expect(button(c, "Approve")).toBeNull();
    expect(button(c, "Reject")).toBeNull();
    expect(api.setExperienceStatus).not.toHaveBeenCalled();
    expect(popup).not.toHaveBeenCalled();
  });

  it.each([["Approve", "approved"], ["Reject", "rejected"]])("%s then Confirm sends exactly one request", async (name, status) => {
    api.setExperienceStatus.mockResolvedValue({ experience_id: 33, moderation_status: status });
    api.experienceHistory.mockResolvedValue({ moderation_status: status, history: [logRow(status)] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    decide(c, name);
    await within(c).findByText(/pending →/);
    expect(api.setExperienceStatus.mock.calls).toEqual([[33, status]]);
  });

  it.each(["Approve", "Reject"])("%s then Cancel sends nothing and brings the buttons back", async (name) => {
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, name));
    fireEvent.click(button(c, "Cancel"));
    expect(within(c).queryByText(/can't be undone here/)).toBeNull();
    expect(button(c, "Approve").disabled).toBe(false);
    expect(button(c, "Reject").disabled).toBe(false);
    expect(api.setExperienceStatus).not.toHaveBeenCalled();
  });

  it("cancelling one choice does not affect the next one", async () => {
    api.setExperienceStatus.mockReturnValue(new Promise(() => {}));
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, "Approve"));
    fireEvent.click(button(c, "Cancel"));
    decide(c, "Reject");
    expect(api.setExperienceStatus.mock.calls).toEqual([[33, "rejected"]]);
  });

  it("puts Cancel first and focuses it, so a double click or Enter can't confirm by accident", async () => {
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, "Approve"));
    const names = within(c).getAllByRole("button").map((b) => b.textContent);
    expect(names.slice(0, 2)).toEqual(["Cancel", "Confirm approve"]);
    expect(document.activeElement).toBe(button(c, "Cancel"));
  });

  it("only concerns its own card, even when two texts are identical", async () => {
    api.pendingExperiences.mockResolvedValue({ count: 2, items: [item(33), item(1147)] });
    api.setExperienceStatus.mockReturnValue(new Promise(() => {}));
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(1147);
    decide(c, "Approve");
    expect(api.setExperienceStatus.mock.calls).toEqual([[1147, "approved"]]);
    expect(button(await card(33), "Approve")).toBeTruthy();
  });
});

describe("heading", () => {
  it("starts with the item number", async () => {
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    expect(within(c).getByRole("heading").textContent).toMatch(/^#33 · Example Tech · SDE Intern 2026/);
  });
});

describe("history", () => {
  it("says when a pending item has no changes yet, and can be hidden", async () => {
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, "Show history"));
    await within(c).findByText("No status changes yet.");
    fireEvent.click(button(c, "Hide history"));
    await waitFor(() => expect(within(c).queryByText("No status changes yet.")).toBeNull());
  });

  it("explains a change made outside the website", async () => {
    api.experienceHistory.mockResolvedValue({ moderation_status: "pending", history: [{ ...logRow("pending"), old_status: "rejected", changed_by: null }] });
    render(<VerificationQueue login={ADMIN} />);
    const c = await card(33);
    fireEvent.click(button(c, "Show history"));
    await within(c).findByText(/changed outside the website/);
  });
});
