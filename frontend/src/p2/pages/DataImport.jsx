// Admin data import: template -> choose file -> preview -> confirm -> result.
// As in the Verification Queue, the role check here is only for a clear message; the backend decides.

import { useEffect, useRef, useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { api } from "../api/client.js";
import ImportSheet from "../components/ImportSheet.jsx";

const MAX_FILE = 1024 * 1024; // same as the backend; checked here only to answer faster
export const SHEET_LABEL = {
  companies: "Companies", placement_drives: "Placement drives", students: "Students", assessments: "Assessments",
  applications: "Applications", assessment_topics: "Assessment topics",
};

export default function DataImport({ login }) {
  return (
    <section className="page-content">
      {login?.role === "admin" ? (
        <Import key={login.userId} />
      ) : (
        <p className="alert-banner warning" role="alert">
          {login?.role
            ? `Not allowed: only admins can import data (you are logged in as ${login.role}).`
            : "Not allowed: log in as an admin first."}
        </p>
      )}
    </section>
  );
}

function Import() {
  const [file, setFile] = useState(null); // {name, bytes}: exactly what was previewed is what gets confirmed
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null); // text of what is going on
  const [asking, setAsking] = useState(false);
  const [problemsOnly, setProblemsOnly] = useState(false);
  const latest = useRef(0); // an answer for an older file, or after leaving the page, is ignored
  useEffect(() => () => { latest.current += 1; }, []);

  async function download() {
    setError(null);
    try {
      const url = URL.createObjectURL(await api.importTemplate());
      const link = document.createElement("a");
      link.href = url;
      link.download = "recruittrack_import.xlsx";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(`Could not download the template: ${err.message}`);
    }
  }

  function reset() {
    latest.current += 1;
    setFile(null); setPreview(null); setResult(null); setError(null); setAsking(false); setBusy(null); setProblemsOnly(false);
  }

  async function choose(event) {
    const input = event.target;
    const chosen = input.files[0];
    if (!chosen) return;
    reset();
    const run = latest.current;
    try {
      if (chosen.size > MAX_FILE) throw new Error("The file is too large (max 1 MB).");
      setBusy("Checking the file…");
      const bytes = await chosen.arrayBuffer();
      const data = await api.importPreview(bytes);
      if (run !== latest.current) return;
      setFile({ name: chosen.name, bytes });
      setPreview(data);
      setProblemsOnly(count(data, "error") > 0);
    } catch (err) {
      if (run === latest.current) setError(err.message);
    } finally {
      input.value = ""; // so the same file can be chosen again after it was corrected
      if (run === latest.current) setBusy(null);
    }
  }

  async function confirm() {
    const run = latest.current;
    setError(null);
    setBusy("Importing…");
    try {
      const data = await api.importConfirm(file.bytes, preview.token, file.name);
      if (run !== latest.current) return;
      setResult(data);
      setPreview(null);
      setAsking(false);
    } catch (err) {
      if (run !== latest.current) return;
      // status 0: the answer never arrived, so the import may or may not have happened
      setError(err.status === 0
        ? "No answer from the server, so it's not known whether the import happened. Choose the file again: rows that were imported show as duplicates."
        : err.message);
      setPreview(null); // a refused import needs a new preview
      setAsking(false);
    } finally {
      if (run === latest.current) setBusy(null);
    }
  }

  const errors = preview ? count(preview, "error") : 0;
  const fresh = preview ? count(preview, "new") : 0;

  return (
    <div className="p2-stack">
      <div className="panel">
        <div className="panel-heading">
          <div>
            <h3>Import from Excel</h3>
            <p>
              1. Download the template and fill it in. 2. Choose the file: it's checked, and nothing is written.
              3. Confirm: everything is imported together, or nothing at all.
            </p>
          </div>
          <button type="button" className="secondary-btn" onClick={download} disabled={!!busy}>
            <Download size={14} aria-hidden="true" /> Download template
          </button>
        </div>
        <label className="file-dropzone">
          <FileSpreadsheet size={26} aria-hidden="true" />
          <div>
            <strong>Filled-in file (.xlsx)</strong>
            <span>Click to choose the file. At most 1 MB; checking it writes nothing.</span>
          </div>
          <input type="file" accept=".xlsx" onChange={choose} disabled={!!busy || asking} />
        </label>
      </div>
      <div aria-live="polite">{busy && <p className="alert-banner info">{busy}</p>}</div>
      {error && <p className="alert-banner error" role="alert">{error}</p>}

      {result && (
        <div className="panel p2-result" role="status">
          <h3>Imported: {file.name} <span className="item-number">batch {result.batch_id}</span></h3>
          {/* Step H: her small uppercase labels with the numbers under them, not a big plain list */}
          <dl className="facts">
            {Object.entries(result.added).map(([name, n]) => (
              <div key={name}><dt>{SHEET_LABEL[name]}</dt><dd>{n} added</dd></div>
            ))}
          </dl>
          <div className="topics-cloud">
            <span className="count-pill">{result.duplicates_skipped} duplicate rows skipped</span>
          </div>
        </div>
      )}

      {preview && (
        <>
          <div className="panel">
          <h3>Preview: {file.name}</h3>
          <table className="history-table">
            <thead><tr><th scope="col">Sheet</th><th scope="col">New</th><th scope="col">Duplicates</th><th scope="col">Errors</th></tr></thead>
            <tbody>
              {Object.entries(preview.summary).map(([name, c]) => (
                <tr key={name}>
                  <th scope="row">{SHEET_LABEL[name]}</th><td>{c.new}</td><td>{c.duplicate}</td>
                  <td className={c.error ? "bad" : undefined}>{c.error}</td>
                </tr>
              ))}
            </tbody>
          </table>

          </div>

          {errors > 0 && (
            <p className="alert-banner warning" role="alert">
              {errors} {errors === 1 ? "row has" : "rows have"} errors. Correct the file and choose it again; nothing can be imported until then.
            </p>
          )}
          {errors === 0 && fresh === 0 && <p className="alert-banner info">There is nothing new to import.</p>}

          {preview.can_confirm && !asking && (
            <div className="button-row">
              <button type="button" className="primary-button" onClick={() => setAsking(true)}>Import {fresh} new rows</button>
            </div>
          )}
          {asking && (
            <div className="alert-banner warning confirm" role="group" aria-label="Confirm import">
              <p><strong>Import {fresh} new rows into the database? This can't be undone on the website.</strong></p>
              {/* Cancel is first and focused: a double click or Enter can't confirm by accident */}
              <div className="button-row">
                <button type="button" className="secondary-btn-sm" autoFocus disabled={!!busy} onClick={() => setAsking(false)}>Cancel</button>
                <button type="button" className="primary-btn-sm" disabled={!!busy} onClick={confirm}>Confirm import</button>
              </div>
            </div>
          )}

          <p style={{ margin: 0 }}>
            <label className="check">
              <input type="checkbox" checked={problemsOnly} onChange={(e) => setProblemsOnly(e.target.checked)} />{" "}
              Only show rows with errors
            </label>
          </p>
          {Object.entries(preview.sheets).map(([name, sheet]) => (
            <ImportSheet key={name} name={SHEET_LABEL[name]} sheet={sheet} problemsOnly={problemsOnly} />
          ))}
        </>
      )}
    </div>
  );
}

function count(preview, status) {
  return Object.values(preview.summary).reduce((sum, c) => sum + c[status], 0);
}
