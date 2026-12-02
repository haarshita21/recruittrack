// @vitest-environment jsdom
// Step H: "Add Placement Drive" with an empty Package. This test records the EXACT body her form sends and compares it
// with backend/tests/data/admin_drive_form_empty_package.json; test_person1_api.py posts that same file to the
// backend. So the request shape the backend is tested with is the one the real form produces.
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import AdminPanel from "./AdminPanel.jsx";
import shape from "../../../backend/tests/data/admin_drive_form_empty_package.json";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Add Placement Drive", () => {
  it("sends the shape the backend test uses: empty Package as an empty string", async () => {
    const sent = [];
    vi.stubGlobal("fetch", vi.fn(async (url, init = {}) => {
      if (init.method === "POST") sent.push({ url, body: JSON.parse(init.body) });
      const body = url.startsWith("/api/companies") ? [{ company_id: 42, name: "Shape Co" }] : url.startsWith("/api/admin/drives") ? { drive_id: 1 } : [];
      return { ok: true, status: 200, json: async () => body };
    }));
    render(<AdminPanel initialTab="manage" />);
    await screen.findByRole("option", { name: "Shape Co" });
    fireEvent.change(screen.getByLabelText("Company *"), { target: { value: "42" } });
    fireEvent.change(screen.getByLabelText("Role *"), { target: { value: "Shape Role" } });
    // Package, eligibility: left empty, as in the click-through
    await act(async () => fireEvent.submit(screen.getByLabelText("Role *").closest("form")));
    expect(sent).toEqual([{ url: "/api/admin/drives", body: shape }]);
  });
});
