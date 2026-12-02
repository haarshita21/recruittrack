import { Link } from "react-router";

export default function NotFound() {
  return (
    <section className="page">
      <h1>Page not found</h1>
      <Link to="/">Back to the home page</Link>
    </section>
  );
}
