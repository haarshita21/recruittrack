// Topics: how many assessments cover each one (MySQL) next to how many approved experiences mention it (MongoDB).
// It is a real <table> with bars drawn inside the cells: every number is visible text, so it works for screen
// readers and without colour. Both bars use ONE scale; two scales would make them incomparable.
// Colours: a blue/orange pair checked for colour-blind readers.

export default function TopicChart({ topics, assessments, experiences }) {
  const max = Math.max(1, ...topics.flatMap((t) => [t.assessment_count, t.experience_count]));
  return (
    <>
      <p className="legend">
        <span><i className="swatch s1" /> Assessments covering it (of {assessments})</span>
        <span><i className="swatch s2" /> Approved experiences mentioning it (of {experiences})</span>
      </p>
      <table className="topic-chart">
        <thead className="visually-hidden">
          <tr><th>Topic</th><th>Assessments</th><th>Approved experiences</th></tr>
        </thead>
        <tbody>
          {topics.map((t) => (
            <tr key={t.topic}>
              <th scope="row">{t.topic}</th>
              <Bar className="s1" value={t.assessment_count} max={max} what={`${t.topic}: ${t.assessment_count} assessments`} />
              <Bar className="s2" value={t.experience_count} max={max} what={`${t.topic}: ${t.experience_count} approved experiences`} />
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Bar({ className, value, max, what }) {
  return (
    <td title={what}>
      {value > 0 && <span className={`bar ${className}`} style={{ "--share": value / max }} />}
      <span className="bar-value">{value}</span>
    </td>
  );
}
