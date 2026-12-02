// @vitest-environment jsdom
// Renders the real page in a simulated browser (jsdom). The microphone, the Web Speech API and the
// backend are replaced by fakes, so this does NOT prove real recognition works, only the page's logic.
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client.js", () => ({
  api: { submitExperience: vi.fn(), transcribe: vi.fn(), structure: vi.fn(), driveOptions: vi.fn() },
}));

// GET /api/drives-options rows (Person 1's shape)
const DRIVES = [
  { drive_id: 1, company_id: 1, company_name: "Example Tech", role: "SDE Intern", year: 2026, drive_status: "COMPLETED" },
  { drive_id: 7, company_id: 2, company_name: "Sample Systems", role: "SDE", year: 2026, drive_status: "UPCOMING" },
  { drive_id: 8, company_id: 2, company_name: "Sample Systems", role: "SDE", year: 2025, drive_status: "COMPLETED" },
];
import { api } from "../api/client.js";
import { todayInIndia } from "../dates.js";
import SubmitExperience from "./SubmitExperience.jsx";

const ALUMNI = { role: "alumni", userId: 2 };
const NOBODY = { role: null, userId: null };
const STUDENT = { role: "student", userId: 3 };

let recognition; // the fake SpeechRecognition the page created last
class FakeRecognition {
  constructor() { recognition = this; }
  start() {}
  stop() { this.onend(); }
  abort() {}
  say(text, isFinal = true) {
    const result = Object.assign([{ transcript: text }], { isFinal });
    this.onresult({ resultIndex: 0, results: [result] });
  }
}
class FakeRecorder {
  static isTypeSupported() { return true; }
  constructor(stream) { this.stream = stream; this.mimeType = "audio/webm"; }
  start() {}
  stop() { this.ondataavailable({ data: new Blob(["sound"]) }); this.onstop(); }
}

beforeEach(() => {
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  window.SpeechRecognition = FakeRecognition;
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) },
  });
  api.submitExperience.mockResolvedValue({ experience_id: 5, text: "x", topics: [], question_types: [] });
  api.transcribe.mockResolvedValue({ transcript: "they asked SQL joins", input_mode: "audio" });
  api.driveOptions.mockResolvedValue(DRIVES);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  delete window.SpeechRecognition;
});

const record = () => screen.getByRole("button", { name: /Record a clip|Stop recording/ });
const live = () => screen.getByRole("button", { name: /live speech/i });
const textbox = () => screen.getByLabelText(/Your experience/);

const driveBox = () => screen.getByLabelText(/^Drive/);
async function fillForm(date = "2025-08-19") {
  await screen.findByRole("option", { name: "Example Tech · SDE Intern · 2026" }); // the dropdown has loaded
  fireEvent.change(driveBox(), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Round"), { target: { value: "Technical 1" } });
  fireEvent.change(screen.getByLabelText("Date of the round"), { target: { value: date } });
}
function submitForm() {
  fireEvent.submit(textbox().closest("form"));
}

describe("role check", () => {
  it("disables both voice buttons and says why when nobody is logged in", () => {
    render(<SubmitExperience login={NOBODY} />);
    expect(record().disabled).toBe(true);
    expect(live().disabled).toBe(true);
    expect(screen.getByText("Log in as an alumnus first")).toBeTruthy();
  });

  it("enables them, without the message, once a role is chosen", () => {
    const { rerender } = render(<SubmitExperience login={NOBODY} />);
    rerender(<SubmitExperience login={ALUMNI} />);
    expect(record().disabled).toBe(false);
    expect(live().disabled).toBe(false);
    expect(screen.queryByText("Log in as an alumnus first")).toBeNull();
  });

  it("tells a student that only alumni and admins can submit", () => {
    render(<SubmitExperience login={STUDENT} />);
    expect(record().disabled).toBe(true);
    expect(live().disabled).toBe(true);
    expect(screen.getByText("Only alumni and admins can submit experiences.")).toBeTruthy();
  });

  it("still lets the user stop if the role is removed while the mic is on", async () => {
    const { rerender } = render(<SubmitExperience login={ALUMNI} />);
    fireEvent.click(live());
    rerender(<SubmitExperience login={NOBODY} />);
    expect(live().disabled).toBe(false);
    fireEvent.click(live());
    expect(live().textContent).not.toMatch(/Stop/);

    rerender(<SubmitExperience login={ALUMNI} />);
    fireEvent.click(record());
    await waitFor(() => expect(record().textContent).toMatch(/Stop/));
    rerender(<SubmitExperience login={NOBODY} />);
    expect(record().disabled).toBe(false);
  });
});

describe("date of the round", () => {
  it("starts empty and is empty again after a submission (Step H)", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    expect(screen.getByLabelText("Date of the round").value).toBe("");
    expect(screen.getByLabelText("Date of the round").required).toBe(true);
    await fillForm("2025-08-19");
    fireEvent.change(textbox(), { target: { value: "SQL joins" } });
    submitForm();
    await waitFor(() => expect(api.submitExperience).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByLabelText("Date of the round").value).toBe(""));
  });

  it("limits the date picker to today", () => {
    render(<SubmitExperience login={ALUMNI} />);
    expect(screen.getByLabelText("Date of the round").max).toBe(todayInIndia());
  });

  it("refuses a future date without calling the backend", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm("2999-01-01");
    fireEvent.change(textbox(), { target: { value: "SQL joins" } });
    submitForm();
    expect(screen.getByText("The date of the round cannot be in the future.")).toBeTruthy();
    expect(api.submitExperience).not.toHaveBeenCalled();
  });

  it("uses the Indian date, not UTC", () => {
    expect(todayInIndia(new Date("2026-11-30T20:00:00Z"))).toBe("2026-12-01");
  });
});

describe("input_mode sent to the backend", () => {
  const sentMode = () => api.submitExperience.mock.calls[0][0].input_mode;

  it("is text when typed", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    fireEvent.change(textbox(), { target: { value: "SQL joins" } });
    submitForm();
    expect((await screen.findByText(/Waiting for moderation/)).textContent).toBe("Submitted. Waiting for moderation #5");
    expect(sentMode()).toBe("text");
  });

  it("is live after live speech, even when the transcript is edited", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    fireEvent.click(live());
    act(() => recognition.say("they asked deadlock"));
    fireEvent.click(live());
    expect(screen.getByText("(source: live speech)")).toBeTruthy();
    fireEvent.change(textbox(), { target: { value: "they asked about deadlock" } });
    submitForm();
    await screen.findByText(/Waiting for moderation/);
    expect(sentMode()).toBe("live");
  });

  it("is audio after a recording", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    fireEvent.click(record());
    await waitFor(() => expect(record().textContent).toMatch(/Stop/));
    fireEvent.click(record());
    await screen.findByText("(source: recorded audio)");
    submitForm();
    await screen.findByText(/Waiting for moderation/);
    expect(sentMode()).toBe("audio");
  });
});

describe("live speech label, whatever happened earlier on the same page", () => {
  beforeEach(async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
  });

  async function recordClip() {
    fireEvent.click(record());
    await waitFor(() => expect(record().textContent).toMatch(/Stop/));
    fireEvent.click(record());
    await screen.findByText("(source: recorded audio)");
  }
  function speakLive(text = "spoken live") {
    fireEvent.click(live());
    act(() => recognition.say(text));
    fireEvent.click(live());
  }
  async function submitAndGetBody() {
    const before = api.submitExperience.mock.calls.length;
    submitForm();
    await waitFor(() => expect(api.submitExperience.mock.calls.length).toBe(before + 1));
    await screen.findByText(/Waiting for moderation/);
    return api.submitExperience.mock.calls[before][0];
  }

  it("is live after a recording was made AND submitted earlier", async () => {
    await recordClip();
    expect((await submitAndGetBody()).input_mode).toBe("audio");
    speakLive();
    expect(await submitAndGetBody()).toMatchObject({ input_mode: "live", experience_text: "spoken live" });
  });

  it("is live after an unsubmitted recording (the last voice method wins)", async () => {
    await recordClip();
    speakLive();
    expect((await submitAndGetBody()).input_mode).toBe("live");
  });

  it("is live after a recording was cleared from the box", async () => {
    await recordClip();
    fireEvent.change(textbox(), { target: { value: "" } });
    speakLive();
    expect((await submitAndGetBody()).input_mode).toBe("live");
  });

  it("is audio when the recording came after live speech", async () => {
    speakLive();
    await recordClip();
    expect((await submitAndGetBody()).input_mode).toBe("audio");
  });

  it("keeps words that were not final yet when Stop was pressed", async () => {
    fireEvent.click(live());
    act(() => recognition.say("half a phrase", false));
    fireEvent.click(live());
    expect(textbox().value).toBe("half a phrase");
    expect((await submitAndGetBody()).input_mode).toBe("live");
  });

  it("is live when those unfinished words follow a recording", async () => {
    await recordClip();
    fireEvent.click(live());
    act(() => recognition.say("half a phrase", false));
    fireEvent.click(live());
    expect((await submitAndGetBody()).input_mode).toBe("live");
  });

  it("does not add the words twice when the browser does finalise them", () => {
    fireEvent.click(live());
    act(() => recognition.say("half a", false));
    act(() => recognition.say("half a phrase"));
    fireEvent.click(live());
    expect(textbox().value).toBe("half a phrase");
  });
});

describe("AI suggestions", () => {
  const SUGGESTION = {
    cleaned_text: "They asked about SQL joins.", company: "Example Tech", round_name: "Technical 2",
    questions: ["Explain joins", "Explain paging"], difficulty: "hard",
    drives: [{ drive_id: 7, year: 2026, role: "SDE" }, { drive_id: 8, year: 2025, role: "SDE" }],
  };
  const ai = () => screen.getByRole("button", { name: /Suggest structure|Asking/ });
  const type = (value) => fireEvent.change(textbox(), { target: { value } });
  const questionsBox = () => screen.getByLabelText(/Questions asked/);

  beforeEach(() => { api.structure.mockResolvedValue(SUGGESTION); });

  it("pre-fills editable fields, and submits what the student left there", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    fireEvent.change(screen.getByLabelText("Date of the round"), { target: { value: "2025-08-19" } });
    type("um they asked sql joins");
    fireEvent.click(ai());
    await screen.findByText(/check everything below/);
    expect(api.structure).toHaveBeenCalledWith("um they asked sql joins");
    expect(textbox().value).toBe("They asked about SQL joins.");
    expect(screen.getByLabelText("Round").value).toBe("Technical 2");
    expect(questionsBox().value).toBe("Explain joins\nExplain paging");
    expect(screen.getByLabelText(/Difficulty/).value).toBe("hard");

    type("They asked about SQL joins. Edited.");
    fireEvent.change(questionsBox(), { target: { value: " Explain joins \n\n" } });
    fireEvent.change(screen.getByLabelText(/Difficulty/), { target: { value: "easy" } });
    fireEvent.click(screen.getByRole("button", { name: "SDE 2025" }));
    submitForm();
    await screen.findByText(/Waiting for moderation/);
    expect(api.submitExperience.mock.calls[0][0]).toMatchObject({
      drive_id: 8, round_name: "Technical 2", experience_text: "They asked about SQL joins. Edited.",
      questions: ["Explain joins"], difficulty: "easy", input_mode: "text",
    });
  });

  it("never overwrites a round the student typed, and restores their own text", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    type("my own words");
    fireEvent.click(ai());
    await screen.findByText(/check everything below/);
    expect(screen.getByLabelText("Round").value).toBe("Technical 1");
    fireEvent.click(ai()); // asking twice must not forget the student's own text
    await waitFor(() => expect(api.structure).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getByRole("button", { name: "Restore my text" }).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Restore my text" }));
    expect(textbox().value).toBe("my own words");
  });

  it("chooses the drive only when there is exactly one", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    type("x");
    fireEvent.click(ai());
    await screen.findByText(/Choose your drive/);
    expect(driveBox().value).toBe(""); // two drives suggested: the student chooses
    api.structure.mockResolvedValue({ ...SUGGESTION, drives: [{ drive_id: 7, year: 2026, role: "SDE" }] });
    fireEvent.click(ai());
    await waitFor(() => expect(driveBox().value).toBe("7"));
  });

  it("never shows a database id, and hints at a drive only when the chosen one doesn't fit (Step H)", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm(); // drive 1 = Example Tech, not one of the suggested drives 7 / 8
    type("x");
    fireEvent.click(ai());
    await screen.findByText(/not the company of the drive you chose/);
    expect(document.body.textContent).not.toMatch(/drive \d|\(drive/);
    fireEvent.click(screen.getByRole("button", { name: "SDE 2026" }));
    expect(driveBox().value).toBe("7");
    await screen.findByText(/fits the drive you chose/);
    expect(screen.queryByRole("button", { name: "SDE 2025" })).toBeNull();
  });

  it("says so when the company is unknown", async () => {
    api.structure.mockResolvedValue({ ...SUGGESTION, company: "unknown", drives: [], difficulty: "unknown", round_name: "" });
    render(<SubmitExperience login={ALUMNI} />);
    type("x");
    fireEvent.click(ai());
    await screen.findByText(/No known company was recognised/);
    expect(screen.getByLabelText(/Difficulty/).value).toBe("");
  });

  it("changes nothing when Groq is unavailable, and the form can still be submitted", async () => {
    api.structure.mockRejectedValue(new Error("AI suggestions are not available right now."));
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    type("my own words");
    fireEvent.click(ai());
    await screen.findByText(/not available right now/);
    expect(textbox().value).toBe("my own words");
    submitForm();
    await screen.findByText(/Waiting for moderation/);
    expect(api.submitExperience.mock.calls[0][0]).toMatchObject({ experience_text: "my own words", questions: [], difficulty: null });
  });

  it("locks the text while waiting", async () => {
    api.structure.mockReturnValue(new Promise(() => {}));
    render(<SubmitExperience login={ALUMNI} />);
    type("x");
    fireEvent.click(ai());
    expect(textbox().readOnly).toBe(true);
    expect(ai().disabled).toBe(true);
    expect(screen.getByRole("button", { name: /Submit for moderation/ }).disabled).toBe(true);
  });

  it("needs text and a role, and says what is sent where", () => {
    const { rerender } = render(<SubmitExperience login={ALUMNI} />);
    expect(ai().disabled).toBe(true);
    type("x");
    expect(ai().disabled).toBe(false);
    rerender(<SubmitExperience login={NOBODY} />);
    expect(ai().disabled).toBe(true);
    expect(screen.getByText(/only the redacted text is sent to Groq/)).toBeTruthy();
  });

  it("keeps the input mode of a recording", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    fireEvent.click(record());
    await waitFor(() => expect(record().textContent).toMatch(/Stop/));
    fireEvent.click(record());
    await screen.findByText("(source: recorded audio)");
    fireEvent.click(ai());
    await screen.findByText(/check everything below/);
    submitForm();
    await screen.findByText(/Waiting for moderation/);
    expect(api.submitExperience.mock.calls[0][0].input_mode).toBe("audio");
  });
});

describe("drive dropdown (step E2)", () => {
  it("lists Person 1's drives as Company · Role · Year and sends the drive_id", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await fillForm();
    expect([...driveBox().options].map((o) => o.text)).toEqual([
      "Choose a drive…", "Example Tech · SDE Intern · 2026", "Sample Systems · SDE · 2026", "Sample Systems · SDE · 2025"]);
    fireEvent.change(driveBox(), { target: { value: "8" } });
    textbox().value = "";
    fireEvent.change(textbox(), { target: { value: "They asked SQL joins." } });
    submitForm();
    await waitFor(() => expect(api.submitExperience).toHaveBeenCalled());
    expect(api.submitExperience.mock.calls[0][0].drive_id).toBe(8);
  });

  it("refuses to submit before a drive is chosen", async () => {
    render(<SubmitExperience login={ALUMNI} />);
    await screen.findByRole("option", { name: "Example Tech · SDE Intern · 2026" });
    fireEvent.change(screen.getByLabelText("Round"), { target: { value: "Technical 1" } });
    fireEvent.change(screen.getByLabelText("Date of the round"), { target: { value: "2025-08-19" } });
    fireEvent.change(textbox(), { target: { value: "They asked SQL joins." } });
    submitForm();
    expect(await screen.findByText(/Choose the drive/)).toBeTruthy();
    expect(api.submitExperience).not.toHaveBeenCalled();
  });

  it("says so when the drives cannot be loaded", async () => {
    api.driveOptions.mockRejectedValue(new Error("Cannot reach the server. Is the backend running?"));
    render(<SubmitExperience login={ALUMNI} />);
    expect(await screen.findByText(/Could not load the drives/)).toBeTruthy();
  });
});
