import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client.js";

// Landing page. The backend status line doubles as a check that the frontend can reach the API.
export default function Home() {
  const [health, setHealth] = useState({ state: "checking" });

  useEffect(() => {
    api.health()
      .then((h) => setHealth({ state: h.healthy ? "ok" : "degraded", detail: h.status }))
      .catch((e) => setHealth({ state: "down", detail: e.message }));
  }, []);

  return (
    <section className="page">
      <h1>RecruitTrack</h1>
      <p>
        RVCE placement history: company drives, online-test and interview patterns, and anonymised,
        moderator-verified interview experiences.
      </p>
      <p>
        <Link to="/submit">Share your interview experience →</Link>
      </p>
      <p className="muted small">
        Backend:{" "}
        {health.state === "checking" ? "checking…" : health.state === "ok" ? "connected (MySQL ok, MongoDB ok)"
          : `${health.state}: ${typeof health.detail === "string" ? health.detail : JSON.stringify(health.detail)}`}
      </p>
    </section>
  );
}
