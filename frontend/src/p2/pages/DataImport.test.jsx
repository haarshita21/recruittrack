// @vitest-environment jsdom
// The real page with a fake backend. The rules themselves are tested in backend/tests/test_imports_api.py.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({
  api: { importTemplate: vi.fn(), importPreview: vi.fn(), importConfirm: vi.fn() },
}));
import { api } from "../api/client.js";
import DataImport from "./DataImport.jsx";

const ADMIN = { role: "admin", userId: 1 };
const none = { new: 0, duplicate: 0, error: 0 };
const row = (n, status, extra = {}) => ({ row: n, status, values: { name: `Company ${n}`, industry: "IT" }, errors: [], notes: [], ...extra });

function makePreview(rows) {
  const of = (s) => rows.filter((r) => r.status === s).length;
  return {
    token: "tok", can_confirm: of("error") === 0 && of("new") > 0,
    summary: { companies: { new: of("new"), duplicate: of("duplicate"), error: of("error") }, placement_drives: none },
    sheets: { companies: { columns: ["name", "industry"], rows }, placement_drives: { columns: ["company_name"], rows: [] } },
  };
}
const GOOD = makePreview([row(2, "new"), row(3, "duplicate", { notes: ["Already in the database (id 7)."] })]);
const BAD = makePreview([row(2, "new"), row(3, "error", { errors: [{ column: "industry", message: "industry is too long." }] })]);
const DONE = { batch_id: 5, added: { companies: 1, placement_drives: 0, assessment_topics: 0 }, duplicates_skipped: 1 };
const apiError = (status, message) => Object.assign(new Error(message), { status });

function choose(name = "data.xlsx", size = 10) {
  const file = new File([new Uint8Array(size)], name);
  fireEvent.change(screen.getByLabelText(/Filled-in file/), { target: { files: [file] } });
}
const button = (name) => screen.queryByRole("button", { name });

beforeEach(() => { api.importPreview.mockResolvedValue(GOOD); api.importConfirm.mockResolvedValue(DONE); });
afterEach(() => { cleanup(); vi.resetAllMocks(); vi.unstubAllGlobals(); });

it.each([
  [{ role: "student", userId: 3 }, /only admins.*student/], [{ role: "alumni", userId: 2 }, /only admins.*alumni/],
  [{ role: null }, /choose the Admin role/],
])("refuses %o", (login, message) => {
  render(<DataImport login={login} />);
  expect(screen.getByRole("alert").textContent).toMatch(message);
  expect(screen.queryByLabelText(/Filled-in file/)).toBeNull();
});

it("downloads the template", async () => {
  api.importTemplate.mockResolvedValue(new Blob(["x"]));
  vi.stubGlobal("URL", { createObjectURL: vi.fn(() => "blob:1"), revokeObjectURL: vi.fn() });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  render(<DataImport login={ADMIN} />);
  fireEvent.click(button("Download template"));
  await waitFor(() => expect(click).toHaveBeenCalledOnce());
  click.mockRestore();
});

it("says why the template could not be downloaded", async () => {
  api.importTemplate.mockRejectedValue(apiError(0, "Cannot reach the server."));
  render(<DataImport login={ADMIN} />);
  fireEvent.click(button("Download template"));
  expect((await screen.findByRole("alert")).textContent).toMatch(/Cannot reach/);
});

describe("preview", () => {
  it("shows every row with its status, and a button for the new ones", async () => {
    render(<DataImport login={ADMIN} />);
    choose();
    const table = await screen.findByRole("table", { name: "Companies" });
    expect(within(table).getByText("New")).toBeTruthy();
    expect(within(table).getByText("Duplicate (skipped)")).toBeTruthy();
    expect(within(table).getByText("Already in the database (id 7).")).toBeTruthy();
    expect(button("Import 1 new rows")).toBeTruthy();
    expect(api.importConfirm).not.toHaveBeenCalled();
  });

  it("highlights the wrong cell, shows its message, and offers no import", async () => {
    api.importPreview.mockResolvedValue(BAD);
    render(<DataImport login={ADMIN} />);
    choose();
    const table = await screen.findByRole("table", { name: "Companies" });
    expect(within(table).getByText("industry is too long.")).toBeTruthy();
    const wrong = table.querySelectorAll('[aria-invalid="true"]');
    expect([...wrong].map((c) => c.textContent)).toEqual(["IT"]);
    expect(screen.getByRole("alert").textContent).toMatch(/1 row has errors/);
    expect(button(/^Import/)).toBeNull();
  });

  it("shows only the wrong rows first, and all of them on request", async () => {
    api.importPreview.mockResolvedValue(BAD);
    render(<DataImport login={ADMIN} />);
    choose();
    await screen.findByText("Company 3");
    expect(screen.queryByText("Company 2")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(screen.getByText("Company 2")).toBeTruthy();
  });

  it("says when there is nothing new", async () => {
    api.importPreview.mockResolvedValue(makePreview([row(2, "duplicate")]));
    render(<DataImport login={ADMIN} />);
    choose();
    await screen.findByText(/nothing new/);
    expect(button(/^Import/)).toBeNull();
  });

  it("shows the backend's reason for an unusable file", async () => {
    api.importPreview.mockRejectedValue(apiError(400, "Sheet 'students' is missing."));
    render(<DataImport login={ADMIN} />);
    choose();
    expect((await screen.findByRole("alert")).textContent).toBe("Sheet 'students' is missing.");
  });

  it("refuses a file over 1 MB without sending it", async () => {
    render(<DataImport login={ADMIN} />);
    choose("big.xlsx", 1024 * 1024 + 1);
    expect((await screen.findByRole("alert")).textContent).toMatch(/too large/);
    expect(api.importPreview).not.toHaveBeenCalled();
  });

  it("shows cell text as text, never as HTML", async () => {
    api.importPreview.mockResolvedValue(makePreview([row(2, "new", { values: { name: "<img src=x>", industry: "" } })]));
    render(<DataImport login={ADMIN} />);
    choose();
    expect(await screen.findByText("<img src=x>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });
});

describe("confirm", () => {
  async function ask() {
    render(<DataImport login={ADMIN} />);
    choose("drives.xlsx");
    fireEvent.click(await screen.findByRole("button", { name: "Import 1 new rows" }));
  }

  it("needs a second click, and Cancel is focused", async () => {
    await ask();
    expect(api.importConfirm).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(button("Cancel"));
    fireEvent.click(button("Cancel"));
    expect(button("Confirm import")).toBeNull();
    expect(api.importConfirm).not.toHaveBeenCalled();
  });

  it("sends exactly the previewed bytes and token, then shows the summary", async () => {
    await ask();
    fireEvent.click(button("Confirm import"));
    expect((await screen.findByRole("status")).textContent).toMatch(/batch 5.*drives\.xlsx.*Companies: 1 added.*1 duplicate rows skipped/);
    const [bytes, token, name] = api.importConfirm.mock.calls[0];
    expect(bytes).toBe(api.importPreview.mock.calls[0][0]);
    expect([token, name]).toEqual(["tok", "drives.xlsx"]);
    expect(button(/Import/)).toBeNull(); // can't be sent twice
  });

  it("can't be clicked twice while importing", async () => {
    api.importConfirm.mockReturnValue(new Promise(() => {}));
    await ask();
    fireEvent.click(button("Confirm import"));
    expect(button("Confirm import").disabled).toBe(true);
    fireEvent.click(button("Confirm import"));
    expect(api.importConfirm).toHaveBeenCalledOnce();
  });

  it("shows a refusal and asks for a new preview", async () => {
    api.importConfirm.mockRejectedValue(apiError(409, "Everything was rolled back: nothing was imported."));
    await ask();
    fireEvent.click(button("Confirm import"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/rolled back/);
    expect(button("Confirm import")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("doesn't claim failure when the answer never arrived", async () => {
    api.importConfirm.mockRejectedValue(apiError(0, "Cannot reach the server."));
    await ask();
    fireEvent.click(button("Confirm import"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/not known whether/);
  });

  it("a new file removes the old result", async () => {
    await ask();
    fireEvent.click(button("Confirm import"));
    await screen.findByRole("status");
    api.importPreview.mockResolvedValue(BAD);
    choose();
    await screen.findByText(/1 row has errors/);
    expect(screen.queryByRole("status")).toBeNull();
  });
});
