import { useEffect, useState } from "react";
import { api } from "./api/client";

// true only when the backend runs on the demo databases (GET /api/health answers demo: true).
// false while loading and when the backend can't be reached.
export default function useDemoFlag() {
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    let alive = true;
    api.health().then((h) => alive && setDemo(h?.demo === true)).catch(() => {});
    return () => { alive = false; };
  }, []);
  return demo;
}
