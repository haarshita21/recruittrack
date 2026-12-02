// One sheet of an import preview. Status and messages are always text, never only a colour.

const STATUS = { new: "New", duplicate: "Duplicate (skipped)", error: "Error" };

export default function ImportSheet({ name, sheet, problemsOnly }) {
  const rows = problemsOnly ? sheet.rows.filter((r) => r.status === "error") : sheet.rows;
  if (rows.length === 0) return null;

  return (
    <div className="panel">
      <h3>{name}</h3>
      <div className="history-table-wrapper">
        <table className="history-table import" aria-label={name}>
          <thead>
            <tr>
              <th scope="col">Excel row</th><th scope="col">Status</th>
              {sheet.columns.map((c) => <th scope="col" key={c}>{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const wrong = new Set(row.errors.map((e) => e.column));
              return (
                <tr key={row.row} className={`row-${row.status}`}>
                  <th scope="row">{row.row}</th>
                  <td>
                    <strong>{STATUS[row.status]}</strong>
                    {row.errors.map((e, i) => <div className="error" key={`e${i}`}>{e.message}</div>)}
                    {row.notes.map((n, i) => <div className="muted" key={`n${i}`}>{n}</div>)}
                  </td>
                  {sheet.columns.map((c) => (
                    <td key={c} className={wrong.has(c) ? "bad" : undefined} aria-invalid={wrong.has(c) || undefined}>
                      {row.values[c]}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
