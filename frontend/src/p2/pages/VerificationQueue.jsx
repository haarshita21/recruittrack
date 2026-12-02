// Admin Verification Queue: pending experiences, oldest first (the API sorts them).
// The role check here is only for a clear message. The real protection is the backend, which
// answers 401/403 whatever the page shows; a browser check alone can always be bypassed.

import { useEffect, useState } from "react";
import { api } from "../api/client.js";
import QueueItem from "../components/QueueItem.jsx";

const LIMIT = 100; // the API's maximum

export default function VerificationQueue({ login }) {
  return (
    <section className="page">
      <h1>Verification queue</h1>
      {login?.role === "admin" ? (
        // key: a different login gets a fresh queue; leaving admin removes the pending texts from the page
        <PendingList key={login.userId} />
      ) : (
        <p className="warning" role="alert">
          {login?.role
            ? `Not allowed: only admins can review experiences (you are logged in as ${login.role}).`
            : "Not allowed: choose the Admin role in the top bar first."}
        </p>
      )}
    </section>
  );
}

function PendingList() {
  const [items, setItems] = useState(null); // null = loading
  const [error, setError] = useState(null);
  const [reloads, setReloads] = useState(0);

  useEffect(() => {
    let current = true; // ignore an answer that arrives after leaving the page or reloading
    setItems(null);
    setError(null);
    api.pendingExperiences(LIMIT)
      .then((data) => current && setItems(data.items))
      .catch((err) => current && setError(err.status === 403 ? "Not allowed: only admins can review experiences." : err.message));
    return () => { current = false; };
  }, [reloads]);

  const reloadButton = <button type="button" onClick={() => setReloads((n) => n + 1)}>Refresh</button>;

  if (error) return <><p className="error" role="alert">{error}</p>{reloadButton}</>;
  if (items === null) return <p className="muted">Loading…</p>;

  return (
    <>
      <p className="muted">
        {items.length === 0 ? "Nothing is waiting for review." : `${items.length} loaded, oldest first.`}{" "}
        Approving publishes the text; a decision can't be changed here. {reloadButton}
      </p>
      {items.length === LIMIT && <p className="info">Showing the oldest {LIMIT}. Decide some, then refresh for more.</p>}
      {items.map((item) => <QueueItem key={item.experience_id} item={item} />)}
    </>
  );
}
