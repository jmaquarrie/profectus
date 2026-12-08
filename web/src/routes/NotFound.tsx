import { Link } from "react-router";
import { PageHeader } from "../components/Page";

export function NotFound() {
  return (
    <>
      <PageHeader title="Page not found" />
      <p>
        <Link to="/">Back to Today</Link>
      </p>
    </>
  );
}
