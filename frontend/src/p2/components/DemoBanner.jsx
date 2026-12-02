import useDemoFlag from "../useDemoFlag";

// The demo databases (recruittrack_merged_demo) hold invented data about real company names, so every screen,
// the login page included, says so. The backend decides (GET /api/health, demo: true). Nothing is shown when the
// backend can't be reached.
export default function DemoBanner() {
  if (!useDemoFlag()) return null;
  return (
    <div className="p2">
      <div className="demo-banner" role="status">Demo data: synthetic, for illustration only</div>
    </div>
  );
}
