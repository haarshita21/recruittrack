// Admin Verification Queue: pending experiences, oldest first (the API sorts them).
// The role check here is only for a clear message. The real protection is the backend, which
// answers 401/403 whatever the page shows; a browser check alone can always be bypassed.

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api/client.js";
import QueueItem from "../components/QueueItem.jsx";

const LIMIT = 100; // the API's maximum

export default function VerificationQueue({ login }) {
  return (
    <section className="page-content">
      {login?.role === "admin" ? (
        // key: a different login gets a fresh queue; leaving admin removes the pending texts from the page
        <PendingList key={login.userId} />
      ) : (
        <p className="alert-banner warning" role="alert">
          {login?.role
            ? `Not allowed: only admins can review experiences (you are logged in as ${login.role}).`
            : "Not allowed: log in as an admin first."}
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

  const reloadButton = (
    <button type="button" className="secondary-btn-sm" onClick={() => setReloads((n) => n + 1)}>
      <RefreshCw size={13} /> Refresh
    </button>
  );

  if (error) return <div className="p2-stack"><p className="alert-banner error" role="alert">{error}</p><div>{reloadButton}</div></div>;
  if (items === null) return <p className="empty-state">Loading…</p>;

  return (
    <>
      <div className="p2-toolbar">
        <p className="muted">
          {items.length === 0 ? "Nothing is waiting for review." : `${items.length} loaded, oldest first.`}{" "}
          Approving publishes the text; a decision can't be changed here.
        </p>
        {reloadButton}
      </div>
      <div className="experience-list">
        {items.length === LIMIT && <p className="alert-banner info">Showing the oldest {LIMIT}. Decide some, then refresh for more.</p>}
        {items.map((item) => <QueueItem key={item.experience_id} item={item} />)}
      </div>
    </>
  );
}
